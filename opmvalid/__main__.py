"""Command line: python -m opmvalid <model.opl | folder> [--profile iso|opcloud] [--format text|json]
[--humans "A, B"] [--primary-essence physical|informatical] [--turtle model.ttl] [--domain set.yaml ...] [--version]

A folder: every *.opl in it and below it, one report per file. Exit code: 0 no errors, 1 errors, 2 unreadable input.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from . import VERSION, domena, parser, rdf, validate


def main(argv: list[str]) -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(prog="opmvalid")
    ap.add_argument("model", help="an OPL file, or a folder of *.opl files")
    ap.add_argument("--profile", choices=["iso", "opcloud"], default="iso")
    ap.add_argument("--format", choices=["text", "json"], default="text")
    ap.add_argument("--humans", default=None, help="comma-separated names of the objects that are humans")
    ap.add_argument("--primary-essence", choices=["physical", "informatical"], default=None)
    ap.add_argument("--turtle", default=None, help="write the model in RDF (Turtle)")
    ap.add_argument("--domain", action="append", default=[], metavar="SET",
                    help="a domain rule set (YAML) whose rules are added to the norm; can be given more than once")
    ap.add_argument("--version", action="version", version=f"OPM validator {VERSION}")
    a = ap.parse_args(argv)
    source = Path(a.model)
    files = sorted(source.rglob("*.opl")) if source.is_dir() else [source]
    if source.is_dir() and not files:
        print(f"no *.opl file in {a.model}", file=sys.stderr)
        return 2
    if source.is_dir() and a.turtle:
        print("--turtle needs one model, not a folder", file=sys.stderr)
        return 2
    texts = {}
    for f in files:
        try:
            texts[f] = f.read_text(encoding="utf-8")
        except OSError as e:
            print(f"cannot read {f}: {e}", file=sys.stderr)
            return 2
    try:
        sets = [domena.load(p) for p in a.domain]
        domena.combine(sets)
    except domena.DomainError as e:
        print(f"cannot use the domain rule set: {e}", file=sys.stderr)
        return 2
    humans = {h.strip() for h in a.humans.split(",")} if a.humans is not None else None
    reports = {f: validate.check(text, a.profile, humans, a.primary_essence, sets) for f, text in texts.items()}
    if a.turtle:
        rdf.convert(parser.read(texts[source]), humans, a.primary_essence).serialize(destination=a.turtle,
                                                                                   format="turtle")
    if not source.is_dir():
        report = reports[source]
        print(json.dumps(report, ensure_ascii=False, indent=2) if a.format == "json" else validate.format_text(report))
    elif a.format == "json":
        print(json.dumps({"validator": VERSION, "files": [{"file": f.relative_to(source).as_posix(), "report": r}
                                                          for f, r in reports.items()]}, ensure_ascii=False, indent=2))
    else:
        print("\n".join(f"== {f.relative_to(source).as_posix()}\n{validate.format_text(r)}" for f, r in reports.items()))
    return 1 if any(r["errors"] for r in reports.values()) else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
