"""Doménové pravidlo z anglické věty pomocí AI (nepovinné, OpenAI Responses API)

1. AI vybere šablonu a vyplní zápis (spec), tvar SHACL z něj udělá program
2. jen na žádost: větu, kterou nevyjádří žádná šablona, napíše AI přímo jako tvar SHACL
3. testovací modely napíše AI zvlášť jen podle věty, zápis nevidí

- když odpověď neprojde kontrolou, ptáme se ještě jednou i s nalezenými chybami
- klíč OPENAI_API_KEY je v prostředí nebo v .env
- odpovědi se ukládají do .ai_cache/, stejná otázka se podruhé neplatí
"""

from __future__ import annotations
import hashlib
import json
import os
import threading
import time
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from pathlib import Path
from . import config, prompts, rule_sets, sablony, validate

API_URL = "https://api.openai.com/v1/responses"
MODELS = {      # model a úroveň přemýšlení podle měření (testy/mereni_nl.py)
    "spec": ("gpt-6.2-sol", "low"),
    "shape": ("gpt-6.2-sol", "medium"),
    "tests": ("gpt-6.2-sol", "medium"),
}
PRICES = {      # USD za milion tokenů (listopad 2026)
    "gpt-6.2-sol": {"input": 2.00, "cached": 0.10, "output": 10.00},
}
EFFORTS = {"gpt-6.2-sol": ("low", "medium", "high")}
ROOT = config.HERE.parent
CACHE = Path(os.environ.get("OPM_AI_CACHE") or ROOT / ".ai_cache")
TIMEOUT = 300
RETRY = (429, 500, 502, 503, 504)       # chyby API, po kterých se dotaz opakuje
ATTEMPTS = 3
PROBE = "Making consumes Input.\nMaking yields Output.\n"


class AIError(Exception):
    """AI se nejde zeptat nebo odpověď nejde použít"""


# spotřeba

@dataclass
class Usage:
    """Spotřeba API v tomto běhu programu"""
    input: int = 0
    cached: int = 0
    output: int = 0
    calls: int = 0
    cached_answers: int = 0     # odpovědi z .ai_cache
    usd: float = 0.0

    def add(self, usage: dict, model: str) -> None:
        self.calls += 1
        self.input += usage.get("input_tokens", 0)
        self.cached += cached_tokens(usage)
        self.output += usage.get("output_tokens", 0)
        self.usd += cost(model, usage)


USAGE = Usage()
TRACE: list | None = None       # seznam = zapisuje se do něj každá odpověď (pro měření)
LOCK = threading.Lock()     # zápis a testy se ptají současně


def cached_tokens(usage: dict) -> int:
    return (usage.get("input_tokens_details") or {}).get("cached_tokens", 0)


def cost(model: str, usage: dict) -> float:
    """Cena odpovědi v USD"""
    price = PRICES.get(model, PRICES["gpt-6.2-sol"])
    cached = cached_tokens(usage)
    new = usage.get("input_tokens", 0) - cached
    total = new * price["input"] + cached * price["cached"] + usage.get("output_tokens", 0) * price["output"]
    return total / 1e6


def record(name: str, model: str, effort: str, usage: dict, kept: bool) -> None:
    with LOCK:
        if kept:
            USAGE.cached_answers += 1
        else:
            USAGE.add(usage, model)
        if TRACE is not None:
            TRACE.append({"name": name, "model": model, "effort": effort, "kept": kept, "usage": usage})


# volání API

def api_key() -> str:
    key = os.environ.get("OPENAI_API_KEY", "").strip()
    env = ROOT / ".env"
    if not key and env.exists():
        for line in env.read_text(encoding="utf-8-sig").splitlines():
            name, _, value = line.strip().partition("=")
            if name.strip() == "OPENAI_API_KEY":
                key = value.strip().strip('"').strip("'")
    if not key:
        raise AIError("no API key: set OPENAI_API_KEY in the environment or in the file .env of the project")
    return key


