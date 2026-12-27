"""Tvary SHACL z katalogu: pole shape v pravidla.yaml -> opmvalid/tvary.ttl

Hlídá stav pravidel (status), implemented = pravidlo má tvar, nebo ho u gramatiky ukazuje test

Použití:
python katalog/tvary.py --check     soubor s tvary odpovídá katalogu
python katalog/tvary.py --write     zapíše tvary i stavy
python katalog/tvary.py --list      vypíše i pravidla, která ještě nejsou hotová
"""

from __future__ import annotations
import re
import sys
from collections import defaultdict
from pathlib import Path
import yaml

ROOT = Path(__file__).resolve().parents[1]
CATALOGUE = ROOT / "katalog" / "pravidla.yaml"
TARGET = ROOT / "opmvalid" / "tvary.ttl"
VALID = ROOT / "testy" / "vety_platne.txt"
INVALID = ROOT / "testy" / "vety_neplatne.txt"
RULE_ID = re.compile(r"OPM-[0-9A-Z]+-\d+|OPC-\d+")
SECTIONS = ["6", "7", "8", "9", "10", "11", "12", "13", "14", "A", "B", "OPC"]
TITLES = {"A": "příloha A", "B": "příloha B (W)", "OPC": "profil OPCloud"}

HEADER = '''# GENEROVANÉ skriptem katalog/tvary.py z katalog/pravidla.yaml (pole shape), ručně neměnit
# Tvary SHACL pravidel katalogu, opm:rule = kód pravidla, opm:profile = iso, opcloud nebo both
# Texty sh:message jsou jen krátké, celá hlášení jsou v katalogu
# SHACL Core všude, kde stačí, jinak dotaz SPARQL

@prefix sh:   <http://www.w3.org/ns/shacl#> .
@prefix opm:  <https://example.org/opm#> .
@prefix opms: <https://example.org/opm/shapes#> .
@prefix rdf:  <http://www.w3.org/1999/02/22-rdf-syntax-ns#> .
@prefix rdfs: <http://www.w3.org/2000/01/rdf-schema#> .
@prefix xsd:  <http://www.w3.org/2001/XMLSchema#> .
@prefix owl:  <http://www.w3.org/2002/07/owl#> .

opms:prefixes a owl:Ontology ;
    sh:declare [ sh:prefix "opm" ; sh:namespace "https://example.org/opm#"^^xsd:anyURI ] ,
               [ sh:prefix "xsd" ; sh:namespace "http://www.w3.org/2001/XMLSchema#"^^xsd:anyURI ] ,
               [ sh:prefix "rdf" ; sh:namespace "http://www.w3.org/1999/02/22-rdf-syntax-ns#"^^xsd:anyURI ] .
'''


# tvary

def section_of(rule_id: str) -> str:
    """OPM-9-036 -> 9, OPC-001 -> OPC"""
    first, second = rule_id.split("-")[:2]
    return "OPC" if first == "OPC" else second


def order(rule_id: str) -> tuple:
    return SECTIONS.index(section_of(rule_id)), int(rule_id.split("-")[-1])


def generate(rules: list[dict]) -> str:
    """Celý soubor tvary.ttl"""
    shapes = {rule["id"]: rule["shape"] for rule in rules if rule.get("shape")}
    parts = [HEADER]
    last = None
    for rule_id in sorted(shapes, key=order):
        section = section_of(rule_id)
        if section != last:
            parts.append(f"# {TITLES.get(section, f'kapitola {section}')}\n")
            last = section
        parts.append(shapes[rule_id].rstrip("\n") + "\n")
    return "\n".join(parts)


# stavy pravidel

def checked_by(rule: dict) -> str | None:
    return (rule.get("check") or {}).get("by")


def status_of(rule: dict) -> str | None:
    return (rule.get("check") or {}).get("status")


def plan_ids(rule: dict) -> list[str]:
    """Pravidla, na která odkazuje plán (Shared shape of OPM-...)"""
    return RULE_ID.findall(str((rule.get("check") or {}).get("plan", "")))


def with_shape(rules: list[dict]) -> set[str]:
    """Pravidla s vlastním tvarem a pravidla, která sdílejí tvary jiných"""
    done = {rule["id"] for rule in rules if rule.get("shape")}
    sharing = [rule for rule in rules
               if checked_by(rule) == "shacl" and "Shared shape" in str(rule["check"].get("plan")) and plan_ids(rule)]
    while True:     # sdílet se může i tvar pravidla, které ho samo sdílí
        new = {rule["id"] for rule in sharing if set(plan_ids(rule)) <= done} - done
        if not new:
            return done
        done |= new


