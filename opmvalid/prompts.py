"""Zadání pro AI: návod ke každému volání, příklady a schéma JSON odpovědi

1. věta -> zápis podle šablon (instructions, SPEC_ANSWER)
2. věta mimo šablony -> tvar SHACL (shape_instructions, SHAPE_ANSWER)
3. věta -> testovací modely (test_instructions, TESTS_ANSWER)

Texty jsou anglicky, měření kvality platí pro ně (změna = nové odpovědi i nové měření)
"""

from __future__ import annotations
import json
from rdflib import OWL, RDF, RDFS, Graph
from . import config
from .sablony import SPEC_TEXT

# schéma odpovědi

STRING = {"type": "string"}
STRINGS = {"type": "array", "items": STRING}


def json_object(**properties) -> dict:
    """Objekt JSON, kde jsou všechna pole povinná a jiná být nesmí"""
    return {"type": "object", "additionalProperties": False, "required": list(properties), "properties": properties}


SPEC_ANSWER = json_object(
    status={"type": "string", "enum": ["ok", "ambiguous", "unsupported", "outside"]},
    candidates={"type": "array", "maxItems": 3, "items": json_object(spec=STRING, assumptions=STRINGS)},
    note=STRING,
)
SHAPE_ANSWER = json_object(
    status={"type": "string", "enum": ["ok", "unsupported"]},
    shape={"type": ["string", "null"]},
    needs_paragraphs={"type": "boolean"},
    assumptions=STRINGS,
    note=STRING,
)
TESTS_ANSWER = json_object(
    tests={"type": "array", "minItems": 2, "maxItems": 4, "items": json_object(
        kind={"type": "string", "enum": ["ok", "fail"]},
        opl=STRING,
        findings={"type": "integer"},
    )},
)

# 1. zápis podle šablon

EXAMPLES = [
    ("Every process must yield something.",
     {"for": {"kind": "process"}, "must": {"link": "result", "min": 1}}),
    ("The model must contain a process named Returning.",
     {"for": {"kind": "model"}, "must": {"exists": {"kind": "process", "name": "Returning"}}}),
    ("There must be no instrument link.",
     {"for": {"kind": "link", "link": "instrument"}, "must_not": "exist"}),
    ("Only Lending may change Book.",
     {"for": {"kind": "object", "name": "Book"},
      "must": {"link": "effect", "only": {"kind": "process", "name": "Lending"}}}),
    ("A process that consumes Request must yield something.",
     {"for": {"kind": "process", "has": {"link": "consumption", "with": {"name": "Request"}}},
      "must": {"link": "result", "min": 1}}),
    ("Every stateful object has an initial state.",
     {"for": {"kind": "object", "has": {"states_min": 1}}, "must": {"state_marked": "initial"}}),
    ("Every Order exhibits Owner.",
     {"for": {"kind": "thing", "name": "Order"}, "must": {"exhibits": ["Owner"]}}),
    ("Checking must come before Recording.",
     {"for": {"kind": "process", "name": "Checking"}, "must": {"before": {"name": "Recording"}}}),
    ("SD shows at most seven things.",
     {"for": {"kind": "opd", "name": "SD"}, "must": {"shows": {"kind": "thing"}, "max": 7}}),
    ("A subprocess must not require a tool that a later subprocess makes.",
     {"for": {"kind": "process"}, "must": {"no_use_before_yield": "instrument"}}),
    ("The last subprocess of every in-zoom must yield something.",
     {"for": {"kind": "process", "position": "last"}, "must": {"link": "result", "min": 1}}),
    ("Only Approving may put an Order into the state approved.",
     {"for": {"kind": "state", "name": "approved", "of": {"name": "Order"}},
      "must": {"entered_only": {"name": "Approving"}}}),
    ("Every process must yield at least as many objects as it consumes.",
     {"for": {"kind": "process"}, "must": {"link": "result", "at_least_as_many_as": "consumption"}}),
    ("The name of every kind of Order must end with Order.",
     {"for": {"kind": "thing", "is_a": "Order"}, "must": {"name_ends_with_name_of": "general"}}),
    ("Object names must not differ only in letter case.",
     {"for": {"kind": "object"}, "must": {"no_similar_name": "case"}}),
    ("Invocations must not form loops between processes.",
     {"for": {"kind": "process"}, "must": {"no_cycle": "invocation"}}),
    ("Every process must be shown in SD.",
     {"for": {"kind": "process"}, "must": {"shown_in": "SD"}}),
]


