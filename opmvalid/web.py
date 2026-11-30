"""Local web page: a field for OPL text, the validation report and the model in RDF (plain HTML, standard library).
/pravidla: the domain rule sets and a rule from an English sentence. A check with a set and the AI run in a worker
process with a time limit. Only on 127.0.0.1.

API (no page, for other programs): POST /api/check with JSON {"text": "...", "profile": "iso" | "opcloud",
"humans": ["A", "B"] or null, "primary_essence": null | "physical" | "informatical", "domain": ["name", ...] or
null}, or the same as form fields -> the report as JSON (as --format json); an unknown set = 400, over the time
limit = 503.

Usage: python -m opmvalid.web [--port 8766] [--no-browser] [--timeout 120] [--ai-max-usd 1]
"""
from __future__ import annotations

import argparse
import html
import json
import queue
import re
import subprocess
import sys
import threading
import traceback
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, quote, unquote, urlparse

import yaml

from . import VERSION, config, domena, domena_ai, parser, rdf, validate

PORT = 8766
TIMEOUT = 120.0               # seconds for a check with domain rule sets
AI_TIMEOUT = 300.0            # seconds for a proposal of the AI (the call, a repair call, the tests)
AI = {"max": 1.0, "spent": 0.0}     # USD of the AI since the server started, and the limit
AI_LOCK = threading.Lock()
CHECK = threading.Lock()      # one validation at a time (the cached shape graphs are shared)
esc = html.escape
PLACEHOLDER = "Put OPL here.."
DIRS = [config.DOMAINS, config.DOMAINS / "local"]
NAME = re.compile(r"[A-Za-z0-9_-]+")


class Refused(Exception):
    """A request the server does not run (a set that cannot be used, a check over the time limit); status, message."""

    def __init__(self, status: int, message: str):
        super().__init__(message)
        self.status = status


# ---------------------------------------------------------------- domain rule sets on the server

def available() -> dict:
    """name -> (path, None) for each set of DIRS that loads, or (path, reason) for one that does not."""
    found = {}
    for folder in DIRS:
        for path in sorted(folder.glob("*.yaml")) if folder.is_dir() else []:
            try:
                name, reason = domena.load(path).name, None
            except domena.DomainError as e:
                m = re.search(r"(?m)^domain:\s*([A-Za-z0-9_-]+)", path.read_text(encoding="utf-8", errors="replace"))
                name, reason = (m.group(1) if m else path.stem), str(e)
            found.setdefault(name, []).append((path, reason))
    out = {}
    for name, files in found.items():
        if len(files) > 1:
            where = ", ".join(str(f.relative_to(config.DOMAINS.parent)) if f.is_relative_to(config.DOMAINS.parent)
                              else str(f) for f, _ in files)
            out[name] = (files[0][0], f"two files have the set name {name}: {where}")
        else:
            out[name] = files[0]
    return dict(sorted(out.items()))


def chosen(names) -> list:
    """The paths of the named sets (a list of names, or "a, b"); Refused 400 for a wrong, unknown or broken name."""
    if names is None or names == "" or names == []:
        return []
    if isinstance(names, str):
        names = [n.strip() for n in names.split(",") if n.strip()]
    if not isinstance(names, list) or not all(isinstance(n, str) for n in names):
        raise Refused(400, 'field "domain": a list of names of domain rule sets')
    sets, out = available(), []
    for n in names:
        if not NAME.fullmatch(n):
            raise Refused(400, f"domain: {n!r} is not a name of a set (letters, digits, _ and -; no paths)")
        if n not in sets:
            raise Refused(400, f"domain: no set {n!r} on the server (sets: {', '.join(sets) or 'none'})")
        path, reason = sets[n]
        if reason:
            raise Refused(400, f"domain: the set {n!r} cannot be used: {reason}")
        out.append(path)
    return out


# ---------------------------------------------------------------- the worker for checks with sets

