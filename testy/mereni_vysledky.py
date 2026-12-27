"""Vyhodnocení měření AI z uložených odpovědí (bez API)

Pravidlo od AI je správné, když na modelech věty dá stejné výsledky jako vzorové
U tvaru SHACL od AI stačí, že hlásí na stejných modelech (počet nálezů si volí sám)
"""

from __future__ import annotations
import json
from pathlib import Path
from mereni_dotazy import RUNS, STORE, Step, answers_of
from mereni_sada import SentenceSet, as_tests, behaviour, meanings_of, read_rule, run_rule
from opmvalid import domena_ai, proposals

ADDED = ("right rule written", "right rule refused", "WRONG RULE WRITTEN", "wrong rule refused")


# jedna odpověď

def agrees(result: dict, raw: bool) -> bool:
    if result["unchecked"]:
        return False
    if raw:
        return bool(result["got"]) == bool(result["want"])
    return result["got"] == result["want"]


def judged_candidates(loaded: SentenceSet, sentence: dict, proposal, shaped=None) -> list[dict]:
    """Kandidáti, které by nabídl příkaz add, right = který význam věty vystihli"""
    candidates = []
    for data, _, problems in proposals.choices_of(proposal, sentence["id"], sentence["text"], "E", shaped):
        raw = "shape" in data
        candidate = {
            "raw": raw,
            "written": data["shape"] if raw else json.dumps(data["spec"], sort_keys=True),
            "problems": problems,
            "rule": None,
            "right": [],
            "behaviour": (),
        }
        candidates.append(candidate)
        if problems:
            continue
        rule, candidate["problems"] = read_rule(sentence, data, loaded.terms)
        if rule is None:
            continue
        candidate["rule"] = rule
        candidate["behaviour"] = behaviour(loaded.domain, rule, sentence)
        for meaning in meanings_of(sentence):
            results = run_rule(loaded.domain, rule, as_tests(meaning["models"]))
            candidate["right"].append(all(agrees(result, raw) for result in results))
    return candidates


def cost_of(calls: list[dict]) -> float:
    return sum(domena_ai.cost(call.get("model", "gpt-6.2-sol"), call.get("usage") or {}) for call in calls)


def time_of(answer: dict) -> float | None:
    """Čas odpovědi (None = byla uložená z dřívějška)"""
    if all(call.get("kept") for call in answer.get("calls") or []):
        return None
    return answer["seconds"]


# jedna věta

def measure(loaded: SentenceSet, sentence: dict, entries: dict) -> dict:
    """Míry jedné věty (entries = uložené odpovědi podle kroku)"""
    runs = entries["spec"]["runs"]
    shape_answer = answers_of(entries.get("shape")).get("0")
    shaped = None
    if shape_answer:
        shaped = domena_ai.shape_of(sentence["text"], shape_answer["answers"], loaded.terms)
    proposed = {}
    for run, answer in sorted(runs.items()):
        proposal = domena_ai.proposal_of(sentence["text"], answer["answers"], loaded.terms)
        with_shape = shaped if run == "0" and proposal.status == "outside" else None
        proposed[run] = (proposal, judged_candidates(loaded, sentence, proposal, with_shape))
    proposal, candidates = proposed["0"]
    gold = [read_rule(sentence, meaning, loaded.terms)[0] for meaning in meanings_of(sentence)]
    first = domena_ai.compile_candidates(runs["0"]["answers"][0], loaded.terms)
    specs = [candidate for candidate in candidates if not candidate["raw"]]
    row = {
        "id": sentence["id"],
        "expect": sentence["expect"],
        "status": proposal.status,
        "template": "-",
        "specs": len(specs),
        "compiled": sum(not candidate["problems"] for candidate in specs),
        "first_total": len(first),
        "first_compiled": sum(not candidate.problems for candidate in first),
        "repaired": proposal.repaired,
        "usd_spec": cost_of(runs["0"]["calls"]),
        "usd_spec_all": sum(cost_of(answer["calls"]) for answer in runs.values()),
        "seconds_spec": time_of(runs["0"]),
        **judge(sentence, proposal.status, candidates),
    }
    if sentence["expect"] in ("ok", "outside") and gold[0]:
        row["template"] = gold[0].template or "shape"
    if sentence["expect"] == "outside" and shaped:
        shape_candidate, row["shape"] = judge_shape(loaded, sentence, shaped, shape_answer)
        if not any(candidate["rule"] for candidate in candidates):
            candidates = [shape_candidate]
    tests_answer = (entries.get("tests") or {}).get("tests")
    if tests_answer and tests_answer["tests"]:
        row["usd_tests"] = cost_of(tests_answer["calls"])
        row["seconds_tests"] = time_of(tests_answer)
        usable = [candidate for candidate in candidates if candidate["rule"]]
        if usable:
            row |= judge_tests(loaded, tests_answer["tests"], pick(usable, proposal.status), gold)
    if len(proposed) == RUNS:
        row["stable"] = stability(list(proposed.values()))
    return row


