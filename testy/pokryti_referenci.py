"""Kolik vět z modelů OPCloudu (testy/reference) gramatika přečte

Použití:
python testy/pokryti_referenci.py [--chyby]         --chyby = vypíše nečitelné věty
"""

from __future__ import annotations
import sys
import time
from collections import Counter
from spolecne import REFERENCES
from opmvalid import parser


def main() -> int:
    kinds = Counter()
    dialects = Counter()
    unreadable = []
    total = 0
    start = time.perf_counter()
    for file in REFERENCES:
        for sentence in parser.read(file.read_text(encoding="utf-8")).sentences:
            total += 1
            if sentence.ok:
                kinds[str(sentence.tree.children[0].data)] += 1
                dialects.update(sentence.dialect)
            else:
                unreadable.append(f"{file.name}:{sentence.line} col {sentence.error['column']}: {sentence.text[:100]}")
    seconds = time.perf_counter() - start
    print(f"kinds: {', '.join(f'{kind} {count}' for kind, count in kinds.most_common())}")
    print(f"dialect: {', '.join(f'{dialect} {count}' for dialect, count in dialects.most_common())}")
    if "--chyby" in sys.argv:
        for line in unreadable:
            print(f"  {line}")
    print(f"sentences {total}, read {total - len(unreadable)}, unreadable {len(unreadable)}, {seconds:.1f} s "
          f"({1000 * seconds / total:.0f} ms per sentence)")
    return 1 if unreadable else 0


if __name__ == "__main__":
    sys.exit(main())
