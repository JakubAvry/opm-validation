"""Domain rule sets: the rules of one domain added to the rules of the norm.

A set is one YAML file (domeny/<name>.yaml); a rule is a spec (a template of sablony.py) or a SHACL shape, with
test models. Loading checks the structure, the SHACL (meta-SHACL, SPARQL only SELECT) and that every opm: term is
in ontologie.ttl; a set that fails is not used. A set never changes a rule of the norm.

Usage: python -m opmvalid.domena --help; in code: validate.check(text, domain=[load("domeny/knihovna.yaml")])
"""
from __future__ import annotations

import re
import string
import sys
import time
from dataclasses import dataclass, field, replace
from functools import lru_cache
from pathlib import Path

import yaml
from pyshacl import validate as shacl_validate
from pyshacl.validate import meta_validate
from rdflib import RDF, BNode, Graph, Literal, Namespace, URIRef
from rdflib.plugins.sparql import prepareQuery

from . import config, sablony

OPM = Namespace(config.OPM_NS)
SH = Namespace("http://www.w3.org/ns/shacl#")
NORM_SHAPES = config.HERE / "tvary.ttl"
ONTOLOGY_VERSION = 1          # the form of the RDF (opmvalid/ontologie.ttl) the shapes of a set are written for
RESERVED = {"OPM", "OPC"}     # prefixes of the norm and of the OPCloud profile
SET_FIELDS = {"domain", "prefix", "title", "ontology", "terms", "rules", "witness"}
RULE_FIELDS = {"id", "text", "reading", "spec", "shape", "severity", "enabled", "profile", "message", "hint", "tests",
               "origin", "absence", "needs_paragraphs"}
TEST_FIELDS = {"ok", "fail", "findings", "humans"}
SEVERITIES = ("E", "W", "I")
UNCHECKED = ("14.2.2.6", "9.2.2", "14.2.1.3")   # a test does not check its rule: no OPD paragraphs, no list of
#                                                   humans, no in-zoom of the process it is about
PROFILES = ("both", "iso", "opcloud")
# values validate.context fills for any focus; other names would be shown as "…"
PLACEHOLDERS = {"sentence", "line", "thing", "object", "process", "opd", "exhibitor", "feature", "name", "value",
                "n", "state", "states", "source", "target", "kind", "property"}
FORBIDDEN = {SH.ask: "an ASK query (only SELECT)", SH.construct: "a CONSTRUCT query (only SELECT)",
             SH.update: "a SPARQL update (only SELECT)", SH.rule: "SHACL rules (Advanced Features)",
             SH.target: "custom targets (Advanced Features)", SH.entailment: "sh:entailment",
             SH.shapesGraph: "sh:shapesGraph", SH.jsLibrary: "SHACL-JS", SH.jsFunctionName: "SHACL-JS"}
HEADER = """@prefix sh:   <http://www.w3.org/ns/shacl#> .
@prefix opm:  <{opm}> .
@prefix opms: <https://example.org/opm/shapes#> .
@prefix rdf:  <http://www.w3.org/1999/02/22-rdf-syntax-ns#> .
@prefix rdfs: <http://www.w3.org/2000/01/rdf-schema#> .
@prefix xsd:  <http://www.w3.org/2001/XMLSchema#> .
@prefix owl:  <http://www.w3.org/2002/07/owl#> .
@prefix dom:  <{dom}> .
"""


class DomainError(Exception):
    """A domain rule set that cannot be used; the message says which file, rule and why."""


@dataclass
class Rule:
    id: str
    text: str
    severity: str
    enabled: bool
    profile: str
    message: str
    hint: str | None
    absence: object           # True: the names of the focus; a tuple: these names; "any": any unreadable
                              # sentence (a template about a thing without a name); (): not about a missing fact
    needs_paragraphs: bool
    needs_humans: bool        # the shape uses opm:isHuman (known only with a list of humans)
    tests: list
    graph: Graph              # the shape, with opm:rule and opm:profile on its nodes
    shape: str = ""           # the shape as Turtle (written by hand, or made from the spec)
    reading: str | None = None    # the rule written back from its spec (rules with a spec only)
    template: str | None = None   # the template of the spec
    spec: dict | None = None      # the spec as written
    kinds: frozenset = frozenset()    # kinds its selectors name (a rule with a spec; P1: things without a kind)
    needs_zoom: object = ()           # True: needs an in-zoom (order rules); names: needs the in-zoom of these


@dataclass
class DomainSet:
    name: str
    prefix: str
    title: str
    path: Path
    mtime: int
    rules: list
    witness: str | None = None    # a model that passes the norm and the enabled rules of the set
    terms: dict = field(default_factory=dict)    # the named selectors of the set
    only: str | None = None       # a copy of the set with this one rule (to run its tests), see single()

    @property
    def key(self) -> tuple:
        """Identity for caches: the file, the time it was changed and, for a copy with one rule, the rule with its
        shape (add tries several candidates under one id)."""
        return str(self.path), self.mtime, self.only, tuple((r.shape, r.profile) for r in self.rules if self.only)

    def shapes(self, profile: str) -> tuple:
        """The shapes of the enabled rules for the profile, and node -> catalogue code for every node of them."""
        g, rule_of = Graph(), {}
        for r in self.rules:
            if r.enabled and r.profile in ("both", profile):
                g += r.graph
                rule_of.update(nodes_of(r.graph, r.id))
        return g, rule_of


def namespace(name: str) -> str:
    return f"{config.DOMAIN_NS}{name}#"


def nodes_of(g: Graph, code: str) -> dict:
    """Every node of the shapes that carry opm:rule code: the shape and the blank nodes under it."""
    out, todo = {}, [s for s, o in g.subject_objects(OPM.rule) if str(o) == code]
    while todo:
        n = todo.pop()
        if n in out:
            continue
        out[n] = code
        todo += [o for o in g.objects(n, None) if isinstance(o, BNode)]
    return out


@lru_cache(maxsize=1)
def declared_terms() -> frozenset:
    onto = Graph().parse(config.ONTOLOGY)
    return frozenset(str(s) for s in onto.subjects(RDF.type, None) if str(s).startswith(config.OPM_NS))


@lru_cache(maxsize=1)
def norm_prefixes() -> Graph:
    """The prefix declarations of the norm (opms:prefixes in tvary.ttl), which SPARQL of a set may use."""
    norm, g = Graph().parse(NORM_SHAPES), Graph()
    for node in set(norm.subjects(SH.declare, None)):
        for d in norm.objects(node, SH.declare):
            g.add((node, SH.declare, d))
            for t in norm.triples((d, None, None)):
                g.add(t)
    return g


_CACHE: dict = {}


