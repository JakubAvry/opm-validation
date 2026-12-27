"""Kontrola OPL

OPL -> věty (parser) -> RDF (rdf) -> SHACL (tvary normy + doménové sady) -> hlášení

Hlášení má kód, závažnost E / W / I, místo, větu, text, článek ISO a radu
- texty jsou v katalogu (katalog/pravidla.yaml), hodnoty do nich doplní messages.py
- jedna příčina = jedno hlášení

Použití:
from opmvalid import validate
report = validate.check(text)
"""

from __future__ import annotations
import re
from collections import defaultdict
from dataclasses import asdict, dataclass
from functools import lru_cache
import yaml
from pyshacl import validate as shacl_validate
from rdflib import RDF, BNode, Graph, Literal, Namespace
from rdflib.plugins.sparql import processor as sparql_processor
from . import VERSION, config, messages, parser, rdf, rule_sets, syntax
from .messages import context, is_a, name, position

OPM = Namespace(config.OPM_NS)
SH = Namespace("http://www.w3.org/ns/shacl#")
CATALOGUE = config.HERE.parent / "katalog" / "pravidla.yaml"
SHAPES = config.HERE / "tvary.ttl"
SEVERITY = {SH.Violation: "E", SH.Warning: "W", SH.Info: "I"}
ENDS = (OPM.process, OPM.object, OPM.source, OPM.target)

# pravidla, která potřebují odstavce OPD
PARAGRAPH_RULES = {
    "OPM-14-051", "OPM-14-061", "OPM-14-062", "OPM-14-067", "OPM-14-068", "OPM-14-069", "OPM-14-086", "OPM-14-091",
    "OPM-14-094", "OPM-B-002",
}
# pravidla o chybějícím faktu (může být v nečitelné větě)
ABSENCE_RULES = {
    "OPM-8-002", "OPM-8-008", "OPM-8-010", "OPM-9-036", "OPM-10-050", "OPM-13-001", "OPM-14-036", "OPM-14-039",
    "OPM-14-062", "OPM-14-094",
}
REFINEMENT_RULES = {"OPM-14-036", "OPM-14-039", "OPM-14-094"}
# špatný druh věci na konci vazby
KIND_RULES = {"OPM-9-001", "OPM-9-021", "OPM-9-087", "OPM-10-001"}
# proces bez vazeb by dostal všechna tři
UNLINKED_RULES = ("OPM-8-002", "OPM-8-008", "OPM-8-010")
# jedno hlášení za větu, i když má víc vazeb
PER_SENTENCE = {"OPM-12-002"}

# formy vět, které nejsou v textu normy: (dialekt, i v profilu opcloud, text, článek)
DIALECTS = [
    ("opcloud", False, "OPCloud wording, not a form of ISO 19450.", "Annex A"),
    ("annex_a", True, "Form found only in Annex A; the clause text of the norm writes it differently.", "Annex A"),
    ("figure_c2", False,
     "Form found only in an example of the norm (Figure C.2 names the attribute with its exhibitor in an exhibition "
     "sentence); 10.3.3.1 and Annex A name only the attribute.", "10.3.3.1"),
    ("figure", False,
     "Form found only in an example of the norm (Figure 47: one agent sentence for several processes); 9.2.2 and "
     "Annex A give one process per agent sentence.", "9.2.2"),
]
INTERNAL_HINT = "This is a defect of the validator, not of the model; please report the sentence."


@dataclass
class Entry:
    """Jedno hlášení"""
    code: str
    severity: str
    line: int | None
    column: int | None
    sentence: str | None
    message: str
    iso: str | None = None
    hint: str | None = None
    domain: str | None = None       # doménová sada (None = norma nebo validátor)


@dataclass
class Finding:
    """Jeden výsledek SHACL"""
    rule: str
    focus: object       # uzel, na kterém tvar selhal
    value: object
    severity: str


# rychlejší SPARQL: pySHACL se pro každý uzel ptá znovu na totéž, dotaz se tak přeloží jen jednou

@lru_cache(maxsize=4096)
def prepared(text: str, base, namespaces: tuple):
    """Přeložený dotaz SPARQL"""
    return sparql_processor.translateQuery(sparql_processor.parseQuery(text), base, dict(namespaces))


