"""Templates of domain rules: a rule written as a spec becomes a SHACL shape, its reading (one unambiguous English
sentence written back from the spec, for the author to confirm) and its default message and hint. The meaning of
each template is fixed, so the same spec always gives the same shape.

  spec:
    for:  <selector>                       who the rule is about
    must: <constraint>      or      must_not: exist

Selector (all its fields hold together): kind (process, object, thing, link, model); name (a name or a list of
names); name_matches (a regular expression on the whole name); term (a selector named in the terms of the set);
essence (physical, informatical); affiliation (systemic, environmental); human (true, false; objects only);
is_a X (X or a specialization of X, over any number of levels); instance_of X (an instance of X or of a
specialization of X); part_of X, feature_of X (a part or a feature of X: of X itself, of a specialization or an
instance of X, or inherited by X from its general or class; not a part of a part); subprocess_of X (kind
process: a subprocess of the in-zoom of X, "X zooms into A and B"; not a part, not inherited); position (kind
process: first or last, a subprocess with no other subprocess of its in-zoom before / after it; all parallel
subprocesses of the first step are first); parallel (kind process: true = a subprocess that shares its step with
another subprocess of its in-zoom, false = a process that does not); feature (true = exhibited by a thing,
false = not, attribute / operation = exhibited by a thing in this role); in (an OPD label
such as SD, a
list of labels, or leaf = an OPD without a refinement; a thing shown in it, a link written in it; needs OPD
paragraphs); has, has_not (a condition: a link {link: K, with: <selector>, min: n} for a process or an object, or
a state condition {states: [names]}, {states_min: n}, {state_marked: initial | final | default} for an object or a
thing; not inside another condition); for kind link also link (its kind, below), object, process (selectors of its
ends; procedural links only), state (a state the link names: a state-specified link or the from / to state of a
change) and modifier (event, condition, none); for kind state (a declared state) also of (a selector of its object
or attribute) and initial, final, default (true or false: the state is marked so); for kind opd (an OPD paragraph;
needs OPD paragraphs) name (its label: SD, SD1, …), leaf (true: without a refinement) and refinement
(in-zooming, unfolding or any: an OPD made by refining a thing: the OPD of an in-zoom sentence, or the child OPD of
a refinement sentence "SD is refined by in-zooming / unfolding P in SD1").

Constraints (the focus is the thing or link the rule is about):
  {link: K, min: n, max: m}              number of different things linked to the focus by links of kind K
  {link: K, with: <selector>, min, max}  the same, counting only the things of the selector
  {link: K, only: <selector>}            every thing linked to the focus by links of kind K is of the selector
  {exists: <selector>, min, max}         (for kind model) number of different things of the selector
  {essence: …, affiliation: …}           property of the focus
  {human: true | false}                  the focus is (not) in the list of humans
  {name_matches: re}, {name_words_max: n}, {name_starts_with: [words]}   name of the focus (also of a state)
  {name_contains_name_of: R}, {name_starts_with_name_of: R}, {name_ends_with_name_of: R}   (process, object,
                                         thing) the name contains / starts / ends with the name of a related thing
                                         R: {link: K} (a thing linked to it by K; process, object), exhibitor (the
                                         thing that exhibits it), whole (the thing it is a part of), general (its
                                         general), zoomed (the in-zoomed process of a subprocess); letter case
                                         ignored; a feature's own name ("Price" of "Price of Order"); {link: K}: no
                                         linked thing = a report; exhibitor, whole, general, zoomed: only things
                                         that have one
  {no_similar_name: true | final_s | case | [final_s, case]}   (process, object, thing) no other thing of its
                                         kind has a name that differs only by a final s / es (true: or by letter
                                         case); reported at the singular / at the first name in alphabetical order
  {states: [names]}                      (object, thing) has at least these states (each missing one reported)
  {states_only: [names]}                 has no other states (each other one reported)
  {states_min: n, states_max: m}         number of its states
  {state_marked: initial | final | default}   one of its states is marked so
  {entered: true | <selector>}, {left: …}   (state) some process (of the selector) enters it: it is the to state of a
                                         change or a result is in it ("yields s O"; a result without a state enters
                                         the initial state); leaves it: the from state of a change or a consumption
                                         in it ("consumes s O"; a consumption without a state leaves any state)
  {entered_only: <selector>}, {left_only: …}   (state) every process that enters / leaves it is of the selector
  comparison of two numbers, with one of more_than, fewer_than, as_many_as, at_least_as_many_as,
  at_most_as_many_as (and no min, max, with, only):
    {link: K, more_than: K2}             (process, object) things linked by K links against things linked by K2
    {exists: <selector>, more_than: <selector>}   (model) things of the two selectors
    {shows: <selector>, more_than: <selector>}    (OPD) things of the two selectors shown in it
  {exhibits: [names]}, {attributes: [names]}, {operations: [names]}   has these features (any, attributes,
                                         operations; may be combined; each missing one reported)
  {exhibits_only: [names]}               has no other features (each other one reported)
  {consists_of: <selector>, min, max}    number of different parts of the selector (a multiplicity such as
                                         "4 Wheels" is not counted: it is one part)
  {consists_only: [names]}               has no other parts (each other one reported)
  {is_a: X}, {instance_of: X}            is X or a specialization of X; is an instance of X (or of a specialization)
  {before: <selector>}, {after: …}       (process) comes before / after every process of the selector of the same
                                         in-zoom (strictly: parallel ones break it; silent outside a common in-zoom)
  {first: true}, {last: true}            no other subprocess of its in-zoom comes before / after it or in parallel
  {no_use_before_yield: true | K | [K]}  (process) uses no object that a later or parallel subprocess of its in-zoom
                                         yields; use = consumption, instrument or agent link (true: all three; K:
                                         only these kinds), not a link with the condition modifier; an effect
                                         before a later yield is left to the norm (it reports it)
  {shows: <selector>, min, max}          (OPD) number of different things of the selector shown in it
  {refined: in-zoomed | unfolded | any}  (process, object, thing) is refined so
  {shown_in: [labels] | parent}          (process, object, thing) is shown in each of these OPDs (an OPD missing
                                         in the model is not checked) / in the parent OPD of every OPD it is shown
                                         in; needs OPD paragraphs
  {no_cycle: invocation}                 (process) is on no cycle of invocation links through other processes (of 2
                                         to 5 processes; a process that invokes itself, a loop, is not counted)
  must_not: exist                        no thing, link or state of the selector (reported at each one)
Kinds K of a link: consumption, result, effect, change (an effect with states), agent, instrument, and the groups
transforming (consumption, effect, result), enabling (agent, instrument) and procedural (every procedural link);
for kind link also invocation, exception, the structural kinds aggregation, exhibition, generalization,
classification, tagged, structural, and any.
Link counts also for change (a process changes objects; an object is changed by processes), invocation / invoked
(a process invokes / is invoked by processes) and exception / handles_exception (a process has a time exception
handled by a process / handles one of a process); these are counted in SPARQL.
Features and parts include those inherited from generals and classes (ISO 10.3.4.2). A condition (has, has_not)
can also be a structure condition: {exhibits | attributes | operations: [names]}, {consists_of: <selector>, min: n}.
Without min and max, min is 1.

Meaning: a link of a thing counts once even when it is written in several OPDs (the role properties of the RDF
are one per pair of things); a thing has the procedural links of its generals too (ISO 10.3.4.2), not those of its
class; a process does not satisfy a rule by a link of its subprocess or of the process it refines; a change link is
an effect link; things known only from structural sentences have no kind and are left out by kind process and kind
object (kind thing takes them). The states of a thing are its declared states and, for an attribute, the declared
values of the attribute of the same name of its exhibitor's generals and classes; the states of an object are not
inherited (ISO 10.3.4.2, as the rule OPM-9-036 of the norm).
"""
from __future__ import annotations

import re
from dataclasses import dataclass

KINDS = ("process", "object", "thing", "link", "model", "state", "opd")
MARKS = {"initial": "isInitial", "final": "isFinal", "default": "isDefault"}
STATE_RULES = ("states", "states_only", "states_min", "states_max", "state_marked")
STATE_CONDITIONS = ("states", "states_min", "state_marked")
FEATURE_KEYS = {"exhibits": None, "attributes": "attribute", "operations": "operation"}   # key -> feature role
STRUCTURE_RULES = ("exhibits", "attributes", "operations", "exhibits_only", "consists_of", "consists_only", "is_a",
                   "instance_of")
STRUCTURE_CONDITIONS = ("exhibits", "attributes", "operations", "consists_of")
ANCESTORS = "(opm:specializes|opm:instanceOf)*"      # SPARQL: the thing, its generals and classes (inheritance)
LINK_CLASS = {"consumption": "ConsumptionLink", "result": "ResultLink", "effect": "EffectLink",
              "change": "ChangeLink", "agent": "AgentLink", "instrument": "InstrumentLink",
              "invocation": "InvocationLink", "exception": "ExceptionLink", "aggregation": "AggregationLink",
              "exhibition": "ExhibitionLink", "generalization": "GeneralizationLink",
              "classification": "ClassificationLink", "tagged": "TaggedLink", "transforming": "TransformingLink",
              "enabling": "EnablingLink", "procedural": "ProceduralLink", "structural": "StructuralLink",
              "any": "Link"}
PROCEDURAL = {"consumption", "result", "effect", "change", "agent", "instrument", "transforming", "enabling",
              "procedural", "any"}
# links counted through the direct role properties object -> process of the RDF
ROLE = {"consumption": ["consumedBy"], "result": ["yieldedBy"], "effect": ["affectedBy"], "agent": ["agentOf"],
        "instrument": ["instrumentOf"], "transforming": ["transformedBy"], "enabling": ["enables"],
        "procedural": ["transformedBy", "enables"]}
# links counted in SPARQL (no role property in the RDF): focus kind, kind -> pattern; ?g = the focus or a general of
# it (inheritance), ?o = the thing at the other end, ?l = the link
SPARQL_LINKS = {
    ("process", "change"): "?l a opm:ChangeLink ; opm:process ?g ; opm:object ?o .",
    ("object", "change"): "?l a opm:ChangeLink ; opm:object ?g ; opm:process ?o .",
    ("process", "invocation"): "?l a opm:InvocationLink ; opm:source ?g ; opm:target ?o .",
    ("process", "invoked"): "?l a opm:InvocationLink ; opm:target ?g ; opm:source ?o .",
    ("process", "exception"): "?l a opm:ExceptionLink ; opm:source ?g ; opm:target ?o .",
    ("process", "handles_exception"): "?l a opm:ExceptionLink ; opm:target ?g ; opm:source ?o ."}
COUNTED = list(ROLE) + ["change", "invocation", "invoked", "exception", "handles_exception"]
ORDER_RULES = ("before", "after", "first", "last")
FLOW_RULES = ("no_use_before_yield",)
FLOW_USES = ("consumption", "instrument", "agent")      # the links that use an object (an effect: the norm)
COMPARE = {"more_than": (">", "more", "than"), "fewer_than": ("<", "fewer", "than"),     # operator, words
           "as_many_as": ("=", "as many", "as"), "at_least_as_many_as": (">=", "at least as many", "as"),
           "at_most_as_many_as": ("<=", "at most as many", "as")}
TRANSITION_RULES = ("entered", "left", "entered_only", "left_only")
# how a process enters / leaves a state ?S by a link ?L; the words of the reading
TRANSITION = {"entered": ("{ ?L a opm:ChangeLink ; opm:toState ?S } UNION { ?L a opm:ResultLink ; opm:state ?S } "
                          "UNION { ?L a opm:ResultLink ; opm:object ?O . ?S opm:isInitial true ; opm:stateOf ?O . "
                          "OPTIONAL { ?L opm:state ?LS } FILTER (!BOUND(?LS)) }",
                          "a change to it, or a result in it; a result without a state enters the initial state"),
              "left": ("{ ?L a opm:ChangeLink ; opm:fromState ?S } UNION { ?L a opm:ConsumptionLink ; opm:state ?S } "
                       "UNION { ?L a opm:ConsumptionLink ; opm:object ?O . ?S opm:stateOf ?O . "
                       "OPTIONAL { ?L opm:state ?LS } FILTER (!BOUND(?LS)) }",
                       "a change from it, or a consumption in it or without a state")}
OPD_RULES = ("shows", "refined")
REFINED = {"in-zoomed": ("opm:InZoom", "in-zooming"), "unfolded": ("opm:Unfold", "unfolding")}
VERB = {"process": {"consumption": "consumes", "result": "yields", "effect": "affects", "agent": "is handled by",
                    "instrument": "requires", "transforming": "transforms", "enabling": "is enabled by",
                    "procedural": "is linked with", "change": "changes", "invocation": "invokes",
                    "invoked": "is invoked by", "exception": "has a time exception handled by",
                    "handles_exception": "handles a time exception of"},
        "object": {"consumption": "is consumed by", "result": "is yielded by", "effect": "is affected by",
                   "agent": "handles", "instrument": "is required by", "transforming": "is transformed by",
                   "enabling": "enables", "procedural": "is linked with", "change": "is changed by"}}
SENTENCE = {"process": {"consumption": "{thing} consumes <Object>.", "result": "{thing} yields <Object>.",
                        "effect": "{thing} affects <Object>.", "agent": "<Agent> handles {thing}.",
                        "instrument": "{thing} requires <Object>.", "transforming": "{thing} yields <Object>.",
                        "enabling": "{thing} requires <Object>.", "procedural": "{thing} requires <Object>.",
                        "change": "{thing} changes <Object> from <state> to <state>.",
                        "invocation": "{thing} invokes <Process>.", "invoked": "<Process> invokes {thing}.",
                        "exception": "<Process> occurs if duration of {thing} exceeds <time>.",
                        "handles_exception": "{thing} occurs if duration of <Process> exceeds <time>."},
            "object": {"consumption": "<Process> consumes {thing}.", "result": "<Process> yields {thing}.",
                       "effect": "<Process> affects {thing}.", "agent": "{thing} handles <Process>.",
                       "instrument": "<Process> requires {thing}.", "transforming": "<Process> affects {thing}.",
                       "enabling": "<Process> requires {thing}.", "procedural": "<Process> requires {thing}.",
                       "change": "<Process> changes {thing} from <state> to <state>."}}
SELECTOR_FIELDS = {"kind", "name", "name_matches", "term", "essence", "affiliation", "human", "is_a", "instance_of",
                   "part_of", "feature_of", "subprocess_of", "position", "parallel", "feature", "in", "has",
                   "has_not", "link",
                   "object", "process",
                   "state", "modifier",
                   "of", "initial", "final", "default", "leaf", "refinement"}
