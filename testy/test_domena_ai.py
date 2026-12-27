"""Vrstva AI bez sítě: dotazy, opravná volání, příkaz add, úpravy souboru sady a měření (odpovědi API jsou podvržené)

Použití:
python testy/test_domena_ai.py
"""

from __future__ import annotations
import contextlib
import io
import json
import os
import shutil
import sys
import tempfile
import urllib.error
import urllib.request
from pathlib import Path
from unittest import mock
import yaml
from podvrzena_ai import (
    MORE_SENTENCE, MORE_SHAPE, MORE_TESTS, USD_PER_CALL, YIELDS, YIELDS_TESTS, FakeApi, question_of, response,
    shape_answer, spec_answer, step_of, tests_answer)
from spolecne import ROOT, Results
from mereni_dotazy import Step, ask_step
from mereni_sada import SET, load_set
from mereni_vysledky import evaluate
from opmvalid import domena, domena_ai, proposals, rule_file

SENTENCE = "Every process must yield something."
READING = "Every process yields at least one object (result link)."
YIELDS_IN_SD = {"for": {"kind": "process", "in": "SD"}, "must": {"link": "result", "min": 1}}
KEPT_TESTS = [      # testy tak, jak se zapíšou do sady
    {"ok": "Lending consumes Book.\nLending yields Loan Record.\n"},
    {"fail": "Lending consumes Book.\nLending affects Catalog System.\n", "findings": 1},
]
FOLDER = Path(tempfile.mkdtemp(prefix="opm_ai_"))

results = Results()
expect = results.expect
api = FakeApi()


def new_cache(name: str) -> None:
    domena_ai.CACHE = FOLDER / name


def error_of(function, *args, **options) -> str:
    """Text chyby AIError (prázdný = žádná nebyla)"""
    try:
        function(*args, **options)
    except domena_ai.AIError as error:
        return str(error)
    return ""


# klíč a síť

def check_key() -> None:
    with mock.patch.dict(os.environ), mock.patch.object(domena_ai, "ROOT", FOLDER):
        os.environ.pop("OPENAI_API_KEY", None)
        error = error_of(domena_ai.api_key)
        expect("no key: the error says where to put it", "OPENAI_API_KEY" in error and ".env" in error, error)
        (FOLDER / ".env").write_text('# comment\nOTHER=1\nOPENAI_API_KEY="sk-test-123"\n', encoding="utf-8")
        expect("the key from .env, without quotes", domena_ai.api_key() == "sk-test-123")
        os.environ["OPENAI_API_KEY"] = "sk-env"
        expect("the key from the environment first", domena_ai.api_key() == "sk-env")


def check_http_error() -> None:
    """Skutečné volání, jen urlopen je nahrazené"""
    calls = []

    def refused(*args, **options):
        calls.append(args)
        body = io.BytesIO(b'{"error": {"message": "Incorrect API key provided."}}')
        raise urllib.error.HTTPError(domena_ai.API_URL, 401, "Unauthorized", {}, body)

    with (mock.patch.dict(os.environ, OPENAI_API_KEY="sk-test"),
          mock.patch.object(urllib.request, "urlopen", refused)):
        error = error_of(domena_ai.post, {})
    expect("HTTP 401: the message of the API, no retry",
           "401" in error and "Incorrect API key" in error and len(calls) == 1, (error, len(calls)))


# dotazy

