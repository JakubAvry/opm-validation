"""Kontrola modelu z příkazové řádky

python -m opmvalid <model.opl | složka> [--profile iso|opcloud] [--format text|json] [--humans "A, B"]
                   [--primary-essence physical|informatical] [--turtle model.ttl] [--domain sada.yaml ...] [--version]

Složka = všechny *.opl i v podsložkách, každý soubor má vlastní hlášení
Kód ukončení: 0 bez chyb, 1 chyby v modelu, 2 vstup nejde přečíst
"""

from __future__ import annotations
import argparse
import json
import sys
from pathlib import Path
from . import VERSION, parser, rdf, rule_sets, validate


def read_arguments(argv: list[str]) -> argparse.Namespace:
    arguments = argparse.ArgumentParser(prog="opmvalid")
    arguments.add_argument("model", help="an OPL file, or a folder of *.opl files")
    arguments.add_argument("--profile", choices=["iso", "opcloud"], default="iso")
    arguments.add_argument("--format", choices=["text", "json"], default="text")
    arguments.add_argument("--humans", default=None, help="comma-separated names of the objects that are humans")
    arguments.add_argument("--primary-essence", choices=["physical", "informatical"], default=None)
    arguments.add_argument("--turtle", default=None, help="write the model in RDF (Turtle)")
    arguments.add_argument("--domain", action="append", default=[], metavar="SET",
                           help="a domain rule set (YAML) whose rules are added to the norm; can be given more than "
                                "once")
    arguments.add_argument("--version", action="version", version=f"OPM validator {VERSION}")
    return arguments.parse_args(argv)


def fail(message: str) -> int:
    print(message, file=sys.stderr)
    return 2


def main(argv: list[str]) -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    options = read_arguments(argv)
    source = Path(options.model)
    files = sorted(source.rglob("*.opl")) if source.is_dir() else [source]
    if not files:
        return fail(f"no *.opl file in {options.model}")
    if source.is_dir() and options.turtle:
        return fail("--turtle needs one model, not a folder")
    texts = {}
    for file in files:
        try:
            texts[file] = file.read_text(encoding="utf-8")
        except OSError as error:
            return fail(f"cannot read {file}: {error}")
    try:
        sets = [rule_sets.load(path) for path in options.domain]
        rule_sets.combine(sets)
    except rule_sets.DomainError as error:
        return fail(f"cannot use the domain rule set: {error}")

    humans = None
    if options.humans is not None:
        humans = {name.strip() for name in options.humans.split(",")}
    reports = {}
    for file, text in texts.items():
        reports[file] = validate.check(text, options.profile, humans, options.primary_essence, sets)
    if options.turtle:
        graph = rdf.convert(parser.read(texts[source]), humans, options.primary_essence)
        graph.serialize(destination=options.turtle, format="turtle")
    if source.is_dir():
        print_folder(source, reports, options.format)
    elif options.format == "json":
        print_json(reports[source])
    else:
        print(validate.format_text(reports[source]))
    return 1 if any(report["errors"] for report in reports.values()) else 0


def print_folder(folder: Path, reports: dict, output: str) -> None:
    named = {file.relative_to(folder).as_posix(): report for file, report in reports.items()}
    if output == "json":
        print_json({"validator": VERSION, "files": [{"file": name, "report": report}
                                                    for name, report in named.items()]})
    else:
        print("\n".join(f"== {name}\n{validate.format_text(report)}" for name, report in named.items()))


def print_json(data: dict) -> None:
    print(json.dumps(data, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