REFINEMENTS = {"in-zooming": "in-zooms", "unfolding": "unfolds", "any": "in-zooms or unfolds"}
# fields of the selector that no template supports (ends of structural links)
LATER = {"source", "target"}
STATE_FIELDS = {"of", "initial", "final", "default"}
THING_KINDS = ("process", "object", "thing")
NAMED = ("is_a", "instance_of", "part_of", "feature_of", "subprocess_of")    # a name or names of another thing
LINK_FIELDS = {"link", "object", "process", "state", "modifier"}
NAME_RULES = ("name_matches", "name_words_max", "name_starts_with")
NAME_RELATIONS = {"name_contains_name_of": ("CONTAINS", "contains", "contain"),      # SPARQL function, verbs
                  "name_starts_with_name_of": ("STRSTARTS", "starts with", "start with"),
                  "name_ends_with_name_of": ("STRENDS", "ends with", "end with")}
RELATED = {"exhibitor": ("?this_r opm:hasFeature ?this .", "the thing that exhibits it"),
           "whole": ("?this_r opm:hasPart ?this .", "the thing it is a part of"),
           "general": ("?this opm:specializes ?this_r .", "its general"),
           "zoomed": ("?this opm:subprocessOf ?this_r .", "the process it is a subprocess of")}
SIMILAR = {"final_s": "a final s (or es)", "case": "letter case"}
NOUN = {"process": ("process", "processes"), "object": ("object", "objects"), "thing": ("thing", "things"),
        "state": ("state", "states"), "opd": ("OPD", "OPDs")}


class SpecError(Exception):
    def __init__(self, problems: list):
        super().__init__("; ".join(problems))
        self.problems = problems


@dataclass
class Compiled:
    shape: str            # Turtle, the prefixes of domena.HEADER are declared
    reading: str
    message: str          # with the placeholders of validate.context ({thing}, {sentence})
    hint: str | None
    absence: object       # True, a tuple of names, "any" (any unreadable sentence) or ()
    template: str
    needs_paragraphs: bool = False    # a selector uses in (OPDs)
    needs_zoom: object = ()           # True: an order rule (needs an in-zoom); names: subprocess_of (their in-zooms)
    kinds: frozenset = frozenset()    # the kinds the selectors name (process / object: things without a kind, P1)


# ---------------------------------------------------------------- texts

def ttl(text: str) -> str:
    """A Turtle (and SPARQL) string literal."""
    return '"' + text.replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n").replace("\r", "\\r") + '"'


def ttl_long(text: str) -> str:
    """A Turtle long string literal (for a SPARQL query over several lines)."""
    return '"""' + text.replace("\\", "\\\\").replace('"""', '\\"\\"\\"') + '"""'


def esc(text: str) -> str:
    """Literal text inside a message: braces are not placeholders."""
    return text.replace("{", "{{").replace("}", "}}")


def quoted(names) -> str:
    return " or ".join(f'"{n}"' for n in names)


def and_list(names) -> str:
    """'"a"', '"a" and "b"', '"a", "b" and "c"'."""
    q = [f'"{n}"' for n in names]
    return q[0] if len(q) == 1 else ", ".join(q[:-1]) + " and " + q[-1]


def article(words: str) -> str:
    return ("an " if words[:1].lower() in "aeiou" else "a ") + words


def number(n: int, one: str, many: str) -> str:
    return f"one {one}" if n == 1 else f"{n} {many}"


def np(sel: dict, plural: bool = False) -> str:
    """Noun phrase of a selector: 'physical process named "Lending"', 'instrument links'."""
    own = {k: v for k, v in sel.items() if k not in sel.get("_from_term", ())}
    kind = sel["kind"]
    if kind == "link":
        k = sel.get("link", "any")
        head = ("link" if k == "any" else f"{k} link") + ("s" if plural else "")
    else:
        head = NOUN[kind][plural]
    adjectives = [own[a] for a in ("essence", "affiliation") if a in own]
    if "human" in own:
        adjectives.insert(0, "human" if own["human"] else "non-human")
    adjectives = [m if own[m] else f"non-{m}" for m in MARKS if m in own] + adjectives
    if "leaf" in own:
        adjectives.insert(0, "leaf" if own["leaf"] else "non-leaf")
    words = " ".join(adjectives + [head])
    if "term" in sel:
        words += f' of the term "{sel["term"]}"'
    if "name" in own:
        words += " named " + quoted(own["name"])
    if "name_matches" in own:
        words += f' whose name matches "{own["name_matches"]}"'
    be = "are" if plural else "is"
    if "is_a" in own:
        words += f" that {be} {quoted(own['is_a'])} or {'specializations' if plural else 'a specialization'} of it"
    for key, noun in (("instance_of", "instance"), ("part_of", "part"), ("feature_of", "feature")):
        if key in own:
            words += f" that {be} {noun + 's' if plural else article(noun)} of {quoted(own[key])}"
    if "subprocess_of" in own:
        words += f" that {be} {'subprocesses' if plural else 'a subprocess'} of {quoted(own['subprocess_of'])}"
    if "position" in own:
        words += (f" that are the {own['position']} subprocesses of their in-zooms" if plural
                  else f" that is the {own['position']} subprocess of its in-zoom")
    if "parallel" in own:
        words += (" that " + ("run" if plural else "runs") if own["parallel"] else
                  " that " + ("do" if plural else "does") + " not run") + " in parallel with another subprocess"
    if "feature" in own:
        role = "feature" if own["feature"] in (True, False) else own["feature"]
        words += (f" that {be} {'not ' if own['feature'] is False else ''}"
                  + (f"{role}s of things" if plural else f"{article(role)} of a thing"))
    if "in" in own:
        where = "a leaf OPD" if own["in"] == ("leaf",) else " or ".join(own["in"])
        words += f" {'in' if kind == 'link' else 'shown in'} {where}"
    if "refinement" in own:
        verb = REFINEMENTS[own["refinement"]]
        words += f" that {verb.replace('s ', ' ').rstrip('s') if plural else verb} a thing"
    if "of" in own:
        words += f" of {end_phrase(own['of'])}"
    ends = [f"whose {end} is {end_phrase(own[end])}" for end in ("object", "process") if end in own]
    if ends:
        words += " " + " and ".join(ends)
    if "state" in own:
        words += f" at state {quoted(own['state'])}"
    if "modifier" in own:
        words += " without a modifier" if own["modifier"] == "none" else f" with the {own['modifier']} modifier"
    for key in ("has", "has_not"):
        if key in own:
            words += " " + condition_phrase(own[key], kind, plural, key == "has_not")
    return words


def condition_phrase(cond: dict, kind: str, plural: bool, negated: bool) -> str:
    """'that consumes an object named "Request"', 'that are handled by no object', 'that has an initial state'."""
    have = ("have" if plural else "has") if not negated else ("do not have" if plural else "does not have")
    if "exhibits" in cond:
        verb = (("do not exhibit" if plural else "does not exhibit") if negated
                else ("exhibit" if plural else "exhibits"))
        return f"that {verb} {and_list(cond['exhibits'])}"
    for key, noun in (("attributes", "attribute"), ("operations", "operation")):
        if key in cond:
            return f"that {have} the {noun}{'s' if len(cond[key]) > 1 else ''} {and_list(cond[key])}"
    if "consists_of" in cond:
        verb = "consist of" if plural else "consists of"
        part, n = cond["consists_of"], cond["min"]
        return (f"that {verb} no {np(part)}" if negated else f"that {verb} {article(np(part))}" if n == 1
                else f"that {verb} at least {n} {np(part, plural=True)}")
    if "states" in cond:
        return f"that {have} the state{'s' if len(cond['states']) > 1 else ''} {and_list(cond['states'])}"
    if "states_min" in cond:
        n = cond["states_min"]
        return (f"that {'have' if plural else 'has'} no state" if negated and n == 1 else
                f"that {have} at least {number(n, 'state', 'states')}")
    if "state_marked" in cond:
        mark = cond["state_marked"]
        return f"that {'have' if plural else 'has'} {'no' if negated else article(mark).split()[0]} {mark} state"
    verb = VERB[kind][cond["link"]]
    verb = plural_verb(verb) if plural else verb
    noun = cond.get("with") or {"kind": other_kind(kind, cond["link"])}
    if negated:
        return f"that {verb} no {np(noun)}"
    if cond["min"] == 1:
        return f"that {verb} {article(np(noun))}"
    return f"that {verb} at least {cond['min']} {np(noun, plural=True)}"


def end_phrase(sel: dict) -> str:
    if set(sel) - {"_from_term"} == {"kind", "name"}:
        return quoted(sel["name"])
    return article(np(sel))


def quantity(lo, hi, sel: dict) -> str:
    one, many = np(sel), np(sel, plural=True)
    if hi is None:
        return f"at least {number(lo, one, many)}"
    if lo is None:
        return f"no {one}" if hi == 0 else f"at most {number(hi, one, many)}"
    if lo == hi:
        return f"exactly {number(lo, one, many)}"
    return f"between {lo} and {hi} {many}"


def only_verb(verb: str) -> str:
    """'yields' -> 'yields only', 'is affected by' -> 'is affected only by'."""
    head, _, last = verb.rpartition(" ")
    return f"{head} only {last}" if last in ("by", "with", "of") else f"{verb} only"


def lower_first(text: str) -> str:
    return text[:1].lower() + text[1:]


# ---------------------------------------------------------------- selectors

def names_of(value):
    """A name or a list of names as a tuple; None when it is neither."""
    values = list(value) if isinstance(value, (list, tuple)) else [value]
    if not values or not all(isinstance(v, str) and v.strip() for v in values):
        return None
    return tuple(" ".join(v.split()) for v in values)


def selector(sel, where: str, terms: dict, implied: str | None = None, allowed=KINDS, nested: bool = False) -> dict:
    """The selector checked and with its term merged in; raises SpecError. nested: inside a condition (has),
    which cannot have a condition of its own."""
    if not isinstance(sel, dict):
        raise SpecError([f"{where}: a selector is a mapping (kind, name, …)"])
    problems = []
    unknown = sorted(set(sel) - SELECTOR_FIELDS - LATER)
    later = sorted(set(sel) & LATER)
    if unknown:
        problems.append(f"{where}: unknown field(s) {', '.join(unknown)} (known: {', '.join(sorted(SELECTOR_FIELDS))})")
    if later:
        problems.append(f"{where}: {', '.join(later)} not supported by the templates (write the rule as a shape)")
    out = dict(sel)
    if "term" in sel:
        name = sel["term"]
        if not isinstance(name, str) or name not in terms:
            problems.append(f'{where}: term: "{name}" is not a term of the set'
                            + (f" (terms: {', '.join(sorted(terms))})" if terms else " (the set has no terms)"))
        else:
            term = terms[name]
            clash = sorted(k for k in term if k in sel and k != "kind")
            if clash:
                problems.append(f'{where}: {", ".join(clash)} given both here and in the term "{name}"')
            if "kind" in sel and sel["kind"] != term["kind"]:
                problems.append(f'{where}: kind {sel["kind"]}, but the term "{name}" is of kind {term["kind"]}')
            out = {**term, **sel, "_from_term": tuple(k for k in term if k not in sel)}
    kind = out.get("kind", implied)
    if kind is None:
        problems.append(f"{where}: kind is required ({', '.join(k for k in allowed)})")
    elif kind not in allowed:
        problems.append(f"{where}: kind {kind!r} is not possible here ({', '.join(allowed)})")
    elif implied and kind != implied:
        problems.append(f"{where}: kind {kind}, but this end of the link is {article(implied)}")
    out["kind"] = kind
    if "name" in out:
        names = list(out["name"]) if isinstance(out["name"], (list, tuple)) else [out["name"]]
        if not names or not all(isinstance(n, str) and n.strip() for n in names):
            problems.append(f"{where}: name: a name or a list of names")
        else:
            out["name"] = tuple(" ".join(n.split()) for n in names)
    if "name_matches" in out:
        problems += regex_problems(out["name_matches"], f"{where}: name_matches")
    for key, values in (("essence", ("physical", "informatical")), ("affiliation", ("systemic", "environmental"))):
        if key in out and out[key] not in values:
            problems.append(f"{where}: {key}: {' or '.join(values)}, not {out[key]!r}")
    if "human" in out:
        if not isinstance(out["human"], bool):
            problems.append(f"{where}: human: true or false")
        elif kind != "object":
            problems.append(f"{where}: human: only for objects (the list of humans names objects)")
    for key in NAMED:
        if key in out:
            values = names_of(out[key])
            if values is None:
                problems.append(f"{where}: {key}: a name or a list of names")
            elif kind not in THING_KINDS:
                problems.append(f"{where}: {key}: only for kind process, object or thing")
            elif key == "subprocess_of" and kind != "process":
                problems.append(f"{where}: subprocess_of: only for kind process")
            else:
                out[key] = values
    if "position" in out and (kind != "process" or out["position"] not in ("first", "last")):
        problems.append(f"{where}: position: first or last, only for kind process")
    if "parallel" in out:
        if kind != "process" or not isinstance(out["parallel"], bool):
            problems.append(f"{where}: parallel: true or false, only for kind process")
        elif out["parallel"] and nested:
            problems.append(f"{where}: parallel: true is not supported inside a condition")
    if "feature" in out and (kind not in THING_KINDS or out["feature"] not in (True, False, "attribute",
                                                                                "operation")):
        problems.append(f"{where}: feature: true, false, attribute or operation, only for kind process, object "
                        "or thing")
    if "in" in out:
        values = names_of(out["in"])
        if values is None:
            problems.append(f"{where}: in: an OPD label (SD, SD1, …), a list of labels, or leaf")
        elif "leaf" in values and len(values) > 1:
            problems.append(f"{where}: in: either leaf or OPD labels")
        elif kind not in THING_KINDS + ("link",):
            problems.append(f"{where}: in: only for kind process, object, thing or link")
        else:
            out["in"] = values
    for key in ("has", "has_not"):
        if key in out:
            if nested:
                problems.append(f"{where}: {key}: a condition inside a condition is not supported")
            else:
                try:
                    out[key] = condition(out[key], kind, f"{where} {key}", terms, negated=key == "has_not")
                except SpecError as e:
                    problems += e.problems
    if kind == "model" and set(out) - {"kind", "_from_term"}:
        problems.append(f"{where}: kind model has no other fields")
    if kind == "opd" and set(out) - {"kind", "name", "leaf", "refinement", "term", "_from_term"}:
        problems.append(f"{where}: kind opd has only name (its label: SD, SD1, …), leaf and refinement")
    if "leaf" in out and (kind != "opd" or not isinstance(out["leaf"], bool)):
        problems.append(f"{where}: leaf: true or false, only for kind opd")
    if "refinement" in out and (kind != "opd" or out["refinement"] not in REFINEMENTS):
        problems.append(f"{where}: refinement: in-zooming, unfolding or any, only for kind opd")
    link_fields = sorted(set(out) & LINK_FIELDS)
    if kind != "link" and link_fields:
        problems.append(f"{where}: {', '.join(link_fields)} only for kind link")
    if kind == "link" and "modifier" in out and out["modifier"] not in ("event", "condition", "none"):
        problems.append(f"{where}: modifier: event, condition or none, not {out['modifier']!r}")
    state_fields = sorted(set(out) & STATE_FIELDS)
    if kind != "state" and state_fields:
        problems.append(f"{where}: {', '.join(state_fields)} only for kind state")
    if kind == "state":
        for mark in MARKS:
            if mark in out and not isinstance(out[mark], bool):
                problems.append(f"{where}: {mark}: true or false")
        if "of" in out:
            owner = {"kind": "thing", **out["of"]} if isinstance(out["of"], dict) else out["of"]
            try:
                out["of"] = selector(owner, f"{where} of", terms, allowed=("object", "thing"), nested=nested)
            except SpecError as e:
                problems += e.problems
    if kind == "link" and "state" in out:
        values = names_of(out["state"])
        if values is None:
            problems.append(f"{where}: state: a state name or a list of names")
        elif out.get("link", "any") not in PROCEDURAL:
            problems.append(f"{where}: state: only for procedural links")
        else:
            out["state"] = values
    if kind == "link":
        k = out.setdefault("link", "any")
        if k not in LINK_CLASS:
            problems.append(f"{where}: link: one of {', '.join(LINK_CLASS)}, not {k!r}")
        for end in ("object", "process"):
            if end in out:
                if k not in PROCEDURAL:
                    problems.append(f"{where}: {end}: only for procedural links (a {k} link has no {end} end)")
                else:
                    try:
                        out[end] = selector(out[end], f"{where} {end}", terms, implied=end, nested=nested)
                    except SpecError as e:
                        problems += e.problems
    if problems:
        raise SpecError(problems)
    return out


