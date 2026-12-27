"""Sady doménových pravidel: načtení a kontrola souboru YAML

Sada = domain, prefix, ontology a rules, ukázka domeny/knihovna.yaml
- pravidlo má zápis (spec, překládá sablony.py) nebo přímo tvar SHACL (shape, kontroluje shape_check.py)
- vadná sada se nenačte, DomainError vypíše všechny chyby najednou
- pravidla normy sada nemění, jen přidává vlastní
"""

from __future__ import annotations
import re
import string
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path
import yaml
from rdflib import BNode, Graph
from . import sablony
from .shape_check import OPM, meta_check, read_shape

ONTOLOGY_VERSION = 1        # podoba RDF, pro kterou je sada napsaná
RESERVED = {"OPM", "OPC"}       # prefixy normy a profilu OPCloud
SET_FIELDS = {"domain", "prefix", "title", "ontology", "terms", "rules", "witness"}
RULE_FIELDS = {"id", "text", "reading", "spec", "shape", "severity", "enabled", "profile", "message", "hint", "tests",
               "origin", "absence", "needs_paragraphs"}
TEST_FIELDS = {"ok", "fail", "findings", "humans"}
SEVERITIES = ("E", "W", "I")
PROFILES = ("both", "iso", "opcloud")
# místa pro hodnoty, která umí messages.context doplnit u každé věci
PLACEHOLDERS = {"sentence", "line", "thing", "object", "process", "opd", "exhibitor", "feature", "name", "value",
                "n", "state", "states", "source", "target", "kind", "property"}


class DomainError(Exception):
    """Sada, která nejde použít"""


@dataclass
class Rule:
    """Jedno pravidlo sady"""
    id: str
    text: str
    severity: str
    enabled: bool
    profile: str
    message: str
    hint: str | None
    absence: object     # kdy se nález potlačí, viz sablony.Compiled
    needs_paragraphs: bool      # potřebuje odstavce OPD
    needs_humans: bool      # potřebuje seznam lidí
    tests: list
    graph: Graph        # tvar s opm:rule a opm:profile
    shape: str      # tvar jako Turtle
    reading: str | None = None      # znění, jen pravidla se zápisem
    template: str | None = None
    spec: dict | None = None
    kinds: frozenset = frozenset()
    needs_zoom: object = ()


@dataclass
class DomainSet:
    """Jedna sada (soubor)"""
    name: str
    prefix: str
    title: str
    path: Path
    mtime: int
    rules: list[Rule]
    witness: str | None = None      # model který splní normu i všechna zapnutá pravidla
    terms: dict = field(default_factory=dict)       # pojmenované výběry
    only: str | None = None     # kopie sady s jedním pravidlem (rule_tests.alone)

    @property
    def key(self) -> tuple:
        """Klíč do cache (u kopie s jedním pravidlem i jeho tvar)"""
        shapes = tuple((rule.shape, rule.profile) for rule in self.rules) if self.only else ()
        return str(self.path), self.mtime, self.only, shapes

    def shapes(self, profile: str) -> tuple:
        """(tvary zapnutých pravidel, uzel tvaru -> kód pravidla)"""
        shapes = Graph()
        rule_of = {}
        for rule in self.rules:
            if rule.enabled and rule.profile in ("both", profile):
                shapes += rule.graph
                rule_of.update(nodes_of(rule))
        return shapes, rule_of


def nodes_of(rule: Rule) -> dict:
    """Uzly pravidla a prázdné uzly pod nimi -> kód pravidla"""
    codes = {}
    waiting = [node for node, code in rule.graph.subject_objects(OPM.rule) if str(code) == rule.id]
    while waiting:
        node = waiting.pop()
        if node not in codes:
            codes[node] = rule.id
            waiting += [inner for inner in rule.graph.objects(node, None) if isinstance(inner, BNode)]
    return codes


# použití sad

def load(path) -> DomainSet:
    """Zkontrolovaná sada, nezměněný soubor se podruhé nečte"""
    file = Path(path).resolve()
    try:
        mtime = file.stat().st_mtime_ns
    except OSError as error:
        raise DomainError(f"{path}: cannot read the file ({error.strerror})") from None
    return read_once(file, mtime)


@lru_cache(maxsize=None)
def read_once(path: Path, mtime: int) -> DomainSet:
    return read(path, mtime)


