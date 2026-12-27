"""Slovník doménových pravidel: druhy věcí a vazeb, jejich pojmy v RDF a slova do znění pravidla"""

from __future__ import annotations

THINGS = ("process", "object", "thing")
KINDS = ("process", "object", "thing", "link", "model", "state", "opd")
CLASS = {
    "process": "opm:Process",
    "object": "opm:Object",
    "thing": "opm:Thing",
    "model": "opm:Model",
    "state": "opm:State",
    "opd": "opm:OPD",
}
NOUN = {        # jednotné a množné číslo
    "process": ("process", "processes"),
    "object": ("object", "objects"),
    "thing": ("thing", "things"),
    "state": ("state", "states"),
    "opd": ("OPD", "OPDs"),
}
MARKS = {"initial": "isInitial", "final": "isFinal", "default": "isDefault"}
FEATURE_ROLES = {"exhibits": None, "attributes": "attribute", "operations": "operation"}
REFINEMENTS = {     # sloveso v jednotném a množném čísle
    "in-zooming": ("in-zooms", "in-zoom"),
    "unfolding": ("unfolds", "unfold"),
    "any": ("in-zooms or unfolds", "in-zoom or unfold"),
}

# druhy vazeb

LINK_CLASS = {
    "consumption": "ConsumptionLink",
    "result": "ResultLink",
    "effect": "EffectLink",
    "change": "ChangeLink",
    "agent": "AgentLink",
    "instrument": "InstrumentLink",
    "invocation": "InvocationLink",
    "exception": "ExceptionLink",
    "aggregation": "AggregationLink",
    "exhibition": "ExhibitionLink",
    "generalization": "GeneralizationLink",
    "classification": "ClassificationLink",
    "tagged": "TaggedLink",
    "transforming": "TransformingLink",
    "enabling": "EnablingLink",
    "procedural": "ProceduralLink",
    "structural": "StructuralLink",
    "any": "Link",
}
PROCEDURAL = {"consumption", "result", "effect", "change", "agent", "instrument", "transforming", "enabling",
              "procedural", "any"}

# vazby, které mají v RDF přímou vlastnost objekt -> proces
ROLE = {
    "consumption": ["consumedBy"],
    "result": ["yieldedBy"],
    "effect": ["affectedBy"],
    "agent": ["agentOf"],
    "instrument": ["instrumentOf"],
    "transforming": ["transformedBy"],
    "enabling": ["enables"],
    "procedural": ["transformedBy", "enables"],
}
# ostatní vazby se hledají přes uzel vazby (one = věc, o kterou jde, other = druhý konec)
LINK_PATTERN = {
    ("process", "change"): "{link} a opm:ChangeLink ; opm:process {one} ; opm:object {other} .",
    ("object", "change"): "{link} a opm:ChangeLink ; opm:object {one} ; opm:process {other} .",
    ("process", "invocation"): "{link} a opm:InvocationLink ; opm:source {one} ; opm:target {other} .",
    ("process", "invoked"): "{link} a opm:InvocationLink ; opm:target {one} ; opm:source {other} .",
    ("process", "exception"): "{link} a opm:ExceptionLink ; opm:source {one} ; opm:target {other} .",
    ("process", "handles_exception"): "{link} a opm:ExceptionLink ; opm:target {one} ; opm:source {other} .",
}
COUNTED = [*ROLE, "change", "invocation", "invoked", "exception", "handles_exception"]
BETWEEN_PROCESSES = ("invocation", "invoked", "exception", "handles_exception")

VERB = {
    "process": {
        "consumption": "consumes",
        "result": "yields",
        "effect": "affects",
        "agent": "is handled by",
        "instrument": "requires",
        "transforming": "transforms",
        "enabling": "is enabled by",
        "procedural": "is linked with",
        "change": "changes",
        "invocation": "invokes",
        "invoked": "is invoked by",
        "exception": "has a time exception handled by",
        "handles_exception": "handles a time exception of",
    },
    "object": {
        "consumption": "is consumed by",
        "result": "is yielded by",
        "effect": "is affected by",
        "agent": "handles",
        "instrument": "is required by",
        "transforming": "is transformed by",
        "enabling": "enables",
        "procedural": "is linked with",
        "change": "is changed by",
    },
}
# věta do rady, která vazbu přidá
EXAMPLE = {
    "process": {
        "consumption": "{thing} consumes <Object>.",
        "result": "{thing} yields <Object>.",
        "effect": "{thing} affects <Object>.",
        "agent": "<Agent> handles {thing}.",
        "instrument": "{thing} requires <Object>.",
        "transforming": "{thing} yields <Object>.",
        "enabling": "{thing} requires <Object>.",
        "procedural": "{thing} requires <Object>.",
        "change": "{thing} changes <Object> from <state> to <state>.",
        "invocation": "{thing} invokes <Process>.",
        "invoked": "<Process> invokes {thing}.",
        "exception": "<Process> occurs if duration of {thing} exceeds <time>.",
        "handles_exception": "{thing} occurs if duration of <Process> exceeds <time>.",
    },
    "object": {
        "consumption": "<Process> consumes {thing}.",
        "result": "<Process> yields {thing}.",
        "effect": "<Process> affects {thing}.",
        "agent": "{thing} handles <Process>.",
        "instrument": "<Process> requires {thing}.",
        "transforming": "<Process> affects {thing}.",
        "enabling": "<Process> requires {thing}.",
        "procedural": "<Process> requires {thing}.",
        "change": "<Process> changes {thing} from <state> to <state>.",
    },
}


def is_word_of(value, words) -> bool:
    """Je hodnota ze zápisu jedno z daných slov? (seznam nebo slovník není)"""
    return isinstance(value, str) and value in words


def can_count(kind: str, link: str) -> bool:
    """Jdou u věci tohoto druhu spočítat vazby link?"""
    if not isinstance(link, str):
        return False
    return (link in ROLE and kind in ("process", "object")) or (kind, link) in LINK_PATTERN


def countable(kind: str) -> str:
    """Vazby, které u věci tohoto druhu jdou spočítat"""
    return ", ".join(link for link in COUNTED if can_count(kind, link))


def other_kind(kind: str, link: str) -> str:
    """Druh věci na druhém konci vazby"""
    if link in BETWEEN_PROCESSES or kind != "process":
        return "process"
    return "object"


def link_label(link: str) -> str:
    """Jméno vazby do textu"""
    names = {"invoked": "invocation link", "handles_exception": "exception link"}
    return names.get(link, f"{link} link")


def names_of(value) -> tuple | None:
    """Jméno nebo seznam jmen jako n-tice (None = není to ani jedno)"""
    values = list(value) if isinstance(value, (list, tuple)) else [value]
    if not values:
        return None
    for name in values:
        if not isinstance(name, str) or not name.strip():
            return None
    return tuple(" ".join(name.split()) for name in values)