def shown_by_tests() -> dict[str, list[str]]:
    """Kód pravidla -> řádky testů, které ho ukazují"""
    shown = defaultdict(list)
    for number, line in enumerate(VALID.read_text(encoding="utf-8").splitlines(), start=1):
        fields = line.split("\t")
        if len(fields) == 4 and not line.startswith("#"):
            for rule_id in RULE_ID.findall(fields[2]):
                shown[rule_id].append(f"{VALID.name}:{number}")
    for number, line in enumerate(INVALID.read_text(encoding="utf-8").splitlines(), start=1):
        if not line.startswith("== "):
            continue
        codes, *options = line.removeprefix("== ").split("|")
        covers = [option for option in options if option.strip().startswith("covers=")]
        for rule_id in RULE_ID.findall(" ".join([codes, *covers])):
            shown[rule_id].append(f"{INVALID.name}:{number}")
    return shown


def wanted_statuses(rules: list[dict]) -> dict[str, str]:
    """Kód -> stav, který má pravidlo mít"""
    done = {"shacl": with_shape(rules), "grammar": set(shown_by_tests())}
    wanted = {}
    for rule in rules:
        by = checked_by(rule)
        if by in done:
            wanted[rule["id"]] = "implemented" if rule["id"] in done[by] else "planned"
    return wanted


def set_statuses(text: str, rules: list[dict]) -> str:
    """Text katalogu s opravenými stavy (zbytek souboru se nemění)"""
    wanted = wanted_statuses(rules)
    for rule in rules:
        status = wanted.get(rule["id"])
        if status is None or status == status_of(rule):
            continue
        line = f"      status: {status_of(rule)}\n"
        start = text.index(line, text.index(f"  - id: {rule['id']}\n"))
        text = text[:start] + f"      status: {status}\n" + text[start + len(line):]
    return text


# kontrola

def problems(rules: list[dict]) -> list[str]:
    """Tvary a stavy, které spolu nesedí"""
    found = []
    by_id = {rule["id"]: rule for rule in rules}
    for rule_id, rule in by_id.items():
        if not rule.get("shape"):
            continue
        if f'opm:rule "{rule_id}"' not in rule["shape"]:
            found.append(f'{rule_id}: shape without opm:rule "{rule_id}"')
        if checked_by(rule) != "shacl":
            found.append(f"{rule_id}: shape, but check.by is {checked_by(rule)}")
    for rule_id, status in wanted_statuses(rules).items():
        if status_of(by_id[rule_id]) != status:
            found.append(f"{rule_id}: status {status_of(by_id[rule_id])}, should be {status}")
    named = {rule_id for rule in rules for rule_id in plan_ids(rule)}
    found += [f"plan refers to an unknown rule {rule_id}" for rule_id in sorted(named - set(by_id))]
    found += [f"a test names an unknown rule {rule_id}" for rule_id in sorted(set(shown_by_tests()) - set(by_id))]
    return found


def count(rules: list[dict], status: str) -> int:
    return sum(status_of(rule) == status for rule in rules)


def main(argv: list[str]) -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    source = CATALOGUE.read_text(encoding="utf-8")
    rules = yaml.safe_load(source)["rules"]
    shapes = generate(rules)
    if "--write" in argv:
        TARGET.write_text(shapes, encoding="utf-8", newline="\n")
        fixed = set_statuses(source, rules)
        if fixed != source:
            CATALOGUE.write_text(fixed, encoding="utf-8", newline="\n")
            rules = yaml.safe_load(fixed)["rules"]
    found = problems(rules)
    if TARGET.read_text(encoding="utf-8") != shapes:
        found.append(f"{TARGET.relative_to(ROOT)} differs from the catalogue (run --write)")

    shacl = [rule for rule in rules if checked_by(rule) == "shacl"]
    grammar = [rule for rule in rules if checked_by(rule) == "grammar"]
    own = sum(bool(rule.get("shape")) for rule in shacl)
    print(f"rules checked by SHACL {len(shacl)}: own shape {own}, implemented {count(shacl, 'implemented')}, "
          f"planned {count(shacl, 'planned')}")
    print(f"rules checked by the grammar {len(grammar)}: implemented (shown by a test) "
          f"{count(grammar, 'implemented')}, planned {count(grammar, 'planned')}")
    if "--list" in argv:
        for rule in rules:
            if status_of(rule) == "planned":
                print(f"  planned {rule['id']} ({checked_by(rule)}): {' '.join(rule['rule'].split())[:110]}")
    for problem in found:
        print(f"  problem: {problem}")
    print(f"problems {len(found)}")
    return 1 if found else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
