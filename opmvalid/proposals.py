"""Pravidlo z věty: návrh AI, jeho kontrola a zápis do sady

věta -> domena_ai (zápis nebo tvar a testy) -> kandidáti s výsledky testů -> vybraný kandidát do souboru
Návrh je slovník (propose_rule)
"""

from __future__ import annotations
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
import yaml
from . import domena_ai
from .rule_file import add_to_file
from .rule_sets import DomainError, DomainSet, load, read_rule
from .rule_tests import run_tests


def next_id(domain_set: DomainSet) -> str:
    numbers = [int(rule.id.rsplit("-", 1)[1]) for rule in domain_set.rules]
    return f"{domain_set.prefix}-{max(numbers, default=0) + 1:03}"


def propose_rule(path, sentence: str, severity: str = "E", no_tests: bool = False, fresh: bool = False,
                 shape: bool = False) -> dict:
    """Návrh AI pro větu (nejde se jí zeptat = domena_ai.AIError)

    shape = když větu nevyjádří žádná šablona, napíše AI přímo tvar SHACL
    fresh = zeptat se znovu, i když je odpověď uložená
    Pole začínající _ jsou objekty, public() je vynechá
    """
    domain_set = load(path)
    start = replace(domena_ai.USAGE)
    terms = domain_set.terms
    # testy závisí jen na větě, takže se ptáme současně
    with ThreadPoolExecutor(max_workers=1) as pool:
        asked_tests = None if no_tests else pool.submit(domena_ai.propose_tests, sentence, terms, not fresh)
        proposal = domena_ai.propose(sentence, terms, not fresh)
        shaped = None
        if shape and proposal.status == "outside":
            shaped = domena_ai.propose_shape(sentence, terms, not fresh)
        tests = asked_tests.result() if asked_tests else []

    rule_id = next_id(domain_set)
    choices = choices_of(proposal, rule_id, sentence, severity, shaped)
    if not choices:
        tests = []
    candidates = []
    for number, (rule, assumptions, problems) in enumerate(choices, start=1):
        candidates.append(candidate_of(domain_set, number, rule, assumptions, problems, tests))
    return {
        "set": domain_set.name,
        "file": domain_set.path.name,
        "_path": domain_set.path,
        "rid": rule_id,
        "sentence": sentence,
        "severity": severity,
        "status": proposal.status,
        "note": proposal.note,
        "repaired": proposal.repaired,
        "model": domena_ai.MODELS["spec"][0],
        "shape_model": domena_ai.MODELS["shape"][0],
        "shape_asked": shaped is not None,
        "shape_status": shaped.status if shaped else None,
        "shape_note": shaped.note if shaped else "",
        "shape_repaired": shaped is not None and shaped.repaired,
        "tests": tests,
        "no_tests": no_tests,
        "candidates": candidates,
        "usage": usage_since(start),
    }


def choices_of(proposal, rule_id: str, sentence: str, severity: str = "E", shaped=None) -> list[tuple]:
    """Pravidla, která návrh nabízí [(data pravidla, předpoklady, chyby)]"""
    choices = []
    for candidate in proposal.candidates:
        rule = {"id": rule_id, "text": sentence, "spec": candidate.spec, "severity": severity}
        choices.append((rule, candidate.assumptions, candidate.problems))
    if shaped is not None and shaped.status == "ok":
        shape = (shaped.shape or "").replace("dom:RULE", f"dom:{rule_id}").replace('"RULE"', f'"{rule_id}"')
        rule = {"id": rule_id, "text": sentence, "shape": shape, "severity": severity,
                "message": f"Domain rule {rule_id} is not kept: {' '.join(sentence.split())}"}
        if shaped.needs_paragraphs:
            rule["needs_paragraphs"] = True
        choices.append((rule, shaped.assumptions, shaped.problems))
    return choices


def candidate_of(domain_set: DomainSet, number: int, rule: dict, assumptions: list, problems: list,
                 tests: list) -> dict:
    """Kandidát načtený jako pravidlo sady, s výsledky testů"""
    candidate = {
        "n": number,
        "rule": rule,
        "raw": "shape" in rule,     # tvar napsala AI
        "assumptions": list(assumptions),
        "compiled": not problems,
        "problems": list(problems),
        "usable": False,
        "reading": None,
        "shape": None,
        "results": [],
        "passed": False,
        "_made": None,
    }
    if problems:
        return candidate
    data = {**rule, "tests": tests} if tests else rule
    made, problems = read_rule(data, 1, domain_set.prefix, domain_set.name, set(), domain_set.terms)
    if made is None:
        candidate["problems"] = problems
        return candidate
    results = []
    for test, result in zip(made.tests, run_tests(domain_set, made)):
        results.append({"kind": result["kind"], "want": result["want"], "got": result["got"],
                        "problems": result["problems"], "opl": test[result["kind"]]})
    candidate["usable"] = True
    candidate["reading"] = made.reading
    candidate["shape"] = made.shape
    candidate["_made"] = made
    candidate["results"] = results
    candidate["passed"] = not any(result["problems"] for result in results)
    return candidate


def usage_since(start) -> dict:
    """Spotřeba API od začátku návrhu"""
    now = domena_ai.USAGE
    return {
        "calls": now.calls - start.calls,
        "input": now.input - start.input,
        "cached": now.cached - start.cached,
        "output": now.output - start.output,
        "kept": now.cached_answers - start.cached_answers,
        "usd": now.usd - start.usd,
    }


