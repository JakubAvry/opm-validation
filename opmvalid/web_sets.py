"""Doménové sady na webu: které jsou na serveru, výběr podle jména, založení nové"""

from __future__ import annotations
import json
import re
from pathlib import Path
from . import config
from .rule_sets import DomainError, load

DIRS = [config.DOMAINS, config.DOMAINS / "local"]       # ukázky (jen ke čtení) a vlastní sady
NAME = re.compile(r"[A-Za-z0-9_-]+")


class Refused(Exception):
    """Požadavek, který server neprovede (status = kód HTTP)"""
    def __init__(self, status: int, message: str):
        super().__init__(message)
        self.status = status


def available() -> dict:
    """Jméno sady -> (soubor, proč nejde použít), None = jde"""
    found = {}
    for folder in DIRS:
        for path in sorted(folder.glob("*.yaml")):
            try:
                name, reason = load(path).name, None
            except DomainError as error:
                name, reason = written_name(path), str(error)
            found.setdefault(name, []).append((path, reason))
    sets = {}
    for name in sorted(found):
        sets[name] = found[name][0]
        if len(found[name]) > 1:
            files = ", ".join(shown_path(path) for path, _ in found[name])
            sets[name] = (found[name][0][0], f"two files have the set name {name}: {files}")
    return sets


def written_name(path: Path) -> str:
    """Jméno vadné sady, když se z ní dá přečíst, jinak jméno souboru"""
    match = re.search(r"(?m)^domain:\s*([A-Za-z0-9_-]+)", path.read_text(encoding="utf-8", errors="replace"))
    return match.group(1) if match else path.stem


def shown_path(path: Path) -> str:
    root = config.DOMAINS.parent
    return str(path.relative_to(root) if path.is_relative_to(root) else path)


def is_own(path: Path) -> bool:
    return path.parent == DIRS[-1]


def own_sets() -> dict:
    """Jméno -> soubor vlastních sad, ve kterých jdou pravidla měnit"""
    return {name: path for name, (path, reason) in available().items() if not reason and is_own(path)}


def chosen(names) -> list[Path]:
    """Soubory vybraných sad (seznam jmen nebo "a, b")"""
    if names is None or names == "" or names == []:
        return []
    if isinstance(names, str):
        names = [name.strip() for name in names.split(",") if name.strip()]
    if not isinstance(names, list) or not all(isinstance(name, str) for name in names):
        raise Refused(400, 'field "domain": a list of names of domain rule sets')
    sets = available()
    paths = []
    for name in names:
        if not NAME.fullmatch(name):
            raise Refused(400, f"domain: {name!r} is not a name of a set (letters, digits, _ and -; no paths)")
        if name not in sets:
            raise Refused(400, f"domain: no set {name!r} on the server (sets: {', '.join(sets) or 'none'})")
        path, reason = sets[name]
        if reason:
            raise Refused(400, f"domain: the set {name!r} cannot be used: {reason}")
        paths.append(path)
    return paths


def new_set(name: str, prefix: str, title: str) -> tuple[bool, str]:
    """Založí prázdnou vlastní sadu (povedlo se, zpráva pro stránku)"""
    name = name.strip()
    title = " ".join(title.split()) or name
    if not NAME.fullmatch(name):
        return False, f"Sada nezaložena: jméno {name!r} smí mít jen písmena, číslice, _ a -."
    if name in available():
        return False, f"Sada nezaložena: sada {name!r} už existuje."
    folder = DIRS[-1]
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"{name}.yaml"
    lines = [
        "# Domain rule set made on the web page (/pravidla); rules are added there or by hand.",
        f"domain: {name}",
        f"prefix: {json.dumps(prefix.strip())}",
        f"title: {json.dumps(title, ensure_ascii=False)}",
        "ontology: 1",
        "",
        "rules: []",
    ]
    path.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
    try:
        load(path)
    except DomainError as error:
        path.unlink(missing_ok=True)
        return False, f"Sada nezaložena: {error}"
    return True, f"Sada {name} založena."
