"""Test of domain rule sets: the checks on load, every template (testy/domena/sablony.txt), the example set,
suppression, the command line, and that the reports of the norm are the same with a set and without.

Usage: python testy/test_domena.py [--reference]   (--reference: the norm compared on all 18 references)
"""
import copy
import json
import os
import re
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "testy"))
sys.stdout.reconfigure(encoding="utf-8")
from opmvalid import domena, validate  # noqa: E402
from pripady_sablon import humans_of, model_text, template_cases  # noqa: E402
from test_neplatne import cases  # noqa: E402

SAMPLE = ROOT / "domeny" / "knihovna.yaml"
VALID = (ROOT / "testy" / "ukazka_platny.opl").read_text(encoding="utf-8")
ok = bad = 0


def expect(name, cond, info=""):
    global ok, bad
    ok += bool(cond)
    bad += not cond
    print(f"{'ok ' if cond else 'BAD'} {name}{'' if cond else '  ' + str(info)[:600]}")


def cli(*args):
    r = subprocess.run([sys.executable, "-m", "opmvalid", *args], cwd=ROOT, capture_output=True, text=True,
                       encoding="utf-8")
    return r.returncode, r.stdout, r.stderr


def mine(report, code=None):
    return [e for e in report["entries"] if e["domain"] and (code is None or e["code"] == code)]


def unfilled(report):
    return [e for e in report["entries"] if "…" in e["message"] or "…" in (e["hint"] or "")]


DOMAIN_CODE = re.compile(r"[A-Z][A-Z0-9]*-\d+")


def norm_part(report, sets):
    """The entries of the norm and of the validator; from the I entries "not checked" the codes of the domain
    rules are left out (they list the suppressed rules of both)."""
    codes = {r.id for s in sets for r in s.rules}

    def drop(mo):
        return "(" + ", ".join(x for x in mo.group(1).split(", ") if x not in codes) + ")"

    out = []
    for e in report["entries"]:
        if e["domain"]:
            continue
        if e["code"] == "NOT-CHECKED":
            m = re.sub(r"\(([^()]*)\)", drop, e["message"])
            m = re.sub(r" Domain rules that need (them|it) were not checked either \(\)\.", "", m)
            if "()" in m:
                continue                              # only domain rules were suppressed
            e = {**e, "message": m}
        out.append(e)
    return out


tmp = Path(tempfile.mkdtemp(prefix="opm_domena_"))


def write_set(case: str, data, name: str = "tst") -> Path:
    d = tmp / case
    d.mkdir(parents=True, exist_ok=True)
    p = d / f"{name}.yaml"
    p.write_text(data if isinstance(data, str) else yaml.safe_dump(data, sort_keys=False, allow_unicode=True),
                 encoding="utf-8")
    return p


def load_error(path) -> str:
    try:
        domena.load(path)
    except domena.DomainError as e:
        return str(e)
    return ""


# ---------------------------------------------------------------- the example set
s = domena.load(SAMPLE)
expect("example set loads: knihovna, prefix LIB, 4 rules (3 specs, 1 shape)",
       (s.name, s.prefix, [(r.id, r.template) for r in s.rules]) == (
           "knihovna", "LIB", [("LIB-001", "link count"), ("LIB-002", "exists"), ("LIB-003", "forbid"),
                               ("LIB-004", None)]), (s.name, s.prefix, [(r.id, r.template) for r in s.rules]))
expect("loading the unchanged file again gives the same object", domena.load(SAMPLE) is s)
shapes, rule_of = s.shapes("iso")
expect("every shape node of the set maps to its rule",
       set(rule_of.values()) == {"LIB-001", "LIB-002", "LIB-003", "LIB-004"} and all(
           rule_of.get(n) for n in shapes.subjects(domena.OPM.rule, None)), sorted(set(rule_of.values())))
expect("opm:profile added from the rule (both)",
       {str(o) for o in shapes.objects(None, domena.OPM.profile)} == {"both"})

# ---------------------------------------------------------------- rejected sets (checks on load)
SHAPE = ('dom:TST-001 a sh:NodeShape ; opm:rule "TST-001" ;\n'
         '    sh:targetClass opm:Process ;\n'
         '    sh:property [ sh:path [ sh:inversePath opm:yieldedBy ] ; sh:minCount 1 ] .\n')


def sparql(query: str) -> str:
    return ('dom:TST-001 a sh:NodeShape ; opm:rule "TST-001" ;\n    sh:targetClass opm:Process ;\n'
            f'    sh:sparql [ sh:prefixes opms:prefixes ; sh:select """{query}""" ] .\n')


RULE = {"id": "TST-001", "text": "Every process must yield something.", "shape": SHAPE,
        "message": 'Process "{process}" yields nothing.',
        "tests": [{"ok": "Lending consumes Book.\nLending yields Loan Record.\n"},
                  {"fail": "Lending consumes Book.\nLending affects Catalog System.\n", "findings": 1}]}
SET = {"domain": "tst", "prefix": "TST", "ontology": 1, "rules": [RULE]}
SPEC = {"for": {"kind": "process"}, "must": {"link": "result", "min": 1}}


def variant(set_change=None, **rule_change):
    d = copy.deepcopy(SET)
    for k, v in rule_change.items():
        if v is None:
            d["rules"][0].pop(k, None)
        else:
            d["rules"][0][k] = v
    if set_change:
        set_change(d)
    return d


def spec(**fields):
    """The minimal set with its rule written as the spec given (for, must, must_not)."""
    return variant(shape=None, spec=fields)


GOOD = [
    ("minimal set with a SHACL Core rule", variant()),
    ("SPARQL rule; a literal containing the word Values is not VALUES",
     variant(shape=sparql('SELECT $this WHERE { FILTER NOT EXISTS { ?o opm:yieldedBy $this } '
                          'FILTER NOT EXISTS { $this opm:name "Values" } }'))),
    ("SPARQL with its own PREFIX of the ontology",
     variant(shape=sparql('PREFIX o: <https://example.org/opm#>\nSELECT $this WHERE { $this o:name ?n }'))),
    ("profile opcloud, severity W, disabled, absence list, needs_paragraphs",
     variant(profile="opcloud", severity="W", enabled=False, absence=["Lending"], needs_paragraphs=True)),
    ("a set without rules", variant(lambda d: d.update(rules=[]))),
    ("spec rule without message and tests", variant(shape=None, message=None, tests=None, spec=SPEC)),
    ("spec rule with its reading, own message and hint",
     variant(shape=None, spec=SPEC, reading="Every process yields at least one object (result link).",
             message='"{process}" yields nothing.', hint="Add a result link.")),
    ("spec rule with a term", variant(lambda d: d.update(terms={"Record": {"kind": "object",
                                                                          "name_matches": ".* Record"}}),
                                      shape=None, spec={"for": {"kind": "object", "term": "Record"},
                                                        "must": {"link": "result"}})),
]
for label, data in GOOD:
    err = load_error(write_set("good_" + re.sub(r"\W+", "_", label)[:40], data))
    expect(f"loads: {label}", not err, err)

