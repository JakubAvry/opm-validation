"""Úpravy pravidel v souboru sady: přidat, zapnout nebo vypnout, změnit závažnost, smazat

Mění se jen řádky pravidla, komentáře a zbytek souboru zůstanou
Nový text se nejdřív zkusí načíst, vadný se nezapíše
"""

from __future__ import annotations
import re
import yaml
from .rule_sets import SEVERITIES, DomainError, DomainSet, load, read


class BlockDumper(yaml.SafeDumper):
    """YAML, kde je text na víc řádků (model OPL) jako blok"""


def write_text(dumper: BlockDumper, text: str):
    return dumper.represent_scalar("tag:yaml.org,2002:str", text, style="|" if "\n" in text else None)


BlockDumper.add_representer(str, write_text)


def replace_file(domain_set: DomainSet, text: str) -> None:
    """Přepíše soubor sady, jen když se nový text načte (zkouší se na kopii)"""
    path = domain_set.path
    trial = path.with_name(f"{path.stem}_trial{path.suffix}")
    try:
        trial.write_text(re.sub(r"(?m)^domain:\s*\S+", f"domain: {trial.stem}", text, count=1), encoding="utf-8")
        read(trial, 0)
    finally:
        trial.unlink(missing_ok=True)
    path.write_text(text, encoding="utf-8", newline="\n")


# přidání

def add_to_file(domain_set: DomainSet, rule: dict) -> None:
    text = domain_set.path.read_text(encoding="utf-8-sig")
    replace_file(domain_set, insert_rule(text, rule_text(rule)))


def rule_text(rule: dict) -> str:
    """Pravidlo jako položka seznamu rules"""
    text = yaml.dump([rule], Dumper=BlockDumper, sort_keys=False, allow_unicode=True, width=110,
                     default_flow_style=None)
    return "".join(f"  {line}\n" for line in text.splitlines())


def insert_rule(text: str, rule: str) -> str:
    """Přidá pravidlo na konec seznamu rules (před další pole sady a komentáře nad ním)"""
    lines = text.splitlines(keepends=True)
    start = find(lines, r"rules:", 0)
    if start is None:
        return text.rstrip("\n") + "\n\nrules:\n" + rule
    end = find(lines, r"[A-Za-z_]", start + 1)
    if end is None:
        end = len(lines)
    while end > start + 1 and (not lines[end - 1].strip() or lines[end - 1].lstrip().startswith("#")):
        end -= 1
    if lines[start].strip() == "rules: []":
        lines[start] = "rules:\n"
    before = "".join(lines[:end]).rstrip("\n") + "\n\n"
    after = "".join(lines[end:])
    return before + rule + (f"\n{after}" if after else "")


def find(lines: list[str], pattern: str, start: int) -> int | None:
    """První řádek od start, který začíná vzorem"""
    for i in range(start, len(lines)):
        if re.match(pattern, lines[i]):
            return i
    return None


# změna

def edit_rule(path, rule_id: str, enabled: bool | None = None, severity: str | None = None,
              delete: bool = False) -> str:
    """Změní nebo smaže pravidlo v souboru, vrátí zprávu, co se stalo"""
    domain_set = load(path)
    name = domain_set.path.name
    if rule_id not in [rule.id for rule in domain_set.rules]:
        raise DomainError(f"{name}: no rule {rule_id}")
    if severity is not None and severity not in SEVERITIES:
        raise DomainError(f"severity: E, W or I, not {severity!r}")
    lines = domain_set.path.read_text(encoding="utf-8-sig").splitlines(keepends=True)
    found = rule_lines(lines, rule_id)
    if found is None:
        raise DomainError(f'{name}: the rule {rule_id} is not written as "- id: {rule_id}" in the file')
    start, end = found
    if delete:
        rest = lines[:start] + lines[end:]
        if find(rest, r"\s*- id:", 0) is None:      # bylo poslední
            rest = [re.sub(r"^rules:\s*$", "rules: []", line) for line in rest]
        replace_file(domain_set, "".join(rest))
        return f"Deleted: {rule_id}."

    rule = lines[start:end]
    said = f"Changed: {rule_id}"
    if enabled is not None:
        set_field(rule, "enabled", str(enabled).lower())
        said += ", on" if enabled else ", off"
    if severity is not None:
        set_field(rule, "severity", severity)
        said += f", severity {severity}"
    replace_file(domain_set, "".join(lines[:start] + rule + lines[end:]))
    return f"{said}."


def rule_lines(lines: list[str], rule_id: str) -> tuple | None:
    """(první řádek pravidla, řádek za posledním)"""
    start = find(lines, rf"\s*- id:\s*['\"]?{re.escape(rule_id)}['\"]?\s*(#.*)?$", 0)
    if start is None:
        return None
    end = start + 1
    while end < len(lines) and (not lines[end].strip() or indent_of(lines[end]) > indent_of(lines[start])):
        end += 1
    while end > start + 1 and not lines[end - 1].strip():
        end -= 1
    return start, end


def indent_of(line: str) -> int:
    return len(line) - len(line.lstrip(" "))


def set_field(rule: list[str], key: str, value: str) -> None:
    """Přepíše pole pravidla, chybějící přidá hned za id"""
    indent = " " * (indent_of(rule[0]) + 2)
    line = f"{indent}{key}: {value}\n"
    for i in range(1, len(rule)):
        if rule[i].startswith(f"{indent}{key}:"):
            rule[i] = line
            return
    rule.insert(1, line)
