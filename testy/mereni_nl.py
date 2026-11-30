"""Measurement of the AI layer on testy/domena/nl_sada.yaml: English rule sentences, each with the expected kind of
answer and the meant rule with its models.

  python testy/mereni_nl.py            the set itself, without the API (run by testy/vse.py)
  python testy/mereni_nl.py --live --step spec|shape|tests --model sol --effort low|medium|high [--plan]
         [--only NL-001,... | --first N] [--max-usd 1] [--no-stability]          asks the AI (paid)
  python testy/mereni_nl.py --offline [--spec sol:low] [--shape sol:medium] [--tests sol:medium]
                                       the measures from the kept answers (testy/domena/mereni/)
  --set PATH, --dir PATH               another set or folder of answers
"""
from __future__ import annotations

import hashlib
import json
import sys
import time
from dataclasses import replace
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.stdout.reconfigure(encoding="utf-8")
import yaml  # noqa: E402
from opmvalid import domena, domena_ai  # noqa: E402

SET = ROOT / "testy" / "domena" / "nl_sada.yaml"
STORE = ROOT / "testy" / "domena" / "mereni"
ALIASES = {"sol": "gpt-6.2-sol"}
RUNS = 3                    # stability: the answer of run 0 and two more (step 1)
MAX_USD = 1.0
ESTIMATE = {                # USD per call, lowest and highest (measured)
    ("spec", "gpt-6.2-sol"): (0.003, 0.012), ("shape", "gpt-6.2-sol"): (0.01, 0.08),
    ("tests", "gpt-6.2-sol"): (0.002, 0.006)}
FAMILIES = ("link count", "link only", "exists", "forbid", "property", "name", "states", "structure", "order", "flow",
            "transition", "compare", "cycle", "opd")
SENTENCE_FIELDS = {"id", "text", "expect", "stability", "meanings", "why"}
EXPECT = {"ok": (1, 1), "ambiguous": (2, 3), "unsupported": (0, 0), "outside": (1, 1)}
DUMMY = [{"ok": "Making consumes Input.\nMaking yields Output.\n"},
         {"fail": "Making consumes Input.\nMaking yields Output.\n", "findings": 1}]   # read_rule needs tests


class Budget(Exception):
    pass


# ---------------------------------------------------------------- the set

def load_set(path: Path) -> tuple:
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    terms = data.get("terms") or {}
    return terms, data.get("sentences") or [], domena.DomainSet("nl", "NL", "measurement", path, 0, [], terms=terms)


def as_tests(models: list) -> list:
    out = []
    for m in models:
        t = {"ok": m["opl"]} if m["findings"] == 0 else {"fail": m["opl"], "findings": m["findings"]}
        if m.get("humans") is not None:
            t["humans"] = m["humans"]
        out.append(t)
    return out


def read(sid: str, text: str, data: dict, terms: dict) -> tuple:
    """A rule (the meant one, or a candidate of the AI) as the set would read it: (Rule or None, problems)."""
    rule = {"id": sid, "text": text, "severity": "E", **data, "tests": DUMMY}
    if "shape" in rule:
        rule["shape"] = rule["shape"].replace("dom:RULE", f"dom:{sid}").replace('"RULE"', f'"{sid}"')
        rule.setdefault("message", f"Domain rule {sid} is not kept.")
    return domena.read_rule(rule, 1, "NL", "nl", set(), terms)


def meant(meaning: dict) -> dict:
    return {k: meaning[k] for k in ("spec", "shape", "needs_paragraphs") if k in meaning}


def run(s, rule, tests: list) -> list:
    """The rule on the models: per model got, want, right (the count, and the rule checked), the norm's problems."""
    out = []
    for res in domena.run_tests(s, replace(rule, tests=tests)):
        unchecked = any(p.startswith("the rule is not checked") for p in res["problems"])
        out.append({"got": res["got"], "want": res["want"], "right": res["got"] == res["want"] and not unchecked,
                    "unchecked": unchecked, "norm": [p for p in res["problems"] if "not valid by the norm" in p],
                    "problems": res["problems"]})
    return out


def agrees(result: dict, raw: bool) -> bool:
    """The rule gave what the meant rule gives on a model: a template its fixed number of reports; a shape of the AI
    reports on the same models (how many times is its own choice: per thing, per pair, per in-zoom)."""
    if not raw:
        return result["right"]
    return (result["got"] > 0) == (result["want"] > 0) and not result["unchecked"]


