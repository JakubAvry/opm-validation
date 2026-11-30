"""Test of the AI layer of domain rules (opmvalid/domena_ai.py) and of python -m opmvalid.domena add, without the
network: the answers of the API are given by a fake post(); no key is read, nothing is paid.

Usage (in the repository root): python testy/test_domena_ai.py
"""
import contextlib
import io
import json
import os
import shutil
import sys
import tempfile
import urllib.error
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.stdout.reconfigure(encoding="utf-8")
import yaml  # noqa: E402
from opmvalid import domena, domena_ai  # noqa: E402

ok = bad = 0


def expect(name, cond, info=""):
    global ok, bad
    ok += bool(cond)
    bad += not cond
    print(f"{'ok ' if cond else 'BAD'} {name}{'' if cond else '  ' + str(info)[:600]}")


tmp = Path(tempfile.mkdtemp(prefix="opm_ai_"))
domena_ai.CACHE = tmp / "cache"
YIELDS = {"for": {"kind": "process"}, "must": {"link": "result", "min": 1}}
TESTS = [{"kind": "ok", "opl": "Lending consumes Book.\nLending yields Loan Record.", "findings": 0},
         {"kind": "fail", "opl": "Lending consumes Book.\nLending affects Catalog System.", "findings": 1}]
answers, asked = [], []


def response(obj: dict, status: str = "completed", refusal: str | None = None) -> dict:
    part = {"type": "refusal", "refusal": refusal} if refusal else {"type": "output_text", "text": json.dumps(obj)}
    return {"status": status, "incomplete_details": {"reason": "max_output_tokens"} if status == "incomplete" else None,
            "output": [{"type": "message", "content": [part]}],
            "usage": {"input_tokens": 4000, "input_tokens_details": {"cached_tokens": 3000}, "output_tokens": 1500}}


def kind_of(answer: dict) -> str | None:
    """The call an answer is for (rule_tests, domain_shape, domain_rule); None for a refusal."""
    try:
        obj = json.loads(answer["output"][0]["content"][0]["text"])
    except (KeyError, IndexError, ValueError):
        return None
    return "rule_tests" if "tests" in obj else "domain_shape" if "shape" in obj else "domain_rule"


def fake_post(body: dict) -> dict:
    """The first prepared answer for the kind of the call (step 1 and the tests are asked at the same time)."""
    asked.append(body)
    name = body["text"]["format"]["name"]
    for i, answer in enumerate(answers):
        if kind_of(answer) in (None, name):
            return answers.pop(i)
    raise AssertionError(f"an unexpected call of the API ({name})")


def envelope(status="ok", specs=(YIELDS,), raw=None, note="") -> dict:
    return response({"status": status, "candidates": [{"spec": s if isinstance(s, str) else json.dumps(s),
                                                       "assumptions": ["every process, subprocesses too"]}
                                                      for s in specs], "raw_shape": raw, "note": note})


domena_ai.post = fake_post

# ---------------------------------------------------------------- the key
saved = os.environ.pop("OPENAI_API_KEY", None)
real_root = domena_ai.ROOT
domena_ai.ROOT = tmp
try:
    domena_ai.api_key()
    expect("no key: AIError", False, "a key was found")
except domena_ai.AIError as e:
    expect("no key: AIError that says where to put it", "OPENAI_API_KEY" in str(e) and ".env" in str(e), e)
(tmp / ".env").write_text('# comment\nOTHER=1\nOPENAI_API_KEY="sk-test-123"\n', encoding="utf-8")
expect("the key from .env (quotes taken away)", domena_ai.api_key() == "sk-test-123")
os.environ["OPENAI_API_KEY"] = "sk-env"
expect("the key from the environment first", domena_ai.api_key() == "sk-env")
del os.environ["OPENAI_API_KEY"]
domena_ai.ROOT = real_root
if saved is not None:
    os.environ["OPENAI_API_KEY"] = saved

# ---------------------------------------------------------------- the request
answers[:] = [envelope()]
p = domena_ai.propose("Every process must yield something.", {})
body = asked[-1]
expect("request (step 1): model, effort, strict JSON schema with status outside, instructions with the templates "
       "and without the ontology (that is for step 2), as a developer message first (cached), not top-level",
       body["model"] == "gpt-6.2-sol" and body["reasoning"] == {"effort": "low"}
       and body["text"]["format"]["strict"] is True and body["text"]["format"]["type"] == "json_schema"
       and "outside" in body["text"]["format"]["schema"]["properties"]["status"]["enum"]
       and "instructions" not in body and body["input"][0]["role"] == "developer"
       and "{link: K, min: n, max: m}" in body["input"][0]["content"]
       and "opm:yieldedBy" not in body["input"][0]["content"], body.keys())
