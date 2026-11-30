"""A domain rule from an English sentence (optional; OpenAI Responses API, standard library only).

Step 1: the AI chooses a template (spec) and the program writes the SHACL shape; a spec that does not compile gets
one repair call. Step 2, only when asked: for a sentence no template expresses, the AI writes the shape. Test models
come from a separate call that sees the sentence only. MODELS: the model and effort of each call; the key
OPENAI_API_KEY (environment or .env); answers are kept in .ai_cache/.
"""
from __future__ import annotations

import hashlib
import json
import os
import threading
import time
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from pathlib import Path

from . import config, sablony

API_URL = "https://api.openai.com/v1/responses"
MODELS = {                       # the model and the reasoning effort of each call (measured: testy/mereni_nl.py)
    "spec": ("gpt-6.2-sol", "low"),         # step 1: a sentence -> a spec of the templates (or outside them)
    "shape": ("gpt-6.2-sol", "medium"),     # step 2: a sentence outside the templates -> a SHACL shape
    "tests": ("gpt-6.2-sol", "medium"),     # a sentence -> test models
}
PRICES = {                       # USD per million tokens: input, cached input, output (OpenAI, November 2026)
    "gpt-6.2-sol": {"input": 2.00, "cached": 0.10, "output": 10.00},
}
EFFORTS = {"gpt-6.2-sol": ("low", "medium", "high")}
ROOT = config.HERE.parent
CACHE = Path(os.environ.get("OPM_AI_CACHE") or ROOT / ".ai_cache")     # the kept answers (OPM_AI_CACHE: another)
TIMEOUT = 300


class AIError(Exception):
    """The AI could not be asked or gave no usable answer; the message says why."""


# ---------------------------------------------------------------- the instructions (stable: cached by the API)

EXAMPLES = [
    ("Every process must yield something.", {"for": {"kind": "process"}, "must": {"link": "result", "min": 1}}),
    ("The model must contain a process named Returning.",
     {"for": {"kind": "model"}, "must": {"exists": {"kind": "process", "name": "Returning"}}}),
    ("There must be no instrument link.", {"for": {"kind": "link", "link": "instrument"}, "must_not": "exist"}),
    ("Only Lending may change Book.",
     {"for": {"kind": "object", "name": "Book"}, "must": {"link": "effect", "only": {"kind": "process",
                                                                                      "name": "Lending"}}}),
    ("A process that consumes Request must yield something.",
     {"for": {"kind": "process", "has": {"link": "consumption", "with": {"name": "Request"}}},
      "must": {"link": "result", "min": 1}}),
    ("Every stateful object has an initial state.",
     {"for": {"kind": "object", "has": {"states_min": 1}}, "must": {"state_marked": "initial"}}),
    ("Every Order exhibits Owner.", {"for": {"kind": "thing", "name": "Order"}, "must": {"exhibits": ["Owner"]}}),
    ("Checking must come before Recording.",
     {"for": {"kind": "process", "name": "Checking"}, "must": {"before": {"name": "Recording"}}}),
    ("SD shows at most seven things.", {"for": {"kind": "opd", "name": "SD"}, "must": {"shows": {"kind": "thing"},
                                                                                         "max": 7}}),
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
    ("Invocations must not form loops between processes.", {"for": {"kind": "process"},
                                                            "must": {"no_cycle": "invocation"}}),
    ("Every process must be shown in SD.", {"for": {"kind": "process"}, "must": {"shown_in": "SD"}}),
]

ENVELOPE = {
    "type": "object", "additionalProperties": False, "required": ["status", "candidates", "note"],
    "properties": {
        "status": {"type": "string", "enum": ["ok", "ambiguous", "unsupported", "outside"]},
        "candidates": {"type": "array", "maxItems": 3, "items": {
            "type": "object", "additionalProperties": False, "required": ["spec", "assumptions"],
            "properties": {"spec": {"type": "string"}, "assumptions": {"type": "array", "items": {"type": "string"}}}}},
        "note": {"type": "string"}}}

