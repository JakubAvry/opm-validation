"""Čte testy/domena/sablony.txt: zápisy pravidel pro každou šablonu, jejich znění a modely s počtem nálezů"""

from __future__ import annotations
from dataclasses import dataclass, field
import yaml
from spolecne import TESTS, names

FILE = TESTS / "domena" / "sablony.txt"


@dataclass
class Model:
    """Model OPL a počet nálezů, které na něm pravidlo má mít"""
    findings: int
    options: dict       # humans, profile
    lines: list[str] = field(default_factory=list)

    @property
    def text(self) -> str:
        return "\n".join(self.lines).strip() + "\n"

    @property
    def profile(self) -> str:
        return self.options.get("profile", "iso")

    @property
    def humans(self) -> set[str] | None:
        return names(self.options.get("humans"))


@dataclass
class TemplateCase:
    line: int
    spec: dict
    terms: dict | None      # pojmy sady
    reading: str | None = None
    models: list[Model] = field(default_factory=list)


def template_cases() -> list[TemplateCase]:
    cases = []
    for number, line in enumerate(FILE.read_text(encoding="utf-8").splitlines(), start=1):
        if line.startswith("//"):
            continue
        if line.startswith("@@ "):
            spec = yaml.safe_load(line.removeprefix("@@ "))
            terms = spec.pop("terms", None)
            cases.append(TemplateCase(number, spec, terms))
        elif line.startswith("-> "):
            cases[-1].reading = line.removeprefix("-> ").strip()
        elif line.startswith("== "):
            findings, *options = [part.strip() for part in line.removeprefix("== ").split("|")]
            cases[-1].models.append(Model(int(findings), dict(option.split("=", 1) for option in options)))
        elif cases and cases[-1].models:
            cases[-1].models[-1].lines.append(line)
    return cases


def all_in_one(cases: list[TemplateCase]) -> dict:
    """Jedna sada se všemi zápisy (pravidla TST-001, TST-002...)"""
    terms = {}
    rules = []
    for number, case in enumerate(cases, start=1):
        terms.update(case.terms or {})
        rules.append({"id": f"TST-{number:03}", "text": "A rule.", "spec": case.spec})
    return {"domain": "sablony", "prefix": "TST", "ontology": 1, "terms": terms, "rules": rules}
