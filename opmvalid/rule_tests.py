"""Kontrola doménové sady: testy každého pravidla a svědek

- test = model a počet nálezů, které na něm pravidlo má mít, zkouší se samotné pravidlo bez ostatních
- modely musí být platné podle normy, aby nález patřil pravidlu
- svědek (witness) = model, který splní všechna zapnutá pravidla, takže si neodporují
"""

from __future__ import annotations
import re
import time
from dataclasses import replace
from pathlib import Path
from . import validate
from .rule_sets import DomainError, DomainSet, Rule, load

# články hlášení NOT-CHECKED, se kterými test pravidlo nezkouší (chybí odstavce OPD, seznam lidí nebo rozklad)
UNCHECKED = ("14.2.2.6", "9.2.2", "14.2.1.3")


def alone(domain_set: DomainSet, rule: Rule) -> DomainSet:
    """Sada jen s jedním pravidlem, zapnutým"""
    return replace(domain_set, rules=[replace(rule, enabled=True)], only=rule.id)


def profile_of(rule: Rule) -> str:
    return "opcloud" if rule.profile == "opcloud" else "iso"


def unfilled(report: dict) -> bool:
    """V některém textu chybí hodnota (…)"""
    return any("…" in entry["message"] or "…" in (entry["hint"] or "") for entry in report["entries"])


def run_tests(domain_set: DomainSet, rule: Rule) -> list[dict]:
    """Výsledky testů pravidla (kind, want, got, problems, seconds)"""
    only_rule = alone(domain_set, rule)
    results = []
    for test in rule.tests:
        kind = "ok" if "ok" in test else "fail"
        want = test["findings"] if kind == "fail" else 0
        humans = None if test.get("humans") is None else set(test["humans"])
        start = time.perf_counter()
        report = validate.check(test[kind], profile_of(rule), humans, domain=[only_rule])
        got = sum(entry["code"] == rule.id for entry in report["entries"])
        problems = [] if got == want else [f"{got} reports of {rule.id}, want {want}"]
        problems += model_problems(report, rule)
        results.append({"kind": kind, "want": want, "got": got, "problems": problems,
                        "seconds": time.perf_counter() - start})
    return results


def model_problems(report: dict, rule: Rule) -> list[str]:
    """Proč model pravidlo nezkouší"""
    problems = []
    named = re.compile(rf"[(, ]{re.escape(rule.id)}[,)]")
    for entry in report["entries"]:
        if entry["code"] == "NOT-CHECKED" and entry["iso"] in UNCHECKED and named.search(entry["message"]):
            problems.append(f"the rule is not checked on this model: {entry['message']}")
    norm = [f"{entry['severity']} {entry['code']} line {entry['line']}" for entry in report["entries"]
            if not entry.get("domain") and entry["severity"] in ("E", "W")]
    if norm:
        problems.append(f"the model is not valid by the norm ({', '.join(norm)})")
    if unfilled(report):
        problems.append("a message or hint of a report is not filled (…)")
    return problems


def run_witness(domain_set: DomainSet) -> dict | None:
    """Svědek proti normě a zapnutým pravidlům, v každém profilu, který pravidla mají"""
    if not domain_set.witness:
        return None
    profiles = sorted({profile_of(rule) for rule in domain_set.rules if rule.enabled}) or ["iso"]
    problems = []
    start = time.perf_counter()
    for profile in profiles:
        report = validate.check(domain_set.witness, profile, None, domain=[domain_set])
        for entry in report["entries"]:
            if entry["severity"] in ("E", "W"):
                problems.append(f"{profile}: {entry['severity']} {entry['code']} line {entry['line']}: "
                                f"{entry['message']}")
        if unfilled(report):
            problems.append(f"{profile}: a message or hint of a report is not filled (…)")
    return {"profiles": profiles, "problems": problems, "seconds": time.perf_counter() - start}


def check(path) -> dict:
    """Celá kontrola sady (načtení, testy i vypnutých pravidel, svědek)"""
    try:
        domain_set = load(path)
    except DomainError as error:
        return {"path": str(path), "set": None, "error": str(error), "rules": [], "witness": None, "ok": False}
    rules = []
    for rule in domain_set.rules:
        rules.append({"id": rule.id, "template": rule.template, "enabled": rule.enabled,
                      "tests": run_tests(domain_set, rule)})
    witness = run_witness(domain_set)
    failed = any(test["problems"] for rule in rules for test in rule["tests"])
    if witness and witness["problems"]:
        failed = True
    return {"path": str(path), "set": domain_set, "error": None, "rules": rules, "witness": witness, "ok": not failed}


def format_check(result: dict) -> str:
    """Výsledek kontroly jako text"""
    name = Path(result["path"]).name
    if result["set"] is None:
        return f"{result['error']}\ncheck {name}: FAILED (the set cannot be loaded)"
    rules = result["rules"]
    enabled = sum(rule["enabled"] for rule in rules)
    lines = [f"{name}: {result['set'].title}; {len(rules)} rules, {enabled} enabled; loaded "
             "(structure, valid SHACL, terms of the ontology)"]
    failed = []
    for rule in rules:
        problems = []
        for number, test in enumerate(rule["tests"], start=1):
            if test["problems"]:
                problems.append(f"test {number} ({test['kind']}): {'; '.join(test['problems'])}")
        if problems:
            failed.append(rule["id"])
        note = "" if rule["enabled"] else " (disabled)"
        if not rule["tests"]:
            note += " (no tests)"
        seconds = sum(test["seconds"] for test in rule["tests"])
        lines.append(f"  {'BAD' if problems else 'ok '} {rule['id']:<10} {rule['template'] or 'shape':<11} "
                     f"{len(rule['tests'])} tests {seconds:5.1f} s{note}")
        lines += [f"        {problem}" for problem in problems]

    witness = result["witness"]
    if witness is None:
        lines.append("  W   witness    none: the set is not shown to be free of contradictions (add a model that "
                     "passes the norm and all enabled rules as witness:)")
    else:
        if witness["problems"]:
            failed.append("witness")
        lines.append(f"  {'BAD' if witness['problems'] else 'ok '} witness    profile "
                     f"{', '.join(witness['profiles'])}       {witness['seconds']:5.1f} s")
        lines += [f"        {problem}" for problem in witness["problems"]]
    verdict = "passed" if result["ok"] else f"FAILED ({', '.join(failed)})"
    lines.append(f"check {name}: {verdict}")
    return "\n".join(lines)
