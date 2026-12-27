"""Web a API: stejné výsledky jako příkazová řádka, doménové sady, špatné požadavky, časový limit a návrhy pravidel

Použití:
python testy/test_web.py
"""

from __future__ import annotations
import json
import os
import re
import sys
import tempfile
import threading
import urllib.error
import urllib.request
from html import unescape
from pathlib import Path
from urllib.parse import urlencode
from rdflib import Graph
from rdflib.compare import isomorphic
from podvrzena_ai import (
    MORE_SENTENCE, MORE_SHAPE, MORE_TESTS, YIELDS, YIELDS_TESTS, FakeApi, shape_answer, spec_answer, tests_answer)
from pokusy import INVALID, experiments
from spolecne import ROOT, Results, command
from opmvalid import domena_ai, validate, web, web_sets, web_worker

LIBRARY = ROOT / "domeny" / "knihovna.yaml"
FOLDER = Path(tempfile.mkdtemp(prefix="opm_web_"))
LENDING = "Lending consumes Book.\nLending requires Catalog.\n"
SENTENCE = "Every process must yield something."

results = Results()
expect = results.expect
server = web.server(0)


# požadavky

def call(path: str, data: bytes | None = None, content_type: str = "") -> tuple[int, str]:
    """(kód HTTP, text odpovědi)"""
    address = f"http://127.0.0.1:{server.server_address[1]}{path}"
    request = urllib.request.Request(address, data=data, headers={"Content-Type": content_type} if data else {})
    try:
        with urllib.request.urlopen(request) as answer:
            return answer.status, answer.read().decode("utf-8")
    except urllib.error.HTTPError as error:
        return error.code, error.read().decode("utf-8")


def api(**fields) -> tuple[int, dict]:
    status, text = call("/api/check", json.dumps(fields).encode("utf-8"), "application/json")
    return status, json.loads(text)


def form(path: str, **fields) -> str:
    """Stránka po odeslání formuláře"""
    return call(path, urlencode(fields).encode("utf-8"), "application/x-www-form-urlencoded")[1]


def check_form(text: str, profile: str = "iso", humans: str = "", domain: str = "") -> tuple[str, str, str]:
    """(stránka, výsledek validace, model v RDF)"""
    page = form("/", text=text, profile=profile, humans=humans, domain=domain)
    blocks = [unescape(block) for block in re.findall(r"<pre>(.*?)</pre>", page, re.S)]
    report, turtle = (blocks + ["", ""])[:2]
    return page, report, turtle


# hlavní stránka a API

def check_page() -> None:
    status, page = call("/")
    expect("empty page: field, no result", status == 200 and "<textarea" in page and "<pre>" not in page, status)
    expect("empty field: no result", "<pre>" not in check_form("  \n")[0])

    text = INVALID.read_text(encoding="utf-8")
    _, report, turtle = check_form(text, humans="Operator")
    _, out, _ = command(str(INVALID), "--humans", "Operator")
    expect("validation on the page = the command line", report == out.rstrip("\n"), report[-300:])
    file = FOLDER / "model.ttl"
    command(str(INVALID), "--humans", "Operator", "--turtle", str(file))
    expect("RDF on the page = the command line",
           isomorphic(Graph().parse(data=turtle, format="turtle"), Graph().parse(file, format="turtle")))
    page, report, _ = check_form(text, profile="opcloud", humans="Operator")
    expect("OPCloud profile on the page",
           "(profile opcloud)" in report and 'value="opcloud" selected' in page, report[-300:])
    _, report, turtle = check_form("Kávovar can be cold or hot.\r\nBrewing changes Kávovar from cold to warm.\r\n")
    expect("non-ASCII names and CRLF line endings",
           re.search(r"^E OPM-9-036\s+line 2", report, re.M) and "Kávovar" in report and "Kávovar" in turtle, report)

    _, out, _ = command(str(INVALID), "--format", "json", "--humans", "Operator")
    status, answer = api(text=text, profile="iso", humans=["Operator"])
    expect("API = the command line with --format json", status == 200 and answer == json.loads(out), status)
    answer = form("/api/check", text=text, profile="iso", humans="Operator")
    expect("API with form fields = with JSON", json.loads(answer) == json.loads(out), answer[:300])