BAD = [
    ("not a mapping", "- a\n- b\n", "a YAML mapping"),
    ("not valid YAML", "domain: tst\nrules: [\n", "not valid YAML"),
    ("unknown field of the set", variant(lambda d: d.update(colour="red")), "unknown field(s) colour"),
    ("name of the set differs from the file", variant(lambda d: d.update(domain="other")), "the file is named"),
    ("reserved prefix OPM", variant(lambda d: d.update(prefix="OPM")), "OPM is reserved"),
    ("prefix in lower case", variant(lambda d: d.update(prefix="tst")), "prefix of the rule codes"),
    ("other version of the RDF form", variant(lambda d: d.update(ontology=2)), "ontology: is 2"),
    ("rules not a list", variant(lambda d: d.update(rules={"a": 1})), "rules: must be a list"),
    ("unknown field of a rule", variant(colour="red"), "unknown field(s) colour"),
    ("code with another prefix", variant(id="XYZ-001"), "the code must be TST-<number>"),
    ("code used twice", variant(lambda d: d["rules"].append(copy.deepcopy(d["rules"][0]))), "used by another rule"),
    ("no sentence", variant(text=None), "text: the sentence of the rule is required"),
    ("spec and shape", variant(spec={"for": {"kind": "process"}}), "not both"),
    ("neither spec nor shape", variant(shape=None), "a rule needs spec (a template) or shape"),
    ("reading at a rule with a shape", variant(reading="Every process yields."), "reading: is written by"),
    ("severity X", variant(severity="X"), "severity: E, W or I"),
    ("profile other", variant(profile="other"), "profile: both, iso or opcloud"),
    ("enabled not a boolean", variant(enabled="yes"), "enabled: true or false"),
    ("no message", variant(message=None), "message: the text of the report is required"),
    ("unknown placeholder", variant(message='Process "{proces}" yields nothing.'), "unknown placeholder(s) {proces}"),
    ("broken braces", variant(hint="Add {process yields"), "not a valid text with placeholders"),
    ("absence not a list", variant(absence="Returning"), "absence: true"),
    ("needs_paragraphs not a boolean", variant(needs_paragraphs="yes"), "needs_paragraphs: true or false"),
    ("no tests", variant(tests=None), "needs tests"),
    ("only a passing test", variant(tests=[RULE["tests"][0]]), "fails (fail) is needed"),
    ("only a failing test", variant(tests=[RULE["tests"][1]]), "passes (ok) is needed"),
    ("failing test without findings", variant(tests=[RULE["tests"][0], {"fail": "Lending consumes Book.\n"}]),
     "findings: how many"),
    ("test with ok and fail", variant(tests=[{"ok": "A", "fail": "B", "findings": 1}]), "exactly one of ok and fail"),
    ("shape not valid Turtle", variant(shape='dom:TST-001 a sh:NodeShape ; opm:rule'), "not valid Turtle"),
    ("shape with a blank node only", variant(shape='[] a sh:NodeShape ; opm:rule "TST-001" ; '
                                                   'sh:targetClass opm:Process .'), "defines no node of the set"),
    ("shape adds to a shape of the norm", variant(shape=SHAPE + 'opms:OPM-9-001 sh:deactivated true .\n'),
     "nodes outside the namespace of the set (dom:): opms:OPM-9-001"),
    ("shape adds to the ontology", variant(shape=SHAPE + 'opm:Process sh:property [ sh:path opm:name ; '
                                                         'sh:minCount 1 ] .\n'), "outside the namespace"),
    ("opm:rule of another code", variant(shape=SHAPE.replace('"TST-001"', '"TST-002"')),
     'must carry opm:rule "TST-001" (has TST-002)'),
    ("node of the set without opm:rule", variant(shape=SHAPE + 'dom:Helper a sh:NodeShape .\n'),
     'dom:Helper must carry opm:rule "TST-001"'),
    ("opm:profile other than the rule", variant(shape=SHAPE.replace(" ;\n    sh:target", ' ; opm:profile "iso" ;\n'
                                                                                         "    sh:target", 1)),
     "has opm:profile iso, the rule has profile both"),
    ("not valid SHACL (sh:minCount text)", variant(shape=SHAPE.replace("sh:minCount 1", 'sh:minCount "x"')),
     "not valid SHACL"),
    ("SHACL rule (Advanced Features)", variant(shape=SHAPE.replace(" .\n", ' ;\n    sh:rule [ a sh:SPARQLRule ; '
                                                                         'sh:construct "CONSTRUCT {} WHERE {}" ] .\n')),
     "SHACL rules (Advanced Features) is not allowed"),
    ("SPARQL with VALUES", variant(shape=sparql("SELECT $this WHERE { VALUES ?v { 1 } $this opm:name ?n }")),
     "VALUES is not allowed"),
    ("SPARQL with MINUS", variant(shape=sparql("SELECT $this WHERE { $this opm:name ?n MINUS { $this opm:essence "
                                               "?e } }")), "MINUS is not allowed"),
    ("SPARQL with SERVICE", variant(shape=sparql("SELECT $this WHERE { SERVICE <http://example.org/s> { $this "
                                                 "opm:name ?n } }")), "SERVICE is not allowed"),
    ("SPARQL that does not parse", variant(shape=sparql("SELECT $this WHERE { $this opm:name ?n ")),
     "the query does not parse"),
    ("SPARQL CONSTRUCT in sh:select", variant(shape=sparql("CONSTRUCT { $this opm:name ?n } WHERE { $this "
                                                           "opm:name ?n }")), "needs a SELECT query, not CONSTRUCT"),
    ("SPARQL with an undeclared prefix", variant(shape=sparql("SELECT $this WHERE { $this rdfs:label ?n }")),
     "prefix(es) rdfs: not declared"),
    ("term not in the ontology (Core)", variant(shape=SHAPE.replace("opm:yieldedBy", "opm:yieldBy")),
     "terms not declared in the ontology (opmvalid/ontologie.ttl): opm:yieldBy"),
    ("term not in the ontology (SPARQL)", variant(shape=sparql("SELECT $this WHERE { $this opm:nam ?n }")),
     "terms not declared in the ontology (opmvalid/ontologie.ttl): opm:nam"),
    ("term not in the ontology (full IRI in SPARQL)",
     variant(shape=sparql("SELECT $this WHERE { $this <https://example.org/opm#label2> ?n }")), "opm:label2"),
    ("spec without must", spec(**{"for": {"kind": "process"}}), "exactly one of must and must_not"),
    ("spec with must and must_not", spec(**{"for": {"kind": "process"}, "must": {"link": "result"},
                                            "must_not": "exist"}), "exactly one of must and must_not"),
    ("spec without for", spec(must={"link": "result"}), "for: who the rule is about is required"),
    ("spec with an unknown field", spec(**SPEC, when=1), "spec: unknown field(s) when"),
    ("selector without kind", spec(**{"for": {"name": "Lending"}, "must": {"link": "result"}}),
     "for: kind is required"),
    ("selector with an unknown field",
     spec(**{"for": {"kind": "process", "colour": "red"}, "must": {"link": "result"}}),
     "for: unknown field(s) colour"),
    ("selector with a field no template supports",
     spec(**{"for": {"kind": "link", "source": "Lending"}, "must_not": "exist"}),
     "source not supported by the templates"),
    ("a link count for an OPD", spec(**{"for": {"kind": "opd"}, "must": {"link": "result"}}),
     "counts the links of a process or an object"),
    ("link count of a thing", spec(**{"for": {"kind": "thing"}, "must": {"link": "result"}}),
     "counts the links of a process or an object"),
    ("count of tagged links", spec(**{"for": {"kind": "process"}, "must": {"link": "tagged"}}),
     "'tagged' cannot be counted for a process"),
    ("count of invocation links of an object", spec(**{"for": {"kind": "object"}, "must": {"link": "invocation"}}),
     "'invocation' cannot be counted for an object"),
    ("with and only", spec(**{"for": {"kind": "process"},
                              "must": {"link": "result", "with": {"name": "A"}, "only": {"name": "B"}}}),
     "either with or only"),
    ("only with min", spec(**{"for": {"kind": "process"}, "must": {"link": "result", "only": {"name": "A"},
                                                                   "min": 1}}), "only has no min and max"),
    ("min greater than max", spec(**{"for": {"kind": "process"}, "must": {"link": "result", "min": 3, "max": 1}}),
     "min 3 is greater than max 1"),
    ("min not a number", spec(**{"for": {"kind": "process"}, "must": {"link": "result", "min": "one"}}),
     "min: a whole number"),
    ("min 0 without max", spec(**{"for": {"kind": "process"}, "must": {"link": "result", "min": 0}}),
     "min 0 without max sets no limit"),
    ("with of the wrong kind",
     spec(**{"for": {"kind": "process"}, "must": {"link": "result", "with": {"kind": "process"}}}),
     "this end of the link is an object"),
    ("kind model with a name",
     spec(**{"for": {"kind": "model", "name": "X"}, "must": {"exists": {"kind": "process"}}}),
     "kind model has no other fields"),
    ("exists for a process", spec(**{"for": {"kind": "process"}, "must": {"exists": {"kind": "object"}}}),
     "exists: only for kind model"),
    ("link count for the model", spec(**{"for": {"kind": "model"}, "must": {"link": "result"}}),
     "for kind model the constraint is exists"),
    ("exists without kind", spec(**{"for": {"kind": "model"}, "must": {"exists": {"name": "Returning"}}}),
     "must exists: kind is required"),
    ("exists of links", spec(**{"for": {"kind": "model"}, "must": {"exists": {"kind": "link"}}}),
     "kind 'link' is not possible here"),
    ("unknown term", spec(**{"for": {"kind": "object", "term": "Recrd"}, "must": {"link": "result"}}),
     'term: "Recrd" is not a term of the set'),
    ("term of another kind",
     variant(lambda d: d.update(terms={"Record": {"kind": "object"}}), shape=None,
             spec={"for": {"kind": "process", "term": "Record"}, "must": {"link": "result"}}),
     'the term "Record" is of kind object'),
    ("term using a term",
     variant(lambda d: d.update(terms={"A": {"kind": "object"}, "B": {"kind": "object", "term": "A"}})),
     "a term cannot use another term"),
    ("invalid regular expression",
     spec(**{"for": {"kind": "process", "name_matches": "(["}, "must": {"link": "result"}}),
     "not a valid regular expression"),
    ("human for a process", spec(**{"for": {"kind": "process", "human": True}, "must": {"link": "result"}}),
     "human: only for objects"),
    ("essence with a wrong value", spec(**{"for": {"kind": "process"}, "must": {"essence": "solid"}}),
     "essence: physical or informatical"),
    ("link field for a process",
     spec(**{"for": {"kind": "process", "link": "result"}, "must": {"link": "result"}}),
     "link only for kind link"),
    ("object end of a structural link",
     spec(**{"for": {"kind": "link", "link": "aggregation", "object": {"name": "A"}}, "must_not": "exist"}),
     "only for procedural links"),
    ("end of the wrong kind",
     spec(**{"for": {"kind": "link", "link": "result", "object": {"kind": "process"}}, "must_not": "exist"}),
     "this end of the link is an object"),
    ("must_not other than exist", spec(**{"for": {"kind": "process"}, "must_not": {"link": "result"}}),
     "must_not: only exist"),
    ("two kinds of constraint",
     spec(**{"for": {"kind": "process"}, "must": {"link": "result", "essence": "physical"}}),
     "one kind of constraint"),
    ("a rule about links with must", spec(**{"for": {"kind": "link"}, "must": {"essence": "physical"}}),
     "for kind link only must_not: exist"),
    ("name_words_max 0", spec(**{"for": {"kind": "process"}, "must": {"name_words_max": 0}}),
     "a whole number of 1 or more"),
    ("name_starts_with empty", spec(**{"for": {"kind": "process"}, "must": {"name_starts_with": []}}),
     "a list of words"),
    ("reading that does not agree with the spec", variant(shape=None, spec=SPEC, reading="Every process yields."),
     "reading: does not agree with the spec"),
    ("absence at a rule with a spec", variant(shape=None, spec=SPEC, absence=True),
     "for a rule with a spec the program sets it"),
    ("a link condition for a thing",
     spec(**{"for": {"kind": "thing", "has": {"link": "result"}}, "must": {"name_words_max": 2}}),
     "a link condition only for kind process or object"),
    ("a state condition for a process",
     spec(**{"for": {"kind": "process", "has": {"states_min": 1}}, "must": {"link": "result"}}),
     "a state condition only for kind object or thing"),
    ("states for a process", spec(**{"for": {"kind": "process"}, "must": {"states": ["draft"]}}),
     "must states: for kind object or thing"),
    ("two state constraints", spec(**{"for": {"kind": "object"}, "must": {"states": ["a"], "state_marked": "initial"}}),
     "one state constraint"),
    ("state_marked with a wrong value", spec(**{"for": {"kind": "object"}, "must": {"state_marked": "first"}}),
     "state_marked: initial, final or default"),
    ("states_min greater than states_max",
     spec(**{"for": {"kind": "object"}, "must": {"states_min": 3, "states_max": 1}}),
     "states_min 3 is greater than states_max 1"),
    ("states_min 0 alone", spec(**{"for": {"kind": "object"}, "must": {"states_min": 0}}),
     "states_min 0 without states_max sets no limit"),
    ("a state name that is a number, not a text", spec(**{"for": {"kind": "object"}, "must": {"states": [3]}}),
     "must states: a state name or a list of names"),
    ("of for a process", spec(**{"for": {"kind": "process", "of": {"name": "Book"}}, "must": {"link": "result"}}),
     "of only for kind state"),
    ("initial that is not a boolean", spec(**{"for": {"kind": "state", "initial": "yes"}, "must_not": "exist"}),
     "initial: true or false"),
    ("of a process", spec(**{"for": {"kind": "state", "of": {"kind": "process"}}, "must_not": "exist"}),
     "kind 'process' is not possible here"),
    ("a property rule for a state", spec(**{"for": {"kind": "state"}, "must": {"essence": "physical"}}),
     "for kind process, object or thing"),
    ("a link count for a state", spec(**{"for": {"kind": "state"}, "must": {"link": "result"}}),
     "counts the links of a process or an object"),
    ("two structure constraints",
     spec(**{"for": {"kind": "thing"}, "must": {"exhibits": ["Owner"], "consists_of": {"name": "Engine"}}}),
     "one structure constraint"),
    ("a structure constraint for a state", spec(**{"for": {"kind": "state"}, "must": {"exhibits": ["Owner"]}}),
     "must structure: for kind process, object or thing"),
    ("exhibits with a number, not a name", spec(**{"for": {"kind": "thing"}, "must": {"exhibits": [1]}}),
     "must exhibits: a name or a list of names"),
    ("consists_of with min greater than max",
     spec(**{"for": {"kind": "thing"}, "must": {"consists_of": {"name": "Engine"}, "min": 3, "max": 1}}),
     "min 3 is greater than max 1"),
    ("a part that is a link", spec(**{"for": {"kind": "thing"}, "must": {"consists_of": {"kind": "link"}}}),
     "kind 'link' is not possible here"),
    ("a structure condition for a state",
     spec(**{"for": {"kind": "state", "has": {"exhibits": ["Owner"]}}, "must_not": "exist"}),
     "a structure condition only for kind process, object or thing"),
    ("order for an object", spec(**{"for": {"kind": "object"}, "must": {"before": {"name": "Checking"}}}),
     "must order: for kind process"),
    ("two order constraints", spec(**{"for": {"kind": "process"}, "must": {"before": {"name": "A"}, "last": True}}),
     "one order constraint"),
    ("first that is not true", spec(**{"for": {"kind": "process"}, "must": {"first": False}}), "must first: true"),
    ("before an object", spec(**{"for": {"kind": "process"}, "must": {"before": {"kind": "object"}}}),
     "kind 'object' is not possible here"),
    ("no_use_before_yield for an object", spec(**{"for": {"kind": "object"}, "must": {"no_use_before_yield": True}}),
     "must no_use_before_yield: for kind process"),
    ("no_use_before_yield with an effect",
     spec(**{"for": {"kind": "process"}, "must": {"no_use_before_yield": ["consumption", "effect"]}}),
     "an effect before a later yield: the norm reports it"),
    ("no_use_before_yield false", spec(**{"for": {"kind": "process"}, "must": {"no_use_before_yield": False}}),
     "must no_use_before_yield: true, or link kinds of consumption, instrument, agent"),
    ("no_use_before_yield with min", spec(**{"for": {"kind": "process"}, "must": {"no_use_before_yield": True,
                                                                                  "min": 1}}),
     "must: no_use_before_yield alone"),
    ("shows for a process", spec(**{"for": {"kind": "process"}, "must": {"shows": {"kind": "thing"}}}),
     "must shows: for kind opd"),
    ("refined with a wrong value", spec(**{"for": {"kind": "process"}, "must": {"refined": "zoomed"}}),
     "must refined: in-zoomed, unfolded or any"),
    ("refined for an OPD", spec(**{"for": {"kind": "opd"}, "must": {"refined": "any"}}),
     "must refined: for kind process, object or thing"),
    ("an OPD with an essence", spec(**{"for": {"kind": "opd", "essence": "physical"}, "must_not": "exist"}),
     "kind opd has only name"),
    ("refinement with a wrong value", spec(**{"for": {"kind": "opd", "refinement": "zooming"}, "must_not": "exist"}),
     "refinement: in-zooming, unfolding or any"),
    ("refinement for a process", spec(**{"for": {"kind": "process", "refinement": "any"}, "must_not": "exist"}),
     "refinement: in-zooming, unfolding or any, only for kind opd"),
    ("subprocess_of for an object", spec(**{"for": {"kind": "object", "subprocess_of": "Admitting"},
                                            "must_not": "exist"}), "subprocess_of: only for kind process"),
    ("shown_in for an OPD", spec(**{"for": {"kind": "opd"}, "must": {"shown_in": "SD"}}),
     "must shown_in: for kind process, object or thing"),
    ("shown_in with a number", spec(**{"for": {"kind": "object"}, "must": {"shown_in": 1}}),
     "must shown_in: an OPD label (SD, SD1, …), a list of labels, or parent"),
    ("no_cycle of results", spec(**{"for": {"kind": "process"}, "must": {"no_cycle": "result"}}),
     "must no_cycle: invocation, alone"),
    ("no_cycle for an object", spec(**{"for": {"kind": "object"}, "must": {"no_cycle": "invocation"}}),
     "must no_cycle: for kind process"),
    ("a name relation for a state", spec(**{"for": {"kind": "state"}, "must": {"name_contains_name_of": "whole"}}),
     "must name relation: for kind process, object or thing"),
    ("a name relation to an unknown thing", spec(**{"for": {"kind": "thing"},
                                                     "must": {"name_starts_with_name_of": "owner"}}),
     "must name_starts_with_name_of: {link: K}, exhibitor, whole, general"),
    ("a name relation by a link for a thing", spec(**{"for": {"kind": "thing"},
                                                       "must": {"name_contains_name_of": {"link": "result"}}}),
     "link: a link of a process or an object that can be counted"),
    ("no_similar_name with a wrong value", spec(**{"for": {"kind": "object"}, "must": {"no_similar_name": "plural"}}),
     "must no_similar_name: true, final_s, case or a list of them"),
    ("feature for a state", spec(**{"for": {"kind": "state", "feature": True}, "must_not": "exist"}),
     "feature: true, false, attribute or operation, only for kind process, object or thing"),
    ("a comparison with min", spec(**{"for": {"kind": "process"}, "must": {"link": "consumption",
                                                                         "more_than": "result", "min": 1}}),
     "a comparison is link, exists or shows with one of more_than"),
    ("two comparisons", spec(**{"for": {"kind": "process"}, "must": {"link": "consumption", "more_than": "result",
                                                                     "fewer_than": "agent"}}),
     "a comparison is link, exists or shows"),
    ("a link comparison for the model", spec(**{"for": {"kind": "model"}, "must": {"link": "consumption",
                                                                                   "more_than": "result"}}),
     "must link with more_than: for kind process or object"),
    ("a link comparison with a link that cannot be counted",
     spec(**{"for": {"kind": "object"}, "must": {"link": "consumption", "more_than": "invocation"}}),
     "'invocation' cannot be counted for an object"),
    ("exists compared for a process", spec(**{"for": {"kind": "process"}, "must": {"exists": {"kind": "object"},
                                                                                   "more_than": {"kind": "process"}}}),
     "must exists with more_than: for kind model"),
    ("entered for an object", spec(**{"for": {"kind": "object"}, "must": {"entered": True}}),
     "must entered / left: for kind state"),
    ("entered that is not true or a selector", spec(**{"for": {"kind": "state"}, "must": {"entered": "Approving"}}),
     "must entered: true or a selector of processes"),
    ("left_only true", spec(**{"for": {"kind": "state"}, "must": {"left_only": True}}),
     "must left_only: a selector of processes"),
    ("entered_only with a condition", spec(**{"for": {"kind": "state"},
                                              "must": {"entered_only": {"has": {"link": "agent"}}}}),
     "a condition inside a condition is not supported"),
    ("position for an object", spec(**{"for": {"kind": "object", "position": "first"}, "must_not": "exist"}),
     "position: first or last, only for kind process"),
    ("position with a wrong value", spec(**{"for": {"kind": "process", "position": "middle"}, "must_not": "exist"}),
     "position: first or last, only for kind process"),
    ("parallel that is not true or false", spec(**{"for": {"kind": "process", "parallel": "yes"},
                                                   "must_not": "exist"}),
     "parallel: true or false, only for kind process"),
    ("parallel true inside a condition",
     spec(**{"for": {"kind": "object", "has": {"link": "consumption", "with": {"parallel": True}}},
             "must": {"link": "result"}}), "parallel: true is not supported inside a condition"),
    ("leaf for a process", spec(**{"for": {"kind": "process", "leaf": True}, "must_not": "exist"}),
     "leaf: true or false, only for kind opd"),
    ("only with a condition for links counted in SPARQL",
     spec(**{"for": {"kind": "process"}, "must": {"link": "invocation", "only": {"has": {"link": "result"}}}}),
     "a condition inside a condition is not supported"),
    ("two structure conditions in one",
     spec(**{"for": {"kind": "thing", "has": {"exhibits": ["Owner"], "consists_of": {"name": "Engine"}}},
             "must_not": "exist"}), "one structure condition"),
    ("a condition inside a condition",
     spec(**{"for": {"kind": "process", "has": {"link": "consumption", "with": {"has": {"link": "agent"}}}},
             "must": {"link": "result"}}), "a condition inside a condition is not supported"),
    ("has with a link that cannot be counted",
     spec(**{"for": {"kind": "process", "has": {"link": "tagged"}}, "must": {"link": "result"}}),
     "is not possible in a condition of a process"),
    ("has_not with min", spec(**{"for": {"kind": "process", "has_not": {"link": "agent", "min": 2}},
                                 "must": {"link": "result"}}), "has_not has no min"),
    ("has that is not a mapping", spec(**{"for": {"kind": "process", "has": "agent"}, "must": {"link": "result"}}),
     "a link condition"),
    ("in with leaf and a label", spec(**{"for": {"kind": "process", "in": ["leaf", "SD"]}, "must": {"link": "result"}}),
     "in: either leaf or OPD labels"),
    ("is_a for a link", spec(**{"for": {"kind": "link", "is_a": "Order"}, "must_not": "exist"}),
     "is_a: only for kind process, object or thing"),
    ("modifier with a wrong value", spec(**{"for": {"kind": "link", "modifier": "trigger"}, "must_not": "exist"}),
     "modifier: event, condition or none"),
    ("state of a structural link", spec(**{"for": {"kind": "link", "link": "aggregation", "state": "new"},
                                           "must_not": "exist"}), "state: only for procedural links"),
    ("state for a process", spec(**{"for": {"kind": "process", "state": "new"}, "must_not": "exist"}),
     "state only for kind link"),
    ("a shape the engine cannot run (a nested SELECT without $this)",
     variant(shape=sparql("SELECT $this WHERE { { SELECT ?x WHERE { ?x opm:name ?n } } $this opm:name ?m }")),
     "the SHACL engine cannot run it"),
]
for label, data, want in BAD:
    err = load_error(write_set("bad_" + re.sub(r"\W+", "_", label)[:40], data))
    expect(f"rejected: {label}", want in err, err or "loaded")