def check_request() -> None:
    api.prepare(rule=[spec_answer(YIELDS)])
    proposal = domena_ai.propose(SENTENCE)
    body = api.asked[0]
    form = body["text"]["format"]
    instructions = body["input"][0]
    expect("request: model, effort and strict JSON",
           (body["model"], body["reasoning"]) == ("gpt-6.2-sol", {"effort": "low"}) and form["strict"] is True
           and "outside" in form["schema"]["properties"]["status"]["enum"], body)
    expect("request: the instructions first, templates without the ontology",
           instructions["role"] == "developer" and "instructions" not in body
           and "{link: K, min: n, max: m}" in instructions["content"]
           and "opm:yieldedBy" not in instructions["content"])
    expect("request: only the terms and the sentence", question_of(body).startswith("Terms of the rule set")
           and question_of(body).endswith(f"Rule: {SENTENCE}"), question_of(body))
    readings = [candidate.made and candidate.made.reading for candidate in proposal.candidates]
    expect("a proposal with its reading", proposal.status == "ok" and readings == [READING], readings)
    kept = domena_ai.USAGE.cached_answers
    domena_ai.propose(SENTENCE)
    expect("the same question again: the kept answer",
           len(api.asked) == 1 and domena_ai.USAGE.cached_answers == kept + 1)


def check_spec_answers() -> None:
    wrong = {"for": {"kind": "process"}, "must": {"link": "result", "least": 1}}
    api.prepare(rule=[spec_answer(wrong), spec_answer(YIELDS)])
    proposal = domena_ai.propose("Every process yields an object.")
    expect("a spec that does not compile: asked again with the problems",
           proposal.repaired and proposal.candidates[0].made and "least" in api.last_question
           and "could not compile" in api.last_question, api.last_question[-300:])
    api.prepare(rule=[spec_answer("{not json"), spec_answer("{still not json")])
    proposal = domena_ai.propose("Every process yields one object.")
    expect("a spec that is not JSON twice: the problem kept",
           proposal.repaired and proposal.candidates[0].problems == ["the spec is not JSON"])
    api.prepare(rule=[spec_answer(YIELDS, YIELDS_IN_SD, status="ambiguous")])
    proposal = domena_ai.propose("Processes must yield things.")
    expect("ambiguous: two candidates",
           proposal.status == "ambiguous" and len([c for c in proposal.candidates if c.made]) == 2)
    api.prepare(rule=[spec_answer(status="unsupported", note="the duration is not in the model")])
    proposal = domena_ai.propose("Lending must take less than an hour in practice.")
    expect("unsupported: no candidate, the note",
           proposal.status == "unsupported" and not proposal.candidates and "duration" in proposal.note)
    api.prepare(rule=[response(refusal="I cannot help with that."), response(status="incomplete")])
    error = error_of(domena_ai.propose, "Something else.")
    expect("a refusal: AIError", "refused" in error, error)
    error = error_of(domena_ai.propose, "Something more.")
    expect("an incomplete answer: AIError with the reason", "max_output_tokens" in error, error)


def check_test_answers() -> None:
    api.prepare(tests=[tests_answer(YIELDS_TESTS)])
    tests = domena_ai.propose_tests(SENTENCE)
    expect("tests from the sentence, in the form of a set", tests == KEPT_TESTS, tests)
    expect("tests: the spec is not in the question", "spec" not in api.last_question, api.last_question)

    # první model není platný podle normy (Lending nemá vstup)
    invalid = [{"kind": "ok", "opl": "Lending yields Loan Record.", "findings": 0}, YIELDS_TESTS[1]]
    api.prepare(tests=[tests_answer(invalid), tests_answer(YIELDS_TESTS)])
    tests = domena_ai.propose_tests(SENTENCE, cache=False)
    expect("tests not valid by the norm: asked again with the reports of the validator",
           tests == KEPT_TESTS and "not valid by ISO 19450" in api.last_question
           and "has no input" in api.last_question and "Fix:" in api.last_question, api.last_question[-600:])
    api.prepare(tests=[tests_answer(invalid), tests_answer(invalid + invalid)])
    tests = domena_ai.propose_tests(SENTENCE, cache=False)
    expect("a second answer that is not better: the first tests kept", len(tests) == 2 and not api.unused, tests)