def load(path) -> DomainSet:
    """The set in the file (checked on load); the same file unchanged since the last call is not read again."""
    p = Path(path).resolve()
    try:
        mtime = p.stat().st_mtime_ns
    except OSError as e:
        raise DomainError(f"{path}: cannot read the file ({e.strerror})") from None
    key = (str(p), mtime)
    if key not in _CACHE:
        _CACHE[key] = read(p, mtime)
    return _CACHE[key]


def combine(sets: list) -> None:
    """Sets used together: each once, and no two with the same prefix (so their codes cannot clash)."""
    names, prefixes = [s.name for s in sets], [s.prefix for s in sets]
    for what, values in (("set", names), ("prefix", prefixes)):
        twice = sorted({v for v in values if values.count(v) > 1})
        if twice:
            raise DomainError(f"domain rule sets: the {what} {', '.join(twice)} is used more than once")


def records(sets: list) -> dict:
    """Code -> what the report needs of a domain rule (texts, severity, set, suppression)."""
    return {r.id: {"message": r.message, "hint": r.hint, "severity": r.severity, "domain": s.name,
                   "absence": r.absence, "needs_paragraphs": r.needs_paragraphs, "needs_humans": r.needs_humans,
                   "kinds": r.kinds, "needs_zoom": r.needs_zoom}
            for s in sets for r in s.rules if r.enabled}


def read(p: Path, mtime: int) -> DomainSet:
    try:
        data = yaml.safe_load(p.read_text(encoding="utf-8-sig"))
    except (OSError, UnicodeDecodeError) as e:
        raise DomainError(f"{p.name}: cannot read the file ({e})") from None
    except yaml.YAMLError as e:
        raise DomainError(f"{p.name}: not valid YAML ({' '.join(str(e).split())})") from None
    if not isinstance(data, dict):
        raise DomainError(f"{p.name}: a domain rule set is a YAML mapping (domain, prefix, ontology, rules)")
    errors = []
    unknown = sorted(set(data) - SET_FIELDS)
    if unknown:
        errors.append(f"unknown field(s) {', '.join(unknown)} (known: {', '.join(sorted(SET_FIELDS))})")
    name, prefix = data.get("domain"), data.get("prefix")
    if not isinstance(name, str) or not re.fullmatch(r"[A-Za-z0-9_-]+", name):
        errors.append("domain: the name of the set (letters, digits, - and _) is required")
    elif name != p.stem:
        errors.append(f'domain: is "{name}", but the file is named "{p.name}"; they must agree')
    if not isinstance(prefix, str) or not re.fullmatch(r"[A-Z][A-Z0-9]*", prefix):
        errors.append("prefix: the prefix of the rule codes (capital letters and digits, e.g. LIB) is required")
        prefix = None
    elif prefix in RESERVED:
        errors.append(f"prefix: {prefix} is reserved (OPM = rules of the norm, OPC = OPCloud profile)")
    if data.get("ontology") != ONTOLOGY_VERSION:
        errors.append(f"ontology: is {data.get('ontology')!r}; this validator reads sets written for the RDF form "
                      f"{ONTOLOGY_VERSION} (ontology: {ONTOLOGY_VERSION})")
    terms, term_problems = sablony.term_problems(data.get("terms"))
    errors += term_problems
    for key, kind in (("title", str), ("witness", str)):
        if data.get(key) is not None and not isinstance(data[key], kind):
            errors.append(f"{key}: must be a {'text' if kind is str else 'mapping'}")
    rules = data.get("rules", [])
    if not isinstance(rules, list):
        errors.append("rules: must be a list")
        rules = []
    out, seen = [], set()
    for i, r in enumerate(rules, 1):
        rule, problems = read_rule(r, i, prefix, name if isinstance(name, str) else "x", seen, terms)
        errors += problems
        if rule is not None:
            out.append(rule)
    if not errors and out:
        errors += meta_check(out)
    if errors:
        raise DomainError(f"{p.name}: the domain rule set cannot be used:\n  " + "\n  ".join(errors))
    return DomainSet(name, prefix, data.get("title") or name, p, mtime, out, data.get("witness"), terms=terms)


def read_rule(r, i: int, prefix: str | None, name: str, seen: set, terms: dict) -> tuple:
    """One rule: (Rule or None, problems). A rule with a spec gets its shape, reading and default texts from the
    templates (opmvalid/sablony.py); then both kinds of rule go through the same checks of the shape."""
    if not isinstance(r, dict):
        return None, [f"rule {i}: must be a mapping (id, text, spec or shape, tests)"]
    rid = r.get("id")
    where = rid if isinstance(rid, str) else f"rule {i}"
    problems = []

    def bad(text: str) -> None:
        problems.append(f"{where}: {text}")

    if not isinstance(rid, str) or prefix and not re.fullmatch(rf"{re.escape(prefix)}-\d+", rid):
        bad(f"id: the code must be {prefix or '<prefix>'}-<number>, e.g. {prefix or 'LIB'}-001")
    elif rid in seen:
        bad("the code is used by another rule of the set")
    seen.add(rid)
    unknown = sorted(set(r) - RULE_FIELDS)
    if unknown:
        bad(f"unknown field(s) {', '.join(unknown)} (known: {', '.join(sorted(RULE_FIELDS))})")
    if not isinstance(r.get("text"), str) or not r["text"].strip():
        bad("text: the sentence of the rule is required")
    has_spec = "spec" in r
    if has_spec and "shape" in r:
        bad("a rule has either spec (a template) or shape (SHACL), not both")
    elif not has_spec and (not isinstance(r.get("shape"), str) or not r["shape"].strip()):
        bad("a rule needs spec (a template) or shape (a SHACL shape in Turtle)")
    if "reading" in r and not has_spec:
        bad("reading: is written by the program from spec; a rule with a shape has none")
    severity, enabled, profile = r.get("severity", "E"), r.get("enabled", True), r.get("profile", "both")
    if severity not in SEVERITIES:
        bad(f"severity: E, W or I, not {severity!r}")
    if not isinstance(enabled, bool):
        bad("enabled: true or false")
    if profile not in PROFILES:
        bad(f"profile: both, iso or opcloud, not {profile!r}")
    message, hint = r.get("message"), r.get("hint")
    if not has_spec and (not isinstance(message, str) or not message.strip()):
        bad("message: the text of the report is required for a rule with a shape")
    for key, text in (("message", message), ("hint", hint)):
        if isinstance(text, str):
            problems += [f"{where}: {key}: {p}" for p in placeholder_problems(text)]
        elif text is not None:
            bad(f"{key}: must be a text")
    absence, needs_paragraphs = r.get("absence", ()), r.get("needs_paragraphs", False)
    if has_spec:
        for key in ("absence", "needs_paragraphs"):
            if key in r:
                bad(f"{key}: for a rule with a spec the program sets it from the template")
        absence, needs_paragraphs = (), False
    elif absence is True:
        pass
    elif isinstance(absence, list) and absence and all(isinstance(a, str) and a.strip() for a in absence):
        absence = tuple(a.strip() for a in absence)
    elif absence in ((), False, None):
        absence = ()
    else:
        bad("absence: true (the names of the reported thing) or a list of names")
        absence = ()
    if not isinstance(needs_paragraphs, bool):
        bad("needs_paragraphs: true or false")
    tests = r.get("tests") or [] if has_spec else r.get("tests")
    problems += [f"{where}: {p}" for p in test_problems(tests, required=not has_spec)]
    if r.get("origin") is not None and not isinstance(r["origin"], dict):
        bad("origin: must be a mapping")
    if problems:
        return None, problems
    shape, reading, template = r.get("shape"), None, None
    if has_spec:
        try:
            made = sablony.compile_spec(r["spec"], rid, terms, severity)
        except sablony.SpecError as e:
            return None, [f"{rid}: spec: {p}" for p in e.problems]
        if "reading" in r and " ".join(str(r["reading"]).split()) != made.reading:
            return None, [f'{rid}: reading: does not agree with the spec, which reads "{made.reading}"; correct the '
                          "reading or remove it"]
        shape, reading, template, absence = made.shape, made.reading, made.template, made.absence
        needs_paragraphs, kinds, needs_zoom = made.needs_paragraphs, made.kinds, made.needs_zoom
        message = message or made.message
        hint = hint if "hint" in r else made.hint
    else:
        kinds, needs_zoom = frozenset(), ()
    graph, shape_problems, used = read_shape(shape, rid, profile, name)
    if shape_problems:
        return None, [f"{rid}: {p}" for p in shape_problems]
    return Rule(rid, " ".join(r["text"].split()), severity, enabled, profile, message, hint, absence,
                needs_paragraphs, str(OPM.isHuman) in used, tests, graph, shape, reading, template, r.get("spec"),
                kinds, needs_zoom), []