def combine(sets: list[DomainSet]) -> None:
    """Sady použité najednou mají různá jména i prefixy (jinak DomainError)"""
    for what, values in (("set", [s.name for s in sets]), ("prefix", [s.prefix for s in sets])):
        twice = sorted({value for value in values if values.count(value) > 1})
        if twice:
            raise DomainError(f"domain rule sets: the {what} {', '.join(twice)} is used more than once")


def records(sets: list[DomainSet]) -> dict:
    """Kód -> co z pravidla potřebuje hlášení"""
    found = {}
    for domain_set in sets:
        for rule in domain_set.rules:
            if rule.enabled:
                found[rule.id] = {
                    "message": rule.message,
                    "hint": rule.hint,
                    "severity": rule.severity,
                    "domain": domain_set.name,
                    "absence": rule.absence,
                    "needs_paragraphs": rule.needs_paragraphs,
                    "needs_humans": rule.needs_humans,
                    "kinds": rule.kinds,
                    "needs_zoom": rule.needs_zoom,
                }
    return found


# čtení sady

def read(path: Path, mtime: int) -> DomainSet:
    data = read_yaml(path)
    name = data.get("domain")
    prefix = data.get("prefix")
    problems = set_problems(data, path)
    if not isinstance(prefix, str) or not re.fullmatch(r"[A-Z][A-Z0-9]*", prefix):
        prefix = None
    terms, term_problems = sablony.term_problems(data.get("terms"))
    problems += term_problems
    for key in ("title", "witness"):
        if data.get(key) is not None and not isinstance(data[key], str):
            problems.append(f"{key}: must be a text")
    written = data.get("rules", [])
    if not isinstance(written, list):
        problems.append("rules: must be a list")
        written = []

    rules = []
    seen = set()
    for number, item in enumerate(written, start=1):
        rule, rule_problems = read_rule(item, number, prefix, name if isinstance(name, str) else "x", seen, terms)
        problems += rule_problems
        if rule is not None:
            rules.append(rule)
    if not problems and rules:
        problems += meta_check(rules)
    if problems:
        raise DomainError("\n  ".join([f"{path.name}: the domain rule set cannot be used:", *problems]))
    return DomainSet(name, prefix, data.get("title") or name, path, mtime, rules, data.get("witness"), terms)


def read_yaml(path: Path) -> dict:
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8-sig"))
    except (OSError, UnicodeDecodeError) as error:
        raise DomainError(f"{path.name}: cannot read the file ({error})") from None
    except yaml.YAMLError as error:
        raise DomainError(f"{path.name}: not valid YAML ({' '.join(str(error).split())})") from None
    if not isinstance(data, dict):
        raise DomainError(f"{path.name}: a domain rule set is a YAML mapping (domain, prefix, ontology, rules)")
    # YAML čte "5:" jako číslo a "yes:" jako true
    not_names = {repr(key) for fields in sablony.mappings(data) for key in fields if not isinstance(key, str)}
    if not_names:
        raise DomainError(f"{path.name}: not a field name: {', '.join(sorted(not_names))} (a field name is a text)")
    return data


def set_problems(data: dict, path: Path) -> list[str]:
    """Pole sady, jméno, prefix a verze ontologie"""
    problems = []
    unknown = sorted(set(data) - SET_FIELDS)
    if unknown:
        problems.append(f"unknown field(s) {', '.join(unknown)} (known: {', '.join(sorted(SET_FIELDS))})")
    name = data.get("domain")
    if not isinstance(name, str) or not re.fullmatch(r"[A-Za-z0-9_-]+", name):
        problems.append("domain: the name of the set (letters, digits, - and _) is required")
    elif name != path.stem:
        problems.append(f'domain: is "{name}", but the file is named "{path.name}"; they must agree')
    prefix = data.get("prefix")
    if not isinstance(prefix, str) or not re.fullmatch(r"[A-Z][A-Z0-9]*", prefix):
        problems.append("prefix: the prefix of the rule codes (capital letters and digits, e.g. LIB) is required")
    elif prefix in RESERVED:
        problems.append(f"prefix: {prefix} is reserved (OPM = rules of the norm, OPC = OPCloud profile)")
    version = data.get("ontology")
    if version != ONTOLOGY_VERSION:
        problems.append(f"ontology: is {version!r}; this validator reads sets written for the RDF form "
                        f"{ONTOLOGY_VERSION} (ontology: {ONTOLOGY_VERSION})")
    return problems


