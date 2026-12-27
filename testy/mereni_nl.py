"""Měření vrstvy AI na sadě vět domena/nl_sada.yaml

Použití:
python testy/mereni_nl.py                       kontrola samotné sady (bez API, součást testy/vse.py)
python testy/mereni_nl.py --live --step spec|shape|tests [--effort low|medium|high] [--plan]
                                                placené dotazy, --plan = jen odhad ceny
python testy/mereni_nl.py --offline [--spec sol:low] [--shape sol:medium] [--tests sol:medium]
                                                vyhodnocení uložených odpovědí

Další volby:
--only NL-001,NL-002 | --first 5                jen některé věty
--max-usd 1                                     limit ceny
--no-stability                                  každá věta jen jednou
"""

from __future__ import annotations
import argparse
import sys
from mereni_dotazy import MAX_USD, Step, ask_step
from mereni_sada import check_set, load_set
from mereni_vysledky import evaluate


def main() -> int:
    arguments = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    arguments.add_argument("--live", action="store_true")
    arguments.add_argument("--offline", action="store_true")
    arguments.add_argument("--step", choices=["spec", "shape", "tests"])
    arguments.add_argument("--model", default="sol")
    arguments.add_argument("--effort", default="medium")
    arguments.add_argument("--plan", action="store_true")
    arguments.add_argument("--max-usd", type=float, default=MAX_USD)
    arguments.add_argument("--no-stability", action="store_true")
    arguments.add_argument("--spec", default="sol:medium")
    arguments.add_argument("--shape")
    arguments.add_argument("--tests")
    arguments.add_argument("--only")
    arguments.add_argument("--first", type=int)
    options = arguments.parse_args()
    if not options.live and not options.offline:
        return check_set()

    loaded = load_set()
    sentences = loaded.sentences[:options.first]
    if options.only:
        sentences = [sentence for sentence in sentences if sentence["id"] in options.only.split(",")]
    if options.live:
        if not options.step:
            arguments.error("--live needs --step")
        step = Step.read(options.step, f"{options.model}:{options.effort}")
        return ask_step(loaded, sentences, step, max_usd=options.max_usd, stability=not options.no_stability,
                        plan=options.plan)
    evaluate(loaded, sentences, Step.read("spec", options.spec),
             Step.read("shape", options.shape) if options.shape else None,
             Step.read("tests", options.tests) if options.tests else None)
    return 0


if __name__ == "__main__":
    sys.exit(main())