def instructions() -> str:
    examples = "\n".join(f"  {sentence}\n  -> {json.dumps(spec)}" for sentence, spec in EXAMPLES)
    return f"""You translate one English rule about OPM models (ISO 19450, written as OPL text) into a spec, a small
JSON object that a program turns into SHACL. Only the forms described below exist; do not invent fields or values.

{SPEC_TEXT}

Examples (sentence -> spec):
{examples}

Answer in the JSON envelope:
- status "ok": one candidate that means what the sentence says. When a form says the core of the sentence and
  differs only in a detail the sentence does not decide (an edge case such as parallel subprocesses, a final "es"
  besides "s", cycles of more than two processes, a result in a state besides a change to it), use that form and
  write the difference as an assumption: the author reads the reading of the spec and confirms it.
- status "ambiguous": the sentence can mean different rules (e.g. which kind of link, whether subprocesses count,
  "at least" or "exactly"); give 2 or 3 candidates, each with the assumptions that make it different. Look for
  it in particular where the forms make you choose and the sentence does not: a verb such as use, involve or need
  that names no kind of link (give the broadest reading, every procedural link, and the narrower ones by the
  families of OPM links: transforming = consumption, effect, result; enabling = agent, instrument; or one kind);
  a diagram or an OPD without a label (the SD only, every OPD, or the whole model); a part of the model (a thing in
  an OPD, a link written in it, or the thing anywhere).
- status "unsupported": a rule that the static OPL text cannot show (behaviour at run time, durations of real
  executions, data outside the model, the drawing of the OPD); no candidates; say why in note.
- status "outside": a rule the OPL text can show, but no form of the spec can express it (for example the number
  of subprocesses of an in-zoom, the agents of a process against the agents of its subprocesses, a relation
  between two things that the selectors cannot state); no candidates; say in note what the forms cannot express.
  Use it only when no form says the core of the sentence, not for a hard sentence or a small difference (that is
  an assumption of status ok): comparisons of two numbers, relations between names, transitions of states, the
  flow of objects in an in-zoom and cycles of invocations have forms.
- spec: the JSON object as text (for, must or must_not). Use the names of things exactly as the sentence writes
  them (capitalised words are names). Use the kind thing for things that may appear only in structural sentences
  (exhibits, consists of, is a), as these have no kind object or process.
- assumptions: short English sentences: what you decided that the sentence does not say.
- note: one short sentence for the author (empty when there is nothing to say).
"""


# 2. tvar SHACL

# (věta, potřebuje odstavce OPD, tvar)
SHAPE_EXAMPLES = [
    ("Every in-zoomed process must have at least three subprocesses.", False,
     '''dom:RULE a sh:NodeShape ; opm:rule "RULE" ;
    sh:targetClass opm:Process ;
    sh:sparql [ sh:prefixes opms:prefixes ; sh:select """
        SELECT $this WHERE {
            ?sub opm:subprocessOf $this .
        }
        GROUP BY $this
        HAVING (COUNT(DISTINCT ?sub) < 3)""" ] ;
    sh:severity sh:Violation ; sh:message "an in-zoom has fewer than three subprocesses" .'''),
    ("The name of every subprocess must start with the first word of the process it refines.", False,
     '''dom:RULE a sh:NodeShape ; opm:rule "RULE" ;
    sh:targetClass opm:Process ;
    sh:sparql [ sh:prefixes opms:prefixes ; sh:select """
        SELECT $this ?value WHERE {
            $this opm:subprocessOf ?parent ; opm:name ?name .
            ?parent opm:name ?value .
            FILTER (!STRSTARTS(?name, CONCAT(STRBEFORE(CONCAT(?value, " "), " "), " ")))
        }""" ] ;
    sh:severity sh:Violation ; sh:message "a subprocess name does not start with the first word of its parent" .'''),
    ("Every agent of an in-zoomed process must be shown in the OPD of its in-zoom.", True,
     '''dom:RULE a sh:NodeShape ; opm:rule "RULE" ;
    sh:targetClass opm:Process ;
    sh:sparql [ sh:prefixes opms:prefixes ; sh:select """
        SELECT $this ?value WHERE {
            ?edge a opm:Refinement ; opm:kind "in-zooming" ; opm:refines $this ; opm:child ?opd .
            ?value opm:agentOf $this .
            FILTER NOT EXISTS { ?value opm:shownIn ?opd }
        }""" ] ;
    sh:severity sh:Violation ; sh:message "an agent of an in-zoomed process is not shown in its in-zoom OPD" .'''),
]