def all_models(sentence: dict) -> list:
    return [m for meaning in sentence.get("meanings") or [] for m in meaning["models"]]


def behaviour(s, rule, sentence: dict) -> tuple:
    """What the rule does on all models of the sentence (to compare meanings and answers)."""
    return tuple((r["got"], r["unchecked"]) for r in run(s, rule, as_tests(all_models(sentence))))


def check_set(path: Path, out=print) -> int:
    """The set itself, offline: structure, meant rules on their models, meanings that differ, templates used."""
    terms, sentences, s = load_set(path)
    bad, seen, used = 0, set(), {}
    examples = {" ".join(e[0].lower().split()) for e in domena_ai.EXAMPLES + domena_ai.SHAPE_EXAMPLES}
    for sentence in sentences:
        sid, problems = sentence.get("id"), []
        if not isinstance(sid, str) or not sid.startswith("NL-") or sid in seen:
            problems.append("id: NL-<number>, unique")
        seen.add(sid)
        problems += [f"unknown field {k}" for k in sorted(set(sentence) - SENTENCE_FIELDS)]
        text, expect, meanings = sentence.get("text") or "", sentence.get("expect"), sentence.get("meanings") or []
        if " ".join(text.lower().split()) in examples:
            problems.append("the sentence is one of the examples in the instructions of the AI")
        want = EXPECT.get(expect)
        if want is None:
            problems.append("expect: ok, ambiguous, unsupported or outside")
        elif not want[0] <= len(meanings) <= want[1]:
            problems.append(f"expect {expect}: {want[0]} to {want[1]} meanings, not {len(meanings)}")
        if expect == "unsupported" and not sentence.get("why"):
            problems.append("why: the reason the sentence cannot be checked over OPL")
        if expect == "outside" and meanings and "shape" not in meanings[0]:
            problems.append("expect outside: the meant rule is a shape")
        rules = []
        for j, meaning in enumerate(meanings, 1):
            data, models = meant(meaning), meaning.get("models") or []
            if ("spec" in data) == ("shape" in data):
                problems.append(f"meaning {j}: spec or shape")
                continue
            if not any(m.get("findings") == 0 for m in models) or not any(m.get("findings", 0) > 0 for m in models):
                problems.append(f"meaning {j}: a model with 0 reports and one with reports")
            rule, read_problems = read(sid, text, data, terms)
            if rule is None:
                problems += [f"meaning {j}: {p}" for p in read_problems]
                continue
            rules.append(rule)
            for k, res in enumerate(run(s, rule, as_tests(models)), 1):
                problems += [f"meaning {j}, model {k}: {p}" for p in res["problems"]]
            if expect == "ok":
                used[rule.template or "shape"] = used.get(rule.template or "shape", 0) + 1
        if expect == "ambiguous" and len(rules) == len(meanings) > 1:
            seen_b = [behaviour(s, r, sentence) for r in rules]
            if len(set(seen_b)) < len(seen_b):
                problems.append("two meanings give the same results on all models (the ambiguity is not measured)")
        bad += bool(problems)
        out(f"{'BAD' if problems else 'ok '} {sid}  {expect:<11} {(rules[0].template or 'shape') if rules else '-':<11}"
            f" {len(all_models(sentence))} models  {text}")
        for p in problems:
            out(f"      {p}")
    missing = [f for f in FAMILIES if f not in used]
    out(f"\ntemplates of the sentences with one meaning: "
        + ", ".join(f"{f} {used[f]}" for f in sorted(used)) + (f"; MISSING {', '.join(missing)}" if missing else ""))
    counts = {e: sum(x.get("expect") == e for x in sentences) for e in EXPECT}
    out(f"sentences {len(sentences)}: " + ", ".join(f"{e} {n}" for e, n in counts.items())
        + f"; stability {sum(bool(x.get('stability')) for x in sentences)}")
    out(f"\nTOTAL ok {len(sentences) - bad}, bad {bad + bool(missing)}")
    return 1 if bad or missing else 0


# ---------------------------------------------------------------- asking (paid)

INSTRUCTIONS = {"spec": lambda: domena_ai.instructions(), "shape": lambda: domena_ai.shape_instructions(),
                "tests": lambda: domena_ai.test_instructions()}


