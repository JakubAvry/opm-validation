"""Hints with a ready sentence (2.0.3): the double links of OPM-8-004 written as the one sentence of the norm, a
start "from any other state" before alternative states (OPM-12-009), a name with "of" (OPM-10-050), and the forms
of Annex A and Figure C.2 that are read (DIALECT). Each case: OPL text, code, the text the hint must contain.

Usage (in the repository root): python testy/test_rady.py
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from opmvalid import validate  # noqa: E402

CLAIM = "Claim can be assessed, approved, rejected, or paid.\nClerk handles Deciding.\nClerk handles Paying.\n"
CASES = [
    # a condition and a change of the same object: one sentence (9.5.3.3)
    (CLAIM + "Paying occurs if Claim is at state approved, otherwise Paying is skipped.\nPaying changes Claim from approved to paid.",
     "OPM-8-004", '"Paying occurs if Claim is approved, in which case Paying changes Claim from approved to paid, '
                  'otherwise Paying is skipped."'),
    (CLAIM + "Paying occurs if Claim is approved, otherwise Paying is skipped.\nPaying affects Claim.",
     "OPM-8-004", '"Paying occurs if Claim is approved, in which case Paying changes Claim from approved, otherwise'),
    # a condition on another state than the change starts from: no ready sentence, the general hint
    (CLAIM + "Paying occurs if Claim is approved, otherwise Paying is skipped.\nPaying changes Claim from assessed to paid.",
     "OPM-8-004", "Keep the strongest link"),
    # two changes into alternative states, or from alternative states (12.4, A.4.5.2.5)
    (CLAIM + "Deciding changes Claim from assessed to approved.\nDeciding changes Claim from assessed to rejected.",
     "OPM-8-004", '"Deciding changes Claim from assessed to exactly one of approved or rejected."'),
    (CLAIM + "Paying changes Claim from approved to paid.\nPaying changes Claim from rejected to paid.",
     "OPM-8-004", '"Paying changes Claim from approved or rejected to paid."'),
    # a condition on an object that the process creates (8.2.3)
    ("Clerk handles Creating.\nCreating occurs if Customer does not exist, otherwise Creating is skipped.\nCreating yields Customer.",
     "OPM-8-004", 'keep "Creating yields Customer." and leave out the condition sentence'),
    # an OPCloud start before ISO alternatives
    (CLAIM + "Deciding changes Claim from any other state to exactly one of approved or rejected.",
     "OPM-12-009", '"Deciding changes Claim to exactly one of approved or rejected."'),
    # a name with "of", and an exhibition sentence with another owner after "of"
    ("Clerk handles Listing.\nListing affects List of New Notices.",
     "OPM-10-050", 'name it without "of": "New Notices List"'),
    ("Goods exhibits Weight.\nLorry exhibits Load of Goods.\nDriver handles Loading.\nLoading affects Lorry.",
     "OPM-10-050", '"Lorry exhibits Load." If "Load" belongs to "Goods", write "Goods exhibits Load." instead'),
]
ONE = "Claim can be assessed, approved, rejected, or paid.\nClerk handles Deciding.\n"
READ = [   # forms that are read: (OPL, the expected DIALECT text or None for none)
    (ONE + "Deciding changes Claim to exactly one of approved or rejected.", None),
    (ONE + "Deciding changes Claim from assessed to approved or rejected.", "Annex A"),
    (ONE + "Deciding changes Claim from approved or rejected to paid.", None),
    ("Goods exhibits Amount of Goods and Weight.\nAmount of Goods can be small or large.\nPacker handles Weighing.\n"
     "Weighing affects Amount of Goods.", "Figure C.2"),
]


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    bad = 0
    for text, code, part in CASES:
        hints = [e["hint"] or "" for e in validate.check(text, "iso", None)["entries"] if e["code"] == code]
        if not any(part in h for h in hints):
            bad += 1
            print(f"CHYBA {code}: rada bez «{part}»\n  {hints}\n  {text!r}")
    for text, dialect in READ:
        entries = validate.check(text, "iso", None)["entries"]
        errors = [e["code"] for e in entries if e["severity"] == "E"]
        found = [e["message"] for e in entries if e["code"] == "DIALECT"]
        if errors or (dialect and not any(dialect in m for m in found)) or (not dialect and found):
            bad += 1
            print(f"CHYBA čtení: chyby {errors}, DIALECT {found}\n  {text!r}")
    print(f"rad {len(CASES)}, tvarů {len(READ)}, chyb {bad}")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
