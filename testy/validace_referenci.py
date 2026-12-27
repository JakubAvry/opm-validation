"""Validátor na modelech OPCloudu (testy/reference): počty hlášení podle kódu

Chyba v profilu opcloud = OPCloud dovoluje něco, co norma ne, nebo falešný nález validátoru

Použití:
python testy/validace_referenci.py [--profile iso|opcloud] [--vypis]        --vypis = vypíše i chyby
"""

from __future__ import annotations
import argparse
import sys
import time
from collections import Counter
from spolecne import REFERENCES, unfilled
from opmvalid import validate


def main() -> int:
    arguments = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    arguments.add_argument("--profile", choices=["iso", "opcloud"], default="opcloud")
    arguments.add_argument("--vypis", action="store_true")
    options = arguments.parse_args()
    total = Counter()
    empty = []
    start = time.perf_counter()
    for file in REFERENCES:
        report = validate.check(file.read_text(encoding="utf-8"), options.profile)
        errors = [entry for entry in report["entries"] if entry["severity"] == "E"]
        codes = Counter(entry["code"] for entry in errors)
        print(f"{file.stem}: errors {report['errors']}, warnings {report['warnings']}  "
              f"{', '.join(f'{code} {count}' for code, count in codes.items())}")
        if options.vypis:
            for entry in errors:
                print(f"    {entry['code']} line {entry['line']}: {entry['message'][:160]}")
        total.update((entry["severity"], entry["code"]) for entry in report["entries"]
                     if entry["code"] != "NOT-CHECKED")
        empty += [f"{file.stem} {entry['code']} line {entry['line']}: {entry['message'][:160]}"
                  for entry in unfilled(report)]
    print(f"\nprofile {options.profile}, {time.perf_counter() - start:.0f} s")
    for (severity, code), count in sorted(total.items()):
        print(f"  {severity} {code}: {count}")
    for line in empty:
        print(f"  unfilled: {line}")
    print(f"reports with an unfilled value (…): {len(empty)}")
    return 1 if empty else 0


if __name__ == "__main__":
    sys.exit(main())