def cached_query(self, strOrQuery, initBindings=None, initNs=None, base=None, DEBUG=False):
    """Náhrada za SPARQLProcessor.query z rdflib"""
    if isinstance(strOrQuery, str):
        strOrQuery = prepared(strOrQuery, base, tuple(sorted((initNs or {}).items())))
    return sparql_processor.evalQuery(self.graph, strOrQuery, initBindings, base)


sparql_processor.SPARQLProcessor.query = cached_query


# katalog a tvary

@lru_cache(maxsize=1)
def catalogue() -> dict:
    """Pravidla z katalogu {id: záznam}"""
    data = yaml.safe_load(CATALOGUE.read_text(encoding="utf-8"))
    return {rule["id"]: rule for rule in data["rules"]}


@lru_cache(maxsize=2)
def shapes(profile: str) -> tuple:
    """Tvary normy pro profil: (graf tvarů, ontologie, {uzel tvaru: kód pravidla})"""
    graph = Graph().parse(SHAPES)
    for shape, value in list(graph.subject_objects(OPM.profile)):
        if str(value) not in ("both", profile):     # tvar jen pro druhý profil
            graph.remove((shape, None, None))

    rule_of = {}
    for shape, rule in graph.subject_objects(OPM.rule):
        waiting = [shape]       # tvar a všechny prázdné uzly pod ním
        while waiting:
            node = waiting.pop()
            if node in rule_of:
                continue
            rule_of[node] = str(rule)
            waiting += [child for child in graph.objects(node, None) if isinstance(child, BNode)]
    return graph, Graph().parse(config.ONTOLOGY), rule_of


MERGED_SHAPES: dict = {}


def shapes_for(profile: str, sets: list) -> tuple:
    """Tvary normy + doménových sad"""
    if not sets:
        return shapes(profile)
    key = (profile, tuple(domain_set.key for domain_set in sets))
    if key not in MERGED_SHAPES:
        norm, ontology, norm_rules = shapes(profile)
        graph = norm + Graph()      # kopie, tvary normy zůstanou beze změny
        rule_of = dict(norm_rules)
        for domain_set in sets:
            set_graph, set_rules = domain_set.shapes(profile)
            graph += set_graph
            rule_of.update(set_rules)
        if len(MERGED_SHAPES) >= 8:
            MERGED_SHAPES.clear()
        MERGED_SHAPES[key] = (graph, ontology, rule_of)
    return MERGED_SHAPES[key]


# hlášení z katalogu

def catalogue_text(record: dict, profile: str | None) -> str | None:
    """Text hlášení ("See OPM-..." = text jiného pravidla)"""
    text = record.get(f"message_{profile}") or record.get("message")
    if text and text.startswith("See OPM-"):
        other = text.split()[1].rstrip(".")
        text = catalogue().get(other, {}).get("message", text)
    return text


def filled(text, values: dict) -> str:
    """Text na jednom řádku s doplněnými hodnotami"""
    return " ".join(str(text or "").split()).format_map(values)


def make_entry(code: str, record: dict, values: messages.Values, severity: str, place: tuple, sentence: str | None,
               profile: str | None = None, domain: str | None = None) -> Entry:
    message = filled(catalogue_text(record, profile) or code, values)
    hint = filled(record.get(f"hint_{values.get('case')}") or record.get("hint"), values)
    iso = str(record["iso"]) if record.get("iso") else None
    return Entry(code, severity, *place, sentence, message, iso, hint or None, domain)


def catalogue_entry(code: str, line, column, sentence, values: dict) -> Entry:
    """Hlášení kontroly mimo SHACL (gramatika, znění věty, odstavce)"""
    record = catalogue().get(code, {})
    return make_entry(code, record, messages.Values(values), record.get("severity") or "E", (line, column), sentence)


def internal_entry(message: str, line=None, column=None, sentence=None) -> Entry:
    return Entry("INTERNAL", "E", line, column, sentence, message, None, INTERNAL_HINT)


def not_checked(message: str, iso: str | None, hint: str, domain: str | None = None) -> Entry:
    return Entry("NOT-CHECKED", "I", None, None, None, message, iso, hint, domain)


# hlášení k větám a odstavcům

