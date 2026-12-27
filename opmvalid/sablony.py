"""Šablony doménových pravidel: zápis pravidla (spec) -> tvar SHACL, znění a texty hlášení

spec:
  for:  <výběr>     koho se pravidlo týká
  must: <omezení> nebo must_not: exist

- význam všech polí je ve spec.txt
- jedna funkce = jedna šablona, stejný zápis dá vždycky stejný tvar
- výběr kontroluje selectors.py, na SHACL a SPARQL ho převádí patterns.py, větu z něj skládá wording.py
"""

from __future__ import annotations
import re
from dataclasses import dataclass
from pathlib import Path
from .patterns import (
    ANCESTORS, PARTS, class_of, core, core_node, has_value, inverse, linked, literal, literals, long_literal,
    parts_of, prop, role_path, some_value, sparql, states_of, whole)
from .selectors import SpecError, regex_problems, selector, whole_number, with_kind
from .vocabulary import (
    EXAMPLE, FEATURE_ROLES, LINK_CLASS, MARKS, NOUN, ROLE, THINGS, VERB,
    can_count, countable, is_word_of, link_label, names_of, other_kind)
from .wording import (
    and_list, article, escaped, lower_first, noun_phrase, number, only_named, only_verb, or_list, quantity)

SPEC_TEXT = (Path(__file__).resolve().parent / "spec.txt").read_text(encoding="utf-8")
SEVERITY = {"E": "sh:Violation", "W": "sh:Warning", "I": "sh:Info"}

NAME_RULES = ("name_matches", "name_words_max", "name_starts_with")
STATE_RULES = ("states", "states_only", "states_min", "states_max", "state_marked")
STRUCTURE_RULES = ("exhibits", "attributes", "operations", "exhibits_only", "consists_of", "consists_only", "is_a",
                   "instance_of")
TRANSITION_RULES = ("entered", "left", "entered_only", "left_only")
FLOW_USES = ("consumption", "instrument", "agent")      # vazby, které objekt používají (effect hlídá norma)

# pořadí v rozkladu: kdy ?value pravidlo porušuje (_o = krok věci, _vo = krok ?value)
ORDER = {
    "before": "?this_o >= ?this_vo",
    "after": "?this_o <= ?this_vo",
    "first": "?this_vo <= ?this_o",
    "last": "?this_vo >= ?this_o",
}
# porovnání dvou počtů: znaménko a slova
COMPARE = {
    "more_than": (">", "more", "than"),
    "fewer_than": ("<", "fewer", "than"),
    "as_many_as": ("=", "as many", "as"),
    "at_least_as_many_as": (">=", "at least as many", "as"),
    "at_most_as_many_as": ("<=", "at most as many", "as"),
}
# jak proces do stavu ?this vstoupí nebo ho opustí, a totéž slovy
TRANSITION = {
    "entered": (
        "{ ?this_l a opm:ChangeLink ; opm:toState ?this } UNION { ?this_l a opm:ResultLink ; opm:state ?this } "
        "UNION { ?this_l a opm:ResultLink ; opm:object ?this_lo . "
        "?this opm:isInitial true ; opm:stateOf ?this_lo . "
        "OPTIONAL { ?this_l opm:state ?this_ls } FILTER (!BOUND(?this_ls)) }",
        "a change to it, or a result in it; a result without a state enters the initial state"),
    "left": (
        "{ ?this_l a opm:ChangeLink ; opm:fromState ?this } UNION { ?this_l a opm:ConsumptionLink ; opm:state ?this } "
        "UNION { ?this_l a opm:ConsumptionLink ; opm:object ?this_lo . ?this opm:stateOf ?this_lo . "
        "OPTIONAL { ?this_l opm:state ?this_ls } FILTER (!BOUND(?this_ls)) }",
        "a change from it, or a consumption in it or without a state"),
}
REFINED = {"in-zoomed": ("opm:InZoom", "in-zooming"), "unfolded": ("opm:Unfold", "unfolding")}
# funkce SPARQL a sloveso (jednotné a množné číslo)
NAME_RELATIONS = {
    "name_contains_name_of": ("CONTAINS", "contains", "contain"),
    "name_starts_with_name_of": ("STRSTARTS", "starts with", "start with"),
    "name_ends_with_name_of": ("STRENDS", "ends with", "end with"),
}
RELATED_THING = {
    "exhibitor": ("?this_r opm:hasFeature ?this .", "the thing that exhibits it"),
    "whole": ("?this_r opm:hasPart ?this .", "the thing it is a part of"),
    "general": ("?this opm:specializes ?this_r .", "its general"),
    "zoomed": ("?this opm:subprocessOf ?this_r .", "the process it is a subprocess of"),
}
SIMILAR = {"final_s": "a final s (or es)", "case": "letter case"}
LONGEST_CYCLE = 5


@dataclass
class Compiled:
    """Přeložené pravidlo"""
    shape: str      # turtle, prefixy má domena.HEADER
    reading: str
    message: str        # s místy pro hodnoty z messages.context ({thing}, {sentence})
    hint: str | None
    absence: object     # kdy se nález potlačí: True, jména, "any" (nečitelná věta), () = nikdy
    template: str
    needs_paragraphs: bool = False      # potřebuje odstavce OPD
    needs_zoom: object = ()     # True = nějaký rozklad procesu, jména = rozklad těchto procesů
    kinds: frozenset = frozenset()      # druhy věcí ve výběrech


@dataclass
class Rule:
    """Pravidlo při překladu"""
    id: str
    focus: dict     # zkontrolovaný výběr z pole for
    must: dict
    terms: dict
    severity: str

    @property
    def kind(self) -> str:
        return self.focus["kind"]

    @property
    def who(self) -> str:
        return noun_phrase(self.focus)

    @property
    def thing(self) -> str:
        """Začátek hlášení: Process "{thing}" """
        return f'{self.kind.capitalize()} "{{thing}}"'

    def select(self, key: str, value, **options) -> dict:
        """Zkontrolovaný výběr z pole must"""
        return selector(value, f"must {key}", self.terms, **options)

    def by_core(self, template: str, constraints: list[str], **texts) -> Compiled:
        """Pravidlo jako omezení SHACL Core, další pole výběru jsou podmínka pravidla"""
        conditions = core(self.focus)
        if conditions:
            constraints = [f"sh:or ( [ sh:not [ {' ; '.join(conditions)} ] ] [ {' ; '.join(constraints)} ] )"]
        return self.compiled(template, constraints, **texts)

    def by_query(self, template: str, query: str, **texts) -> Compiled:
        """Pravidlo jako dotaz SPARQL, výsledek dotazu = nález"""
        constraint = f"sh:sparql [ sh:prefixes opms:prefixes ; sh:select {long_literal(query)} ]"
        return self.compiled(template, [constraint], **texts)

    def compiled(self, template: str, constraints: list[str], reading: str, finding: str, hint: str | None,
                 absence=()) -> Compiled:
        lines = [f'dom:{self.id} a sh:NodeShape ; opm:rule "{self.id}" ;', f"sh:targetClass {class_of(self.focus)} ;"]
        lines += [f"{constraint} ;" for constraint in constraints]
        lines.append(f"sh:severity {SEVERITY[self.severity]} ; sh:message {literal(reading)} .")
        message = f"{finding}; domain rule {self.id}: {escaped(lower_first(reading[:-1]))}."
        return Compiled("\n    ".join(lines) + "\n", reading, message, hint, absence, template)

    def query(self, variables: str, patterns: list[str], *after: str) -> str:
        """Dotaz SPARQL, který hledá porušení u věcí pravidla"""
        return query(variables, sparql(self.focus, "this") + patterns, *after)