def placeholder_problems(text: str) -> list:
    try:
        names = {f for _, f, _, _ in string.Formatter().parse(text) if f is not None}
    except ValueError as e:
        return [f"not a valid text with placeholders ({e}); write a literal brace as {{{{ or }}}}"]
    unknown = sorted(n for n in names if n not in PLACEHOLDERS)
    return [f"unknown placeholder(s) {', '.join('{' + n + '}' for n in unknown)} "
            f"(known: {', '.join(sorted(PLACEHOLDERS))})"] if unknown else []


def test_problems(tests, required: bool = True) -> list:
    """Problems of the tests of a rule; required: a rule with a shape needs a passing and a failing model."""
    if not isinstance(tests, list) or (required and not tests):
        return ["tests: a rule with a shape needs tests: at least one model that passes (ok) and one that fails"]
    problems, kinds = [], set()
    for j, t in enumerate(tests, 1):
        if not isinstance(t, dict):
            problems.append(f"test {j}: must be a mapping (ok: <OPL> or fail: <OPL> with findings: <n>)")
            continue
        unknown = sorted(set(t) - TEST_FIELDS)
        if unknown:
            problems.append(f"test {j}: unknown field(s) {', '.join(unknown)}")
        given = [k for k in ("ok", "fail") if k in t]
        if len(given) != 1 or not isinstance(t[given[0]], str) or not t[given[0]].strip():
            problems.append(f"test {j}: exactly one of ok and fail, with the OPL text of the model")
            continue
        kinds.add(given[0])
        findings = t.get("findings")
        if given[0] == "fail" and (isinstance(findings, bool) or not isinstance(findings, int) or findings < 1):
            problems.append(f"test {j}: findings: how many reports of this rule the model gives (1 or more)")
        if given[0] == "ok" and findings is not None:
            problems.append(f"test {j}: a model that passes has no findings")
        humans = t.get("humans")
        if humans is not None and not (isinstance(humans, list) and all(isinstance(h, str) for h in humans)):
            problems.append(f"test {j}: humans: a list of names")
    if problems:
        return problems
    missing = [k for k in ("ok", "fail") if k not in kinds] if required else []
    return [f"tests: at least one model that {'passes (ok)' if k == 'ok' else 'fails (fail)'} is needed"
            for k in missing]


SHORT = ((config.OPM_NS, "opm:"), ("https://example.org/opm/shapes#", "opms:"), (str(SH), "sh:"))


def short(node, ns: str | None = None) -> str:
    """A node as written in Turtle: opm:name, sh:minCount, LIB-001 for a node of the namespace ns of the set."""
    text = str(node)
    if ns and text.startswith(ns):
        return text[len(ns):]
    for base, p in SHORT:
        if text.startswith(base):
            return p + text[len(base):]
    return f"<{text}>"


def read_shape(text: str, rid: str, profile: str, name: str) -> tuple:
    """The shape as a graph, its problems (checks 2 and 3 except meta-SHACL) and the opm: terms it uses."""
    ns = namespace(name)
    try:
        g = Graph().parse(data=HEADER.format(opm=config.OPM_NS, dom=ns) + text, format="turtle")
    except Exception as e:  # noqa: BLE001  any parser error is a problem of the rule
        return None, [f"shape: not valid Turtle ({' '.join(str(e).split())[:300]})"], set()
    problems = []
    named = {s for s in g.subjects() if isinstance(s, URIRef)}
    if not named:
        problems.append(f"shape: defines no node of the set (write e.g. dom:{rid} a sh:NodeShape ; …)")
    outside = sorted(short(s) for s in named if not str(s).startswith(ns))
    if outside:
        problems.append(f"shape: nodes outside the namespace of the set (dom:): {', '.join(outside)}; a set may "
                        "not add to the shapes of the norm or to the ontology")
    for s in sorted(named, key=str):
        if not str(s).startswith(ns):
            continue
        codes = {str(o) for o in g.objects(s, OPM.rule)}
        if codes != {rid}:
            problems.append(f'shape: dom:{short(s, ns)} must carry opm:rule "{rid}"'
                            + (f" (has {', '.join(sorted(codes))})" if codes else ""))
        given = {str(o) for o in g.objects(s, OPM.profile)}
        if given and given != {profile}:
            problems.append(f"shape: dom:{short(s, ns)} has opm:profile {', '.join(sorted(given))}, the rule has "
                            f"profile {profile}")
        elif not given:
            g.add((s, OPM.profile, Literal(profile)))
    for pred, what in FORBIDDEN.items():
        if (None, pred, None) in g:
            problems.append(f"shape: {what} is not allowed")
    used = {str(t) for triple in g for t in triple if isinstance(t, URIRef) and str(t).startswith(config.OPM_NS)}
    for holder, query in g.subject_objects(SH.select):
        declared = {}
        for node in g.objects(holder, SH.prefixes):
            for source in (g, norm_prefixes()):
                for d in source.objects(node, SH.declare):
                    declared[str(source.value(d, SH.prefix))] = str(source.value(d, SH.namespace))
        sparql_problems, terms = check_sparql(str(query), declared)
        problems += [f"SPARQL: {p}" for p in sparql_problems]
        used |= terms
    undeclared = sorted(short(t) for t in used - declared_terms())
    if undeclared:
        problems.append(f"terms not declared in the ontology (opmvalid/ontologie.ttl): {', '.join(undeclared)}")
    return g, problems, used


