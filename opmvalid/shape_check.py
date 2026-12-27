"""Kontrola tvaru SHACL v doménovém pravidle

Při čtení pravidla (read_shape):
- platné Turtle, uzly jen ve jmenném prostoru sady, u každého kód pravidla
- jen SHACL Core a dotazy SELECT (bez VALUES, MINUS a SERVICE)
- jen pojmy z ontologie.ttl
Po přečtení celé sady (meta_check):
- tvary odpovídají SHACL a pySHACL je umí spustit
"""

from __future__ import annotations
import re
from functools import lru_cache
from pyshacl import validate as shacl_validate
from pyshacl.validate import meta_validate
from rdflib import RDF, Graph, Literal, Namespace, URIRef
from rdflib.plugins.sparql import prepareQuery
from . import config

OPM = Namespace(config.OPM_NS)
SH = Namespace("http://www.w3.org/ns/shacl#")
OPMS = "https://example.org/opm/shapes#"
NORM_SHAPES = config.HERE / "tvary.ttl"
HEADER = """@prefix sh:   <http://www.w3.org/ns/shacl#> .
@prefix opm:  <{opm}> .
@prefix opms: <https://example.org/opm/shapes#> .
@prefix rdf:  <http://www.w3.org/1999/02/22-rdf-syntax-ns#> .
@prefix rdfs: <http://www.w3.org/2000/01/rdf-schema#> .
@prefix xsd:  <http://www.w3.org/2001/XMLSchema#> .
@prefix owl:  <http://www.w3.org/2002/07/owl#> .
@prefix dom:  <{dom}> .
"""
SHORT = ((config.OPM_NS, "opm:"), (OPMS, "opms:"), (str(SH), "sh:"))
FORBIDDEN = {
    SH.ask: "an ASK query (only SELECT)",
    SH.construct: "a CONSTRUCT query (only SELECT)",
    SH.update: "a SPARQL update (only SELECT)",
    SH.rule: "SHACL rules (Advanced Features)",
    SH.target: "custom targets (Advanced Features)",
    SH.entailment: "sh:entailment",
    SH.shapesGraph: "sh:shapesGraph",
    SH.jsLibrary: "SHACL-JS",
    SH.jsFunctionName: "SHACL-JS",
}

# části dotazu SPARQL
LITERAL = re.compile(r'"""[\s\S]*?"""|\'\'\'[\s\S]*?\'\'\'|"(?:[^"\\\n]|\\.)*"|\'(?:[^\'\\\n]|\\.)*\'')
IRI = re.compile(r"<[^<>\"{}|^`\\\s]*>")
PREFIX = re.compile(r"(?i)\bPREFIX\s+([A-Za-z][\w.-]*|):\s*<([^>]*)>")
COMMENT = re.compile(r"#[^\n]*")
PREFIXED_NAME = re.compile(r"(?<![\w?$:])([A-Za-z][\w-]*|):([A-Za-z_\d][\w-]*)")


def namespace(set_name: str) -> str:
    return f"{config.DOMAIN_NS}{set_name}#"


def short(node, own: str | None = None) -> str:
    """Uzel zkráceně: opm:name, sh:minCount, z vlastního jmenného prostoru jen jméno"""
    text = str(node)
    if own and text.startswith(own):
        return text.removeprefix(own)
    for start, prefix in SHORT:
        if text.startswith(start):
            return prefix + text.removeprefix(start)
    return f"<{text}>"


def one_line(error) -> str:
    """Hlášení knihovny na jeden řádek"""
    return " ".join(str(error).split())[:300]


@lru_cache(maxsize=1)
def declared_terms() -> frozenset:
    """Pojmy z ontologie.ttl"""
    ontology = Graph().parse(config.ONTOLOGY)
    terms = [str(term) for term in ontology.subjects(RDF.type, None)]
    return frozenset(term for term in terms if term.startswith(config.OPM_NS))


@lru_cache(maxsize=1)
def norm_prefixes() -> Graph:
    """Prefixy tvarů normy (opms:prefixes), dotazy sady je můžou použít"""
    norm = Graph().parse(NORM_SHAPES)
    prefixes = Graph()
    for node, declaration in norm.subject_objects(SH.declare):
        prefixes.add((node, SH.declare, declaration))
        for triple in norm.triples((declaration, None, None)):
            prefixes.add(triple)
    return prefixes


def read_shape(text: str, rule_id: str, profile: str, set_name: str) -> tuple:
    """(graf tvaru, chyby, použité pojmy ontologie)"""
    own = namespace(set_name)
    try:
        graph = Graph().parse(data=HEADER.format(opm=config.OPM_NS, dom=own) + text, format="turtle")
    except Exception as error:      # jakákoli chyba čtení
        return None, [f"shape: not valid Turtle ({one_line(error)})"], set()
    problems = node_problems(graph, rule_id, profile, own)
    for predicate, what in FORBIDDEN.items():
        if (None, predicate, None) in graph:
            problems.append(f"shape: {what} is not allowed")

    used = set()
    for triple in graph:
        used |= {str(node) for node in triple if isinstance(node, URIRef) and node.startswith(config.OPM_NS)}
    for constraint, query in graph.subject_objects(SH.select):
        query_problems, terms = check_query(str(query), prefixes_of(graph, constraint))
        problems += [f"SPARQL: {problem}" for problem in query_problems]
        used |= terms
    unknown = sorted(short(term) for term in used - declared_terms())
    if unknown:
        problems.append(f"terms not declared in the ontology (opmvalid/ontologie.ttl): {', '.join(unknown)}")
    return graph, problems, used