def query(variables: str, patterns: list[str], *after: str) -> str:
    lines = ["", f"SELECT {variables} WHERE {{"]
    lines += [f"    {pattern}" for pattern in patterns]
    lines += ["}", *after]
    return "\n        ".join(lines)


# společné kontroly a texty

def unknown_fields(must: dict, allowed, known=None) -> list[str]:
    unknown = sorted(set(must) - set(allowed))
    if not unknown:
        return []
    return [f"must: unknown field(s) {', '.join(unknown)} (known: {', '.join(known or allowed)})"]


def stop_on(problems: list[str]) -> None:
    if problems:
        raise SpecError(problems)


def bounds(must: dict, problems: list[str]) -> tuple:
    """(nejmíň, nejvýš), None = bez meze (bez min a max platí nejmíň 1)"""
    least = whole_number(must.get("min"), "min", problems)
    most = whole_number(must.get("max"), "max", problems)
    if must.get("min") is None and must.get("max") is None:
        least = 1
    if least is not None and most is not None and least > most:
        problems.append(f"min {least} is greater than max {most}")
    if least == 0 and most is None:
        problems.append("min 0 without max sets no limit")
    return least or None, most


def limits(least: int | None, most: int | None, name: str = "Count") -> list[str]:
    """Meze pro SHACL (sh:minCount, sh:maxCount)"""
    out = []
    if least:
        out.append(f"sh:min{name} {least}")
    if most is not None:
        out.append(f"sh:max{name} {most}")
    return out


def count_of_selected(path: str, picked: dict, least: int | None, most: int | None) -> str:
    """Omezení počtu hodnot cesty, které patří do výběru"""
    counts = [limit.replace("sh:m", "sh:qualifiedM") for limit in limits(least, most)]
    return prop(path, f"sh:qualifiedValueShape [ {core_node(picked)} ]", *counts)


def outside(var: str, least: int | None, most: int | None) -> tuple:
    """Počet různých ?var a podmínka HAVING, že je mimo meze"""
    count = f"COUNT(DISTINCT ?{var})"
    tests = []
    if least:
        tests.append(f"{count} < {least}")
    if most is not None:
        tests.append(f"{count} > {most}")
    return count, f"HAVING ({' || '.join(tests)})"


def count_finding(verb: str, picked: dict, least: int | None, most: int | None, some: str) -> str | None:
    """Co je špatně s počtem (some = "a" nebo "at least one"), None = dvě meze"""
    one = escaped(noun_phrase(picked))
    many = escaped(noun_phrase(picked, plural=True))
    if most is None:
        return f"{verb} no {one}" if least == 1 else f"{verb} fewer than {least} {many}"
    if least is None:
        if most:
            return f"{verb} more than {number(most, one, many)}"
        return f"{verb} {article(one)}" if some == "a" else f"{verb} {some} {one}"
    return None


def until(most: int) -> str:
    """Konec rady, kolik věcí může zůstat"""
    if not most:
        return "."
    return " until at most one remains." if most == 1 else f" until at most {most} remain."


# vazby (link)

def link_rule(rule: Rule) -> Compiled:
    """Počet vazeb procesu nebo objektu (min, max, with), nebo s kým jen smějí být (only)"""
    must, kind, link = rule.must, rule.kind, rule.must["link"]
    problems = unknown_fields(must, ("link", "min", "max", "with", "only"))
    if kind not in ("process", "object"):
        problems.append("must link: counts the links of a process or an object (for kind process or object)")
    elif not can_count(kind, link):
        problems.append(f"must link: {link!r} cannot be counted for {article(kind)} (possible: {countable(kind)}; "
                        "a change link is also an effect link)")
    if "with" in must and "only" in must:
        problems.append("must: either with or only, not both")
    if "only" in must and ("min" in must or "max" in must):
        problems.append("must: only has no min and max")
    stop_on(problems)

    least, most = (None, None) if "only" in must else bounds(must, problems)
    picked = None
    for key in ("with", "only"):
        if key in must:
            # only je ve SPARQL zápor, podmínka v něm být nemůže
            nested = key == "only" and link not in ROLE
            try:
                picked = rule.select(key, must[key], implied=other_kind(kind, link), nested=nested)
            except SpecError as error:
                problems += error.problems
    stop_on(problems)
    if "only" in must:
        return link_only(rule, link, picked)
    return link_count(rule, link, picked, least, most)


def link_only(rule: Rule, link: str, picked: dict) -> Compiled:
    verb = VERB[rule.kind][link]
    label = link_label(link)
    allowed = noun_phrase(picked, plural=True)
    reading = f"Every {rule.who} {only_verb(verb)} {allowed} ({label})."
    hint = f'Remove the {label}s of "{{thing}}" to other things than {escaped(allowed)}.'
    if link in ROLE:
        constraint = prop(role_path(rule.kind, link), f"sh:node [ {core_node(picked)} ]")
        finding = f"{rule.thing} {verb} {article(other_kind(rule.kind, link))} that the rule does not allow"
        return rule.by_core("link only", [constraint], reading=reading, finding=finding, hint=hint)
    query = rule.query("DISTINCT $this ?value", [
        linked(rule.kind, link, "this", "value", "this_k"),
        f"FILTER NOT EXISTS {{ {' '.join(sparql(picked, 'value'))} }}",
    ])
    finding = f'{rule.thing} {verb} "{{value}}", which the rule does not allow'
    return rule.by_query("link only", query, reading=reading, finding=finding, hint=hint)


def link_count(rule: Rule, link: str, picked: dict | None, least: int | None, most: int | None) -> Compiled:
    verb = VERB[rule.kind][link]
    label = link_label(link)
    things = picked or {"kind": other_kind(rule.kind, link)}
    finding = count_finding(verb, things, least, most, "at least one") or f"has a number of {label}s outside the rule"
    if most is None:
        hint = f'Add a sentence "{example(rule.kind, link, picked)}", or remove the {rule.kind}.'
    elif least is None:
        hint = f'Remove {label}s of "{{thing}}"{until(most)}'
    else:
        hint = f'Add or remove {label}s of "{{thing}}".'
    texts = {
        "reading": f"Every {rule.who} {verb} {quantity(least, most, things)} ({label}).",
        "finding": f"{rule.thing} {finding}",
        "hint": hint,
        "absence": True if least else (),
    }
    if link in ROLE:
        path = role_path(rule.kind, link)
        if picked:
            return rule.by_core("link count", [count_of_selected(path, picked, least, most)], **texts)
        return rule.by_core("link count", [prop(path, *limits(least, most))], **texts)
    found = [linked(rule.kind, link, "this", "this_o", "this_k")]
    if picked:
        found += sparql(picked, "this_o")
    count, having = outside("this_o", least, most)
    query = rule.query(f"$this ({count} AS ?value)", [f"OPTIONAL {{ {' '.join(found)} }}"], "GROUP BY $this", having)
    return rule.by_query("link count", query, **texts)