LITERAL = re.compile(r'"""[\s\S]*?"""|\'\'\'[\s\S]*?\'\'\'|"(?:[^"\\\n]|\\.)*"|\'(?:[^\'\\\n]|\\.)*\'')
IRI = re.compile(r"<[^<>\"{}|^`\\\s]*>")


def check_sparql(query: str, declared: dict) -> tuple:
    """Problems of one SPARQL query of a shape, and the opm: terms it uses."""
    plain = LITERAL.sub(" ", query)
    prolog = re.compile(r"(?i)\bPREFIX\s+([A-Za-z][\w.-]*|):\s*<([^>]*)>")
    own = dict(prolog.findall(plain))
    iris = IRI.findall(prolog.sub(" ", plain))            # the IRIs of the query, not of its prefix declarations
    body = re.sub(r"#[^\n]*", " ", IRI.sub(" ", plain))
    problems = [f"{word} is not allowed in a SHACL-SPARQL query" for word in ("VALUES", "MINUS", "SERVICE")
                if re.search(rf"(?i)\b{word}\b", body)]
    names = re.findall(r"(?<![\w?$:])([A-Za-z][\w-]*|):([A-Za-z_\d][\w-]*)", body)
    prefixes = {**declared, **own}
    missing = sorted({p for p, _ in names if p not in prefixes})
    if missing:
        problems.append(f"prefix(es) {', '.join(p + ':' for p in missing)} not declared (sh:prefixes opms:prefixes "
                        "declares opm:, xsd:, rdf:)")
    terms = {prefixes[p] + local for p, local in names if prefixes.get(p) == config.OPM_NS}
    terms |= {i[1:-1] for i in iris if i[1:-1].startswith(config.OPM_NS)}
    if not problems:
        head = "".join(f"PREFIX {p}: <{n}>\n" for p, n in declared.items())
        try:
            form = prepareQuery(head + query).algebra.name
            if form != "SelectQuery":
                problems.append(f"sh:select needs a SELECT query, not {form.replace('Query', '').upper()}")
        except Exception as e:  # noqa: BLE001  any parser error is a problem of the rule
            problems.append(f"the query does not parse ({' '.join(str(e).split())[:300]})")
    return problems, terms


def meta_check(rules: list) -> list:
    """The shapes conform to SHACL (meta-SHACL of pySHACL); checked for the whole set, then rule by rule."""
    def problems(g: Graph) -> list:
        try:
            conforms, results, _ = meta_validate(g + norm_prefixes(), inference="none")
        except Exception as e:  # noqa: BLE001  pySHACL could not even read the shapes
            return [" ".join(str(e).split())[:300]]
        if conforms:
            return []
        out = []
        for r in results.subjects(RDF.type, SH.ValidationResult):
            path = results.value(r, SH.resultPath)
            out.append(f"{results.value(r, SH.resultMessage)}" + (f" ({short(path)})" if path is not None else ""))
        return sorted(set(out)) or ["does not conform to SHACL"]

    whole = Graph()
    for r in rules:
        whole += r.graph
    if problems(whole):
        return [f"{r.id}: shape: not valid SHACL: {'; '.join(p)}" for r in rules for p in [problems(r.graph)] if p]
    return [f"{r.id}: shape: the SHACL engine cannot run it: {p}" for r in rules for p in [dry_run(r.graph)] if p]


def dry_run(g: Graph) -> str:
    """The shape run once on a graph with a node of each class it targets: pySHACL reads a SPARQL constraint only for
    a focus node, so only a run shows a query it cannot evaluate (e.g. a nested SELECT without $this). '' = runs."""
    data = Graph()
    for i, cls in enumerate(sorted(set(g.objects(None, SH.targetClass)), key=str)):
        data.add((URIRef(f"urn:probe:c{i}"), RDF.type, cls))
    props = set(g.objects(None, SH.targetSubjectsOf)) | set(g.objects(None, SH.targetObjectsOf))
    for i, prop in enumerate(sorted(props, key=str)):
        data.add((URIRef(f"urn:probe:s{i}"), prop, URIRef(f"urn:probe:o{i}")))
    try:
        _, results, _ = shacl_validate(data, shacl_graph=g + norm_prefixes(), inference="none", allow_warnings=True)
    except Exception as e:  # noqa: BLE001  any failure of the engine is a problem of the shape
        return " ".join(str(e).split())[:300]
    return "" if isinstance(results, Graph) else " ".join(str(results).split())[:300]


# ---------------------------------------------------------------- check: the tests of the rules and the witness

def single(s: DomainSet, rule: Rule) -> DomainSet:
    """The set with only this rule, enabled: its tests are not changed by the other rules of the set, and a disabled
    rule can be tested too."""
    return replace(s, rules=[replace(rule, enabled=True)], only=rule.id)


def profile_of(rule: Rule) -> str:
    return "opcloud" if rule.profile == "opcloud" else "iso"


def unfilled(report: dict) -> bool:
    return any("…" in e["message"] or "…" in (e["hint"] or "") for e in report["entries"])


def run_tests(s: DomainSet, rule: Rule) -> list:
    """The tests of one rule, run with the rule alone: kind (ok, fail), want, got, problems, seconds. A test model
    must be valid by the norm, so that a report of the rule is the rule at work."""
    from . import validate                  # validate imports this module
    alone, out = single(s, rule), []
    for t in rule.tests:
        kind = "ok" if "ok" in t else "fail"
        want = 0 if kind == "ok" else t["findings"]
        humans = set(t["humans"]) if t.get("humans") is not None else None
        start = time.perf_counter()
        report = validate.check(t[kind], profile_of(rule), humans, domain=[alone])
        got = sum(e["code"] == rule.id for e in report["entries"])
        problems = [] if got == want else [f"{got} reports of {rule.id}, want {want}"]
        problems += [f"the rule is not checked on this model: {e['message']}" for e in report["entries"]
                     if e["code"] == "NOT-CHECKED" and e["iso"] in UNCHECKED
                     and re.search(rf"[(, ]{re.escape(rule.id)}[,)]", e["message"])]
        norm =[f'{e["severity"]} {e["code"]} line {e["line"]}' for e in report["entries"]
                if not e.get("domain") and e["severity"] in ("E", "W")]
        if norm:
            problems.append(f"the model is not valid by the norm ({', '.join(norm)})")
        if unfilled(report):
            problems.append("a message or hint of a report is not filled (…)")
        out.append({"kind": kind, "want": want, "got": got, "problems": problems,
                    "seconds": time.perf_counter() - start})
    return out