def check_experiments() -> None:
    for experiment in experiments():
        report = check_form(experiment.text, humans=experiment.humans)[1]
        found = sorted({f"{severity} {code}" for severity, code in re.findall(r"^([EW]) (\S+)", report, re.M)})
        expect(f"page: {experiment.name} ({', '.join(experiment.expected)})", found == experiment.expected, found)
        humans = [name.strip() for name in experiment.humans.split(",")]
        _, answer = api(text=experiment.text, humans=humans)
        expect(f"API: {experiment.name}", answer == validate.check(experiment.text, "iso", set(humans)))


def check_wrong_requests() -> None:
    status, answer = api(profile="iso")
    expect("API without text: 400", status == 400 and "text" in answer["error"], answer)
    status, answer = api(text=LENDING, profile="xyz")
    expect("API with a wrong profile: 400", status == 400, answer)
    for name, body in (("broken JSON", b"{not json"), ("a JSON list", b"[1, 2]")):
        status, text = call("/api/check", body, "application/json")
        expect(f"API with {name}: 400", status == 400, text)
    status, text = call("/api/check")
    expect("API with GET: 405 and usage", status == 405 and "usage" in json.loads(text), text)
    expect("unknown page: 404", call("/nothing")[0] == 404)


# kontrola se sadou

def check_with_set() -> None:
    _, page = call("/")
    expect("page: the choice of a set, none by default",
           '<select name="domain"><option value="">žádná</option>' in page and '<option value="knihovna">' in page)
    file = FOLDER / "lending.opl"
    file.write_text(LENDING, encoding="utf-8")
    page, report, _ = check_form(LENDING, domain="knihovna")
    _, out, _ = command(str(file), "--domain", str(LIBRARY))
    expect("page with a set = the command line with --domain",
           report == out.rstrip("\n") and "[domain knihovna]" in report
           and '<option value="knihovna" selected>' in page, report[-400:])
    _, out, _ = command(str(file), "--domain", str(LIBRARY), "--format", "json")
    status, answer = api(text=LENDING, domain=["knihovna"])
    expect("API with a set = the command line", status == 200 and answer == json.loads(out), status)
    answer = form("/api/check", text=LENDING, domain="knihovna")
    expect("API with a set in the form fields", json.loads(answer) == json.loads(out), answer[:300])
    expect("API with an empty list of sets = the norm only",
           api(text=LENDING, domain=[])[1] == validate.check(LENDING))
    for wrong, reason in ((["nothing"], "no set 'nothing'"), (["../domeny/knihovna"], "not a name of a set"),
                          ("knihovna; rm", "not a name of a set"), (7, "a list of names")):
        status, answer = api(text=LENDING, domain=wrong)
        expect(f"API with domain {wrong!r}: 400", status == 400 and reason in answer["error"], answer)


def check_broken_sets() -> None:
    folder = FOLDER / "broken"
    folder.mkdir()
    web_sets.DIRS = [ROOT / "domeny", folder]
    (folder / "rozbita.yaml").write_text("domain: rozbita\nprefix: ROZ\nrules: 5\n", encoding="utf-8")
    _, page = call("/")
    expect("page: a broken set shown with the reason, not to be chosen",
           re.search(r'<option value="rozbita" disabled>rozbita - nelze použít: [^<]+</option>', page), page[-600:])
    status, answer = api(text=LENDING, domain=["rozbita"])
    expect("API with a broken set: 400 and the reason", status == 400 and "cannot be used" in answer["error"], answer)
    (folder / "kopie.yaml").write_text(LIBRARY.read_text(encoding="utf-8"), encoding="utf-8")
    status, answer = api(text=LENDING, domain=["knihovna"])
    expect("two files with the same set name: 400",
           status == 400 and "two files have the set name knihovna" in answer["error"], answer)
    web_sets.DIRS = [ROOT / "domeny"]