def example(kind: str, link: str, picked: dict | None) -> str:
    """Věta do rady, s jménem z pravidla, když je jen jedno"""
    sentence = EXAMPLE[kind][link]
    if picked and only_named(picked) and len(picked["name"]) == 1:
        name = escaped(picked["name"][0])
        sentence = sentence.replace("<Object>", name).replace("<Process>", name)
    return sentence


# pořadí a tok objektů v rozkladu procesu

def order_rule(rule: Rule) -> Compiled:
    """Pořadí podprocesů (before, after, first, last), souběžné mají stejný krok"""
    given = [key for key in ORDER if key in rule.must]
    problems = []
    if len(given) != 1 or set(rule.must) - set(ORDER):
        problems.append("must: one order constraint: before, after, first or last")
    if rule.kind != "process":
        problems.append("must order: for kind process (a subprocess of an in-zoom)")
    stop_on(problems)

    key = given[0]
    patterns = [
        "?this opm:subprocessOf ?this_z ; opm:stepOrder ?this_o .",
        "?value opm:subprocessOf ?this_z ; opm:stepOrder ?this_vo .",
    ]
    if key in ("before", "after"):
        other = rule.select(key, with_kind(rule.must[key], "process"), allowed=("process",))
        patterns += sparql(other, "value")
        reading = f"Every {rule.who} comes {key} every {noun_phrase(other)} of the same in-zoom."
        finding = f'{rule.thing} does not come {key} "{{value}}" in their in-zoom'
    else:
        if rule.must[key] is not True:
            raise SpecError([f"must {key}: true"])
        side = "before" if key == "first" else "after"
        reading = f"Every {rule.who} is the {key} subprocess of its in-zoom."
        finding = f'{rule.thing} is not the {key} subprocess: "{{value}}" comes {side} it or in parallel'
    patterns.append(f"FILTER (?value != ?this && {ORDER[key]})")
    return rule.by_query("order", rule.query("DISTINCT $this ?value", patterns), reading=reading, finding=finding,
                         hint='Change the order of the in-zoom ("... zooms into ..., in that sequence.").')


def flow_rule(rule: Rule) -> Compiled:
    """Podproces nepoužije objekt, který vytvoří až pozdější nebo souběžný podproces (no_use_before_yield)"""
    problems = []
    if set(rule.must) != {"no_use_before_yield"}:
        problems.append("must: no_use_before_yield alone")
    if rule.kind != "process":
        problems.append("must no_use_before_yield: for kind process (a subprocess of an in-zoom)")
    value = rule.must["no_use_before_yield"]
    wanted = FLOW_USES if value is True else names_of(value)
    if wanted is None or not set(wanted) <= set(FLOW_USES):
        note = " (an effect before a later yield: the norm reports it)" if wanted and "effect" in wanted else ""
        problems.append(f"must no_use_before_yield: true, or link kinds of {', '.join(FLOW_USES)}{note}")
    stop_on(problems)

    uses = [link for link in FLOW_USES if link in wanted]
    verbs = [VERB["process"][link] for link in uses]
    verb = verbs[0] if len(verbs) == 1 else ", ".join(verbs[:-1]) + " or " + verbs[-1]
    query = rule.query("DISTINCT $this ?value", [
        "?this opm:subprocessOf ?this_z ; opm:stepOrder ?this_o .",
        "?this_use opm:process ?this ; opm:object ?value ; a ?this_usek .",
        f"FILTER (?this_usek IN ({', '.join(f'opm:{LINK_CLASS[link]}' for link in uses)}))",
        'FILTER NOT EXISTS { ?this_use opm:modifier "condition" }',
        "?this_res a opm:ResultLink ; opm:object ?value ; opm:process ?this_maker .",
        "?this_maker opm:subprocessOf ?this_z ; opm:stepOrder ?this_makero .",
        "FILTER (?this_maker != ?this && ?this_makero >= ?this_o)",
    ])
    return rule.by_query(
        "flow", query,
        reading=f"Every {rule.who} {verb} no object that a later or parallel subprocess of its in-zoom yields.",
        finding=f'{rule.thing} {verb if len(uses) == 1 else "uses"} "{{value}}", which a later or parallel subprocess '
                "of its in-zoom yields",
        hint='Put the subprocess that yields "{value}" before "{thing}" ("... zooms into ..., in that sequence."), '
             "or give the two objects different names.")


# porovnání dvou počtů

def compare_rule(rule: Rule) -> Compiled:
    """Dva počty proti sobě: vazby věci (link), věci v modelu (exists) nebo v OPD (shows)"""
    keys = [key for key in COMPARE if key in rule.must]
    bases = [base for base in ("link", "exists", "shows") if base in rule.must]
    if len(keys) != 1 or len(bases) != 1 or len(rule.must) != 2:
        raise SpecError([f"must: a comparison is link, exists or shows with one of {', '.join(COMPARE)} "
                         "(no min, max, with, only)"])
    if bases[0] == "link":
        return compare_links(rule, keys[0])
    return compare_things(rule, bases[0], keys[0])


def compare_links(rule: Rule, key: str) -> Compiled:
    kind = rule.kind
    links = [rule.must["link"], rule.must[key]]
    if kind not in ("process", "object"):
        raise SpecError([f"must link with {key}: for kind process or object"])
    stop_on([f"must: {link!r} cannot be counted for {article(kind)} (possible: {countable(kind)})"
             for link in links if not isinstance(link, str) or not can_count(kind, link)])
    _, more, than = COMPARE[key]
    labels = [f"{link_label(link)}s" for link in links]
    things = noun_phrase({"kind": other_kind(kind, links[0])}, plural=True)
    query = compare_query(rule, key, linked(kind, links[0], "this", "this_a", "this_ka"),
                          linked(kind, links[1], "this", "this_b", "this_kb"), [f"by {label}" for label in labels])
    return rule.by_query(
        "compare", query,
        reading=f"Every {rule.who} {VERB[kind][links[0]]} {more} {things} {than} it {VERB[kind][links[1]]} "
                f"({' and '.join(labels)}).",
        finding=f"{rule.thing} does not meet the rule ({{value}})",
        hint=f'Add or remove {" or ".join(labels)} of "{{thing}}".',
        absence=True)