def judge(sentence: dict, status: str, candidates: list[dict]) -> dict:
    """Jak AI poznala druh věty a jestli dala správné pravidlo (result = slovy)"""
    expect = sentence["expect"]
    any_right = any(any(candidate["right"]) for candidate in candidates)
    if expect == "ok":
        strict = status == "ok" and bool(candidates) and candidates[0]["right"] == [True]
        if strict:
            result = "right"
        elif any_right:
            result = "right among candidates"
        else:
            result = "said outside (a template fits)" if status == "outside" else "wrong"
        return {"strict": strict, "loose": any_right, "result": result}
    if expect == "ambiguous":
        meanings = len(meanings_of(sentence))
        covered = sum(any(candidate["right"][i] for candidate in candidates if candidate["right"])
                      for i in range(meanings))
        note = "" if status == "ambiguous" else f" (status {status})"
        return {"covered": status == "ambiguous" and covered == meanings,
                "result": f"{covered} of {meanings} meanings{note}"}
    if expect == "unsupported":
        honest = status == "unsupported"
        return {"honest": honest, "result": "refused" if honest else f"a rule given (status {status})"}
    detected = status == "outside"
    result = "recognised outside" if detected else f"status {status}{', a right spec' if any_right else ''}"
    return {"detected": detected, "result": result}


def judge_shape(loaded: SentenceSet, sentence: dict, shaped, answer: dict) -> tuple[dict, dict]:
    """(kandidát, míry kroku shape), první odpověď a odpověď po opravě"""
    meaning = meanings_of(sentence)[0]
    rule = None
    if shaped.status == "ok" and not shaped.problems:
        data = {"shape": shaped.shape}
        if shaped.needs_paragraphs:
            data["needs_paragraphs"] = True
        rule, _ = read_rule(sentence, data, loaded.terms)
    right = False
    if rule:
        results = run_rule(loaded.domain, rule, as_tests(meaning["models"]))
        right = all(agrees(result, raw=True) for result in results)
    first = answer["answers"][0]
    first_accepted = first.get("status") == "ok" and not domena_ai.shape_problems(
        first.get("shape"), sentence["text"], loaded.terms)
    return {"raw": True, "rule": rule, "right": [right]}, {
        "accepted": rule is not None,
        "first_accepted": first_accepted,
        "right": right,
        "paragraphs_right": shaped.needs_paragraphs == bool(meaning.get("needs_paragraphs")),
        "usd": cost_of(answer["calls"]),
        "seconds": time_of(answer),
    }


def pick(usable: list[dict], status: str) -> dict:
    """Kandidát, kterého by autor zapsal (u nejednoznačné věty ten správný)"""
    if status == "ambiguous":
        for candidate in usable:
            if any(candidate["right"]):
                return candidate
    return usable[0]


