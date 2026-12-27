"""Kontrola výběru v doménovém pravidle: kterých věcí, vazeb, stavů nebo OPD se pravidlo týká

{kind: process, name: Lending} -> zkontrolovaný výběr s poli z pojmu sady (term)
- význam polí je ve spec.txt
- chyby zápisu se sbírají a hlásí všechny najednou (SpecError)
"""

from __future__ import annotations
import re
from .vocabulary import (
    FEATURE_ROLES, KINDS, LINK_CLASS, MARKS, PROCEDURAL, REFINEMENTS, THINGS,
    can_count, countable, is_word_of, names_of, other_kind)
from .wording import article

FIELDS = {
    "kind", "name", "name_matches", "term", "essence", "affiliation", "human", "is_a", "instance_of", "part_of",
    "feature_of", "subprocess_of", "position", "parallel", "feature", "in", "has", "has_not", "link", "object",
    "process", "state", "modifier", "of", "initial", "final", "default", "leaf", "refinement"}
UNSUPPORTED = {"source", "target"}      # konce strukturních vazeb, šablony je neumí
STATE_FIELDS = {"of", "initial", "final", "default"}
LINK_FIELDS = {"link", "object", "process", "state", "modifier"}
OPD_FIELDS = {"kind", "name", "leaf", "refinement", "term", "_from_term"}
RELATED = ("is_a", "instance_of", "part_of", "feature_of", "subprocess_of")     # jméno jiné věci
STATE_CONDITIONS = ("states", "states_min", "state_marked")
STRUCTURE_CONDITIONS = (*FEATURE_ROLES, "consists_of")


class SpecError(Exception):
    """Chyby v zápisu pravidla"""
    def __init__(self, problems: list[str]):
        super().__init__("; ".join(problems))
        self.problems = problems


def selector(written, where: str, terms: dict, implied: str | None = None, allowed=KINDS, nested: bool = False) -> dict:
    """Zkontrolovaný výběr

    implied = druh, který plyne z místa v pravidle (konec vazby)
    nested = výběr uvnitř podmínky (další podmínku mít nemůže)
    """
    if not isinstance(written, dict):
        raise SpecError([f"{where}: a selector is a mapping (kind, name, …)"])
    check = SelectorCheck(written, where, terms, nested)
    check.known_fields()
    check.term()
    check.kind_of(implied, allowed)
    check.names()
    check.properties()
    check.related()
    check.place()
    check.opds()
    check.conditions()
    check.fields_of_kind()
    check.state_fields()
    check.link_fields()
    if check.problems:
        raise SpecError(check.problems)
    return check.fields