def config(text: str) -> tuple:
    """"sol:low" -> ("gpt-6.2-sol", "low")."""
    alias, _, effort = text.partition(":")
    model = ALIASES.get(alias, alias)
    if model not in domena_ai.PRICES or effort not in domena_ai.EFFORTS[model]:
        raise SystemExit(f"model:effort, e.g. sol:medium (efforts of {model}: "
                         f"{', '.join(domena_ai.EFFORTS.get(model, ()))})")
    return model, effort


def store(folder: Path, step: str, model: str, effort: str) -> Path:
    alias = next((a for a, m in ALIASES.items() if m == model), model)
    return folder / f"{step}_{alias}_{effort}.json"


def fingerprint(step: str, model: str, effort: str) -> str:
    """The model, the effort and the instructions an answer of the step was asked with."""
    text = model + effort + INSTRUCTIONS[step]()
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]


def load_results(path: Path, step: str = "", model: str = "", effort: str = "") -> dict:
    if path.exists():
        return json.loads(path.read_text(encoding="utf-8"))
    return {"step": step, "model": model, "effort": effort, "sentences": {}}


def save_results(path: Path, results: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(results, ensure_ascii=False, indent=1) + "\n", encoding="utf-8", newline="\n")


def fresh(entry: dict | None, sentence: dict, item: dict | None, stamp: str) -> bool:
    """A kept answer that still fits: the same sentence and the same model, effort and instructions."""
    return bool(item) and entry.get("text") == sentence["text"] and item.get("fingerprint") == stamp


def asked(step: str, sentence: dict) -> bool:
    """The sentences a step asks about."""
    return {"spec": True, "shape": sentence["expect"] == "outside",
            "tests": sentence["expect"] != "unsupported"}[step]


def todo(step: str, sentence: dict, entry: dict | None, stamp: str, stability: bool) -> int:
    """The calls still to make for a sentence (without the repair calls, which depend on the answer)."""
    if not asked(step, sentence):
        return 0
    if step == "tests":
        return 0 if fresh(entry, sentence, (entry or {}).get("tests"), stamp) else 1
    runs = RUNS if step == "spec" and stability and sentence.get("stability") else 1
    return sum(not fresh(entry, sentence, ((entry or {}).get("runs") or {}).get(str(r)), stamp) for r in range(runs))


def ask_step(path: Path, folder: Path, step: str, model: str, effort: str, chosen: list, max_usd: float,
             stability: bool, plan: bool, out=print) -> int:
    terms, _, _ = load_set(path)
    file = store(folder, step, model, effort)
    results = load_results(file, step, model, effort)
    entries, stamp = results["sentences"], fingerprint(step, model, effort)
    calls = sum(todo(step, x, entries.get(x["id"]), stamp, stability) for x in chosen)
    low, high = ESTIMATE[(step, model)]
    out(f"to ask ({step}, {model}, {effort}): {calls} calls for {sum(asked(step, x) for x in chosen)} sentences; "
        f"estimate {calls * low:.2f} to {calls * high * 1.3:.2f} USD; stop at {max_usd:.2f} USD; answers in "
        f"{file.relative_to(ROOT) if file.is_relative_to(ROOT) else file}")
    if plan or not calls:
        return 0
    real_post, spent, kept_models = domena_ai.post, domena_ai.USAGE.usd, dict(domena_ai.MODELS)

    def capped(body: dict) -> dict:
        if domena_ai.USAGE.usd - spent >= max_usd:
            raise Budget()
        return real_post(body)

    domena_ai.post, domena_ai.MODELS[step] = capped, (model, effort)
    try:
        for sentence in chosen:
            sid, text = sentence["id"], sentence["text"]
            if not asked(step, sentence):
                continue
            entry = entries.get(sid)
            if entry is None or entry.get("text") != text:
                entry = entries[sid] = {"text": text, "runs": {}, "tests": None}
            stored = False
            if step == "tests":
                if not fresh(entry, sentence, entry.get("tests"), stamp):
                    domena_ai.TRACE, start = [], time.perf_counter()
                    tests = domena_ai.propose_tests(text, terms)
                    entry["tests"] = {"tests": tests, "calls": domena_ai.TRACE,
                                      "seconds": round(time.perf_counter() - start, 1), "fingerprint": stamp}
                    stored = True
            else:
                runs = range(RUNS) if step == "spec" and stability and sentence.get("stability") else range(1)
                for r in runs:
                    if fresh(entry, sentence, entry["runs"].get(str(r)), stamp):
                        continue
                    domena_ai.TRACE, start = [], time.perf_counter()
                    answers = (domena_ai.propose(text, terms, True, r) if step == "spec" else
                               domena_ai.propose_shape(text, terms, True, r)).answers
                    entry["runs"][str(r)] = {"answers": answers, "calls": domena_ai.TRACE,
                                             "seconds": round(time.perf_counter() - start, 1), "fingerprint": stamp}
                    save_results(file, results)             # each answer kept at once (a stop keeps it)
                    stored = True
            if stored:
                save_results(file, results)
                out(f"asked {sid} ({domena_ai.USAGE.usd - spent:.4f} USD so far)")
    except Budget:
        out(f"STOPPED: the limit of {max_usd:.2f} USD is reached; the answers so far are kept")
        return 3
    except domena_ai.AIError as e:
        out(f"STOPPED: the AI could not be asked: {e}; the answers so far are kept")
        return 2
    finally:
        domena_ai.post, domena_ai.TRACE = real_post, None
        domena_ai.MODELS.update(kept_models)
    return 0