def regex_problems(value, where: str) -> list:
    if not isinstance(value, str) or not value:
        return [f"{where}: a regular expression (text)"]
    try:
        re.compile(value)
    except re.error as e:
        return [f"{where}: not a valid regular expression ({e})"]
    return []


def condition(cond, kind: str, where: str, terms: dict, negated: bool) -> dict:
    """A condition of a selector (has / has_not), checked: a link {link: K, with: <selector>, min: n} or a state
    condition {states: [names]}, {states_min: n}, {state_marked: initial | final | default}."""
    if isinstance(cond, dict) and set(cond) & set(STRUCTURE_CONDITIONS):
        return structure_condition(cond, kind, where, terms)
    if isinstance(cond, dict) and set(cond) & set(STATE_CONDITIONS):
        return state_condition(cond, kind, where)
    if not isinstance(cond, dict) or "link" not in cond:
        raise SpecError([f"{where}: a link condition {{link: K, with: <selector>, min: n}} or a state condition "
                         "{states: [names]}, {states_min: n}, {state_marked: initial}"])
    if kind not in ("process", "object"):
        raise SpecError([f"{where}: a link condition only for kind process or object"])
    problems = []
    unknown = sorted(set(cond) - {"link", "with", "min"})
    if unknown:
        problems.append(f"{where}: unknown field(s) {', '.join(unknown)} (known: link, with, min)")
    if not counted(kind, cond["link"]):
        problems.append(f"{where}: link: {cond['link']!r} is not possible in a condition of {article(kind)} (possible: "
                        f"{', '.join(k for k in COUNTED if counted(kind, k))})")
    lo = 1
    if "min" in cond:
        if negated:
            problems.append(f"{where}: has_not has no min (it means: no such link at all)")
        else:
            lo = count(cond["min"], f"{where} min", problems, least=1) or 1
    out = {"link": cond["link"], "min": lo}
    if "with" in cond:
        try:
            out["with"] = selector(cond["with"], f"{where} with", terms,
                                   implied=other_kind(kind, cond["link"]), nested=True)
        except SpecError as e:
            problems += e.problems
    if problems:
        raise SpecError(problems)
    return out


def state_condition(cond: dict, kind: str, where: str) -> dict:
    problems = []
    given = [k for k in STATE_CONDITIONS if k in cond]
    if len(given) != 1 or set(cond) - set(STATE_CONDITIONS):
        problems.append(f"{where}: one state condition: states, states_min or state_marked")
    if kind not in ("object", "thing"):
        problems.append(f"{where}: a state condition only for kind object or thing (an attribute is a thing)")
    if problems:
        raise SpecError(problems)
    key, value = given[0], cond[given[0]]
    if key == "states":
        value = names_of(value)
        if value is None:
            raise SpecError([f"{where}: states: a state name or a list of names"])
    elif key == "states_min":
        value = count(value, f"{where} states_min", problems, least=1)
    elif value not in MARKS:
        problems.append(f"{where}: state_marked: initial, final or default, not {value!r}")
    if problems:
        raise SpecError(problems)
    return {key: value}


def structure_condition(cond: dict, kind: str, where: str, terms: dict) -> dict:
    problems = []
    given = [k for k in STRUCTURE_CONDITIONS if k in cond]
    extra = set(cond) - set(STRUCTURE_CONDITIONS) - ({"min"} if given == ["consists_of"] else set())
    if len(given) != 1 or extra:
        problems.append(f"{where}: one structure condition: exhibits, attributes, operations or consists_of (with min)")
    if kind not in THING_KINDS:
        problems.append(f"{where}: a structure condition only for kind process, object or thing")
    if problems:
        raise SpecError(problems)
    key = given[0]
    if key in FEATURE_KEYS:
        values = names_of(cond[key])
        if values is None:
            raise SpecError([f"{where}: {key}: a feature name or a list of names"])
        return {key: values}
    part = {"kind": "thing", **cond[key]} if isinstance(cond[key], dict) else cond[key]
    out = {"consists_of": selector(part, f"{where} consists_of", terms, allowed=THING_KINDS, nested=True), "min": 1}
    if "min" in cond:
        out["min"] = count(cond["min"], f"{where} min", problems, least=1) or 1
    if problems:
        raise SpecError(problems)
    return out


def features_of(var: str, f: str, name: str | None = None, role: str | None = None) -> str:
    """Graph pattern: ?f is a feature of ?var, of a general or of a class of it (inherited), named name, of role."""
    out = (f"?{var} {ANCESTORS} ?{f}_x . ?{f}_x opm:hasFeature ?{f} . ?{f} opm:featureName "
           f"{ttl(name) if name else f'?{f}_n'} .")
    if role:
        out += f" ?{f}_l opm:source ?{f}_x ; opm:target ?{f} ; opm:featureRole {ttl(role)} ."
    return out


def parts_of(var: str, p: str) -> str:
    """Graph pattern: ?p is a part of ?var, of a general or of a class of it (inherited)."""
    return f"?{var} {ANCESTORS} ?{p}_x . ?{p}_x opm:hasPart ?{p} ."


def structure_condition_pattern(cond: dict, var: str, tag: str = "c") -> str:
    """Graph pattern: ?var meets the structure condition."""
    key = next(k for k in STRUCTURE_CONDITIONS if k in cond)
    if key in FEATURE_KEYS:
        return " ".join(features_of(var, f"{var}_{tag}{i}", n, FEATURE_KEYS[key]) for i, n in enumerate(cond[key]))
    n, ps = cond["min"], [f"{var}_{tag}{i}" for i in range(cond["min"])]
    parts = [parts_of(var, p) + " " + " ".join(sparql(cond["consists_of"], p)) for p in ps]
    parts += [f"FILTER (?{ps[i]} != ?{ps[j]})" for i in range(n) for j in range(i + 1, n)]
    return " ".join(parts)


def states_of(var: str, st: str) -> str:
    """Graph pattern: ?st is a state of ?var: one it declares or, for an attribute, a declared value of the
    attribute of the same name of a general or class of its exhibitor (the states of an object are not inherited)."""
    return (f"{{ ?{st} opm:stateOf ?{var} ; opm:declared true . }} UNION "
            f"{{ ?{var} opm:featureOf ?{st}_x ; opm:featureName ?{st}_f . ?{st}_x (opm:specializes|opm:instanceOf)+ "
            f"?{st}_a . ?{st}_af opm:featureOf ?{st}_a ; opm:featureName ?{st}_f . ?{st} opm:stateOf ?{st}_af ; "
            "opm:declared true . }")


def state_condition_pattern(cond: dict, var: str, tag: str = "c") -> str:
    """Graph pattern: ?var meets the state condition (its states are ?var_<tag>0, ?var_<tag>1, …)."""
    st = [f"{var}_{tag}{i}" for i in range(max(len(cond.get("states", ())), cond.get("states_min") or 1))]
    if "states" in cond:
        return " ".join(f"{states_of(var, st[i])} ?{st[i]} opm:name {ttl(n)} ." for i, n in enumerate(cond["states"]))
    if "states_min" in cond:
        n = cond["states_min"]
        parts = [f"{states_of(var, st[i])} ?{st[i]} opm:name ?{st[i]}_n ." for i in range(n)]
        parts += [f"FILTER (?{st[i]}_n != ?{st[j]}_n)" for i in range(n) for j in range(i + 1, n)]
        return " ".join(parts)
    return f"{states_of(var, st[0])} ?{st[0]} opm:{MARKS[cond['state_marked']]} true ."


def counted(kind: str, k: str) -> bool:
    """Links of kind k can be counted for a thing of this kind (a role property, or a pattern in SPARQL)."""
    return k in ROLE and kind in ("process", "object") or (kind, k) in SPARQL_LINKS


def other_kind(kind: str, k: str) -> str:
    """The kind of the thing at the other end of a link of kind k."""
    return "process" if k in ("invocation", "invoked", "exception", "handles_exception") else (
        "object" if kind == "process" else "process")


def link_label(k: str) -> str:
    return {"invoked": "invocation link", "handles_exception": "exception link"}.get(k, f"{k} link")


def sparql_link(kind: str, k: str, var: str, other: str, tag: str) -> str:
    """Graph pattern: ?var (or a general of it) has a link of kind k to ?other (SPARQL_LINKS)."""
    found = SPARQL_LINKS[(kind, k)].replace("?l", f"?{tag}_l").replace("?g", f"?{tag}_g").replace("?o", f"?{other}")
    return f"?{var} opm:specializes* ?{tag}_g . {found}"


def link_condition(cond: dict, kind: str, var: str) -> str:
    """Graph pattern: ?var has at least min different things linked by the link condition (no nested SELECT)."""
    lo = cond["min"]
    found = [condition_sparql(cond, kind, var, f"h{i}") for i in range(lo)]
    found += [f"FILTER (?{var}_h{i} != ?{var}_h{j})" for i in range(lo) for j in range(i + 1, lo)]
    return " ".join(found)


def role_path(kind: str, k: str) -> str:
    """SHACL path from a process (or an object) to the things linked by links of kind k to it or to a general of it
    (ISO 10.3.4.2: a specialization inherits the procedural links of its general)."""
    roles = ROLE[k]
    step = (lambda r: f"[ sh:inversePath opm:{r} ]") if kind == "process" else (lambda r: f"opm:{r}")
    role = step(roles[0]) if len(roles) == 1 else "[ sh:alternativePath ( " + " ".join(map(step, roles)) + " ) ]"
    return f"( [ sh:zeroOrMorePath opm:specializes ] {role} )"


def condition_core(cond: dict, kind: str) -> str:
    """A Core constraint a node meets when it meets the condition; a state condition needs SPARQL (the inherited
    values of an attribute), so it is a SPARQL constraint of the node (a result = the condition does not hold)."""
    if "consists_of" in cond:
        return (f"sh:property [ sh:path {PARTS} ; sh:qualifiedValueShape [ {' ; '.join(core(cond['consists_of']))} ] "
                f"; sh:qualifiedMinCount {cond['min']} ]")
    if "link" in cond and cond["link"] not in ROLE:   # counted in SPARQL: a SPARQL constraint of the node
        query = f"SELECT $this WHERE {{ FILTER NOT EXISTS {{ {link_condition(cond, kind, 'this')} }} }}"
        return f"sh:sparql [ sh:prefixes opms:prefixes ; sh:select {ttl(query)} ]"
    if "link" not in cond:
        found = (structure_condition_pattern(cond, "this") if set(cond) & set(FEATURE_KEYS)
                 else state_condition_pattern(cond, "this"))
        query = f"SELECT $this WHERE {{ FILTER NOT EXISTS {{ {found} }} }}"
        return f"sh:sparql [ sh:prefixes opms:prefixes ; sh:select {ttl(query)} ]"
    path = role_path(kind, cond["link"])
    if "with" in cond:
        return (f"sh:property [ sh:path {path} ; sh:qualifiedValueShape [ {' ; '.join(core(cond['with']))} ] ; "
                f"sh:qualifiedMinCount {cond['min']} ]")
    return f"sh:property [ sh:path {path} ; sh:minCount {cond['min']} ]"


def condition_sparql(cond: dict, kind: str, var: str, suffix: str) -> str:
    """Graph pattern: ?var meets the condition (a link to ?var_<suffix> of the selector of with, or the states)."""
    if set(cond) & set(STRUCTURE_CONDITIONS):
        return structure_condition_pattern(cond, var, "c")
    if "link" not in cond:
        return state_condition_pattern(cond, var, "c")
    if cond["link"] not in ROLE:
        found = sparql_link(kind, cond["link"], var, f"{var}_{suffix}", f"{var}_{suffix}")
        return found + (" " + " ".join(sparql(cond["with"], f"{var}_{suffix}")) if "with" in cond else "")
    other, general = f"{var}_{suffix}", f"?{var}_{suffix}g"
    path = "|".join(f"opm:{r}" for r in ROLE[cond["link"]])
    path = f"({path})" if "|" in path else path
    pattern = f"?{var} opm:specializes* {general} . " + (f"?{other} {path} {general} ." if kind == "process"
                                                        else f"{general} {path} ?{other} .")
    if "with" in cond:
        pattern += " " + " ".join(sparql(cond["with"], other))
    return pattern