def serve_worker() -> None:
    """The worker process (python -m opmvalid.web --worker): one job per line of stdin, one answer per line of
    stdout (JSON: status ok / domain / error). A check with domain rule sets (text, profile, humans, essence, paths),
    or kind propose (path, sentence, severity, fresh) / write (path, sentence, severity, candidate): a rule from a
    sentence, as python -m opmvalid.domena add."""
    sys.stdin.reconfigure(encoding="utf-8")
    sys.stdout.reconfigure(encoding="utf-8")
    for line in sys.stdin:
        job = json.loads(line)
        try:
            if job.get("kind") == "propose":
                found = domena.propose_rule(job["path"], job["sentence"], job["severity"], fresh=job["fresh"],
                                            shape=job.get("shape", False))
                answer = {"status": "ok", "proposal": domena.public(found), "usd": found["usage"]["usd"]}
            elif job.get("kind") == "write":
                found = domena.propose_rule(job["path"], job["sentence"], job["severity"],
                                            shape=job.get("shape", False))
                rc, message = domena.write_candidate(found, job["candidate"])
                answer = {"status": "ok", "rc": rc, "message": message, "rid": found["rid"],
                          "usd": found["usage"]["usd"]}
            else:
                sets = [domena.load(Path(p)) for p in job["paths"]]
                humans = set(job["humans"]) if job["humans"] is not None else None
                answer = {"status": "ok", "report": validate.check(job["text"], job["profile"], humans,
                                                                   job["essence"], domain=sets)}
        except domena.DomainError as e:
            answer = {"status": "domain", "message": str(e)}
        except domena_ai.AIError as e:
            answer = {"status": "ai", "message": str(e)}
        except Exception:  # noqa: BLE001 - reported to the page like any other defect
            answer = {"status": "error", "message": traceback.format_exc()}
        sys.stdout.write(json.dumps(answer, ensure_ascii=False) + "\n")
        sys.stdout.flush()


class Worker:
    """One process for the checks with domain rule sets: a check over the time limit is stopped (the process is
    ended, and started again for the next check). Its own program (not multiprocessing), so that it does not depend
    on the script that started the server."""

    def __init__(self, timeout: float = TIMEOUT):
        self.timeout, self.process, self.answers = timeout, None, None
        self.lock = threading.Lock()

    def start(self) -> None:
        self.process = subprocess.Popen([sys.executable, "-m", "opmvalid.web", "--worker"], cwd=config.HERE.parent,
                                        stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True, encoding="utf-8")
        self.answers = queue.Queue()
        threading.Thread(target=self.read, args=(self.process, self.answers), daemon=True).start()

    @staticmethod
    def read(process, answers) -> None:
        for line in process.stdout:
            answers.put(line)
        answers.put(None)                       # the process ended

    def stop(self) -> None:
        if self.process is not None:
            self.process.kill()
            self.process.wait()
        self.process = self.answers = None

    def ask(self, job: dict, timeout: float, stopped: str) -> dict:
        """One job in the worker; over the time limit the worker is ended and Refused 503 (stopped) raised."""
        with self.lock:
            if self.process is None or self.process.poll() is not None:
                self.start()
            self.process.stdin.write(json.dumps(job, ensure_ascii=False) + "\n")
            self.process.stdin.flush()
            try:
                line = self.answers.get(timeout=timeout)
            except queue.Empty:
                self.stop()
                raise Refused(503, stopped) from None
            if line is None:
                self.stop()
                raise RuntimeError("the worker process for the domain rule sets ended unexpectedly")
        answer = json.loads(line)
        if answer["status"] == "domain":
            raise Refused(400, f"domain: {answer['message']}")
        if answer["status"] == "ai":
            raise Refused(502, f"the AI could not be asked: {answer['message']}")
        if answer["status"] == "error":
            raise RuntimeError(answer["message"])
        return answer

    def check(self, text: str, profile: str, humans: set | None, essence: str | None, paths: list) -> dict:
        job = {"text": text, "profile": profile, "humans": sorted(humans) if humans is not None else None,
               "essence": essence, "paths": [str(p) for p in paths]}
        names = ", ".join(Path(p).stem for p in paths)
        return self.ask(job, self.timeout, f"the check took longer than {self.timeout:g} s and was stopped (domain "
                                           f"rules: {names}); a rule of the set may be too heavy for this model")[
            "report"]

    def propose(self, path: Path, sentence: str, severity: str, fresh: bool = False, shape: bool = False) -> dict:
        """The AI's proposal for a sentence (domena.propose_rule, without objects): proposal, usd. shape: step 2,
        a SHACL shape by the AI, for a sentence outside the templates."""
        limit = max(self.timeout, AI_TIMEOUT)
        job = {"kind": "propose", "path": str(path), "sentence": sentence, "severity": severity, "fresh": fresh,
               "shape": shape}
        return self.ask(job, limit, f"the proposal took longer than {limit:g} s and was stopped")

    def write(self, path: Path, sentence: str, severity: str, candidate: int, shape: bool = False) -> dict:
        """Candidate n of the (kept) proposal written into the set: rc, message, rid, usd."""
        limit = max(self.timeout, AI_TIMEOUT)
        job = {"kind": "write", "path": str(path), "sentence": sentence, "severity": severity,
               "candidate": candidate, "shape": shape}
        return self.ask(job, limit, f"the proposal took longer than {limit:g} s and was stopped")