err = load_error(tmp / "missing.yaml")
expect("rejected: missing file", "cannot read the file" in err, err)

# ---------------------------------------------------------------- templates (testy/domena/sablony.txt)
families = set()
for i, c in enumerate(template_cases(), 1):
    data = {"domain": "tst", "prefix": "TST", "ontology": 1,
            "rules": [{"id": "TST-001", "text": "A rule.", "spec": c["spec"]}]}
    if c["terms"]:
        data["terms"] = c["terms"]
    label = f"template (sablony.txt:{c['line']})"
    try:
        tset = domena.load(write_set(f"template_{i}", data))
    except domena.DomainError as e:
        expect(f"{label} loads", False, e)
        continue
    rule = tset.rules[0]
    families.add(rule.template)
    problems = [] if c["reading"] == rule.reading else [f"reading {rule.reading!r}"]
    if not ({m["n"] for m in c["models"]} & {0} and any(m["n"] for m in c["models"])):
        problems.append("needs a model with 0 reports and one with more")
    for m in c["models"]:
        r = validate.check(model_text(m), m["opts"].get("profile", "iso"), humans_of(m),
                           domain=[tset])
        got = len(mine(r, "TST-001"))
        norm = [e["code"] for e in r["entries"] if not e["domain"] and e["severity"] in "EW"]
        if got != m["n"] or norm or unfilled(r):
            problems.append(f"model {m['lines'][0]!r}...: {got} reports (want {m['n']})"
                            + (f", norm {norm}" if norm else "") + (", unfilled" if unfilled(r) else ""))
    expect(f"{label} [{rule.template}] {rule.reading}", not problems, problems)