def plural_verb(verb: str) -> str:
    """'consumes' -> 'consume', 'is handled by' -> 'are handled by', 'has a … by' -> 'have a … by'."""
    if verb.startswith("is "):
        return "are " + verb[3:]
    if verb.startswith("has "):
        return "have " + verb[4:]
    head, _, rest = verb.partition(" ")
    return (head[:-1] if head.endswith("s") else head) + (" " + rest if rest else "")


UP = "[ sh:zeroOrMorePath [ sh:alternativePath ( opm:specializes opm:instanceOf ) ] ]"
DOWN = "[ sh:zeroOrMorePath [ sh:alternativePath ( opm:hasSpecialization opm:hasInstance ) ] ]"
PARTS = f"( {UP} opm:hasPart )"           # SHACL path: the parts of a thing and the parts it inherits


def class_of(sel: dict) -> str:
    if sel["kind"] == "link":
        return "opm:" + LINK_CLASS[sel["link"]]
    return {"process": "opm:Process", "object": "opm:Object", "thing": "opm:Thing", "model": "opm:Model",
            "state": "opm:State", "opd": "opm:OPD"}[sel["kind"]]


def core(sel: dict, with_class: bool = True) -> list:
    """SHACL Core constraints a node of the selector satisfies."""
    out = [f"sh:class {class_of(sel)}"] if with_class else []
    named = "opm:label" if sel["kind"] == "opd" else "opm:name"     # an OPD has its label (SD, SD1)
    if "name" in sel:
        listed = " ".join(ttl(n) for n in sel["name"])
        out.append(f"sh:property [ sh:path {named} ; sh:minCount 1 ; sh:in ( {listed} ) ]")
    if "name_matches" in sel:
        out.append(f"sh:property [ sh:path {named} ; sh:minCount 1 ; sh:pattern {ttl(whole(sel['name_matches']))} ]")
    if "leaf" in sel:
        out.append(f"sh:property [ sh:path [ sh:inversePath opm:parentOPD ] ; "
                   f"{'sh:maxCount 0' if sel['leaf'] else 'sh:minCount 1'} ]")
    if "refinement" in sel:
        made = []
        if sel["refinement"] in ("in-zooming", "any"):
            made.append("[ sh:property [ sh:path [ sh:inversePath opm:childOPD ] ; sh:minCount 1 ] ]")
        for how in (("in-zooming", "unfolding") if sel["refinement"] == "any" else (sel["refinement"],)):
            made.append(f"[ sh:property [ sh:path [ sh:inversePath opm:child ] ; sh:qualifiedValueShape "
                        f"[ sh:property [ sh:path opm:kind ; sh:hasValue {ttl(how)} ] ] ; sh:qualifiedMinCount 1 ] ]")
        out.append(f"sh:or ( {' '.join(made)} )")
    for key in ("essence", "affiliation"):
        if key in sel:
            out.append(f"sh:property [ sh:path opm:{key} ; sh:hasValue {ttl(sel[key])} ]")
    if "human" in sel:
        out.append(f"sh:property [ sh:path opm:isHuman ; sh:hasValue {'true' if sel['human'] else 'false'} ]")
    if sel["kind"] == "state":                    # a declared state, its marks and its object
        out.append("sh:property [ sh:path opm:declared ; sh:hasValue true ]")
        for mark, prop in MARKS.items():
            if mark in sel:
                found = f"sh:property [ sh:path opm:{prop} ; sh:hasValue true ]"
                out.append(found if sel[mark] else f"sh:not [ {found} ]")
        if "of" in sel:
            owner = " ; ".join(core(sel["of"]))
            out.append(f"sh:property [ sh:path opm:stateOf ; sh:minCount 1 ; sh:node [ {owner} ] ]")

    def one_of(path: str, names) -> str:          # at least one value of the path is one of the names
        listed = " ".join(ttl(n) for n in names)
        return (f"sh:property [ sh:path {path} ; sh:qualifiedValueShape [ sh:in ( {listed} ) ] ; "
                "sh:qualifiedMinCount 1 ]")

    if "is_a" in sel:
        out.append(one_of("( [ sh:zeroOrMorePath opm:specializes ] opm:name )", sel["is_a"]))
    if "instance_of" in sel:
        out.append(one_of("( opm:instanceOf [ sh:zeroOrMorePath opm:specializes ] opm:name )", sel["instance_of"]))
    if "subprocess_of" in sel:
        out.append(one_of("( opm:subprocessOf opm:name )", sel["subprocess_of"]))
    if "position" in sel:                         # a subprocess, and no other subprocess before / after it
        cmp = "<" if sel["position"] == "first" else ">"
        query = ("SELECT $this WHERE { $this opm:subprocessOf ?z ; opm:stepOrder ?o . "
                 f"?x opm:subprocessOf ?z ; opm:stepOrder ?xo . FILTER (?xo {cmp} ?o) }}")
        out += ["sh:property [ sh:path opm:subprocessOf ; sh:minCount 1 ]",
                f"sh:sparql [ sh:prefixes opms:prefixes ; sh:select {ttl(query)} ]"]
    if "parallel" in sel:                         # a result = another subprocess at the same step (or none)
        pattern = ("$this opm:subprocessOf ?z ; opm:stepOrder ?o . ?x opm:subprocessOf ?z ; opm:stepOrder ?o . "
                   "FILTER (?x != $this)")
        query = (f"SELECT $this WHERE {{ FILTER NOT EXISTS {{ {pattern} }} }}" if sel["parallel"]
                 else f"SELECT $this WHERE {{ {pattern} }}")
        out.append(f"sh:sparql [ sh:prefixes opms:prefixes ; sh:select {ttl(query)} ]")
    if "feature" in sel:                          # exhibited by a thing (in a role: of its exhibition link)
        if sel["feature"] in (True, False):
            out.append("sh:property [ sh:path [ sh:inversePath opm:hasFeature ] ; "
                       f"{'sh:minCount 1' if sel['feature'] else 'sh:maxCount 0'} ]")
        else:
            out.append("sh:property [ sh:path [ sh:inversePath opm:target ] ; sh:qualifiedValueShape [ sh:property "
                       f"[ sh:path opm:featureRole ; sh:hasValue {ttl(sel['feature'])} ] ] ; sh:qualifiedMinCount 1 ]")
    for key, step in (("part_of", "[ sh:inversePath opm:hasPart ]"), ("feature_of", "opm:featureOf")):
        if key in sel:                            # the whole is the thing, below it or above it (inherited)
            out.append(f"sh:or ( [ {one_of(f'( {step} {UP} opm:name )', sel[key])} ] "
                       f"[ {one_of(f'( {step} {DOWN} opm:name )', sel[key])} ] )")
    if "in" in sel:
        via = "opm:inOPD" if sel["kind"] == "link" else "opm:shownIn"
        if sel["in"] == ("leaf",):
            out.append(f"sh:property [ sh:path {via} ; sh:qualifiedValueShape [ sh:property [ sh:path "
                       "[ sh:inversePath opm:parentOPD ] ; sh:maxCount 0 ] ] ; sh:qualifiedMinCount 1 ]")
        else:
            out.append(one_of(f"( {via} opm:label )", sel["in"]))
    for key in ("has", "has_not"):
        if key in sel:
            found = condition_core(sel[key], sel["kind"])
            out.append(found if key == "has" else f"sh:not [ {found} ]")
    for end in ("object", "process"):
        if end in sel:
            out.append(f"sh:property [ sh:path opm:{end} ; sh:minCount 1 ; sh:node [ {' ; '.join(core(sel[end]))} ] ]")
    if "state" in sel:
        out.append("sh:property [ sh:path [ sh:alternativePath ( opm:state opm:fromState opm:toState ) ] ; "
                   f"sh:qualifiedValueShape [ sh:property [ sh:path opm:name ; sh:in ( "
                   f"{' '.join(ttl(n) for n in sel['state'])} ) ] ] ; sh:qualifiedMinCount 1 ]")
    if sel.get("modifier") in ("event", "condition"):
        out.append(f"sh:property [ sh:path opm:modifier ; sh:hasValue {ttl(sel['modifier'])} ]")
    elif sel.get("modifier") == "none":
        out.append("sh:property [ sh:path opm:modifier ; sh:maxCount 0 ]")
    return out


def whole(pattern: str) -> str:
    return f"^(?:{pattern})$"


def sparql(sel: dict, var: str) -> list:
    """SPARQL triple patterns and filters a node ?var of the selector satisfies (things only). A negation is written
    as OPTIONAL with !BOUND or a single FILTER NOT EXISTS, never one inside another (rdflib 7 evaluates nested ones
    wrongly)."""
    out = [f"?{var} a {class_of(sel)} ."]

    def in_list(term: str, names) -> str:
        return f"FILTER ({term} IN ({', '.join(ttl(n) for n in names)}))"

    if sel["kind"] == "state":                    # a declared state, its marks and its object
        out.append(f"?{var} opm:declared true .")
        for mark, prop in MARKS.items():
            if mark in sel:
                out.append(f"?{var} opm:{prop} true ." if sel[mark] else
                           f"OPTIONAL {{ ?{var} opm:{prop} ?{var}_{mark} FILTER (?{var}_{mark} = true) }} "
                           f"FILTER (!BOUND(?{var}_{mark}))")
        if "of" in sel:
            out += [f"?{var} opm:stateOf ?{var}_of ."] + sparql(sel["of"], f"{var}_of")

    if "name" in sel or "name_matches" in sel:
        out.append(f"?{var} {'opm:label' if sel['kind'] == 'opd' else 'opm:name'} ?{var}_name .")
    if "leaf" in sel:
        out.append(f"OPTIONAL {{ ?{var}_sub opm:parentOPD ?{var} }} FILTER (!BOUND(?{var}_sub))" if sel["leaf"]
                   else f"?{var}_sub opm:parentOPD ?{var} .")
    if "refinement" in sel:
        made = []
        if sel["refinement"] in ("in-zooming", "any"):
            made.append(f"{{ ?{var}_made opm:childOPD ?{var} }}")
        hows = ("in-zooming", "unfolding") if sel["refinement"] == "any" else (sel["refinement"],)
        made.append(f"{{ ?{var}_made opm:child ?{var} ; opm:kind ?{var}_how . "
                    f"FILTER (?{var}_how IN ({', '.join(ttl(h) for h in hows)})) }}")
        out.append(f"FILTER EXISTS {{ {' UNION '.join(made)} }}")
    if "name" in sel:
        out.append(in_list(f"?{var}_name", sel["name"]))
    if "name_matches" in sel:
        out.append(f"FILTER (REGEX(?{var}_name, {ttl(whole(sel['name_matches']))}))")
    for key in ("essence", "affiliation"):
        if key in sel:
            out.append(f"?{var} opm:{key} {ttl(sel[key])} .")
    if "human" in sel:
        out.append(f"?{var} opm:isHuman {'true' if sel['human'] else 'false'} .")
    if "is_a" in sel:
        out += [f"?{var} opm:specializes* ?{var}_isa . ?{var}_isa opm:name ?{var}_isa_name .",
                in_list(f"?{var}_isa_name", sel["is_a"])]
    if "instance_of" in sel:
        out += [f"?{var} opm:instanceOf/opm:specializes* ?{var}_cls . ?{var}_cls opm:name ?{var}_cls_name .",
                in_list(f"?{var}_cls_name", sel["instance_of"])]
    if "subprocess_of" in sel:
        out += [f"?{var} opm:subprocessOf ?{var}_zoomed . ?{var}_zoomed opm:name ?{var}_zoomed_name .",
                in_list(f"?{var}_zoomed_name", sel["subprocess_of"])]
    if "position" in sel:                         # no other subprocess of its in-zoom before / after it
        cmp = "<" if sel["position"] == "first" else ">"
        out.append(f"?{var} opm:subprocessOf ?{var}_pz ; opm:stepOrder ?{var}_po . "
                   f"OPTIONAL {{ ?{var}_px opm:subprocessOf ?{var}_pz ; opm:stepOrder ?{var}_pxo . "
                   f"FILTER (?{var}_pxo {cmp} ?{var}_po) }} FILTER (!BOUND(?{var}_px))")
    if "parallel" in sel:                         # another subprocess at its step (true: exists; false: none)
        found = (f"?{var} opm:subprocessOf ?{var}_qz ; opm:stepOrder ?{var}_qo . "
                 f"?{var}_qx opm:subprocessOf ?{var}_qz ; opm:stepOrder ?{var}_qo . FILTER (?{var}_qx != ?{var})")
        out.append(f"FILTER EXISTS {{ {found} }}" if sel["parallel"]
                   else f"OPTIONAL {{ {found} }} FILTER (!BOUND(?{var}_qx))")
    if "feature" in sel:                          # exhibited by a thing (in a role: of its exhibition link)
        if sel["feature"] is True:
            out.append(f"?{var}_fe opm:hasFeature ?{var} .")
        elif sel["feature"] is False:
            out.append(f"OPTIONAL {{ ?{var}_fe opm:hasFeature ?{var} }} FILTER (!BOUND(?{var}_fe))")
        else:
            out.append(f"?{var}_fe opm:target ?{var} ; opm:featureRole {ttl(sel['feature'])} .")
    for key, step in (("part_of", f"?{var}_w opm:hasPart ?{var} ."),
                      ("feature_of", f"?{var} opm:featureOf ?{var}_w .")):
        if key in sel:
            out += [step, f"?{var}_x opm:name ?{var}_x_name .", in_list(f"?{var}_x_name", sel[key]),
                    f"{{ ?{var}_w (opm:specializes|opm:instanceOf)* ?{var}_x }} UNION "
                    f"{{ ?{var}_x (opm:specializes|opm:instanceOf)* ?{var}_w }}"]
    if "in" in sel:
        via = "opm:inOPD" if sel["kind"] == "link" else "opm:shownIn"
        out.append(f"?{var} {via} ?{var}_opd .")
        if sel["in"] == ("leaf",):
            out.append(f"OPTIONAL {{ ?{var}_sub opm:parentOPD ?{var}_opd }} FILTER (!BOUND(?{var}_sub))")
        else:
            out += [f"?{var}_opd opm:label ?{var}_label .", in_list(f"?{var}_label", sel["in"])]
    if "has" in sel and "link" not in sel["has"]:
        out.append(f"FILTER EXISTS {{ {condition_sparql(sel['has'], sel['kind'], var, 'h0')} }}")
    elif "has" in sel:                            # at least min different things, without a nested SELECT
        out.append(f"FILTER EXISTS {{ {link_condition(sel['has'], sel['kind'], var)} }}")
    if "has_not" in sel:
        out.append(f"FILTER NOT EXISTS {{ {condition_sparql(sel['has_not'], sel['kind'], var, 'h0')} }}")
    return out