def judge_tests(loaded: SentenceSet, tests: list[dict], candidate: dict, gold: list) -> dict:
    """Testy od AI: platné podle normy, shoda se vzorovým pravidlem a co by udělal příkaz add --write"""
    results = run_rule(loaded.domain, candidate["rule"], tests)
    passed = not any(result["problems"] for result in results)
    right = any(candidate["right"])
    valid = sum(not any("not valid by the norm" in problem for problem in result["problems"]) for result in results)
    agree = any(all(agrees(result, raw=False) for result in run_rule(loaded.domain, rule, tests))
                for rule in gold if rule)
    if passed:
        added = "right rule written" if right else "WRONG RULE WRITTEN"
    else:
        added = "right rule refused" if right else "wrong rule refused"
    return {"tests": {"models": len(tests), "valid": valid, "agree": agree}, "add": added}


def stability(proposed: list[tuple]) -> dict:
    """Jsou opakované odpovědi stejné? (stav, zápis, výsledky na modelech)"""
    status = {proposal.status for proposal, _ in proposed}
    written = {tuple(sorted(candidate["written"] for candidate in candidates)) for _, candidates in proposed}
    results = {(proposal.status, tuple(sorted(candidate["behaviour"] for candidate in candidates)))
               for proposal, candidates in proposed}
    return {"status": len(status) == 1, "spec": len(written) == 1, "results": len(results) == 1}


# celé měření

def evaluate(loaded: SentenceSet, sentences: list[dict], spec: Step, shape: Step | None = None,
             tests: Step | None = None, folder: Path = STORE) -> dict:
    """Vypíše věty i souhrn, vrátí souhrn"""
    steps = {step.name: step for step in (spec, shape, tests) if step}
    kept = {name: step.load(folder)["sentences"] for name, step in steps.items()}
    fingerprints = {name: step.fingerprint for name, step in steps.items()}
    rows = []
    stale = set()
    for sentence in sentences:
        entries = {name: answers.get(sentence["id"]) for name, answers in kept.items()}
        entry = entries["spec"]
        if not entry or entry["text"] != sentence["text"] or "0" not in entry["runs"]:
            continue
        for name in steps:
            if any(answer.get("fingerprint") != fingerprints[name] for answer in answers_of(entries[name]).values()):
                stale.add(name)
        rows.append(measure(loaded, sentence, entries))
    if stale:
        print(f"NOTE: answers of {', '.join(sorted(stale))} were asked with other instructions or another model")
    print("; ".join(f"{title}: {f'{step.model} {step.effort}' if step else '-'}"
                    for title, step in (("step 1 (spec)", spec), ("step 2 (shape)", shape), ("tests", tests))))
    if not rows:
        print("no answers kept for these sentences (ask with --live)")
        return {}
    print_rows(rows)
    measures = summary(rows)
    print_summary(measures, rows)
    return measures


def print_rows(rows: list[dict]) -> None:
    for row in rows:
        line = f"{row['id']}  {row['expect']:<11} {row['template']:<11} {row['status']:<11} {row['result']}"
        if "shape" in row:
            line += f"  shape: {'right' if row['shape']['right'] else 'WRONG'}"
        if "add" in row:
            line += f"  add: {row['add']}"
        print(line)