def check_time_limit() -> None:
    web.WORKER.timeout = 0.01
    status, answer = api(text=LENDING, domain=["knihovna"])
    expect("API over the time limit: 503, the worker stopped",
           status == 503 and "took longer than" in answer["error"] and web.WORKER.process is None, answer)
    page = check_form(LENDING, domain="knihovna")[0]
    expect("page over the time limit: the reason", "Nezkontrolováno: the check took longer" in page, page[-500:])
    web.WORKER.timeout = web_worker.TIMEOUT
    status, answer = api(text=LENDING, domain=["knihovna"])
    expect("the next check runs in a new worker", status == 200 and answer["domains"] == ["knihovna"], answer)


# vlastní sady (/pravidla)

def prepare_answers() -> None:
    """Odpovědi AI uložené předem, pracovní proces je jen přečte"""
    cache = FOLDER / "cache"
    os.environ["OPM_AI_CACHE"] = str(cache)
    os.environ["OPENAI_API_KEY"] = "sk-test-no-network"
    web.WORKER.stop()       # nový proces už čte tyto odpovědi
    fake = FakeApi()
    domena_ai.post = fake
    domena_ai.CACHE = cache
    fake.prepare(rule=[spec_answer(YIELDS)], tests=[tests_answer(YIELDS_TESTS)])
    domena_ai.propose(SENTENCE, {})
    domena_ai.propose_tests(SENTENCE, {})
    fake.prepare(rule=[spec_answer(status="outside", note="two numbers are compared")],
                 shape=[shape_answer(MORE_SHAPE)], tests=[tests_answer(MORE_TESTS)])
    domena_ai.propose(MORE_SENTENCE, {})
    domena_ai.propose_shape(MORE_SENTENCE, {})
    domena_ai.propose_tests(MORE_SENTENCE, {})


def check_own_set(own: Path) -> None:
    _, page = call("/pravidla")
    expect("/pravidla: the table of sets and the form of a new one",
           '<td><a href="/pravidla/knihovna">knihovna</a></td><td>Book lending rules</td><td>4</td><td>ukázka</td>'
           in page and 'name="prefix"' in page, page[-800:])
    _, page = call("/pravidla/knihovna")
    expect("the example set: its rules, only to read",
           "<td>LIB-001</td><td>zapnuto</td><td>E</td>" in page and "Ukázková sada, jen ke čtení." in page
           and 'value="propose"' not in page and 'value="delete"' not in page, page[-800:])
    before = LIBRARY.read_text(encoding="utf-8")
    page = form("/pravidla/knihovna", action="toggle", rule="LIB-001")
    expect("the example set: a change refused",
           "Ukázková sada je jen ke čtení." in page and LIBRARY.read_text(encoding="utf-8") == before)

    file = own / "zkouska.yaml"
    for name, prefix, reason in (("a/b", "AB", "jen písmena"), ("knihovna", "KN", "už existuje"),
                                 ("zkouska", "zk", "prefix")):
        page = form("/pravidla", name=name, prefix=prefix, title="")
        expect(f"a new set refused ({reason})", "Sada nezaložena" in page and reason in page and not file.exists())
    page = form("/pravidla", name="zkouska", prefix="ZK", title="Zkušební sada")
    expect("a new set: its page, offered on the main page",
           "Sada zkouska založena." in page and "<h1>zkouska - Zkušební sada</h1>" in page
           and "Zatím žádná pravidla." in page and '<option value="zkouska">' in call("/")[1], page[-800:])