def node_problems(graph: Graph, rule_id: str, profile: str, own: str) -> list[str]:
    """Pojmenované uzly tvaru (když u uzlu chybí profil pravidla, doplní se)"""
    named = sorted({node for node in graph.subjects() if isinstance(node, URIRef)}, key=str)
    problems = []
    if not named:
        problems.append(f"shape: defines no node of the set (write e.g. dom:{rule_id} a sh:NodeShape ; …)")
    outside = sorted(short(node) for node in named if not node.startswith(own))
    if outside:
        problems.append(f"shape: nodes outside the namespace of the set (dom:): {', '.join(outside)}; a set may "
                        "not add to the shapes of the norm or to the ontology")
    for node in named:
        if not node.startswith(own):
            continue
        name = f"dom:{short(node, own)}"
        codes = {str(code) for code in graph.objects(node, OPM.rule)}
        if codes != {rule_id}:
            has = f" (has {', '.join(sorted(codes))})" if codes else ""
            problems.append(f'shape: {name} must carry opm:rule "{rule_id}"{has}')
        profiles = {str(value) for value in graph.objects(node, OPM.profile)}
        if not profiles:
            graph.add((node, OPM.profile, Literal(profile)))
        elif profiles != {profile}:
            problems.append(f"shape: {name} has opm:profile {', '.join(sorted(profiles))}, the rule has "
                            f"profile {profile}")
    return problems


def prefixes_of(graph: Graph, constraint) -> dict:
    """Prefixy, které dotaz dostane přes sh:prefixes"""
    prefixes = {}
    for node in graph.objects(constraint, SH.prefixes):
        for source in (graph, norm_prefixes()):
            for declaration in source.objects(node, SH.declare):
                prefix = str(source.value(declaration, SH.prefix))
                prefixes[prefix] = str(source.value(declaration, SH.namespace))
    return prefixes


def check_query(query: str, declared: dict) -> tuple:
    """(chyby dotazu, použité pojmy ontologie)"""
    text = LITERAL.sub(" ", query)
    prefixes = {**declared, **dict(PREFIX.findall(text))}
    addresses = [address[1:-1] for address in IRI.findall(PREFIX.sub(" ", text))]
    text = COMMENT.sub(" ", IRI.sub(" ", text))

    problems = []
    for word in ("VALUES", "MINUS", "SERVICE"):
        if re.search(rf"(?i)\b{word}\b", text):
            problems.append(f"{word} is not allowed in a SHACL-SPARQL query")
    names = PREFIXED_NAME.findall(text)
    missing = sorted({prefix for prefix, _ in names if prefix not in prefixes})
    if missing:
        problems.append(f"prefix(es) {', '.join(f'{prefix}:' for prefix in missing)} not declared (sh:prefixes "
                        "opms:prefixes declares opm:, xsd:, rdf:)")
    terms = {config.OPM_NS + name for prefix, name in names if prefixes.get(prefix) == config.OPM_NS}
    terms |= {address for address in addresses if address.startswith(config.OPM_NS)}
    if not problems:
        problems = select_problems(query, declared)
    return problems, terms


def select_problems(query: str, declared: dict) -> list[str]:
    """Dotaz jde přečíst a je to SELECT"""
    head = "".join(f"PREFIX {prefix}: <{address}>\n" for prefix, address in declared.items())
    try:
        form = prepareQuery(head + query).algebra.name
    except Exception as error:      # jakákoli chyba čtení
        return [f"the query does not parse ({one_line(error)})"]
    if form != "SelectQuery":
        return [f"sh:select needs a SELECT query, not {form.replace('Query', '').upper()}"]
    return []


def meta_check(rules: list) -> list[str]:
    """Tvary odpovídají SHACL (celá sada najednou, při chybě po pravidlech) a jdou spustit"""
    everything = Graph()
    for rule in rules:
        everything += rule.graph
    problems = []
    if shacl_problems(everything):
        for rule in rules:
            found = shacl_problems(rule.graph)
            if found:
                problems.append(f"{rule.id}: shape: not valid SHACL: {'; '.join(found)}")
        return problems
    for rule in rules:
        failure = trial_run(rule.graph)
        if failure:
            problems.append(f"{rule.id}: shape: the SHACL engine cannot run it: {failure}")
    return problems


def shacl_problems(graph: Graph) -> list[str]:
    try:
        conforms, results, _ = meta_validate(graph + norm_prefixes(), inference="none")
    except Exception as error:      # pySHACL tvary ani nepřečte
        return [one_line(error)]
    if conforms:
        return []
    problems = set()
    for result in results.subjects(RDF.type, SH.ValidationResult):
        path = results.value(result, SH.resultPath)
        where = f" ({short(path)})" if path is not None else ""
        problems.add(f"{results.value(result, SH.resultMessage)}{where}")
    return sorted(problems) or ["does not conform to SHACL"]


def trial_run(graph: Graph) -> str:
    """Zkušební spuštění na datech, kde má každý tvar aspoň jeden uzel ("" = v pořádku)

    pySHACL čte dotaz až u konkrétního uzlu, chyba v dotazu se jinak nepozná
    """
    data = Graph()
    classes = sorted(set(graph.objects(None, SH.targetClass)), key=str)
    for i, target in enumerate(classes):
        data.add((URIRef(f"urn:probe:c{i}"), RDF.type, target))
    properties = set(graph.objects(None, SH.targetSubjectsOf)) | set(graph.objects(None, SH.targetObjectsOf))
    for i, target in enumerate(sorted(properties, key=str)):
        data.add((URIRef(f"urn:probe:s{i}"), target, URIRef(f"urn:probe:o{i}")))
    try:
        _, results, _ = shacl_validate(data, shacl_graph=graph + norm_prefixes(), inference="none",
                                       allow_warnings=True)
    except Exception as error:      # jakákoli chyba pySHACL
        return one_line(error)
    return "" if isinstance(results, Graph) else one_line(results)