def shape_instructions() -> str:
    examples = "\n\n".join(f"Rule: {sentence}\nneeds_paragraphs: {str(paragraphs).lower()}\n{shape}"
                           for sentence, paragraphs, shape in SHAPE_EXAMPLES)
    return f"""You write one SHACL shape (Turtle) that checks one English rule about OPM models (ISO 19450, written as
OPL text) on the RDF of a model described below. The rule cannot be written in the simpler forms of the program;
it can be checked over the OPL text.

The shape:
- one node dom:RULE a sh:NodeShape with opm:rule "RULE"; the focus by sh:targetClass (the class of the things the
  rule is about; opm:Model for a rule about the whole model); one result per thing that breaks the rule;
- the prefixes sh:, opm:, opms:, rdf:, rdfs:, xsd:, owl:, dom: are declared (write no @prefix lines);
- SHACL Core, or SHACL-SPARQL: sh:sparql [ sh:prefixes opms:prefixes ; sh:select \"\"\" SELECT $this ... \"\"\" ]
  (opms:prefixes declares opm:, xsd:, rdf:); only SELECT, selecting $this (and ?value for the thing that breaks
  it, when useful); no VALUES, MINUS, SERVICE; no nested SELECT (subquery); no NOT EXISTS inside another NOT
  EXISTS; GROUP BY $this with HAVING for counts;
- only the classes and properties of the ontology below.

The RDF of a model:
- Every thing named in the text is an opm:Thing with opm:name, exactly as written. It is also opm:Object or
  opm:Process when a procedural sentence, a state or a generic property sentence shows its kind; a thing known
  only from structural sentences (exhibits, consists of, is a) is only opm:Thing: use opm:Thing when such things
  must count.
- Procedural links are also direct properties from the object to the process: opm:consumedBy, opm:yieldedBy,
  opm:affectedBy, opm:agentOf, opm:instrumentOf, and opm:transformedBy / opm:enables for any transforming /
  enabling link. A change (P changes O from s1 to s2) is an opm:ChangeLink with opm:object, opm:process,
  opm:fromState, opm:toState, and also opm:affectedBy. Link nodes have opm:object, opm:process, opm:sentence and,
  with OPD paragraphs, opm:inOPD.
- States: opm:State with opm:stateOf (the object) and opm:name; marks opm:isInitial / opm:isFinal / opm:isDefault
  true.
- Structure: opm:hasPart (whole -> part), opm:hasFeature (exhibitor -> feature), opm:specializes (specialization
  -> general), opm:instanceOf (instance -> class). Nothing is inherited in the RDF: follow opm:specializes* when a
  general's parts, features or links must count.
- In-zooming: "P zooms into A and B, in that sequence." gives an opm:InZoom with opm:refines P; each subprocess has
  opm:subprocessOf P and opm:stepOrder (its position; parallel subprocesses have the same).
- OPDs exist only when the text has OPD paragraphs (lines "SD: ...", "SD1: ..."): opm:OPD with opm:label (SD,
  SD1, ...); a thing has opm:shownIn for each OPD whose sentences name it; the OPD tree is opm:parentOPD (child ->
  parent); "SD is refined by in-zooming P in SD1." gives an opm:Refinement with opm:parent, opm:child, opm:refines
  P and opm:kind "in-zooming" (or "unfolding"). A shape that uses OPDs needs the paragraphs: set needs_paragraphs
  true, so that a model without them is reported as not checked instead of passing silently.

Answer: status "ok" with the shape (Turtle text), needs_paragraphs and assumptions (short English sentences: what
you decided that the sentence does not say); status "unsupported" with shape null when SHACL cannot check the rule
over this RDF after all, and say why in note.

Examples:

{examples}

The ontology (classes and properties):
{ontology_summary()}
"""


