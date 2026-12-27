"""Anglické znění doménového pravidla: z výběru a omezení jednoznačná věta, kterou autor potvrdí"""

from __future__ import annotations
from .vocabulary import MARKS, NOUN, REFINEMENTS, VERB, other_kind


# drobnosti

def escaped(text: str) -> str:
    """Text do hlášení (složené závorky nejsou místo pro hodnotu)"""
    return text.replace("{", "{{").replace("}", "}}")


def lower_first(text: str) -> str:
    return text[:1].lower() + text[1:]


def article(words: str) -> str:
    return ("an " if words[:1].lower() in "aeiou" else "a ") + words


def number(count: int, one: str, many: str) -> str:
    return f"one {one}" if count == 1 else f"{count} {many}"


def or_list(names) -> str:
    return " or ".join(f'"{name}"' for name in names)


def and_list(names) -> str:
    """ "a", "b" and "c" """
    quoted = [f'"{name}"' for name in names]
    if len(quoted) == 1:
        return quoted[0]
    return ", ".join(quoted[:-1]) + " and " + quoted[-1]


def plural_verb(verb: str) -> str:
    """is handled by -> are handled by, consumes -> consume"""
    if verb.startswith("is "):
        return "are " + verb.removeprefix("is ")
    if verb.startswith("has "):
        return "have " + verb.removeprefix("has ")
    first, space, rest = verb.partition(" ")
    return first.removesuffix("s") + space + rest


def only_verb(verb: str) -> str:
    """yields -> yields only, is affected by -> is affected only by"""
    start, _, last = verb.rpartition(" ")
    if last in ("by", "with", "of"):
        return f"{start} only {last}"
    return f"{verb} only"


def quantity(least: int | None, most: int | None, selector: dict) -> str:
    """Počet věcí výběru: "at least one object", "between 2 and 4 objects" """
    one = noun_phrase(selector)
    many = noun_phrase(selector, plural=True)
    if most is None:
        return f"at least {number(least, one, many)}"
    if least is None:
        return f"no {one}" if most == 0 else f"at most {number(most, one, many)}"
    if least == most:
        return f"exactly {number(least, one, many)}"
    return f"between {least} and {most} {many}"


# výběr

def noun_phrase(selector: dict, plural: bool = False) -> str:
    """Výběr jako podstatné jméno: 'physical process named "Lending"', 'instrument links'

    Pole převzatá z pojmu sady (term) se nevypisují, stačí jméno pojmu
    """
    own = {}
    for key, value in selector.items():
        if key not in selector.get("_from_term", ()):
            own[key] = value
    kind = selector["kind"]
    words = adjectives(own) + [noun(selector, plural)]
    if "term" in selector:
        words.append(f'of the term "{selector["term"]}"')
    if "name" in own:
        words.append(f"named {or_list(own['name'])}")
    if "name_matches" in own:
        words.append(f'whose name matches "{own["name_matches"]}"')
    words += relation_phrases(own, plural)
    words += place_phrases(own, kind, plural)
    words += link_phrases(own)
    for key in ("has", "has_not"):
        if key in own:
            words.append(condition_phrase(own[key], kind, plural, negated=key == "has_not"))
    return " ".join(words)


def noun(selector: dict, plural: bool) -> str:
    if selector["kind"] != "link":
        return NOUN[selector["kind"]][plural]
    link = selector.get("link", "any")
    word = "link" if link == "any" else f"{link} link"
    return word + ("s" if plural else "")


def adjectives(own: dict) -> list[str]:
    words = []
    if "leaf" in own:
        words.append("leaf" if own["leaf"] else "non-leaf")
    for mark in MARKS:
        if mark in own:
            words.append(mark if own[mark] else f"non-{mark}")
    if "human" in own:
        words.append("human" if own["human"] else "non-human")
    for key in ("essence", "affiliation"):
        if key in own:
            words.append(own[key])
    return words


def relation_phrases(own: dict, plural: bool) -> list[str]:
    """Vztah k jiné věci (obecná věc, třída, celek, rozložený proces)"""
    be = "are" if plural else "is"
    phrases = []
    if "is_a" in own:
        special = "specializations" if plural else "a specialization"
        phrases.append(f"that {be} {or_list(own['is_a'])} or {special} of it")
    for key, word in (("instance_of", "instance"), ("part_of", "part"), ("feature_of", "feature"),
                      ("subprocess_of", "subprocess")):
        if key in own:
            many = "subprocesses" if word == "subprocess" else f"{word}s"
            phrases.append(f"that {be} {many if plural else article(word)} of {or_list(own[key])}")
    return phrases