# čtení pravidla

def read_rule(data, number: int, prefix: str | None, set_name: str, seen: set, terms: dict) -> tuple:
    """(pravidlo nebo None, chyby), seen = kódy předchozích pravidel sady"""
    if not isinstance(data, dict):
        return None, [f"rule {number}: must be a mapping (id, text, spec or shape, tests)"]
    rule_id = data.get("id")
    has_spec = "spec" in data
    tests = data.get("tests")
    if has_spec:
        tests = tests or []
    problems = [
        *id_problems(rule_id, prefix, seen),
        *source_problems(data),
        *option_problems(data),
        *text_problems(data),
        *absence_problems(data),
        *test_problems(tests, required=not has_spec),
    ]
    if data.get("origin") is not None and not isinstance(data["origin"], dict):
        problems.append("origin: must be a mapping")
    if problems:
        where = rule_id if isinstance(rule_id, str) else f"rule {number}"
        return None, [f"{where}: {problem}" for problem in problems]

    severity = data.get("severity", "E")
    profile = data.get("profile", "both")
    try:
        made = compiled_rule(data, rule_id, terms, severity)
    except sablony.SpecError as error:
        return None, [f"{rule_id}: {problem}" for problem in error.problems]
    graph, problems, used = read_shape(made.shape, rule_id, profile, set_name)
    if problems:
        return None, [f"{rule_id}: {problem}" for problem in problems]
    rule = Rule(
        id=rule_id,
        text=" ".join(data["text"].split()),
        severity=severity,
        enabled=data.get("enabled", True),
        profile=profile,
        message=data.get("message") or made.message,
        hint=data["hint"] if "hint" in data else made.hint,
        absence=made.absence,
        needs_paragraphs=made.needs_paragraphs,
        needs_humans=str(OPM.isHuman) in used,
        tests=tests,
        graph=graph,
        shape=made.shape,
        reading=made.reading,
        template=made.template,
        spec=data.get("spec"),
        kinds=made.kinds,
        needs_zoom=made.needs_zoom,
    )
    return rule, []


def compiled_rule(data: dict, rule_id: str, terms: dict, severity: str) -> sablony.Compiled:
    """Přeložený zápis (spec), nebo tvar a texty tak, jak jsou v sadě"""
    if "spec" not in data:
        absence = data.get("absence") or ()
        if isinstance(absence, list):
            absence = tuple(name.strip() for name in absence)
        return sablony.Compiled(data["shape"], None, data["message"], data.get("hint"), absence, None,
                                data.get("needs_paragraphs", False))
    try:
        made = sablony.compile_spec(data["spec"], rule_id, terms, severity)
    except sablony.SpecError as error:
        raise sablony.SpecError([f"spec: {problem}" for problem in error.problems]) from None
    if "reading" in data and " ".join(str(data["reading"]).split()) != made.reading:
        raise sablony.SpecError([f'reading: does not agree with the spec, which reads "{made.reading}"; correct the '
                                 "reading or remove it"])
    return made


def id_problems(rule_id, prefix: str | None, seen: set) -> list[str]:
    if not isinstance(rule_id, str) or (prefix and not re.fullmatch(rf"{prefix}-\d+", rule_id)):
        problems = [f"id: the code must be {prefix or '<prefix>'}-<number>, e.g. {prefix or 'LIB'}-001"]
    elif rule_id in seen:
        problems = ["the code is used by another rule of the set"]
    else:
        problems = []
    if isinstance(rule_id, str):
        seen.add(rule_id)
    return problems


def is_text(value) -> bool:
    return isinstance(value, str) and bool(value.strip())


def source_problems(data: dict) -> list[str]:
    """Známá pole, věta pravidla a právě jedno ze spec a shape"""
    problems = []
    unknown = sorted(set(data) - RULE_FIELDS)
    if unknown:
        problems.append(f"unknown field(s) {', '.join(unknown)} (known: {', '.join(sorted(RULE_FIELDS))})")
    if not is_text(data.get("text")):
        problems.append("text: the sentence of the rule is required")
    if "spec" in data and "shape" in data:
        problems.append("a rule has either spec (a template) or shape (SHACL), not both")
    elif "spec" not in data and not is_text(data.get("shape")):
        problems.append("a rule needs spec (a template) or shape (a SHACL shape in Turtle)")
    if "reading" in data and "spec" not in data:
        problems.append("reading: is written by the program from spec; a rule with a shape has none")
    return problems