expect("every template family has cases",
       families >= {"link count", "link only", "exists", "forbid", "property", "name"}, sorted(families))

# ---------------------------------------------------------------- the example set on the example model
with_set = validate.check(VALID, domain=[s])
without = validate.check(VALID)
got = [(e["code"], e["severity"], e["line"]) for e in mine(with_set)]
want = [("LIB-002", "E", None), ("LIB-003", "W", 5), ("LIB-001", "E", 11), ("LIB-003", "W", 12), ("LIB-003", "W", 14)]
expect("example: the domain entries of the set (code, severity, line)", got == want, got)
expect("example: domain entries carry the set, no ISO clause",
       all(e["domain"] == "knihovna" and e["iso"] is None for e in mine(with_set)))
expect("example: messages and hints filled", not unfilled(with_set), unfilled(with_set))
expect("example: report names the sets", with_set["domains"] == ["knihovna"] and without["domains"] == [],
       (with_set["domains"], without["domains"]))
expect("example: errors and warnings = norm + domain",
       with_set["errors"] == without["errors"] + 2 and with_set["warnings"] == without["warnings"] + 3,
       (with_set["errors"], with_set["warnings"], without["errors"], without["warnings"]))
expect("example: without a set no entry has a domain", all(e["domain"] is None for e in without["entries"]))
expect("domain=None and domain=[] are the same as no argument",
       validate.check(VALID, domain=None) == without == validate.check(VALID, domain=[]))