def post(body: dict) -> dict:
    """Jeden dotaz na API, při výpadku se dvakrát opakuje"""
    for attempt in range(1, ATTEMPTS + 1):
        request = urllib.request.Request(API_URL, data=json.dumps(body).encode("utf-8"), method="POST", headers={
            "Authorization": f"Bearer {api_key()}", "Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(request, timeout=TIMEOUT) as response:
                return json.loads(response.read().decode("utf-8"))
        except urllib.error.HTTPError as error:
            if error.code not in RETRY or attempt == ATTEMPTS:
                raise AIError(f"the API answered {error.code}: {error_message(error)}") from None
        except OSError as error:
            if attempt == ATTEMPTS:
                raise AIError(f"the API could not be reached ({error})") from None
        time.sleep(5 * attempt)


def error_message(error: urllib.error.HTTPError) -> str:
    text = error.read().decode("utf-8", "replace")
    try:
        text = json.loads(text)["error"]["message"]
    except (ValueError, KeyError, TypeError):
        pass
    return " ".join(str(text).split())[:300]


def ask(use: str, name: str, schema: dict, system: str, question: str, cache: bool = True, run: int = 0) -> dict:
    """Odpověď modelu podle schématu JSON

    use = druh volání (klíč v MODELS)
    run = pořadí opakované otázky, každá odpověď se ukládá zvlášť (měření, jestli model odpovídá stejně)
    """
    model, effort = MODELS[use]
    # návod je první zpráva vstupu, pole "instructions" se od GPT-6.2 neukládá do cache API a platí se celé
    body = {
        "model": model,
        "reasoning": {"effort": effort},
        "input": [{"role": "developer", "content": system}, {"role": "user", "content": question}],
        "text": {"format": {"type": "json_schema", "name": name, "strict": True, "schema": schema}},
    }
    key = json.dumps(body, sort_keys=True) + (f"#run {run}" if run else "")
    file = CACHE / f"{hashlib.sha256(key.encode('utf-8')).hexdigest()[:32]}.json"
    if cache and file.exists():
        kept = json.loads(file.read_text(encoding="utf-8"))
        record(name, model, effort, kept.get("usage") or {}, kept=True)
        return kept["answer"]
    response = post(body)
    record(name, model, effort, response.get("usage") or {}, kept=False)
    answer = answer_of(response)
    CACHE.mkdir(exist_ok=True)
    kept = {"model": model, "effort": effort, "question": question, "answer": answer, "usage": response.get("usage")}
    file.write_text(json.dumps(kept, ensure_ascii=False, indent=1), encoding="utf-8")
    return answer


def answer_of(response: dict) -> dict:
    """JSON z odpovědi API"""
    if response.get("status") == "incomplete":
        reason = (response.get("incomplete_details") or {}).get("reason", "unknown")
        raise AIError(f"the answer is incomplete ({reason})")
    text = ""
    for item in response.get("output", []):
        for part in item.get("content") or []:
            if part.get("type") == "refusal" and part.get("refusal"):
                raise AIError(f"the model refused: {part['refusal']}")
            if part.get("type") == "output_text":
                text += part.get("text", "")
    try:
        return json.loads(text)
    except ValueError:
        raise AIError("the answer is not JSON") from None


def question_for(sentence: str, terms: dict) -> str:
    """Otázka: pojmy sady a věta pravidla"""
    named = "\n".join(f"  {name}: {json.dumps(selector)}" for name, selector in sorted(terms.items()))
    return (f"Terms of the rule set (selectors with a name, usable as term):\n{named or '  (none)'}\n\n"
            f"Rule: {sentence.strip()}")


def retry_question(question: str, answer: dict, problems: str) -> str:
    """Stejná otázka s předchozí odpovědí a jejími chybami"""
    return f"{question}\n\nYour previous answer:\n{json.dumps(answer)}\n\n{problems}"


# 1. věta -> zápis podle šablon

@dataclass
class Candidate:
    """Jeden zápis z odpovědi"""
    spec: dict | None
    assumptions: list
    made: sablony.Compiled | None = None        # None = zápis má chyby
    problems: list = field(default_factory=list)


@dataclass
class Proposal:
    sentence: str
    status: str     # ok, ambiguous, unsupported, outside
    candidates: list[Candidate]
    note: str
    repaired: bool = False      # ptali jsme se dvakrát
    answers: list = field(default_factory=list)     # odpovědi AI beze změny


def propose(sentence: str, terms: dict | None = None, cache: bool = True, run: int = 0) -> Proposal:
    system = prompts.instructions()
    question = question_for(sentence, terms or {})
    answers = [ask("spec", "domain_rule", prompts.SPEC_ANSWER, system, question, cache, run)]
    broken = [candidate for candidate in compile_candidates(answers[0], terms or {}) if candidate.problems]
    if broken and answers[0].get("status") not in ("unsupported", "outside"):
        report = "\n".join(f"- {json.dumps(candidate.spec) if candidate.spec else '(not JSON)'}: "
                           f"{'; '.join(candidate.problems)}" for candidate in broken)
        retry = retry_question(question, answers[0], f"The program could not compile these specs:\n{report}\n"
                               "Answer again with specs that use only the described forms.")
        answers.append(ask("spec", "domain_rule", prompts.SPEC_ANSWER, system, retry, cache, run))
    return proposal_of(sentence, answers, terms)


def proposal_of(sentence: str, answers: list[dict], terms: dict | None = None) -> Proposal:
    """Návrh z odpovědí, platí poslední"""
    last = answers[-1]
    return Proposal(sentence.strip(), last.get("status", "unsupported"), compile_candidates(last, terms or {}),
                    last.get("note", ""), len(answers) > 1, answers)


def compile_candidates(answer: dict, terms: dict) -> list[Candidate]:
    candidates = []
    for written in answer.get("candidates", []):
        candidate = Candidate(None, written.get("assumptions", []))
        candidates.append(candidate)
        try:
            candidate.spec = json.loads(written.get("spec") or "")
        except ValueError:
            candidate.problems = ["the spec is not JSON"]
            continue
        try:
            candidate.made = sablony.compile_spec(candidate.spec, "RULE-1", terms)
        except sablony.SpecError as error:
            candidate.problems = error.problems
    return candidates


# 2. věta mimo šablony -> tvar SHACL

@dataclass
class ShapeProposal:
    sentence: str
    status: str     # ok, unsupported
    shape: str | None
    needs_paragraphs: bool
    assumptions: list
    note: str
    problems: list = field(default_factory=list)        # chyby, které v tvaru našla kontrola sady
    repaired: bool = False
    answers: list = field(default_factory=list)


def propose_shape(sentence: str, terms: dict | None = None, cache: bool = True, run: int = 0) -> ShapeProposal:
    system = prompts.shape_instructions()
    question = question_for(sentence, terms or {})
    answers = [ask("shape", "domain_shape", prompts.SHAPE_ANSWER, system, question, cache, run)]
    if answers[0].get("status") == "ok":
        problems = shape_problems(answers[0].get("shape"), sentence, terms or {})
        if problems:
            report = "\n- ".join(["The program does not accept the shape:", *problems])
            retry = retry_question(question, answers[0],
                                   f"{report}\nAnswer again with a shape that keeps the rules above.")
            answers.append(ask("shape", "domain_shape", prompts.SHAPE_ANSWER, system, retry, cache, run))
    return shape_of(sentence, answers, terms)


def shape_of(sentence: str, answers: list[dict], terms: dict | None = None) -> ShapeProposal:
    """Návrh z odpovědí, platí poslední"""
    last = answers[-1]
    shape = last.get("shape") if last.get("status") == "ok" else None
    problems = shape_problems(shape, sentence, terms or {}) if shape else []
    return ShapeProposal(sentence.strip(), last.get("status", "unsupported"), shape,
                         bool(last.get("needs_paragraphs")), last.get("assumptions", []), last.get("note", ""),
                         problems, len(answers) > 1, answers)


def shape_problems(shape: str | None, sentence: str, terms: dict) -> list[str]:
    """Chyby, které by v tvaru našla kontrola sady"""
    if not shape:
        return ["no shape"]
    rule = {
        "id": "X-1",
        "text": sentence,
        "shape": shape.replace("dom:RULE", "dom:X-1").replace('"RULE"', '"X-1"'),
        "message": "x",
        "tests": [{"ok": PROBE}, {"fail": PROBE, "findings": 1}],       # bez testů by pravidlo neprošlo
    }
    _, problems = rule_sets.read_rule(rule, 1, "X", "x", set(), terms)
    return [problem.split(": ", 1)[-1] for problem in problems]


# 3. věta -> testovací modely

def propose_tests(sentence: str, terms: dict | None = None, cache: bool = True) -> list[dict]:
    """Testy pravidla ve tvaru pro sadu

    Model neplatný podle normy = druhá otázka s hlášením validátoru, zůstane odpověď s méně chybami
    """
    system = prompts.test_instructions()
    question = question_for(sentence, terms or {})
    answer = ask("tests", "rule_tests", prompts.TESTS_ANSWER, system, question, cache)
    tests = tests_of(answer)
    problems = test_problems(tests)
    if problems:
        report = "\n- ".join(["These models are not valid by ISO 19450 (the reports of the validator):", *problems])
        retry = retry_question(question, answer, f"{report}\nAnswer again: the same tests, each model valid.")
        again = tests_of(ask("tests", "rule_tests", prompts.TESTS_ANSWER, system, retry, cache))
        if len(test_problems(again)) < len(problems):
            tests = again
    return tests


def tests_of(answer: dict) -> list[dict]:
    tests = []
    for test in answer.get("tests", []):
        lines = [line.strip() for line in str(test.get("opl", "")).splitlines()]
        opl = "\n".join(line for line in lines if line) + "\n"
        if test.get("kind") == "ok":
            tests.append({"ok": opl})
        else:
            tests.append({"fail": opl, "findings": max(1, int(test["findings"]))})
    return tests


def test_problems(tests: list[dict]) -> list[str]:
    """Chyby modelů podle normy, i s radou"""
    problems = []
    for number, test in enumerate(tests, start=1):
        report = validate.check(test.get("ok") or test.get("fail") or "")
        for entry in report["entries"]:
            if entry["severity"] in ("E", "W"):
                problems.append(f"model {number}, line {entry['line']}: {entry['severity']} {entry['message']} "
                                f"Fix: {entry['hint']}")
    return problems