def option_problems(data: dict) -> list[str]:
    problems = []
    if data.get("severity", "E") not in SEVERITIES:
        problems.append(f"severity: E, W or I, not {data['severity']!r}")
    if not isinstance(data.get("enabled", True), bool):
        problems.append("enabled: true or false")
    if data.get("profile", "both") not in PROFILES:
        problems.append(f"profile: both, iso or opcloud, not {data['profile']!r}")
    return problems


def text_problems(data: dict) -> list[str]:
    """Hlášení a rada"""
    problems = []
    if "spec" not in data and not is_text(data.get("message")):
        problems.append("message: the text of the report is required for a rule with a shape")
    for key in ("message", "hint"):
        text = data.get(key)
        if isinstance(text, str):
            problems += [f"{key}: {problem}" for problem in placeholder_problems(text)]
        elif text is not None:
            problems.append(f"{key}: must be a text")
    return problems


def placeholder_problems(text: str) -> list[str]:
    try:
        names = {name for _, name, _, _ in string.Formatter().parse(text) if name is not None}
    except ValueError as error:
        return [f"not a valid text with placeholders ({error}); write a literal brace as {{{{ or }}}}"]
    unknown = sorted(names - PLACEHOLDERS)
    if not unknown:
        return []
    return [f"unknown placeholder(s) {', '.join(f'{{{name}}}' for name in unknown)} "
            f"(known: {', '.join(sorted(PLACEHOLDERS))})"]


def absence_problems(data: dict) -> list[str]:
    """absence a needs_paragraphs píše autor jen u tvaru, u zápisu je určí šablona"""
    if "spec" in data:
        return [f"{key}: for a rule with a spec the program sets it from the template"
                for key in ("absence", "needs_paragraphs") if key in data]
    problems = []
    absence = data.get("absence")
    names = isinstance(absence, list) and absence and all(is_text(name) for name in absence)
    if not names and absence is not True and absence not in (False, None):
        problems.append("absence: true (the names of the reported thing) or a list of names")
    if not isinstance(data.get("needs_paragraphs", False), bool):
        problems.append("needs_paragraphs: true or false")
    return problems


def test_problems(tests, required: bool) -> list[str]:
    """required = musí být aspoň jeden model, který projde, a jeden, který neprojde"""
    if not isinstance(tests, list) or (required and not tests):
        return ["tests: a rule with a shape needs tests: at least one model that passes (ok) and one that fails"]
    problems = []
    kinds = set()
    for number, test in enumerate(tests, start=1):
        if not isinstance(test, dict):
            problems.append(f"test {number}: must be a mapping (ok: <OPL> or fail: <OPL> with findings: <n>)")
            continue
        problems += [f"test {number}: {problem}" for problem in one_test_problems(test)]
        kinds |= set(test) & {"ok", "fail"}
    if problems or not required:
        return problems
    for kind, what in (("ok", "passes (ok)"), ("fail", "fails (fail)")):
        if kind not in kinds:
            problems.append(f"tests: at least one model that {what} is needed")
    return problems


def one_test_problems(test: dict) -> list[str]:
    problems = []
    unknown = sorted(set(test) - TEST_FIELDS)
    if unknown:
        problems.append(f"unknown field(s) {', '.join(unknown)}")
    kinds = [kind for kind in ("ok", "fail") if kind in test]
    if len(kinds) != 1 or not is_text(test[kinds[0]]):
        return problems + ["exactly one of ok and fail, with the OPL text of the model"]
    findings = test.get("findings")
    if kinds == ["fail"] and (isinstance(findings, bool) or not isinstance(findings, int) or findings < 1):
        problems.append("findings: how many reports of this rule the model gives (1 or more)")
    if kinds == ["ok"] and findings is not None:
        problems.append("a model that passes has no findings")
    humans = test.get("humans")
    if humans is not None and not (isinstance(humans, list) and all(isinstance(name, str) for name in humans)):
        problems.append("humans: a list of names")
    return problems
