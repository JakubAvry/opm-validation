"""Převod OPL do RDF

Strom každé věty z parseru se převede na uzly a vazby podle ontologie (ontologie.ttl)
- každá vazba je vlastní uzel, který ví ze které věty a OPD je
- co plyne až z celého modelu (druhy věcí, výchozí vlastnosti, in-zoom...) doplní model.py

Použití:
python -m opmvalid.rdf <model.opl>
--turtle out.ttl        uloží graf
--humans "A, B"         objekty, které jsou lidé
"""

from __future__ import annotations
import argparse
import re
import sys
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path
from lark import Tree
from rdflib import RDF, Graph, Literal, Namespace
from rdflib.term import Node
from . import config, model, parser, trees

OPM = Namespace(config.OPM_NS)
M = Namespace(config.MODEL_NS)

# věta -> třída vazby
LINK_OF = {
    "consumption": "ConsumptionLink",
    "result": "ResultLink",
    "effect": "EffectLink",
    "change": "ChangeLink",
    "agent": "AgentLink",
    "instrument": "InstrumentLink",
}
# třída vazby -> její nadtřídy
SUPER = {
    "ConsumptionLink": ["TransformingLink", "ProceduralLink", "Link"],
    "ResultLink": ["TransformingLink", "ProceduralLink", "Link"],
    "EffectLink": ["TransformingLink", "ProceduralLink", "Link"],
    "ChangeLink": ["EffectLink", "TransformingLink", "ProceduralLink", "Link"],
    "AgentLink": ["EnablingLink", "ProceduralLink", "Link"],
    "InstrumentLink": ["EnablingLink", "ProceduralLink", "Link"],
    "InvocationLink": ["Link"],
    "ExceptionLink": ["Link"],
    "AggregationLink": ["FundamentalLink", "StructuralLink", "Link"],
    "ExhibitionLink": ["FundamentalLink", "StructuralLink", "Link"],
    "GeneralizationLink": ["FundamentalLink", "StructuralLink", "Link"],
    "ClassificationLink": ["FundamentalLink", "StructuralLink", "Link"],
    "TaggedLink": ["StructuralLink", "Link"],
}
# věta (pravidlo gramatiky) -> metoda, která ji převede
READERS = {
    "consumption": "transforming",
    "result": "transforming",
    "effect": "transforming",
    "instrument": "transforming",
    "agent": "transforming",
    "fig_agent_procs": "agent_of_processes",
    "change": "change",
    "ax_cond_there_is": "condition",
    "opc_cond_negation": "condition",
    "invocation": "invocation",
    "exception": "exception",
    "opc_duration": "duration",
    "probabilistic": "probabilistic",
    "generic_property": "properties",
    "state_enum": "states_sentence",
    "state_enum_open": "states_sentence",
    "single_state": "states_sentence",
    "state_mark": "states_sentence",
    "states_mark": "states_sentence",
    "ax_combined_state": "states_sentence",
    "opc_stateful": "states_sentence",
    "state_sentence": "states_sentence",
    "aggregation": "aggregation",
    "exhibition": "exhibition",
    "state_characterization": "state_characterization",
    "attribute_value": "attribute",
    "attribute_range": "attribute",
    "attribute_range_clause": "attribute",
    "instantiation": "instantiation",
    "ax_instances": "instantiation",
    "tagged_null": "tagged",
    "tagged_uni": "tagged",
    "reciprocal": "tagged",
    "reciprocal_null": "tagged",
    "opc_reciprocal_null": "tagged",
    "zoom": "zoom",
    "ax_zoom_new_diagram": "zoom",
    "unfold": "unfold",
    "unfold_new_diagram": "unfold",
    "refinement": "refinement",
    "folding": "folding",
}
READERS_BY_PREFIX = {
    "event_": "event",
    "cond_": "condition",
    "gen_": "generalization",
    "ax_gen": "generalization",
}
CONDITION_READERS = {
    "cond_agent": "condition_agent",
    "cond_requires_that": "condition_requires",
    "opc_cond_negation": "condition_negation",
    "ax_cond_there_is": "condition_there_is",
    "cond_if": "condition_if",
    "cond_occurs": "condition_occurs",
    "cond_fan": "condition_fan",
    "cond_agent_fan": "condition_agent_fan",
    "cond_requires_fan": "condition_requires_fan",
}
# věty s událostí a pravidlo, že obě jména objektu jsou stejná
EVENT_LINK = {"event_consumption": "consumption", "event_effect": "effect", "event_instrument": "instrument"}
EVENT_RULE = {
    "event_consumption": "OPM-9-092",
    "event_effect": "OPM-9-096",
    "event_instrument": "OPM-9-102",
    "event_change": "OPM-9-109",
    "event_change_any": "OPM-9-115",
}
# věty s podmínkou: pravidlo bez stavu a se stavem
CONDITION_RULE = {
    "consumption": ("OPM-9-132", "OPM-9-144"),
    "effect": ("OPM-9-135", "OPM-9-135"),
    "agent": ("OPM-9-138", "OPM-9-157"),
    "instrument": ("OPM-9-141", "OPM-9-160"),
}
FAN_RULE = "OPM-12-019"
VERB_LINK = {"consumes": "consumption", "yields": "result", "affects": "effect", "requires": "instrument"}
STATE_MARKS = {"initial": OPM.isInitial, "final": OPM.isFinal, "default": OPM.isDefault}
DEFAULT_TAG = {"tagged_null": "relates to", "reciprocal_null": "related", "opc_reciprocal_null": "equivalent"}
RECIPROCAL = ("reciprocal", "reciprocal_null", "opc_reciprocal_null")

RANGE = re.compile(r"(\d+(?:[.,]\d+)?|[A-Za-z]+) (?:to|through) (\d+(?:[.,]\d+)?|[A-Za-z]+)")
OPD_LABEL = re.compile(r"SD\d*(?:\.\d+)*")
PLURALS = (("ies", "y"), ("es", ""), ("s", ""))     # koncovka -> jednotné číslo


