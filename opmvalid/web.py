"""Webová stránka validátoru: pole na OPL, výsledek validace a model v RDF, na /pravidla doménové sady

Napojuje se na: web_pages.py, web_worker.py, web_sets.py

Použití:
python -m opmvalid.web [--port 8766] [--no-browser] [--timeout 120] [--ai-max-usd 1]
"""

from __future__ import annotations
import argparse
import json
import sys
import threading
import traceback
import webbrowser
from html import escape
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, quote, unquote, urlparse
from . import parser, rdf, rule_file, validate, web_pages
from .rule_sets import SEVERITIES, DomainError, load
from .web_sets import Refused, available, chosen, new_set, own_sets
from .web_worker import TIMEOUT, WORKER

PORT = 8766
PROFILES = ("iso", "opcloud")
LONGEST_SENTENCE = 1000
AI = {"max": 1.0, "spent": 0.0}     # limit a útrata AI od spuštění serveru (USD)
AI_LOCK = threading.Lock()
CHECK_LOCK = threading.Lock()       # tvary v cache jsou společné, kontrola běží vždy jen jedna
API_USAGE = """POST /api/check with JSON {"text": "...", "profile": "iso" | "opcloud",
"humans": ["A", "B"] or null, "primary_essence": null | "physical" | "informatical", "domain": ["name", ...] or
null}, or the same as form fields -> the report as JSON (as --format json); an unknown set = 400, over the time
limit = 503."""


# kontrola modelu

def humans_of(value) -> set | None:
    """Lidé ze seznamu nebo z "A, B", None = nezadáno (prázdné pole formuláře, null v JSON)"""
    if value is None:
        return None
    if isinstance(value, list):
        return {str(name).strip() for name in value if str(name).strip()}
    names = {name.strip() for name in str(value).split(",") if name.strip()}
    return names if str(value).strip() else None


def run_check(text: str, profile: str, humans: set | None, essence: str | None = None,
              paths: list[Path] | None = None) -> dict:
    if paths:
        return WORKER.check(text, profile, humans, essence or None, paths)
    with CHECK_LOCK:
        return validate.check(text, profile, humans, essence or None)


def page(text: str = "", profile: str = "iso", humans: str = "", domain: str = "") -> str:
    """Hlavní stránka, s textem i s výsledkem"""
    result = ""
    if text.strip():
        people = humans_of(humans)
        try:
            report = run_check(text, profile, people, None, chosen(domain))
            turtle = rdf.convert(parser.read(text), people, None).serialize(format="turtle")
            result = web_pages.result_html(validate.format_text(report, limit=False), turtle)
        except Refused as error:
            result = web_pages.refused_html(str(error))
    return web_pages.check_page(text, profile, humans, domain, result)


# změny v sadě

def set_post(name: str, form: dict) -> tuple[str, str]:
    """Formulář stránky sady: ("page", HTML) nebo po změně ("go", adresa další stránky)"""
    own = own_sets()
    if name not in own:
        return "page", web_pages.set_page(name, AI, "Ukázková sada je jen ke čtení." if name in available() else "")
    path = own[name]
    action = form.get("action")
    sentence = " ".join(form.get("sentence", "").split())
    severity = form.get("severity", "E")
    if severity not in SEVERITIES:
        severity = "E"
    try:
        if action in ("propose", "again", "shape"):
            shape = action == "shape" or form.get("shape") == "1"
            return "page", propose(name, path, sentence, severity, fresh=action == "again", shape=shape)
        if action == "delete" and form.get("rule") in rules_of(path):
            return "page", web_pages.set_page(name, AI, delete=form["rule"])
        if action == "write":
            message = write(path, sentence, severity, form)
        else:
            message = change_rule(path, action, form)
    except Refused as error:
        return "page", web_pages.set_page(name, AI, f"Nezkontrolováno: {error}", sentence=sentence, severity=severity)
    except DomainError as error:
        message = f"Nezměněno: {error}"
    return "go", f"/pravidla/{quote(name)}?msg={quote(message)}"