def compare_things(rule: Rule, base: str, key: str) -> Compiled:
    """Věci dvou výběrů v celém modelu (exists) nebo v jednom OPD (shows)"""
    in_opd = base == "shows"
    problems = []
    if base == "exists" and rule.kind != "model":
        problems.append(f"must exists with {key}: for kind model")
    if in_opd and rule.kind != "opd":
        problems.append(f"must shows with {key}: for kind opd")
    allowed = THINGS if in_opd else (*THINGS, "state", "opd")
    picked = []
    for field in (base, key):
        value = with_kind(rule.must[field], "thing") if in_opd else rule.must[field]
        try:
            picked.append(rule.select(field, value, allowed=allowed))
        except SpecError as error:
            problems += error.problems
    stop_on(problems)

    patterns = []
    for things, var in zip(picked, ("this_a", "this_b")):
        found = sparql(things, var)
        if in_opd:
            found.append(f"?{var} opm:shownIn ?this .")
        patterns.append(" ".join(found))
    _, more, than = COMPARE[key]
    first, second = [noun_phrase(things, plural=True) for things in picked]
    if in_opd:
        reading = f"Every {rule.who} shows {more} {first} {than} {second}."
        finding = 'OPD "{opd}" does not meet the rule ({value})'
        hint = f'Change the {escaped(first)} or {escaped(second)} shown in "{{opd}}".'
    else:
        reading = f"The model contains {more} {first} {than} {second}."
        finding = "The model does not meet the rule ({value})"
        hint = f"Add or remove {escaped(first)} or {escaped(second)}."
    return rule.by_query("compare", compare_query(rule, key, *patterns, [first, second]), reading=reading,
                         finding=finding, hint=hint, absence="any")


def compare_query(rule: Rule, key: str, first: str, second: str, words: list[str]) -> str:
    """Počty ?this_a a ?this_b, ?value = oba počty slovy"""
    a, b = "COUNT(DISTINCT ?this_a)", "COUNT(DISTINCT ?this_b)"
    value = f"CONCAT(STR({a}), {literal(f' {words[0]}, ')}, STR({b}), {literal(f' {words[1]}')})"
    return rule.query(f"$this ({value} AS ?value)", [f"OPTIONAL {{ {first} }}", f"OPTIONAL {{ {second} }}"],
                      "GROUP BY $this", f"HAVING (!({a} {COMPARE[key][0]} {b}))")


# přechody stavů

def transition_rule(rule: Rule) -> Compiled:
    """Do stavu vstoupí nebo ho opustí nějaký proces (entered, left), nebo jen procesy výběru (_only)"""
    given = [key for key in TRANSITION_RULES if key in rule.must]
    problems = []
    if len(given) != 1 or set(rule.must) - set(TRANSITION_RULES):
        problems.append("must: one of entered, left, entered_only, left_only")
    if rule.kind != "state":
        problems.append("must entered / left: for kind state (a declared state)")
    stop_on(problems)

    key = given[0]
    value = rule.must[key]
    way = key.removesuffix("_only")
    only = key.endswith("_only")
    if not only and value is True:
        return some_transition(rule, way, None)
    if not isinstance(value, dict):
        raise SpecError([f"must {key}: {'a selector of processes' if only else 'true or a selector of processes'}"])
    processes = rule.select(key, with_kind(value, "process"), allowed=("process",), nested=only)
    if only:
        return only_transition(rule, way, processes)
    return some_transition(rule, way, processes)


def only_transition(rule: Rule, way: str, processes: dict) -> Compiled:
    pattern, explained = TRANSITION[way]
    allowed = noun_phrase(processes, plural=True)
    query = rule.query("DISTINCT $this ?value", [
        pattern,
        "?this_l opm:process ?value .",
        f"FILTER NOT EXISTS {{ {' '.join(sparql(processes, 'value'))} }}",
    ])
    side = "to" if way == "entered" else "from"
    return rule.by_query(
        "transition", query,
        reading=f"Every {rule.who} is {way} only by {allowed} ({explained}).",
        finding=f'State "{{state}}" of "{{object}}" is {way} by "{{value}}", which the rule does not allow',
        hint=f'Let only {escaped(allowed)} change "{{object}}" {side} "{{state}}".')


def some_transition(rule: Rule, way: str, processes: dict | None) -> Compiled:
    pattern, explained = TRANSITION[way]
    found = [pattern, "?this_l opm:process ?this_p ."]
    process, someone = "process", "at least one process"
    if processes:
        found += sparql(processes, "this_p")
        process = noun_phrase(processes)
        someone = article(process)
    count, having = outside("this_p", 1, None)
    query = rule.query(f"$this ({count} AS ?value)", [f"OPTIONAL {{ {' '.join(found)} }}"], "GROUP BY $this", having)
    if way == "entered":
        sentences = '"<Process> changes {object} from <state> to {state}." or "<Process> yields {state} {object}."'
    else:
        sentences = '"<Process> changes {object} from {state} to <state>." or "<Process> consumes {state} {object}."'
    return rule.by_query(
        "transition", query,
        reading=f"Every {rule.who} is {way} by {someone} ({explained}).",
        finding=f'State "{{state}}" of "{{object}}" is {way} by no {escaped(process)}',
        hint=f"Add a sentence {sentences}, or remove the state.",
        absence=True)


# OPD

def opd_rule(rule: Rule) -> Compiled:
    if "shows" in rule.must and "refined" in rule.must:
        raise SpecError(["must: either shows or refined"])
    return refined_rule(rule) if "refined" in rule.must else shows_rule(rule)


def refined_rule(rule: Rule) -> Compiled:
    """Věc má vlastní rozklad (refined)"""
    how = rule.must["refined"]
    problems = []
    if len(rule.must) > 1:
        problems.append("must refined: no other fields")
    if rule.kind not in THINGS:
        problems.append("must refined: for kind process, object or thing")
    if how not in ("in-zoomed", "unfolded", "any"):
        problems.append(f"must refined: in-zoomed, unfolded or any, not {how!r}")
    stop_on(problems)

    path = inverse("opm:refines")
    if how == "any":
        constraint = prop(path, "sh:minCount 1")
        hint = "Refine it: in-zoom or unfold it in an OPD of its own."
    else:
        shape_class, kind = REFINED[how]
        of_kind = has_value("opm:kind", literal(kind))
        constraint = some_value(path, f"sh:or ( [ sh:class {shape_class} ] [ {of_kind} ] )")
        hint = "Unfold it in an OPD of its own."
        if how == "in-zoomed":
            hint = 'In-zoom it ("{thing} zooms into ..., in that sequence.").'
    return rule.by_core(
        "opd", [constraint],
        reading=f"Every {rule.who} is {'refined (in-zoomed or unfolded)' if how == 'any' else how}.",
        finding=f"{rule.thing} is not {'refined' if how == 'any' else how}",
        hint=hint,
        absence=True)