def check_usage() -> None:
    before = domena_ai.USAGE.usd
    api.prepare(rule=[spec_answer(YIELDS)])
    with mock.patch.dict(domena_ai.MODELS, spec=("gpt-6.2-sol", "high")):
        domena_ai.propose("Every object must be physical.", cache=False)
    expect("another effort in the request", api.asked[0]["reasoning"] == {"effort": "high"}, api.asked[0]["reasoning"])
    expect("the price of a call", abs(domena_ai.USAGE.usd - before - USD_PER_CALL) < 1e-9,
           domena_ai.USAGE.usd - before)


# příkaz add

def add(*args) -> tuple[int, str, str]:
    """(kód ukončení, výstup, chybový výstup)"""
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = domena.add_command(list(map(str, args)))
    return code, out.getvalue(), err.getvalue()


def check_add(target: Path) -> None:
    before = target.read_text(encoding="utf-8")
    api.prepare(rule=[spec_answer(YIELDS)], tests=[tests_answer(YIELDS_TESTS)])
    code, out, _ = add(target, SENTENCE)
    expect("add: the proposal shown, nothing written",
           code == 0 and target.read_text(encoding="utf-8") == before and "Rule LIB-005" in out
           and f"reading:     {READING}" in out and "ok  test 2 (fail)" in out and "Nothing written" in out, out)
    code, out, err = add(target, SENTENCE, "--write")
    rules = {rule.id: rule for rule in domena.load(target).rules}
    text = target.read_text(encoding="utf-8")
    expect("add --write: the kept answers, the rule in the set",
           code == 0 and len(api.asked) == 2 and "Written: LIB-005" in out and len(rules["LIB-005"].tests) == 2,
           out + err)
    expect("add --write: the origin written, comments and witness of the file kept",
           "origin:" in text and "# model, který splní normu" in text and domena.load(target).witness)
    result = domena.check(target)
    expect("add --write: check passes on the set", result["ok"], domena.format_check(result))


def check_add_ambiguous(target: Path) -> None:
    head = "OPL specification of Library\nSD: Library\n"
    in_sd = [{**test, "opl": head + test["opl"]} for test in YIELDS_TESTS]
    api.prepare(rule=[spec_answer(YIELDS, YIELDS_IN_SD, status="ambiguous")], tests=[tests_answer(in_sd)])
    code, _, err = add(target, "Processes must yield.", "--write")
    expect("add --write of an ambiguous sentence: a number needed", code == 1 and "choose a candidate" in err, err)
    code, out, err = add(target, "Processes must yield.", "--write", 2)
    readings = [rule.reading for rule in domena.load(target).rules]
    expect("add --write 2: the second candidate",
           code == 0 and "Every process shown in SD yields at least one object (result link)." in readings, out + err)

    no_tool = {"for": {"kind": "link", "link": "instrument"}, "must_not": "exist"}
    tool_tests = [
        {"kind": "ok", "opl": "Shaping consumes Blank.\nShaping yields Product.", "findings": 0},
        {"kind": "fail", "opl": "Shaping consumes Blank.\nShaping yields Product.\nShaping requires Tool.",
         "findings": 1}]
    api.prepare(rule=[spec_answer(YIELDS, no_tool, status="ambiguous")], tests=[tests_answer(tool_tests)])
    _, out, _ = add(target, "No tool for any process.")
    first, second = out.split("Candidate 2")
    expect("add: each candidate tested with its own shape",
           "BAD test 2 (fail): 0 reports" in first and "ok  test 2 (fail): 1 reports" in second, out)