WORKER = Worker()


def humans_of(value) -> set | None:
    """Form: "A, B" (empty = not given, the agent rules are not checked). JSON: a list (empty = nobody) or null."""
    if value is None:
        return None
    if isinstance(value, list):
        return {str(h).strip() for h in value if str(h).strip()}
    value = str(value).strip()
    return {h.strip() for h in value.split(",") if h.strip()} if value else None


def run_check(text: str, profile: str, humans: set | None, essence: str | None = None,
              paths: list | None = None) -> dict:
    """The norm only: in this process. With domain rule sets: in the worker, with the time limit."""
    if paths:
        return WORKER.check(text, profile, humans, essence or None, paths)
    with CHECK:
        return validate.check(text, profile, humans, essence or None)


def page(text: str = "", profile: str = "iso", humans: str = "", domain: str = "") -> str:
    result = ""
    if text.strip():
        try:
            report = run_check(text, profile, humans_of(humans), None, chosen(domain))
            turtle = rdf.convert(parser.read(text), humans_of(humans), None).serialize(format="turtle")
            result = (f'<h2 id="vysledek">Výsledek validace</h2>\n'
                      f'<pre>{esc(validate.format_text(report, limit=False))}</pre>\n'
                      f'<h2 id="rdf">Model v RDF (Turtle)</h2>\n<pre>{esc(turtle)}</pre>\n')
        except Refused as e:
            result = f'<h2 id="vysledek">Výsledek validace</h2>\n<p>Nezkontrolováno: {esc(str(e))}</p>\n'
    options = "".join(f'<option value="{v}"{" selected" if v == profile else ""}>{label}</option>'
                      for v, label in (("iso", "ISO 19450"), ("opcloud", "OPCloud")))
    domains = '<option value="">žádná</option>' + "".join(
        f'<option value="{esc(n)}" disabled>{esc(n)} – nelze použít: {esc(reason[:150])}</option>' if reason else
        f'<option value="{esc(n)}"{" selected" if n == domain else ""}>{esc(n)} – {esc(domena.load(path).title)}'
        '</option>' for n, (path, reason) in available().items())
    return f"""<!doctype html>
<html lang="cs"><head><meta charset="utf-8"><title>Validace OPL</title></head>
<body>
<h1>Validace OPL</h1>
<p>OPL -> RDF -> SHACL validation</p>
<p><a href="/pravidla">Doménová pravidla</a></p>
<form method="post" action="/" accept-charset="utf-8">
<p><textarea name="text" rows="18" cols="110" placeholder="{esc(PLACEHOLDER)}">{esc(text)}</textarea></p>
<p>Profil: <select name="profile">{options}</select>
Domain rules: <select name="domain">{domains}</select>
Humans: <input name="humans" size="40" value="{esc(humans)}">
<button type="submit">Zkontrolovat</button></p>
</form>
{result}</body></html>
"""


# ---------------------------------------------------------------- the pages of domain rules

SEVERITY = {"E": "E", "W": "W", "I": "I"}