expect("request: the sentence and the terms only, no model of the user",
       body["input"][-1]["content"].endswith("Rule: Every process must yield something.")
       and "Terms of the rule set" in body["input"][-1]["content"])
expect("proposal ok: one candidate that compiles, with its reading",
       p.status == "ok" and len(p.candidates) == 1 and p.candidates[0].made is not None
       and p.candidates[0].made.reading == "Every process yields at least one object (result link).",
       (p.status, [c.problems for c in p.candidates]))
calls = len(asked)
p2 = domena_ai.propose("Every process must yield something.", {})
expect("the same question again: the kept answer, no call", len(asked) == calls and p2.status == "ok"
       and domena_ai.USAGE.cached_answers == 1)

answers[:] = [envelope(specs=({"for": {"kind": "process"}, "must": {"link": "result", "least": 1}},)),
              envelope()]
p = domena_ai.propose("Every process yields an object.", {})
expect("a spec that does not compile: one repair call with the problems, then it compiles",
       p.repaired and p.candidates[0].made is not None and "least" in asked[-1]["input"][-1]["content"]
       and "could not compile" in asked[-1]["input"][-1]["content"], [c.problems for c in p.candidates])

answers[:] = [envelope(specs=("{not json",)), envelope(specs=("{still not json",))]
p = domena_ai.propose("Every process yields one object.", {})
expect("a spec that is not JSON even after the repair: the problem is kept",
       p.repaired and p.candidates[0].made is None and "not JSON" in p.candidates[0].problems[0])

answers[:] = [envelope("ambiguous", specs=(YIELDS, {"for": {"kind": "process", "in": "SD"},
                                                     "must": {"link": "result", "min": 1}}))]
p = domena_ai.propose("Processes must yield things.", {})
expect("ambiguous: two candidates, both compile", p.status == "ambiguous" and len(p.candidates) == 2
       and all(c.made for c in p.candidates))

answers[:] = [envelope("unsupported", specs=(), note="the duration of a real execution is not in the model")]
p = domena_ai.propose("Lending must take less than an hour in practice.", {})
expect("unsupported: no candidate, the note", p.status == "unsupported" and not p.candidates and "duration" in p.note)

answers[:] = [response({}, refusal="I cannot help with that.")]
try:
    domena_ai.propose("Something else.", {})
    expect("a refusal: AIError", False)
except domena_ai.AIError as e:
    expect("a refusal: AIError", "refused" in str(e), e)
answers[:] = [response({}, status="incomplete")]
try:
    domena_ai.propose("Something more.", {})
    expect("an incomplete answer: AIError", False)
except domena_ai.AIError as e:
    expect("an incomplete answer: AIError with the reason", "max_output_tokens" in str(e), e)

answers[:] = [response({"tests": TESTS})]
tests = domena_ai.propose_tests("Every process must yield something.")
expect("tests from the sentence alone: ok and fail with findings, in the format of a set",
       tests == [{"ok": "Lending consumes Book.\nLending yields Loan Record.\n"},
                 {"fail": "Lending consumes Book.\nLending affects Catalog System.\n", "findings": 1}]
       and asked[-1]["text"]["format"]["name"] == "rule_tests" and "Rule:" in asked[-1]["input"][-1]["content"]
       and "spec" not in asked[-1]["input"][-1]["content"], tests)
expect("usage: tokens and price counted", domena_ai.USAGE.calls >= 8 and domena_ai.USAGE.usd > 0, domena_ai.USAGE)

# a test model not valid by the norm: one repair call with the validator's reports and hints; the better answer kept
BAD_TEST = [{"kind": "ok", "opl": "Lending yields Loan Record.", "findings": 0},
            {"kind": "fail", "opl": "Lending consumes Book.\nLending affects Catalog System.", "findings": 1}]
FIXED_TEST = [{"kind": "ok", "opl": "Lending consumes Book.\nLending yields Loan Record.", "findings": 0},
              {"kind": "fail", "opl": "Lending consumes Book.\nLending affects Catalog System.", "findings": 1}]
