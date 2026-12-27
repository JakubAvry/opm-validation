"""Co plyne až z celého modelu

Doplní se do grafu RDF po převodu všech vět (rdf.py):
- druhy věcí dle toho jak je věty používají
- pořadí subprocesses a vazby na rozložený proces
- výchozí vlastnosti (7.3.4)
- přímé vlastnosti mezi věcmi (consumedBy, hasPart...)
- hodnoty atributů, trvání procesů, lidé
"""

from __future__ import annotations
import re
from collections import Counter, defaultdict
from dataclasses import dataclass
from rdflib import RDF, Graph, Literal, Namespace
from . import config, trees

OPM = Namespace(config.OPM_NS)
M = Namespace(config.MODEL_NS)

# třída vazby -> přímá vlastnost objekt -> proces
ROLE = {
    "ConsumptionLink": "consumedBy",
    "ResultLink": "yieldedBy",
    "EffectLink": "affectedBy",
    "ChangeLink": "affectedBy",
    "AgentLink": "agentOf",
    "InstrumentLink": "instrumentOf",
}
# strukturní vazba -> (vlastnost tam, vlastnost zpět)
STRUCTURE = {
    "AggregationLink": ("hasPart", None),
    "ExhibitionLink": ("hasFeature", None),
    "GeneralizationLink": ("hasSpecialization", "specializes"),
    "ClassificationLink": ("hasInstance", "instanceOf"),
}
IN_SEQUENCE = re.compile(r"\bin that (?:time )?sequence\b")
AMOUNT = re.compile(r"^(\d+(?:[.,]\d+)?|[A-Za-z]+)\s+(\S.*)$")


@dataclass
class Zoom:
    """Věta "Process zooms into A, B, and C, in that sequence." """
    process: str
    steps: list[list[str]]      # kroky za sebou (víc jmen v kroku = parallel)
    interim: list[str]      # objekty jen uvnitř
    node: object

    def subprocesses(self) -> list[str]:
        return [name for step in self.steps for name in step]


def is_a(graph: Graph, node, kind) -> bool:
    return (node, RDF.type, kind) in graph


# druhy věcí a in-zoom

def add_kinds(builder) -> None:
    for name, node in builder.things.items():
        for kind in builder.kinds[name]:
            if kind == "object":
                builder.add(node, RDF.type, OPM.Object)
                sentence_prop = OPM.objectSentence
            else:
                builder.add(node, RDF.type, OPM.Process)
                sentence_prop = OPM.processSentence
            if (name, kind) in builder.kind_sentence:
                builder.add(node, sentence_prop, builder.kind_sentence[name, kind])


def add_steps(builder, zoom: Zoom) -> None:
    """Subprocesses a jejich pořadí"""
    graph = builder.graph
    parent = builder.things[zoom.process]
    kinds = builder.kinds[zoom.process]
    if "object" not in kinds:
        builder.add(parent, RDF.type, OPM.Process)
    for order, step in enumerate(zoom.steps, start=1):
        for name in step:
            node = builder.thing(name)
            builder.add(node, OPM.subprocessOf, parent)
            builder.add(node, OPM.stepOrder, order)
            if kinds != {"object"}:
                builder.add(node, RDF.type, OPM.Process)
                if graph.value(node, OPM.processSentence) is None:
                    builder.add(node, OPM.processSentence, graph.value(zoom.node, OPM.sentence))
    for name in zoom.interim:
        builder.add(builder.thing(name), OPM.interimOf, parent)


def check_sequence(builder, zoom: Zoom) -> None:
    """Chybějící "in that sequence" (nemusí být pokud jsou všechny kroky parallel)"""
    sentence = builder.graph.value(zoom.node, OPM.sentence)
    all_parallel = len(zoom.steps) == 1 and len(zoom.steps[0]) > 1
    if all_parallel or IN_SEQUENCE.search(str(builder.graph.value(sentence, OPM.text))):
        return
    builder.sentence = sentence
    builder.defect("OPM-14-041" if builder.kinds[zoom.process] == {"object"} else "OPM-14-035",
                   'the list does not end with ", in that sequence", so it states no order; parallel ones are '
                   'written "zooms into parallel A and B"')