@dataclass
class End:
    """Objekt na konci vazby"""
    name: str | None
    state: str | None = None
    multiplicity: str | None = None
    where: str | None = None        # omezení za "where"


def slug(text: str) -> str:
    """Text pro adresu uzlu"""
    return re.sub(r"[^A-Za-z0-9]+", "_", text).strip("_") or "x"


def opd_labels(tree: Tree) -> list[str]:
    return [word for word in trees.tokens(tree) if OPD_LABEL.fullmatch(word)]


def change_items(tree: Tree) -> list[Tree]:
    """Části věty typu "Object from state to state" """
    return [child for child in trees.children(tree) if child.data.startswith(("change", "opc_change"))]


class Builder:
    """Graf jednoho modelu"""

    def __init__(self, humans: set | None = None, primary_essence: str | None = None):
        self.graph = Graph()
        self.graph.bind("opm", OPM)
        self.graph.bind("m", M)
        self.humans = humans
        self.primary_essence = primary_essence
        self.count = 0      # pro jména uzlů l1, atd.
        self.addresses = set()      # adresy věcí a stavů

        # co je v modelu
        self.things = {}        # jméno -> uzel
        self.states = {}        # (objekt, stav) -> uzel
        self.kinds = defaultdict(set)       # jméno -> {"object", "process"}
        self.kind_sentence = {}     # (jméno, druh) -> první věta, kde tak je
        self.stated = defaultdict(dict)     # jméno -> vlastnosti, které text uvádí
        self.zooms: list[model.Zoom] = []
        self.values = []        # (atribut, hodnota, věta) z vět "Attribute of X is v."

        # co se ví o celém textu předem (survey)
        self.names = set()      # všechna jména
        self.named_elsewhere = set()        # jména i jinde než na začátku věty
        self.declared = defaultdict(set)        # objekt -> jeho stavy

        # právě čtená věta
        self.sentence = None
        self.opd = None
        self.path = None
        self.start = None       # kde věta začíná (za jménem cesty)
        self.last_owner = None      # objekt poslední věty o stavech

    # uzly

    def add(self, node, prop, value) -> None:
        """Trojice do grafu (text a číslo jako Literal)"""
        if not isinstance(value, Node):
            value = Literal(value)
        self.graph.add((node, prop, value))

    def new(self, prefix: str, kind=None):
        """Nový uzel (kind = jeho třída)"""
        self.count += 1
        node = M[f"{prefix}{self.count}"]
        if kind is not None:
            self.add(node, RDF.type, kind)
        return node

    def address(self, text: str):
        """Volná adresa uzlu, "Order_Checking" a "Order Checking" by jinak byly jeden uzel"""
        node = M[text]
        number = 2
        while node in self.addresses:
            node = M[f"{text}_{number}"]
            number += 1
        self.addresses.add(node)
        return node

    def thing(self, name: str, kind: str | None = None):
        """Uzel věci (kind = object nebo process, pokud to z věty plyne)"""
        if name not in self.things:
            node = self.address("t_" + slug(name))
            self.things[name] = node
            self.add(node, RDF.type, OPM.Thing)
            self.add(node, OPM.name, name)
            if " of " in name and not name.startswith("State "):
                owner = name.split(" of ", 1)[1]
                self.add(node, OPM.featureOf, self.thing(owner))
        node = self.things[name]
        if kind:
            self.kinds[name].add(kind)
            if self.sentence is not None:
                self.kind_sentence.setdefault((name, kind), self.sentence)
        if self.opd is not None:
            self.add(node, OPM.shownIn, self.opd)
        return node

    def state(self, owner: str, name: str, declared: bool = False):
        """Uzel stavu (declared = text říká, že objekt ten stav má)"""
        key = (owner, name)
        if key not in self.states:
            node = self.address(f"s_{slug(owner)}__{slug(name)}")
            self.states[key] = node
            self.add(node, RDF.type, OPM.State)
            self.add(node, OPM.name, name)
            self.add(node, OPM.stateOf, self.thing(owner, "object"))
        if declared:
            self.add(self.states[key], OPM.declared, True)
        return self.states[key]

    def opd_node(self, label: str | None):
        if label is None:
            return None
        node = M["opd_" + slug(label)]
        self.add(node, RDF.type, OPM.OPD)
        self.add(node, OPM.label, label)
        return node

    def sentence_node(self, sentence: parser.Sentence):
        node = M[f"s{sentence.line}_{sentence.column}"]
        self.add(node, RDF.type, OPM.Sentence)
        self.add(node, OPM.line, sentence.line)
        self.add(node, OPM.column, sentence.column)
        self.add(node, OPM.text, sentence.text)
        for dialect in sentence.dialect:
            self.add(node, OPM.dialect, dialect)
        if self.opd is not None:
            self.add(node, OPM.inOPD, self.opd)
        return node

    def defect(self, rule: str, detail: str) -> None:
        """Vada znění věty (nahlásí ji validate.py)"""
        node = self.new("d", OPM.Defect)
        self.add(node, OPM.violates, rule)
        self.add(node, OPM.sentence, self.sentence)
        self.add(node, OPM.detail, detail)

    # vazby

    def link(self, kind: str, **ends):
        """Uzel vazby (ends = vlastnost -> uzel)"""
        node = self.new("l", OPM[kind])
        for parent in SUPER[kind]:
            self.add(node, RDF.type, OPM[parent])
        self.add(node, OPM.sentence, self.sentence)
        if self.opd is not None:
            self.add(node, OPM.inOPD, self.opd)
        if self.path:
            self.add(node, OPM.pathLabel, self.path)
        for prop, value in ends.items():
            self.add(node, OPM[prop], value)
        return node

    def structural(self, kind: str, source: str, target: str):
        return self.link(kind, source=self.thing(source), target=self.thing(target))

    def set_modifier(self, link, modifier: str | None) -> None:
        """event nebo condition"""
        if modifier:
            self.add(link, OPM.modifier, modifier)
            self.add(link, RDF.type, OPM.EventLink if modifier == "event" else OPM.ConditionLink)

    def ranges(self, multiplicity: str) -> None:
        """Rozsahy v počtu ("2 to 4") jako uzly s mezemi"""
        for match in RANGE.finditer(multiplicity):
            lower = trees.number(match.group(1))
            upper = trees.number(match.group(2))
            if lower is not None and upper is not None:
                node = self.new("r", OPM.Range)
                self.add(node, OPM["lower"], lower)     # OPM.lower je metoda str
                self.add(node, OPM["upper"], upper)
                self.add(node, OPM.text, match.group(0))
                self.add(node, OPM.sentence, self.sentence)

    def set_amount(self, link, end: End, prop=OPM.multiplicity) -> None:
        """Počet a omezení na konci vazby"""
        if end.multiplicity:
            self.add(link, prop, end.multiplicity)
            self.ranges(end.multiplicity)
        if end.where:
            self.add(link, OPM.constraint, end.where)

    def procedural(self, kind: str, process: str, end: End, modifier: str | None = None):
        """Vazba mezi procesem a objektem"""
        link = self.link(LINK_OF[kind], process=self.thing(process, "process"))
        self.add(link, OPM.object, self.thing(end.name, "object"))
        self.set_amount(link, end)
        if end.state:
            self.add(link, OPM.state, self.state(end.name, end.state))
        self.set_modifier(link, modifier)
        return link

    def fan(self, kind: str, links: list, shared_end: str) -> None:
        """Vějíř vazeb se společným koncem"""
        node = self.new("f", OPM.Fan)
        self.add(node, OPM.fanKind, kind)
        self.add(node, OPM.sentence, self.sentence)
        self.add(node, OPM.convergentEnd, self.things[shared_end])
        for link in links:
            self.add(node, OPM.member, link)

    # objekt ve větě

    def end(self, tree: Tree) -> End:
        """Objekt s počtem, stavem a omezením"""
        end = End(None)
        for child in trees.children(tree):
            if child.data == "mult":
                end.multiplicity = trees.all_words(child)
            elif child.data == "state":
                end.state = trees.phrase(child)
            elif child.data == "opc_at_state":
                end.state = trees.states(child)[0]
            elif child.data == "where":
                end.where = ", ".join(trees.all_words(part) for part in trees.children(child, "constraint"))
            elif trees.is_name(child):
                end.name = trees.name(child)

        at_start = self.start is not None and trees.start_of(tree) == self.start
        if at_start and end.state is None and end.multiplicity is None:
            end.state, end.name = self.split_state(end.name)
        if end.multiplicity is not None:
            end.name = self.singular(end.name)
        return end

    def end_of(self, tree: Tree) -> End:
        """První objekt pod uzlem"""
        return self.end(trees.first(tree, "obj"))

    def ends(self, tree: Tree, kind: str) -> list[End]:
        """Objekty ze seznamu"""
        return [self.end(child) for child in trees.children(trees.first(tree, kind), "obj")]

    def split_state(self, name: str) -> tuple[str | None, str]:
        """Stav na začátku věty má velké písmeno: "Ready Operator" -> (ready, Operator)

        Jen když objekt ten stav opravdu má a celé jméno není jiná věc v modelu
        """
        if name in self.declared or name in self.named_elsewhere:
            return None, name
        words = name.split()
        for length in range(1, len(words)):
            state = " ".join(words[:length]).lower()
            rest = " ".join(words[length:])
            if state in self.declared.get(rest, ()):
                return state, rest
        return None, name

    def singular(self, name: str) -> str:
        """Jméno v množném čísle -> jednotné (jen když je v textu nebo v seznamu lidí)"""
        for ending, replacement in PLURALS:
            last_word = name.split(" ")[-1]
            if last_word.endswith(ending) and len(last_word) > len(ending) + 1:
                candidate = name[:-len(ending)] + replacement
                if candidate in self.names or (self.humans is not None and candidate.lower() in self.humans):
                    return candidate
        return name

    # čtení věty

    def read(self, sentence: parser.Sentence) -> None:
        self.opd = self.opd_node(sentence.opd)
        self.sentence = self.sentence_node(sentence)
        tree = parser.root(sentence.tree)
        whole = sentence.tree.children[0]
        self.path = str(whole.children[0]) if whole.data == "path_sentence" else None
        self.start = trees.start_of(tree)

        reader = READERS.get(tree.data)
        for prefix, method in READERS_BY_PREFIX.items():
            if reader is None and tree.data.startswith(prefix):
                reader = method
        if reader is not None:
            getattr(self, reader)(tree)

    # procedurální vazby

    def transforming(self, tree: Tree) -> None:
        """consumption, result, effect, instrument, agent"""
        fan = trees.fan_kind(tree)
        if trees.first(tree, "proc_alts"):      # víc procesů a jeden objekt
            end = self.end_of(tree)
            links = [self.procedural(tree.data, process, end) for process in trees.alternatives(tree)]
            self.fan(fan, links, end.name)
        elif fan:
            process = trees.names(tree)[0]
            links = [self.procedural(tree.data, process, end) for end in self.ends(tree, "obj_alts")]
            self.fan(fan, links, process)
        else:
            process = trees.names(tree)[0]
            for end in self.ends(tree, "obj_list"):
                self.procedural(tree.data, process, end)

    def agent_of_processes(self, tree: Tree) -> None:
        """Jeden agent a víc procesů"""
        for end in self.ends(tree, "obj_list"):
            for process in trees.names(tree):
                self.procedural("agent", process, end)

    def change_item(self, process: str, tree: Tree, modifier: str | None = None):
        """Změna stavu objektu"""
        link = self.link("ChangeLink", process=self.thing(process, "process"))
        self.set_modifier(link, modifier)
        obj = trees.names(tree)[0]
        self.add(link, OPM.object, self.thing(obj, "object"))

        states = trees.states(tree)
        start = []
        end = []
        if tree.data == "change_in_alts":       # from a or b to c
            start = trees.all_states(trees.first(tree, "states_or"))
            end = states[-1:]
        elif tree.data in ("change_out", "opc_change_to_state", "opc_change_from_any"):
            end = states[:1]
        elif tree.data in ("change_io", "change_in", "opc_change_any"):
            start = states[:1]
        for target in trees.children(tree, "to_state") + trees.children(tree, "to_alts"):
            end = end + trees.all_states(target)
        for state in start:
            self.add(link, OPM.fromState, self.state(obj, state))
        for state in end:
            self.add(link, OPM.toState, self.state(obj, state))
        return link

    def change(self, tree: Tree) -> None:
        process = trees.names(tree)[0]
        links = [self.change_item(process, item) for item in change_items(tree)]
        fan = trees.fan_kind(tree)
        if fan:
            self.fan(fan, links, process)

    def invocation(self, tree: Tree) -> None:
        def invoke(source: str, target: str):
            return self.link("InvocationLink", source=self.thing(source, "process"),
                             target=self.thing(target, "process"))

        fan = trees.fan_kind(tree)
        if trees.first(tree, "fan_head_or", "fan_head_xor"):
            target = trees.names(tree)[-1]
            self.fan(fan, [invoke(source, target) for source in trees.alternatives(tree)], target)
            return
        source = trees.names(tree)[0]
        listed = trees.first(tree, "proc_list") or trees.first(tree, "proc_alts")
        if listed is None:
            invoke(source, source)      # invokes itself
            return
        targets = trees.names(listed)
        if source in targets and not fan:
            self.defect("OPM-9-129", f'"{source}" is named again instead of "itself"')
        links = [invoke(source, target) for target in targets]
        if fan:
            self.fan(fan, links, source)

    def exception(self, tree: Tree) -> None:
        tree = trees.first(tree, "opc_exception") or tree
        handler, source = trees.names(tree)[:2]
        link = self.link("ExceptionLink", source=self.thing(source, "process"),
                         target=self.thing(handler, "process"))
        self.add(link, OPM.exceptionKind, "undertime" if "short" in trees.tokens(tree) else "overtime")
        self.add(link, OPM.duration, trees.phrase(trees.first(tree, "duration")))

    def duration(self, tree: Tree) -> None:
        """Nejkratší a nejdelší trvání procesu (OPCloud)"""
        words = trees.tokens(tree)
        durations = [trees.phrase(child) for child in trees.children(tree, "duration")]
        process = self.thing(trees.names(tree)[0], "process")
        self.add(process, OPM.durationSentence, self.sentence)
        if "minimal" in words:
            self.add(process, OPM.minDuration, durations[0])
            if "maximal" in words and len(durations) == 2:
                self.add(process, OPM.maxDuration, durations[1])
        elif "maximal" in words:
            self.add(process, OPM.maxDuration, durations[0])

    def probabilistic(self, tree: Tree) -> None:
        """Vějíř s pravděpodobností (člen bez ní nemá "with probability")"""
        links = []
        members = trees.children(tree)
        items = [child for child in members if child.data in ("prob_item", "prob_bare")]
        if items:
            shared_end = trees.names(tree)[0]
            for item in items:
                links.append(self.procedural("result", shared_end, self.end_of(item)))
        else:
            items = [child for child in members if child.data in ("prob_proc", "prob_proc_bare")]
            end = self.end_of(tree)
            shared_end = end.name
            kind = "consumption"
            for word in trees.tokens(tree):
                if word in ("consumes", "yields", "affects"):
                    kind = VERB_LINK[word]
                    break
            for item in items:
                links.append(self.procedural(kind, trees.names(item)[0], end))
        for item, link in zip(items, links):
            if item.data in ("prob_item", "prob_proc"):
                self.add(link, OPM.probability, str(item.children[-1]))
        self.fan("probabilistic", links, shared_end)

    # událost: "Object initiates Process, which consumes Object."

    def event(self, tree: Tree) -> None:
        initiator = self.end_of(tree)
        if tree.data == "event_fan":
            self.event_fan(tree, initiator)
        elif tree.data == "event_agent_fan":
            links = [self.procedural("agent", process, initiator, "event") for process in trees.alternatives(tree)]
            self.fan(trees.fan_kind(tree), links, initiator.name)
        elif tree.data == "event_agent":
            self.procedural("agent", trees.names(tree)[0], initiator, "event")
        else:
            process = trees.names(tree)[0]
            self.check_event_object(tree, initiator)
            if tree.data in EVENT_LINK:
                self.procedural(EVENT_LINK[tree.data], process, initiator, "event")
            else:
                self.change_item(process, change_items(tree)[0], "event")

    def event_fan(self, tree: Tree, initiator: End) -> None:
        tail = trees.first(tree, "event_tail")
        if trees.first(tail, "obj"):
            again = self.end_of(tail).name
            if again != initiator.name:
                self.defect(FAN_RULE, f'"{initiator.name}" initiates, but "{again}" is the object after "which"')
        kind = VERB_LINK[trees.tokens(tail)[0]]
        links = [self.procedural(kind, process, initiator, "event") for process in trees.alternatives(tree)]
        self.fan(trees.fan_kind(tree), links, initiator.name)

    def check_event_object(self, tree: Tree, initiator: End) -> None:
        """Objekt je ve větě dvakrát a musí to být ten samý"""
        kind = tree.data
        second = trees.children(tree)[2:]
        if not second:
            return
        item = second[0]
        if item.data == "obj":
            other = self.end(item)
            name, state = other.name, other.state
        else:
            name = trees.first_or_none(trees.names(item))
            state = None
            if item.data in ("change_io", "change_in", "change_in_alts"):
                state = trees.first_or_none(trees.states(item))

        if name != initiator.name:
            rule = EVENT_RULE[kind]
            if kind == "event_consumption" and initiator.state:
                rule = "OPM-9-106"
            self.defect(rule, f'"{initiator.name}" initiates, but "{name}" is the object after "which"')
        elif kind == "event_instrument" and initiator.state != state:
            self.defect("OPM-9-121", f'the initiating state "{initiator.state or "-"}" differs from the required '
                                     f'state "{state or "-"}"')
        elif kind == "event_change" and initiator.state and state and initiator.state != state:
            rule = "OPM-9-109" if item.data == "change_io" else "OPM-9-112"
            self.defect(rule, f'the initiating state "{initiator.state}" is not the input state "{state}"')

    # podmínka: "Process occurs if Object exists, in which case ..., otherwise Process is skipped."
    # objekt i proces jsou ve větě dvakrát, rozdíly se sbírají do problems

    def condition(self, tree: Tree) -> None:
        getattr(self, CONDITION_READERS[tree.data])(tree)

    def condition_subject(self, tree: Tree) -> End:
        """Objekt (a stav), na kterém podmínka je"""
        subject = trees.first(tree, "cond_subject", "opc_cond_at_state")
        return self.subject(subject)

    def subject(self, subject: Tree) -> End:
        negation = trees.first(subject, "opc_negation")
        if negation:
            return self.negated(negation)
        if trees.first(subject, "obj"):
            return self.end_of(subject)
        return End(trees.names(subject)[0], trees.first_or_none(trees.states(subject)))

    def mark_negation(self, link, subject: Tree) -> None:
        """Podmínka platí, když objekt neexistuje nebo není ve stavu"""
        if trees.first(subject, "opc_negation"):
            self.add(link, RDF.type, OPM.NegationLink)

    def negated(self, negation: Tree) -> End:
        """does not exist, is not at state"""
        names = trees.names(negation)
        for obj in trees.children(negation, "obj"):
            names += trees.names(obj)
        return End(names[0], trees.first_or_none(trees.states(negation)))

    def check_skipped(self, problems: list, tree: Tree, process: str) -> None:
        """otherwise Process is skipped"""
        for skip in trees.children(tree, "skip"):
            names = trees.names(skip)
            if names and names[0] != process:
                problems.append(f'"{process}" is the conditioned process, but "{names[0]}" is skipped')

    def check_changed(self, problems: list, subject: End, item: Tree) -> None:
        """changes Object from state"""
        name = trees.first_or_none(trees.names(item))
        start = None
        if item.data in ("change_io", "change_in"):
            start = trees.first_or_none(trees.states(item))
        if name != subject.name:
            problems.append(f'the condition is on "{subject.name}", but "{name}" is the object after "changes"')
        elif subject.state and start and subject.state != start:
            problems.append(f'the condition state "{subject.state}" is not the input state "{start}"')

    def check_effect(self, problems: list, process: str, subject: End, effect: Tree) -> tuple:
        """Část za "in which case": (druh vazby, změna nebo None)"""
        words = trees.tokens(effect)
        names = trees.names(effect)
        if "consumed" in words:     # Object is consumed
            if names[0] != subject.name:
                problems.append(f'the condition is on "{subject.name}", but "{names[0]}" is consumed')
            return "consumption", None

        verb = ""
        for word in words:
            if word in ("consumes", "affects", "changes"):
                verb = word
                break
        if names and names[0] != process:       # nebo "the occurring process"
            problems.append(f'"{process}" is the conditioned process, but "{names[0]}" {verb} the object')
        items = change_items(effect)
        if items:
            self.check_changed(problems, subject, items[0])
            return "change", items[0]
        if trees.first(effect, "obj"):
            obj = self.end_of(effect).name
            if obj != subject.name:
                problems.append(f'the condition is on "{subject.name}", but "{obj}" is the object after "{verb}"')
        return ("consumption" if verb == "consumes" else "effect"), None

    def report_condition(self, problems: list, kind: str, state: str | None = None, item: Tree | None = None,
                         fan: bool = False) -> None:
        if not problems:
            return
        if fan:
            rule = FAN_RULE
        elif kind == "change":
            rule = "OPM-9-147"
            if item.data == "change_in":
                rule = "OPM-9-151"
            elif item.data in ("change_out", "opc_change_to_state", "opc_change_from_any"):
                rule = "OPM-9-154"
        else:
            without_state, with_state = CONDITION_RULE[kind]
            rule = with_state if state else without_state
        self.defect(rule, "; ".join(problems))

    def conditioned(self, process: str, subject: End, effect: Tree):
        """Vazba z části za "in which case" """
        words = trees.tokens(effect)
        if "consumed" in words or "consumes" in words:
            return self.procedural("consumption", process, subject, "condition")
        if "affects" in words:
            return self.procedural("effect", process, subject, "condition")
        if "changes" in words:
            return self.change_item(process, change_items(effect)[0], "condition")
        return None

    def condition_agent(self, tree: Tree) -> None:
        """Agent handles Process if Agent is state, else Process is skipped."""
        problems = []
        agent = self.end_of(tree)
        process = trees.names(tree)[0]
        subject = self.condition_subject(tree)
        if subject.name != agent.name:
            problems.append(f'"{agent.name}" handles, but the condition is on "{subject.name}"')
        elif agent.state and subject.state and agent.state != subject.state:
            problems.append(f'the agent state "{agent.state}" is not the condition state "{subject.state}"')
        else:
            agent.state = agent.state or subject.state
        self.check_skipped(problems, tree, process)
        link = self.procedural("agent", process, agent, "condition")
        self.mark_negation(link, trees.first(tree, "cond_subject"))
        self.report_condition(problems, "agent", agent.state or subject.state)

    def condition_requires(self, tree: Tree) -> None:
        """Process requires that Object is state, otherwise Process is skipped."""
        problems = []
        process = trees.names(tree)[0]
        subject = self.condition_subject(tree)
        self.check_skipped(problems, tree, process)
        link = self.procedural("instrument", process, subject, "condition")
        self.mark_negation(link, trees.first(tree, "cond_subject"))
        self.report_condition(problems, "instrument", subject.state)

    def condition_negation(self, tree: Tree) -> None:
        """Process occurs if Object does not exist. (OPCloud)"""
        subject = self.negated(trees.first(tree, "opc_negation"))
        link = self.procedural("instrument", trees.names(tree)[0], subject, "condition")
        self.add(link, RDF.type, OPM.NegationLink)

    def condition_there_is(self, tree: Tree) -> None:
        """Process occurs if there is state Object, in which case ... (jen Annex A)"""
        problems = []
        process, obj = trees.names(tree)[:2]
        subject = End(obj, trees.states(tree)[0])
        effect = trees.first(tree, "cond_effect")
        self.check_skipped(problems, tree, process)
        kind, item = self.check_effect(problems, process, subject, effect)
        self.conditioned(process, subject, effect)
        self.report_condition(problems, kind, subject.state, item)

    def condition_occurs(self, tree: Tree) -> None:
        """Process occurs if Object is state, in which case ..., otherwise Process is skipped."""
        problems = []
        process = trees.names(tree)[0]
        subject = self.condition_subject(tree)
        effect = trees.first(tree, "cond_effect")
        self.check_skipped(problems, tree, process)
        if effect:
            kind, item = self.check_effect(problems, process, subject, effect)
            self.conditioned(process, subject, effect)
            self.report_condition(problems, kind, subject.state, item)
            return
        link = self.procedural("instrument", process, subject, "condition")
        self.mark_negation(link, trees.first(tree, "cond_subject", "opc_cond_at_state"))
        self.report_condition(problems, "instrument", subject.state)

    def condition_if(self, tree: Tree) -> None:
        """If Object exists then ..., otherwise bypass Process."""
        problems = []
        subject_tree = trees.children(tree)[0]
        subject = self.end(subject_tree) if subject_tree.data == "obj" else self.subject(subject_tree)
        then = trees.first(tree, "cond_then")
        words = trees.tokens(then)
        names = trees.names(then)
        obj = self.end_of(then).name if trees.first(then, "obj") else None
        item = None
        if "handles" in words:
            kind = "agent"
            process = names[-1]
            agent = obj or names[0]
            if agent != subject.name:
                problems.append(f'the condition is on "{subject.name}", but "{agent}" handles')
            link = self.procedural("agent", process, subject, "condition")
        elif "changes" in words:
            kind = "change"
            process = names[0]
            item = change_items(then)[0]
            self.check_changed(problems, subject, item)
            link = self.change_item(process, item, "condition")
        else:
            process = names[0]
            kind = "instrument"
            if "consumes" in words:
                kind = "consumption"
            elif "affects" in words:
                kind = "effect"
            if obj and obj != subject.name:
                verb = "consumes" if "consumes" in words else "affects"
                problems.append(f'the condition is on "{subject.name}", but "{obj}" is the object after "{verb}"')
            link = self.procedural(kind, process, subject, "condition")
        if subject_tree.data != "obj":
            self.mark_negation(link, subject_tree)
        bypassed = trees.names(tree)[-1]
        if bypassed != process:
            problems.append(f'"{process}" is the conditioned process, but "{bypassed}" is bypassed')
        self.report_condition(problems, kind, subject.state, item)

    def condition_agent_fan(self, tree: Tree) -> None:
        problems = []
        agent = self.end_of(tree)
        subject = self.condition_subject(tree)
        if subject.name != agent.name:
            problems.append(f'"{agent.name}" handles, but the condition is on "{subject.name}"')
        else:
            agent.state = agent.state or subject.state
        links = [self.procedural("agent", process, agent, "condition") for process in trees.alternatives(tree)]
        self.fan(trees.fan_kind(tree), links, agent.name)
        self.report_condition(problems, "agent", fan=True)

    def condition_requires_fan(self, tree: Tree) -> None:
        subject = self.condition_subject(tree)
        links = []
        for process in trees.alternatives(tree):
            links.append(self.procedural("instrument", process, subject, "condition"))
        self.fan(trees.fan_kind(tree), links, subject.name)

    def condition_fan(self, tree: Tree) -> None:
        problems = []
        subject = self.condition_subject(tree)
        effect = trees.first(tree, "cond_effect")
        processes = trees.alternatives(tree)
        process = processes[0]
        if "consumed" not in trees.tokens(effect) and trees.names(effect):
            if trees.names(effect)[0] in processes:
                process = trees.names(effect)[0]
        kind, item = self.check_effect(problems, process, subject, effect)
        links = []
        for process in processes:
            link = self.conditioned(process, subject, effect)
            if link is not None:
                links.append(link)
        self.report_condition(problems, kind, subject.state, item, fan=True)
        self.fan(trees.fan_kind(tree), links, subject.name)

    # vlastnosti a stavy

    def properties(self, tree: Tree) -> None:
        """essence, affiliation a druh věci"""
        name = trees.names(tree)[0]
        node = self.thing(name)
        self.add(node, OPM.propertySentence, self.sentence)
        for child in trees.children(tree, "prop"):
            value = trees.tokens(child)[0].lower()
            if value in ("physical", "informatical"):
                self.add(node, OPM.essenceStated, value)
                self.stated[name]["essence"] = value
            elif value in ("systemic", "environmental"):
                self.add(node, OPM.affiliationStated, value)
                self.stated[name]["affiliation"] = value
        for child in trees.children(tree, "kind"):      # X is a ... process
            kind = trees.phrase(child).lower().split(" ")[0]
            if kind in ("object", "process"):
                self.thing(name, kind)
                self.add(node, OPM.declaredKind, kind)

    def states_sentence(self, tree: Tree) -> None:
        tree = trees.first(tree, "opc_state_mark") or tree
        owner = trees.first_or_none(trees.names(tree))
        if tree.data in ("state_enum", "state_enum_open"):
            for state in trees.all_states(tree):
                self.state(owner, state, declared=True)
            if tree.data == "state_enum_open":      # or other states
                self.add(self.thing(owner, "object"), OPM.statesSuppressed, True)
        elif tree.data == "single_state":
            self.state(owner, trees.all_states(tree)[0], declared=True)
        elif tree.data == "ax_combined_state":      # is initially a and finally b
            states = trees.all_states(tree)
            self.mark_state(owner, states[0], ["initial"], declared=True)
            self.mark_state(owner, states[-1], ["final"], declared=True)
        elif tree.data == "opc_stateful":
            self.thing(owner, "object")
        elif tree.data in ("state_mark", "states_mark", "opc_state_mark"):
            owner = owner or self.last_owner        # "State s is initial." objekt neříká
            if owner is None:
                self.defect("OPC-003", "no state sentence of an object stands before it, so the state has no object")
                return
            marks = []
            for node in tree.iter_subtrees():
                if node.data == "marks":
                    marks += trees.phrase(node).split()
            for state in trees.all_states(tree):
                self.mark_state(owner, state, marks or trees.tokens(tree))
        if owner:
            self.last_owner = owner

    def mark_state(self, owner: str, state: str, marks: list[str], declared: bool = False) -> None:
        """initial, final, default"""
        node = self.state(owner, state, declared)
        for mark in marks:
            if mark in STATE_MARKS:
                self.add(node, STATE_MARKS[mark], True)
                self.add(node, OPM.markSentence, self.sentence)

    def attribute(self, tree: Tree) -> None:
        """Hodnota nebo rozsah atributu"""
        attribute = trees.names(tree)[0]
        node = self.thing(attribute, "object")
        values = [trees.all_words(child) for child in trees.children(tree, "value")]
        if tree.data == "attribute_value":
            self.add(node, OPM.value, values[0])
            self.state(attribute, values[0])
            self.values.append((attribute, values[0], self.sentence))
        else:
            self.add(node, OPM.rangeMin, values[0])
            self.add(node, OPM.rangeMax, values[-1])

    # strukturní vazby

    def aggregation(self, tree: Tree) -> None:
        whole = trees.names(tree)[0]
        for part in self.ends(tree, "part_list"):
            link = self.structural("AggregationLink", whole, part.name)
            self.set_amount(link, part)
        if "other" in trees.tokens(trees.first(tree, "part_list")):     # and other parts
            self.add(self.thing(whole), OPM.incomplete, True)

    def exhibition(self, tree: Tree) -> None:
        exhibitor = trees.names(tree)[0]
        for number, features in enumerate(trees.children(tree, "feat_list"), start=1):
            for child in trees.children(features, "obj"):
                own_name = self.end(child).name.removesuffix(f" of {exhibitor}")
                link = self.structural("ExhibitionLink", exhibitor, f"{own_name} of {exhibitor}")
                self.add(link, OPM.featureList, number)
            if "other" in trees.tokens(features) or trees.first(features, "partial_feature"):
                self.add(self.thing(exhibitor), OPM.incomplete, True)

    def state_characterization(self, tree: Tree) -> None:
        """X exhibits value Attribute."""
        exhibitor, feature = trees.names(tree)[:2]
        attribute = f"{feature} of {exhibitor}"
        value = trees.states(tree)[0]
        link = self.link("ExhibitionLink", source=self.thing(exhibitor), target=self.thing(attribute, "object"))
        self.add(link, OPM.targetState, self.state(attribute, value))
        self.add(self.thing(attribute), OPM.value, value)

    def generalization(self, tree: Tree) -> None:
        listed = trees.names(tree)
        if tree.data == "gen_many":     # A and B are Cs
            general = self.singular(listed[-1])
            specials = trees.names(trees.first(tree, "proc_list"))
        elif tree.data == "gen_partial":        # A, B, and other specializations are Cs
            general = self.singular(listed[-1])
            specials = listed[:-1]
            self.add(self.thing(general), OPM.incomplete, True)
        elif tree.data == "ax_gen_xor":     # C can be either A or B
            general, *specials = listed
        elif tree.data == "ax_gen_xor_list":        # C can be one of A, B or C
            general = listed[0]
            specials = trees.alternatives(tree)
        else:
            general = listed[-1]
            specials = listed[:-1]
        for special in specials:
            self.structural("GeneralizationLink", general, special)

    def instantiation(self, tree: Tree) -> None:
        listed = trees.names(tree)
        instances = listed[:1]
        if len(listed) != 2:
            instances = trees.names(trees.first(tree, "proc_list"))
        for instance in instances:
            self.structural("ClassificationLink", listed[-1], instance)

    def tagged(self, tree: Tree) -> None:
        source, target = [self.end(child) for child in trees.children(tree, "obj")]
        link = self.structural("TaggedLink", source.name, target.name)
        self.add(link, OPM.tag, DEFAULT_TAG.get(tree.data) or trees.phrase(tree))
        if tree.data in RECIPROCAL:
            self.add(link, OPM.reciprocal, True)
        for end, state_prop, amount_prop in ((source, OPM.sourceState, OPM.sourceMultiplicity),
                                             (target, OPM.targetState, OPM.targetMultiplicity)):
            if end.state:
                self.add(link, state_prop, self.state(end.name, end.state))
            self.set_amount(link, end, amount_prop)

    # rozklad (in-zoom, unfold)

    def show(self, opd, names: list[str]) -> None:
        """Věci z rozkladu jsou v jeho OPD, i když tam o nich není žádná věta"""
        current = self.opd
        self.opd = opd
        for name in names:
            self.thing(name)
        self.opd = current

    def add_child_opd(self, parent: str, child: str, thing, kind: str):
        """Hrana stromu OPD"""
        parent_node = self.opd_node(parent)
        child_node = self.opd_node(child)
        self.add(child_node, OPM.parentOPD, parent_node)
        self.add(child_node, OPM.refines, thing)
        node = self.new("e", OPM.Refinement)
        self.add(node, OPM.sentence, self.sentence)
        self.add(node, OPM.parent, parent_node)
        self.add(node, OPM.child, child_node)
        self.add(node, OPM.refines, thing)
        self.add(node, OPM.kind, kind)
        return child_node

    def zoom(self, tree: Tree) -> None:
        tree = trees.first(tree, "opc_zoom") or tree
        process = trees.names(tree)[0]
        labels = opd_labels(tree)
        steps = [trees.names(step) for step in trees.children(trees.first(tree, "seq_list"))]
        interim = []
        if trees.first(tree, "obj_list"):       # as well as Object
            interim = [end.name for end in self.ends(tree, "obj_list")]

        node = self.new("z", OPM.InZoom)
        self.add(node, OPM.refines, self.thing(process))
        self.add(node, OPM.sentence, self.sentence)
        child = self.opd
        if len(labels) == 2:
            child = self.add_child_opd(*labels, self.thing(process), "in-zooming")
        elif child is not None:
            self.add(child, OPM.refines, self.thing(process))
        if child is not None:
            self.add(node, OPM.childOPD, child)
        zoom = model.Zoom(process, steps, interim, node)
        self.show(child, zoom.subprocesses() + interim)
        self.zooms.append(zoom)

    def unfold(self, tree: Tree) -> None:
        name = trees.names(tree)[0]
        labels = opd_labels(tree)
        node = self.new("u", OPM.Unfold)
        self.add(node, OPM.refines, self.thing(name))
        self.add(node, OPM.sentence, self.sentence)
        child = self.opd
        if len(labels) == 2:
            child = self.add_child_opd(*labels, self.thing(name), "unfolding")
        refinees = []
        for listed in trees.children(tree, "proc_list"):
            refinees += trees.names(listed)
        self.show(child, refinees)
        for refinee in refinees:
            self.add(node, OPM.refinee, self.things[refinee])
            self.add(self.things[name], OPM.refinee, self.things[refinee])

    def refinement(self, tree: Tree) -> None:
        """SD is refined by in-zooming Process in SD1."""
        current = self.opd
        self.opd = None     # věta neříká že process v tomhle OPD je
        thing = self.thing(trees.names(tree)[0])
        self.opd = current
        kind = "unfolding" if "unfolding" in trees.tokens(tree) else "in-zooming"
        self.add_child_opd(*opd_labels(tree)[:2], thing, kind)

    def folding(self, tree: Tree) -> None:
        """Process is folding of SD1. (rozklad sám popisuje odstavec SD1)"""
        self.thing(trees.names(tree)[0])