def own_sets() -> dict:
    """name -> path of the sets of one's own (the last folder of DIRS) that load: rules may be added and changed."""
    return {n: path for n, (path, reason) in available().items() if not reason and path.parent == DIRS[-1]}


def new_set(name: str, prefix: str, title: str) -> tuple:
    """A new empty set of one's own: (made, message for the page)."""
    name, prefix, title = name.strip(), prefix.strip(), " ".join(title.split()) or name.strip()
    if not NAME.fullmatch(name):
        return False, f"Sada nezaložena: jméno {name!r} smí mít jen písmena, číslice, _ a -."
    if name in available():
        return False, f"Sada nezaložena: sada {name!r} už existuje."
    folder = DIRS[-1]
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"{name}.yaml"
    path.write_text("# Domain rule set made on the web page (/pravidla); rules are added there or by hand.\n"
                    f"domain: {name}\nprefix: {json.dumps(prefix)}\ntitle: {json.dumps(title, ensure_ascii=False)}\n"
                    "ontology: 1\n\nrules: []\n", encoding="utf-8", newline="\n")
    try:
        domena.load(path)
    except domena.DomainError as e:
        path.unlink(missing_ok=True)
        return False, f"Sada nezaložena: {e}"
    return True, f"Sada {name} založena."


def html_page(title: str, body: str) -> str:
    return f"""<!doctype html>
<html lang="cs"><head><meta charset="utf-8"><title>{esc(title)}</title></head>
<body>
{body}
<p>OPM validator {VERSION} · AI: {AI["spent"]:.3f} / {AI["max"]:.2f} USD</p>
</body></html>
"""


def note(message: str) -> str:
    return f"<p><b>{esc(message)}</b></p>\n" if message else ""


def sets_page(message: str = "") -> str:
    rows = []
    for n, (path, reason) in available().items():
        kind = "vlastní" if path.parent == DIRS[-1] else "ukázka"
        if reason:
            rows.append(f'<tr><td>{esc(n)}</td><td colspan="2">nelze použít: {esc(reason)}</td>'
                        f"<td>{kind}</td></tr>")
        else:
            s = domena.load(path)
            rows.append(f'<tr><td><a href="/pravidla/{quote(n)}">{esc(n)}</a></td><td>{esc(s.title)}</td>'
                        f"<td>{len(s.rules)}</td><td>{kind}</td></tr>")
    table = ('<table border="1" cellpadding="4">\n<tr><th>Sada</th><th>Název</th><th>Pravidel</th><th>Druh</th></tr>\n'
             + "\n".join(rows) + "\n</table>") if rows else "<p>Žádné sady.</p>"
    return html_page("Doménová pravidla", f"""<p><a href="/">Validace OPL</a></p>
<h1>Doménová pravidla</h1>
{note(message)}{table}
<h2>Nová sada</h2>
<form method="post" action="/pravidla" accept-charset="utf-8">
<p>Jméno <input name="name" size="16" placeholder="moje"> Předpona <input name="prefix" size="6" placeholder="MOJ">
Název <input name="title" size="30" placeholder="Moje pravidla"> <button type="submit">Založit</button></p>
</form>""")


def hidden(**fields) -> str:
    return "".join(f'<input type="hidden" name="{k}" value="{esc(str(v))}">' for k, v in fields.items())