def propose(name: str, path: Path, sentence: str, severity: str, fresh: bool, shape: bool) -> str:
    """Stránka sady s návrhem AI"""
    problem = ""
    if not sentence or len(sentence) > LONGEST_SENTENCE:
        problem = f"Napiš pravidlo jednou anglickou větou (nejvýš {LONGEST_SENTENCE} znaků)."
    elif AI["spent"] >= AI["max"]:
        problem = f"Limit AI {AI['max']:.2f} USD od spuštění webu je vyčerpán (--ai-max-usd)."
    if problem:
        return web_pages.set_page(name, AI, problem, sentence=sentence, severity=severity)
    answer = WORKER.propose(path, sentence, severity, fresh=fresh, shape=shape)
    spend(answer["usd"])
    proposal = web_pages.proposal_html(name, answer["proposal"], answer["usd"])
    return web_pages.set_page(name, AI, proposal=proposal, sentence=sentence, severity=severity)


def spend(usd: float) -> None:
    with AI_LOCK:
        AI["spent"] += usd


def write(path: Path, sentence: str, severity: str, form: dict) -> str:
    """Zapíše vybraného kandidáta, vrátí zprávu"""
    if not form.get("candidate", "").isdigit():
        return "Chybí číslo kandidáta."
    answer = WORKER.write(path, sentence, severity, int(form["candidate"]), shape=form.get("shape") == "1")
    spend(answer["usd"])
    if answer["rc"] == 0:
        return f"Pravidlo {answer['rid']} přidáno."
    return f"Nepřidáno: {answer['message']}"


def rules_of(path: Path) -> dict:
    return {rule.id: rule for rule in load(path).rules}


def change_rule(path: Path, action: str | None, form: dict) -> str:
    """Zapne, vypne, smaže pravidlo nebo změní závažnost, vrátí zprávu"""
    rules = rules_of(path)
    rule_id = form.get("rule", "")
    if rule_id not in rules:
        return f"Pravidlo {rule_id!r} v sadě není."
    if action == "toggle":
        enabled = rules[rule_id].enabled
        rule_file.edit_rule(path, rule_id, enabled=not enabled)
        return f"Pravidlo {rule_id} {'vypnuto' if enabled else 'zapnuto'}."
    if action == "severity":
        rule_file.edit_rule(path, rule_id, severity=form.get("severity", ""))
        return f"Pravidlo {rule_id}: závažnost {form.get('severity')}."
    if action == "delete_yes":
        rule_file.edit_rule(path, rule_id, delete=True)
        return f"Pravidlo {rule_id} smazáno."
    return "Neznámá akce."


# API

def api_check(raw: bytes, content_type: str) -> tuple[dict, int]:
    """(odpověď JSON, kód HTTP)"""
    try:
        fields = json.loads(raw.decode("utf-8")) if content_type.startswith("application/json") else form_of(raw)
        text = fields.get("text")
        profile = fields.get("profile", "iso")
        humans = humans_of(fields.get("humans"))
        essence = fields.get("primary_essence") or None
        domain = fields.get("domain")
    except (ValueError, AttributeError) as error:
        return {"error": f"bad request: {error}"}, 400
    if not isinstance(text, str):
        return {"error": 'field "text" (string) is required'}, 400
    if profile not in PROFILES or essence not in (None, "physical", "informatical"):
        return {"error": "profile: iso | opcloud; primary_essence: physical | informatical"}, 400
    try:
        return run_check(text, profile, humans, essence, chosen(domain)), 200
    except Refused as error:
        return {"error": str(error)}, error.status


def form_of(raw: bytes) -> dict:
    """Pole odeslaného formuláře"""
    fields = parse_qs(raw.decode("utf-8"), keep_blank_values=True)
    return {name: values[-1] for name, values in fields.items()}


# server

