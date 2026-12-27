"""Placené dotazy měření AI: každý krok zvlášť, odpovědi zůstanou v domena/mereni/<krok>_<model>_<uvažování>.json

Krok = spec (věta -> zápis), shape (věta mimo šablony -> tvar), tests (věta -> testovací modely)
Uložená odpověď platí, dokud se nezmění věta, model, uvažování ani zadání pro AI (fingerprint)
"""

from __future__ import annotations
import hashlib
import json
import time
from dataclasses import dataclass
from pathlib import Path
from mereni_sada import SentenceSet
from spolecne import ROOT, TESTS
from opmvalid import domena_ai, prompts

STORE = TESTS / "domena" / "mereni"
ALIASES = {"sol": "gpt-6.2-sol"}
RUNS = 3        # odpovědí na větu, u které se měří stabilita (krok spec)
MAX_USD = 1.0
ESTIMATE = {        # USD za volání, nejmíň a nejvíc (změřeno)
    ("spec", "gpt-6.2-sol"): (0.003, 0.012),
    ("shape", "gpt-6.2-sol"): (0.01, 0.08),
    ("tests", "gpt-6.2-sol"): (0.002, 0.006),
}
REPAIRS = 1.3       # odhad počítá i s opravnými voláními
INSTRUCTIONS = {
    "spec": prompts.instructions,
    "shape": prompts.shape_instructions,
    "tests": prompts.test_instructions,
}


class LimitReached(Exception):
    """Dosažený limit ceny"""


@dataclass(frozen=True)
class Step:
    """Krok měření s modelem"""
    name: str
    model: str
    effort: str

    @classmethod
    def read(cls, name: str, text: str) -> Step:
        """ "sol:low" -> model a uvažování"""
        alias, _, effort = text.partition(":")
        model = ALIASES.get(alias, alias)
        efforts = domena_ai.EFFORTS.get(model, ())
        if effort not in efforts:
            raise SystemExit(f"model:effort, e.g. sol:medium (efforts of {model}: {', '.join(efforts)})")
        return cls(name, model, effort)

    @property
    def fingerprint(self) -> str:
        """Čím byla odpověď vytvořená"""
        text = self.model + self.effort + INSTRUCTIONS[self.name]()
        return hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]

    def file(self, folder: Path) -> Path:
        alias = {model: alias for alias, model in ALIASES.items()}[self.model]
        return folder / f"{self.name}_{alias}_{self.effort}.json"

    def load(self, folder: Path) -> dict:
        """Uložené odpovědi"""
        file = self.file(folder)
        if file.exists():
            return json.loads(file.read_text(encoding="utf-8"))
        return {"step": self.name, "model": self.model, "effort": self.effort, "sentences": {}}

    def save(self, folder: Path, results: dict) -> None:
        folder.mkdir(parents=True, exist_ok=True)
        text = json.dumps(results, ensure_ascii=False, indent=1)
        self.file(folder).write_text(f"{text}\n", encoding="utf-8", newline="\n")

    def asks(self, sentence: dict) -> bool:
        """Ptá se krok na tuto větu?"""
        if self.name == "shape":
            return sentence["expect"] == "outside"
        return self.name == "spec" or sentence["expect"] != "unsupported"

    def runs(self, sentence: dict, stability: bool) -> range:
        """Kolik odpovědí věta potřebuje"""
        if not self.asks(sentence):
            return range(0)
        return range(RUNS if self.name == "spec" and stability and sentence.get("stability") else 1)


def answers_of(entry: dict | None) -> dict:
    """Uložené odpovědi věty (pořadí -> odpověď), testy mají jen jednu"""
    if entry is None:
        return {}
    if entry.get("tests"):
        return {"0": entry["tests"]}
    return entry.get("runs") or {}


def missing_runs(step: Step, sentence: dict, entry: dict | None, stability: bool, fingerprint: str) -> list[int]:
    """Které odpovědi chybí nebo už neplatí"""
    kept = answers_of(entry) if entry and entry["text"] == sentence["text"] else {}
    return [run for run in step.runs(sentence, stability)
            if kept.get(str(run), {}).get("fingerprint") != fingerprint]


def ask_step(loaded: SentenceSet, sentences: list[dict], step: Step, folder: Path = STORE, max_usd: float = MAX_USD,
             stability: bool = True, plan: bool = False) -> int:
    """Zeptá se na chybějící odpovědi (plan = jen odhad), kód ukončení 2 = AI neodpovídá, 3 = limit ceny"""
    results = step.load(folder)
    entries = results["sentences"]
    fingerprint = step.fingerprint
    todo = {sentence["id"]: missing_runs(step, sentence, entries.get(sentence["id"]), stability, fingerprint)
            for sentence in sentences}
    calls = sum(len(runs) for runs in todo.values())
    low, high = ESTIMATE[(step.name, step.model)]
    file = step.file(folder)
    print(f"to ask ({step.name}, {step.model}, {step.effort}): {calls} calls for "
          f"{sum(step.asks(sentence) for sentence in sentences)} sentences; estimate {calls * low:.2f} to "
          f"{calls * high * REPAIRS:.2f} USD; stop at {max_usd:.2f} USD; answers in "
          f"{file.relative_to(ROOT) if file.is_relative_to(ROOT) else file}")
    if plan or not calls:
        return 0

    start_usd = domena_ai.USAGE.usd
    real_post = domena_ai.post
    real_model = domena_ai.MODELS[step.name]

    def limited_post(body: dict) -> dict:
        if domena_ai.USAGE.usd - start_usd >= max_usd:
            raise LimitReached
        return real_post(body)

    domena_ai.post = limited_post
    domena_ai.MODELS[step.name] = (step.model, step.effort)
    try:
        for sentence in sentences:
            for run in todo[sentence["id"]]:
                entry = entries.get(sentence["id"])
                if entry is None or entry["text"] != sentence["text"]:
                    entry = entries[sentence["id"]] = {"text": sentence["text"], "runs": {}, "tests": None}
                answer = {**ask(step, sentence["text"], loaded.terms, run), "fingerprint": fingerprint}
                if step.name == "tests":
                    entry["tests"] = answer
                else:
                    entry["runs"][str(run)] = answer
                step.save(folder, results)      # po každé odpovědi, přerušení nic neztratí
                print(f"asked {sentence['id']} ({domena_ai.USAGE.usd - start_usd:.4f} USD so far)")
    except LimitReached:
        print(f"STOPPED: the limit of {max_usd:.2f} USD is reached; the answers so far are kept")
        return 3
    except domena_ai.AIError as error:
        print(f"STOPPED: the AI could not be asked: {error}; the answers so far are kept")
        return 2
    finally:
        domena_ai.post = real_post
        domena_ai.TRACE = None
        domena_ai.MODELS[step.name] = real_model
    return 0


def ask(step: Step, sentence: str, terms: dict, run: int) -> dict:
    """Jedna odpověď i se spotřebou a časem"""
    domena_ai.TRACE = []
    start = time.perf_counter()
    if step.name == "tests":
        answer = {"tests": domena_ai.propose_tests(sentence, terms)}
    elif step.name == "spec":
        answer = {"answers": domena_ai.propose(sentence, terms, True, run).answers}
    else:
        answer = {"answers": domena_ai.propose_shape(sentence, terms, True, run).answers}
    return {**answer, "calls": domena_ai.TRACE, "seconds": round(time.perf_counter() - start, 1)}