def proposal_html(name: str, p: dict, usd: float) -> str:
    """The AI's proposal: per candidate its reading, assumptions, tests in one line and Add; details folded."""
    parts = [f"<h2>Návrh</h2>\n<p>„{esc(p['sentence'])}“</p>"]
    if p["status"] == "ambiguous":
        parts.append(f"<p>Nejasná věta: {esc(p['note'])}</p>")
    if p["status"] == "unsupported":
        parts.append(f"<p>AI pravidlo odmítla: {esc(p['note'])}</p>")
    shaped = {"shape": "1"} if p["shape_asked"] else {}
    if p["status"] == "outside" and not p["shape_asked"]:
        parts.append(f"<p><b>Požadavek je mimo šablony.</b> {esc(p['note'])}</p>\n"
                     f'<form method="post" action="/pravidla/{quote(name)}" accept-charset="utf-8">'
                     + hidden(sentence=p["sentence"], severity=p["severity"])
                     + '<p><button name="action" value="shape">Vygenerovat pravidlo SHACL pomocí AI</button> '
                     f"({esc(p['shape_model'])}: trvá déle a stojí víc)</p></form>")
    if p["shape_asked"] and p["shape_status"] != "ok":
        parts.append(f"<p>AI tvar SHACL nenapsala: {esc(p['shape_note'])}</p>")
    cands = [] if p["status"] == "unsupported" else p["candidates"]
    if not cands and p["status"] not in ("unsupported", "outside"):
        parts.append("<p>Žádný kandidát.</p>")
    for c in cands:
        if len(cands) > 1:
            parts.append(f"<h3>Kandidát {c['n']}</h3>")
        if not c["usable"]:
            parts.append(f"<p>Nejde použít: {esc('; '.join(c['problems']))}</p>")
            continue
        parts.append(f"<p><b>{esc(c['reading'] or 'Tvar SHACL napsaný AI (žádná šablona nesedí).')}</b></p>")
        if c["raw"] and c["rule"].get("needs_paragraphs"):
            parts.append("<p>Potřebuje odstavce OPD (bez nich se nekontroluje).</p>")
        if c["assumptions"]:
            parts.append("<ul>" + "".join(f"<li>{esc(a)}</li>" for a in c["assumptions"]) + "</ul>")
        done = sum(not r["problems"] for r in c["results"])
        parts.append(f"<p>Testy: {done} z {len(c['results'])} prošly</p>" if c["results"] else "<p>Bez testů</p>")
        if c["passed"]:
            parts.append(f'<form method="post" action="/pravidla/{quote(name)}" accept-charset="utf-8">'
                         + hidden(sentence=p["sentence"], severity=p["severity"], candidate=c["n"], **shaped)
                         + '<button name="action" value="write">Přidat do sady</button></form>')
        details = []
        if c["rule"].get("spec") is not None:
            details.append("<p>Zápis</p>\n<pre>" + esc(yaml.safe_dump(c["rule"]["spec"], sort_keys=False,
                                                                      allow_unicode=True).strip()) + "</pre>")
        details.append(f"<p>SHACL</p>\n<pre>{esc(c['shape'].strip())}</pre>")
        if c["results"]:
            rows = "\n".join(
                f"<tr><td>{j}</td><td>{r['kind']}</td><td>{r['got']}</td><td>{r['want']}</td>"
                f"<td>{'ok' if not r['problems'] else esc('; '.join(r['problems']))}</td>"
                f"<td><pre>{esc(r['opl'].strip())}</pre></td></tr>" for j, r in enumerate(c["results"], 1))
            details.append('<p>Testy</p>\n<table border="1" cellpadding="4">\n<tr><th>#</th><th>Druh</th>'
                           "<th>Hlášení</th><th>Očekáváno</th><th>Výsledek</th><th>Model</th></tr>\n"
                           f"{rows}\n</table>")
        parts.append("<details><summary>Podrobnosti</summary>\n" + "\n".join(details) + "\n</details>")
    parts.append(f'<form method="post" action="/pravidla/{quote(name)}" accept-charset="utf-8">'
                 + hidden(sentence=p["sentence"], severity=p["severity"], **shaped)
                 + f'<p><button name="action" value="again">Navrhnout znovu</button> Cena: {usd:.3f} USD</p></form>')
    return "\n".join(parts) + "\n"