def sentence_entries(document: parser.Document, profile: str) -> list[Entry]:
    """Nečitelné věty a věty, které nejsou podle textu normy"""
    joined_names = syntax.joined_names(document.sentences)
    entries = []
    for sentence in document.sentences:
        if not sentence.ok:
            code, values = syntax.explain(sentence, joined_names)
            column = sentence.error["column"]
            if code == "SYNTAX":
                message = f"Not a valid OPL sentence: {values['detail']}."
                entries.append(Entry("SYNTAX", "E", sentence.line, column, sentence.text, message, "Annex A"))
            else:
                entries.append(catalogue_entry(code, sentence.line, column, sentence.text, values))
            continue
        for dialect, in_opcloud, message, iso in DIALECTS:
            if dialect in sentence.dialect and (in_opcloud or profile == "iso"):
                entries.append(Entry("DIALECT", "I", sentence.line, sentence.column, sentence.text, message, iso))
                break
    return entries


def defect_entries(graph: Graph) -> list[Entry]:
    """Vady znění vět, které našel převod do RDF"""
    entries = []
    for defect in graph.subjects(RDF.type, OPM.Defect):
        sentence = graph.value(defect, OPM.sentence)
        text = str(graph.value(sentence, OPM.text))
        values = {"sentence": text, "detail": str(graph.value(defect, OPM.detail))}
        if " invokes " in text:
            values["process"] = text.split(" invokes ")[0]
        code = str(graph.value(defect, OPM.violates))
        entries.append(catalogue_entry(code, *position(graph, sentence), text, values))
    return entries


def unconverted_entries(graph: Graph) -> list[Entry]:
    """Věty, které se nepovedlo převést do RDF"""
    failed = sorted(graph.subject_objects(OPM.unconverted), key=lambda pair: position(graph, pair[0]))
    entries = []
    for sentence, reason in failed:
        message = f"The sentence was read, but could not be converted to RDF ({reason}); it was not checked."
        entries.append(internal_entry(message, *position(graph, sentence), str(graph.value(sentence, OPM.text))))
    return entries


# hlášení k výsledkům SHACL

def read_findings(graph: Graph, results: Graph, rule_of: dict) -> list[Finding]:
    """Výsledky SHACL v pevném pořadí (pySHACL je dává pokaždé jinak)"""
    findings = []
    for result in results.objects(None, SH.result):
        rule = rule_of.get(results.value(result, SH.sourceShape), "?")
        severity = SEVERITY.get(results.value(result, SH.resultSeverity), "E")
        findings.append(Finding(rule, results.value(result, SH.focusNode), results.value(result, SH.value), severity))

    def place(node) -> tuple:
        if node is None or isinstance(node, Literal) or graph.value(node, OPM.sentence) is None:
            return 0, 0
        return position(graph, graph.value(node, OPM.sentence))

    def order(finding: Finding) -> tuple:
        return (finding.rule, place(finding.focus), str(finding.focus), place(finding.value), str(finding.value))

    return sorted(findings, key=order)


def named_in(text: str, names: list) -> bool:
    """Je v textu některé ze jmen (celé slovo)"""
    return any(re.search(rf"(?<![\w-]){re.escape(word)}(?![\w-])", text) for word in names if word)


def maybe_unread(graph: Graph, finding: Finding, unread: list[str], domain_rule: dict | None) -> bool:
    """Chybějící fakt může být v nečitelné větě"""
    focus = finding.focus
    label = str(graph.value(focus, OPM.label) or "")
    if domain_rule is not None:
        names = domain_rule["absence"]
        if names == "any":
            return bool(unread)
        if names is True:
            ends = [focus] + [graph.value(focus, prop) for prop in (*ENDS, OPM.stateOf)]
            names = [name(graph, end) for end in ends if end is not None] + [label]
    elif finding.rule in ABSENCE_RULES:
        names = [name(graph, focus), label]
        if graph.value(focus, OPM.stateOf) is not None:
            names.append(name(graph, graph.value(focus, OPM.stateOf)))
        if finding.rule in REFINEMENT_RULES:
            names.append(name(graph, graph.value(focus, OPM.refines)))
    else:
        return False
    return bool(names) and any(named_in(text, names) for text in unread)