def check_add_refused(target: Path) -> None:
    before = target.read_text(encoding="utf-8")
    api.prepare(rule=[spec_answer(YIELDS_IN_SD)], tests=[tests_answer(YIELDS_TESTS)])
    _, out, _ = add(target, "Every process in SD must yield something.")
    expect("add: tests without OPD paragraphs do not check the rule",
           out.count("the rule is not checked on this model: No OPD paragraphs") == 2, out)
    consumes = {"for": {"kind": "process"}, "must": {"link": "consumption", "min": 1}}
    api.prepare(rule=[spec_answer(consumes)], tests=[tests_answer([YIELDS_TESTS[0], {**YIELDS_TESTS[1],
                                                                                    "findings": 3}])])
    code, out, err = add(target, "Every process must consume something.", "--write")
    expect("add --write with failing tests: not written",
           code == 1 and "tests do not pass" in err and "BAD" in out and target.read_text(encoding="utf-8") == before,
           out + err)
    api.prepare(rule=[spec_answer(status="unsupported", note="not in the model")])
    code, out, _ = add(target, "Lending must be fast.", "--no-tests")
    expect("add of an unsupported sentence: exit 1, tests not asked",
           code == 1 and "No rule to add" in out and len(api.asked) == 1, out)
    with (mock.patch.object(domena_ai, "post", side_effect=domena_ai.AIError("no API key"))):
        code, _, err = add(target, SENTENCE, "--fresh")
    expect("add without a key: exit 2 and the reason", code == 2 and "no API key" in err, err)
    api.prepare(rule=[spec_answer(YIELDS)], tests=[tests_answer(YIELDS_TESTS)])
    code, _, _ = add(target, SENTENCE, "--fresh")
    expect("add --fresh: asked again", code == 0 and len(api.asked) == 2, len(api.asked))


def check_add_shape(target: Path) -> None:
    """Věta mimo šablony, tvar SHACL píše AI"""
    outside = spec_answer(status="outside", note="a comparison of two numbers")
    api.prepare(rule=[outside], tests=[tests_answer(MORE_TESTS)])
    code, out, _ = add(target, MORE_SENTENCE)
    expect("add outside the templates: --shape offered",
           code == 0 and "Outside the templates" in out and "--shape" in out and not api.unused, out)
    wrong = MORE_SHAPE.replace("opm:consumedBy", "opm:eatenBy")
    api.prepare(shape=[shape_answer(wrong), shape_answer(MORE_SHAPE)])
    code, out, err = add(target, MORE_SENTENCE, "--shape")
    expect("add --shape: the instructions with the RDF and the ontology",
           step_of(api.asked[0]) == "domain_shape" and "opm:subprocessOf" in api.asked[0]["input"][0]["content"])
    expect("add --shape: a term outside the ontology asked again, then the tests pass",
           code == 0 and "opm:eatenBy" in api.last_question and "the shape was repaired" in out
           and "ok  test 2 (fail): 1 reports" in out, out + err)
    code, out, err = add(target, MORE_SENTENCE, "--shape", "--write")
    expect("add --shape --write: the shape written from the kept answers",
           code == 0 and "Written: LIB-" in out and "opm:consumedBy $this" in target.read_text(encoding="utf-8"),
           out + err)

    in_sd = '''dom:RULE a sh:NodeShape ; opm:rule "RULE" ;
    sh:targetClass opm:OPD ;
    sh:sparql [ sh:prefixes opms:prefixes ; sh:select """
        SELECT $this WHERE {
            $this opm:label "SD" .
            OPTIONAL { ?object a opm:Object ; opm:shownIn $this }
            OPTIONAL { ?process a opm:Process ; opm:shownIn $this }
        }
        GROUP BY $this
        HAVING (COUNT(DISTINCT ?object) <= COUNT(DISTINCT ?process))""" ] ;
    sh:severity sh:Violation ; sh:message "SD does not show more objects than processes" .
'''
    shop = "OPL specification of Shop\nSD: Shop\nOrdering consumes Cart.\nOrdering yields Order.\n"
    more = f"{shop}Shipping is environmental.\nShipping affects Order."
    api.prepare(rule=[outside], shape=[shape_answer(in_sd, needs_paragraphs=True)],
                tests=[tests_answer([{"kind": "ok", "opl": shop, "findings": 0},
                                     {"kind": "fail", "opl": more, "findings": 1}])])
    proposal = proposals.propose_rule(target, "The SD must show more objects than processes.", shape=True)
    candidate = proposal["candidates"][0]
    expect("a shape that needs OPD paragraphs", candidate["passed"] and candidate["rule"]["needs_paragraphs"] is True,
           candidate)
    api.prepare(rule=[outside], shape=[shape_answer(None, status="unsupported")], tests=[tests_answer(MORE_TESTS)])
    proposal = proposals.propose_rule(target, "Every process must be fast.", shape=True)
    expect("a shape that cannot be written: no candidate, no tests",
           proposal["shape_status"] == "unsupported" and not proposal["candidates"] and not proposal["tests"])