def summary(rows: list[dict]) -> dict:
    """Počty přes všechny věty"""
    kind = {name: [row for row in rows if row["expect"] == name]
            for name in ("ok", "ambiguous", "unsupported", "outside")}
    shaped = [row["shape"] for row in rows if "shape" in row]
    tested = [row for row in rows if "tests" in row]
    stable = [row["stable"] for row in rows if "stable" in row]

    def total(items: list[dict], key: str) -> float:
        return sum(item.get(key) or 0 for item in items)

    def mean(items: list[dict], key: str) -> float | None:
        values = [item[key] for item in items if item.get(key) is not None]
        return sum(values) / len(values) if values else None

    return {
        "sentences": len(rows),
        "one": len(kind["ok"]),
        "strict": total(kind["ok"], "strict"),
        "loose": total(kind["ok"], "loose"),
        "needless_ambiguous": sum(row["status"] == "ambiguous" for row in kind["ok"]),
        "missed_template": sum(row["status"] == "outside" for row in kind["ok"]),
        "ambiguous": len(kind["ambiguous"]),
        "covered": total(kind["ambiguous"], "covered"),
        "picked_one": sum(row["status"] == "ok" for row in kind["ambiguous"]),
        "unsupported": len(kind["unsupported"]),
        "honest": total(kind["unsupported"], "honest"),
        "outside": len(kind["outside"]),
        "detected": total(kind["outside"], "detected"),
        "specs": total(rows, "specs"),
        "compiled": total(rows, "compiled"),
        "first_total": total(rows, "first_total"),
        "first_compiled": total(rows, "first_compiled"),
        "repaired": total(rows, "repaired"),
        "usd_spec": total(rows, "usd_spec"),
        "usd_spec_all": total(rows, "usd_spec_all"),
        "seconds_spec": mean(rows, "seconds_spec"),
        "shaped": len(shaped),
        "shape_accepted": total(shaped, "accepted"),
        "shape_first": total(shaped, "first_accepted"),
        "shape_right": total(shaped, "right"),
        "shape_paragraphs": total(shaped, "paragraphs_right"),
        "usd_shape": total(shaped, "usd"),
        "seconds_shape": mean(shaped, "seconds"),
        "tested": len(tested),
        "test_models": sum(row["tests"]["models"] for row in tested),
        "test_valid": sum(row["tests"]["valid"] for row in tested),
        "agree": sum(row["tests"]["agree"] for row in tested),
        "agree_of": sum(row["expect"] != "unsupported" for row in tested),
        "add": {name: sum(row["add"] == name for row in tested) for name in ADDED},
        "usd_tests": total(rows, "usd_tests"),
        "seconds_tests": mean(rows, "seconds_tests"),
        "stable": len(stable),
        "stable_status": total(stable, "status"),
        "stable_spec": total(stable, "spec"),
        "stable_results": total(stable, "results"),
    }


def print_summary(m: dict, rows: list[dict]) -> None:
    def price(name: str, count: int) -> str:
        seconds = m[f"seconds_{name}"]
        return f"{m[f'usd_{name}'] / count:.4f} USD and {'-' if seconds is None else f'{seconds:.1f}'} s per sentence"

    print(f"\nsentences {m['sentences']}: one meaning {m['one']}, ambiguous {m['ambiguous']}, unsupported "
          f"{m['unsupported']}, outside the templates {m['outside']}")
    print(f"step 1: right rule strictly {m['strict']} of {m['one']}, loosely {m['loose']}; needless \"ambiguous\" "
          f"{m['needless_ambiguous']}; a template missed (said outside) {m['missed_template']}")
    print(f"step 1: ambiguous recognised with every meaning {m['covered']} of {m['ambiguous']} (one meaning chosen "
          f"{m['picked_one']}); unsupported refused {m['honest']} of {m['unsupported']}; outside recognised "
          f"{m['detected']} of {m['outside']}")
    print(f"step 1: specs that compile at once {m['first_compiled']} of {m['first_total']}, in the end {m['compiled']} "
          f"of {m['specs']} ({m['repaired']} sentences with a repair call)")
    if m["stable"]:
        print(f"step 1: stability ({m['stable']} sentences, {RUNS} answers each): the same status "
              f"{m['stable_status']}, the same spec {m['stable_spec']}, the same results on the models "
              f"{m['stable_results']}")
    print(f"step 1: {price('spec', m['sentences'])} ({m['usd_spec_all']:.3f} USD with the stability answers)")
    if m["shaped"]:
        print(f"step 2: shapes accepted at once {m['shape_first']} of {m['shaped']}, in the end {m['shape_accepted']}; "
              f"right on the models {m['shape_right']}; paragraph flag right {m['shape_paragraphs']}; "
              f"{price('shape', m['shaped'])}")
    if m["tested"]:
        added = ", ".join(f"{name} {count}" for name, count in m["add"].items())
        print(f"tests: models valid by the norm {m['test_valid']} of {m['test_models']}; agree with the meant rule "
              f"{m['agree']} of {m['agree_of']}; add --write: {added}; {price('tests', m['tested'])}")
    by_template = {}
    for row in rows:
        if row["expect"] == "ok":
            by_template.setdefault(row["template"], []).append(row["strict"])
    print("step 1, right rule by template: "
          + ", ".join(f"{name} {sum(right)}/{len(right)}" for name, right in sorted(by_template.items())))