def run_witness(s: DomainSet) -> dict | None:
    """The witness against the norm and the enabled rules of the set, in each profile the enabled rules use; None
    when the set has no witness."""
    from . import validate
    if not s.witness:
        return None
    profiles = sorted({profile_of(r) for r in s.rules if r.enabled} or {"iso"})
    problems, start = [], time.perf_counter()
    for profile in profiles:
        report = validate.check(s.witness, profile, None, domain=[s])
        problems += [f'{profile}: {e["severity"]} {e["code"]} line {e["line"]}: {e["message"]}'
                     for e in report["entries"] if e["severity"] in ("E", "W")]
        if unfilled(report):
            problems.append(f"{profile}: a message or hint of a report is not filled (…)")
    return {"profiles": profiles, "problems": problems, "seconds": time.perf_counter() - start}


def check(path) -> dict:
    """The check of a set: loading (checks 1 to 3), the tests of every rule (disabled rules too) and the witness."""
    try:
        s = load(path)
    except DomainError as e:
        return {"path": str(path), "set": None, "error": str(e), "rules": [], "witness": None, "ok": False}
    rules = [{"id": r.id, "template": r.template, "enabled": r.enabled, "tests": run_tests(s, r)} for r in s.rules]
    witness = run_witness(s)
    ok = all(not t["problems"] for r in rules for t in r["tests"]) and not (witness and witness["problems"])
    return {"path": str(path), "set": s, "error": None, "rules": rules, "witness": witness, "ok": ok}


def format_check(result: dict) -> str:
    name = Path(result["path"]).name
    if result["set"] is None:
        return f"{result['error']}\ncheck {name}: FAILED (the set cannot be loaded)"
    s = result["set"]
    lines = [f"{name}: {s.title}; {len(s.rules)} rules, {sum(r.enabled for r in s.rules)} enabled; loaded "
             "(structure, valid SHACL, terms of the ontology)"]
    failed = []
    for r in result["rules"]:
        bad = [f"test {j} ({t['kind']}): {'; '.join(t['problems'])}" for j, t in enumerate(r["tests"], 1)
               if t["problems"]]
        failed += [r["id"]] if bad else []
        note = (" (disabled)" if not r["enabled"] else "") + (" (no tests)" if not r["tests"] else "")
        lines.append(f"  {'BAD' if bad else 'ok '} {r['id']:<10} {r['template'] or 'shape':<11} "
                     f"{len(r['tests'])} tests {sum(t['seconds'] for t in r['tests']):5.1f} s{note}")
        lines += [f"        {b}" for b in bad]
    w = result["witness"]
    if w is None:
        lines.append("  W   witness    none: the set is not shown to be free of contradictions (add a model that "
                     "passes the norm and all enabled rules as witness:)")
    else:
        lines.append(f"  {'BAD' if w['problems'] else 'ok '} witness    profile {', '.join(w['profiles'])}"
                     f"       {w['seconds']:5.1f} s")
        lines += [f"        {p}" for p in w["problems"]]
        failed += ["witness"] if w["problems"] else []
    lines.append(f"check {name}: " + ("passed" if result["ok"] else f"FAILED ({', '.join(failed)})"))
    return "\n".join(lines)


# ---------------------------------------------------------------- list, show, export

def format_list(s: DomainSet) -> str:
    lines = [f"{s.name}: {s.title} ({len(s.rules)} rules, prefix {s.prefix})"]
    for r in s.rules:
        lines.append(f"  {r.id:<10} {'on ' if r.enabled else 'off'} {r.severity} {r.profile:<7} "
                     f"{r.template or 'shape':<11} {r.reading or r.text}")
    return "\n".join(lines)


def indent(text: str, by: str = "    ") -> str:
    return "\n".join(by + line for line in text.rstrip().splitlines())


def format_show(s: DomainSet, code: str) -> str:
    """One rule as a whole: sentence, reading, spec, SHACL shape, texts and its tests run."""
    rule = next((r for r in s.rules if r.id == code), None)
    if rule is None:
        raise DomainError(f"{s.path.name}: no rule {code} (rules: {', '.join(r.id for r in s.rules)})")
    absence = ("the names of the reported thing" if rule.absence is True else "any unreadable sentence"
               if rule.absence == "any" else ", ".join(rule.absence))
    suppressed = [f"when an unreadable sentence names {absence}" if rule.absence else "",
                  "without OPD paragraphs" if rule.needs_paragraphs else "",
                  ("without an in-zoom" if rule.needs_zoom is True else "without the in-zoom of "
                   + ", ".join(rule.needs_zoom)) if rule.needs_zoom else "",
                  "without a list of humans (the shape uses opm:isHuman)" if rule.needs_humans else ""]
    lines = [f"{rule.id} (set {s.name}, {s.path.name})", f"  text:      {rule.text}"]
    if rule.reading:
        lines.append(f"  reading:   {rule.reading}")
    lines += [f"  written:   {'template ' + rule.template if rule.template else 'SHACL shape'}; severity "
              f"{rule.severity}, profile {rule.profile}, {'enabled' if rule.enabled else 'disabled'}",
              f"  not reported: {'; '.join(x for x in suppressed if x) or '-'}",
              f"  message:   {rule.message}", f"  hint:      {rule.hint or '-'}"]
    if rule.spec is not None:
        lines += ["  spec:", indent(yaml.safe_dump(rule.spec, sort_keys=False, allow_unicode=True).strip())]
    lines += ["  shape:", indent(rule.shape.strip())]
    results = run_tests(s, rule)
    lines.append(f"  tests ({len(results)}):" if results else "  tests: none")
    for j, (t, res) in enumerate(zip(rule.tests, results), 1):
        lines.append(f"    {'BAD' if res['problems'] else 'ok '} test {j} ({res['kind']}): {res['got']} reports "
                     f"(want {res['want']}), {res['seconds']:.1f} s" + (f"; {'; '.join(res['problems'])}"
                                                                         if res["problems"] else ""))
        lines.append(indent(t[res["kind"]].strip(), "        "))
    return "\n".join(lines)