def set_page(name: str, message: str = "", proposal: str = "", sentence: str = "", severity: str = "E",
             confirm: str | None = None) -> str:
    sets = available()
    if name not in sets or sets[name][1]:
        return sets_page(f"Sada {name!r} není k dispozici." if name not in sets else
                         f"Sada {name} nelze použít: {sets[name][1]}")
    path = sets[name][0]
    s, own = domena.load(path), path.parent == DIRS[-1]
    if own:
        severities = "".join(f'<option{" selected" if v == severity else ""}>{v}</option>' for v in SEVERITY)
        form = f"""<form method="post" action="/pravidla/{quote(name)}" accept-charset="utf-8">
<p><textarea name="sentence" rows="2" cols="100"
placeholder="Every process must yield something.">{esc(sentence)}</textarea></p>
<p>Závažnost <select name="severity">{severities}</select>
<button name="action" value="propose">Navrhnout pravidlo</button></p>
</form>"""
    else:
        form = "<p>Ukázková sada, jen ke čtení.</p>"
    box = ""
    if confirm:
        rule = next(r for r in s.rules if r.id == confirm)
        box = (f'<form method="post" action="/pravidla/{quote(name)}" accept-charset="utf-8">'
               f"{hidden(rule=confirm)}<p><b>Smazat {esc(confirm)}: {esc(rule.reading or rule.text)}?</b> "
               '<button name="action" value="delete_yes">Smazat</button> '
               f'<a href="/pravidla/{quote(name)}">Zpět</a></p></form>\n')
    rows = []
    for r in s.rules:
        inside = [f"<p>Věta: {esc(r.text)}</p>"]
        if r.spec is not None:
            inside.append("<pre>" + esc(yaml.safe_dump(r.spec, sort_keys=False, allow_unicode=True).strip())
                          + "</pre>")
        inside.append(f"<pre>{esc(r.shape.strip())}</pre>\n<p>Testů: {len(r.tests)}</p>")
        cells = (f"<td>{esc(r.id)}</td><td>{'zapnuto' if r.enabled else 'vypnuto'}</td><td>{r.severity}</td>"
                 f"<td><details><summary>{esc(r.reading or r.text)}</summary>\n{''.join(inside)}</details></td>")
        if own:
            options = "".join(f'<option{" selected" if v == r.severity else ""}>{v}</option>' for v in SEVERITY)
            cells += (f'<td><form method="post" action="/pravidla/{quote(name)}" accept-charset="utf-8">'
                      f"{hidden(rule=r.id)}"
                      f'<button name="action" value="toggle">{"Vypnout" if r.enabled else "Zapnout"}</button> '
                      f'<select name="severity">{options}</select> '
                      '<button name="action" value="severity">Změnit</button> '
                      '<button name="action" value="delete">Smazat</button></form></td>')
        rows.append(f"<tr>{cells}</tr>")
    head = "<tr><th>Kód</th><th>Stav</th><th>Závažnost</th><th>Pravidlo</th>" + ("<th></th>" if own else "")
    head += "</tr>"
    table =(f'<table border="1" cellpadding="4">\n{head}\n' + "\n".join(rows) + "\n</table>") if rows else \
        "<p>Zatím žádná pravidla.</p>"
    links = '<p><a href="/">Validace OPL</a> · <a href="/pravidla">Sady</a></p>'
    return html_page(f"{name} – doménová pravidla", f"""{links}
<h1>{esc(name)} – {esc(s.title)}</h1>
{note(message)}{form}
{proposal}{box}<h2>Pravidla</h2>
{table}""")