text = validate.format_text(with_set)
expect("text report: [domain knihovna] and the set in the summary",
       "[domain knihovna]  Fix: Add a sentence \"Checking yields <Object>.\"" in text
       and text.rstrip().endswith("(profile iso, domain knihovna)"), text[-400:])
expect("text report without a set: summary as before", validate.format_text(without).rstrip().endswith(
    "(profile iso)") and "domain" not in validate.format_text(without))

# ---------------------------------------------------------------- suppression
BOOK = "Lending consumes Book.\nLending yields Loan Record.\n"
r1 = validate.check(BOOK, domain=[s])
r2 = validate.check(BOOK + "Returning yields Receipt with chance 0,7.\n", domain=[s])
expect("missing fact (absence list): LIB-002 reported when Returning is missing", len(mine(r1, "LIB-002")) == 1)
expect("missing fact (absence list): LIB-002 not reported when Returning is in an unreadable sentence, I lists it",
       not mine(r2, "LIB-002") and any(e["code"] == "NOT-CHECKED" and "LIB-002" in e["message"]
                                       for e in r2["entries"]), [(e["code"], e["message"][:90]) for e in r2["entries"]])
NOYIELD = "Lending consumes Book.\nLending affects Catalog System.\n"
r1 = validate.check(NOYIELD, domain=[s])
r2 = validate.check(NOYIELD + "Lending yields Loan Record with chance 0,7.\n", domain=[s])
expect("missing fact (absence true): LIB-001 reported for Lending", len(mine(r1, "LIB-001")) == 1)
expect("missing fact (absence true): not reported when Lending is in an unreadable sentence",
       not mine(r2, "LIB-001") and any("LIB-001" in e["message"] for e in r2["entries"] if e["code"] == "NOT-CHECKED"))
anything = domena.load(write_set("absence_any", spec(**{"for": {"kind": "model"},
                                                        "must": {"exists": {"kind": "object", "essence": "physical"}}})))
expect("missing fact without a name: the template sets absence any", anything.rules[0].absence == "any",
       anything.rules[0].absence)
