"""Text normy ISO 19450:2024 z PDF po stranách: iso/s001.txt, s002.txt... (pro pokryti.py a pravidlo.py)

- strany před obsahem se vynechají, s001 = první strana obsahu, článek 1 je na s007
- potřebuje knihovnu pypdf (pip install pypdf)

Použití:
python katalog/iso_text.py <norma.pdf> [--cil iso]
"""

from __future__ import annotations
import argparse
import logging
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CONTENTS = re.compile(r"^\s*Contents\s+(?:Page\s*)?$", re.M)
# pypdf slepí číslo článku s nadpisem ("1Scope", "AnnexA") a mezery píše jako tabulátory
FIXES = [
    (re.compile(r"\t+"), " "),
    (re.compile(r"^(\s*\d+(?:\.\d+)*)(?=[A-Z][a-z])", re.M), r"\1 "),
    (re.compile(r"^(\s*Annex)(?=[A-D]\b)", re.M), r"\1 "),
]


def page_text(page) -> str:
    text = page.extract_text(extraction_mode="layout")
    for pattern, replacement in FIXES:
        text = pattern.sub(replacement, text)
    return text


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    arguments = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    arguments.add_argument("pdf", type=Path)
    arguments.add_argument("--cil", type=Path, default=ROOT / "iso", help="output folder (default iso)")
    options = arguments.parse_args()
    try:
        import pypdf
    except ImportError:
        print("pypdf is missing: pip install pypdf")
        return 2
    logging.getLogger("pypdf").setLevel(logging.ERROR)      # upozornění u otočených tabulek
    pages = [page_text(page) for page in pypdf.PdfReader(options.pdf).pages]
    start = next((i for i, text in enumerate(pages) if CONTENTS.search(text)), None)
    if start is None:
        print("The PDF has no page with Contents: is it ISO 19450:2024?")
        return 1
    options.cil.mkdir(parents=True, exist_ok=True)
    for old in options.cil.glob("s*.txt"):
        old.unlink()
    for number, text in enumerate(pages[start:], start=1):
        (options.cil / f"s{number:03}.txt").write_text(text, encoding="utf-8")
    skipped = f", PDF pages 1-{start} before Contents skipped" if start else ""
    print(f"written {len(pages) - start} pages into {options.cil}{skipped}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