# ---------------------------------------------------------------- spec -> shape, texts

def count(value, where: str, problems: list, least: int = 0):
    if value is None:
        return None
    if isinstance(value, bool) or not isinstance(value, int) or value < least:
        problems.append(f"{where}: a whole number{' of 1 or more' if least else ''}")
        return None
    return value


def bounds(must: dict, problems: list) -> tuple:
    lo, hi = count(must.get("min"), "min", problems), count(must.get("max"), "max", problems)
    if "min" not in must and "max" not in must:
        lo = 1
    if lo is not None and hi is not None and lo > hi:
        problems.append(f"min {lo} is greater than max {hi}")
    if lo == 0 and hi is None:
        problems.append("min 0 without max sets no limit")
    if lo == 0:
        lo = None
    return lo, hi


def node_shape(rid: str, target: dict, constraints: list, reading: str, severity: str) -> str:
    """The shape: target = the class of the selector; its other fields make the rule conditional."""
    rest = core(target, with_class=False)
    sev = {"E": "sh:Violation", "W": "sh:Warning", "I": "sh:Info"}[severity]
    head = f'dom:{rid} a sh:NodeShape ; opm:rule "{rid}" ;\n    sh:targetClass {class_of(target)} ;\n'
    if rest:
        body = f"    sh:or ( [ sh:not [ {' ; '.join(rest)} ] ] [ {' ; '.join(constraints)} ] ) ;\n"
    else:
        body = "".join(f"    {c} ;\n" for c in constraints)
    return head + body + f"    sh:severity {sev} ; sh:message {ttl(reading)} .\n"


def compile_spec(spec, rid: str, terms: dict, severity: str = "E") -> Compiled:
    """The shape, reading and default texts of a spec; raises SpecError with all problems found."""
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
    if "must_not" in spec:
        if spec["must_not"] != "exist":
            raise SpecError(["must_not: only exist (no thing or link of the selector)"])
        return finish(forbid(rid, focus, severity), spec, focus, terms)
    must = spec["must"]
    if not isinstance(must, dict) or not must:
        raise SpecError(["must: a mapping (link, exists, essence, affiliation, human or a name rule)"])
    if set(must) & set(COMPARE):
        return finish(compare_rule(rid, focus, must, terms, severity), spec, focus, terms)
    families = [f for f, keys in (("link", {"link"}), ("exists", {"exists"}),
                                  ("property", {"essence", "affiliation", "human"}), ("name", set(NAME_RULES)),
                                  ("states", set(STATE_RULES)), ("structure", set(STRUCTURE_RULES)),
                                  ("order", set(ORDER_RULES)), ("flow", set(FLOW_RULES)),
                                  ("transition", set(TRANSITION_RULES)), ("opd", set(OPD_RULES)),
                                  ("name relation", set(NAME_RELATIONS) | {"no_similar_name"}),
                                  ("shown", {"shown_in"}), ("cycle", {"no_cycle"}))
                if set(must) & keys]
    if len(families) != 1:
        raise SpecError(["must: one kind of constraint: link, exists, a property (essence, affiliation, human), "
                         "a name rule (name_matches, name_words_max, name_starts_with), states (states, "
                         "states_only, states_min, states_max, state_marked) or structure (exhibits, attributes, "
                         "operations, exhibits_only, consists_of, consists_only, is_a, instance_of), order "
                         "(before, after, first, last), flow (no_use_before_yield), transition (entered, left, "
                         "entered_only, left_only), OPD (shows, refined) or a name relation "
                         "(name_contains_name_of, name_starts_with_name_of, name_ends_with_name_of, "
                         "no_similar_name), shown_in or no_cycle"])
    if focus["kind"] == "link":
        raise SpecError(["for kind link only must_not: exist is supported by the templates"])
    if focus["kind"] == "model" and families[0] != "exists":
        raise SpecError(["for kind model the constraint is exists"])
    made = {"link": links, "exists": exists, "property": prop, "name": names, "states": states_rule,
            "structure": structure_rule, "order": order_rule, "flow": flow_rule, "transition": transition_rule,
            "opd": opd_rule, "name relation": name_relation, "shown": shown_rule,
            "cycle": cycle_rule}[families[0]](
        rid, focus, must, terms, severity)
    return finish(made, spec, focus, terms)


def finish(made: Compiled, spec: dict, focus: dict, terms: dict) -> Compiled:
    """What the whole spec says about suppression: OPD paragraphs, in-zooms, kinds of things, a condition has_not."""
    kinds, paragraphs, zoomed, place = set(), False, [], []

    def walk(node) -> None:
        nonlocal paragraphs
        if isinstance(node, dict):
            if isinstance(node.get("kind"), str):
                kinds.add(node["kind"])
            if "subprocess_of" in node:
                zoomed.extend(names_of(node["subprocess_of"]) or ())
            if "position" in node or node.get("parallel") is True:
                place.append(True)
            if isinstance(node.get("term"), str) and node["term"] in terms:
                kinds.add(terms[node["term"]]["kind"])
                paragraphs = paragraphs or "in" in terms[node["term"]]
            paragraphs = paragraphs or "in" in node or "shown_in" in node
            for value in node.values():
                walk(value)
        elif isinstance(node, (list, tuple)):
            for value in node:
                walk(value)

    walk(spec)
    made.needs_paragraphs, made.kinds = paragraphs or "opd" in kinds, frozenset(kinds)
    order = isinstance(spec.get("must"), dict) and any(k in spec["must"] for k in ORDER_RULES + FLOW_RULES)
    made.needs_zoom = tuple(dict.fromkeys(zoomed)) or (True if order or place else ())
    if "has_not" in focus and not made.absence:
        made.absence = True               # the link that excludes the thing may be in an unreadable sentence
    return made


def links(rid, focus, must, terms, severity) -> Compiled:
    problems = []
    unknown = sorted(set(must) - {"link", "min", "max", "with", "only"})
    if unknown:
        problems.append(f"must: unknown field(s) {', '.join(unknown)} (known: link, min, max, with, only)")
    k, kind = must["link"], focus["kind"]
    if kind not in ("process", "object"):
        problems.append("must link: counts the links of a process or an object (for kind process or object)")
    if kind in ("process", "object") and not counted(kind, k):
        problems.append(f"must link: {k!r} cannot be counted for {article(kind)} (possible: "
                        f"{', '.join(c for c in COUNTED if counted(kind, c))}; a change link is also an effect link)")
    if "with" in must and "only" in must:
        problems.append("must: either with or only, not both")
    if "only" in must and ("min" in must or "max" in must):
        problems.append("must: only has no min and max")
    if problems:
        raise SpecError(problems)
    other = other_kind(kind, k)
    lo, hi = bounds(must, problems) if "only" not in must else (None, None)
    picked = None
    for key in ("with", "only"):
        if key in must:
            try:                                  # in SPARQL "only" is a negation: no condition inside it
                picked = selector(must[key], f"must {key}", terms, implied=other,
                                  nested=key == "only" and k not in ROLE)
            except SpecError as e:
                problems += e.problems
    if problems:
        raise SpecError(problems)
    verb, noun = VERB[kind][k], picked or {"kind": other}
    who, kind_word = np(focus), kind.capitalize()
    if k not in ROLE:
        return sparql_links(rid, focus, must, k, other, picked, lo, hi, severity)
    path = role_path(kind, k)
    if "only" in must:
        reading = f"Every {who} {only_verb(verb)} {np(picked, plural=True)} ({k} link)."
        constraint = f"sh:property [ sh:path {path} ; sh:node [ {' ; '.join(core(picked))} ] ]"
        finding = f'{kind_word} "{{thing}}" {verb} {article(other)} that the rule does not allow'
        hint = f'Remove the {k} links of "{{thing}}" to other things than {esc(np(picked, plural=True))}.'
        return Compiled(node_shape(rid, focus, [constraint], reading, severity), reading,
                        f"{finding}; domain rule {rid}: {esc(lower_first(reading[:-1]))}.", hint, (), "link only")
    reading = f"Every {who} {verb} {quantity(lo, hi, noun)} ({k} link)."
    counts = (f"sh:minCount {lo} ; " if lo else "") + (f"sh:maxCount {hi} ; " if hi is not None else "")
    if picked:
        qualified = (f"sh:qualifiedMinCount {lo} ; " if lo else "") + \
                    (f"sh:qualifiedMaxCount {hi} ; " if hi is not None else "")
        constraint = f"sh:property [ sh:path {path} ; sh:qualifiedValueShape [ {' ; '.join(core(picked))} ] ; " \
                     f"{qualified.rstrip('; ')} ]"
    else:
        constraint = f"sh:property [ sh:path {path} ; {counts.rstrip('; ')} ]"
    one, many = esc(np(noun)), esc(np(noun, plural=True))
    if hi is None:
        finding = f"{verb} no {one}" if lo == 1 else f"{verb} fewer than {lo} {many}"
    elif lo is None:
        finding = f"{verb} at least one {one}" if hi == 0 else f"{verb} more than {number(hi, one, many)}"
    else:
        finding = f"has a number of {k} links outside the rule"
    if hi is None:
        example = SENTENCE[kind][k]
        if picked and len(picked.get("name", ())) == 1 and set(picked) - {"_from_term"} == {"kind", "name"}:
            example = example.replace("<Object>", esc(picked["name"][0])).replace("<Process>", esc(picked["name"][0]))
        hint = f'Add a sentence "{example}", or remove the {kind}.'
    elif lo is None:
        hint = f'Remove {k} links of "{{thing}}"' + ("." if hi == 0 else " until at most one remains." if hi == 1
                                                     else f" until at most {hi} remain.")
    else:
        hint = f'Add or remove {k} links of "{{thing}}".'
    message = f'{kind_word} "{{thing}}" {finding}; domain rule {rid}: {esc(lower_first(reading[:-1]))}.'
    return Compiled(node_shape(rid, focus, [constraint], reading, severity), reading, message, hint,
                    True if lo else (), "link count")


def sparql_links(rid, focus, must, k, other, picked, lo, hi, severity) -> Compiled:
    """A link count (or only) for links without a role property: change, invocation, exception (SPARQL)."""
    kind, label = focus["kind"], link_label(k)
    verb, noun = VERB[kind][k], picked or {"kind": other}
    who, kind_word = np(focus), kind.capitalize()
    where = "".join(f"            {p}\n" for p in sparql(focus, "this"))
    if "only" in must:
        found = sparql_link(kind, k, "this", "value", "this_k")
        query = (f"\n        SELECT DISTINCT $this ?value WHERE {{\n{where}            {found}\n"
                 f"            FILTER NOT EXISTS {{ {' '.join(sparql(picked, 'value'))} }}\n        }}")
        reading = f"Every {who} {only_verb(verb)} {np(picked, plural=True)} ({label})."
        return Compiled(sparql_shape(rid, focus, query, reading, severity), reading,
                        f'{kind_word} "{{thing}}" {verb} "{{value}}", which the rule does not allow; '
                        f"domain rule {rid}: {esc(lower_first(reading[:-1]))}.",
                        f'Remove the {label}s of "{{thing}}" to other things than {esc(np(picked, plural=True))}.',
                        (), "link only")
    found = sparql_link(kind, k, "this", "this_o", "this_k") + (
        " " + " ".join(sparql(picked, "this_o")) if picked else "")
    n = "COUNT(DISTINCT ?this_o)"
    cond = " || ".join(c for c in ((f"{n} < {lo}" if lo else ""), (f"{n} > {hi}" if hi is not None else "")) if c)
    query = (f"\n        SELECT $this ({n} AS ?value) WHERE {{\n{where}            OPTIONAL {{ {found} }}\n        }}\n"
             f"        GROUP BY $this\n        HAVING ({cond})")
    reading = f"Every {who} {verb} {quantity(lo, hi, noun)} ({label})."
    one, many = esc(np(noun)), esc(np(noun, plural=True))
    if hi is None:
        finding = f"{verb} no {one}" if lo == 1 else f"{verb} fewer than {lo} {many}"
        example = SENTENCE[kind][k]
        if picked and len(picked.get("name", ())) == 1 and set(picked) - {"_from_term"} == {"kind", "name"}:
            example = example.replace("<Object>", esc(picked["name"][0])).replace("<Process>", esc(picked["name"][0]))
        hint = f'Add a sentence "{example}", or remove the {kind}.'
    elif lo is None:
        finding = f"{verb} at least one {one}" if hi == 0 else f"{verb} more than {number(hi, one, many)}"
        hint = f'Remove {label}s of "{{thing}}"' + ("." if hi == 0 else f" until at most {hi} remain.")
    else:
        finding, hint = f"has a number of {label}s outside the rule", f'Add or remove {label}s of "{{thing}}".'
    return Compiled(sparql_shape(rid, focus, query, reading, severity), reading,
                    f'{kind_word} "{{thing}}" {finding}; domain rule {rid}: {esc(lower_first(reading[:-1]))}.', hint,
                    True if lo else (), "link count")


def order_rule(rid, focus, must, terms, severity) -> Compiled:
    """The order of subprocesses in an in-zoom (stepOrder; parallel subprocesses share it); silent outside a common
    in-zoom."""
    problems = []
    given = [k for k in ORDER_RULES if k in must]
    if len(given) != 1 or set(must) - set(ORDER_RULES):
        problems.append("must: one order constraint: before, after, first or last")
    if focus["kind"] != "process":
        problems.append("must order: for kind process (a subprocess of an in-zoom)")
    if problems:
        raise SpecError(problems)
    key, who = given[0], np(focus)
    other = None
    if key in ("before", "after"):
        target = {"kind": "process", **must[key]} if isinstance(must[key], dict) else must[key]
        other = selector(target, f"must {key}", terms, allowed=("process",))
    elif must[key] is not True:
        raise SpecError([f"must {key}: true"])
    compare = {"before": "?this_o >= ?this_vo", "after": "?this_o <= ?this_vo", "first": "?this_vo <= ?this_o",
               "last": "?this_vo >= ?this_o"}[key]
    where = "".join(f"            {p}\n" for p in sparql(focus, "this"))
    others = "".join(f"            {p}\n" for p in sparql(other, "value")) if other else ""
    query = (f"\n        SELECT DISTINCT $this ?value WHERE {{\n{where}"
             "            ?this opm:subprocessOf ?this_z ; opm:stepOrder ?this_o .\n"
             f"            ?value opm:subprocessOf ?this_z ; opm:stepOrder ?this_vo .\n{others}"
             f"            FILTER (?value != ?this && {compare})\n        }}")
    if other:
        reading = f"Every {who} comes {key} every {np(other)} of the same in-zoom."
        finding = f'Process "{{thing}}" does not come {key} "{{value}}" in their in-zoom'
    else:
        reading = f"Every {who} is the {key} subprocess of its in-zoom."
        finding = (f'Process "{{thing}}" is not the {key} subprocess: "{{value}}" comes '
                   f'{"before" if key == "first" else "after"} it or in parallel')
    return Compiled(sparql_shape(rid, focus, query, reading, severity), reading,
                    f"{finding}; domain rule {rid}: {esc(lower_first(reading[:-1]))}.",
                    'Change the order of the in-zoom ("... zooms into ..., in that sequence.").', (), "order")