calls = len(asked)
answers[:] = [response({"tests": BAD_TEST}), response({"tests": FIXED_TEST})]
tests = domena_ai.propose_tests("Every process must yield something.", cache=False)
retry = asked[-1]["input"][-1]["content"]
expect("tests not valid by the norm: one repair call with the reports and hints of the validator (no spec), the "
       "repaired tests kept",
       len(asked) - calls == 2 and "not valid by ISO 19450" in retry and "OPM-8-008" not in retry
       and "has no input" in retry and "Fix:" in retry and "spec" not in retry
       and tests[0] == {"ok": "Lending consumes Book.\nLending yields Loan Record.\n"}, (len(asked) - calls, retry[-600:]))
calls = len(asked)
answers[:] = [response({"tests": BAD_TEST}), response({"tests": BAD_TEST + BAD_TEST})]
tests = domena_ai.propose_tests("Every process must yield something.", cache=False)
expect("a repair that is not better: the first tests kept", len(asked) - calls == 2
       and tests == domena_ai.tests_of({"tests": BAD_TEST}), tests)

# HTTP errors of the real post (urlopen replaced, no network)
import importlib  # noqa: E402
fresh = importlib.reload(domena_ai)
fresh.CACHE = tmp / "cache2"
os.environ["OPENAI_API_KEY"] = "sk-test"


def refused(*_, **__):
    raise urllib.error.HTTPError(fresh.API_URL, 401, "Unauthorized", {}, io.BytesIO(
        b'{"error": {"message": "Incorrect API key provided."}}'))


fresh.urllib.request.urlopen = refused
try:
    fresh.propose("Every process must yield something.", {}, cache=False)
    expect("HTTP 401: AIError", False)
except fresh.AIError as e:
    expect("HTTP 401: AIError with the message of the API (no retry)",
           "401" in str(e) and "Incorrect API key" in str(e), e)
del os.environ["OPENAI_API_KEY"]
if saved is not None:
    os.environ["OPENAI_API_KEY"] = saved
domena_ai = fresh
domena_ai.CACHE = tmp / "cache3"
domena_ai.post = fake_post

# ---------------------------------------------------------------- python -m opmvalid.domena add


def add(*args) -> tuple:
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        rc = domena.add(list(args))
    return rc, out.getvalue(), err.getvalue()


work = tmp / "set"
work.mkdir()
target = work / "knihovna.yaml"
shutil.copy(ROOT / "domeny" / "knihovna.yaml", target)
before = target.read_text(encoding="utf-8")
answers[:] = [envelope(), response({"tests": TESTS})]
rc, out, err = add(str(target), "Every process must yield something.")
expect("add: shown, nothing written, exit 0", rc == 0 and target.read_text(encoding="utf-8") == before
       and "Rule LIB-005" in out and "reading:     Every process yields" in out and "ok  test 2 (fail)" in out
       and "Nothing written" in out, out[-500:] + err)
rc, out, err = add(str(target), "Every process must yield something.", "--write")
s = domena.load(target)
new = next((r for r in s.rules if r.id == "LIB-005"), None)
expect("add --write: the kept answers (no new call), the rule in the set, the set loads",
       rc == 0 and not answers and new is not None and new.template == "link count" and len(new.tests) == 2
       and "origin:" in target.read_text(encoding="utf-8") and "Written: LIB-005" in out, out[-400:] + err)
expect("add --write: the comments and the witness of the file kept",
       "# a model that passes the norm" in target.read_text(encoding="utf-8") and s.witness is not None)
res = domena.check(target)
expect("add --write: check passes on the set with the new rule", res["ok"], domena.format_check(res))

SD = "OPL specification of Library\nSD: Library\n"
TESTS_SD = [{"kind": "ok", "opl": SD + "Lending consumes Book.\nLending yields Loan Record.", "findings": 0},
            {"kind": "fail", "opl": SD + "Lending consumes Book.\nLending affects Catalog System.", "findings": 1}]
answers[:] = [envelope("ambiguous", specs=(YIELDS, {"for": {"kind": "process", "in": "SD"},
                                                     "must": {"link": "result", "min": 1}})),
              response({"tests": TESTS_SD})]