def export_graph(sets: list, profile: str) -> Graph:
    """The shapes the validator runs for the profile: the norm and the sets, as one graph."""
    from . import validate
    combine(sets)
    g = validate.shapes_for(profile, sets)[0] + Graph()
    for prefix, ns in (("sh", str(SH)), ("opm", config.OPM_NS), ("opms", "https://example.org/opm/shapes#"),
                       ("xsd", "http://www.w3.org/2001/XMLSchema#")):
        g.bind(prefix, Namespace(ns))
    for s in sets:
        g.bind("dom" if len(sets) == 1 else f"dom_{s.name}", Namespace(namespace(s.name)))
    return g


def export_text(sets: list, profile: str) -> str:
    names = ", ".join(f"{s.name} ({s.path.name})" for s in sets)
    head = (f"# SHACL shapes of ISO 19450 (opmvalid/tvary.ttl, profile {profile}) and of the domain rule sets: "
            f"{names}.\n"
            "# Exported by python -m opmvalid.domena export; one file for any SHACL engine (data: the RDF of a model "
            "with opmvalid/ontologie.ttl).\n\n")
    return head + export_graph(sets, profile).serialize(format="turtle")


USAGE = """Domain rule sets.

python -m opmvalid.domena check <set.yaml> [...]     load the set, run the tests of every rule and the witness
python -m opmvalid.domena list <set.yaml>            the rules: code, on/off, severity, profile, template, reading
python -m opmvalid.domena show <set.yaml> <code>     one rule: sentence, reading, spec, shape, texts, tests run
python -m opmvalid.domena export <set.yaml> [...] [--profile iso|opcloud] [-o shapes.ttl]
                                                     the shapes of the norm and the sets as one Turtle file
python -m opmvalid.domena add <set.yaml> "<sentence>" [--write [N]] [--no-tests] [--severity E|W|I] [--fresh]
                                                     [--shape]
                                                     the AI proposes the rule (spec, reading, shape) and tests;
                                                     --write adds candidate N (default 1) to the set when its
                                                     tests pass; --fresh asks again instead of the kept answer;
                                                     --shape: for a sentence outside the templates, a SHACL
                                                     shape written by the AI (a stronger model)

Exit code: 0 = passed / done, 1 = check failed, 2 = wrong arguments or a set that cannot be loaded."""


def main(argv: list) -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    if not argv or argv[0] not in ("check", "list", "show", "export", "add") or len(argv) < 2:
        helped = bool(argv) and argv[0] in ("-h", "--help")
        print(USAGE, file=sys.stdout if helped else sys.stderr)
        return 0 if helped else 2
    cmd, args = argv[0], argv[1:]
    try:
        if cmd == "check":
            results = [check(a) for a in args]
            print("\n\n".join(format_check(r) for r in results))
            return 0 if all(r["ok"] for r in results) else 1
        if cmd == "add":
            return add(args)
        if cmd == "list":
            print(format_list(load(args[0])))
        elif cmd == "show":
            if len(args) != 2:
                print(USAGE, file=sys.stderr)
                return 2
            print(format_show(load(args[0]), args[1]))
        else:
            profile, out, files, i = "iso", None, [], 0
            while i < len(args):
                if args[i] in ("--profile", "-o") and i + 1 < len(args):
                    profile, out = (args[i + 1], out) if args[i] == "--profile" else (profile, args[i + 1])
                    i += 2
                    continue
                files.append(args[i])
                i += 1
            if profile not in ("iso", "opcloud") or not files:
                print(USAGE, file=sys.stderr)
                return 2
            text = export_text([load(f) for f in files], profile)
            if out:
                Path(out).write_text(text, encoding="utf-8", newline="\n")
                print(f"written {out}")
            else:
                print(text)
    except DomainError as e:
        print(e, file=sys.stderr)
        return 2
    return 0


# ---------------------------------------------------------------- add: a rule from a sentence (AI)

def next_id(s: DomainSet) -> str:
    numbers = [int(r.id.rsplit("-", 1)[1]) for r in s.rules]
    return f"{s.prefix}-{max(numbers, default=0) + 1:03}"


class _Literal(yaml.SafeDumper):
    """YAML of a rule for the file: a text over several lines (an OPL model) as a block."""


_Literal.add_representer(str, lambda d, v: d.represent_scalar("tag:yaml.org,2002:str", v, style="|" if "\n" in v
                                                                else None))


def rule_text(rule: dict) -> str:
    """The rule as an item of the list rules: of a set file (indented by two spaces)."""
    text = yaml.dump([rule], Dumper=_Literal, sort_keys=False, allow_unicode=True, width=110,
                     default_flow_style=None)
    return "".join("  " + line + "\n" for line in text.splitlines())


def insert_rule(text: str, block: str) -> str:
    """The set file with the rule added at the end of its list rules: (before the next top-level key and the
    comments above it)."""
    lines = text.splitlines(keepends=True)
    start = next((i for i, line in enumerate(lines) if line.startswith("rules:")), None)
    if start is None:
        return text.rstrip("\n") + "\n\nrules:\n" + block
    end = next((i for i in range(start + 1, len(lines)) if re.match(r"[A-Za-z_]", lines[i])), len(lines))
    while end > start + 1 and (not lines[end - 1].strip() or lines[end - 1].lstrip().startswith("#")):
        end -= 1
    if lines[start].strip() == "rules: []":
        lines[start] = "rules:\n"
    head = "".join(lines[:end]).rstrip("\n") + "\n\n"
    return head + block + ("\n" + "".join(lines[end:]) if lines[end:] else "")


def choices_of(proposal, rid: str, sentence: str, severity: str = "E", shaped=None) -> list:
    """The rules a proposal of the AI offers: each candidate's spec (step 1) or the SHACL shape of step 2 (shaped,
    for a sentence outside the templates); each as (rule data, assumptions, problems)."""
    out = [({"id": rid, "text": sentence, "spec": c.spec, "severity": severity}, c.assumptions, c.problems)
           for c in proposal.candidates]
    if shaped is not None and shaped.status == "ok":
        shape = (shaped.shape or "").replace("dom:RULE", f"dom:{rid}").replace('"RULE"', f'"{rid}"')
        rule = {"id": rid, "text": sentence, "shape": shape, "severity": severity,
                "message": f"Domain rule {rid} is not kept: {' '.join(sentence.split())}"}
        if shaped.needs_paragraphs:
            rule["needs_paragraphs"] = True
        out.append((rule, shaped.assumptions, shaped.problems))
    return out