r1 = validate.check(BOOK, domain=[anything])
r2 = validate.check(BOOK + "Shelf can be full with chance 0,7.\n", domain=[anything])
expect("missing fact without a name: reported, not reported when any sentence is unreadable (I lists it)",
       len(mine(r1)) == 1 and not mine(r2) and any(e["code"] == "NOT-CHECKED" and "TST-001" in e["message"]
                                                   for e in r2["entries"]),
       ([e["message"][:80] for e in mine(r1)], [(e["code"], e["message"][:80]) for e in r2["entries"]]))
in_sd = domena.load(write_set("in_sd", spec(**{"for": {"kind": "process", "in": "SD"},
                                                "must": {"link": "agent", "min": 1}})))
expect("a spec with in needs OPD paragraphs (set by the template)", in_sd.rules[0].needs_paragraphs)
r = validate.check(BOOK, domain=[in_sd])
expect("a spec with in: without OPD paragraphs not reported, the I entry names it",
       not mine(r) and any("Domain rules that need them were not checked either (TST-001)" in e["message"]
                           for e in r["entries"] if e["code"] == "NOT-CHECKED"))
STRUCTURAL = BOOK + "Library consists of Shelf.\n"
about_process = domena.load(write_set("p1", spec(**{"for": {"kind": "process"}, "must": {"link": "result"}})))
about_thing = domena.load(write_set("p1_thing", spec(**{"for": {"kind": "thing"}, "must": {"name_words_max": 3}})))
p1 = [e for e in validate.check(STRUCTURAL, domain=[about_process])["entries"] if "whose kind" in e["message"]]
expect("P1: one I entry with the things without a kind and the rules about objects or processes",
       len(p1) == 1 and p1[0]["severity"] == "I" and "(TST-001)" in p1[0]["message"]
       and p1[0]["message"].endswith("is not known: Library, Shelf.") and p1[0]["domain"] == "tst", p1)
expect("P1: no entry for rules of kind thing, nor for a model without such things",
       not [e for e in validate.check(STRUCTURAL, domain=[about_thing])["entries"] if "whose kind" in e["message"]]
       and not [e for e in validate.check(BOOK, domain=[about_process])["entries"] if "whose kind" in e["message"]])
CONFLICT = "Lending consumes Paper.\nLending yields Book.\nBook consumes Ink.\nBook affects Shelf.\n"
r = validate.check(CONFLICT, domain=[s])
expect("a thing used both as an object and a process: OPM-7-009 only, no LIB-001 for it",
       any(e["code"] == "OPM-7-009" for e in r["entries"]) and not [e for e in mine(r, "LIB-001")
                                                                   if "Book" in e["message"]],
       [(e["code"], e["message"][:80]) for e in r["entries"]])

OPD_RULE = {"id": "TST-001", "text": "Every process is shown in SD.", "needs_paragraphs": True,
            "shape": 'dom:TST-001 a sh:NodeShape ; opm:rule "TST-001" ;\n    sh:targetClass opm:Process ;\n'
                     '    sh:property [ sh:path ( opm:shownIn opm:label ) ; sh:hasValue "SD" ] .\n',
            "message": 'Process "{process}" is not shown in SD.',
            "tests": [{"ok": "SD: Lending\nLending consumes Book.\nLending yields Loan Record.\n"},
                      {"fail": "SD: Lending\nLending consumes Book.\nLending yields Loan Record.\nSD1: Lending in-zoomed\n"
                               "SD is refined by in-zooming Lending in SD1.\nLending zooms into Checking, in that "
                               "sequence.\n"
                               "Checking consumes Book.\nChecking yields Loan Record.\n", "findings": 1}]}
opd = domena.load(write_set("opd", {"domain": "tst", "prefix": "TST", "ontology": 1, "rules": [OPD_RULE]}))
r = validate.check(VALID, domain=[opd])
expect("needs paragraphs: with OPD paragraphs reported (Checking, Recording only in SD1)",
       sorted(e["message"] for e in mine(r)) == ['Process "Checking" is not shown in SD.',
                                                  'Process "Recording" is not shown in SD.'],
       [e["message"] for e in mine(r)])
flat = "\n".join(x for x in VALID.splitlines() if not re.match(r"(SD\d*:|OPL spec|SD is refined)", x))
r = validate.check(flat, domain=[opd])
expect("needs paragraphs: without OPD paragraphs not reported, the I entry names it",
       not mine(r) and any(e["code"] == "NOT-CHECKED" and "Domain rules that need them were not checked either "
                           "(TST-001)" in e["message"] for e in r["entries"]),
       [(e["code"], e["message"][:120]) for e in r["entries"] if e["code"] == "NOT-CHECKED"])

# rules about subprocesses (subprocess_of) and their order need an in-zoom: without it not reported, the I entry
SUBS = "Checking consumes Book.\nChecking yields Approval.\nRecording consumes Approval.\nRecording yields Loan Record.\n"
zoom_set = domena.load(write_set("zoom", spec(**{"for": {"kind": "process", "name": "Recording",
                                                        "subprocess_of": "Lending"},
                                                "must": {"before": {"name": "Checking"}}})))
order_data = spec(**{"for": {"kind": "process", "name": "Recording"}, "must": {"before": {"name": "Checking"}}})
order_data.update(domain="ord", prefix="ORD")
order_data["rules"][0]["id"] = "ORD-001"
order_set = domena.load(write_set("order", order_data, "ord"))
r = validate.check("Lending zooms into Checking and Recording, in that sequence.\n" + SUBS, domain=[zoom_set])
r2 = validate.check(SUBS, domain=[zoom_set])
r3 = validate.check("Reviewing zooms into Checking and Recording, in that sequence.\n" + SUBS, domain=[zoom_set])
r4 = validate.check(SUBS, domain=[order_set])
expect("needs an in-zoom: reported with the in-zoom of Lending; without it, or with another in-zoom only, the I "
       "entry names the rule; an order rule without any in-zoom: the I entry",
       len(mine(r, "TST-001")) == 1 and not mine(r2, "TST-001") and not mine(r3, "TST-001")
       and not mine(r4, "ORD-001")
       and all(any(e["code"] == "NOT-CHECKED" and e["iso"] == "14.2.1.3" and "TST-001" in e["message"]
                   for e in x["entries"]) for x in (r2, r3))
       and any(e["code"] == "NOT-CHECKED" and "any process" in e["message"] and "ORD-001" in e["message"]
               for e in r4["entries"]), [(e["code"], e["message"][:100]) for x in (r, r2, r3, r4)
                                         for e in x["entries"] if e["code"] in ("NOT-CHECKED", "TST-001", "ORD-001")])

# no_use_before_yield: an effect before a later yield is left to the norm (W OPM-14-088), the domain rule is silent
flow_set = domena.load(write_set("flow", spec(**{"for": {"kind": "process"}, "must": {"no_use_before_yield": True}})))
r = validate.check("Assembling zooms into Painting and Mixing, in that sequence.\nMixing consumes Pigment.\n"
                   "Mixing yields Primer.\nPainting affects Primer.\nPainting consumes Part.\n"
                   "Painting yields Painted Part.\n", domain=[flow_set])
expect("no_use_before_yield: an effect before a later yield is reported by the norm only (W OPM-14-088)",
       not mine(r, "TST-001") and any(e["code"] == "OPM-14-088" for e in r["entries"]),
       [(e["code"], e["message"][:100]) for e in r["entries"]])