rc, out, err = add(str(target), "Processes must yield.", "--write")
expect("add --write of an ambiguous sentence without N: refused", rc == 1 and "choose a candidate" in err, err)
rc, out, err = add(str(target), "Processes must yield.", "--write", "2")
expect("add --write 2: the second candidate written",
       rc == 0 and any(r.reading == "Every process shown in SD yields at least one object (result link)."
                       for r in domena.load(target).rules), out[-300:] + err)

TOOL = [{"kind": "ok", "opl": "Shaping consumes Blank.\nShaping yields Product.", "findings": 0},
        {"kind": "fail", "opl": "Shaping consumes Blank.\nShaping yields Product.\nShaping requires Tool.",
         "findings": 1}]
answers[:] = [envelope("ambiguous", specs=(YIELDS, {"for": {"kind": "link", "link": "instrument"},
                                                     "must_not": "exist"})), response({"tests": TOOL})]
rc, out, err = add(str(target), "No tool for any process.")
second = out.split("Candidate 2", 1)[-1]
expect("add: two candidates under one id each tested with its own shape (not the kept shape of the first)",
       "BAD test 2 (fail): 0 reports" in out.split("Candidate 2", 1)[0] and "ok  test 2 (fail): 1 reports" in second,
       out[-900:])

answers[:] = [envelope(specs=({"for": {"kind": "process", "in": "SD"}, "must": {"link": "result", "min": 1}},)),
              response({"tests": TESTS})]
rc, out, err = add(str(target), "Every process in SD must yield something.")
expect("add: a rule that needs OPD paragraphs, tests without them: both tests say the rule is not checked",
       out.count("the rule is not checked on this model: No OPD paragraphs") == 2, out[-700:])

wrong = [dict(TESTS[0]), {**TESTS[1], "findings": 3}]
answers[:] = [envelope(specs=({"for": {"kind": "process"}, "must": {"link": "consumption", "min": 1}},)),
              response({"tests": wrong})]
saved_text = target.read_text(encoding="utf-8")
rc, out, err = add(str(target), "Every process must consume something.", "--write")
expect("add --write when the AI's tests fail: not written, exit 1",
       rc == 1 and target.read_text(encoding="utf-8") == saved_text and "tests do not pass" in err and "BAD" in out,
       out[-400:] + err)

answers[:] = [envelope("unsupported", specs=(), note="not in the model")]
rc, out, err = add(str(target), "Lending must be fast.", "--no-tests")
expect("add of an unsupported sentence: exit 1, no test call", rc == 1 and "No rule to add" in out and not answers)


def no_key(*_):
    raise domena_ai.AIError("no API key: set OPENAI_API_KEY in the environment or in the file .env of the project")


domena_ai.post = no_key
rc, out, err = add(str(target), "Every object must be physical.", "--fresh")
expect("add without a key: exit 2 and the reason", rc == 2 and "OPENAI_API_KEY" in err, err)

# ---------------------------------------------------------------- a rule changed in its file (the web page)
domena.edit_rule(target, "LIB-004", enabled=False)              # a comment on its id line, a shape over lines
text = target.read_text(encoding="utf-8")
r4 = next(r for r in domena.load(target).rules if r.id == "LIB-004")
expect("edit: LIB-004 off, written after its id, the comments of the file kept",
       not r4.enabled and "  - id: LIB-004            # no template fits" in text and "    enabled: false\n" in text
       and "# a model that passes the norm" in text, text[:300])
domena.edit_rule(target, "LIB-004", enabled=True, severity="W")
r4 = next(r for r in domena.load(target).rules if r.id == "LIB-004")
expect("edit: on again (the same line), severity W", r4.enabled and r4.severity == "W"
       and target.read_text(encoding="utf-8").count("enabled:") == 1)
domena.edit_rule(target, "LIB-003", delete=True)
s = domena.load(target)
expect("edit: LIB-003 deleted, the others and the witness kept, the set loads",
       [r.id for r in s.rules][:3] == ["LIB-001", "LIB-002", "LIB-004"] and s.witness is not None
       and domena.check(target)["ok"], [r.id for r in s.rules])
try:
    domena.edit_rule(target, "LIB-999", enabled=False)
    expect("edit of an unknown rule: DomainError", False)
except domena.DomainError as e:
    expect("edit of an unknown rule: DomainError", "no rule LIB-999" in str(e), e)
domena_ai.post = fake_post
answers[:] = [envelope(), response({"tests": TESTS})]
calls = len(asked)
again = domena.propose_rule(target, "Every process must yield something.", fresh=True)
expect("propose again (fresh): the AI asked again (rule and tests), not the kept answer",
       len(asked) - calls == 2 and again["candidates"][0]["passed"] and not answers)