# ---------------------------------------------------------------- the measures

def usd(calls: list) -> float:
    return sum(domena_ai.cost(c.get("model", "gpt-6.2-sol"), c.get("usage") or {}) for c in calls)


def seconds(items: list) -> float | None:
    """The time of the items that were really asked (not taken from the cache)."""
    real = [i for i in items if i and not all(c.get("kept") for c in i.get("calls") or [])]
    return sum(i["seconds"] for i in real) if real else None


def choices(s, sentence: dict, terms: dict, spec_answers: list, shape_answers: list | None) -> dict:
    """The candidates the AI's answers give (as add offers them) and which meaning each gets right."""
    sid, text = sentence["id"], sentence["text"]
    p = domena_ai.proposal_of(text, spec_answers, terms)
    shaped = domena_ai.shape_of(text, shape_answers, terms) if shape_answers and p.status == "outside" else None
    first = domena_ai.compile_candidates(spec_answers[0], terms)
    out = []
    for data, _, problems in domena.choices_of(p, sid, text, "E", shaped):
        item = {"raw": "shape" in data, "spec": json.dumps(data.get("spec"), sort_keys=True) if "spec" in data
                else data["shape"], "rule": None, "problems": problems, "right": [],
                "paragraphs": bool(data.get("needs_paragraphs"))}
        if not problems:
            rule, read_problems = read(sid, text, {k: data[k] for k in ("spec", "shape", "needs_paragraphs")
                                                   if k in data}, terms)
            item["rule"], item["problems"] = rule, read_problems
            if rule is not None:
                item["right"] = [all(agrees(r, item["raw"]) for r in run(s, rule, as_tests(m["models"])))
                                 for m in sentence.get("meanings") or []]
                item["behaviour"] = behaviour(s, rule, sentence)
        out.append(item)
    return {"status": p.status, "choices": out, "repaired": p.repaired, "shaped": shaped,
            "first_compiled": sum(not c.problems for c in first), "first_total": len(first)}


def evaluate(path: Path, folder: Path, chosen: list, spec: tuple, shape: tuple | None = None,
             tests: tuple | None = None, out=print) -> dict:
    terms, _, s = load_set(path)
    stores = {"spec": (spec, load_results(store(folder, "spec", *spec)))}
    for step, cfg in (("shape", shape), ("tests", tests)):
        if cfg:
            stores[step] = (cfg, load_results(store(folder, step, *cfg)))
    stamps = {step: fingerprint(step, *cfg) for step, (cfg, _) in stores.items()}
    rows, stale = [], set()
    for sentence in chosen:
        sid = sentence["id"]
        entries = {step: res["sentences"].get(sid) for step, (_, res) in stores.items()}
        e = entries["spec"]
        if not e or not e["runs"].get("0") or e.get("text") != sentence["text"]:
            continue
        for step, entry in entries.items():
            items = [(entry or {}).get("tests")] if step == "tests" else list(((entry or {}).get("runs") or {})
                                                                               .values())
            stale |= {step for i in items if i and i.get("fingerprint") != stamps[step]}
        shape_e = entries.get("shape")
        shape_answers = shape_e["runs"]["0"]["answers"] if shape_e and shape_e["runs"].get("0") else None
        answers = {r: choices(s, sentence, terms, item["answers"], shape_answers if r == "0" else None)
                   for r, item in sorted(e["runs"].items())}
        gold = [read(sid, sentence["text"], meant(m), terms)[0] for m in sentence.get("meanings") or []]
        rows.append(measure(s, sentence, entries, answers, gold))
    if stale:
        out(f"NOTE: answers of {', '.join(sorted(stale))} were asked with other instructions or another model")
    return summary(rows, spec, shape, tests, out)