SHAPE = {
    "type": "object", "additionalProperties": False,
    "required": ["status", "shape", "needs_paragraphs", "assumptions", "note"],
    "properties": {
        "status": {"type": "string", "enum": ["ok", "unsupported"]},
        "shape": {"type": ["string", "null"]},
        "needs_paragraphs": {"type": "boolean"},
        "assumptions": {"type": "array", "items": {"type": "string"}},
        "note": {"type": "string"}}}

TESTS = {
    "type": "object", "additionalProperties": False, "required": ["tests"],
    "properties": {"tests": {"type": "array", "minItems": 2, "maxItems": 4, "items": {
        "type": "object", "additionalProperties": False, "required": ["kind", "opl", "findings"],
        "properties": {"kind": {"type": "string", "enum": ["ok", "fail"]}, "opl": {"type": "string"},
                       "findings": {"type": "integer"}}}}}}


def ontology_summary() -> str:
    """The classes and properties of opmvalid/ontologie.ttl with their comments, for a shape (step 2)."""
    from rdflib import RDF, RDFS, Graph, OWL
    onto = Graph().parse(config.ONTOLOGY)
    out = []
    for kind, label in ((OWL.Class, "classes"), (OWL.ObjectProperty, "object properties"),
                        (OWL.DatatypeProperty, "datatype properties")):
        out.append(f"{label}:")
        for s in sorted(onto.subjects(RDF.type, kind), key=str):
            comment = onto.value(s, RDFS.comment)
            sup = onto.value(s, RDFS.subClassOf)
            out.append(f"  opm:{str(s).split('#')[1]}" + (f" (subclass of opm:{str(sup).split('#')[1]})" if sup else "")
                       + (f": {' '.join(str(comment).split())}" if comment else ""))
    return "\n".join(out)