def add(args: list) -> int:
    """python -m opmvalid.domena add <set> "<sentence>": the AI's proposal shown; with --write added to the set."""
    options = {"--write": None, "--severity": "E"}
    rest, i = [], 0
    while i < len(args):
        if args[i] == "--write":
            options["--write"] = 1
            if i + 1 < len(args) and args[i + 1].isdigit():
                options["--write"] = int(args[i + 1])
                i += 1
        elif args[i] == "--severity" and i + 1 < len(args):
            options["--severity"] = args[i + 1]
            i += 1
        elif args[i] in ("--no-tests", "--fresh", "--shape"):
            options[args[i]] = True
        else:
            rest.append(args[i])
        i += 1
    if len(rest) != 2 or options["--severity"] not in SEVERITIES:
        print(USAGE, file=sys.stderr)
        return 2
    rc, _ = add_rule(rest[0], rest[1], options["--write"], options["--severity"], bool(options.get("--no-tests")),
                     bool(options.get("--fresh")), "--write" in args and any(a.isdigit() for a in args),
                     shape=bool(options.get("--shape")))
    return rc


def propose_rule(path, sentence: str, severity: str = "E", no_tests: bool = False, fresh: bool = False,
                 shape: bool = False) -> dict:
    """The AI's proposal for a sentence as data (python -m opmvalid.domena add and the web page show it): the set and
    the code of the new rule, the status of step 1 and its note, the candidates (reading, assumptions, rule data,
    problems, the tests run, passed) and the usage of the API for this proposal. Step 1 says outside when no
    template fits; shape: then step 2, a SHACL shape by the AI. The tests depend on the sentence only: they are
    asked at the same time as step 1 (and step 2), and used when there is a candidate. fresh: ask again instead of
    the kept answer. Raises domena_ai.AIError. Keys starting with _ hold objects."""
    from concurrent.futures import ThreadPoolExecutor

    from . import domena_ai
    s = load(path)
    rid, start = next_id(s), replace(domena_ai.USAGE)
    with ThreadPoolExecutor(max_workers=1) as pool:
        later = None if no_tests else pool.submit(domena_ai.propose_tests, sentence, s.terms, not fresh)
        proposal = domena_ai.propose(sentence, s.terms, not fresh)
        shaped = (domena_ai.propose_shape(sentence, s.terms, not fresh) if shape and proposal.status == "outside"
                  else None)
        tests = later.result() if later else []
    choices = choices_of(proposal, rid, sentence, severity, shaped)
    tests = tests if choices else []
    candidates = []
    for n, (rule, assumptions, problems) in enumerate(choices, 1):
        c = {"n": n, "rule": rule, "raw": "shape" in rule, "assumptions": list(assumptions), "compiled": not problems,
             "problems": list(problems), "usable": False, "reading": None, "shape": None, "results": [],
             "passed": False, "_made": None}
        if not problems:
            made, read_problems = read_rule({**rule, "tests": tests} if tests else rule, 1, s.prefix, s.name, set(),
                                            s.terms)
            if made is None:
                c["problems"] = read_problems
            else:
                results = run_tests(s, made) if made.tests else []
                c.update(usable=True, reading=made.reading, shape=made.shape, _made=made,
                         passed=all(not r["problems"] for r in results),
                         results=[{k: r[k] for k in ("kind", "want", "got", "problems")} | {"opl": t[r["kind"]]}
                                  for t, r in zip(made.tests, results)])
        candidates.append(c)
    u = domena_ai.USAGE
    usage = {"calls": u.calls - start.calls, "input": u.input - start.input, "cached": u.cached - start.cached,
             "output": u.output - start.output, "kept": u.cached_answers - start.cached_answers,
             "usd": u.usd - start.usd}
    return {"set": s.name, "file": s.path.name, "_path": s.path, "rid": rid, "sentence": sentence,
            "severity": severity, "status": proposal.status, "note": proposal.note, "repaired": proposal.repaired,
            "model": domena_ai.MODELS["spec"][0], "shape_model": domena_ai.MODELS["shape"][0],
            "shape_asked": shaped is not None, "shape_status": shaped.status if shaped else None,
            "shape_note": shaped.note if shaped else "", "shape_repaired": bool(shaped and shaped.repaired),
            "tests": tests, "no_tests": no_tests, "candidates": candidates, "usage": usage}


def public(p: dict) -> dict:
    """A proposal without the objects (for JSON)."""
    out = {k: v for k, v in p.items() if not k.startswith("_")}
    out["candidates"] = [{k: v for k, v in c.items() if not k.startswith("_")} for c in p["candidates"]]
    return out


def proposal_text(p: dict) -> str:
    """The proposal as the command add shows it."""
    lines = [f"Rule {p['rid']} of {p['file']}: {p['sentence']}",
             f"AI ({p['model']}): {p['status']}" + (f"; {p['note']}" if p["note"] else "")
             + ("; one spec was repaired after the compiler's problems" if p["repaired"] else "")]
    if p["status"] == "outside" and not p["shape_asked"]:
        lines.append("Outside the templates: the rule needs a SHACL shape written by the AI (a stronger model, "
                     "slower and dearer); ask for it with --shape.")
    if p["shape_asked"]:
        lines.append(f"SHACL shape by the AI ({p['shape_model']}): {p['shape_status']}"
                     + (f"; {p['shape_note']}" if p["shape_note"] else "")
                     + ("; the shape was repaired after the problems found" if p["shape_repaired"] else ""))
    for c in p["candidates"]:
        lines.append(f"\nCandidate {c['n']}" + (" (SHACL shape written by the AI, no template fits)" if c["raw"]
                                                 else ""))
        if not c["compiled"]:
            lines.append(("  not accepted: " if c["raw"] else "  does not compile: ") + "; ".join(c["problems"]))
            continue
        if not c["usable"]:
            lines.append("  cannot be used: " + "; ".join(c["problems"]))
            continue
        if c["reading"]:
            lines.append(f"  reading:     {c['reading']}")
        lines += [f"  assumption:  {a}" for a in c["assumptions"]]
        if c["rule"].get("spec") is not None:
            lines.append("  spec:\n" + indent(yaml.safe_dump(c["rule"]["spec"], sort_keys=False,
                                                              allow_unicode=True).strip()))
        lines.append("  shape:\n" + indent(c["shape"].strip()))
        for j, r in enumerate(c["results"], 1):
            lines.append(f"  {'BAD' if r['problems'] else 'ok '} test {j} ({r['kind']}): {r['got']} reports "
                         f"(want {r['want']})" + (f"; {'; '.join(r['problems'])}" if r["problems"] else ""))
            lines.append(indent(r["opl"].strip(), "        "))
        if not c["results"]:
            lines.append("  tests: none" + (" (--no-tests)" if p["no_tests"] else ""))
    u = p["usage"]
    lines.append(f"\nAPI: {u['calls']} calls, {u['input']} input tokens ({u['cached']} cached), {u['output']} output "
                 f"tokens, about {u['usd']:.3f} USD" + (f"; {u['kept']} answers kept from before" if u["kept"] else ""))
    return "\n".join(lines)