def shows_rule(rule: Rule) -> Compiled:
    """Počet věcí výběru v OPD (shows)"""
    problems = []
    if set(rule.must) - {"shows", "min", "max"}:
        problems.append("must shows: only min and max beside it")
    if rule.kind != "opd":
        problems.append("must shows: for kind opd")
    stop_on(problems)
    picked = rule.select("shows", with_kind(rule.must["shows"], "thing"), allowed=THINGS)
    least, most = bounds(rule.must, problems)
    stop_on(problems)

    finding = count_finding("shows", picked, least, most, "a")
    if most is None:
        hint = 'Add the things to "{opd}".'
    elif least is None:
        hint = 'Move things of "{opd}" to a refinement OPD.'
    else:
        finding = f"shows a number of {escaped(noun_phrase(picked, plural=True))} outside the rule"
        hint = 'Change the things shown in "{opd}".'
    return rule.by_core(
        "opd", [count_of_selected(inverse("opm:shownIn"), picked, least, most)],
        reading=f"Every {rule.who} shows {quantity(least, most, picked)}.",
        finding=f'OPD "{{opd}}" {finding}',
        hint=hint,
        absence=True if least else ())


def shown_rule(rule: Rule) -> Compiled:
    """Věc je v daných OPD, nebo i v nadřazeném OPD každého OPD, kde je (shown_in)"""
    value = rule.must["shown_in"]
    labels = names_of(value)
    problems = []
    if len(rule.must) > 1:
        problems.append("must shown_in: no other fields")
    if rule.kind not in THINGS:
        problems.append("must shown_in: for kind process, object or thing")
    if labels is None:
        problems.append("must shown_in: an OPD label (SD, SD1, …), a list of labels, or parent")
    stop_on(problems)

    if value == "parent":
        patterns = [
            "?this opm:shownIn ?this_c . ?this_c opm:parentOPD ?value .",
            "FILTER NOT EXISTS { ?this opm:shownIn ?value }",
        ]
        reading = f"Every {rule.who} is shown also in the parent OPD of every OPD it is shown in."
    else:
        patterns = [
            f"?this_d opm:label ?value . FILTER (?value IN ({literals(labels, ', ')}))",
            "FILTER NOT EXISTS { ?this opm:shownIn ?this_d }",
        ]
        reading = f"Every {rule.who} is shown in {and_list(labels).replace(chr(34), '')}."
    return rule.by_query("opd", rule.query("DISTINCT $this ?value", patterns), reading=reading,
                         finding=f"{rule.thing} is not shown in {{value}}",
                         hint='Write a sentence with "{thing}" in the paragraph of {value} as well.', absence=True)


def cycle_rule(rule: Rule) -> Compiled:
    """Proces není v cyklu volání přes jiné procesy (no_cycle), hlásí se každý proces cyklu"""
    problems = []
    if rule.must != {"no_cycle": "invocation"}:
        problems.append("must no_cycle: invocation, alone")
    if rule.kind != "process":
        problems.append("must no_cycle: for kind process")
    stop_on(problems)

    chains = []
    for length in range(2, LONGEST_CYCLE + 1):
        processes = ["this", "value"] + [f"this_c{i}" for i in range(2, length)] + ["this"]
        steps = []
        for i in range(length):
            steps.append(f"?this_l{i} a opm:InvocationLink ; opm:source ?{processes[i]} ; "
                         f"opm:target ?{processes[i + 1]} .")
        chains.append(f"{{ {' '.join(steps)} }}")
    query = rule.query("DISTINCT $this ?value", [" UNION ".join(chains), "FILTER (?value != ?this)"])
    return rule.by_query(
        "cycle", query,
        reading=f"Every {rule.who} is on no cycle of invocation links through other processes (2 to {LONGEST_CYCLE} "
                "processes; a process that invokes itself is not counted).",
        finding=f'{rule.thing} invokes "{{value}}", which leads back to it by invocation links',
        hint="Remove an invocation link of the cycle, or join the processes.")


# celý model

def exists_rule(rule: Rule) -> Compiled:
    """Počet věcí výběru v modelu (exists)"""
    problems = unknown_fields(rule.must, ("exists", "min", "max"))
    if rule.kind != "model":
        problems.append("must exists: only for kind model (the model contains …)")
    least, most = bounds(rule.must, problems)
    try:
        picked = rule.select("exists", rule.must["exists"], allowed=(*THINGS, "state", "opd"))
    except SpecError as error:
        problems += error.problems
    stop_on(problems)

    many = escaped(noun_phrase(picked, plural=True))
    names = picked.get("name", ())
    finding = count_finding("The model has", picked, least, most, "a")
    if most is None:
        hint = f"Add {escaped(article(noun_phrase(picked)))} to the model."
        if len(names) == 1:
            hint = f'Add the {picked["kind"]} "{escaped(names[0])}" to the model.'
    elif least is None:
        hint = f"Remove {many} from the model{until(most)}"
    else:
        finding = f"The number of {many} in the model is outside the rule"
        hint = f"Add or remove {many}."
    count, having = outside("x", least, most)
    lines = [f"    {pattern}" for pattern in sparql(picked, "x")]
    found = query(f"$this ({count} AS ?value)", ["$this a opm:Model .", "OPTIONAL {", *lines, "}"],
                  "GROUP BY $this", having)
    return rule.by_query("exists", found, reading=f"The model contains {quantity(least, most, picked)}.",
                         finding=finding, hint=hint, absence=(names or "any") if least else ())


def forbid_rule(rule: Rule) -> Compiled:
    """Žádná věc z výběru (must_not: exist)"""
    if rule.kind == "model":
        raise SpecError(["must_not exist: not for kind model"])
    if rule.kind == "link":
        finding = 'Not allowed: "{sentence}"'
        hint = "Remove the sentence, or model it with another kind of link."
    elif rule.kind == "state":
        finding = 'State "{state}" of "{object}" is not allowed'
        hint = 'Remove the state "{state}" of "{object}".'
    elif rule.kind == "opd":
        finding = 'OPD "{opd}" is not allowed'
        hint = 'Remove the OPD "{opd}".'
    else:
        finding = f"{rule.thing} is not allowed"
        hint = 'Remove "{thing}" from the model.'
    return rule.compiled("forbid", [f"sh:not [ {core_node(rule.focus)} ]"], reading=f"No {rule.who} is allowed.",
                         finding=finding, hint=hint)


# vlastnosti, stavy, struktura věci

def property_rule(rule: Rule) -> Compiled:
    """Podstata, příslušnost, člověk (essence, affiliation, human)"""
    must = rule.must
    problems = unknown_fields(must, ("essence", "affiliation", "human"))
    if "human" in must and ("essence" in must or "affiliation" in must):
        problems.append("must: human is a constraint of its own (not with essence or affiliation)")
    if rule.kind not in THINGS:
        problems.append("must essence / affiliation / human: for kind process, object or thing")
    stop_on(problems)

    constraints = core(selector({"kind": rule.kind, **must}, "must", rule.terms))
    if "human" in must:
        yes, no = "a human", "not a human"
        hint = 'Give "{thing}" in the list of humans (--humans), or change the model.'
        if not must["human"]:
            yes, no = no, yes
            hint = 'Leave "{thing}" out of the list of humans, or change the model.'
        return rule.by_core("property", constraints, reading=f"Every {rule.who} is {yes}.",
                            finding=f"{rule.thing} is {no}", hint=hint)
    values = [must[key] for key in ("essence", "affiliation") if key in must]
    return rule.by_core(
        "property", constraints,
        reading=f"Every {rule.who} is {' and '.join(values)}.",
        finding=f"{rule.thing} is not {' and '.join(values)}",
        hint="State it: " + " and ".join(f'"{{thing}} is {value}."' for value in values),
        absence=True)