# změna pravidla v souboru

def check_edit(target: Path) -> None:
    def rules() -> dict:
        return {rule.id: rule for rule in domena.load(target).rules}

    rule_file.edit_rule(target, "LIB-004", enabled=False)
    text = target.read_text(encoding="utf-8")
    expect("edit: a rule off, comments of the file kept",
           not rules()["LIB-004"].enabled and "  - id: LIB-004            # tvar SHACL" in text
           and "# model, který splní normu" in text)
    rule_file.edit_rule(target, "LIB-004", enabled=True, severity="W")
    expect("edit: on again in the same line, severity W",
           rules()["LIB-004"].enabled and rules()["LIB-004"].severity == "W"
           and target.read_text(encoding="utf-8").count("enabled:") == 1)
    rule_file.edit_rule(target, "LIB-003", delete=True)
    expect("edit: a rule deleted, the others kept",
           "LIB-003" not in rules() and {"LIB-001", "LIB-002", "LIB-004"} <= set(rules())
           and domena.load(target).witness, list(rules()))
    try:
        rule_file.edit_rule(target, "LIB-999", enabled=False)
        error = ""
    except domena.DomainError as problem:
        error = str(problem)
    expect("edit of an unknown rule", "no rule LIB-999" in error, error)


# měření (mereni_nl.py)

def measured_post(body: dict) -> dict:
    """Odpovědi na čtyři věty sady: jeden význam, dva významy, mimo šablony a nejde zkontrolovat"""
    api.asked.append(body)
    step = step_of(body)
    question = question_of(body)
    driving = "Driving requires Car.\nDriving yields Trip Log.\n"
    if "agent" in question:
        admitting = "Admitting consumes Referral.\nAdmitting yields Patient Record."
        spec = spec_answer({"for": {"kind": "process"}, "must": {"link": "agent", "min": 1}})
        tests = [{"kind": "ok", "opl": f"Nurse handles Admitting.\n{admitting}", "findings": 0},
                 {"kind": "fail", "opl": admitting, "findings": 1}]
    elif "Engine" in question:
        car = {"kind": "thing", "name": "Car"}
        spec = spec_answer({"for": car, "must": {"exhibits": ["Engine"]}},
                           {"for": car, "must": {"consists_of": {"name": "Engine"}}}, status="ambiguous")
        tests = [{"kind": "ok", "opl": f"Car exhibits Engine.\n{driving}", "findings": 0},
                 {"kind": "fail", "opl": f"Car exhibits Wheels.\n{driving}", "findings": 1}]
    elif "more objects than it yields" in question:
        spec = spec_answer(status="outside", note="two numbers compared")
        tests = MORE_TESTS
    else:
        spec = spec_answer(status="unsupported", note="a time at run time")
        tests = []
    return {"domain_rule": spec, "domain_shape": shape_answer(MORE_SHAPE), "rule_tests": tests_answer(tests)}[step]


def captured(function, *args, **options) -> tuple:
    """(výsledek, vypsaný text)"""
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        result = function(*args, **options)
    return result, out.getvalue()


