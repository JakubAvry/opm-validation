"""Grammar test: every sentence of testy/vety_platne.txt is read as the expected kind and dialect.

Usage (in the repository root): python testy/test_gramatika.py
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from opmvalid import parser  # noqa: E402


# names with a word that ends in a word of the grammar ("in", "of", "and") are read whole, not split inside the word
# (the lexer also tries shortened names; the words of the grammar start at a word boundary)
WHOLE_NAMES = [
    ("Bulletin Publishing consumes Draft", ["Bulletin Publishing", "Draft"]),
    ("Admin Checking requires Login Form", ["Admin Checking", "Login Form"]),
    ("Proof Reading yields Brand Report", ["Proof Reading", "Brand Report"]),
    ("Island Mapping consumes Origin Data and Margin Note", ["Island Mapping", "Origin Data", "Margin Note"]),
    ("Cabin Cleaning affects Roof Panel", ["Cabin Cleaning", "Roof Panel"]),
    ("Temperature in Celsius of Room is 20", ["Temperature", "Room"]),
]


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    bad = 0
    total = 0
    for line in (ROOT / "testy" / "vety_platne.txt").read_text(encoding="utf-8").splitlines():
        if not line.strip() or line.startswith("#"):
            continue
        expected, expected_kind, _rules, text = line.split("\t", 3)
        total += 1
        s = parser.parse_sentence(text.strip().rstrip("."))
        got = "unreadable" if not s.ok else (sorted(s.dialect)[0] if s.dialect else "iso")
        kind = None
        if s.ok:
            node = s.tree.children[0]
            if node.data == "path_sentence":
                node = [c for c in node.children if hasattr(c, "data")][0]
            kind = node.data
        if got != expected or kind != expected_kind:
            bad += 1
            detail = kind if s.ok else f"col {s.error['column']} expected {s.error['expected'][:5]}"
            print(f"  {expected:8} {expected_kind:20} got {got:10} {detail}: {text}")
    for text, names in WHOLE_NAMES:
        total += 1
        s = parser.parse_sentence(text)
        got = [str(t) for t in s.tree.scan_values(lambda v: getattr(v, "type", "") == "NAME")] if s.ok else None
        if got != names:
            bad += 1
            print(f"  names {names} got {got}: {text}")
    print(f"vět {total}, v pořádku {total - bad}, chyb {bad}")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
