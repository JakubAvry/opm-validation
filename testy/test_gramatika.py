"""Gramatika: každá věta z vety_platne.txt se přečte jako očekávaný druh a dialekt

Použití:
python testy/test_gramatika.py
"""

from __future__ import annotations
import sys
from spolecne import valid_sentences
from opmvalid import parser

# jména, která končí nebo začínají jako slovo gramatiky (in, of, and), se nesmí rozdělit
WHOLE_NAMES = [
    ("Bulletin Publishing consumes Draft", ["Bulletin Publishing", "Draft"]),
    ("Admin Checking requires Login Form", ["Admin Checking", "Login Form"]),
    ("Proof Reading yields Brand Report", ["Proof Reading", "Brand Report"]),
    ("Island Mapping consumes Origin Data and Margin Note", ["Island Mapping", "Origin Data", "Margin Note"]),
    ("Cabin Cleaning affects Roof Panel", ["Cabin Cleaning", "Roof Panel"]),
    ("Temperature in Celsius of Room is 20", ["Temperature", "Room"]),
]

# řádek textu -> počet vět, všechny čitelné
LINES = [
    ("1. Driver handles Driving. Driving affects Car.", 2),
    ("Řidič handles Driving. Čištění affects Car.", 2),
    ("Driver\u00a0handles Driving. Driving\u202faffects Car.", 2),      # pevné mezery
]


def names_in(sentence: parser.Sentence) -> list[str]:
    if not sentence.ok:
        return []
    return [str(token) for token in sentence.tree.scan_values(lambda token: token.type == "NAME")]


def main() -> int:
    bad = 0
    sentences = valid_sentences()
    for expected in sentences:
        sentence = parser.parse_sentence(expected.text.rstrip("."))
        if sentence.ok:
            dialect = min(sentence.dialect, default="iso")
            kind = parser.root(sentence.tree).data
        else:
            dialect = "unreadable"
            kind = f"col {sentence.error['column']} expected {sentence.error['expected'][:5]}"
        if (dialect, kind) != (expected.dialect, expected.kind):
            bad += 1
            print(f"BAD {expected.dialect:8} {expected.kind:20} got {dialect:10} {kind}: {expected.text}")
    for text, names in WHOLE_NAMES:
        got = names_in(parser.parse_sentence(text))
        if got != names:
            bad += 1
            print(f"BAD names {names} got {got}: {text}")
    for text, number in LINES:
        read = parser.read(text).sentences
        if len(read) != number or not all(sentence.ok for sentence in read):
            bad += 1
            print(f"BAD line, {number} readable sentences expected: {[sentence.text for sentence in read]}")
    total = len(sentences) + len(WHOLE_NAMES) + len(LINES)
    print(f"sentences {total}, ok {total - bad}, bad {bad}")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