def check_measurement() -> None:
    # v kopii sady je NL-021 mimo šablony
    data = yaml.safe_load(SET.read_text(encoding="utf-8"))
    for sentence in data["sentences"]:
        if sentence["id"] == "NL-021":
            sentence["expect"] = "outside"
            sentence["meanings"] = [{"shape": MORE_SHAPE, "models": sentence["meanings"][0]["models"]}]
    file = FOLDER / "nl_sada.yaml"
    file.write_text(yaml.safe_dump(data, allow_unicode=True, sort_keys=False), encoding="utf-8")
    loaded = load_set(file)
    chosen = [sentence for sentence in loaded.sentences if sentence["id"] in ("NL-001", "NL-021", "NL-024", "NL-027")]
    folder = FOLDER / "mereni"
    spec = Step.read("spec", "sol:low")
    shape = Step.read("shape", "sol:medium")
    tests = Step.read("tests", "sol:medium")

    def ask(step: Step, target: Path = folder, **options) -> tuple[int, int, str]:
        """(kód ukončení, počet volání, výpis)"""
        api.asked = []
        code, out = captured(ask_step, loaded, chosen, step, target, **options)
        return code, len(api.asked), out

    new_cache("measurement")
    with mock.patch.object(domena_ai, "post", measured_post):
        code, calls, out = ask(spec, plan=True)
        expect("measurement --plan: the number of calls, nothing asked",
               (code, calls) == (0, 0) and "to ask (spec, gpt-6.2-sol, low): 10 calls for 4 sentences" in out, out)
        code, calls, out = ask(spec)
        kept = json.loads(spec.file(folder).read_text(encoding="utf-8"))["sentences"]
        expect("measurement of specs: 3 answers to the marked sentences",
               (code, calls) == (0, 10) and sorted(kept["NL-024"]["runs"]) == ["0", "1", "2"]
               and kept["NL-001"]["runs"]["0"]["calls"][0]["effort"] == "low", out)
        expect("measurement: the models of the layer as before", domena_ai.MODELS["spec"] == ("gpt-6.2-sol", "low"))
        code, calls, out = ask(shape)
        expect("measurement of shapes: only the sentence outside", (code, calls) == (0, 1), out)
        code, calls, out = ask(tests)
        expect("measurement of tests: not the unsupported sentence", (code, calls) == (0, 3), out)
        code, calls, out = ask(spec)
        expect("measurement again: the kept answers", (code, calls) == (0, 0), out)
        new_cache("limit")
        code, calls, out = ask(Step.read("spec", "sol:medium"), FOLDER / "limit", max_usd=0.02)
        expect("measurement over the limit: stopped, the answers so far kept",
               (code, calls) == (3, 2) and "STOPPED" in out
               and "NL-001" in (FOLDER / "limit" / "spec_sol_medium.json").read_text(encoding="utf-8"), out)

    measures, out = captured(evaluate, loaded, chosen, spec, shape, tests, folder)
    wanted = {"strict": 1, "covered": 1, "honest": 1, "detected": 1, "shape_accepted": 1, "shape_right": 1,
              "stable": 3, "stable_results": 3, "agree": 3}
    expect("measurement: the measures", {key: measures[key] for key in wanted} == wanted
           and measures["add"]["right rule written"] == 3, (measures, out))
    prices = [measures[key] / USD_PER_CALL for key in ("usd_spec", "usd_shape", "usd_tests")]
    expect("measurement: the price of the steps", [round(price, 6) for price in prices] == [4, 1, 3], prices)


def main() -> int:
    new_cache("cache")
    check_key()
    check_http_error()
    domena_ai.post = api
    check_request()
    check_spec_answers()
    check_test_answers()
    check_usage()
    target = FOLDER / "knihovna.yaml"
    shutil.copy(ROOT / "domeny" / "knihovna.yaml", target)
    new_cache("add")
    check_add(target)
    check_add_ambiguous(target)
    check_add_refused(target)
    check_add_shape(target)
    check_edit(target)
    check_measurement()
    shutil.rmtree(FOLDER, ignore_errors=True)
    return results.finish()


if __name__ == "__main__":
    sys.exit(main())
