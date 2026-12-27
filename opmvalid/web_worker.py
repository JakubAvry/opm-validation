"""Pracovní proces webu: kontrola s doménovou sadou a návrhy AI, s časovým limitem

Pravidlo sady může být na velký model moc náročné, proces jde na rozdíl od vlákna ukončit
Server posílá úkoly po řádcích JSON na vstup procesu, odpovědi čte z výstupu:
{"kind": "check"...}    text a sady -> hlášení
{"kind": "propose"...}  věta -> návrh AI
{"kind": "write"...}    věta a číslo kandidáta -> pravidlo v sadě
"""

from __future__ import annotations
import json
import queue
import subprocess
import sys
import threading
import traceback
from pathlib import Path
from . import config, domena_ai, proposals, validate
from .rule_sets import DomainError, load
from .web_sets import Refused

TIMEOUT = 120.0     # vteřin na kontrolu se sadou
AI_TIMEOUT = 300.0      # vteřin na návrh AI


# v pracovním procesu

def check_job(job: dict) -> dict:
    sets = [load(path) for path in job["paths"]]
    humans = None if job["humans"] is None else set(job["humans"])
    return {"report": validate.check(job["text"], job["profile"], humans, job["essence"], domain=sets)}


def propose_job(job: dict) -> dict:
    proposal = proposals.propose_rule(job["path"], job["sentence"], job["severity"], fresh=job["fresh"],
                                      shape=job["shape"])
    return {"proposal": proposals.public(proposal), "usd": proposal["usage"]["usd"]}


def write_job(job: dict) -> dict:
    """Návrh se bere z uložených odpovědí AI"""
    proposal = proposals.propose_rule(job["path"], job["sentence"], job["severity"], shape=job["shape"])
    code, message = proposals.write_candidate(proposal, job["candidate"])
    return {"rc": code, "message": message, "rid": proposal["rid"], "usd": proposal["usage"]["usd"]}


JOBS = {"check": check_job, "propose": propose_job, "write": write_job}


def main() -> None:
    sys.stdin.reconfigure(encoding="utf-8")
    sys.stdout.reconfigure(encoding="utf-8")
    for line in sys.stdin:
        job = json.loads(line)
        try:
            answer = {"status": "ok", **JOBS[job["kind"]](job)}
        except DomainError as error:
            answer = {"status": "domain", "message": str(error)}
        except domena_ai.AIError as error:
            answer = {"status": "ai", "message": str(error)}
        except Exception:       # chyba se ukáže na stránce
            answer = {"status": "error", "message": traceback.format_exc()}
        print(json.dumps(answer, ensure_ascii=False), flush=True)


# na straně serveru

class Worker:
    """Jeden pracovní proces, spustí se při prvním úkolu a po překročení limitu znovu"""

    def __init__(self, timeout: float = TIMEOUT):
        self.timeout = timeout
        self.process = None
        self.answers = None
        self.lock = threading.Lock()

    def start(self) -> None:
        self.process = subprocess.Popen([sys.executable, "-m", "opmvalid.web_worker"], cwd=config.HERE.parent,
                                        stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True, encoding="utf-8")
        self.answers = queue.Queue()
        threading.Thread(target=self.read, args=(self.process, self.answers), daemon=True).start()

    @staticmethod
    def read(process: subprocess.Popen, answers: queue.Queue) -> None:
        for line in process.stdout:
            answers.put(line)
        answers.put(None)       # proces skončil

    def stop(self) -> None:
        if self.process is not None:
            self.process.kill()
            self.process.wait()
        self.process = None
        self.answers = None

    def ask(self, job: dict, timeout: float, stopped: str) -> dict:
        """Odpověď na úkol (stopped = hlášení při překročení limitu)"""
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

    def check(self, text: str, profile: str, humans: set | None, essence: str | None, paths: list[Path]) -> dict:
        job = {
            "kind": "check",
            "text": text,
            "profile": profile,
            "humans": None if humans is None else sorted(humans),
            "essence": essence,
            "paths": [str(path) for path in paths],
        }
        names = ", ".join(path.stem for path in paths)
        stopped = (f"the check took longer than {self.timeout:g} s and was stopped (domain rules: {names}); "
                   "a rule of the set may be too heavy for this model")
        return self.ask(job, self.timeout, stopped)["report"]

    def propose(self, path: Path, sentence: str, severity: str, fresh: bool = False, shape: bool = False) -> dict:
        """Návrh AI (proposal) a jeho cena (usd)"""
        return self.ask_ai({"kind": "propose", "path": str(path), "sentence": sentence, "severity": severity,
                            "fresh": fresh, "shape": shape})

    def write(self, path: Path, sentence: str, severity: str, candidate: int, shape: bool = False) -> dict:
        """Kandidát návrhu zapsaný do sady (rc, message, rid, usd)"""
        return self.ask_ai({"kind": "write", "path": str(path), "sentence": sentence, "severity": severity,
                            "candidate": candidate, "shape": shape})

    def ask_ai(self, job: dict) -> dict:
        limit = max(self.timeout, AI_TIMEOUT)
        return self.ask(job, limit, f"the proposal took longer than {limit:g} s and was stopped")


WORKER = Worker()


if __name__ == "__main__":
    main()