def flow_rule(rid, focus, must, terms, severity) -> Compiled:
    """Objects in an in-zoom: a subprocess uses (consumption, instrument or agent link, not with the condition
    modifier) no object that a later or parallel subprocess of the same in-zoom yields; silent outside an in-zoom.
    An effect before a later yield is not counted: the norm reports it (Table 27, as a warning)."""
    problems = []
    if set(must) - set(FLOW_RULES):
        problems.append("must: no_use_before_yield alone")
    if focus["kind"] != "process":
        problems.append("must no_use_before_yield: for kind process (a subprocess of an in-zoom)")
    value = must.get("no_use_before_yield")
    uses = FLOW_USES if value is True else names_of(value) if value is not False else None
    if uses is None or not set(uses) <= set(FLOW_USES):
        note = " (an effect before a later yield: the norm reports it)" if uses and "effect" in uses else ""
        problems.append(f"must no_use_before_yield: true, or link kinds of {', '.join(FLOW_USES)}{note}")
    if problems:
        raise SpecError(problems)
    uses = tuple(k for k in FLOW_USES if k in uses)
    verbs = [VERB["process"][k] for k in uses]
    verb = verbs[0] if len(verbs) == 1 else ", ".join(verbs[:-1]) + " or " + verbs[-1]
    where = "".join(f"            {p}\n" for p in sparql(focus, "this"))
    classes = ", ".join(f"opm:{LINK_CLASS[k]}" for k in uses)
    query = (f"\n        SELECT DISTINCT $this ?value WHERE {{\n{where}"
             "            ?this opm:subprocessOf ?this_z ; opm:stepOrder ?this_o .\n"
             "            ?this_use opm:process ?this ; opm:object ?value ; a ?this_usek .\n"
             f"            FILTER (?this_usek IN ({classes}))\n"
             '            FILTER NOT EXISTS { ?this_use opm:modifier "condition" }\n'
             "            ?this_res a opm:ResultLink ; opm:object ?value ; opm:process ?this_maker .\n"
             "            ?this_maker opm:subprocessOf ?this_z ; opm:stepOrder ?this_makero .\n"
             "            FILTER (?this_maker != ?this && ?this_makero >= ?this_o)\n        }")
    reading = f"Every {np(focus)} {verb} no object that a later or parallel subprocess of its in-zoom yields."
    finding = (f'Process "{{thing}}" {verb if len(uses) == 1 else "uses"} "{{value}}", which a later or parallel '
               "subprocess of its in-zoom yields")
    hint = ('Put the subprocess that yields "{value}" before "{thing}" ("... zooms into ..., in that sequence."), '
            "or give the two objects different names.")
    return Compiled(sparql_shape(rid, focus, query, reading, severity), reading,
                    f"{finding}; domain rule {rid}: {esc(lower_first(reading[:-1]))}.", hint, (), "flow")


def linked(kind: str, k: str, var: str, other: str, tag: str) -> str:
    """Graph pattern: ?var (or a general of it, ISO 10.3.4.2) is linked to ?other by a link of kind k."""
    if k not in ROLE:
        return sparql_link(kind, k, var, other, tag)
    path = "|".join(f"opm:{r}" for r in ROLE[k])
    path, g = (f"({path})" if "|" in path else path), f"?{tag}_g"
    return f"?{var} opm:specializes* {g} . " + (f"?{other} {path} {g} ." if kind == "process"
                                                 else f"{g} {path} ?{other} .")


def compare_rule(rid, focus, must, terms, severity) -> Compiled:
    """Two numbers of the focus compared: things linked by two kinds of links (process, object), things of two
    selectors in the model (exists) or shown in an OPD (shows). One aggregate, no nested SELECT."""
    keys = [k for k in COMPARE if k in must]
    bases = [b for b in ("link", "exists", "shows") if b in must]
    if len(keys) != 1 or len(bases) != 1 or set(must) - set(keys) - set(bases):
        raise SpecError(["must: a comparison is link, exists or shows with one of " + ", ".join(COMPARE)
                         + " (no min, max, with, only)"])
    key, base = keys[0], bases[0]
    op, word, joint = COMPARE[key]
    kind, kind_word, problems = focus["kind"], focus["kind"].capitalize(), []
    if base == "link":
        k, k2 = must["link"], must[key]
        if kind not in ("process", "object"):
            problems.append(f"must link with {key}: for kind process or object")
        else:
            for x in (k, k2):
                if not isinstance(x, str) or not counted(kind, x):
                    problems.append(f"must: {x!r} cannot be counted for {article(kind)} (possible: "
                                    f"{', '.join(c for c in COUNTED if counted(kind, c))})")
        if problems:
            raise SpecError(problems)
        a, b = linked(kind, k, "this", "this_a", "this_ka"), linked(kind, k2, "this", "this_b", "this_kb")
        noun = np({"kind": other_kind(kind, k)}, plural=True)
        reading = (f"Every {np(focus)} {VERB[kind][k]} {word} {noun} {joint} it {VERB[kind][k2]} "
                   f"({link_label(k)}s and {link_label(k2)}s).")
        counted_as = (f"by {link_label(k)}s", f"by {link_label(k2)}s")
        finding = f'{kind_word} "{{thing}}" does not meet the rule'
        hint = f'Add or remove {link_label(k)}s or {link_label(k2)}s of "{{thing}}".'
        absence = True
    else:
        if base == "exists" and kind != "model":
            problems.append(f"must exists with {key}: for kind model")
        if base == "shows" and kind != "opd":
            problems.append(f"must shows with {key}: for kind opd")
        allowed = ("process", "object", "thing", "state", "opd") if base == "exists" else THING_KINDS
        picked = []
        for value, where in ((must[base], f"must {base}"), (must[key], f"must {key}")):
            value = {"kind": "thing", **value} if base == "shows" and isinstance(value, dict) else value
            try:
                picked.append(selector(value, where, terms, allowed=allowed))
            except SpecError as e:
                problems += e.problems
        if problems:
            raise SpecError(problems)
        a = " ".join(sparql(picked[0], "this_a")) + (" ?this_a opm:shownIn ?this ." if base == "shows" else "")
        b = " ".join(sparql(picked[1], "this_b")) + (" ?this_b opm:shownIn ?this ." if base == "shows" else "")
        many_a, many_b = np(picked[0], plural=True), np(picked[1], plural=True)
        if base == "exists":
            reading = f"The model contains {word} {many_a} {joint} {many_b}."
            finding = "The model does not meet the rule"
            hint = f"Add or remove {esc(many_a)} or {esc(many_b)}."
        else:
            reading = f"Every {np(focus)} shows {word} {many_a} {joint} {many_b}."
            finding = 'OPD "{opd}" does not meet the rule'
            hint = f'Change the {esc(many_a)} or {esc(many_b)} shown in "{{opd}}".'
        counted_as = (many_a, many_b)
        absence = "any"
    na, nb = "COUNT(DISTINCT ?this_a)", "COUNT(DISTINCT ?this_b)"
    value = f'CONCAT(STR({na}), {ttl(" " + counted_as[0] + ", ")}, STR({nb}), {ttl(" " + counted_as[1])})'
    where = "".join(f"            {p}\n" for p in sparql(focus, "this"))
    query = (f"\n        SELECT $this ({value} AS ?value) WHERE {{\n{where}"
             f"            OPTIONAL {{ {a} }}\n            OPTIONAL {{ {b} }}\n        }}\n"
             f"        GROUP BY $this\n        HAVING (!({na} {op} {nb}))")
    return Compiled(sparql_shape(rid, focus, query, reading, severity), reading,
                    f"{finding} ({{value}}); domain rule {rid}: {esc(lower_first(reading[:-1]))}.", hint, absence,
                    "compare")


def transition_rule(rid, focus, must, terms, severity) -> Compiled:
    """A declared state is entered / left by some process (of a selector), or only by processes of a selector."""
    problems = []
    given = [k for k in TRANSITION_RULES if k in must]
    if len(given) != 1 or set(must) - set(TRANSITION_RULES):
        problems.append("must: one of entered, left, entered_only, left_only")
    if focus["kind"] != "state":
        problems.append("must entered / left: for kind state (a declared state)")
    if problems:
        raise SpecError(problems)
    key = given[0]
    base, only, value = key.replace("_only", ""), key.endswith("_only"), must[key]
    procs = None
    if only or value is not True:
        if not isinstance(value, dict):
            raise SpecError([f"must {key}: " + ("a selector of processes" if only
                                                 else "true or a selector of processes")])
        procs = selector({"kind": "process", **value}, f"must {key}", terms, allowed=("process",), nested=only)
    link, how = TRANSITION[base]
    link = (link.replace("?LS", "?this_ls").replace("?L", "?this_l").replace("?S", "?this")
            .replace("?O", "?this_lo"))
    where = "".join(f"            {p}\n" for p in sparql(focus, "this"))
    to = "to" if base == "entered" else "from"
    if only:
        query = (f"\n        SELECT DISTINCT $this ?value WHERE {{\n{where}            {link}\n"
                 "            ?this_l opm:process ?value .\n"
                 f"            FILTER NOT EXISTS {{ {' '.join(sparql(procs, 'value'))} }}\n        }}")
        reading = f"Every {np(focus)} is {base} only by {np(procs, plural=True)} ({how})."
        finding = f'State "{{state}}" of "{{object}}" is {base} by "{{value}}", which the rule does not allow'
        hint = f'Let only {esc(np(procs, plural=True))} change "{{object}}" {to} "{{state}}".'
        absence = ()
    else:
        found = f"{link} ?this_l opm:process ?this_p ." + (" " + " ".join(sparql(procs, "this_p")) if procs else "")
        query = (f"\n        SELECT $this (COUNT(DISTINCT ?this_p) AS ?value) WHERE {{\n{where}"
                 f"            OPTIONAL {{ {found} }}\n        }}\n        GROUP BY $this\n"
                 "        HAVING (COUNT(DISTINCT ?this_p) < 1)")
        who = article(np(procs)) if procs else "at least one process"
        reading = f"Every {np(focus)} is {base} by {who} ({how})."
        finding = f'State "{{state}}" of "{{object}}" is {base} by no {esc(np(procs)) if procs else "process"}'
        made = ('"<Process> changes {object} from <state> to {state}." or "<Process> yields {state} {object}."'
                if base == "entered" else
                '"<Process> changes {object} from {state} to <state>." or "<Process> consumes {state} {object}."')
        hint = f"Add a sentence {made}, or remove the state."
        absence = True
    return Compiled(sparql_shape(rid, focus, query, reading, severity), reading,
                    f"{finding}; domain rule {rid}: {esc(lower_first(reading[:-1]))}.", hint, absence, "transition")


def opd_rule(rid, focus, must, terms, severity) -> Compiled:
    """What an OPD shows (shows), and whether a thing is refined (refined)."""
    problems = []
    if "shows" in must and "refined" in must:
        raise SpecError(["must: either shows or refined"])
    who, kind_word = np(focus), focus["kind"].capitalize()
    if "refined" in must:
        if set(must) - {"refined"}:
            problems.append("must refined: no other fields")
        if focus["kind"] not in THING_KINDS:
            problems.append("must refined: for kind process, object or thing")
        if must["refined"] not in ("in-zoomed", "unfolded", "any"):
            problems.append(f"must refined: in-zoomed, unfolded or any, not {must['refined']!r}")
        if problems:
            raise SpecError(problems)
        how = must["refined"]
        if how == "any":
            constraint = "sh:property [ sh:path [ sh:inversePath opm:refines ] ; sh:minCount 1 ]"
            said, hint = "refined (in-zoomed or unfolded)", "Refine it: in-zoom or unfold it in an OPD of its own."
        else:
            cls, kind = REFINED[how]
            constraint = (f"sh:property [ sh:path [ sh:inversePath opm:refines ] ; sh:qualifiedValueShape [ sh:or ( "
                          f"[ sh:class {cls} ] [ sh:property [ sh:path opm:kind ; sh:hasValue {ttl(kind)} ] ] ) ] ; "
                          "sh:qualifiedMinCount 1 ]")
            said = how
            hint = ('In-zoom it ("{thing} zooms into ..., in that sequence.").' if how == "in-zoomed"
                    else "Unfold it in an OPD of its own.")
        reading = f"Every {who} is {said}."
        return Compiled(node_shape(rid, focus, [constraint], reading, severity), reading,
                        f'{kind_word} "{{thing}}" is not {how if how != "any" else "refined"}; domain rule {rid}: '
                        f"{esc(lower_first(reading[:-1]))}.", hint, True, "opd")
    if set(must) - {"shows", "min", "max"}:
        problems.append("must shows: only min and max beside it")
    if focus["kind"] != "opd":
        problems.append("must shows: for kind opd")
    if problems:
        raise SpecError(problems)
    shown = {"kind": "thing", **must["shows"]} if isinstance(must["shows"], dict) else must["shows"]
    picked = selector(shown, "must shows", terms, allowed=THING_KINDS)
    lo, hi = bounds(must, problems)
    if problems:
        raise SpecError(problems)
    qualified = (f"sh:qualifiedMinCount {lo} ; " if lo else "") + (f"sh:qualifiedMaxCount {hi} ; " if hi is not None
                                                                   else "")
    constraint = (f"sh:property [ sh:path [ sh:inversePath opm:shownIn ] ; sh:qualifiedValueShape [ "
                  f"{' ; '.join(core(picked))} ] ; {qualified.rstrip('; ')} ]")
    reading = f"Every {who} shows {quantity(lo, hi, picked)}."
    one, many = esc(np(picked)), esc(np(picked, plural=True))
    if hi is None:
        finding = f"shows no {one}" if lo == 1 else f"shows fewer than {lo} {many}"
        hint = 'Add the things to "{opd}".'
    elif lo is None:
        finding = f"shows {esc(article(np(picked)))}" if hi == 0 else f"shows more than {number(hi, one, many)}"
        hint = 'Move things of "{opd}" to a refinement OPD.'
    else:
        finding, hint = f"shows a number of {many} outside the rule", 'Change the things shown in "{opd}".'
    return Compiled(node_shape(rid, focus, [constraint], reading, severity), reading,
                    f'OPD "{{opd}}" {finding}; domain rule {rid}: {esc(lower_first(reading[:-1]))}.', hint,
                    True if lo else (), "opd")