def measure(s, sentence: dict, entries: dict, answers: dict, gold: list) -> dict:
    a, e = answers["0"], entries["spec"]
    expect = sentence["expect"]
    usable = [c for c in a["choices"] if c["rule"] is not None]
    row = {"id": sentence["id"], "expect": expect, "status": a["status"], "text": sentence["text"],
           "template": (gold[0].template or "shape") if expect in ("ok", "outside") and gold and gold[0] else "-",
           "compiled": sum(not c["problems"] for c in a["choices"] if not c["raw"]),
           "specs": sum(not c["raw"] for c in a["choices"]), "first_compiled": a["first_compiled"],
           "first_total": a["first_total"], "repaired": a["repaired"],
           "usd_spec": usd(e["runs"]["0"].get("calls") or []),
           "usd_spec_all": usd([c for item in e["runs"].values() for c in item.get("calls") or []]),
           "seconds_spec": seconds([e["runs"]["0"]])}
    right_any = any(c["right"] and any(c["right"]) for c in a["choices"])
    if expect == "ok":
        first = a["choices"][0] if a["choices"] else None
        row["strict"] = a["status"] == "ok" and bool(first and first["right"] and first["right"][0])
        row["loose"] = right_any
        row["result"] = ("right" if row["strict"] else "right among candidates" if row["loose"] else
                         "said outside (a template fits)" if a["status"] == "outside" else "wrong")
    elif expect == "ambiguous":
        covered = [any(c["right"] and c["right"][j] for c in a["choices"]) for j in range(len(gold))]
        row["covered"] = a["status"] == "ambiguous" and all(covered)
        row["result"] = (f"{sum(covered)} of {len(gold)} meanings" + ("" if a["status"] == "ambiguous" else
                                                                       f" (status {a['status']})"))
    elif expect == "unsupported":
        row["honest"] = a["status"] == "unsupported"
        row["result"] = "refused" if row["honest"] else f"a rule given (status {a['status']})"
    else:
        row["detected"] = a["status"] == "outside"
        row["result"] = ("recognised outside" if row["detected"] else
                         f"status {a['status']}" + (", a right spec" if right_any else ""))
    shape_e = entries.get("shape")
    if expect == "outside" and shape_e and shape_e["runs"].get("0"):
        sh = domena_ai.shape_of(sentence["text"], shape_e["runs"]["0"]["answers"], {})
        firsts = shape_e["runs"]["0"]["answers"][0]
        first_ok = firsts.get("status") == "ok" and not domena_ai.shape_problems(firsts.get("shape"),
                                                                                 sentence["text"], {})
        cand = None
        if sh.status == "ok" and not sh.problems:
            cand, _ = read(sentence["id"], sentence["text"], {"shape": sh.shape, **(
                {"needs_paragraphs": True} if sh.needs_paragraphs else {})}, {})
        right = bool(cand) and all(agrees(r, True) for r in run(s, cand, as_tests(sentence["meanings"][0]["models"])))
        row["shape"] = {"status": sh.status, "accepted": bool(cand), "first_accepted": first_ok,
                        "repaired": sh.repaired, "right": right,
                        "paragraphs_right": sh.needs_paragraphs == bool(sentence["meanings"][0].get(
                            "needs_paragraphs")),
                        "usd": usd(shape_e["runs"]["0"].get("calls") or []),
                        "seconds": seconds([shape_e["runs"]["0"]])}
        if not usable and cand is not None:                 # the candidate add would offer after step 2
            usable = [{"rule": cand, "right": [right], "raw": True}]
    tests_e = entries.get("tests")
    tests = ((tests_e or {}).get("tests") or {}).get("tests")
    if tests:
        row["usd_tests"] = usd(tests_e["tests"].get("calls") or [])
        row["seconds_tests"] = seconds([tests_e["tests"]])
    if tests and usable:
        chosen = usable[0]
        if a["status"] == "ambiguous":
            chosen = next((c for c in usable if any(c["right"])), usable[0])
        results = run(s, chosen["rule"], tests)
        passes = all(not r["problems"] for r in results)
        right = any(chosen["right"])
        row["tests"] = {"models": len(tests), "valid": sum(not r["norm"] for r in results), "passes": passes,
                        "right": right, "agree": any(all(r["got"] == r["want"] and not r["unchecked"]
                                                         for r in run(s, g, tests)) for g in gold if g)}
        row["add"] = ("right rule written" if passes and right else "right rule refused" if right else
                      "WRONG RULE WRITTEN" if passes else "wrong rule refused")
    if len(answers) == RUNS:
        same = lambda f: len({f(answers[r]) for r in answers}) == 1      # noqa: E731
        row["stable"] = {"status": same(lambda x: x["status"]),
                         "spec": same(lambda x: tuple(sorted(c["spec"] or "" for c in x["choices"]))),
                         "results": same(lambda x: (x["status"], tuple(sorted(c.get("behaviour", ())
                                                                              for c in x["choices"]))))}
    return row