def ontology_summary() -> str:
    """Třídy a vlastnosti z ontologie.ttl s komentáři"""
    ontology = Graph().parse(config.ONTOLOGY)
    lines = []
    for kind, title in ((OWL.Class, "classes"), (OWL.ObjectProperty, "object properties"),
                        (OWL.DatatypeProperty, "datatype properties")):
        lines.append(f"{title}:")
        for term in sorted(ontology.subjects(RDF.type, kind), key=str):
            line = f"  opm:{local_name(term)}"
            parent = ontology.value(term, RDFS.subClassOf)
            if parent:
                line += f" (subclass of opm:{local_name(parent)})"
            comment = ontology.value(term, RDFS.comment)
            if comment:
                line += f": {' '.join(comment.split())}"
            lines.append(line)
    return "\n".join(lines)


def local_name(term) -> str:
    return str(term).split("#")[1]


# 3. testovací modely

def test_instructions() -> str:
    return """You write small OPL models (ISO 19450 Object-Process Language, one sentence per line) to test one
English rule about OPM models. The rule may name a term of its rule set: a named selector given before the rule
(e.g. staff: {"kind": "object", "name": ["Nurse", "Doctor"]}); a thing of the term is a thing the selector picks
(here an object named Nurse or Doctor). Each model must be valid by ISO 19450 on its own:
- every process has an input (consumes, affects, changes, requires, or an agent "X handles P") and an output
  (yields, affects, changes);
- names are capitalised words; a process name ends in -ing (Admitting, not Admission) and has at most four words;
  states are lower case and declared ("Book can be available or lent.");
- OPL does not state defaults: never write "X is systemic." or "X is informatical."; write "X is physical." or
  "X is environmental." only for a thing the rule is about, and keep more things without a stated essence than
  things stated physical (the essence of most things is the default, which is not stated).
Useful forms:
  P consumes O.   P yields O.   P affects O.   P requires O.   A handles P.   P changes O from s1 to s2.
  O can be s1 or s2.   State s1 of O is initial.   W consists of A and B.   E exhibits A, as well as Op.
  S is a G.   I is an instance of C.   P invokes Q.   X is physical.   Q is environmental.
Begin every model with the two lines "OPL specification of Name" and "SD: Name" (the system diagram, an OPD
paragraph). The SD has exactly one systemic process, the system function with its input and output, also when the
rule is about structure or states; any further process in the SD is environmental ("Q is environmental."), or the
processes are subprocesses of an in-zoom of the system function. Only when the rule is about refinement, a lower
OPD or the order of subprocesses, add a paragraph for it after the SD sentences:
  SD1: P in-zoomed
  SD is refined by in-zooming P in SD1.
  P zooms into A and B, in that sequence.
The two levels must agree: every object linked to P in the SD is linked in SD1 to a subprocess (an agent or an
instrument may stay on P itself), and the link in the SD is the strongest of its links to the subprocesses: an
object that the subprocesses consume is consumed in the SD, one they yield is yielded, one that one subprocess
yields and a later one consumes or affects is not in the SD at all or is affected there. For example:
  SD: Name
  P consumes A.
  P yields C.
  SD1: P in-zoomed
  SD is refined by in-zooming P in SD1.
  P zooms into Q and R, in that sequence.
  Q consumes A.
  Q yields B.
  R consumes B.
  R yields C.
Parallel subprocesses: "P zooms into parallel Q and R." or "P zooms into Q, parallel R and S, and T, in that
sequence."; a process that invokes itself: "P invokes itself." (not "P invokes P.").
Give 2 to 4 models: at least one that keeps the rule (kind ok, findings 0) and at least one that breaks it (kind
fail, findings = how many times the rule is broken: once per thing, link or state that breaks it). Keep each model
short (2 to 8 sentences besides the paragraph lines) and change only what the rule is about between a passing and a
failing model."""