# celý dokument

def survey(builder: Builder, document: parser.Document) -> None:
    """Stavy a jména z celého textu, než se začnou číst věty"""
    for sentence in document.sentences:
        if not sentence.ok:
            continue
        tree = parser.root(sentence.tree)
        if tree.data in parser.DECLARING and trees.names(tree):
            builder.declared[trees.names(tree)[0]].update(trees.all_states(tree))

        at_start = set()        # objekt, kterým věta začíná
        for node in tree.iter_subtrees_topdown():
            if node.data == "obj" and trees.start_of(node) == trees.start_of(tree):
                at_start.update(id(child) for child in trees.children(node))
            if trees.is_name(node):
                builder.names.add(trees.name(node))
                if id(node) not in at_start:
                    builder.named_elsewhere.add(trees.name(node))


def add_heading(builder: Builder, label: str, title: str | None, line: int) -> None:
    """Nadpis odstavce OPD"""
    node = M[f"p{line}"]
    builder.add(node, RDF.type, OPM.Paragraph)
    builder.add(node, OPM.heads, builder.opd_node(label))
    builder.add(node, OPM.line, line)
    builder.add(node, OPM.column, 1)
    builder.add(node, OPM.text, f"{label}: {title}" if title else label)


def convert(document: parser.Document, humans: set | None = None, primary_essence: str | None = None) -> Graph:
    """Graf RDF celého modelu"""
    if humans is not None:
        humans = {name.strip().lower() for name in humans}
    builder = Builder(humans, primary_essence)
    survey(builder, document)
    for label, title, line in document.paragraphs:
        add_heading(builder, label, title, line)
    for sentence in document.sentences:
        if sentence.ok:
            try:
                builder.read(sentence)
            except Exception as error:      # vada validátoru se nahlásí kontrola běží dál
                builder.add(builder.sentence, OPM.unconverted, f"{type(error).__name__}: {error}")
    model.complete(builder)
    return builder.graph


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    arguments = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    arguments.add_argument("model")
    arguments.add_argument("--turtle")
    arguments.add_argument("--humans")
    args = arguments.parse_args()

    document = parser.read(Path(args.model).read_text(encoding="utf-8"))
    humans = set(args.humans.split(",")) if args.humans is not None else None
    graph = convert(document, humans)
    if args.turtle:
        graph.serialize(destination=args.turtle, format="turtle")
    unreadable = sum(not sentence.ok for sentence in document.sentences)
    things = len(set(graph.subjects(RDF.type, OPM.Thing)))
    links = len(set(graph.subjects(RDF.type, OPM.Link)))
    print(f"sentences {len(document.sentences)}, unreadable {unreadable}, triples {len(graph)}, things {things}, "
          f"links {links}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
