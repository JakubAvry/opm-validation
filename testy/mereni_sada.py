"""Sada vět pro měření AI (domena/nl_sada.yaml): anglická pravidla se správnou odpovědí a modely

Věta má druh odpovědi (expect) a pro každý význam vzorové pravidlo:
ok              jeden význam, vyjádří ho šablona
ambiguous       víc významů
unsupported     z OPL nejde zkontrolovat
outside         jde zkontrolovat jen tvarem SHACL, žádná šablona nesedí
"""

from __future__ import annotations
from collections import Counter
from dataclasses import dataclass, replace
from pathlib import Path
import yaml
from spolecne import TESTS
from opmvalid import prompts, rule_sets, rule_tests

SET = TESTS / "domena" / "nl_sada.yaml"
MEANINGS = {"ok": (1, 1), "ambiguous": (2, 3), "unsupported": (0, 0), "outside": (1, 1)}        # kolik významů smí mít
FIELDS = {"id", "text", "expect", "stability", "meanings", "why"}
TEMPLATES = ("link count", "link only", "exists", "forbid", "property", "name", "states", "structure", "order", "flow",
             "transition", "compare", "cycle", "opd")
PROBE = "Making consumes Input.\nMaking yields Output.\n"


@dataclass
class SentenceSet:
    """Načtená sada"""
    sentences: list[dict]
    terms: dict     # pojmy, které AI dostane s větou
    domain: rule_sets.DomainSet     # prázdná doménová sada, ve které se pravidla zkouší


def load_set(path: Path = SET) -> SentenceSet:
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    terms = data.get("terms") or {}
    domain = rule_sets.DomainSet("nl", "NL", "measurement", path, 0, [], terms=terms)
    return SentenceSet(data.get("sentences") or [], terms, domain)


# pravidla vět

def read_rule(sentence: dict, data: dict, terms: dict) -> tuple:
    """Pravidlo (vzorové nebo od AI) načtené jako pravidlo sady: (pravidlo nebo None, chyby)"""
    rule_id = sentence["id"]
    rule = {"id": rule_id, "text": sentence["text"], "severity": "E"}
    for key in ("spec", "shape", "needs_paragraphs"):
        if key in data:
            rule[key] = data[key]
    if "shape" in rule:
        rule["shape"] = rule["shape"].replace("dom:RULE", f"dom:{rule_id}").replace('"RULE"', f'"{rule_id}"')
        rule["message"] = f"Domain rule {rule_id} is not kept."
    rule["tests"] = [{"ok": PROBE}, {"fail": PROBE, "findings": 1}]     # bez testů by se tvar nenačetl
    return rule_sets.read_rule(rule, 1, "NL", "nl", set(), terms)


def as_tests(models: list[dict]) -> list[dict]:
    """Modely věty jako testy pravidla"""
    tests = []
    for model in models:
        if model["findings"] == 0:
            test = {"ok": model["opl"]}
        else:
            test = {"fail": model["opl"], "findings": model["findings"]}
        if model.get("humans") is not None:
            test["humans"] = model["humans"]
        tests.append(test)
    return tests


def meanings_of(sentence: dict) -> list[dict]:
    return sentence.get("meanings") or []


def run_rule(domain: rule_sets.DomainSet, rule: rule_sets.Rule, tests: list[dict]) -> list[dict]:
    """Výsledky pravidla na testech, unchecked = model pravidlo nezkouší (chybí odstavce, rozklad nebo lidé)"""
    results = rule_tests.run_tests(domain, replace(rule, tests=tests))
    for result in results:
        result["unchecked"] = any(problem.startswith("the rule is not checked") for problem in result["problems"])
    return results


def behaviour(domain: rule_sets.DomainSet, rule: rule_sets.Rule, sentence: dict) -> tuple:
    """Co pravidlo dělá na všech modelech věty (na porovnání dvou pravidel)"""
    models = [model for meaning in meanings_of(sentence) for model in meaning["models"]]
    return tuple((result["got"], result["unchecked"]) for result in run_rule(domain, rule, as_tests(models)))


