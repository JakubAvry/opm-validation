"""Neplatné modely (vety_neplatne.txt): každý musí dát přesně své chyby a varování, nic navíc

Hlídá i vyplněné texty a jestli má každý tvar z tvary.ttl vlastní model nebo důvod, proč ho nemá

Použití:
python testy/test_neplatne.py [-v]          -v = vypíše i modely, které jsou v pořádku
"""

from __future__ import annotations
import re
import sys
from spolecne import ROOT, Case, codes_of, invalid_models, unfilled
from opmvalid import validate


def check(case: Case, verbose: bool) -> bool:
    report = validate.check(case.text, case.profile, case.humans)
    got = codes_of(report)
    missing_info = case.info - codes_of(report, "I")
    empty = unfilled(report)
    passed = got == case.codes and not missing_info and not empty
    if passed and not verbose:
        return True
    print(f"{'ok ' if passed else 'BAD'} expected {sorted(case.codes) or '-'}, got {sorted(got) or '-'}"
          f"{', unfilled' if empty else ''}{f', info missing: {sorted(missing_info)}' if missing_info else ''}")
    for entry in report["entries"]:
        if entry["severity"] in ("E", "W") or verbose:
            print(f"      {entry['severity']} {entry['code']:11} line {entry['line']}: {entry['message']}")
            if entry["hint"]:
                print(f"        hint: {entry['hint']}")
    return passed


def main() -> int:
    cases, explained = invalid_models()
    bad = sum(not check(case, "-v" in sys.argv) for case in cases)
    tested = set().union(*(case.codes for case in cases))
    shapes = set(re.findall(r'opm:rule "([^"]+)"', (ROOT / "opmvalid" / "tvary.ttl").read_text(encoding="utf-8")))
    missing = shapes - tested - set(explained)
    print(f"cases {len(cases)}, ok {len(cases) - bad}, bad {bad}; shapes {len(shapes)}: with a case "
          f"{len(shapes & tested)}, explained {len(shapes & set(explained))}, without a case: "
          f"{', '.join(sorted(missing)) or 'none'}")
    return 1 if bad or missing else 0


if __name__ == "__main__":
    sys.exit(main())
