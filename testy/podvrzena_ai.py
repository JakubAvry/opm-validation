"""Podvržené odpovědi API pro testy vrstvy AI (bez sítě, nic se neplatí)"""

from __future__ import annotations
import json

USAGE = {"input_tokens": 4000, "input_tokens_details": {"cached_tokens": 3000}, "output_tokens": 1500}
USD_PER_CALL = 0.0173       # cena jednoho volání s touto spotřebou

YIELDS = {"for": {"kind": "process"}, "must": {"link": "result", "min": 1}}
YIELDS_TESTS = [
    {"kind": "ok", "opl": "Lending consumes Book.\nLending yields Loan Record.", "findings": 0},
    {"kind": "fail", "opl": "Lending consumes Book.\nLending affects Catalog System.", "findings": 1},
]
# věta, kterou nevyjádří žádná šablona, a její tvar SHACL
MORE_SENTENCE = "Every process must consume more objects than it yields."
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
MORE_TESTS = [
    {"kind": "ok", "opl": "Mixing consumes Flour.\nMixing consumes Water.\nMixing yields Dough.", "findings": 0},
    {"kind": "fail", "opl": "Packing consumes Box.\nPacking yields Parcel.\nPacking yields Label.", "findings": 1},
]


# odpovědi API

def response(answer: dict | None = None, status: str = "completed", refusal: str | None = None) -> dict:
    part = {"type": "output_text", "text": json.dumps(answer or {})}
    if refusal:
        part = {"type": "refusal", "refusal": refusal}
    return {
        "status": status,
        "incomplete_details": {"reason": "max_output_tokens"} if status == "incomplete" else None,
        "output": [{"type": "message", "content": [part]}],
        "usage": USAGE,
    }


def spec_answer(*specs, status: str = "ok", note: str = "") -> dict:
    """Krok 1 (zápis jako slovník, nebo rovnou text)"""
    candidates = []
    for spec in specs:
        text = spec if isinstance(spec, str) else json.dumps(spec)
        candidates.append({"spec": text, "assumptions": ["every process, subprocesses too"]})
    return response({"status": status, "candidates": candidates, "note": note})


def shape_answer(shape: str | None, status: str = "ok", needs_paragraphs: bool = False) -> dict:
    """Krok 2"""
    return response({"status": status, "shape": shape, "needs_paragraphs": needs_paragraphs,
                     "assumptions": ["every process, subprocesses too"], "note": ""})


def tests_answer(tests: list[dict]) -> dict:
    return response({"tests": tests})


# dotazy

def step_of(body: dict) -> str:
    """Druh volání (domain_rule, domain_shape, rule_tests)"""
    return body["text"]["format"]["name"]


def question_of(body: dict) -> str:
    return body["input"][-1]["content"]


class FakeApi:
    """Náhrada za domena_ai.post: vrací připravené odpovědi a pamatuje si dotazy

    Zápis a testy se ptají současně, proto má každý druh volání vlastní frontu
    """

    def __init__(self):
        self.asked = []
        self.prepared = {}

    def prepare(self, rule=(), shape=(), tests=()) -> None:
        """Odpovědi v pořadí, v jakém se mají vrátit"""
        self.asked = []
        self.prepared = {"domain_rule": list(rule), "domain_shape": list(shape), "rule_tests": list(tests)}

    def __call__(self, body: dict) -> dict:
        self.asked.append(body)
        return self.prepared[step_of(body)].pop(0)

    @property
    def last_question(self) -> str:
        return question_of(self.asked[-1])

    @property
    def unused(self) -> int:
        return sum(len(answers) for answers in self.prepared.values())