class Causes:
    """Co už hlásí jiné pravidlo (jedna příčina = jedno hlášení)"""

    def __init__(self, graph: Graph, findings: list[Finding]):
        self.graph = graph
        self.focuses = defaultdict(set)     # kód -> uzly
        self.pairs = defaultdict(set)       # kód -> (uzel, hodnota)
        for finding in findings:
            self.focuses[finding.rule].add(finding.focus)
            self.pairs[finding.rule].add((finding.focus, finding.value))
        self.both_kinds = self.focuses["OPM-7-009"]     # věc použitá jako objekt i proces
        self.unlinked = set.intersection(*[self.focuses[rule] for rule in UNLINKED_RULES])

    def only_consumed_and_yielded(self, finding: Finding) -> bool:
        """Proces objekt jen spotřebuje a vytvoří"""
        for links in messages.links_between(self.graph, finding.focus, finding.value):
            if not {messages.kind_of(self.graph, link) for link in links} <= {"consumption", "result"}:
                return False
        return True

    def reported_elsewhere(self, finding: Finding, is_domain: bool) -> bool:
        rule = finding.rule
        focus = finding.focus
        pair = (focus, finding.value)
        if is_domain:
            ends = {focus} | {self.graph.value(focus, prop) for prop in (*ENDS, OPM.stateOf)}
            return bool(ends & self.both_kinds)
        if rule in KIND_RULES:
            return bool({self.graph.value(focus, prop) for prop in ENDS} & self.both_kinds)
        if rule == "OPM-B-007":
            return focus in self.both_kinds
        if rule == "OPM-14-068":
            return bool(self.focuses["OPM-14-067"])     # dvě SD
        if rule in ("OPM-8-008", "OPM-8-010"):
            return focus in self.unlinked       # hlásí ho OPM-8-002
        if rule == "OPM-8-004":
            return pair in self.pairs["OPM-14-081"] and self.only_consumed_and_yielded(finding)
        if rule == "OPM-14-081":
            return pair in self.pairs["OPM-8-004"] and not self.only_consumed_and_yielded(finding)
        return False


def finding_entry(graph: Graph, finding: Finding, profile: str, domain_rule: dict | None) -> Entry:
    record = domain_rule or catalogue().get(finding.rule, {})
    values = context(graph, finding.focus, finding.value, finding.rule)
    severity = record.get(f"severity_{profile}") or record.get("severity") or finding.severity
    place = (None, None)
    sentence = None
    if values.at is not None:
        place = position(graph, values.at)
        sentence = str(graph.value(values.at, OPM.text))
    domain = domain_rule["domain"] if domain_rule else None
    return make_entry(finding.rule, record, values, severity, place, sentence, profile, domain)


def finding_entries(graph: Graph, findings: list[Finding], unread: list[str], profile: str,
                    domain_rules: dict) -> tuple[list[Entry], set]:
    """(hlášení, pravidla vynechaná kvůli nečitelným větám)"""
    causes = Causes(graph, findings)
    entries = []
    skipped = set()
    seen = set()
    for finding in findings:
        domain_rule = domain_rules.get(finding.rule)
        if domain_rule is not None and causes.reported_elsewhere(finding, is_domain=True):
            continue
        if maybe_unread(graph, finding, unread, domain_rule):
            skipped.add(finding.rule)
            continue
        if domain_rule is None and causes.reported_elsewhere(finding, is_domain=False):
            continue
        key = (finding.rule, finding.focus, finding.value)
        if finding.rule in PER_SENTENCE:
            key = (finding.rule, graph.value(finding.focus, OPM.sentence))
        if key in seen:
            continue
        seen.add(key)
        entries.append(finding_entry(graph, finding, profile, domain_rule))
    return entries, skipped


# co se nekontrolovalo

def rules_with(domain_rules: dict, field: str) -> list[str]:
    """Doménová pravidla, která něco potřebují"""
    return sorted(code for code, rule in domain_rules.items() if rule[field])


def domains_of(domain_rules: dict, codes: list[str]) -> str:
    return ", ".join(sorted({domain_rules[code]["domain"] for code in codes}))


def check_paragraphs(document: parser.Document, unreadable_label: bool, domain_rules: dict) -> tuple[list, set]:
    """Pravidla o odstavcích OPD: ([hlášení], pravidla, která se vynechají)"""
    needed = rules_with(domain_rules, "needs_paragraphs")
    also = f" Domain rules that need them were not checked either ({', '.join(needed)})." if needed else ""
    if not document.paragraphs:
        message = "No OPD paragraphs (SD:, SD1:): rules of clause 14 that need them were not checked."
        hint = "Divide the text into OPD paragraphs to check them."
    elif unreadable_label:      # další věty můžou patřit do jiného odstavce
        message = ("A paragraph label is unreadable (OPM-14-076), so the sentences after it belong to the previous "
                   "paragraph: rules about paragraph contents were not checked.")
        hint = "Correct the paragraph label first."
    else:
        return [], set()
    return [not_checked(message + also, "14.2.2.6", hint)], PARAGRAPH_RULES | set(needed)