# ---------------------------------------------------------------- outside the templates: step 2, a SHACL shape
MORE = """dom:RULE a sh:NodeShape ; opm:rule "RULE" ;
    sh:targetClass opm:Process ;
    sh:sparql [ sh:prefixes opms:prefixes ; sh:select \"\"\"
        SELECT $this WHERE {
            $this a opm:Process .
            OPTIONAL { ?consumed opm:consumedBy $this }
            OPTIONAL { ?yielded opm:yieldedBy $this }
        }
        GROUP BY $this
        HAVING (COUNT(DISTINCT ?consumed) <= COUNT(DISTINCT ?yielded))\"\"\" ] ;
    sh:severity sh:Violation ; sh:message "the process does not consume more than it yields" ."""
MORE_TESTS = [{"kind": "ok", "opl": "Mixing consumes Flour.\nMixing consumes Water.\nMixing yields Dough.",
               "findings": 0},
              {"kind": "fail", "opl": "Packing consumes Box.\nPacking yields Parcel.\nPacking yields Label.",
               "findings": 1}]
SD_SHAPE = """dom:RULE a sh:NodeShape ; opm:rule "RULE" ;
    sh:targetClass opm:OPD ;
    sh:sparql [ sh:prefixes opms:prefixes ; sh:select \"\"\"
        SELECT $this WHERE {
            $this opm:label "SD" .
            OPTIONAL { ?object a opm:Object ; opm:shownIn $this }
            OPTIONAL { ?process a opm:Process ; opm:shownIn $this }
        }
        GROUP BY $this
        HAVING (COUNT(DISTINCT ?object) <= COUNT(DISTINCT ?process))\"\"\" ] ;
    sh:severity sh:Violation ; sh:message "SD does not show more objects than processes" ."""
SHOP = "OPL specification of Shop\nSD: Shop\nOrdering consumes Cart.\nOrdering yields Order.\n"
MORE_SENTENCE = "Every process must consume more objects than it yields."


def shape_answer(shape, paragraphs=False, status="ok") -> dict:
    return response({"status": status, "shape": shape, "needs_paragraphs": paragraphs,
                     "assumptions": ["every process, subprocesses too"], "note": ""})


domena_ai.post = fake_post
answers[:] = [envelope("outside", specs=(), note="a comparison of two numbers"), response({"tests": MORE_TESTS})]
calls = len(asked)
rc, out, err = add(str(target), MORE_SENTENCE)
expect("add, outside the templates: said, step 2 offered (--shape), no shape asked (the tests at the same time as "
       "step 1); exit 0",
       rc == 0 and "Outside the templates" in out and "--shape" in out and len(asked) - calls == 2 and not answers
       and {b["text"]["format"]["name"] for b in asked[calls:]} == {"domain_rule", "rule_tests"}, out + err)
answers[:] = [shape_answer(MORE.replace("opm:consumedBy", "opm:eatenBy")), shape_answer(MORE)]
calls = len(asked)
rc, out, err = add(str(target), MORE_SENTENCE, "--shape")
first = asked[calls]
expect("add --shape: step 1 and the tests kept; step 2 with its own instructions (the RDF, examples, the "
       "ontology); a term outside the ontology: one repair call; the shape's tests pass",
       rc == 0 and len(asked) - calls == 2 and first["text"]["format"]["name"] == "domain_shape"
       and "opm:subprocessOf" in first["input"][0]["content"] and "opm:yieldedBy" in first["input"][0]["content"]
       and "opm:eatenBy" in asked[calls + 1]["input"][-1]["content"] and "the shape was repaired" in out
       and "SHACL shape written by the AI" in out and "ok  test 2 (fail): 1 reports" in out, out[-900:] + err)
rc, out, err = add(str(target), MORE_SENTENCE, "--shape", "--write")
written = target.read_text(encoding="utf-8")
expect("add --shape --write: the AI's shape written from the kept answers", rc == 0 and "Written: LIB-" in out
       and "opm:consumedBy $this" in written, out[-300:] + err)
answers[:] = [envelope("outside", specs=(), note=""), shape_answer(SD_SHAPE, True),
              response({"tests": [{"kind": "ok", "opl": SHOP, "findings": 0},
                                  {"kind": "fail", "opl": SHOP + "Shipping is environmental.\nShipping affects Order.",
                                   "findings": 1}]})]