def replace_file(s: DomainSet, text: str) -> None:
    """The set file replaced by text, only when text loads as the same set (tried on a copy first)."""
    trial = s.path.with_name(f"{s.path.stem}_trial{s.path.suffix}")
    try:
        trial.write_text(re.sub(r"(?m)^domain:\s*\S+", f"domain: {trial.stem}", text, count=1), encoding="utf-8")
        read(trial, 0)
    finally:
        trial.unlink(missing_ok=True)
    s.path.write_text(text, encoding="utf-8", newline="\n")


def write_candidate(p: dict, n: int, numbered: bool = True) -> tuple:
    """Candidate n of a proposal written into its set when its tests pass (numbered: n was chosen, needed for an
    ambiguous sentence): (exit code, message)."""
    from . import domena_ai
    if p["status"] == "ambiguous" and not numbered:
        return 1, "The sentence is ambiguous: choose a candidate with --write N."
    c = next((c for c in p["candidates"] if c["n"] == n and c["usable"]), None)
    if c is None:
        return 1, f"Candidate {n} cannot be added."
    if not c["passed"]:
        return 1, (f"Candidate {n} is not written: its tests do not pass (correct the sentence, or write the rule by "
                   "hand).")
    rule, made = c["rule"], c["_made"]
    entry = {"id": p["rid"], "text": " ".join(p["sentence"].split())}
    if made.reading:
        entry["reading"] = made.reading
    entry.update({k: rule[k] for k in ("spec", "shape", "message", "needs_paragraphs") if k in rule})
    entry["severity"] = rule["severity"]
    if p["tests"]:
        entry["tests"] = p["tests"]
    entry["origin"] = {"by": "ai", "model": p["shape_model"] if c["raw"] else p["model"],
                       "date": time.strftime("%Y-%m-%d"), "confirmed": True}
    s = load(p["_path"])
    try:                                          # the new file must load (as the same set) before it replaces the old
        replace_file(s, insert_rule(s.path.read_text(encoding="utf-8-sig"), rule_text(entry)))
    except DomainError as e:
        return 1, f"Not written, the set would not load: {e}"
    return 0, f"Written: {p['rid']} (candidate {n}) into {s.path.name}."


def add_rule(path, sentence: str, write: int | None = None, severity: str = "E", no_tests: bool = False,
             fresh: bool = False, numbered: bool = True, out=None, err=None, shape: bool = False) -> tuple:
    """The AI's proposal for the sentence shown (to out, problems to err); with write = N candidate N added to the
    set when its tests pass; shape: a SHACL shape by the AI for a sentence outside the templates. Returns the exit
    code and the numbers of the candidates that can be written."""
    from . import domena_ai
    out, err = out or sys.stdout, err or sys.stderr
    try:
        p = propose_rule(path, sentence, severity, no_tests, fresh, shape)
    except domena_ai.AIError as e:
        print(f"the AI could not be asked: {e}", file=err)
        return 2, []
    print(proposal_text(p), file=out)
    addable = [c["n"] for c in p["candidates"] if c["usable"] and c["passed"]]
    if p["status"] == "outside" and not p["shape_asked"]:
        return 0, []
    if p["status"] == "unsupported" or not any(c["usable"] for c in p["candidates"]):
        print("No rule to add." + (" The AI found the rule not checkable over OPL text." if p["status"] ==
                                   "unsupported" else ""), file=out)
        return 1, []
    if write is None:
        print("Nothing written; add the rule with --write" + (" N (the sentence is ambiguous)" if
                                                             p["status"] == "ambiguous" else "") + ".", file=out)
        return 0, addable
    rc, message = write_candidate(p, write, numbered)
    print(message, file=out if rc == 0 else err)
    return rc, addable


# ---------------------------------------------------------------- a rule of a set changed in its file

def rule_block(lines: list, rid: str) -> tuple | None:
    """(first line, line after the last, indent of "- ") of the rule rid in the lines of a set file."""
    head = re.compile(rf"(\s*)- id:\s*['\"]?{re.escape(rid)}['\"]?\s*(#.*)?$")
    for i, line in enumerate(lines):
        m = head.match(line.rstrip("\r\n"))
        if m:
            width = len(m.group(1))
            end = next((j for j in range(i + 1, len(lines)) if lines[j].strip()
                        and len(lines[j]) - len(lines[j].lstrip(" ")) <= width), len(lines))
            while end > i + 1 and not lines[end - 1].strip():
                end -= 1
            return i, end, width
    return None


def edit_rule(path, rid: str, enabled: bool | None = None, severity: str | None = None,
              delete: bool = False) -> str:
    """A rule of a set switched on or off, given another severity, or deleted, in its file (comments and the rest of
    the file kept); the new file must load. Returns a message; DomainError when the rule or the file is wrong."""
    s = load(path)
    if rid not in {r.id for r in s.rules}:
        raise DomainError(f"{s.path.name}: no rule {rid}")
    if severity is not None and severity not in SEVERITIES:
        raise DomainError(f"severity: E, W or I, not {severity!r}")
    lines = s.path.read_text(encoding="utf-8-sig").splitlines(keepends=True)
    found = rule_block(lines, rid)
    if found is None:
        raise DomainError(f"{s.path.name}: the rule {rid} is not written as \"- id: {rid}\" in the file")
    start, end, width = found
    if delete:
        rest = lines[:start] + lines[end:]
        if not any(re.match(r"\s*- id:", line) for line in rest):
            rest = [re.sub(r"^rules:\s*$", "rules: []", line) for line in rest]
        text, said = "".join(rest), f"Deleted: {rid}."
    else:
        item, pad = lines[start:end], " " * (width + 2)
        for key, value in (("enabled", None if enabled is None else str(enabled).lower()), ("severity", severity)):
            if value is None:
                continue
            at = next((k for k in range(1, len(item)) if item[k].startswith(f"{pad}{key}:")), None)
            if at is None:
                item.insert(1, f"{pad}{key}: {value}\n")
            else:
                item[at] = f"{pad}{key}: {value}\n"
        text = "".join(lines[:start] + item + lines[end:])
        said = f"Changed: {rid}" + (f", {'on' if enabled else 'off'}" if enabled is not None else "") + (
            f", severity {severity}" if severity else "") + "."
    replace_file(s, text)
    return said


if __name__ == "__main__":
    from opmvalid import domena as package_module     # the module of the package, not this copy run as __main__
    sys.exit(package_module.main(sys.argv[1:]))