class SelectorCheck:
    """Kontrola jednoho výběru, metody se volají v pořadí, ve kterém se chyby hlásí"""

    def __init__(self, written: dict, where: str, terms: dict, nested: bool):
        self.written = written
        self.where = where
        self.terms = terms
        self.nested = nested
        self.fields = dict(written)     # výsledek
        self.kind = None
        self.problems = []

    def problem(self, text: str) -> None:
        self.problems.append(f"{self.where}: {text}")

    def inner(self, key: str, make) -> None:
        """Výběr nebo podmínka uvnitř pole key"""
        try:
            self.fields[key] = make()
        except SpecError as error:
            self.problems += error.problems

    def known_fields(self) -> None:
        unknown = sorted(set(self.written) - FIELDS - UNSUPPORTED)
        unsupported = sorted(set(self.written) & UNSUPPORTED)
        if unknown:
            self.problem(f"unknown field(s) {', '.join(unknown)} (known: {', '.join(sorted(FIELDS))})")
        if unsupported:
            self.problem(f"{', '.join(unsupported)} not supported by the templates (write the rule as a shape)")

    def term(self) -> None:
        """Doplní pole z pojmu sady"""
        if "term" not in self.written:
            return
        name = self.written["term"]
        if not isinstance(name, str) or name not in self.terms:
            known = f"terms: {', '.join(sorted(self.terms))}" if self.terms else "the set has no terms"
            self.problem(f'term: "{name}" is not a term of the set ({known})')
            return
        term = self.terms[name]
        twice = sorted(key for key in term if key in self.written and key != "kind")
        if twice:
            self.problem(f'{", ".join(twice)} given both here and in the term "{name}"')
        if "kind" in self.written and self.written["kind"] != term["kind"]:
            self.problem(f'kind {self.written["kind"]}, but the term "{name}" is of kind {term["kind"]}')
        self.fields = {**term, **self.written}
        self.fields["_from_term"] = tuple(key for key in term if key not in self.written)

    def kind_of(self, implied: str | None, allowed) -> None:
        kind = self.fields.get("kind", implied)
        if kind is None:
            self.problem(f"kind is required ({', '.join(allowed)})")
        elif kind not in allowed:
            self.problem(f"kind {kind!r} is not possible here ({', '.join(allowed)})")
        elif implied and kind != implied:
            self.problem(f"kind {kind}, but this end of the link is {article(implied)}")
        self.kind = self.fields["kind"] = kind

    def names(self) -> None:
        if "name" in self.fields:
            names = names_of(self.fields["name"])
            if names is None:
                self.problem("name: a name or a list of names")
            else:
                self.fields["name"] = names
        if "name_matches" in self.fields:
            self.problems += regex_problems(self.fields["name_matches"], f"{self.where}: name_matches")

    def properties(self) -> None:
        for key, values in (("essence", ("physical", "informatical")), ("affiliation", ("systemic", "environmental"))):
            if key in self.fields and self.fields[key] not in values:
                self.problem(f"{key}: {' or '.join(values)}, not {self.fields[key]!r}")
        if "human" in self.fields:
            if not isinstance(self.fields["human"], bool):
                self.problem("human: true or false")
            elif self.kind != "object":
                self.problem("human: only for objects (the list of humans names objects)")

    def related(self) -> None:
        """Pole se jménem jiné věci (is_a, part_of...)"""
        for key in RELATED:
            if key not in self.fields:
                continue
            names = names_of(self.fields[key])
            if names is None:
                self.problem(f"{key}: a name or a list of names")
            elif self.kind not in THINGS:
                self.problem(f"{key}: only for kind process, object or thing")
            elif key == "subprocess_of" and self.kind != "process":
                self.problem("subprocess_of: only for kind process")
            else:
                self.fields[key] = names

    def place(self) -> None:
        """Místo v rozkladu procesu (position, parallel) a role vlastnosti (feature)"""
        fields = self.fields
        if "position" in fields and (self.kind != "process" or fields["position"] not in ("first", "last")):
            self.problem("position: first or last, only for kind process")
        if "parallel" in fields:
            if self.kind != "process" or not isinstance(fields["parallel"], bool):
                self.problem("parallel: true or false, only for kind process")
            elif fields["parallel"] and self.nested:
                self.problem("parallel: true is not supported inside a condition")
        roles = (True, False, "attribute", "operation")
        if "feature" in fields and (self.kind not in THINGS or fields["feature"] not in roles):
            self.problem("feature: true, false, attribute or operation, only for kind process, object or thing")

    def opds(self) -> None:
        if "in" not in self.fields:
            return
        labels = names_of(self.fields["in"])
        if labels is None:
            self.problem("in: an OPD label (SD, SD1, …), a list of labels, or leaf")
        elif "leaf" in labels and len(labels) > 1:
            self.problem("in: either leaf or OPD labels")
        elif self.kind not in (*THINGS, "link"):
            self.problem("in: only for kind process, object, thing or link")
        else:
            self.fields["in"] = labels

    def conditions(self) -> None:
        for key in ("has", "has_not"):
            if key not in self.fields:
                continue
            if self.nested:
                self.problem(f"{key}: a condition inside a condition is not supported")
            else:
                self.inner(key, lambda: condition(self.fields[key], self.kind, f"{self.where} {key}", self.terms,
                                                  negated=key == "has_not"))

    def fields_of_kind(self) -> None:
        """Pole, která u tohoto druhu být nemůžou"""
        fields = self.fields
        if self.kind == "model" and set(fields) - {"kind", "_from_term"}:
            self.problem("kind model has no other fields")
        if self.kind == "opd" and set(fields) - OPD_FIELDS:
            self.problem("kind opd has only name (its label: SD, SD1, …), leaf and refinement")
        if "leaf" in fields and (self.kind != "opd" or not isinstance(fields["leaf"], bool)):
            self.problem("leaf: true or false, only for kind opd")
        if "refinement" in fields and (self.kind != "opd" or not is_word_of(fields["refinement"], REFINEMENTS)):
            self.problem("refinement: in-zooming, unfolding or any, only for kind opd")
        of_link = sorted(set(fields) & LINK_FIELDS)
        if of_link and self.kind != "link":
            self.problem(f"{', '.join(of_link)} only for kind link")
        if self.kind == "link" and "modifier" in fields and fields["modifier"] not in ("event", "condition", "none"):
            self.problem(f"modifier: event, condition or none, not {fields['modifier']!r}")
        of_state = sorted(set(fields) & STATE_FIELDS)
        if of_state and self.kind != "state":
            self.problem(f"{', '.join(of_state)} only for kind state")

    def state_fields(self) -> None:
        if self.kind != "state":
            return
        for mark in MARKS:
            if mark in self.fields and not isinstance(self.fields[mark], bool):
                self.problem(f"{mark}: true or false")
        if "of" in self.fields:
            owner = with_kind(self.fields["of"], "thing")
            self.inner("of", lambda: selector(owner, f"{self.where} of", self.terms, allowed=("object", "thing"),
                                              nested=self.nested))

    def link_fields(self) -> None:
        if self.kind != "link":
            return
        if "state" in self.fields:
            states = names_of(self.fields["state"])
            if states is None:
                self.problem("state: a state name or a list of names")
            elif not is_word_of(self.fields.get("link", "any"), PROCEDURAL):
                self.problem("state: only for procedural links")
            else:
                self.fields["state"] = states
        link = self.fields.setdefault("link", "any")
        if not is_word_of(link, LINK_CLASS):
            self.problem(f"link: one of {', '.join(LINK_CLASS)}, not {link!r}")
        for end in ("object", "process"):
            if end not in self.fields:
                continue
            if not is_word_of(link, PROCEDURAL):
                self.problem(f"{end}: only for procedural links (a {link} link has no {end} end)")
            else:
                self.inner(end, lambda: selector(self.fields[end], f"{self.where} {end}", self.terms, implied=end,
                                                 nested=self.nested))