def check_rule_from_sentence(own: Path) -> None:
    """Návrh, přidání, vypnutí, závažnost a smazání pravidla"""
    file = own / "zkouska.yaml"
    path = "/pravidla/zkouska"
    model = "Lending consumes Book.\nLending affects Catalog.\n"

    def severities() -> list[str]:
        """Závažnost hlášení ZK-001 na hlavní stránce"""
        return re.findall(r"^([EWI]) ZK-001\s+line 1", check_form(model, domain="zkouska")[1], re.M)

    page = form(path, action="propose", severity="W", sentence=SENTENCE)
    expect("a proposal: reading, tests, details, nothing written yet",
           "<b>Every process yields at least one object (result link).</b>" in page
           and "Testy: 2 z 2 prošly" in page and "Přidat do sady" in page and "Podrobnosti" in page
           and "Cena: 0.000 USD" in page and "ZK-001" not in file.read_text(encoding="utf-8"),
           unescape(page)[-1500:])
    page = form(path, action="write", severity="W", sentence=SENTENCE, candidate="1")
    text = file.read_text(encoding="utf-8")
    expect("added: the rule in the file and in the table",
           "Pravidlo ZK-001 přidáno." in page and "<td>ZK-001</td><td>zapnuto</td><td>W</td>" in page
           and "id: ZK-001" in text and "by: ai" in text, unescape(page)[-1500:])
    expect("added: the rule reports on the main page", severities() == ["W"], severities())
    page = form(path, action="toggle", rule="ZK-001")
    expect("switched off: not reported",
           "Pravidlo ZK-001 vypnuto." in page and "enabled: false" in file.read_text(encoding="utf-8")
           and severities() == [], page[-600:])
    form(path, action="toggle", rule="ZK-001")
    page = form(path, action="severity", rule="ZK-001", severity="E")
    expect("switched on with severity E: reported as E",
           "Pravidlo ZK-001: závažnost E." in page and severities() == ["E"], page[-600:])
    page = form(path, action="delete", rule="ZK-001")
    expect("delete asks first",
           "Smazat ZK-001: Every process yields" in page and "id: ZK-001" in file.read_text(encoding="utf-8"),
           page[-600:])
    page = form(path, action="delete_yes", rule="ZK-001")
    expect("deleted: gone from the file and the page",
           "Pravidlo ZK-001 smazáno." in page and "Zatím žádná pravidla." in page
           and "rules: []" in file.read_text(encoding="utf-8"), page[-600:])
    page = form(path, action="propose", severity="E", sentence="  ")
    expect("an empty sentence refused", "Napiš pravidlo jednou anglickou větou" in page, page[-500:])


def check_shape_from_sentence(own: Path) -> None:
    """Věta mimo šablony, tvar SHACL píše AI"""
    path = "/pravidla/zkouska"
    page = form(path, action="propose", severity="E", sentence=MORE_SENTENCE)
    expect("outside the templates: SHACL by the AI offered",
           "Požadavek je mimo šablony." in page and 'value="shape"' in page and "Přidat do sady" not in page,
           unescape(page)[-1200:])
    page = form(path, action="shape", severity="E", sentence=MORE_SENTENCE)
    expect("SHACL by the AI: tests passed, can be added",
           "Tvar SHACL napsaný AI" in page and "Testy: 2 z 2 prošly" in page and "Přidat do sady" in page
           and '<input type="hidden" name="shape" value="1">' in page, unescape(page)[-1500:])
    page = form(path, action="write", severity="E", sentence=MORE_SENTENCE, candidate="1", shape="1")
    expect("SHACL by the AI: added to the set",
           "Pravidlo ZK-001 přidáno." in page
           and "opm:consumedBy $this" in (own / "zkouska.yaml").read_text(encoding="utf-8"), page[-600:])
    web.AI["max"] = 0.0
    page = form(path, action="propose", severity="E", sentence=SENTENCE)
    expect("over the limit of the AI: no proposal",
           "Limit AI 0.00 USD" in page and "Přidat do sady" not in page, page[-500:])


def main() -> int:
    threading.Thread(target=server.serve_forever, daemon=True).start()
    check_page()
    check_experiments()
    check_wrong_requests()
    check_with_set()
    check_broken_sets()
    check_time_limit()
    own = FOLDER / "own"
    own.mkdir()
    web_sets.DIRS = [ROOT / "domeny", own]
    prepare_answers()
    check_own_set(own)
    check_rule_from_sentence(own)
    check_shape_from_sentence(own)
    web.WORKER.stop()
    server.shutdown()
    return results.finish()


if __name__ == "__main__":
    sys.exit(main())