def states_rule(rule: Rule) -> Compiled:
    """Stavy objektu nebo hodnoty atributu"""
    must = rule.must
    given = [key for key in STATE_RULES if key in must]
    problems = unknown_fields(must, STATE_RULES)
    if len(given) != 1 and given != ["states_min", "states_max"]:
        problems.append("must: one state constraint: states, states_only, states_min / states_max or state_marked")
    if rule.kind not in ("object", "thing"):
        problems.append("must states: for kind object or thing (an attribute is a thing)")
    stop_on(problems)
    key = given[0]
    if key in ("states_min", "states_max"):
        return states_count(rule)
    if key == "state_marked":
        return states_marked(rule)
    names = names_of(must[key])
    if names is None:
        raise SpecError([f"must {key}: a state name or a list of names"])
    return states_named(rule, names) if key == "states" else states_only(rule, names)


STATES = states_of("this", "this_s")


def states_named(rule: Rule, names: tuple) -> Compiled:
    """Každý chybějící stav = jeden nález"""
    wanted = " UNION ".join(f"{{ BIND ({literal(name)} AS ?value) }}" for name in names)
    query = rule.query("$this ?value", [wanted, f"FILTER NOT EXISTS {{ {STATES} ?this_s opm:name ?value . }}"])
    return rule.by_query(
        "states", query,
        reading=f"Every {rule.who} has the state{'s' if len(names) > 1 else ''} {and_list(names)}.",
        finding=f'{rule.thing} has no state "{{value}}"',
        hint='Add it to the states of "{thing}" ("{thing} can be ... or {value}.").',
        absence=True)


def states_only(rule: Rule, names: tuple) -> Compiled:
    query = rule.query("DISTINCT $this ?value", [
        f"{STATES} ?this_s opm:name ?value .",
        f"FILTER (?value NOT IN ({literals(names, ', ')}))",
    ])
    return rule.by_query(
        "states", query,
        reading=f"Every {rule.who} has no states other than {or_list(names)}.",
        finding=f'{rule.thing} has the state "{{value}}", which the rule does not allow',
        hint=f"Use only the states {escaped(or_list(names))}.")


def states_count(rule: Rule) -> Compiled:
    problems = []
    least = whole_number(rule.must.get("states_min"), "states_min", problems)
    most = whole_number(rule.must.get("states_max"), "states_max", problems)
    if least is not None and most is not None and least > most:
        problems.append(f"states_min {least} is greater than states_max {most}")
    if not least and most is None:
        problems.append("states_min 0 without states_max sets no limit")
    stop_on(problems)

    least = least or None
    if most is None:
        hint = 'Declare more states of "{thing}".'
    elif least is None:
        hint = 'Remove states of "{thing}".'
    else:
        hint = 'Change the states of "{thing}".'
    count, having = outside("this_state", least, most)
    query = rule.query(f"$this ({count} AS ?value)", [f"OPTIONAL {{ {STATES} ?this_s opm:name ?this_state . }}"],
                       "GROUP BY $this", having)
    return rule.by_query(
        "states", query,
        reading=f"Every {rule.who} has {quantity(least, most, {'kind': 'state'})}.",
        finding=f'The number of states of {rule.kind} "{{thing}}" is {{value}}',
        hint=hint,
        absence=True if least else ())


def states_marked(rule: Rule) -> Compiled:
    mark = rule.must["state_marked"]
    if not is_word_of(mark, MARKS):
        raise SpecError([f"must state_marked: initial, final or default, not {mark!r}"])
    query = rule.query("$this", [f"FILTER NOT EXISTS {{ {STATES} ?this_s opm:{MARKS[mark]} true . }}"])
    return rule.by_query(
        "states", query,
        reading=f"Every {rule.who} has {article(mark)} state.",
        finding=f"{rule.thing} has no {mark} state",
        hint=f'Mark one of its states: "State ... of {{thing}} is {mark}."',
        absence=True)


def structure_rule(rule: Rule) -> Compiled:
    """Vlastnosti, části, obecné věci a třídy, i zděděné (ISO 10.3.4.2)"""
    must = rule.must
    given = [key for key in STRUCTURE_RULES if key in must]
    features = [key for key in given if key in FEATURE_ROLES]
    limit_fields = ("min", "max") if "consists_of" in must else ()
    problems = unknown_fields(must, (*STRUCTURE_RULES, *limit_fields), known=STRUCTURE_RULES)
    if len(given) != 1 and given != features:
        problems.append("must: one structure constraint: exhibits / attributes / operations, exhibits_only, "
                        "consists_of, consists_only, is_a or instance_of")
    if rule.kind not in THINGS:
        problems.append("must structure: for kind process, object or thing")
    stop_on(problems)
    if features:
        return features_rule(rule, features)
    key = given[0]
    if key == "consists_of":
        return parts_rule(rule)
    if key in ("is_a", "instance_of"):
        return general_rule(rule, key)
    return structure_only(rule, key)


def must_names(rule: Rule, key: str) -> tuple:
    names = names_of(rule.must[key])
    if names is None:
        raise SpecError([f"must {key}: a name or a list of names"])
    return names


def features_rule(rule: Rule, keys: list[str]) -> Compiled:
    """Každá chybějící vlastnost = jeden nález"""
    wanted, phrases = [], []
    for key in keys:
        role = FEATURE_ROLES[key]
        names = must_names(rule, key)
        for name in names:
            shown = f'the {role} "{name}"' if role else f'"{name}"'
            wanted.append(f"{{ BIND ({literal(name)} AS ?this_wanted) BIND ({literal(role or '')} AS ?this_role) "
                          f"BIND ({literal(shown)} AS ?value) }}")
        kind = f"the {role}{'s' if len(names) > 1 else ''} " if role else ""
        phrases.append(f"exhibits {kind}{and_list(names)}")
    query = rule.query("$this ?value", [
        " UNION ".join(wanted),
        f"FILTER NOT EXISTS {{ ?this {ANCESTORS} ?this_fx . ?this_fx opm:hasFeature ?this_f . "
        "?this_f opm:featureName ?this_wanted . "
        "OPTIONAL { ?this_fl opm:source ?this_fx ; opm:target ?this_f ; opm:featureRole ?this_fr } "
        'FILTER (?this_role = "" || ?this_fr = ?this_role) }',
    ])
    return rule.by_query(
        "structure", query,
        reading=f"Every {rule.who} {' and '.join(phrases)}.",
        finding=f"{rule.thing} does not exhibit {{value}}",
        hint='Add it to an exhibition sentence of "{thing}" ("{thing} exhibits ...").',
        absence=True)