def distribute_links(builder, zoom: Zoom) -> None:
    """Vazby na rozložený proces platí pro jeho subprocesses (14.2.2.4.1)"""
    graph = builder.graph
    child = graph.value(zoom.node, OPM.childOPD)
    subprocesses = [builder.thing(name) for name in zoom.subprocesses()]
    for link in list(graph.subjects(OPM.process, builder.things[zoom.process])):
        opd = graph.value(link, OPM.inOPD)
        same_opd = child is None or opd is None or opd == child
        if same_opd and is_a(graph, link, OPM.ProceduralLink):
            for node in subprocesses:
                builder.add(link, OPM.distributedTo, node)


# vlastnosti věcí a vazeb

def add_properties(builder) -> None:
    """essence a affiliation (co text neuvádí, je výchozí)"""
    essences = Counter(builder.stated[name].get("essence", "informatical") for name in builder.things)
    primary = builder.primary_essence
    if not primary:     # essence většiny věcí
        primary = "physical" if essences["physical"] > essences["informatical"] else "informatical"
    for name, node in builder.things.items():
        stated = builder.stated[name]
        builder.add(node, OPM.essence, stated.get("essence", primary))
        builder.add(node, OPM.affiliation, stated.get("affiliation", "systemic"))
    builder.add(M.model, RDF.type, OPM.Model)
    builder.add(M.model, OPM.primaryEssence, primary)


def add_link_specs(builder) -> None:
    """Stavy a modifier vazby v jedné hodnotě (dvě vazby s jinou jsou různé)"""
    graph = builder.graph
    for link in list(graph.subjects(RDF.type, OPM.ProceduralLink)):
        parts = []
        for prop in ("state", "fromState", "toState", "modifier"):
            values = sorted(str(value) for value in graph.objects(link, OPM[prop]))
            parts.append(f"{prop}={','.join(values)}")
        builder.add(link, OPM.linkSpec, ";".join(parts))


def add_roles(builder) -> None:
    """Přímé vlastnosti objekt -> proces"""
    graph = builder.graph
    for kind, prop in ROLE.items():
        for link in graph.subjects(RDF.type, OPM[kind]):
            obj = graph.value(link, OPM.object)
            process = graph.value(link, OPM.process)
            if obj is not None and process is not None:
                builder.add(obj, OPM[prop], process)
                builder.add(obj, OPM.transformedBy if prop.endswith("By") else OPM.enables, process)


def add_structure(builder) -> None:
    """Přímé strukturní vlastnosti a refinees"""
    graph = builder.graph
    for kind, (prop, inverse) in STRUCTURE.items():
        for link in graph.subjects(RDF.type, OPM[kind]):
            source = graph.value(link, OPM.source)
            target = graph.value(link, OPM.target)
            if source is not None and target is not None:
                builder.add(source, OPM[prop], target)
                builder.add(source, OPM.refinee, target)
                if inverse:
                    builder.add(target, OPM[inverse], source)
    for subprocess, parent in list(graph.subject_objects(OPM.subprocessOf)):
        builder.add(parent, OPM.refinee, subprocess)


# atributy

def ancestors(graph: Graph, thing) -> set:
    """Generals a classes věci, i nepřímé"""
    found = set()
    waiting = [thing]
    while waiting:
        node = waiting.pop()
        for prop in (OPM.specializes, OPM.instanceOf):
            for ancestor in graph.objects(node, prop):
                if ancestor not in found:
                    found.add(ancestor)
                    waiting.append(ancestor)
    return found


def add_values(builder) -> None:
    """ "Attribute of X is v.": v je možná hodnota atributu

    Když X hodnoty dědí od general nebo class věta jen jednu používá (zkontroluje ji OPM-9-036)
    """
    graph = builder.graph
    with_values = {attribute for attribute, _, _ in builder.values}
    for (owner, _), state in builder.states.items():
        if (state, OPM.declared, Literal(True)) in graph:
            with_values.add(owner)
    for attribute, value, sentence in builder.values:
        feature, owner = attribute.split(" of ", 1)
        inherits = False
        for ancestor in ancestors(graph, builder.things[owner]):
            if f"{feature} of {graph.value(ancestor, OPM.name)}" in with_values:
                inherits = True
        state = builder.states[attribute, value]
        if inherits:
            builder.add(state, OPM.valueSentence, sentence)
        else:
            builder.add(state, OPM.declared, True)


