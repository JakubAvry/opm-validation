"""Čtení stromu věty

Strom vyrobí parser podle gramatiky (opl.lark)
- Tree = uzel gramatiky (data = jméno pravidla)
- Token = slovo z textu
"""

from __future__ import annotations
from decimal import Decimal
from lark import Token, Tree

NAMES = ("thing", "feature")
NUMBER_WORDS = {"zero": 0, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8,
                "nine": 9, "ten": 10, "eleven": 11, "twelve": 12, "twenty": 20}


# uzly

def children(tree: Tree, kind: str | None = None) -> list[Tree]:
    """Uzly přímo pod uzlem (kind = jen tohoto druhu)"""
    return [child for child in tree.children if isinstance(child, Tree) and (kind is None or child.data == kind)]


def first(tree: Tree, *kinds: str) -> Tree | None:
    """První uzel některého z druhů"""
    for child in children(tree):
        if child.data in kinds:
            return child
    return None


def first_or_none(items: list):
    return items[0] if items else None


def start_of(tree: Tree) -> int | None:
    """Kde uzel v textu věty začíná"""
    return getattr(tree.meta, "start_pos", None)


# slova

def tokens(tree: Tree) -> list[str]:
    """Slova přímo pod uzlem"""
    return [str(child) for child in tree.children if isinstance(child, Token)]


def phrase(tree: Tree) -> str:
    return " ".join(tokens(tree))


def all_words(tree: Tree) -> str:
    """Všechna slova pod uzlem"""
    return " ".join(str(token) for token in tree.scan_values(lambda value: isinstance(value, Token)))


def number(word: str) -> Decimal | None:
    """Číslo z číslic nebo ze slova (None = parametr)"""
    text = word.lower().replace(",", ".")
    if text in NUMBER_WORDS:
        return Decimal(NUMBER_WORDS[text])
    try:
        return Decimal(text)
    except ArithmeticError:
        return None


# jména a stavy

def is_name(tree) -> bool:
    return isinstance(tree, Tree) and tree.data in NAMES


def name(tree: Tree) -> str:
    """Jméno věci (Temperature in degrees Celsius) nebo feature (Color of Car)"""
    if tree.data == "feature":
        return " of ".join(name(child) for child in children(tree))
    if tree.data != "thing":
        raise ValueError(tree.data)
    text = phrase(tree)
    for unit in children(tree, "unit"):
        text += f" in {phrase(unit)}"
    return text


def names(tree: Tree) -> list[str]:
    """Jména přímo pod uzlem"""
    return [name(child) for child in children(tree) if is_name(child)]


def states(tree: Tree) -> list[str]:
    """Stavy přímo pod uzlem"""
    return [phrase(child) for child in children(tree, "state")]


def all_states(tree: Tree) -> list[str]:
    """Všechny stavy pod uzlem"""
    return [phrase(node) for node in tree.iter_subtrees_topdown() if node.data == "state"]


# vějíře

def fan_kind(tree: Tree) -> str | None:
    """or (at least one of), xor (exactly one of), None = není vějíř"""
    if first(tree, "any_of", "fan_head_or"):
        return "or"
    if first(tree, "one_of", "fan_head_xor"):
        return "xor"
    return None


def alternatives(tree: Tree) -> list[str]:
    """Procesy vějíře"""
    return names(first(tree, "proc_alts"))