found = domena.propose_rule(target, "The SD must show more objects than processes.", shape=True)
c = found["candidates"][0]
expect("step 2 with needs_paragraphs: the flag on the candidate (without paragraphs: not checked), tests pass",
       c["raw"] and c["rule"].get("needs_paragraphs") is True and c["passed"], c)
answers[:] = [response({"status": "outside", "candidates": [], "note": ""}), shape_answer(None, status="unsupported"),
              response({"tests": MORE_TESTS})]
found = domena.propose_rule(target, "Every process must be fast.", shape=True)
expect("step 2 unsupported: no candidate, the tests (asked with step 1) not used", found["shape_status"] ==
       "unsupported" and not found["candidates"] and not found["tests"] and not answers)
default_spec = domena_ai.MODELS["spec"]
domena_ai.MODELS["spec"] = ("gpt-6.2-sol", "high")
answers[:] = [envelope()]
before = domena_ai.USAGE.usd
domena_ai.propose("Every object must be physical.", {}, cache=False)
expect("another effort for step 1: named in the request, priced by the price of the model",
       asked[-1]["model"] == "gpt-6.2-sol" and asked[-1]["reasoning"] == {"effort": "high"}
       and abs(domena_ai.USAGE.usd - before - (1000 * 2.00 + 3000 * 0.10 + 1500 * 10.00) / 1e6) < 1e-9)
domena_ai.MODELS["spec"] = default_spec

# ---------------------------------------------------------------- testy/mereni_nl.py (the measurement), no network
sys.path.insert(0, str(ROOT / "testy"))
import mereni_nl  # noqa: E402

AGENT = {"for": {"kind": "process"}, "must": {"link": "agent", "min": 1}}
FEATURE = {"for": {"kind": "thing", "name": "Car"}, "must": {"exhibits": ["Engine"]}}
PART = {"for": {"kind": "thing", "name": "Car"}, "must": {"consists_of": {"name": "Engine"}}}
CAR = "Driving requires Car.\nDriving yields Trip Log.\n"


def measured_post(body: dict) -> dict:
    """Answers by the sentence: NL-001 (one meaning), NL-021 (outside), NL-024 (ambiguous), NL-027 (unsupported)."""
    asked.append(body)
    question, name = body["input"][-1]["content"], body["text"]["format"]["name"]
    if name == "rule_tests" and "agent" in question:
        return response({"tests": [{"kind": "ok", "opl": "Nurse handles Admitting.\nAdmitting consumes Referral.\n"
                                    "Admitting yields Patient Record.", "findings": 0},
                                   {"kind": "fail", "opl": "Admitting consumes Referral.\nAdmitting yields Patient "
                                    "Record.", "findings": 1}]})
    if name == "rule_tests" and "Engine" in question:
        return response({"tests": [{"kind": "ok", "opl": "Car exhibits Engine.\n" + CAR, "findings": 0},
                                   {"kind": "fail", "opl": "Car exhibits Wheels.\n" + CAR, "findings": 1}]})
    if name == "rule_tests":
        return response({"tests": MORE_TESTS})
    if name == "domain_shape":
        return shape_answer(MORE)
    if "agent" in question:
        return envelope(specs=(AGENT,))
    if "Engine" in question:
        return envelope("ambiguous", specs=(FEATURE, PART))
    if "more objects than it yields" in question:
        return response({"status": "outside", "candidates": [], "note": "two numbers compared"})
    return envelope("unsupported", specs=(), note="a time at run time")


domena_ai.post, domena_ai.CACHE = measured_post, tmp / "cache4"
# a copy of the set in which NL-021 is outside the templates, with its shape (the test does not follow the set)
MORE_SHAPE = '''dom:RULE a sh:NodeShape ; opm:rule "RULE" ;
    sh:targetClass opm:Process ;
    sh:sparql [ sh:prefixes opms:prefixes ; sh:select """
        SELECT $this WHERE {
            $this a opm:Process .
            OPTIONAL { ?consumed opm:consumedBy $this }
            OPTIONAL { ?yielded opm:yieldedBy $this }
        }
        GROUP BY $this
        HAVING (COUNT(DISTINCT ?consumed) <= COUNT(DISTINCT ?yielded))""" ] ;
    sh:severity sh:Violation ; sh:message "the process does not consume more objects than it yields" .
'''
nl_data = yaml.safe_load(mereni_nl.SET.read_text(encoding="utf-8"))
for x in nl_data["sentences"]:
    if x["id"] == "NL-021":
        x["expect"], x["meanings"] = "outside", [{"shape": MORE_SHAPE, "models": x["meanings"][0]["models"]}]