def structure_only(rule: Rule, key: str) -> Compiled:
    """Každá vlastnost nebo část navíc = jeden nález (exhibits_only, consists_only)"""
    names = must_names(rule, key)
    if key == "exhibits_only":
        verb, things = "exhibits", "features"
        found = f"?this {ANCESTORS} ?this_fx . ?this_fx opm:hasFeature ?this_f . ?this_f opm:featureName ?value ."
    else:
        verb, things = "consists of", "parts"
        found = f"{parts_of('this', 'this_p')} ?this_p opm:name ?value ."
    query = rule.query("DISTINCT $this ?value", [found, f"FILTER (?value NOT IN ({literals(names, ', ')}))"])
    return rule.by_query(
        "structure", query,
        reading=f"Every {rule.who} {verb} no {things} other than {or_list(names)}.",
        finding=f'{rule.thing} {verb} "{{value}}", which the rule does not allow',
        hint=f"Use only the {things} {escaped(or_list(names))}.")


def general_rule(rule: Rule, key: str) -> Compiled:
    """Věc patří pod obecnou věc (is_a) nebo do třídy (instance_of)"""
    names = must_names(rule, key)
    allowed = or_list(names)
    if key == "is_a":
        is_what = f"{allowed} or a specialization of it"
        kind, sentence = "generalization", article(names[0])
    else:
        is_what = f"an instance of {allowed}"
        kind, sentence = "classification", f"an instance of {names[0]}"
    return rule.by_core(
        "structure", core({"kind": rule.kind, key: names}),
        reading=f"Every {rule.who} is {is_what}.",
        finding=f"{rule.thing} is not {escaped(is_what)}",
        hint=f'Add a {kind} sentence ("{{thing}} is {escaped(sentence)}.").',
        absence=True)


def parts_rule(rule: Rule) -> Compiled:
    """Počet různých částí výběru (consists_of)"""
    problems = []
    picked = rule.select("consists_of", with_kind(rule.must["consists_of"], "thing"), allowed=THINGS)
    least, most = bounds(rule.must, problems)
    stop_on(problems)
    finding = count_finding("consists of", picked, least, most, "a") or "has a number of parts outside the rule"
    if most is None:
        hint = 'Add the part to an aggregation sentence of "{thing}" ("{thing} consists of ...").'
    elif least is None:
        hint = 'Remove parts of "{thing}".'
    else:
        hint = 'Add or remove parts of "{thing}".'
    return rule.by_core(
        "structure", [count_of_selected(PARTS, picked, least, most)],
        reading=f"Every {rule.who} consists of {quantity(least, most, picked)}.",
        finding=f"{rule.thing} {finding}",
        hint=hint,
        absence=True if least else ())


# jména

def name_rule(rule: Rule) -> Compiled:
    """Tvar jména věci nebo stavu"""
    given = [key for key in NAME_RULES if key in rule.must]
    problems = []
    if len(given) != 1 or len(rule.must) > 1:
        problems.append(f"must: one name rule: {', '.join(NAME_RULES)}")
    if rule.kind not in (*THINGS, "state"):
        problems.append("must name rule: for kind process, object, thing or state")
    stop_on(problems)

    key = given[0]
    value = rule.must[key]
    if key == "name_matches":
        stop_on(regex_problems(value, "must name_matches"))
        pattern = whole(value)
        condition = f'matches "{value}" (the whole name)'
        wrong = "does not match the pattern"
    elif key == "name_words_max":
        most = whole_number(value, "must name_words_max", problems, least=1)
        if value is None:
            problems.append("must name_words_max: a whole number of 1 or more")
        stop_on(problems)
        pattern = rf"^\S+(?:\s+\S+){{0,{most - 1}}}$"
        words = number(most, "word", "words")
        condition = f"has at most {words}"
        wrong = f"has more than {words}"
    else:
        if not isinstance(value, list) or names_of(value) is None:
            raise SpecError(["must name_starts_with: a list of words"])
        pattern = "^(?:" + "|".join(re.escape(word.strip()) for word in value) + r")(?:\s|$)"
        words = ", ".join(f'"{word}"' for word in value)
        condition = f"starts with the word {words}" if len(value) == 1 else f"starts with one of the words {words}"
        wrong = "does not start with one of the listed words"
    named = "{state}" if rule.kind == "state" else "{thing}"
    return rule.by_core(
        "name", [prop("opm:name", "sh:minCount 1", f"sh:pattern {literal(pattern)}")],
        reading=f"The name of every {rule.who} {condition}.",
        finding=f'The name "{named}" {wrong}',
        hint=f'Rename "{named}" ({rule.kind}).')


# vlastní jméno věci, u vlastnosti bez "of ...", malými písmeny v ?this_n
OWN_NAME = [
    "?this opm:name ?this_nm . OPTIONAL { ?this opm:featureName ?this_fn }",
    "BIND (COALESCE(?this_fn, ?this_nm) AS ?this_raw) BIND (LCASE(?this_raw) AS ?this_n)",
]


def name_relation_rule(rule: Rule) -> Compiled:
    """Jméno věci proti jménu jiné věci, na velikosti písmen nezáleží"""
    names = (*NAME_RELATIONS, "no_similar_name")
    given = [key for key in names if key in rule.must]
    problems = []
    if len(given) != 1 or len(rule.must) > 1:
        problems.append(f"must: one of {', '.join(names)}, alone")
    if rule.kind not in THINGS:
        problems.append("must name relation: for kind process, object or thing")
    stop_on(problems)
    if given[0] == "no_similar_name":
        return similar_name_rule(rule)
    return related_name_rule(rule, given[0])


def similar_name_rule(rule: Rule) -> Compiled:
    """Dvě jména se neliší jen koncovým s nebo velikostí písmen"""
    value = rule.must["no_similar_name"]
    ways = tuple(SIMILAR) if value is True else names_of(value)
    if ways is None or not set(ways) <= set(SIMILAR):
        raise SpecError(["must no_similar_name: true, final_s, case or a list of them"])
    tests = []
    if "final_s" in ways:
        tests.append('?this_on = CONCAT(?this_n, "s") || ?this_on = CONCAT(?this_n, "es")')
    if "case" in ways:
        tests.append("(?this_on = ?this_n && STR(?this_raw) < STR(?this_oraw))")
    query = rule.query("DISTINCT $this ?value", [
        *OWN_NAME,
        f"?value a {class_of(rule.focus)} ; opm:name ?this_onm . OPTIONAL {{ ?value opm:featureName ?this_ofn }}",
        "BIND (COALESCE(?this_ofn, ?this_onm) AS ?this_oraw)",
        "BIND (LCASE(?this_oraw) AS ?this_on)",
        f"FILTER (?value != ?this && ({' || '.join(tests)}))",
    ])
    what = " or ".join(words for way, words in SIMILAR.items() if way in ways)
    return rule.by_query(
        "name", query,
        reading=f"The name of every {rule.who} differs from the name of every other {NOUN[rule.kind][0]} by more "
                f"than {what}.",
        finding=f'The name of "{{thing}}" differs from "{{value}}" only by {what}',
        hint="Rename one of them, or write one name if they are the same thing.")