def check_zooms(graph: Graph, domain_rules: dict) -> tuple[list, set]:
    """Doménová pravidla o subprocesses, pro která v modelu není in-zoom"""
    zoomed = set()
    for zoom in graph.subjects(RDF.type, OPM.InZoom):
        zoomed |= {name(graph, process) for process in graph.objects(zoom, OPM.refines)}

    missing = defaultdict(list)     # čí in-zoom chybí -> pravidla
    for code, rule in domain_rules.items():
        needed = rule.get("needs_zoom")     # True = jakýkoli, jinak jména procesů
        if needed is True:
            if not zoomed:
                missing["any process"].append(code)
        elif needed and not set(needed) & zoomed:
            missing[", ".join(f'"{process}"' for process in needed)].append(code)

    entries = []
    dropped = set()
    for processes, codes in sorted(missing.items()):
        message = (f'No in-zoom sentence of {processes} ("... zooms into ..., in that sequence."): domain rules about '
                   f"subprocesses and their order were not checked ({', '.join(sorted(codes))}).")
        hint = "Add the in-zoom sentence of the process, which states its subprocesses and their order."
        entries.append(not_checked(message, "14.2.1.3", hint, domains_of(domain_rules, codes)))
        dropped |= set(codes)
    return entries, dropped


def check_humans(domain_rules: dict) -> tuple[list, set]:
    """Pravidla, která potřebují seznam lidí"""
    needed = rules_with(domain_rules, "needs_humans")
    message = "No list of humans given: agent and instrument rules (OPM-9-028, OPM-9-032) not checked."
    if needed:
        message += f" Domain rules that need it were not checked either ({', '.join(needed)})."
    return [not_checked(message, "9.2.2", "Give the humans with --humans.")], set(needed)


def check_kinds(graph: Graph, domain_rules: dict) -> list[Entry]:
    """Věci, u kterých se neví, jestli jsou objekt nebo proces (jen ve strukturních větách)"""
    about = sorted(code for code, rule in domain_rules.items() if rule["kinds"] & {"process", "object"})
    if not about:
        return []
    kindless = []
    for thing in graph.subjects(RDF.type, OPM.Thing):
        if not is_a(graph, thing, OPM.Object) and not is_a(graph, thing, OPM.Process):
            kindless.append(thing)
    if not kindless:
        return []
    message = (f"Domain rules about objects or processes ({', '.join(about)}) did not take into account things known "
               "only from structural sentences, whose kind (object or process) is not known: "
               f"{messages.names(graph, kindless)}.")
    hint = "Use such a thing in a procedural sentence, or write the rule for kind thing."
    return [not_checked(message, None, hint, domains_of(domain_rules, about))]


# celá kontrola

def make_report(document: parser.Document, profile: str, sets: list, entries: list[Entry]) -> dict:
    entries = sorted(entries, key=lambda entry: (entry.line or 0, entry.column or 0, entry.code))
    return {
        "validator": VERSION,
        "profile": profile,
        "domains": [domain_set.name for domain_set in sets],
        "sentences": len(document.sentences),
        "unreadable": sum(not sentence.ok for sentence in document.sentences),
        "errors": sum(entry.severity == "E" for entry in entries),
        "warnings": sum(entry.severity == "W" for entry in entries),
        "entries": [asdict(entry) for entry in entries],
    }


