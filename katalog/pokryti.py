"""Pokrytí normy katalogem: každé "shall" a "should" z ISO 19450 má v katalogu záznam

Text normy po stranách (iso/sNNN.txt) v repozitáři není, vytvoří ho iso_text.py
Jinou složku určí --iso nebo proměnná OPM_ISO_PAGES, bez textu se kontrola přeskočí

Použití:
python katalog/pokryti.py [9.1] [--iso složka]      články začínající 9.1, bez čísla souhrn celé normy
"""

from __future__ import annotations
import argparse
import os
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path
import yaml

HERE = Path(__file__).resolve().parent
ISO_PAGES = Path(os.environ.get("OPM_ISO_PAGES") or HERE.parent / "iso")
FIRST_PAGE = 7      # strana s článkem 1, předtím je obsah a předmluva
HEADING = re.compile(r"^\s*(\d+(?:\.\d+)*)\s+([A-Z][A-Za-z].*)$")
ANNEX = re.compile(r"^\s*Annex ([A-D])\s*$")
WORDS = {"shall": re.compile(r"\bshall\b", re.I), "should": re.compile(r"\bshould\b", re.I)}
CATEGORY = {1: "syntax", 2: "structure/semantics", 3: "OPD graphics", 4: "runtime", 5: "definition"}


# text normy

def numbers(clause: str) -> tuple:
    return tuple(int(part) for part in clause.split("."))


def follows(new: str, current: str | None) -> bool:
    """Je to nadpis dalšího článku? (čísla v obrázcích a tabulkách nenavazují)"""
    if current is None:
        return new == "1"
    if not current[0].isdigit():        # za přílohami už číslované články nejsou
        return False
    new, current = numbers(new), numbers(current)
    if new == (*current, 1):        # první podčlánek
        return True
    level = len(new)        # další článek na stejné nebo vyšší úrovni
    return level <= len(current) and new == (*current[:level - 1], current[level - 1] + 1)


def clause_lines(pages: Path):
    """Řádky normy i s článkem, do kterého patří (článek, soubor, řádek)"""
    current = None
    for file in sorted(pages.glob("s*.txt")):
        if int(file.stem.removeprefix("s")) < FIRST_PAGE:
            continue
        for line in file.read_text(encoding="utf-8").splitlines():
            annex = ANNEX.match(line)
            heading = HEADING.match(line)
            if annex:
                current = annex.group(1)
            elif heading and follows(heading.group(1), current):
                current = heading.group(1)
            if current is not None:
                yield current, file.name, line


# počty

def count_norm(pages: Path) -> dict[str, Counter]:
    """Článek -> počet shall a should v normě"""
    counts = defaultdict(Counter)
    for clause, _, line in clause_lines(pages):
        for word, pattern in WORDS.items():
            counts[clause][word] += len(pattern.findall(line))
    return counts


def count_catalogue(rules: list[dict]) -> dict[str, Counter]:
    """Článek -> kolik jich pokrývají záznamy katalogu"""
    counts = defaultdict(Counter)
    for rule in rules:
        if str(rule["iso"]) != "-":     # pravidla OPCloudu článek nemají
            counts[str(rule["iso"])][rule["strength"]] += rule.get("covers", 1)
    return counts


def clause_order(clause: str) -> tuple:
    """Číslované články a za nimi přílohy"""
    return (0, numbers(clause)) if clause[0].isdigit() else (1, clause)


def print_summary(norm: dict, catalogue: dict, clauses: list[str]) -> None:
    with_shall = [clause for clause in clauses if norm[clause]["shall"]]
    done = [clause for clause in with_shall if catalogue[clause]["shall"] == norm[clause]["shall"]]
    shall = sum(norm[clause]["shall"] for clause in clauses)
    should = sum(norm[clause]["should"] for clause in clauses)
    covered = sum(catalogue[clause]["shall"] for clause in clauses)
    print(f"norm: {shall} shall, {should} should in {len(clauses)} clauses")
    print(f"catalogue: {covered} shall, clauses with every shall covered {len(done)} of {len(with_shall)}")


def print_clauses(norm: dict, catalogue: dict, clauses: list[str]) -> bool:
    """Tabulka po článcích (True = všechny sedí)"""
    print("| clause | shall in ISO | in the catalogue | should in ISO | in the catalogue | state |")
    print("|---|---|---|---|---|---|")
    all_ok = True
    for clause in clauses:
        iso, own = norm[clause], catalogue[clause]
        state = "ok"
        if (iso["shall"], iso["should"]) != (own["shall"], own["should"]):
            missing = own["shall"] + own["should"] < iso["shall"] + iso["should"]
            state = "MISSING" if missing else "EXTRA"
            all_ok = False
        print(f"| {clause} | {iso['shall']} | {own['shall']} | {iso['should']} | {own['should']} | {state} |")
    return all_ok


def print_rules(rules: list[dict], findings: int) -> None:
    """Kolik záznamů je v jaké kategorii a co je kontroluje"""
    categories = Counter(rule["category"] for rule in rules)
    named = ", ".join(f"{number} {CATEGORY[category]}" for category, number in sorted(categories.items()))
    print(f"\nrecords {len(rules)}: {named}")
    checked = Counter(rule["check"]["by"] for rule in rules)
    shacl = [rule for rule in rules if rule["check"]["by"] == "shacl"]
    core = sum(bool(rule["check"].get("core")) for rule in shacl)
    print(f"checked by: grammar {checked['grammar']}, SHACL {checked['shacl']} (SHACL Core {core}), "
          f"none {checked['none']}")
    shapes = [rule["id"] for rule in shacl if not str(rule["check"].get("plan", "")).startswith("Shared")]
    print(f"SHACL shapes {len(shapes)}: {', '.join(shapes) or '-'}")
    unchecked = sum(rule["category"] == 2 and rule["check"]["by"] == "none" for rule in rules)
    print(f"static, but not checkable from OPL: {unchecked}")
    needs = [rule["id"] for rule in rules if rule["check"].get("needs")]
    print(f"need data outside OPL {len(needs)}: {', '.join(needs) or '-'}")
    implicit = [rule["id"] for rule in rules if rule["strength"] == "implicit"]
    print(f"requirements without shall {len(implicit)}: {', '.join(implicit) or '-'}")
    print(f"findings about the norm in the whole catalogue {findings}")


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    arguments = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    arguments.add_argument("clause", nargs="?", default="")
    arguments.add_argument("--iso", type=Path, default=ISO_PAGES, help="folder with the text of the norm")
    options = arguments.parse_args()
    if not any(options.iso.glob("s*.txt")):
        print(f"the text of ISO 19450 is not available ({options.iso}), coverage not checked (give its folder by "
              "--iso or OPM_ISO_PAGES)")
        return 0
    data = yaml.safe_load((HERE / "pravidla.yaml").read_text(encoding="utf-8"))
    norm = count_norm(options.iso)
    catalogue = count_catalogue(data["rules"])

    def wanted(clause: str) -> bool:
        return not options.clause or f"{clause}.".startswith(f"{options.clause}.")

    clauses = sorted(filter(wanted, set(norm) | set(catalogue)), key=clause_order)
    if not options.clause:
        print_summary(norm, catalogue, clauses)
        return 0
    all_ok = print_clauses(norm, catalogue, clauses)
    print_rules([rule for rule in data["rules"] if wanted(str(rule["iso"]))], len(data.get("findings", [])))
    return 0 if all_ok else 1


if __name__ == "__main__":
    sys.exit(main())