AGENT = "Librarian handles Lending.\nLending consumes Book.\nLending yields Loan Record.\n"
HUMAN_RULE = {"id": "TST-001", "text": "Every agent must be a human.",
              "shape": 'dom:TST-001 a sh:NodeShape ; opm:rule "TST-001" ;\n    sh:targetSubjectsOf opm:agentOf ;\n'
                       '    sh:property [ sh:path opm:isHuman ; sh:hasValue true ] .\n',
              "message": 'Agent "{thing}" is not a human.',
              "tests": [{"ok": AGENT, "humans": ["Librarian"]}, {"fail": AGENT, "humans": [], "findings": 1}]}
human_sparql = {**HUMAN_RULE, "shape": sparql("SELECT $this WHERE { ?o opm:agentOf $this ; opm:isHuman false }")}
hs = domena.load(write_set("humans", {"domain": "tst", "prefix": "TST", "ontology": 1, "rules": [HUMAN_RULE]}))
hq = domena.load(write_set("humans_sparql", {"domain": "tst", "prefix": "TST", "ontology": 1, "rules": [human_sparql]}))
plain = domena.load(write_set("plain", SET))
expect("a rule that uses opm:isHuman is known to need the humans (Core and SPARQL), another rule not",
       hs.rules[0].needs_humans and hq.rules[0].needs_humans and not plain.rules[0].needs_humans)
for label, hset in (("Core", hs), ("SPARQL", hq)):
    r_given = validate.check(AGENT, humans={"Librarian"}, domain=[hset])
    r_nobody = validate.check(AGENT, humans=set(), domain=[hset])
    r_none = validate.check(AGENT, domain=[hset])
    expect(f"humans ({label}): Librarian a human: no finding; nobody a human: 1 finding",
           not mine(r_given) and len(mine(r_nobody)) == 1, (mine(r_given), mine(r_nobody)))
    expect(f"humans ({label}): without a list of humans not reported, the I entry names the rule",
           not mine(r_none) and any(e["code"] == "NOT-CHECKED" and "Domain rules that need it were not checked "
                                    "either (TST-001)" in e["message"] for e in r_none["entries"]),
           [(e["code"], e["message"][:140]) for e in r_none["entries"] if e["code"] == "NOT-CHECKED"])

# ---------------------------------------------------------------- enabled, profile, two sets, reload
text_set = SAMPLE.read_text(encoding="utf-8")
off = domena.load(write_set("off", text_set.replace("    severity: W\n", "    severity: W\n    enabled: false\n"),
                            "knihovna"))
expect("enabled: false: the rule is not reported", not mine(validate.check(VALID, domain=[off]), "LIB-003"))
only_oc = domena.load(write_set("oc", text_set.replace("    severity: W\n", "    severity: W\n    profile: opcloud\n"),
                                "knihovna"))
expect("profile opcloud: not in the ISO profile, reported in the OPCloud profile",
       not mine(validate.check(VALID, "iso", domain=[only_oc]), "LIB-003")
       and len(mine(validate.check(VALID, "opcloud", domain=[only_oc]), "LIB-003")) == 3)
other = {"domain": "druha", "prefix": "DRU", "ontology": 1,
         "rules": [{**RULE, "id": "DRU-001", "shape": SHAPE.replace("TST-001", "DRU-001"),
                    "message": 'Second set: "{process}" yields nothing.'}]}
second = domena.load(write_set("second", other, "druha"))
r = validate.check(VALID, domain=[s, second])
expect("two sets: entries of both, each with its set",
       {(e["code"][:3], e["domain"]) for e in mine(r)} == {("LIB", "knihovna"), ("DRU", "druha")}
       and r["domains"] == ["knihovna", "druha"], {(e["code"], e["domain"]) for e in mine(r)})
same_prefix = domena.load(write_set("same", {**other, "domain": "treti", "prefix": "LIB",
                                             "rules": [{**other["rules"][0], "id": "LIB-009",
                                                        "shape": SHAPE.replace("TST-001", "LIB-009")}]}, "treti"))
for label, sets, want in (("the same set twice", [s, s], "the set knihovna is used more than once"),
                          ("two sets with one prefix", [s, same_prefix], "the prefix LIB is used more than once")):
    try:
        validate.check(VALID, domain=sets)
        expect(f"rejected together: {label}", False, "checked")
    except domena.DomainError as e:
        expect(f"rejected together: {label}", want in str(e), str(e))
changing = write_set("reload", text_set, "knihovna")
first = domena.load(changing)
changing.write_text(text_set.replace("    severity: W\n", "    severity: I\n"), encoding="utf-8")
st = changing.stat()
os.utime(changing, ns=(st.st_atime_ns, first.mtime + 1_000_000_000))
again = domena.load(changing)
r = validate.check(VALID, domain=[again])
expect("a changed file is read again and its new severity is used",
       again is not first and {e["severity"] for e in mine(r, "LIB-003")} == {"I"}, mine(r, "LIB-003"))

# ---------------------------------------------------------------- check: tests of the rules, witness
for f in sorted((ROOT / "domeny").glob("*.yaml")):
    res = domena.check(f)
    expect(f"check passes on the set {f.name} (with a witness)", res["ok"] and res["witness"] is not None,
           domena.format_check(res))
YIELDS = {"for": {"kind": "process"}, "must": {"link": "result", "min": 1}}
NONE = {"for": {"kind": "process"}, "must": {"link": "result", "max": 0}}
WITNESS = "Lending consumes Book.\nLending yields Loan Record.\n"


def checked(case: str, data) -> dict:
    return domena.check(write_set("check_" + case, data))


def problems_of(res) -> str:
    return domena.format_check(res)


CHECKS = [
    ("a set that cannot be loaded (a term not in the ontology)",
     variant(shape=SHAPE.replace("opm:yieldedBy", "opm:yieldBy")), False, "the set cannot be loaded"),
    ("a set that cannot be loaded (VALUES in SPARQL)",
     variant(shape=sparql("SELECT $this WHERE { VALUES ?v { 1 } $this opm:name ?n }")), False,
     "VALUES is not allowed"),
    ("a failing test (wrong number of reports)",
     variant(tests=[RULE["tests"][0], {**RULE["tests"][1], "findings": 2}]), False, "1 reports of TST-001, want 2"),
    ("a test model not valid by the norm",
     variant(tests=[{"ok": "Lending yields Loan Record.\n"}, RULE["tests"][1]]), False,
     "the model is not valid by the norm (E OPM-8-008 line 1)"),
    ("two rules that contradict each other: the witness fails",
     {"domain": "tst", "prefix": "TST", "ontology": 1, "witness": WITNESS,
      "rules": [{"id": "TST-001", "text": "Every process yields.", "spec": YIELDS},
                {"id": "TST-002", "text": "No process yields.", "spec": NONE}]}, False, "witness"),
    ("no witness: passes with a warning", SET, True, "W   witness    none"),
    ("a disabled rule is tested too", variant(enabled=False, tests=[RULE["tests"][0],
                                                                    {**RULE["tests"][1], "findings": 2}]),
     False, "(disabled)"),
    ("the witness is checked against the enabled rules only",
     {"domain": "tst", "prefix": "TST", "ontology": 1, "witness": WITNESS,
      "rules": [{"id": "TST-001", "text": "No process yields.", "spec": NONE, "enabled": False}]}, True, "ok  witness"),
]
for label, data, passes, text in CHECKS:
    res = checked(re.sub(r"\W+", "_", label)[:30], data)
    expect(f"check: {label}", res["ok"] == passes and text in problems_of(res), problems_of(res))
res = checked("contradiction_detail", CHECKS[4][1])
expect("check: the failing witness names the rule it breaks", "TST-002" in problems_of(res)
       and "FAILED (witness)" in problems_of(res), problems_of(res))