def check_model(graph: Graph, document: parser.Document, profile: str, sets: list, humans: set | None,
                entries: list[Entry]) -> list[Entry]:
    """Hlášení ze SHACL (entries = hlášení k větám, už hotová)"""
    domain_rules = rule_sets.records(sets)
    unconverted = unconverted_entries(graph)
    shape_graph, ontology, rule_of = shapes_for(profile, sets)
    _, results, _ = shacl_validate(graph, shacl_graph=shape_graph, ont_graph=ontology, inference="none",
                                   allow_warnings=True)
    if not isinstance(results, Graph):      # pySHACL nezvládl některý tvar
        reason = " ".join(str(results).split())[:300]
        message = f"The SHACL validation could not be run ({reason}); the rules were not checked."
        return [*unconverted, internal_entry(message)]

    unread = [sentence.text for sentence in document.sentences if not sentence.ok]
    unread += [entry.sentence for entry in unconverted]
    findings = read_findings(graph, results, rule_of)
    found, skipped = finding_entries(graph, findings, unread, profile, domain_rules)

    notes = []
    if skipped:
        message = (f"Rules about a missing fact ({', '.join(sorted(skipped))}) are not reported for things named in "
                   "unreadable sentences.")
        notes.append(not_checked(message, "Annex A", "Correct the unreadable sentences first."))
    unreadable_label = any(entry.code == "OPM-14-076" for entry in entries)
    paragraph_notes, dropped = check_paragraphs(document, unreadable_label, domain_rules)
    zoom_notes, without_zoom = check_zooms(graph, domain_rules)
    notes += paragraph_notes + zoom_notes
    dropped |= without_zoom
    if humans is None:
        human_notes, without_humans = check_humans(domain_rules)
        notes += human_notes
        dropped |= without_humans
    notes += check_kinds(graph, domain_rules)
    return [*unconverted, *notes, *[entry for entry in found if entry.code not in dropped]]


def check(text: str, profile: str = "iso", humans: set | None = None, primary_essence: str | None = None,
          domain: list | None = None) -> dict:
    """Celé hlášení pro jeden text OPL
    - humans: jména objektů, které jsou lidé (None = neví se)
    - domain: doménové sady z rule_sets.load (sady, které nejdou dohromady = DomainError)
    """
    sets = list(domain or [])
    rule_sets.combine(sets)
    document = parser.read(text)
    if not document.sentences:
        empty = Entry("EMPTY", "E", None, None, None, "The input contains no OPL sentences.", "Annex A",
                      "Check that the right file or text was given; an OPL specification consists of sentences.")
        return make_report(document, profile, sets, [empty])

    entries = sentence_entries(document, profile)
    for code, line, column, heading, values in syntax.document(document, profile):
        entries.append(catalogue_entry(code, line, column, heading, values))
    try:
        graph = rdf.convert(document, humans, primary_essence)
    except Exception as error:      # vada validátoru se nahlásí, nespadne na ní
        message = (f"The model could not be converted to RDF ({type(error).__name__}: {error}); the rules were not "
                   "checked.")
        return make_report(document, profile, sets, [*entries, internal_entry(message)])
    entries += defect_entries(graph)
    entries += check_model(graph, document, profile, sets, humans, entries)
    return make_report(document, profile, sets, entries)


# hlášení jako text

def entry_lines(entry: dict) -> list[str]:
    place = "model"
    if entry["line"]:
        place = f"line {entry['line']}"
        if entry["column"]:
            place += f", col {entry['column']}"
    lines = [f"{entry['severity']} {entry['code']:<11} {place}: {entry['message']}"]
    if entry["sentence"]:
        lines.append(f"    \"{entry['sentence']}\"")

    if entry.get("domain"):
        source = f"[domain {entry['domain']}]"
    elif entry["iso"]:
        source = f"[ISO {entry['iso']}]"
    elif entry["hint"]:
        source = "[validator]"
    else:
        return lines
    hint = f"  Fix: {entry['hint']}" if entry["hint"] else ""
    return lines + [f"    {source}{hint}"]


def format_text(report: dict, limit: bool = True) -> str:
    """Hlášení jako text (limit = nejvýš 20 hlášení jednoho kódu E a 5 ostatních)"""
    errors = {entry["code"] for entry in report["entries"] if entry["severity"] == "E"}
    lines = []
    count = defaultdict(int)        # kód -> počet hlášení
    for entry in report["entries"]:
        count[entry["code"]] += 1
        most = 20 if entry["severity"] == "E" else 5
        if not limit or count[entry["code"]] <= most:
            lines += entry_lines(entry)
    if limit:
        for code, number in count.items():
            most = 20 if code in errors else 5
            if number > most:
                lines.append(f"  … {number - most} more {code} (all in --format json)")

    sets = report.get("domains") or []
    used = ""
    if sets:
        used = f", {'domain' if len(sets) == 1 else 'domains'} {', '.join(sets)}"
    summary = (f"OPM validator {report.get('validator', VERSION)}: {report['sentences']} sentences, "
               f"{report['unreadable']} unreadable, {report['errors']} errors, {report['warnings']} warnings "
               f"(profile {report['profile']}{used})")
    return "\n".join([*lines, "", summary])
