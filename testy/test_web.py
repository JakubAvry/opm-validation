"""Test of the web page and the API: they give the same as the command line (text, RDF, JSON), also with domain rule
sets; wrong input (400, 404, 405), the time limit (503), the experiments of testy/pokusy.py.

Usage (in the repository root): python testy/test_web.py
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import tempfile
import threading
import urllib.error
import urllib.request
from html import unescape
from pathlib import Path
from urllib.parse import urlencode

import rdflib
from rdflib.compare import isomorphic

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "testy"))
sys.stdout.reconfigure(encoding="utf-8")
from opmvalid import validate, web  # noqa: E402
from pokusy import CHYBNY, pokusy  # noqa: E402

srv = web.server(0)
threading.Thread(target=srv.serve_forever, daemon=True).start()
BASE = f"http://127.0.0.1:{srv.server_address[1]}"
ok = bad = 0


def expect(name, cond, info=""):
    global ok, bad
    ok += bool(cond)
    bad += not cond
    print(f"{'ok ' if cond else 'BAD'} {name}{'' if cond else '  ' + str(info)[:600]}")


def call(path, data=None, ctype=None):
    req = urllib.request.Request(BASE + path, data=data, headers={"Content-Type": ctype} if ctype else {})
    try:
        with urllib.request.urlopen(req) as r:
            return r.status, r.read().decode("utf-8"), r.headers.get("Content-Type", "")
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode("utf-8"), e.headers.get("Content-Type", "")


def api(obj):
    return call("/api/check", json.dumps(obj).encode("utf-8"), "application/json")


def form(path, fields):
    return call(path, urlencode(fields).encode("utf-8"), "application/x-www-form-urlencoded")


def blocks(page):
    """(validation text, Turtle) from the two <pre> blocks of the page."""
    pres = [unescape(p) for p in re.findall(r"<pre>(.*?)</pre>", page, re.S)]
    return (pres + [None, None])[:2]


def cli(*args):
    return subprocess.run([sys.executable, "-m", "opmvalid", *args], cwd=ROOT, capture_output=True, text=True,
                          encoding="utf-8")


# the page without and with text
st, page, _ = call("/")
expect("empty page: field, no result", st == 200 and "<textarea" in page and "<pre>" not in page, st)
st, page, _ = form("/", {"text": "  \n", "profile": "iso", "humans": ""})
expect("empty field: no result", st == 200 and "<pre>" not in page, st)

text = CHYBNY.read_text(encoding="utf-8")
st, page, _ = form("/", {"text": text, "profile": "iso", "humans": "Operator"})
report_text, turtle = blocks(page)
r = cli(str(CHYBNY), "--humans", "Operator")
expect("validation on the page = text of the command line", report_text == r.stdout.rstrip("\n"),
       (report_text or "")[-300:])
ttl = Path(tempfile.mkdtemp()) / "model.ttl"
cli(str(CHYBNY), "--humans", "Operator", "--turtle", str(ttl))
try:
    g_page = rdflib.Graph().parse(data=turtle, format="turtle")
    g_cli = rdflib.Graph().parse(ttl, format="turtle")
    expect(f"RDF on the page = --turtle of the command line ({len(g_page)} triples)", isomorphic(g_page, g_cli),
           (len(g_page), len(g_cli)))
except Exception as e:  # noqa: BLE001
    expect("RDF on the page readable", False, repr(e))
st, page, _ = form("/", {"text": text, "profile": "opcloud", "humans": "Operator"})
expect("OPCloud profile on the page", "(profile opcloud)" in (blocks(page)[0] or "")
       and 'value="opcloud" selected' in page, blocks(page)[0])

# every experiment: page and API
for p in pokusy():
    st, page, _ = form("/", {"text": p["text"], "profile": p["profile"], "humans": p["humans"]})
    got = sorted({f"{m.group(1)} {m.group(2)}" for m in re.finditer(r"^([EW]) (\S+)", blocks(page)[0] or "", re.M)})
    expect(f"experiment {p['n']} on the page: {', '.join(p['ceka'])}", got == p["ceka"], got)
    humans = [h.strip() for h in p["humans"].split(",")]
    st, body, ctype = api({"text": p["text"], "profile": p["profile"], "humans": humans})
    expect(f"experiment {p['n']} in the API = validate.check",
           st == 200 and ctype.startswith("application/json")
           and json.loads(body) == validate.check(p["text"], p["profile"], set(humans)), (st, body[:300]))

# API = command line --format json
r = cli(str(CHYBNY), "--format", "json", "--humans", "Operator")
st, body, _ = api({"text": text, "profile": "iso", "humans": ["Operator"]})
expect("API = command line --format json", json.loads(body) == json.loads(r.stdout), body[:300])
st, body2, _ = form("/api/check", {"text": text, "profile": "iso", "humans": "Operator"})
expect("API with form fields = API with JSON", json.loads(body2) == json.loads(body), body2[:300])

# wrong input
st, body, _ = api({"profile": "iso"})
expect("API without text: 400", st == 400 and "text" in json.loads(body)["error"], (st, body))
st, body, _ = api({"text": "Brewing yields Tea.", "profile": "xyz"})
expect("API with a wrong profile: 400", st == 400, (st, body))
st, body, _ = call("/api/check", b"{not json", "application/json")
expect("API with broken JSON: 400", st == 400, (st, body))
st, body, _ = call("/api/check", b"[1, 2]", "application/json")
expect("API with a JSON list: 400", st == 400, (st, body))
st, body, _ = call("/api/check")
expect("API with GET: 405 and usage", st == 405 and "usage" in json.loads(body), (st, body))
st, body, _ = call("/nothing")
expect("unknown page: 404", st == 404, st)

# non-ASCII text, CRLF line endings from the browser
st, page, _ = form("/", {"text": "Kávovar can be cold or hot.\r\nBrewing changes Kávovar from cold to warm.\r\n",
                         "profile": "iso", "humans": ""})
report_text, turtle = blocks(page)
expect("non-ASCII and CRLF: name kept, finding on line 2",
       "Kávovar" in (report_text or "") and re.search(r"^E OPM-9-036\s+line 2", report_text or "", re.M)
       and "Kávovar" in (turtle or ""), report_text)

# domain rule sets: the choice on the page, the field domain of the API, the time limit
LIBRARY = ROOT / "domeny" / "knihovna.yaml"
model = "Lending consumes Book.\nLending requires Catalog.\n"
model_file = Path(tempfile.mkdtemp()) / "lending.opl"
model_file.write_text(model, encoding="utf-8")
st, page, _ = call("/")
expect("page: the choice of a set, none by default", '<select name="domain"><option value="">žádná</option>' in page
       and re.search(r'<option value="knihovna">knihovna – [^<]+</option>', page), page[-900:])
st, page, _ = form("/", {"text": model, "profile": "iso", "humans": "", "domain": "knihovna"})
r = cli(str(model_file), "--domain", str(LIBRARY))
expect("page with a set = text of the command line with --domain",
       blocks(page)[0] == r.stdout.rstrip("\n") and "[domain knihovna]" in (blocks(page)[0] or "")
       and '<option value="knihovna" selected>' in page, (blocks(page)[0] or "")[-400:])
r = cli(str(model_file), "--domain", str(LIBRARY), "--format", "json")
st, body, _ = api({"text": model, "profile": "iso", "domain": ["knihovna"]})
expect("API with a set = command line --format json --domain", st == 200 and json.loads(body) == json.loads(r.stdout)
       and json.loads(body)["domains"] == ["knihovna"], (st, body[:300]))
st, body2, _ = form("/api/check", {"text": model, "profile": "iso", "domain": "knihovna"})
expect("API with a set in the form fields = with JSON", st == 200 and json.loads(body2) == json.loads(body), body2[:300])
st, body, _ = api({"text": model, "profile": "iso", "domain": []})
expect("API with an empty list of sets = the norm only", st == 200 and json.loads(body) == validate.check(model),
       body[:300])
for wrong, why in ((["nothing"], "no set 'nothing'"), (["../domeny/knihovna"], "not a name of a set"),
                   ("knihovna; rm", "not a name of a set"), (7, "a list of names")):
    st, body, _ = api({"text": model, "profile": "iso", "domain": wrong})
    expect(f"API with domain {wrong!r}: 400 ({why})", st == 400 and why in json.loads(body)["error"], (st, body))

extra = Path(tempfile.mkdtemp())
(extra / "rozbita.yaml").write_text("domain: rozbita\nprefix: ROZ\nrules:\n  - id: ROZ-001\n    text: x\n"
                                    "    spec: {for: {kind: process}, must: {link: result, minimum: 1}}\n",
                                    encoding="utf-8")
web.DIRS = [ROOT / "domeny", extra]
st, page, _ = call("/")
expect("page: a set that does not load is shown with the reason, not to be chosen",
       re.search(r'<option value="rozbita" disabled>rozbita – nelze použít: [^<]+</option>', page), page[-900:])
st, body, _ = api({"text": model, "profile": "iso", "domain": ["rozbita"]})
expect("API with a set that does not load: 400 with the reason",
       st == 400 and "cannot be used" in json.loads(body)["error"], (st, body))
(extra / "kopie.yaml").write_text(LIBRARY.read_text(encoding="utf-8"), encoding="utf-8")
st, body, _ = api({"text": model, "profile": "iso", "domain": ["knihovna"]})
expect("two files with the same set name: 400, both named", st == 400 and "two files have the set name knihovna"
       in json.loads(body)["error"], (st, body))
web.DIRS = [ROOT / "domeny", ROOT / "domeny" / "local"]

web.WORKER.timeout = 0.01
st, body, _ = api({"text": model, "profile": "iso", "domain": ["knihovna"]})
expect("a check with a set over the time limit: 503, stopped", st == 503 and "longer than 0.01 s"
       in json.loads(body)["error"] and web.WORKER.process is None, (st, body))
st, page, _ = form("/", {"text": model, "profile": "iso", "humans": "", "domain": "knihovna"})
expect("page over the time limit: the reason instead of the result", "Nezkontrolováno: the check took longer" in page,
       page[-500:])
web.WORKER.timeout = web.TIMEOUT
st, body, _ = api({"text": model, "profile": "iso", "domain": ["knihovna"]})
expect("after a stopped check the next one runs (a new worker)", st == 200 and json.loads(body)["domains"]
       == ["knihovna"], (st, body[:300]))
# the page /pravidla: a rule from a sentence; the answers of the AI are kept beforehand in a cache of the test (the
# worker reads them: no network, nothing paid; a wrong key in case an answer is missing)
from opmvalid import domena_ai  # noqa: E402

own, cache = Path(tempfile.mkdtemp()), Path(tempfile.mkdtemp())
web.DIRS = [ROOT / "domeny", own]
os.environ["OPM_AI_CACHE"], os.environ["OPENAI_API_KEY"] = str(cache), "sk-test-no-network"
web.WORKER.stop()                                   # the next worker starts with this cache
SENTENCE = "Every process must yield something."


OUTSIDE = "Every process must consume more objects than it yields."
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


def fake_answer(body: dict) -> dict:
    name, question = body["text"]["format"]["name"], body["input"][-1]["content"]
    if name == "rule_tests" and "more objects" in question:
        obj = {"tests": [{"kind": "ok", "opl": "Mixing consumes Flour.\nMixing consumes Water.\nMixing yields Dough.",
                          "findings": 0},
                         {"kind": "fail", "opl": "Packing consumes Box.\nPacking yields Parcel.\nPacking yields Label.",
                          "findings": 1}]}
    elif name == "rule_tests":
        obj = {"tests": [{"kind": "ok", "opl": "Lending consumes Book.\nLending yields Loan Record.", "findings": 0},
                         {"kind": "fail", "opl": "Lending consumes Book.\nLending affects Catalog.", "findings": 1}]}
    elif name == "domain_shape":
        obj = {"status": "ok", "shape": MORE, "needs_paragraphs": False, "assumptions": [], "note": ""}
    elif "more objects" in question:
        obj = {"status": "outside", "candidates": [], "note": "two numbers are compared"}
    else:
        obj = {"status": "ok", "candidates": [{"spec": json.dumps({"for": {"kind": "process"}, "must": {
            "link": "result", "min": 1}}), "assumptions": []}], "note": ""}
    return {"status": "completed", "output": [{"type": "message", "content": [{"type": "output_text",
                                                                               "text": json.dumps(obj)}]}],
            "usage": {"input_tokens": 4000, "input_tokens_details": {"cached_tokens": 3000}, "output_tokens": 1500}}


real = (domena_ai.post, domena_ai.CACHE)
domena_ai.post, domena_ai.CACHE = fake_answer, cache
domena_ai.propose(SENTENCE, {})
domena_ai.propose_tests(SENTENCE, {})
domena_ai.propose(OUTSIDE, {})
domena_ai.propose_shape(OUTSIDE, {})
domena_ai.propose_tests(OUTSIDE, {})
domena_ai.post, domena_ai.CACHE = real

st, page, _ = call("/pravidla")
expect("/pravidla: the table of sets (the example set linked), the form of a new set, a link from the main page",
       st == 200 and '<td><a href="/pravidla/knihovna">knihovna</a></td><td>Book lending rules</td><td>4</td>'
       '<td>ukázka</td>' in page and 'name="prefix"' in page and 'href="/pravidla"' in call("/")[1], page[-800:])
st, page, _ = call("/pravidla/knihovna")
expect("the page of the example set: its rules (reading folded with the sentence and SHACL), no form, no buttons",
       st == 200 and "<td>LIB-001</td><td>zapnuto</td><td>E</td><td><details><summary>Every process yields at least "
       "one object (result link).</summary>" in page and "Ukázková sada, jen ke čtení." in page
       and 'value="propose"' not in page and 'value="delete"' not in page, page[-800:])
for fields, why in (({"name": "a/b", "prefix": "AB"}, "jen písmena"), ({"name": "knihovna", "prefix": "KN"},
                                                                      "už existuje"),
                    ({"name": "zkouska", "prefix": "zk"}, "prefix")):
    st, page, _ = form("/pravidla", {"title": "", **fields})
    expect(f"a new set refused ({why})", "Sada nezaložena" in page and why in page
           and not (own / "zkouska.yaml").exists(), re.findall(r"<b>[^<]*nezaložena[^<]*", page))
st, page, _ = form("/pravidla", {"name": "zkouska", "prefix": "ZK", "title": "Zkušební sada"})
expect("a new set of one's own: created, its page (form, no rules yet), offered on the main page",
       "Sada zkouska založena." in page and (own / "zkouska.yaml").exists() and "<h1>zkouska – Zkušební sada</h1>"
       in page and 'value="propose"' in page and "Zatím žádná pravidla." in page
       and '<option value="zkouska">zkouska – Zkušební sada</option>' in call("/")[1], page[-800:])
st, page, _ = form("/pravidla/zkouska", {"action": "propose", "severity": "W", "sentence": SENTENCE})
expect("a proposal: the reading, tests in one line, Add, details folded (spec, SHACL, test table), propose again",
       "<p><b>Every process yields at least one object (result link).</b></p>" in page
       and "<p>Testy: 2 z 2 prošly</p>" in page and 'value="write">Přidat do sady</button>' in page
       and "<details><summary>Podrobnosti</summary>" in page and "sh:targetClass opm:Process" in page
       and 'value="again">Navrhnout znovu</button> Cena: 0.000 USD' in page
       and "id: ZK-001" not in (own / "zkouska.yaml").read_text(encoding="utf-8"), unescape(page)[-1500:])
st, page, _ = form("/pravidla/zkouska", {"action": "write", "severity": "W", "sentence": SENTENCE, "candidate": "1"})
written = (own / "zkouska.yaml").read_text(encoding="utf-8")
expect("added: the rule in the set (severity, tests, origin) and in its table",
       "Pravidlo ZK-001 přidáno." in page and "id: ZK-001" in written and "severity: W" in written
       and "by: ai" in written and "<td>ZK-001</td><td>zapnuto</td><td>W</td>" in page, unescape(page)[-1500:])
model = "Lending consumes Book.\nLending affects Catalog.\n"


def zk_reports() -> list:
    st, page, _ = form("/", {"text": model, "profile": "iso", "humans": "", "domain": "zkouska"})
    return re.findall(r"^([EWI]) ZK-001\s+line 1", blocks(page)[0] or "", re.M)


expect("the new rule at work on the main page (W)", zk_reports() == ["W"], zk_reports())
st, page, _ = form("/pravidla/zkouska", {"action": "toggle", "rule": "ZK-001"})
expect("switched off: shown, written in the file, not reported", "Pravidlo ZK-001 vypnuto." in page
       and "<td>ZK-001</td><td>vypnuto</td>" in page and "enabled: false" in (own / "zkouska.yaml").read_text(
           encoding="utf-8") and zk_reports() == [], page[-600:])
st, page, _ = form("/pravidla/zkouska", {"action": "toggle", "rule": "ZK-001"})
st, page, _ = form("/pravidla/zkouska", {"action": "severity", "rule": "ZK-001", "severity": "E"})
expect("switched on again and severity E: reported as E", "Pravidlo ZK-001: závažnost E." in page
       and "<td>ZK-001</td><td>zapnuto</td><td>E</td>" in page and zk_reports() == ["E"], page[-600:])
st, page, _ = form("/pravidla/zkouska", {"action": "delete", "rule": "ZK-001"})
expect("delete asks first, nothing deleted yet", "Smazat ZK-001: Every process yields" in page
       and 'value="delete_yes"' in page and "id: ZK-001" in (own / "zkouska.yaml").read_text(encoding="utf-8"),
       page[-600:])
st, page, _ = form("/pravidla/zkouska", {"action": "delete_yes", "rule": "ZK-001"})
expect("deleted: gone from the file and the page, the set still loads (rules: [])",
       "Pravidlo ZK-001 smazáno." in page and "Zatím žádná pravidla." in page
       and "rules: []" in (own / "zkouska.yaml").read_text(encoding="utf-8"), page[-600:])
library_text = LIBRARY.read_text(encoding="utf-8")
st, page, _ = form("/pravidla/knihovna", {"action": "toggle", "rule": "LIB-001"})
expect("the example set (in git) is only read: nothing changed", "Ukázková sada je jen ke čtení." in page
       and LIBRARY.read_text(encoding="utf-8") == library_text, page[-500:])
st, page, _ = form("/pravidla/zkouska", {"action": "propose", "severity": "E", "sentence": "  "})
expect("an empty sentence: asked to write one", "Napiš pravidlo jednou anglickou větou" in page, page[-500:])
st, page, _ = form("/pravidla/zkouska", {"action": "propose", "severity": "E", "sentence": OUTSIDE})
expect("outside the templates: said, the AI's SHACL offered by a button, nothing to add yet",
       "Požadavek je mimo šablony." in page and 'value="shape">Vygenerovat pravidlo SHACL pomocí AI</button>' in page
       and "Přidat do sady" not in page, unescape(page)[-1200:])
st, page, _ = form("/pravidla/zkouska", {"action": "shape", "severity": "E", "sentence": OUTSIDE})
expect("SHACL by the AI (step 2): the shape as the candidate, tests passed, Add (marked as a shape)",
       "Tvar SHACL napsaný AI" in page and "<p>Testy: 2 z 2 prošly</p>" in page
       and '<input type="hidden" name="shape" value="1">' in page and "Přidat do sady" in page,
       unescape(page)[-1500:])
st, page, _ = form("/pravidla/zkouska", {"action": "write", "severity": "E", "sentence": OUTSIDE, "candidate": "1",
                                         "shape": "1"})
expect("the AI's shape added to the set", "Pravidlo ZK-001 přidáno." in page
       and "opm:consumedBy $this" in (own / "zkouska.yaml").read_text(encoding="utf-8"), page[-600:])
web.AI["max"] = 0.0
st, page, _ = form("/pravidla/zkouska", {"action": "propose", "severity": "E", "sentence": SENTENCE})
expect("over the limit of the AI: no proposal asked", "Limit AI 0.00 USD" in page and "Přidat do sady" not in page,
       page[-500:])
web.AI["max"] = 1.0
web.WORKER.stop()

srv.shutdown()
print(f"\nTOTAL ok {ok}, bad {bad}")
sys.exit(1 if bad else 0)