def public(proposal: dict) -> dict:
    """Návrh bez objektů (pro JSON)"""
    out = {key: value for key, value in proposal.items() if not key.startswith("_")}
    out["candidates"] = []
    for candidate in proposal["candidates"]:
        out["candidates"].append({key: value for key, value in candidate.items() if not key.startswith("_")})
    return out


def write_candidate(proposal: dict, number: int, numbered: bool = True) -> tuple[int, str]:
    """Zapíše kandidáta do sady, když prošly jeho testy (kód ukončení, zpráva)

    numbered = číslo vybral autor, u nejednoznačné věty musí
    """
    if proposal["status"] == "ambiguous" and not numbered:
        return 1, "The sentence is ambiguous: choose a candidate with --write N."
    usable = [candidate for candidate in proposal["candidates"] if candidate["n"] == number and candidate["usable"]]
    if not usable:
        return 1, f"Candidate {number} cannot be added."
    candidate = usable[0]
    if not candidate["passed"]:
        return 1, (f"Candidate {number} is not written: its tests do not pass (correct the sentence, or write the "
                   "rule by hand).")
    domain_set = load(proposal["_path"])
    try:
        add_to_file(domain_set, rule_entry(proposal, candidate))
    except DomainError as error:
        return 1, f"Not written, the set would not load: {error}"
    return 0, f"Written: {proposal['rid']} (candidate {number}) into {domain_set.path.name}."


def rule_entry(proposal: dict, candidate: dict) -> dict:
    """Pravidlo tak, jak se zapíše do souboru"""
    rule = candidate["rule"]
    entry = {"id": proposal["rid"], "text": " ".join(proposal["sentence"].split())}
    if candidate["reading"]:
        entry["reading"] = candidate["reading"]
    for key in ("spec", "shape", "message", "needs_paragraphs", "severity"):
        if key in rule:
            entry[key] = rule[key]
    if proposal["tests"]:
        entry["tests"] = proposal["tests"]
    entry["origin"] = {
        "by": "ai",
        "model": proposal["shape_model"] if candidate["raw"] else proposal["model"],
        "date": time.strftime("%Y-%m-%d"),
        "confirmed": True,
    }
    return entry


# návrh jako text (příkaz add)

def indent(text: str, by: str = "    ") -> str:
    return "\n".join(by + line for line in text.rstrip().splitlines())


def as_yaml(spec: dict) -> str:
    return yaml.safe_dump(spec, sort_keys=False, allow_unicode=True).strip()


def result_line(number: int, result: dict) -> str:
    """Výsledek jednoho testu"""
    return (f"{'BAD' if result['problems'] else 'ok '} test {number} ({result['kind']}): {result['got']} reports "
            f"(want {result['want']})")


def proposal_text(proposal: dict) -> str:
    lines = [f"Rule {proposal['rid']} of {proposal['file']}: {proposal['sentence']}"]
    answer = [f"AI ({proposal['model']}): {proposal['status']}"]
    if proposal["note"]:
        answer.append(proposal["note"])
    if proposal["repaired"]:
        answer.append("one spec was repaired after the compiler's problems")
    lines.append("; ".join(answer))
    if proposal["shape_asked"]:
        answer = [f"SHACL shape by the AI ({proposal['shape_model']}): {proposal['shape_status']}"]
        if proposal["shape_note"]:
            answer.append(proposal["shape_note"])
        if proposal["shape_repaired"]:
            answer.append("the shape was repaired after the problems found")
        lines.append("; ".join(answer))
    elif proposal["status"] == "outside":
        lines.append("Outside the templates: the rule needs a SHACL shape written by the AI (a stronger model, "
                     "slower and dearer); ask for it with --shape.")
    for candidate in proposal["candidates"]:
        lines += candidate_lines(candidate, proposal["no_tests"])
    usage = proposal["usage"]
    kept = f"; {usage['kept']} answers kept from before" if usage["kept"] else ""
    lines.append(f"\nAPI: {usage['calls']} calls, {usage['input']} input tokens ({usage['cached']} cached), "
                 f"{usage['output']} output tokens, about {usage['usd']:.3f} USD{kept}")
    return "\n".join(lines)


def candidate_lines(candidate: dict, no_tests: bool) -> list[str]:
    raw = candidate["raw"]
    lines = [f"\nCandidate {candidate['n']}{' (SHACL shape written by the AI, no template fits)' if raw else ''}"]
    problems = "; ".join(candidate["problems"])
    if not candidate["compiled"]:
        return lines + [f"  {'not accepted' if raw else 'does not compile'}: {problems}"]
    if not candidate["usable"]:
        return lines + [f"  cannot be used: {problems}"]
    if candidate["reading"]:
        lines.append(f"  reading:     {candidate['reading']}")
    lines += [f"  assumption:  {assumption}" for assumption in candidate["assumptions"]]
    if candidate["rule"].get("spec") is not None:
        lines += ["  spec:", indent(as_yaml(candidate["rule"]["spec"]))]
    lines += ["  shape:", indent(candidate["shape"].strip())]
    for number, result in enumerate(candidate["results"], start=1):
        lines.append("; ".join([f"  {result_line(number, result)}", *result["problems"]]))
        lines.append(indent(result["opl"].strip(), "        "))
    if not candidate["results"]:
        lines.append(f"  tests: none{' (--no-tests)' if no_tests else ''}")
    return lines