def shown_rule(rid, focus, must, terms, severity) -> Compiled:
    """A thing is shown in each of the listed OPDs, or in the parent OPD of every OPD it is shown in."""
    problems = []
    if set(must) - {"shown_in"}:
        problems.append("must shown_in: no other fields")
    if focus["kind"] not in THING_KINDS:
        problems.append("must shown_in: for kind process, object or thing")
    value = must["shown_in"]
    labels = None if value == "parent" else names_of(value)
    if value != "parent" and labels is None:
        problems.append("must shown_in: an OPD label (SD, SD1, …), a list of labels, or parent")
    if problems:
        raise SpecError(problems)
    who, kind_word = np(focus), focus["kind"].capitalize()
    where = "".join(f"            {p}\n" for p in sparql(focus, "this"))
    if labels:
        found = (f"            ?this_d opm:label ?value . FILTER (?value IN ({', '.join(ttl(x) for x in labels)}))\n"
                 "            FILTER NOT EXISTS { ?this opm:shownIn ?this_d }\n")
        reading = f"Every {who} is shown in {and_list(labels).replace(chr(34), '')}."
    else:
        found = ("            ?this opm:shownIn ?this_c . ?this_c opm:parentOPD ?value .\n"
                 "            FILTER NOT EXISTS { ?this opm:shownIn ?value }\n")
        reading = f"Every {who} is shown also in the parent OPD of every OPD it is shown in."
    query = f"\n        SELECT DISTINCT $this ?value WHERE {{\n{where}{found}        }}"
    return Compiled(sparql_shape(rid, focus, query, reading, severity), reading,
                    f'{kind_word} "{{thing}}" is not shown in {{value}}; domain rule {rid}: '
                    f"{esc(lower_first(reading[:-1]))}.",
                    'Write a sentence with "{thing}" in the paragraph of {value} as well.', True, "opd")


def cycle_rule(rid, focus, must, terms, severity) -> Compiled:
    """A process on a cycle of invocation links through other processes (2 to 5 processes); a process invoking
    itself (a loop) is not counted. Each process of a cycle is reported, with the process it invokes next."""
    problems = []
    if set(must) - {"no_cycle"} or must["no_cycle"] != "invocation":
        problems.append("must no_cycle: invocation, alone")
    if focus["kind"] != "process":
        problems.append("must no_cycle: for kind process")
    if problems:
        raise SpecError(problems)

    def step(a: str, b: str, tag: str) -> str:
        return f"?this_{tag} a opm:InvocationLink ; opm:source ?{a} ; opm:target ?{b} ."

    chains = []
    for n in range(2, 6):                         # this -> value -> c2 -> ... -> this
        nodes = ["this", "value"] + [f"this_c{i}" for i in range(2, n)] + ["this"]
        chains.append("{ " + " ".join(step(nodes[i], nodes[i + 1], f"l{i}") for i in range(n)) + " }")
    where = "".join(f"            {p}\n" for p in sparql(focus, "this"))
    query = (f"\n        SELECT DISTINCT $this ?value WHERE {{\n{where}"
             f"            {' UNION '.join(chains)}\n            FILTER (?value != ?this)\n        }}")
    who = np(focus)
    reading = (f"Every {who} is on no cycle of invocation links through other processes (2 to 5 processes; a "
               "process that invokes itself is not counted).")
    return Compiled(sparql_shape(rid, focus, query, reading, severity), reading,
                    f'Process "{{thing}}" invokes "{{value}}", which leads back to it by invocation links; domain rule '
                    f"{rid}: {esc(lower_first(reading[:-1]))}.",
                    "Remove an invocation link of the cycle, or join the processes.", (), "cycle")


def exists(rid, focus, must, terms, severity) -> Compiled:
    problems = []
    unknown = sorted(set(must) - {"exists", "min", "max"})
    if unknown:
        problems.append(f"must: unknown field(s) {', '.join(unknown)} (known: exists, min, max)")
    if focus["kind"] != "model":
        problems.append("must exists: only for kind model (the model contains …)")
    lo, hi = bounds(must, problems)
    try:
        picked = selector(must["exists"], "must exists", terms, allowed=("process", "object", "thing", "state", "opd"))
    except SpecError as e:
        raise SpecError(problems + e.problems) from None
    if problems:
        raise SpecError(problems)
    reading = f"The model contains {quantity(lo, hi, picked)}."
    n = "COUNT(DISTINCT ?x)"
    cond = " || ".join(c for c in ((f"{n} < {lo}" if lo else ""), (f"{n} > {hi}" if hi is not None else "")) if c)
    # one aggregate over the model node, no nested SELECT (SHACL: a sub-query must select the pre-bound $this)
    query = (f"\n        SELECT $this ({n} AS ?value) WHERE {{\n"
             "            $this a opm:Model .\n            OPTIONAL {\n"
             + "".join(f"                {p}\n" for p in sparql(picked, "x"))
             + f"            }}\n        }}\n        GROUP BY $this\n        HAVING ({cond})")
    shape = (f'dom:{rid} a sh:NodeShape ; opm:rule "{rid}" ;\n    sh:targetClass opm:Model ;\n'
             f"    sh:sparql [ sh:prefixes opms:prefixes ; sh:select {ttl_long(query)} ] ;\n"
             f"    sh:severity {({'E': 'sh:Violation', 'W': 'sh:Warning', 'I': 'sh:Info'})[severity]} ; "
             f"sh:message {ttl(reading)} .\n")
    one, many = esc(np(picked)), esc(np(picked, plural=True))
    if hi is None:
        finding = f"The model has no {one}" if lo == 1 else f"The model has fewer than {lo} {many}"
        single = picked.get("name", ())
        hint = (f'Add the {picked["kind"]} "{esc(single[0])}" to the model.' if len(single) == 1
                else f"Add {esc(article(np(picked)))} to the model.")
    elif lo is None:
        finding = (f"The model has {esc(article(np(picked)))}" if hi == 0
                   else f"The model has more than {number(hi, one, many)}")
        hint = f"Remove {many} from the model" + ("." if hi == 0 else f" until at most {hi} remain.")
    else:
        finding = f"The number of {many} in the model is outside the rule"
        hint = f"Add or remove {many}."
    absence = (picked.get("name") or "any") if lo else ()
    return Compiled(shape, reading, f"{finding}; domain rule {rid}: {esc(lower_first(reading[:-1]))}.", hint, absence,
                    "exists")


def forbid(rid, focus, severity) -> Compiled:
    if focus["kind"] == "model":
        raise SpecError(["must_not exist: not for kind model"])
    reading = f"No {np(focus)} is allowed."
    constraint = f"sh:not [ {' ; '.join(core(focus))} ]"
    sev = {"E": "sh:Violation", "W": "sh:Warning", "I": "sh:Info"}[severity]
    shape = (f'dom:{rid} a sh:NodeShape ; opm:rule "{rid}" ;\n    sh:targetClass {class_of(focus)} ;\n'
             f"    {constraint} ;\n    sh:severity {sev} ; sh:message {ttl(reading)} .\n")
    if focus["kind"] == "link":
        finding, hint = 'Not allowed: "{sentence}"', "Remove the sentence, or model it with another kind of link."
    elif focus["kind"] == "state":
        finding, hint = 'State "{state}" of "{object}" is not allowed', 'Remove the state "{state}" of "{object}".'
    elif focus["kind"] == "opd":
        finding, hint = 'OPD "{opd}" is not allowed', 'Remove the OPD "{opd}".'
    else:
        finding, hint = f'{focus["kind"].capitalize()} "{{thing}}" is not allowed', 'Remove "{thing}" from the model.'
    return Compiled(shape, reading, f"{finding}; domain rule {rid}: {esc(lower_first(reading[:-1]))}.", hint, (),
                    "forbid")


def prop(rid, focus, must, terms, severity) -> Compiled:
    problems = []
    unknown = sorted(set(must) - {"essence", "affiliation", "human"})
    if unknown:
        problems.append(f"must: unknown field(s) {', '.join(unknown)} (known: essence, affiliation, human)")
    if "human" in must and set(must) & {"essence", "affiliation"}:
        problems.append("must: human is a constraint of its own (not with essence or affiliation)")
    if focus["kind"] not in ("process", "object", "thing"):
        problems.append("must essence / affiliation / human: for kind process, object or thing")
    if problems:
        raise SpecError(problems)
    try:
        wanted = selector({"kind": focus["kind"], **must}, "must", terms)
    except SpecError as e:
        raise SpecError(e.problems) from None
    who, kind_word = np(focus), focus["kind"].capitalize()
    constraints = core({k: v for k, v in wanted.items() if k != "kind"} | {"kind": focus["kind"]}, with_class=False)
    if "human" in must:
        reading = f"Every {who} is {'a human' if must['human'] else 'not a human'}."
        finding = f'{kind_word} "{{thing}}" is {"not a human" if must["human"] else "a human"}'
        hint = ('Give "{thing}" in the list of humans (--humans), or change the model.' if must["human"] else
                'Leave "{thing}" out of the list of humans, or change the model.')
        absence = ()
    else:
        values = [must[k] for k in ("essence", "affiliation") if k in must]
        reading = f"Every {who} is {' and '.join(values)}."
        finding = f'{kind_word} "{{thing}}" is not {" and ".join(values)}'
        hint = "State it: " + " and ".join(f'"{{thing}} is {v}."' for v in values)
        absence = True                    # the property may be stated in an unreadable sentence
    return Compiled(node_shape(rid, focus, constraints, reading, severity), reading,
                    f"{finding}; domain rule {rid}: {esc(lower_first(reading[:-1]))}.", hint, absence, "property")


def states_rule(rid, focus, must, terms, severity) -> Compiled:
    """The states of an object or a thing (SPARQL: an attribute has the values of the attribute of the same name of
    the generals and classes of its exhibitor, as in the rule OPM-9-036 of the norm)."""
    problems = []
    given = [k for k in STATE_RULES if k in must]
    unknown = sorted(set(must) - set(STATE_RULES))
    if unknown:
        problems.append(f"must: unknown field(s) {', '.join(unknown)} (known: {', '.join(STATE_RULES)})")
    if not (len(given) == 1 or set(given) == {"states_min", "states_max"}):
        problems.append("must: one state constraint: states, states_only, states_min / states_max or state_marked")
    if focus["kind"] not in ("object", "thing"):
        problems.append("must states: for kind object or thing (an attribute is a thing)")
    if problems:
        raise SpecError(problems)
    key = "count" if given[0] in ("states_min", "states_max") else given[0]
    listed, lo, hi, mark = (), None, None, None
    if key in ("states", "states_only"):
        listed = names_of(must[key])
        if listed is None:
            problems.append(f"must {key}: a state name or a list of names")
    elif key == "count":
        lo = count(must.get("states_min"), "states_min", problems)
        hi = count(must.get("states_max"), "states_max", problems)
        if lo is not None and hi is not None and lo > hi:
            problems.append(f"states_min {lo} is greater than states_max {hi}")
        if not lo and hi is None:
            problems.append("states_min 0 without states_max sets no limit")
        lo = lo or None
    elif must[key] not in MARKS:
        problems.append(f"must state_marked: initial, final or default, not {must[key]!r}")
    else:
        mark = must[key]
    if problems:
        raise SpecError(problems)
    who, kind_word = np(focus), focus["kind"].capitalize()
    states = f"{states_of('this', 'this_s')}"
    select, tail = "SELECT $this", ""
    if key == "states":
        branches = " UNION ".join(f"{{ BIND ({ttl(n)} AS ?value) }}" for n in listed)
        select, body = "SELECT $this ?value", (f"{branches}\n            FILTER NOT EXISTS {{ {states} "
                                                "?this_s opm:name ?value . }")
        reading = f"Every {who} has the state{'s' if len(listed) > 1 else ''} {and_list(listed)}."
        finding = f'{kind_word} "{{thing}}" has no state "{{value}}"'
        hint = 'Add it to the states of "{thing}" ("{thing} can be ... or {value}.").'
        absence = True
    elif key == "states_only":
        select = "SELECT DISTINCT $this ?value"
        body = f"{states} ?this_s opm:name ?value .\n            FILTER (?value NOT IN ({', '.join(map(ttl, listed))}))"
        reading = f"Every {who} has no states other than {quoted(listed)}."
        finding = f'{kind_word} "{{thing}}" has the state "{{value}}", which the rule does not allow'
        hint = f"Use only the states {esc(quoted(listed))}."
        absence = ()
    elif key == "count":
        n = "COUNT(DISTINCT ?this_state)"
        select, body = f"SELECT $this ({n} AS ?value)", f"OPTIONAL {{ {states} ?this_s opm:name ?this_state . }}"
        cond = " || ".join(c for c in ((f"{n} < {lo}" if lo else ""), (f"{n} > {hi}" if hi is not None else "")) if c)
        tail = f"\n        GROUP BY $this\n        HAVING ({cond})"
        reading = f"Every {who} has {quantity(lo, hi, {'kind': 'state'})}."
        finding = f'The number of states of {focus["kind"]} "{{thing}}" is {{value}}'
        hint = ('Declare more states of "{thing}".' if hi is None else 'Remove states of "{thing}".' if lo is None
                else 'Change the states of "{thing}".')
        absence = True if lo else ()
    else:
        body = f"FILTER NOT EXISTS {{ {states} ?this_s opm:{MARKS[mark]} true . }}"
        reading = f"Every {who} has {article(mark)} state."
        finding = f'{kind_word} "{{thing}}" has no {mark} state'
        hint = f'Mark one of its states: "State ... of {{thing}} is {mark}."'
        absence = True
    where = "".join(f"            {p}\n" for p in sparql(focus, "this"))
    query = f"\n        {select} WHERE {{\n{where}            {body}\n        }}{tail}"
    sev = {"E": "sh:Violation", "W": "sh:Warning", "I": "sh:Info"}[severity]
    shape = (f'dom:{rid} a sh:NodeShape ; opm:rule "{rid}" ;\n    sh:targetClass {class_of(focus)} ;\n'
             f"    sh:sparql [ sh:prefixes opms:prefixes ; sh:select {ttl_long(query)} ] ;\n"
             f"    sh:severity {sev} ; sh:message {ttl(reading)} .\n")
    return Compiled(shape, reading, f"{finding}; domain rule {rid}: {esc(lower_first(reading[:-1]))}.", hint, absence,
                    "states")