def set_post(name: str, f: dict) -> tuple:
    """A form of a set page: ("page", html) or ("go", the page to show next, after a change)."""
    here = f"/pravidla/{quote(name)}"
    own = own_sets()
    if name not in own:
        return "page", set_page(name, "Ukázková sada je jen ke čtení." if name in available() else "")
    action, path = f.get("action"), own[name]
    sentence, severity = " ".join(f.get("sentence", "").split()), f.get("severity", "E")
    severity = severity if severity in SEVERITY else "E"
    rid = f.get("rule", "")
    try:
        if action in ("propose", "again", "shape"):
            if not sentence or len(sentence) > 1000:
                return "page", set_page(name, "Napiš pravidlo jednou anglickou větou (nejvýš 1000 znaků).",
                                        sentence=sentence, severity=severity)
            with AI_LOCK:
                over = AI["spent"] >= AI["max"]
            if over:
                return "page", set_page(name, f"Limit AI {AI['max']:.2f} USD od spuštění webu je vyčerpán "
                                              "(--ai-max-usd).", sentence=sentence, severity=severity)
            answer = WORKER.propose(path, sentence, severity, fresh=action == "again",
                                    shape=action == "shape" or f.get("shape") == "1")
            with AI_LOCK:
                AI["spent"] += answer["usd"]
            return "page", set_page(name, proposal=proposal_html(name, answer["proposal"], answer["usd"]),
                                    sentence=sentence, severity=severity)
        if action == "write":
            if not f.get("candidate", "").isdigit():
                return "go", f"{here}?msg={quote('Chybí číslo kandidáta.')}"
            answer = WORKER.write(path, sentence, severity, int(f["candidate"]), shape=f.get("shape") == "1")
            with AI_LOCK:
                AI["spent"] += answer["usd"]
            said = f"Pravidlo {answer['rid']} přidáno." if answer["rc"] == 0 else f"Nepřidáno: {answer['message']}"
            return "go", f"{here}?msg={quote(said)}"
        rules = {r.id: r for r in domena.load(path).rules}
        if rid not in rules:
            return "go", f"{here}?msg={quote(f'Pravidlo {rid!r} v sadě není.')}"
        if action == "toggle":
            domena.edit_rule(path, rid, enabled=not rules[rid].enabled)
            said = f"Pravidlo {rid} {'vypnuto' if rules[rid].enabled else 'zapnuto'}."
        elif action == "severity":
            domena.edit_rule(path, rid, severity=f.get("severity", ""))
            said = f"Pravidlo {rid}: závažnost {f.get('severity')}."
        elif action == "delete":
            return "page", set_page(name, confirm=rid)
        elif action == "delete_yes":
            domena.edit_rule(path, rid, delete=True)
            said = f"Pravidlo {rid} smazáno."
        else:
            said = "Neznámá akce."
    except Refused as e:
        return "page", set_page(name, f"Nezkontrolováno: {e}", sentence=sentence, severity=severity)
    except domena.DomainError as e:
        said = f"Nezměněno: {e}"
    return "go", f"{here}?msg={quote(said)}"


class Handler(BaseHTTPRequestHandler):
    server_version = "opmvalid"

    def log_message(self, fmt, *args):  # quiet console
        pass

    def send(self, body: str, ctype: str = "text/html; charset=utf-8", status: int = 200):
        data = body.encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def send_json(self, obj, status: int = 200):
        self.send(json.dumps(obj, ensure_ascii=False, indent=2), "application/json; charset=utf-8", status)

    def go(self, location: str):
        """After a change: show the next page by GET (a reload does not repeat the change)."""
        self.send_response(303)
        self.send_header("Location", location)
        self.send_header("Content-Length", "0")
        self.end_headers()

    def form(self, raw: bytes) -> dict:
        return {k: v[-1] for k, v in parse_qs(raw.decode("utf-8"), keep_blank_values=True).items()}

    def do_GET(self):
        self.safely(self.get)

    def do_POST(self):
        self.safely(self.post)

    def safely(self, fn):
        try:
            fn()
        except Exception:  # noqa: BLE001 - a local tool: show the traceback
            self.send("<!doctype html><meta charset=\"utf-8\"><title>Chyba</title><pre>"
                      + esc(traceback.format_exc()) + "</pre>", status=500)

    def get(self):
        path = urlparse(self.path).path
        if path == "/":
            self.send(page())
        elif path == "/pravidla":
            self.send(sets_page())
        elif path.startswith("/pravidla/"):
            query = parse_qs(urlparse(self.path).query)
            self.send(set_page(unquote(path[len("/pravidla/"):]), query.get("msg", [""])[-1]))
        elif path == "/api/check":
            self.send_json({"error": "use POST", "usage": __doc__.split("API (no page, for other programs): ", 1)[1]
                           .split("\n\n")[0]}, 405)
        else:
            self.send("<!doctype html><meta charset=\"utf-8\"><title>Nenalezeno</title><p>Stránka není. "
                      '<a href="/">Validace OPL</a></p>', status=404)

    def post(self):
        path = urlparse(self.path).path
        raw = self.rfile.read(int(self.headers.get("Content-Length") or 0))
        if path == "/":
            f = self.form(raw)
            profile = f.get("profile", "iso") if f.get("profile") in ("iso", "opcloud") else "iso"
            self.send(page(f.get("text", ""), profile, f.get("humans", ""), f.get("domain", "")))
        elif path == "/pravidla":
            f = self.form(raw)
            made, message = new_set(f.get("name", ""), f.get("prefix", ""), f.get("title", ""))
            if made:
                self.go(f"/pravidla/{quote(f['name'].strip())}?msg={quote(message)}")
            else:
                self.send(sets_page(message))
        elif path.startswith("/pravidla/"):
            kind, value = set_post(unquote(path[len("/pravidla/"):]), self.form(raw))
            self.go(value) if kind == "go" else self.send(value)
        elif path == "/api/check":
            try:
                if self.headers.get("Content-Type", "").startswith("application/json"):
                    d = json.loads(raw.decode("utf-8"))
                    text, profile, humans = d.get("text"), d.get("profile", "iso"), humans_of(d.get("humans"))
                    essence, domain = d.get("primary_essence") or None, d.get("domain")
                else:
                    f = self.form(raw)
                    text, profile, humans = f.get("text"), f.get("profile", "iso"), humans_of(f.get("humans"))
                    essence, domain = f.get("primary_essence") or None, f.get("domain")
            except (ValueError, AttributeError) as e:
                return self.send_json({"error": f"bad request: {e}"}, 400)
            if not isinstance(text, str):
                return self.send_json({"error": "field \"text\" (string) is required"}, 400)
            if profile not in ("iso", "opcloud") or essence not in (None, "physical", "informatical"):
                return self.send_json({"error": "profile: iso | opcloud; primary_essence: physical | informatical"},
                                      400)
            try:
                self.send_json(run_check(text, profile, humans, essence, chosen(domain)))
            except Refused as e:
                self.send_json({"error": str(e)}, e.status)
        else:
            self.send("<!doctype html><meta charset=\"utf-8\"><title>Nenalezeno</title><p>Stránka není.</p>",
                      status=404)


