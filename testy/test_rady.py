"""Rady s hotovou větou, kterou jde rovnou použít, a formy přílohy A a obrázku C.2, které se čtou

Použití:
python testy/test_rady.py
"""

from __future__ import annotations
import sys
from spolecne import Results, codes_of
from opmvalid import validate

CLAIM = "Claim can be assessed, approved, rejected, or paid.\nClerk handles Deciding.\n"
CLAIM_2 = f"{CLAIM}Clerk handles Paying.\n"

# (co se zkouší, model, kód chyby, text, který musí být v radě)
HINTS = [
    ("condition and change of one object (9.5.3.3)",
     CLAIM_2 + "Paying occurs if Claim is at state approved, otherwise Paying is skipped.\n"
     "Paying changes Claim from approved to paid.",
     "OPM-8-004",
     '"Paying occurs if Claim is approved, in which case Paying changes Claim from approved to paid, '
     'otherwise Paying is skipped."'),
    ("condition and effect of one object",
     CLAIM_2 + "Paying occurs if Claim is approved, otherwise Paying is skipped.\nPaying affects Claim.",
     "OPM-8-004",
     '"Paying occurs if Claim is approved, in which case Paying changes Claim from approved, otherwise'),
    ("condition on another state than the change starts from: the general hint",
     CLAIM_2 + "Paying occurs if Claim is approved, otherwise Paying is skipped.\n"
     "Paying changes Claim from assessed to paid.",
     "OPM-8-004",
     "Keep the strongest link"),
    ("use and creation of one object: the sentence that stays",
     "Clerk handles Creating.\nCreating requires Claim.\nCreating yields Claim.",
     "OPM-8-004",
     'here the result link: "Creating yields Claim." Leave "Claim" out of "Creating requires Claim."'),
    ("consumption and change of one object: the general hint",
     CLAIM_2 + "Paying consumes Claim.\nPaying changes Claim from approved to paid.",
     "OPM-8-004",
     "Keep the strongest link"),
    ("condition and change to alternative states",
     CLAIM_2 + "Deciding occurs if Claim is assessed, otherwise Deciding is skipped.\n"
     "Deciding changes Claim from assessed to exactly one of approved or rejected.",
     "OPM-8-004",
     "in which case Deciding changes Claim from assessed to approved or rejected, otherwise"),
    ("two changes to alternative states (12.4)",
     CLAIM_2 + "Deciding changes Claim from assessed to approved.\nDeciding changes Claim from assessed to rejected.",
     "OPM-8-004",
     '"Deciding changes Claim from assessed to exactly one of approved or rejected."'),
    ("two changes from alternative states (A.4.5.2.5)",
     CLAIM_2 + "Paying changes Claim from approved to paid.\nPaying changes Claim from rejected to paid.",
     "OPM-8-004",
     '"Paying changes Claim from approved or rejected to paid."'),
    ("condition on an object that the process creates (8.2.3)",
     "Clerk handles Creating.\nCreating occurs if Customer does not exist, otherwise Creating is skipped.\n"
     "Creating yields Customer.",
     "OPM-8-004",
     'keep "Creating yields Customer." and leave out the condition sentence'),
    ("multiplicity in the joined sentence",
     "Clerk handles Assembling.\nAssembling consumes 2 Wheels.\nAssembling consumes Frame.\nAssembling yields Bike.",
     "OPM-12-002",
     '"Assembling consumes 2 Wheels and Frame."'),
    ("OPCloud start before ISO alternatives",
     CLAIM_2 + "Deciding changes Claim from any other state to exactly one of approved or rejected.",
     "OPM-12-009",
     '"Deciding changes Claim to exactly one of approved or rejected."'),
    ('name with "of"',
     "Clerk handles Listing.\nListing affects List of New Notices.",
     "OPM-10-050",
     'name it without "of": "New Notices List"'),
    ('exhibition sentence with another owner after "of"',
     "Goods exhibits Weight.\nLorry exhibits Load of Goods.\nDriver handles Loading.\nLoading affects Lorry.",
     "OPM-10-050",
     '"Lorry exhibits Load." If "Load" belongs to "Goods", write "Goods exhibits Load." instead'),
]

# (co se čte, model, text v hlášení DIALECT, None = bez hlášení)
READ = [
    ("alternative final states", CLAIM + "Deciding changes Claim to exactly one of approved or rejected.", None),
    ("alternative final states without one of", CLAIM + "Deciding changes Claim from assessed to approved or rejected.",
     "Annex A"),
    ("alternative initial states", CLAIM + "Deciding changes Claim from approved or rejected to paid.", None),
    ("feature with its exhibitor",
     "Goods exhibits Amount of Goods and Weight.\nAmount of Goods can be small or large.\nPacker handles Weighing.\n"
     "Weighing affects Amount of Goods.",
     "Figure C.2"),
]


def main() -> int:
    results = Results()
    for name, text, code, part in HINTS:
        hints = [entry["hint"] or "" for entry in validate.check(text)["entries"] if entry["code"] == code]
        results.expect(f"hint: {name}", any(part in hint for hint in hints), hints)
    for name, text, dialect in READ:
        report = validate.check(text)
        messages = [entry["message"] for entry in report["entries"] if entry["code"] == "DIALECT"]
        reported = any(dialect in message for message in messages) if dialect else not messages
        results.expect(f"read: {name}", reported and not codes_of(report, "E"), (codes_of(report), messages))
    return results.finish()


if __name__ == "__main__":
    sys.exit(main())