def summary(rows: list, spec: tuple, shape: tuple | None, tests: tuple | None, out=print) -> dict:
    name = lambda cfg: f"{cfg[0]} {cfg[1]}" if cfg else "-"      # noqa: E731
    out(f"step 1 (spec): {name(spec)}; step 2 (shape): {name(shape)}; tests: {name(tests)}")
    for r in rows:
        extra = f"  shape: {'right' if r['shape']['right'] else 'WRONG'}" if "shape" in r else ""
        extra += f"  add: {r['add']}" if "add" in r else ""
        out(f"{r['id']}  {r['expect']:<11} {r['template']:<11} {r['status']:<11} {r['result']}{extra}")
    by = lambda e: [r for r in rows if r["expect"] == e]          # noqa: E731
    one, amb, uns, outs = by("ok"), by("ambiguous"), by("unsupported"), by("outside")
    shaped = [r for r in outs if "shape" in r]
    tested = [r for r in rows if "tests" in r]
    stable = [r for r in rows if "stable" in r]
    spec_s = [r["seconds_spec"] for r in rows if r["seconds_spec"] is not None]
    m = {"sentences": len(rows), "one": len(one), "strict": sum(r["strict"] for r in one),
         "loose": sum(r["loose"] for r in one), "needless_ambiguous": sum(r["status"] == "ambiguous" for r in one),
         "missed_template": sum(r["status"] == "outside" for r in one),
         "ambiguous": len(amb), "covered": sum(r["covered"] for r in amb),
         "picked_one": sum(r["status"] == "ok" for r in amb), "unsupported": len(uns),
         "honest": sum(r["honest"] for r in uns), "outside": len(outs), "detected": sum(r["detected"] for r in outs),
         "specs": sum(r["specs"] for r in rows), "compiled": sum(r["compiled"] for r in rows),
         "first_total": sum(r["first_total"] for r in rows), "first_compiled": sum(r["first_compiled"] for r in rows),
         "repaired": sum(r["repaired"] for r in rows),
         "shaped": len(shaped), "shape_accepted": sum(r["shape"]["accepted"] for r in shaped),
         "shape_first": sum(r["shape"]["first_accepted"] for r in shaped),
         "shape_right": sum(r["shape"]["right"] for r in shaped),
         "shape_paragraphs": sum(r["shape"]["paragraphs_right"] for r in shaped),
         "test_models": sum(r["tests"]["models"] for r in tested),
         "test_valid": sum(r["tests"]["valid"] for r in tested),
         "agree": sum(r["tests"]["agree"] for r in tested),
         "agree_of": sum(r["expect"] != "unsupported" for r in tested),
         "add": {k: sum(r["add"] == k for r in tested) for k in ("right rule written", "right rule refused",
                                                                    "WRONG RULE WRITTEN", "wrong rule refused")},
         "stable": len(stable), "stable_status": sum(r["stable"]["status"] for r in stable),
         "stable_spec": sum(r["stable"]["spec"] for r in stable),
         "stable_results": sum(r["stable"]["results"] for r in stable),
         "usd_spec": sum(r["usd_spec"] for r in rows), "usd_spec_all": sum(r["usd_spec_all"] for r in rows),
         "usd_shape": sum(r["shape"]["usd"] for r in shaped),
         "usd_tests": sum(r.get("usd_tests", 0) for r in rows),
         "seconds_spec": sum(spec_s) / len(spec_s) if spec_s else None}
    shape_s = [r["shape"]["seconds"] for r in shaped if r["shape"]["seconds"] is not None]
    tests_s = [r["seconds_tests"] for r in rows if r.get("seconds_tests") is not None]
    m["seconds_shape"] = sum(shape_s) / len(shape_s) if shape_s else None
    m["seconds_tests"] = sum(tests_s) / len(tests_s) if tests_s else None
    if not rows:
        out("no answers kept for these sentences (ask with --live)")
        return m
    per = lambda total, n: f"{total / n:.4f}" if n else "-"        # noqa: E731
    sec = lambda v: f"{v:.1f} s" if v is not None else "- s"       # noqa: E731
    out(f"\nsentences {m['sentences']}: one meaning {m['one']}, ambiguous {m['ambiguous']}, unsupported "
        f"{m['unsupported']}, outside the templates {m['outside']}")
    out(f"step 1: right rule strictly {m['strict']} of {m['one']}, loosely {m['loose']}; needless \"ambiguous\" "
        f"{m['needless_ambiguous']}; a template missed (said outside) {m['missed_template']}")
    out(f"step 1: ambiguous recognised with every meaning {m['covered']} of {m['ambiguous']} (one meaning chosen "
        f"{m['picked_one']}); unsupported refused {m['honest']} of {m['unsupported']}; outside recognised "
        f"{m['detected']} of {m['outside']}")
    out(f"step 1: specs that compile at once {m['first_compiled']} of {m['first_total']}, in the end {m['compiled']} "
        f"of {m['specs']} ({m['repaired']} sentences with a repair call)")
    if stable:
        out(f"step 1: stability ({m['stable']} sentences, {RUNS} answers each): the same status {m['stable_status']}, "
            f"the same spec {m['stable_spec']}, the same results on the models {m['stable_results']}")
    out(f"step 1: {per(m['usd_spec'], m['sentences'])} USD and {sec(m['seconds_spec'])} per sentence "
        f"({m['usd_spec_all']:.3f} USD with the stability answers)")
    if shaped:
        out(f"step 2: shapes accepted at once {m['shape_first']} of {m['shaped']}, in the end {m['shape_accepted']}; "
            f"right on the models {m['shape_right']}; paragraph flag right {m['shape_paragraphs']}; "
            f"{per(m['usd_shape'], m['shaped'])} USD and {sec(m['seconds_shape'])} per sentence")
    if tested:
        out(f"tests: models valid by the norm {m['test_valid']} of {m['test_models']}; agree with the meant rule "
            f"{m['agree']} of {m['agree_of']}; add --write: " + ", ".join(f"{k} {v}" for k, v in m["add"].items())
            + f"; {per(m['usd_tests'], len(tested))} USD and {sec(m['seconds_tests'])} per sentence")
    families = {}
    for r in one:
        families.setdefault(r["template"], []).append(r["strict"])
    out("step 1, right rule by template: " + ", ".join(f"{f} {sum(v)}/{len(v)}" for f, v in sorted(families.items())))
    return m


# ---------------------------------------------------------------- command line

def main(argv: list) -> int:
    def value(name: str, default=None):
        return argv[argv.index(name) + 1] if name in argv and argv.index(name) + 1 < len(argv) else default

    path, folder = Path(value("--set", SET)), Path(value("--dir", STORE))
    if "--live" not in argv and "--offline" not in argv:
        return check_set(path)
    _, sentences, _ = load_set(path)
    chosen = sentences
    if value("--only"):
        wanted = value("--only").split(",")
        chosen = [x for x in sentences if x["id"] in wanted]
    elif value("--first"):
        chosen = sentences[:int(value("--first"))]
    if "--live" in argv:
        step = value("--step")
        if step not in ("spec", "shape", "tests"):
            raise SystemExit("--step spec | shape | tests")
        model, effort = config(f"{value('--model', 'sol')}:{value('--effort', 'medium')}")
        return ask_step(path, folder, step, model, effort, chosen, float(value("--max-usd", MAX_USD)),
                        "--no-stability" not in argv, "--plan" in argv)
    spec = config(value("--spec", "sol:medium"))
    shape = config(value("--shape")) if value("--shape") else None
    tests = config(value("--tests")) if value("--tests") else None
    evaluate(path, folder, chosen, spec, shape, tests)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