class Server(ThreadingHTTPServer):
    # no SO_REUSEADDR: on Windows it lets a second server bind the same port silently
    allow_reuse_address = False
    daemon_threads = True


def server(port: int = PORT) -> ThreadingHTTPServer:
    """The server on 127.0.0.1 (port 0 = any free port); the caller runs serve_forever()."""
    return Server(("127.0.0.1", port), Handler)


def warm_up() -> None:
    """Load the catalogue and the shapes of both profiles, so the first check on the page is quick."""
    for profile in ("iso", "opcloud"):
        run_check("", profile, None)


def main(argv: list[str]) -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(prog="python -m opmvalid.web", description="Web page: OPL -> RDF and SHACL report.")
    ap.add_argument("--port", type=int, default=PORT, help=f"port on 127.0.0.1 (default {PORT})")
    ap.add_argument("--no-browser", action="store_true", help="do not open the browser")
    ap.add_argument("--timeout", type=float, default=TIMEOUT,
                    help=f"seconds for a check with domain rule sets (default {TIMEOUT:g})")
    ap.add_argument("--ai-max-usd", type=float, default=AI["max"],
                    help=f"USD of the AI for proposals of rules since the server started (default {AI['max']:g})")
    ap.add_argument("--worker", action="store_true", help=argparse.SUPPRESS)    # the worker process, see Worker
    a = ap.parse_args(argv)
    if a.worker:
        serve_worker()
        return 0
    WORKER.timeout, AI["max"] = a.timeout, a.ai_max_usd
    try:
        srv = server(a.port)
    except OSError:
        print(f"Port {a.port} is in use: the web page is probably already running, open http://127.0.0.1:{a.port}/ "
              f"(or start with --port <other>).")
        return 1
    url = f"http://127.0.0.1:{srv.server_address[1]}/"
    print(f"opmvalid web: {url}  (stop with Ctrl+C)", flush=True)
    threading.Thread(target=warm_up, daemon=True).start()
    if not a.no_browser:
        webbrowser.open(url)
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        srv.server_close()
        WORKER.stop()
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