def with_kind(written, kind: str):
    """Výběr s druhem, když v něm není napsaný"""
    return {"kind": kind, **written} if isinstance(written, dict) else written


def regex_problems(pattern, where: str) -> list[str]:
    if not isinstance(pattern, str) or not pattern:
        return [f"{where}: a regular expression (text)"]
    try:
        re.compile(pattern)
    except re.error as error:
        return [f"{where}: not a valid regular expression ({error})"]
    return []


def whole_number(value, where: str, problems: list[str], least: int = 0) -> int | None:
    """Celé číslo z pravidla (None = není zadané nebo je špatně)"""
    if value is None:
        return None
    if isinstance(value, bool) or not isinstance(value, int) or value < least:
        problems.append(f"{where}: a whole number{' of 1 or more' if least else ''}")
        return None
    return value


# podmínka výběru (has, has_not)

def condition(written, kind: str, where: str, terms: dict, negated: bool) -> dict:
    """Zkontrolovaná podmínka: vazba, stavy nebo struktura"""
    if isinstance(written, dict):
        if set(written) & set(STRUCTURE_CONDITIONS):
            return structure_condition(written, kind, where, terms)
        if set(written) & set(STATE_CONDITIONS):
            return state_condition(written, kind, where)
        if "link" in written:
            return link_condition(written, kind, where, terms, negated)
    raise SpecError([f"{where}: a link condition {{link: K, with: <selector>, min: n}} or a state condition "
                     "{states: [names]}, {states_min: n}, {state_marked: initial}"])


def link_condition(written: dict, kind: str, where: str, terms: dict, negated: bool) -> dict:
    if kind not in ("process", "object"):
        raise SpecError([f"{where}: a link condition only for kind process or object"])
    link = written["link"]
    problems = []
    unknown = sorted(set(written) - {"link", "with", "min"})
    if unknown:
        problems.append(f"{where}: unknown field(s) {', '.join(unknown)} (known: link, with, min)")
    if not can_count(kind, link):
        problems.append(f"{where}: link: {link!r} is not possible in a condition of {article(kind)} "
                        f"(possible: {countable(kind)})")
    checked = {"link": link, "min": 1}
    if "min" in written and negated:
        problems.append(f"{where}: has_not has no min (it means: no such link at all)")
    elif "min" in written:
        checked["min"] = whole_number(written["min"], f"{where} min", problems, least=1) or 1
    if "with" in written:
        try:
            checked["with"] = selector(written["with"], f"{where} with", terms, implied=other_kind(kind, link),
                                       nested=True)
        except SpecError as error:
            problems += error.problems
    if problems:
        raise SpecError(problems)
    return checked


def state_condition(written: dict, kind: str, where: str) -> dict:
    problems = []
    given = [key for key in STATE_CONDITIONS if key in written]
    if len(given) != 1 or set(written) - set(STATE_CONDITIONS):
        problems.append(f"{where}: one state condition: states, states_min or state_marked")
    if kind not in ("object", "thing"):
        problems.append(f"{where}: a state condition only for kind object or thing (an attribute is a thing)")
    if problems:
        raise SpecError(problems)

    key = given[0]
    value = written[key]
    if key == "states":
        value = names_of(value)
        if value is None:
            problems.append(f"{where}: states: a state name or a list of names")
    elif key == "states_min":
        if value is None:
            problems.append(f"{where} states_min: a whole number of 1 or more")
        value = whole_number(value, f"{where} states_min", problems, least=1)
    elif not is_word_of(value, MARKS):
        problems.append(f"{where}: state_marked: initial, final or default, not {value!r}")
    if problems:
        raise SpecError(problems)
    return {key: value}


def structure_condition(written: dict, kind: str, where: str, terms: dict) -> dict:
    problems = []
    given = [key for key in STRUCTURE_CONDITIONS if key in written]
    extra = set(written) - set(STRUCTURE_CONDITIONS)
    if given == ["consists_of"]:
        extra.discard("min")
    if len(given) != 1 or extra:
        problems.append(f"{where}: one structure condition: exhibits, attributes, operations or consists_of (with min)")
    if kind not in THINGS:
        problems.append(f"{where}: a structure condition only for kind process, object or thing")
    if problems:
        raise SpecError(problems)

    key = given[0]
    if key in FEATURE_ROLES:
        names = names_of(written[key])
        if names is None:
            raise SpecError([f"{where}: {key}: a feature name or a list of names"])
        return {key: names}
    part = selector(with_kind(written[key], "thing"), f"{where} consists_of", terms, allowed=THINGS, nested=True)
    least = 1
    if "min" in written:
        least = whole_number(written["min"], f"{where} min", problems, least=1) or 1
    if problems:
        raise SpecError(problems)
    return {"consists_of": part, "min": least}