def instructions() -> str:
    examples = "\n".join(f"  {s}\n  -> {json.dumps(spec)}" for s, spec in EXAMPLES)
    return f"""You translate one English rule about OPM models (ISO 19450, written as OPL text) into a spec, a small
JSON object that a program turns into SHACL. Only the forms described below exist; do not invent fields or values.

{sablony.__doc__}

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
    examples = "\n\n".join(f"Rule: {s}\nneeds_paragraphs: {str(n).lower()}\n{shape}" for s, n, shape in SHAPE_EXAMPLES)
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


# ---------------------------------------------------------------- the call

def api_key() -> str:
    """OPENAI_API_KEY from the environment or from .env in the project folder (never printed)."""
    key = os.environ.get("OPENAI_API_KEY", "").strip()
    env = ROOT / ".env"
    if not key and env.exists():
        for line in env.read_text(encoding="utf-8-sig").splitlines():
            name, _, value = line.strip().partition("=")
            if name.strip() == "OPENAI_API_KEY":
                key = value.strip().strip('"').strip("'")
    if not key:
        raise AIError("no API key: set OPENAI_API_KEY in the environment or in the file .env of the project")
    return key


def cost(model: str, usage: dict) -> float:
    """USD of one answer by the usage the API reports."""
    price = PRICES.get(model, PRICES["gpt-6.2-sol"])
    cached = (usage.get("input_tokens_details") or {}).get("cached_tokens", 0)
    return ((usage.get("input_tokens", 0) - cached) * price["input"] + cached * price["cached"]
            + usage.get("output_tokens", 0) * price["output"]) / 1e6


@dataclass
class Usage:
    input: int = 0
    cached: int = 0
    output: int = 0
    calls: int = 0
    cached_answers: int = 0
    usd: float = 0.0             # priced per model

    def add(self, usage: dict, model: str) -> None:
        self.calls += 1
        self.input += usage.get("input_tokens", 0)
        self.cached += (usage.get("input_tokens_details") or {}).get("cached_tokens", 0)
        self.output += usage.get("output_tokens", 0)
        self.usd += cost(model, usage)


USAGE = Usage()     # everything asked in this process
_COUNT = threading.Lock()    # USAGE and TRACE, when calls run at the same time (step 1 and the tests)
TRACE: list | None = None    # a list: each answer is recorded (name, model, kept, usage), e.g. for a measurement


def post(body: dict) -> dict:
    """One request to the Responses API; network errors and 429 / 5xx are retried twice."""
    data = json.dumps(body).encode("utf-8")
    for attempt in range(3):
        request = urllib.request.Request(API_URL, data=data, method="POST", headers={
            "Authorization": f"Bearer {api_key()}", "Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(request, timeout=TIMEOUT) as response:
                return json.loads(response.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            text = e.read().decode("utf-8", "replace")
            if e.code in (429, 500, 502, 503, 504) and attempt < 2:
                time.sleep(5 * (attempt + 1))
                continue
            try:
                text = json.loads(text)["error"]["message"]
            except (ValueError, KeyError, TypeError):
                pass
            raise AIError(f"the API answered {e.code}: {' '.join(str(text).split())[:300]}") from None
        except (urllib.error.URLError, TimeoutError, OSError) as e:
            if attempt < 2:
                time.sleep(5 * (attempt + 1))
                continue
            raise AIError(f"the API could not be reached ({e})") from None
    raise AIError("the API could not be reached")


def ask(system: str, question: str, schema: dict, name: str, cache: bool = True, run: int = 0,
        use: str = "spec") -> dict:
    """The answer of the model of MODELS[use] as the JSON object of the schema; kept in .ai_cache/ by model, effort
    and texts. run > 0: another answer to the same question (kept apart, e.g. to see whether the model answers the
    same)."""
    model, effort = MODELS[use]
    # the instructions as a developer message at the start of the input: from GPT-6.2 on, top-level "instructions"
    # come after the input and are never read from the prompt cache (billed at the full input price)
    body = {"model": model, "reasoning": {"effort": effort},
            "input": [{"role": "developer", "content": system}, {"role": "user", "content": question}],
            "text": {"format": {"type": "json_schema", "name": name, "strict": True, "schema": schema}}}
    key = hashlib.sha256((json.dumps(body, sort_keys=True) + (f"#run {run}" if run else "")).encode("utf-8"))
    path = CACHE / f"{key.hexdigest()[:32]}.json"
    if cache and path.exists():
        kept = json.loads(path.read_text(encoding="utf-8"))
        with _COUNT:
            USAGE.cached_answers += 1
            if TRACE is not None:
                TRACE.append({"name": name, "model": model, "effort": effort, "kept": True,
                              "usage": kept.get("usage") or {}})
        return kept["answer"]
    response = post(body)
    with _COUNT:
        USAGE.add(response.get("usage") or {}, model)
        if TRACE is not None:
            TRACE.append({"name": name, "model": model, "effort": effort, "kept": False,
                          "usage": response.get("usage") or {}})
    if response.get("status") == "incomplete":
        reason = (response.get("incomplete_details") or {}).get("reason", "unknown")
        raise AIError(f"the answer is incomplete ({reason})")
    texts, refusal = [], None
    for item in response.get("output", []):
        for part in item.get("content") or []:
            if part.get("type") == "refusal":
                refusal = part.get("refusal")
            elif part.get("type") == "output_text":
                texts.append(part.get("text", ""))
    if refusal:
        raise AIError(f"the model refused: {refusal}")
    try:
        answer = json.loads("".join(texts))
    except ValueError:
        raise AIError("the answer is not JSON") from None
    CACHE.mkdir(exist_ok=True)
    path.write_text(json.dumps({"model": model, "effort": effort, "question": question, "answer": answer,
                                "usage": response.get("usage")}, ensure_ascii=False, indent=1), encoding="utf-8")
    return answer


# ---------------------------------------------------------------- proposals

@dataclass
class Candidate:
    spec: dict | None
    assumptions: list
    made: object = None          # sablony.Compiled when the spec compiles
    problems: list = field(default_factory=list)


@dataclass
class Proposal:
    sentence: str
    status: str
    candidates: list
    note: str
    repaired: bool = False
    answers: list = field(default_factory=list)     # the answers of the AI as given (the first, then the repaired)


def question_for(sentence: str, terms: dict) -> str:
    named = "\n".join(f"  {n}: {json.dumps(sel)}" for n, sel in sorted(terms.items())) or "  (none)"
    return f"Terms of the rule set (selectors with a name, usable as term):\n{named}\n\nRule: {sentence.strip()}"


def compile_candidates(answer: dict, terms: dict) -> list:
    out = []
    for c in answer.get("candidates", []):
        try:
            spec = json.loads(c.get("spec") or "")
        except ValueError:
            out.append(Candidate(None, c.get("assumptions", []), None, ["the spec is not JSON"]))
            continue
        try:
            made = sablony.compile_spec(spec, "RULE-1", terms)
            out.append(Candidate(spec, c.get("assumptions", []), made))
        except sablony.SpecError as e:
            out.append(Candidate(spec, c.get("assumptions", []), None, e.problems))
    return out


def propose(sentence: str, terms: dict | None = None, cache: bool = True, run: int = 0) -> Proposal:
    """Step 1: the AI's spec (or specs) for the sentence, each compiled; one repair call when a spec does not
    compile. Status outside: no spec can express it (step 2, propose_shape, when the author asks)."""
    terms = terms or {}
    system, question = instructions(), question_for(sentence, terms)
    answer = ask(system, question, ENVELOPE, "domain_rule", cache, run)
    answers = [answer]
    candidates, repaired = compile_candidates(answer, terms), False
    broken = [c for c in candidates if c.problems]
    if broken and answer.get("status") not in ("unsupported", "outside"):
        report = "\n".join(f"- {json.dumps(c.spec) if c.spec else '(not JSON)'}: {'; '.join(c.problems)}"
                           for c in broken)
        retry = (f"{question}\n\nYour previous answer:\n{json.dumps(answer)}\n\nThe program could not compile these "
                 f"specs:\n{report}\nAnswer again with specs that use only the described forms.")
        answer = ask(system, retry, ENVELOPE, "domain_rule", cache, run)
        answers.append(answer)
        candidates, repaired = compile_candidates(answer, terms), True
    return Proposal(sentence.strip(), answer.get("status", "unsupported"), candidates, answer.get("note", ""),
                    repaired, answers)


def proposal_of(sentence: str, answers: list, terms: dict | None = None) -> Proposal:
    """The proposal made again from kept answers (as propose made it), without asking."""
    last = answers[-1]
    return Proposal(sentence.strip(), last.get("status", "unsupported"), compile_candidates(last, terms or {}),
                    last.get("note", ""), len(answers) > 1, answers)


@dataclass
class ShapeProposal:
    sentence: str
    status: str                  # ok / unsupported
    shape: str | None
    needs_paragraphs: bool
    assumptions: list
    note: str
    problems: list = field(default_factory=list)    # of the checks of a rule set, after the repair call
    repaired: bool = False
    answers: list = field(default_factory=list)


def shape_problems(shape: str | None, sentence: str, terms: dict) -> list:
    """The problems a rule set finds in the shape (structure, valid SHACL, SELECT only, terms, a trial run)."""
    from . import domena
    if not shape:
        return ["no shape"]
    probe = [{"ok": "Making consumes Input.\nMaking yields Output.\n"},
             {"fail": "Making consumes Input.\nMaking yields Output.\n", "findings": 1}]
    rule, problems = domena.read_rule({"id": "X-1", "text": sentence, "shape": shape.replace(
        "dom:RULE", "dom:X-1").replace('"RULE"', '"X-1"'), "message": "x", "tests": probe}, 1, "X", "x", set(), terms)
    return [] if rule is not None else [p.split(": ", 1)[-1] for p in problems]


def shape_of(sentence: str, answers: list, terms: dict | None = None) -> ShapeProposal:
    """The proposal of step 2 made again from kept answers, without asking."""
    last = answers[-1]
    shape = last.get("shape") if last.get("status") == "ok" else None
    return ShapeProposal(sentence.strip(), last.get("status", "unsupported"), shape,
                         bool(last.get("needs_paragraphs")), last.get("assumptions", []), last.get("note", ""),
                         shape_problems(shape, sentence, terms or {}) if shape else [], len(answers) > 1, answers)


def propose_shape(sentence: str, terms: dict | None = None, cache: bool = True, run: int = 0) -> ShapeProposal:
    """Step 2, for a sentence outside the templates: a SHACL shape by the AI (MODELS["shape"]); one repair call when
    the shape does not pass the checks of a rule set."""
    terms = terms or {}
    system, question = shape_instructions(), question_for(sentence, terms)
    answer = ask(system, question, SHAPE, "domain_shape", cache, run, "shape")
    answers = [answer]
    if answer.get("status") == "ok":
        problems = shape_problems(answer.get("shape"), sentence, terms)
        if problems:
            retry = (f"{question}\n\nYour previous answer:\n{json.dumps(answer)}\n\nThe program does not accept the "
                     f"shape:\n- " + "\n- ".join(problems) + "\nAnswer again with a shape that keeps the rules above.")
            answers.append(ask(system, retry, SHAPE, "domain_shape", cache, run, "shape"))
    return shape_of(sentence, answers, terms)


def test_problems(tests: list) -> list:
    """The reports of the norm (E, W) on the test models, with their hints: a test model must be valid by ISO 19450
    on its own, so that a report of the rule is the rule at work."""
    from . import validate                  # validate imports domena, which imports this module
    out = []
    for n, t in enumerate(tests, 1):
        report = validate.check(t.get("ok") or t.get("fail") or "")
        out += [f'model {n}, line {e["line"]}: {e["severity"]} {e["message"]} Fix: {e["hint"]}'
                for e in report["entries"] if e["severity"] in ("E", "W")]
    return out


def propose_tests(sentence: str, terms: dict | None = None, cache: bool = True) -> list:
    """Test models for the rule written from the sentence and the terms of the set (not from the spec): ok / fail
    with findings. One repair call when a model is not valid by the norm: the validator's reports go back (the
    rule itself is not used, the tests stay independent of it); the answer with fewer reports is kept."""
    system, question = test_instructions(), question_for(sentence, terms or {})
    answer = ask(system, question, TESTS, "rule_tests", cache, use="tests")
    tests = tests_of(answer)
    problems = test_problems(tests)
    if problems:
        retry = (f"{question}\n\nYour previous answer:\n{json.dumps(answer)}\n\nThese models are not valid by "
                 "ISO 19450 (the reports of the validator):\n- " + "\n- ".join(problems)
                 + "\nAnswer again: the same tests, each model valid.")
        again = tests_of(ask(system, retry, TESTS, "rule_tests", cache, use="tests"))
        if len(test_problems(again)) < len(problems):
            tests = again
    return tests


def tests_of(answer: dict) -> list:
    """The tests of an answer in the form of a rule set: {ok: <OPL>} or {fail: <OPL>, findings: n}."""
    out = []
    for t in answer.get("tests", []):
        opl = "\n".join(line.strip() for line in str(t.get("opl", "")).splitlines() if line.strip()) + "\n"
        out.append({"ok": opl} if t.get("kind") == "ok" else {"fail": opl, "findings": max(1, int(t["findings"]))})
    return out