def place_phrases(own: dict, kind: str, plural: bool) -> list[str]:
    """Místo v rozkladu procesu, role vlastnosti a OPD"""
    phrases = []
    if "position" in own:
        if plural:
            phrases.append(f"that are the {own['position']} subprocesses of their in-zooms")
        else:
            phrases.append(f"that is the {own['position']} subprocess of its in-zoom")
    if "parallel" in own:
        if own["parallel"]:
            verb = "run" if plural else "runs"
        else:
            verb = "do not run" if plural else "does not run"
        phrases.append(f"that {verb} in parallel with another subprocess")
    if "feature" in own:
        role = own["feature"]
        be = ("are" if plural else "is") + (" not" if role is False else "")
        if role in (True, False):
            role = "feature"
        phrases.append(f"that {be} {role}s of things" if plural else f"that {be} {article(role)} of a thing")
    if "in" in own:
        labels = "a leaf OPD" if own["in"] == ("leaf",) else " or ".join(own["in"])
        phrases.append(f"in {labels}" if kind == "link" else f"shown in {labels}")
    if "refinement" in own:
        phrases.append(f"that {REFINEMENTS[own['refinement']][plural]} a thing")
    return phrases


def link_phrases(own: dict) -> list[str]:
    """Objekt stavu a konce, stav a modifikátor vazby"""
    phrases = []
    if "of" in own:
        phrases.append(f"of {end_phrase(own['of'])}")
    ends = [f"whose {end} is {end_phrase(own[end])}" for end in ("object", "process") if end in own]
    if ends:
        phrases.append(" and ".join(ends))
    if "state" in own:
        phrases.append(f"at state {or_list(own['state'])}")
    if own.get("modifier") == "none":
        phrases.append("without a modifier")
    elif "modifier" in own:
        phrases.append(f"with the {own['modifier']} modifier")
    return phrases


def end_phrase(selector: dict) -> str:
    """Výběr, u kterého stačí jméno, když v něm nic jiného není"""
    if only_named(selector):
        return or_list(selector["name"])
    return article(noun_phrase(selector))


def only_named(selector: dict) -> bool:
    return set(selector) - {"_from_term"} == {"kind", "name"}


# podmínka (has, has_not)

def condition_phrase(condition: dict, kind: str, plural: bool, negated: bool) -> str:
    """'that consumes an object named "Request"', 'that has an initial state' """
    if "consists_of" in condition:
        verb = "consist of" if plural else "consists of"
        return f"that {verb} {how_many(condition['min'], condition['consists_of'], negated)}"
    if "link" in condition:
        verb = VERB[kind][condition["link"]]
        if plural:
            verb = plural_verb(verb)
        things = condition.get("with") or {"kind": other_kind(kind, condition["link"])}
        return f"that {verb} {how_many(condition['min'], things, negated)}"
    if "states_min" in condition or "state_marked" in condition:
        return some_state_phrase(condition, plural, negated)

    # vyjmenované stavy nebo vlastnosti
    if "exhibits" in condition:
        return f"that {verb_form('exhibit', 'exhibits', plural, negated)} {and_list(condition['exhibits'])}"
    have = verb_form("have", "has", plural, negated)
    for key, word in (("attributes", "attribute"), ("operations", "operation"), ("states", "state")):
        if key in condition:
            names = condition[key]
            return f"that {have} the {word}{'s' if len(names) > 1 else ''} {and_list(names)}"


def verb_form(many: str, one: str, plural: bool, negated: bool) -> str:
    if negated:
        return f"do not {many}" if plural else f"does not {many}"
    return many if plural else one


def how_many(least: int, things: dict, negated: bool) -> str:
    if negated:
        return f"no {noun_phrase(things)}"
    if least == 1:
        return article(noun_phrase(things))
    return f"at least {least} {noun_phrase(things, plural=True)}"


def some_state_phrase(condition: dict, plural: bool, negated: bool) -> str:
    have = "have" if plural else "has"
    if "state_marked" in condition:
        state = f"{condition['state_marked']} state"
        return f"that {have} no {state}" if negated else f"that {have} {article(state)}"
    least = condition["states_min"]
    if negated and least == 1:
        return f"that {have} no state"
    return f"that {verb_form('have', 'has', plural, negated)} at least {number(least, 'state', 'states')}"