res = checked("profiles", {"domain": "tst", "prefix": "TST", "ontology": 1, "witness": WITNESS,
                           "rules": [{"id": "TST-001", "text": "r", "spec": YIELDS, "profile": "opcloud"},
                                     {"id": "TST-002", "text": "r", "spec": YIELDS}]})
expect("check: the witness runs in each profile the enabled rules use", res["witness"]["profiles"] == ["iso", "opcloud"],
       res["witness"])

# ---------------------------------------------------------------- export: the file is what the validator runs
from rdflib import Graph as _Graph  # noqa: E402
from rdflib.compare import isomorphic  # noqa: E402

for profile in ("iso", "opcloud"):
    exported = _Graph().parse(data=domena.export_text([s], profile), format="turtle")
    expect(f"export ({profile}): the file is the graph the validator runs (isomorphic)",
           isomorphic(exported, validate.shapes_for(profile, [s])[0]))
codes = {str(o) for o in exported.objects(None, domena.OPM.rule)}
expect("export: shapes of the norm and of the set", {"OPM-9-001", "LIB-001", "LIB-004"} <= codes, sorted(codes)[:5])


def domena_cli(*args):
    run = subprocess.run([sys.executable, "-m", "opmvalid.domena", *args], cwd=ROOT, capture_output=True, text=True,
                         encoding="utf-8")
    return run.returncode, run.stdout, run.stderr


rc, out, err = domena_cli("check", str(SAMPLE))
expect("CLI check: exit 0 and passed", rc == 0 and "check knihovna.yaml: passed" in out, f"rc={rc} {out[-300:]} {err}")
rc, out, err = domena_cli("check", str(write_set("cli_check_bad", variant(tests=[RULE["tests"][0], {
    **RULE["tests"][1], "findings": 2}]))))
expect("CLI check of a failing set: exit 1", rc == 1 and "FAILED" in out, f"rc={rc} {out[-300:]}")
rc, out, err = domena_cli("list", str(SAMPLE))
expect("CLI list: every rule with its reading or text", rc == 0 and all(c in out for c in ("LIB-001", "LIB-004"))
       and "No instrument link is allowed." in out, f"rc={rc} {out}")
rc, out, err = domena_cli("show", str(SAMPLE), "LIB-001")
expect("CLI show: reading, spec, shape and the tests run", rc == 0 and all(
    x in out for x in ("reading:   Every process yields", "spec:", "sh:inversePath opm:yieldedBy", "ok  test 2 (fail)")),
       f"rc={rc} {out[-500:]}")
rc, out, err = domena_cli("show", str(SAMPLE), "LIB-099")
expect("CLI show of an unknown rule: exit 2", rc == 2 and "no rule LIB-099" in err, f"rc={rc} {err}")
target = tmp / "export.ttl"
rc, out, err = domena_cli("export", str(SAMPLE), str(second.path), "--profile", "opcloud", "-o", str(target))
text_export = target.read_text(encoding="utf-8") if target.exists() else ""
expect("CLI export of two sets to a file: both namespaces, readable Turtle",
       rc == 0 and "@prefix dom_knihovna:" in text_export and "@prefix dom_druha:" in text_export
       and len(_Graph().parse(data=text_export, format="turtle")) > 0, f"rc={rc} {err[-300:]}")
for label, args in (("no arguments", ()), ("an unknown command", ("validate", str(SAMPLE))),
                    ("a wrong profile", ("export", str(SAMPLE), "--profile", "xyz"))):
    rc, out, err = domena_cli(*args)
    expect(f"CLI with {label}: exit 2 and the usage", rc == 2 and "python -m opmvalid.domena" in err,
           f"rc={rc} {err[-200:]}")
rc, out, err = domena_cli("--help")
expect("CLI --help: exit 0", rc == 0 and "check" in out, f"rc={rc}")

# ---------------------------------------------------------------- command line
model = tmp / "model.opl"
model.write_text(VALID, encoding="utf-8")
rc, out, err = cli(str(model), "--domain", str(SAMPLE))
expect("CLI with the set: exit 1 (domain errors), [domain knihovna] in the text", rc == 1 and "[domain knihovna]"
       in out and out.rstrip().endswith("(profile iso, domain knihovna)"), f"rc={rc} {out[-300:]} {err[-300:]}")
rc, out, err = cli(str(model), "--domain", str(SAMPLE), "--format", "json")
j = json.loads(out)
expect("CLI JSON: domains and the field domain",
       j["domains"] == ["knihovna"] and {e["domain"] for e in j["entries"]} == {None, "knihovna"}, out[:300])
rc, out, err = cli(str(model), "--format", "json")
j = json.loads(out)
expect("CLI JSON without a set: domains [] and domain null", j["domains"] == [] and all(
    e["domain"] is None for e in j["entries"]), out[:300])
broken = write_set("cli_bad", variant(shape=SHAPE.replace("opm:yieldedBy", "opm:yieldBy")))
rc, out, err = cli(str(model), "--domain", str(broken))
expect("CLI with a broken set: exit 2, the reason, no traceback",
       rc == 2 and "opm:yieldBy" in err and "TST-001" in err and "Traceback" not in err, f"rc={rc} {err[-400:]}")
rc, out, err = cli(str(model), "--domain", str(SAMPLE), "--domain", str(SAMPLE))
expect("CLI with the same set twice: exit 2", rc == 2 and "more than once" in err, f"rc={rc} {err[-300:]}")

# ---------------------------------------------------------------- the reports of the norm with a set and without
models = [("ukazka_platny", VALID, "iso", None), ("ukazka_chybny", (ROOT / "testy" / "ukazka_chybny.opl").read_text(
    encoding="utf-8"), "iso", None)]
for i, c in enumerate(cases((ROOT / "testy" / "vety_neplatne.txt").read_text(encoding="utf-8"), {}), 1):
    humans = set(c["opts"]["humans"].split(",")) if "humans" in c["opts"] else None
    models.append((f"invalid case {i}", "\n".join(c["lines"]), c["opts"].get("profile", "iso"), humans))
refs = sorted((ROOT / "testy" / "reference").glob("case*.opl"), key=lambda f: f.stat().st_size)
refs = sorted(refs) if "--reference" in sys.argv else refs[:2]
models += [(f.stem, f.read_text(encoding="utf-8"), "opcloud", None) for f in refs]
differ, times = [], {"without": 0.0, "with": 0.0}
for label, text, profile, humans in models:
    t = time.perf_counter()
    a = validate.check(text, profile, humans)
    times["without"] += (t1 := time.perf_counter()) - t
    b = validate.check(text, profile, humans, domain=[s])
    times["with"] += time.perf_counter() - t1
    if norm_part(b, [s]) != a["entries"] or (a["sentences"], a["unreadable"]) != (b["sentences"], b["unreadable"]) \
            or b["errors"] - a["errors"] != sum(e["severity"] == "E" for e in mine(b)) \
            or b["warnings"] - a["warnings"] != sum(e["severity"] == "W" for e in mine(b)) or unfilled(b):
        differ.append(label)
expect(f"norm unchanged with the set on {len(models)} models ({len(refs)} references)", not differ, differ)
print(f"      time on these models: without the set {times['without']:.0f} s, with the set {times['with']:.0f} s")

print(f"\nTOTAL ok {ok}, bad {bad}")
sys.exit(1 if bad else 0)