def sparql_shape(rid: str, focus: dict, query: str, reading: str, severity: str) -> str:
    """A shape whose one constraint is the SPARQL query (a result = a violation at $this)."""
    sev = {"E": "sh:Violation", "W": "sh:Warning", "I": "sh:Info"}[severity]
    return (f'dom:{rid} a sh:NodeShape ; opm:rule "{rid}" ;\n    sh:targetClass {class_of(focus)} ;\n'
            f"    sh:sparql [ sh:prefixes opms:prefixes ; sh:select {ttl_long(query)} ] ;\n"
            f"    sh:severity {sev} ; sh:message {ttl(reading)} .\n")


def structure_rule(rid, focus, must, terms, severity) -> Compiled:
    """Features, parts, generals and classes of a thing, with what it inherits (ISO 10.3.4.2)."""
    problems = []
    given = [k for k in STRUCTURE_RULES if k in must]
    groups = [g for g in (set(FEATURE_KEYS), {"exhibits_only"}, {"consists_of", "min", "max"}, {"consists_only"},
                          {"is_a"}, {"instance_of"}) if set(must) & g & set(STRUCTURE_RULES)]
    unknown = sorted(set(must) - set(STRUCTURE_RULES) - ({"min", "max"} if "consists_of" in must else set()))
    if unknown:
        problems.append(f"must: unknown field(s) {', '.join(unknown)} (known: {', '.join(STRUCTURE_RULES)})")
    if len(groups) != 1:
        problems.append("must: one structure constraint: exhibits / attributes / operations, exhibits_only, "
                        "consists_of, consists_only, is_a or instance_of")
    if focus["kind"] not in THING_KINDS:
        problems.append("must structure: for kind process, object or thing")
    if problems:
        raise SpecError(problems)
    who, kind_word = np(focus), focus["kind"].capitalize()
    where = "".join(f"            {p}\n" for p in sparql(focus, "this"))

    def listed(key) -> tuple:
        values = names_of(must[key])
        if values is None:
            raise SpecError([f"must {key}: a name or a list of names"])
        return values

    def text(finding: str, reading: str, hint: str | None, absence, shape: str) -> Compiled:
        return Compiled(shape, reading, f"{finding}; domain rule {rid}: {esc(lower_first(reading[:-1]))}.", hint,
                        absence, "structure")

    if set(given) <= set(FEATURE_KEYS):           # the features it must have; each missing one is a result
        wanted = [(n, FEATURE_KEYS[k], (f'the {FEATURE_KEYS[k]} "{n}"' if FEATURE_KEYS[k] else f'"{n}"'))
                  for k in FEATURE_KEYS if k in must for n in listed(k)]
        branches = " UNION ".join(f"{{ BIND ({ttl(n)} AS ?this_wanted) BIND ({ttl(role or '')} AS ?this_role) "
                                  f"BIND ({ttl(shown)} AS ?value) }}" for n, role, shown in wanted)
        body = (f"{branches}\n            FILTER NOT EXISTS {{ ?this {ANCESTORS} ?this_fx . ?this_fx opm:hasFeature "
                "?this_f . ?this_f opm:featureName ?this_wanted . OPTIONAL { ?this_fl opm:source ?this_fx ; "
                'opm:target ?this_f ; opm:featureRole ?this_fr } FILTER (?this_role = "" || ?this_fr = ?this_role) }')
        phrases = [(f"exhibits {and_list(listed(k))}" if k == "exhibits" else
                    f"exhibits the {FEATURE_KEYS[k]}{'s' if len(listed(k)) > 1 else ''} {and_list(listed(k))}")
                   for k in FEATURE_KEYS if k in must]
        reading = f"Every {who} {' and '.join(phrases)}."
        query = f"\n        SELECT $this ?value WHERE {{\n{where}            {body}\n        }}"
        return text(f'{kind_word} "{{thing}}" does not exhibit {{value}}', reading,
                    'Add it to an exhibition sentence of "{thing}" ("{thing} exhibits ...").', True,
                    sparql_shape(rid, focus, query, reading, severity))
    key = given[0]
    if key in ("exhibits_only", "consists_only"):  # each other feature or part is a result
        allowed = listed(key)
        found = (f"?this {ANCESTORS} ?this_fx . ?this_fx opm:hasFeature ?this_f . ?this_f opm:featureName ?value ."
                 if key == "exhibits_only" else f"{parts_of('this', 'this_p')} ?this_p opm:name ?value .")
        query = (f"\n        SELECT DISTINCT $this ?value WHERE {{\n{where}            {found}\n"
                 f"            FILTER (?value NOT IN ({', '.join(map(ttl, allowed))}))\n        }}")
        noun, verb = ("features", "exhibits") if key == "exhibits_only" else ("parts", "consists of")
        reading = f"Every {who} {verb} no {noun} other than {quoted(allowed)}."
        return text(f'{kind_word} "{{thing}}" {verb} "{{value}}", which the rule does not allow', reading,
                    f"Use only the {noun} {esc(quoted(allowed))}.", (), sparql_shape(rid, focus, query, reading,
                                                                                         severity))
    if key in ("is_a", "instance_of"):            # SHACL Core, the same paths as the selector fields
        values = listed(key)
        constraints = core({"kind": focus["kind"], key: values}, with_class=False)
        reading = (f"Every {who} is {quoted(values)} or a specialization of it." if key == "is_a"
                   else f"Every {who} is an instance of {quoted(values)}.")
        finding = (f'{kind_word} "{{thing}}" is not {esc(quoted(values))} or a specialization of it' if key == "is_a"
                   else f'{kind_word} "{{thing}}" is not an instance of {esc(quoted(values))}')
        hint = (f'Add a generalization sentence ("{{thing}} is {esc(article(values[0]))}.").' if key == "is_a" else
                f'Add a classification sentence ("{{thing}} is an instance of {esc(values[0])}.").')
        return text(finding, reading, hint, True, node_shape(rid, focus, constraints, reading, severity))
    part = {"kind": "thing", **must["consists_of"]} if isinstance(must["consists_of"], dict) else must["consists_of"]
    picked = selector(part, "must consists_of", terms, allowed=THING_KINDS)
    lo, hi = bounds(must, problems)
    if problems:
        raise SpecError(problems)
    qualified = (f"sh:qualifiedMinCount {lo} ; " if lo else "") + (f"sh:qualifiedMaxCount {hi} ; " if hi is not None
                                                                   else "")
    constraint = (f"sh:property [ sh:path {PARTS} ; sh:qualifiedValueShape [ {' ; '.join(core(picked))} ] ; "
                  f"{qualified.rstrip('; ')} ]")
    reading = f"Every {who} consists of {quantity(lo, hi, picked)}."
    one, many = esc(np(picked)), esc(np(picked, plural=True))
    if hi is None:
        finding = f"consists of no {one}" if lo == 1 else f"consists of fewer than {lo} {many}"
        hint = 'Add the part to an aggregation sentence of "{thing}" ("{thing} consists of ...").'
    elif lo is None:
        finding = (f"consists of {esc(article(np(picked)))}" if hi == 0
                   else f"consists of more than {number(hi, one, many)}")
        hint = 'Remove parts of "{thing}".'
    else:
        finding, hint = "has a number of parts outside the rule", 'Add or remove parts of "{thing}".'
    return text(f'{kind_word} "{{thing}}" {finding}', reading, hint, True if lo else (),
                node_shape(rid, focus, [constraint], reading, severity))


def names(rid, focus, must, terms, severity) -> Compiled:
    problems = []
    given = [k for k in NAME_RULES if k in must]
    unknown = sorted(set(must) - set(NAME_RULES))
    if unknown or len(given) != 1:
        problems.append(f"must: one name rule: {', '.join(NAME_RULES)}")
    if focus["kind"] not in ("process", "object", "thing", "state"):
        problems.append("must name rule: for kind process, object, thing or state")
    if problems:
        raise SpecError(problems)
    key, value = given[0], must[given[0]]
    who, kind_word = np(focus), focus["kind"].capitalize()
    named = "{state}" if focus["kind"] == "state" else "{thing}"     # the placeholder validate.context fills
    if key == "name_matches":
        problems += regex_problems(value, "must name_matches")
        pattern = whole(value) if not problems else ""
        reading = f'The name of every {who} matches "{value}" (the whole name).'
        finding = f'The name "{named}" does not match the pattern'
    elif key == "name_words_max":
        n = count(value, "must name_words_max", problems, least=1)
        pattern = rf"^\S+(?:\s+\S+){{0,{n - 1}}}$" if n else ""
        reading = f"The name of every {who} has at most {number(n or 0, 'word', 'words')}."
        finding = f'The name "{named}" has more than {number(n or 0, "word", "words")}'
    else:
        if not isinstance(value, list) or not value or not all(isinstance(w, str) and w.strip() for w in value):
            problems.append("must name_starts_with: a list of words")
            value = ["x"]
        pattern = "^(?:" + "|".join(re.escape(w.strip()) for w in value) + r")(?:\s|$)"
        reading = (f'The name of every {who} starts with the word "{value[0]}".' if len(value) == 1 else
                   f"The name of every {who} starts with one of the words "
                   f"{', '.join(chr(34) + w + chr(34) for w in value)}.")
        finding = f'The name "{named}" does not start with one of the listed words'
    if problems:
        raise SpecError(problems)
    constraint = f"sh:property [ sh:path opm:name ; sh:minCount 1 ; sh:pattern {ttl(pattern)} ]"
    return Compiled(node_shape(rid, focus, [constraint], reading, severity), reading,
                    f"{finding}; domain rule {rid}: {esc(lower_first(reading[:-1]))}.",
                    f'Rename "{named}" ({kind_word.lower()}).', (), "name")


def name_relation(rid, focus, must, terms, severity) -> Compiled:
    """The name of the focus against the name of a related thing (contains, starts with, ends with; letter case
    ignored; a feature by its own name), or against the names of the other things of its kind (no_similar_name)."""
    keys = [k for k in (*NAME_RELATIONS, "no_similar_name") if k in must]
    problems = []
    if len(keys) != 1 or set(must) - set(keys):
        problems.append(f"must: one of {', '.join((*NAME_RELATIONS, 'no_similar_name'))}, alone")
    kind = focus["kind"]
    if kind not in THING_KINDS:
        problems.append("must name relation: for kind process, object or thing")
    if problems:
        raise SpecError(problems)
    key, value = keys[0], must[keys[0]]
    who, kind_word = np(focus), kind.capitalize()
    where = "".join(f"            {p}\n" for p in sparql(focus, "this"))
    own = ("            ?this opm:name ?this_nm . OPTIONAL { ?this opm:featureName ?this_fn }\n"
           "            BIND (COALESCE(?this_fn, ?this_nm) AS ?this_raw) BIND (LCASE(?this_raw) AS ?this_n)\n")
    if key == "no_similar_name":
        ways = tuple(SIMILAR) if value is True else names_of(value)
        if ways is None or not set(ways) <= set(SIMILAR):
            raise SpecError(["must no_similar_name: true, final_s, case or a list of them"])
        tests = []
        if "final_s" in ways:
            tests.append('?this_on = CONCAT(?this_n, "s") || ?this_on = CONCAT(?this_n, "es")')
        if "case" in ways:
            tests.append("(?this_on = ?this_n && STR(?this_raw) < STR(?this_oraw))")
        query = (f"\n        SELECT DISTINCT $this ?value WHERE {{\n{where}{own}"
                 f"            ?value a {class_of(focus)} ; opm:name ?this_onm . "
                 "OPTIONAL { ?value opm:featureName ?this_ofn }\n"
                 "            BIND (COALESCE(?this_ofn, ?this_onm) AS ?this_oraw)\n"
                 "            BIND (LCASE(?this_oraw) AS ?this_on)\n"
                 f"            FILTER (?value != ?this && ({' || '.join(tests)}))\n        }}")
        what = " or ".join(SIMILAR[w] for w in SIMILAR if w in ways)
        reading = f"The name of every {who} differs from the name of every other {NOUN[kind][0]} by more than {what}."
        finding = f'The name of "{{thing}}" differs from "{{value}}" only by {what}'
        hint, absence = "Rename one of them, or write one name if they are the same thing.", ()
    else:
        func, verb, base = NAME_RELATIONS[key]
        if isinstance(value, dict) and set(value) == {"link"}:
            k = value["link"]
            if kind not in ("process", "object") or not counted(kind, k):
                raise SpecError([f"must {key}: link: a link of a process or an object that can be counted"])
            related = linked(kind, k, "this", "this_r", "this_rk")
            phrase = f"{article(np({'kind': other_kind(kind, k)}))} it {VERB[kind][k]}"
        elif isinstance(value, str) and value in RELATED:
            related, phrase = RELATED[value]          # only things that have one are checked
            where += f"            FILTER EXISTS {{ {related.replace('?this_r', '?this_r0')} }}\n"
        else:
            raise SpecError([f"must {key}: {{link: K}}, {', '.join(RELATED)}"])
        query = (f"\n        SELECT $this WHERE {{\n{where}{own}"
                 f"            FILTER NOT EXISTS {{ {related} ?this_r opm:name ?this_rn . "
                 f"FILTER ({func}(?this_n, LCASE(?this_rn))) }}\n        }}")
        reading = f"The name of every {who} {verb} the name of {phrase}."
        finding = f'The name of "{{thing}}" does not {base} the name of {phrase}'
        hint, absence = f'Rename "{{thing}}" ({kind_word.lower()}).', True
    return Compiled(sparql_shape(rid, focus, query, reading, severity), reading,
                    f"{finding}; domain rule {rid}: {esc(lower_first(reading[:-1]))}.", hint, absence, "name")


def term_problems(terms) -> tuple:
    """The terms of a set checked: (name -> selector, problems)."""
    if terms is None:
        return {}, []
    if not isinstance(terms, dict):
        return {}, ["terms: a mapping of names to selectors"]
    out, problems = {}, []
    for name, sel in terms.items():
        if not isinstance(name, str) or not re.fullmatch(r"[A-Za-z][\w -]*", name):
            problems.append(f"terms: {name!r} is not a name (letters, digits, spaces, - and _)")
            continue
        if isinstance(sel, dict) and "term" in sel:
            problems.append(f'terms: {name}: a term cannot use another term')
            continue
        try:
            out[name] = {k: v for k, v in selector(sel, f"terms: {name}", {}).items() if k != "_from_term"}
        except SpecError as e:
            problems += e.problems
    return out, problems