class Handler(BaseHTTPRequestHandler):
    server_version = "opmvalid"

    def log_message(self, *args) -> None:
        """Požadavky se do konzole nevypisují"""

    def do_GET(self) -> None:
        self.safely(self.get)

    def do_POST(self) -> None:
        self.safely(self.post)

    def safely(self, answer) -> None:
        try:
            answer()
        except Exception:       # chyba programu se ukáže na stránce
            self.send(web_pages.message_page("Chyba", f"<pre>{escape(traceback.format_exc())}</pre>"), status=500)

    def get(self) -> None:
        address = urlparse(self.path)
        if address.path == "/":
            self.send(page())
        elif address.path == "/pravidla":
            self.send(web_pages.sets_page(AI))
        elif address.path.startswith("/pravidla/"):
            message = parse_qs(address.query).get("msg", [""])[-1]
            self.send(web_pages.set_page(self.set_name(), AI, message))
        elif address.path == "/api/check":
            self.send_json({"error": "use POST", "usage": API_USAGE}, 405)
        else:
            text = '<p>Stránka není. <a href="/">Validace OPL</a></p>'
            self.send(web_pages.message_page("Nenalezeno", text), status=404)

    def post(self) -> None:
        path = urlparse(self.path).path
        raw = self.rfile.read(int(self.headers.get("Content-Length") or 0))
        if path == "/api/check":
            answer, status = api_check(raw, self.headers.get("Content-Type", ""))
            self.send_json(answer, status)
        elif path == "/":
            form = form_of(raw)
            profile = form.get("profile")
            self.send(page(form.get("text", ""), profile if profile in PROFILES else "iso", form.get("humans", ""),
                           form.get("domain", "")))
        elif path == "/pravidla":
            form = form_of(raw)
            made, message = new_set(form.get("name", ""), form.get("prefix", ""), form.get("title", ""))
            if made:
                self.go(f"/pravidla/{quote(form['name'].strip())}?msg={quote(message)}")
            else:
                self.send(web_pages.sets_page(AI, message))
        elif path.startswith("/pravidla/"):
            kind, value = set_post(self.set_name(), form_of(raw))
            if kind == "go":
                self.go(value)
            else:
                self.send(value)
        else:
            self.send(web_pages.message_page("Nenalezeno", "<p>Stránka není.</p>"), status=404)

    def set_name(self) -> str:
        return unquote(urlparse(self.path).path.removeprefix("/pravidla/"))

    def send(self, body: str, content_type: str = "text/html; charset=utf-8", status: int = 200) -> None:
        data = body.encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def send_json(self, answer: dict, status: int = 200) -> None:
        self.send(json.dumps(answer, ensure_ascii=False, indent=2), "application/json; charset=utf-8", status)

    def go(self, location: str) -> None:
        """Po změně další stránka přes GET (obnovení stránky změnu nezopakuje)"""
        self.send_response(303)
        self.send_header("Location", location)
        self.send_header("Content-Length", "0")
        self.end_headers()


class Server(ThreadingHTTPServer):
    allow_reuse_address = False     # Windows by jinak pustily dva servery na stejný port
    daemon_threads = True


def server(port: int = PORT) -> Server:
    """Server na 127.0.0.1 (port 0 = jakýkoli volný)"""
    return Server(("127.0.0.1", port), Handler)


def warm_up() -> None:
    """Načte katalog a tvary předem, první kontrola pak nečeká"""
    for profile in PROFILES:
        run_check("", profile, None)


def main(argv: list[str]) -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    arguments = argparse.ArgumentParser(prog="python -m opmvalid.web",
                                        description="Web page: OPL -> RDF and SHACL report.")
    arguments.add_argument("--port", type=int, default=PORT, help=f"port on 127.0.0.1 (default {PORT})")
    arguments.add_argument("--no-browser", action="store_true", help="do not open the browser")
    arguments.add_argument("--timeout", type=float, default=TIMEOUT,
                           help=f"seconds for a check with domain rule sets (default {TIMEOUT:g})")
    arguments.add_argument("--ai-max-usd", type=float, default=AI["max"],
                           help="USD of the AI for proposals of rules since the server started "
                                f"(default {AI['max']:g})")
    options = arguments.parse_args(argv)
    WORKER.timeout = options.timeout
    AI["max"] = options.ai_max_usd
    try:
        running = server(options.port)
    except OSError:
        print(f"Port {options.port} is in use: the web page is probably already running, open "
              f"http://127.0.0.1:{options.port}/ (or start with --port <other>).")
        return 1
    url = f"http://127.0.0.1:{running.server_address[1]}/"
    print(f"opmvalid web: {url}  (stop with Ctrl+C)", flush=True)
    threading.Thread(target=warm_up, daemon=True).start()
    if not options.no_browser:
        webbrowser.open(url)
    try:
        running.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        running.server_close()
        WORKER.stop()
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
