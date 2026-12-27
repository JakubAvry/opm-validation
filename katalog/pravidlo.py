"""Jedno pravidlo celé: záznam v katalogu, věty normy (když je iso/), tvar SHACL a testy

Použití:
python katalog/pravidlo.py 9-036 [--run]        --run = spustí i neplatné modely pravidla
python katalog/pravidlo.py --random             náhodné pravidlo, které se kontroluje
"""

from __future__ import annotations
import random
import re
import sys
from pathlib import Path
import yaml

HERE = Path(__file__).resolve().parent
sys.path.append(str(HERE.parent / "testy"))
from pokryti import CATEGORY, ISO_PAGES, WORDS, clause_lines
from spolecne import invalid_models, valid_sentences
from tvary import plan_ids

PDF_SHIFT = 8       # strana PDF = tištěná strana + 8
SHOWN_SENTENCES = 5
SHOWN_MODELS = 3


def read_rules() -> dict[str, dict]:
    data = yaml.safe_load((HERE / "pravidla.yaml").read_text(encoding="utf-8"))
    return {rule["id"]: rule for rule in data["rules"]}


def full_code(code: str) -> str:
    """9-036 -> OPM-9-036"""
    code = code.strip().upper()
    return code if code.startswith(("OPM-", "OPC-")) else f"OPM-{code}"


def print_record(rule: dict) -> None:
    check = rule["check"]
    where = "no ISO clause" if str(rule["iso"]) == "-" else f"ISO {rule['iso']}"
    if rule.get("page"):
        where += f", printed page {rule['page']} (PDF page {rule['page'] + PDF_SHIFT})"
    print(f"{rule['id']}  {where}, {rule['strength']}, source {rule['source']}")
    checked = f"checked by {check['by']}"
    if check["by"] == "shacl":
        checked += " (SHACL Core)" if check.get("core") else " (SHACL-SPARQL)"
    details = [f"category {rule['category']} {CATEGORY[rule['category']]}", checked]
    details += [f"{key} {check[key]}" for key in ("status", "needs") if check.get(key)]
    print("; ".join(details))
    print(f"\nRULE (paraphrase): {rule['rule']}")
    for key in ("plan", "production", "reason"):
        if check.get(key):
            print(f"{key.upper()}: {check[key]}")
    if rule.get("severity"):
        print(f"\nREPORT {rule['severity']}: {rule.get('message') or ''}")
        if rule.get("hint"):
            print(f"FIX: {rule['hint']}")
    if rule.get("note"):
        print(f"NOTE: {rule['note']}")


def print_norm(clause: str) -> None:
    """Věty článku se shall a should"""
    if clause == "-":
        return
    if not ISO_PAGES.exists():
        print(f"\n(ISO text not found: {ISO_PAGES})")
        return
    lines = []
    files = []
    for current, file, line in clause_lines(ISO_PAGES):
        if current == clause:
            lines.append(line.strip())
            if file not in files:
                files.append(file)
    print(f"\nISO {clause} ({', '.join(files) or 'not found'} in {ISO_PAGES}):")
    sentences = re.split(r"(?<=[.;])\s+(?=[A-Z])", " ".join(lines))
    required = [sentence for sentence in sentences if any(word.search(sentence) for word in WORDS.values())]
    for sentence in required or ["(no sentence with shall / should; the requirement is stated without them)"]:
        print(f"  - {sentence}")


def print_shapes(rule: dict, rules: dict[str, dict]) -> None:
    """Vlastní tvar, nebo tvary, které pravidlo sdílí"""
    if rule["check"]["by"] != "shacl":
        return
    if rule.get("shape"):
        shared = []
        shapes = [rule["shape"]]
    else:
        shared = [code for code in plan_ids(rule) if rules.get(code, {}).get("shape")]
        shapes = [rules[code]["shape"] for code in shared]
    named = f" (shared: {', '.join(shared)})" if shared else ""
    print(f"\nSHACL SHAPE{named}:")
    for shape in shapes:
        print("  " + shape.rstrip().replace("\n", "\n  "))


def print_tests(code: str, run: bool) -> None:
    models, explained = invalid_models()
    models = [model for model in models if code in model.codes]
    valid = [sentence.text for sentence in valid_sentences() if code in sentence.rules]
    print(f"\nTESTS: {len(models)} invalid case(s) in testy/vety_neplatne.txt, "
          f"{len(valid)} valid sentence(s) in testy/vety_platne.txt")
    if code in explained:
        print(f"  no own case: {explained[code]}")
    for text in valid[:SHOWN_SENTENCES]:
        print(f"  valid: {text}")
    for model in models[:SHOWN_MODELS]:
        options = "".join(f" | {key}={value}" for key, value in model.options.items())
        print(f"  == {', '.join(sorted(model.codes))}{options}")
        for line in model.lines:
            if line.strip():
                print(f"     {line}")
        if run:
            print_report(model)
    if len(models) > SHOWN_MODELS:
        print(f"  … and {len(models) - SHOWN_MODELS} more")


def print_report(model) -> None:
    from opmvalid import validate
    for entry in validate.check(model.text, model.profile, model.humans)["entries"]:
        if entry["severity"] in ("E", "W"):
            print(f"     -> {entry['severity']} {entry['code']} line {entry['line']}: {entry['message']}")


def main(argv: list[str]) -> int:
    rules = read_rules()
    codes = [full_code(arg) for arg in argv if not arg.startswith("--")]
    if "--random" in argv:
        codes = [random.choice([code for code, rule in rules.items() if rule["check"]["by"] != "none"])]
    if not codes:
        print(__doc__)
        return 2
    code = codes[0]
    if code not in rules:
        print(f"{code}: not in katalog/pravidla.yaml")
        return 2
    print_record(rules[code])
    print_norm(str(rules[code]["iso"]))
    print_shapes(rules[code], rules)
    print_tests(code, "--run" in argv)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