NL_SET = tmp / "nl_sada.yaml"
NL_SET.write_text(yaml.safe_dump(nl_data, allow_unicode=True, sort_keys=False), encoding="utf-8")
_, nl_sentences, _ = mereni_nl.load_set(NL_SET)
picked = [x for x in nl_sentences if x["id"] in ("NL-001", "NL-021", "NL-024", "NL-027")]
folder, lines = tmp / "mereni", []
LOW, SOL = ("gpt-6.2-sol", "low"), ("gpt-6.2-sol", "medium")
calls = len(asked)
rc = mereni_nl.ask_step(NL_SET, folder, "spec", *LOW, picked, 1.0, True, True, lines.append)
expect("measurement --plan (step 1, Sol low): the calls and the estimate, nothing asked",
       rc == 0 and len(asked) == calls and "to ask (spec, gpt-6.2-sol, low): 10 calls for 4 sentences" in lines[0],
       lines)
rc = mereni_nl.ask_step(NL_SET, folder, "spec", *LOW, picked, 1.0, True, False, lines.append)
kept = json.loads((folder / "spec_sol_low.json").read_text(encoding="utf-8"))["sentences"]
expect("measurement step 1: 10 calls with Sol low (3 answers to the marked sentences), kept with model and usage; "
       "the models of the layer back as before",
       rc == 0 and len(asked) - calls == 10 and all(b["reasoning"] == {"effort": "low"} for b in asked[calls:])
       and sorted(kept["NL-024"]["runs"]) == ["0", "1", "2"]
       and kept["NL-001"]["runs"]["0"]["calls"][0]["effort"] == "low"
       and domena_ai.MODELS["spec"] == default_spec, (rc, len(asked) - calls, lines))
calls = len(asked)
rc = mereni_nl.ask_step(NL_SET, folder, "shape", *SOL, picked, 1.0, True, False, lines.append)
rc2 = mereni_nl.ask_step(NL_SET, folder, "tests", *SOL, picked, 1.0, True, False, lines.append)
expect("measurement step 2 (only the outside sentence) and tests (not the unsupported one): 1 + 3 calls",
       rc == rc2 == 0 and len(asked) - calls == 4 and (folder / "shape_sol_medium.json").exists()
       and (folder / "tests_sol_medium.json").exists(), lines)
lines.clear()
m = mereni_nl.evaluate(NL_SET, folder, picked, LOW, SOL, SOL, lines.append)
expect("measurement: the measures of the steps together",
       (m["strict"], m["covered"], m["honest"], m["detected"], m["shape_accepted"], m["shape_right"],
        m["stable"], m["stable_results"]) == (1, 1, 1, 1, 1, 1, 3, 3)
       and m["add"]["right rule written"] == 3 and m["agree"] == 3
       and abs(m["usd_spec"] - 4 * 0.0173) < 1e-9 and abs(m["usd_shape"] - 0.0173) < 1e-9
       and abs(m["usd_tests"] - 3 * 0.0173) < 1e-9, (m, lines))
calls = len(asked)
rc = mereni_nl.ask_step(NL_SET, folder, "spec", *LOW, picked, 1.0, True, False, lines.append)
expect("measurement again: the kept answers are not asked again", rc == 0 and len(asked) == calls)
lines.clear()
domena_ai.CACHE = tmp / "cache5"
rc = mereni_nl.ask_step(NL_SET, tmp / "capped", "spec", *SOL, picked, 0.02, True, False, lines.append)
capped = json.loads((tmp / "capped" / "spec_sol_medium.json").read_text(encoding="utf-8"))["sentences"]
expect("measurement: stops at the limit (two calls of 0.017 USD under 0.02 USD), the answers so far kept",
       rc == 3 and len(asked) - calls == 2 and "NL-001" in capped and "STOPPED" in lines[-1], (rc, lines))

shutil.rmtree(tmp, ignore_errors=True)
print(f"\nTOTAL ok {ok}, bad {bad}")
sys.exit(1 if bad else 0)