def feature_kind(graph: Graph, feature) -> str | None:
    """Objekt je attribute, proces operation (None = druh není jasný)"""
    is_object = is_a(graph, feature, OPM.Object)
    if is_object == is_a(graph, feature, OPM.Process):
        return None
    return "attribute" if is_object else "operation"


def add_features(builder) -> None:
    """Jméno feature bez vlastníka a její role (attribute nebo operation)"""
    graph = builder.graph
    for name, node in builder.things.items():
        if " of " in name:
            builder.add(node, OPM.featureName, name.split(" of ", 1)[0])
    first = defaultdict(list)       # věta -> vazby prvního seznamu
    second = defaultdict(list)      # věta -> vazby za "as well as"
    for link in graph.subjects(RDF.type, OPM.ExhibitionLink):
        number = graph.value(link, OPM.featureList)
        if number is not None:
            links = first if int(number) == 1 else second
            links[graph.value(link, OPM.sentence)].append(link)

    for sentence in first:
        role = "attribute"
        other_role = "operation"
        if is_a(graph, graph.value(first[sentence][0], OPM.source), OPM.Process):
            role, other_role = other_role, role
        kinds = {feature_kind(graph, graph.value(link, OPM.target)) for link in first[sentence]} - {None}
        if not second[sentence] and len(kinds) == 1:        # jediný seznam: role podle druhu věcí
            role = kinds.pop()
        for link in first[sentence]:
            builder.add(link, OPM.featureRole, role)
        for link in second[sentence]:
            builder.add(link, OPM.featureRole, other_role)


# trvání procesů

def amount(duration: str) -> tuple | None:
    """ "5 hours" -> (5, hour), None = číslo je parametr"""
    match = AMOUNT.match(duration.strip())
    value = trees.number(match.group(1)) if match else None
    if value is None:
        return None
    return value, match.group(2).lower().rstrip("s")


def durations(graph: Graph, process) -> tuple[list, list]:
    """Minima a maxima procesu [(text, věta)] z vět o trvání a z exceptions"""
    sentence = graph.value(process, OPM.durationSentence)
    shortest = [(str(text), sentence) for text in graph.objects(process, OPM.minDuration)]
    longest = [(str(text), sentence) for text in graph.objects(process, OPM.maxDuration)]
    for link in graph.subjects(OPM.source, process):
        if is_a(graph, link, OPM.ExceptionLink):
            limit = (str(graph.value(link, OPM.duration)), graph.value(link, OPM.sentence))
            if str(graph.value(link, OPM.exceptionKind)) == "undertime":
                shortest.append(limit)
            else:
                longest.append(limit)
    return shortest, longest


def add_durations(builder) -> None:
    """Minimum a maximum ve stejné jednotce jako čísla (OPM-9-170)"""
    graph = builder.graph

    def position(sentence) -> tuple:
        return int(graph.value(sentence, OPM.line)), int(graph.value(sentence, OPM.column))

    for process in list(builder.things.values()):
        shortest, longest = durations(graph, process)
        for min_text, min_sentence in shortest:
            for max_text, max_sentence in longest:
                low = amount(min_text)
                high = amount(max_text)
                if low is None or high is None or low[1] != high[1]:
                    continue
                builder.add(process, OPM.minDurationValue, low[0])
                builder.add(process, OPM.maxDurationValue, high[0])
                if low[0] > high[0]:        # do hlášení, jak jsou v textu
                    builder.add(process, OPM.durationsShown, f"{min_text} | {max_text}")
                    builder.add(process, OPM.durationsSentence, max(min_sentence, max_sentence, key=position))


def add_humans(builder) -> None:
    if builder.humans is None:
        return
    for name, node in builder.things.items():
        if is_a(builder.graph, node, OPM.Object):
            builder.add(node, OPM.isHuman, name.lower() in builder.humans)


def complete(builder) -> None:
    """Doplní graf po přečtení všech vět"""
    builder.opd = None      # doplněné věci nepatří do jednoho OPD
    add_kinds(builder)
    for zoom in builder.zooms:
        add_steps(builder, zoom)
        check_sequence(builder, zoom)
        distribute_links(builder, zoom)
    add_properties(builder)
    add_link_specs(builder)
    add_roles(builder)
    add_structure(builder)
    add_values(builder)
    add_features(builder)
    add_durations(builder)
    add_humans(builder)