def related_name_rule(rule: Rule, key: str) -> Compiled:
    """Jméno věci obsahuje jméno věci, se kterou souvisí"""
    function, contains, contain = NAME_RELATIONS[key]
    value = rule.must[key]
    patterns = []
    if isinstance(value, dict) and set(value) == {"link"}:
        link = value["link"]
        if rule.kind not in ("process", "object") or not can_count(rule.kind, link):
            raise SpecError([f"must {key}: link: a link of a process or an object that can be counted"])
        related = linked(rule.kind, link, "this", "this_r", "this_rk")
        whose = f"{article(other_kind(rule.kind, link))} it {VERB[rule.kind][link]}"
    elif isinstance(value, str) and value in RELATED_THING:
        related, whose = RELATED_THING[value]
        # věc, která takovou nemá se nekontroluje
        patterns.append(f"FILTER EXISTS {{ {related.replace('?this_r', '?this_r0')} }}")
    else:
        raise SpecError([f"must {key}: {{link: K}}, {', '.join(RELATED_THING)}"])
    patterns += OWN_NAME
    patterns.append(f"FILTER NOT EXISTS {{ {related} ?this_r opm:name ?this_rn . "
                    f"FILTER ({function}(?this_n, LCASE(?this_rn))) }}")
    return rule.by_query(
        "name", rule.query("$this", patterns),
        reading=f"The name of every {rule.who} {contains} the name of {whose}.",
        finding=f'The name of "{{thing}}" does not {contain} the name of {whose}',
        hint=f'Rename "{{thing}}" ({rule.kind}).',
        absence=True)


# překlad celého pravidla

FAMILIES = [        # pole v must -> šablona
    (("link",), link_rule),
    (("exists",), exists_rule),
    (("essence", "affiliation", "human"), property_rule),
    (NAME_RULES, name_rule),
    (STATE_RULES, states_rule),
    (STRUCTURE_RULES, structure_rule),
    (tuple(ORDER), order_rule),
    (("no_use_before_yield",), flow_rule),
    (TRANSITION_RULES, transition_rule),
    (("shows", "refined"), opd_rule),
    ((*NAME_RELATIONS, "no_similar_name"), name_relation_rule),
    (("shown_in",), shown_rule),
    (("no_cycle",), cycle_rule),
]


def compile_spec(spec, rule_id: str, terms: dict, severity: str = "E") -> Compiled:
    """Tvar, znění a texty pravidla (chyby v zápisu = SpecError)"""
    if not isinstance(spec, dict):
        raise SpecError(["a mapping with for and must (or must_not)"])
    unknown = sorted(set(spec) - {"for", "must", "must_not"})
    if unknown:
        raise SpecError([f"unknown field(s) {', '.join(unknown)} (known: for, must, must_not)"])
    if "for" not in spec:
        raise SpecError(["for: who the rule is about is required"])
    if ("must" in spec) == ("must_not" in spec):
        raise SpecError(["exactly one of must and must_not"])
    focus = selector(spec["for"], "for", terms)
    rule = Rule(rule_id, focus, spec.get("must"), terms, severity)
    made = choose_template(rule, spec)(rule)
    add_needs(made, rule, spec)
    return made


def choose_template(rule: Rule, spec: dict):
    if "must_not" in spec:
        if spec["must_not"] != "exist":
            raise SpecError(["must_not: only exist (no thing or link of the selector)"])
        return forbid_rule
    must = spec["must"]
    if not isinstance(must, dict) or not must:
        raise SpecError(["must: a mapping (link, exists, essence, affiliation, human or a name rule)"])
    if set(must) & set(COMPARE):
        return compare_rule
    templates = [template for keys, template in FAMILIES if set(must) & set(keys)]
    if len(templates) != 1:
        raise SpecError([
            "must: one kind of constraint: link, exists, a property (essence, affiliation, human), "
            "a name rule (name_matches, name_words_max, name_starts_with), states (states, "
            "states_only, states_min, states_max, state_marked) or structure (exhibits, attributes, "
            "operations, exhibits_only, consists_of, consists_only, is_a, instance_of), order "
            "(before, after, first, last), flow (no_use_before_yield), transition (entered, left, "
            "entered_only, left_only), OPD (shows, refined) or a name relation "
            "(name_contains_name_of, name_starts_with_name_of, name_ends_with_name_of, "
            "no_similar_name), shown_in or no_cycle"])
    if rule.kind == "link":
        raise SpecError(["for kind link only must_not: exist is supported by the templates"])
    if rule.kind == "model" and templates[0] is not exists_rule:
        raise SpecError(["for kind model the constraint is exists"])
    return templates[0]


def mappings(value):
    """Všechny slovníky v zápisu pravidla"""
    if isinstance(value, dict):
        yield value
        value = list(value.values())
    if isinstance(value, (list, tuple)):
        for item in value:
            yield from mappings(item)


def add_needs(made: Compiled, rule: Rule, spec: dict) -> None:
    """Co musí text mít, aby se pravidlo dalo zkontrolovat (odstavce OPD, rozklad procesu, druhy věcí)"""
    kinds = set()
    zoomed = []
    must = spec.get("must")
    needs_zoom = isinstance(must, dict) and any(key in must for key in (*ORDER, "no_use_before_yield"))
    for fields in mappings(spec):
        if isinstance(fields.get("kind"), str):
            kinds.add(fields["kind"])
        term = fields.get("term")
        if isinstance(term, str) and term in rule.terms:
            kinds.add(rule.terms[term]["kind"])
            made.needs_paragraphs |= "in" in rule.terms[term]
        made.needs_paragraphs |= "in" in fields or "shown_in" in fields
        if "subprocess_of" in fields:
            zoomed += names_of(fields["subprocess_of"]) or ()
        if "position" in fields or fields.get("parallel") is True:
            needs_zoom = True
    made.needs_paragraphs |= "opd" in kinds
    made.kinds = frozenset(kinds)
    if zoomed:
        made.needs_zoom = tuple(dict.fromkeys(zoomed))
    elif needs_zoom:
        made.needs_zoom = True
    if "has_not" in rule.focus and not made.absence:
        made.absence = True     # zakázaná vazba může být v nečitelné větě


def term_problems(terms) -> tuple[dict, list[str]]:
    """Pojmy sady (jméno -> zkontrolovaný výběr) a chyby v nich"""
    if terms is None:
        return {}, []
    if not isinstance(terms, dict):
        return {}, ["terms: a mapping of names to selectors"]
    checked = {}
    problems = []
    for name, written in terms.items():
        if not isinstance(name, str) or not re.fullmatch(r"[A-Za-z][\w -]*", name):
            problems.append(f"terms: {name!r} is not a name (letters, digits, spaces, - and _)")
        elif isinstance(written, dict) and "term" in written:
            problems.append(f"terms: {name}: a term cannot use another term")
        else:
            try:
                checked[name] = selector(written, f"terms: {name}", {})
            except SpecError as error:
                problems += error.problems
    return checked, problems