# kontrola sady (bez API)

def sentence_problems(sentence: dict) -> list[str]:
    """Chyby zápisu věty"""
    problems = [f"unknown field {key}" for key in sorted(set(sentence) - FIELDS)]
    if not str(sentence.get("id")).startswith("NL-"):
        problems.append("id: NL-<number>")
    examples = [text for text, *_ in prompts.EXAMPLES + prompts.SHAPE_EXAMPLES]
    if sentence.get("text") in examples:
        problems.append("the sentence is one of the examples in the instructions of the AI")
    expect = sentence.get("expect")
    if expect not in MEANINGS:
        return problems + ["expect: ok, ambiguous, unsupported or outside"]
    least, most = MEANINGS[expect]
    meanings = meanings_of(sentence)
    if not least <= len(meanings) <= most:
        problems.append(f"expect {expect}: {least} to {most} meanings, not {len(meanings)}")
    if expect == "unsupported" and not sentence.get("why"):
        problems.append("why: the reason the sentence cannot be checked over OPL")
    if expect == "outside" and meanings and "shape" not in meanings[0]:
        problems.append("expect outside: the meant rule is a shape")
    for number, meaning in enumerate(meanings, start=1):
        findings = [model.get("findings") for model in meaning.get("models") or []]
        if 0 not in findings or not any(findings):
            problems.append(f"meaning {number}: a model with 0 reports and one with reports")
    return problems


def check_sentence(sentence: dict, terms: dict, domain: rule_sets.DomainSet) -> tuple[list, list[str]]:
    """(vzorová pravidla, chyby), vzorové pravidlo musí na modelech dát svůj počet nálezů"""
    problems = sentence_problems(sentence)
    rules = []
    for number, meaning in enumerate(meanings_of(sentence), start=1):
        rule, rule_problems = read_rule(sentence, meaning, terms)
        problems += [f"meaning {number}: {problem}" for problem in rule_problems]
        if rule is None:
            continue
        rules.append(rule)
        for i, result in enumerate(run_rule(domain, rule, as_tests(meaning["models"])), start=1):
            problems += [f"meaning {number}, model {i}: {problem}" for problem in result["problems"]]
    if len(rules) > 1 and len({behaviour(domain, rule, sentence) for rule in rules}) < len(rules):
        problems.append("two meanings give the same results on all models (the ambiguity is not measured)")
    return rules, problems


def check_set(path: Path = SET) -> int:
    loaded = load_set(path)
    bad = 0
    templates = Counter()
    ids = Counter(sentence.get("id") for sentence in loaded.sentences)
    for sentence in loaded.sentences:
        rules, problems = check_sentence(sentence, loaded.terms, loaded.domain)
        if ids[sentence.get("id")] > 1:
            problems.append("id: used twice")
        template = (rules[0].template or "shape") if rules else "-"
        if sentence["expect"] == "ok":
            templates[template] += 1
        models = sum(len(meaning["models"]) for meaning in meanings_of(sentence))
        bad += bool(problems)
        print(f"{'BAD' if problems else 'ok '} {sentence['id']}  {sentence['expect']:<11} {template:<11} "
              f"{models} models  {sentence['text']}")
        for problem in problems:
            print(f"      {problem}")
    missing = [template for template in TEMPLATES if template not in templates]
    used = ", ".join(f"{template} {count}" for template, count in sorted(templates.items()))
    print(f"\ntemplates of the sentences with one meaning: {used}")
    if missing:
        print(f"BAD templates without a sentence: {', '.join(missing)}")
    kinds = Counter(sentence["expect"] for sentence in loaded.sentences)
    stability = sum(bool(sentence.get("stability")) for sentence in loaded.sentences)
    print(f"sentences {len(loaded.sentences)}: {', '.join(f'{kind} {kinds[kind]}' for kind in MEANINGS)}; "
          f"stability {stability}")
    print(f"\nTOTAL ok {len(loaded.sentences) - bad}, bad {bad + bool(missing)}")
    return 1 if bad or missing else 0
