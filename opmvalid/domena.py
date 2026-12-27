"""Sady doménových pravidel z příkazové řádky (python -m opmvalid.domena --help)

- načtení sady: rule_sets.py, testy pravidel: rule_tests.py
- pravidlo z věty: proposals.py, úpravy souboru sady: rule_file.py

V kódu: validate.check(text, domain=[domena.load("domeny/knihovna.yaml")])
"""

from __future__ import annotations
import sys
from pathlib import Path
from rdflib import Graph, Namespace
from . import config, domena_ai, validate
from .proposals import as_yaml, indent, proposal_text, propose_rule, result_line, write_candidate
from .rule_sets import PROFILES, SEVERITIES, DomainError, DomainSet, Rule, combine, load
from .rule_tests import check, format_check, run_tests
from .shape_check import OPMS, SH, namespace

USAGE = """Domain rule sets.

python -m opmvalid.domena check <set.yaml> [...]     load the set, run the tests of every rule and the witness
python -m opmvalid.domena list <set.yaml>            the rules: code, on/off, severity, profile, template, reading
python -m opmvalid.domena show <set.yaml> <code>     one rule: sentence, reading, spec, shape, texts, tests run
python -m opmvalid.domena export <set.yaml> [...] [--profile iso|opcloud] [-o shapes.ttl]
                                                     the shapes of the norm and the sets as one Turtle file
python -m opmvalid.domena add <set.yaml> "<sentence>" [--write [N]] [--no-tests] [--severity E|W|I] [--fresh]
                                                     [--shape]
                                                     the AI proposes the rule (spec, reading, shape) and tests;
                                                     --write adds candidate N (default 1) to the set when its
                                                     tests pass; --fresh asks again instead of the kept answer;
                                                     --shape: for a sentence outside the templates, a SHACL
                                                     shape written by the AI (a stronger model)

Exit code: 0 = passed / done, 1 = check failed, 2 = wrong arguments or a set that cannot be loaded."""


# výpisy

def format_list(domain_set: DomainSet) -> str:
    lines = [f"{domain_set.name}: {domain_set.title} ({len(domain_set.rules)} rules, prefix {domain_set.prefix})"]
    for rule in domain_set.rules:
        lines.append(f"  {rule.id:<10} {'on ' if rule.enabled else 'off'} {rule.severity} {rule.profile:<7} "
                     f"{rule.template or 'shape':<11} {rule.reading or rule.text}")
    return "\n".join(lines)


def format_show(domain_set: DomainSet, rule_id: str) -> str:
    """Jedno pravidlo celé i s výsledky testů"""
    rules = {rule.id: rule for rule in domain_set.rules}
    if rule_id not in rules:
        raise DomainError(f"{domain_set.path.name}: no rule {rule_id} (rules: {', '.join(rules)})")
    rule = rules[rule_id]
    lines = [f"{rule.id} (set {domain_set.name}, {domain_set.path.name})", f"  text:      {rule.text}"]
    if rule.reading:
        lines.append(f"  reading:   {rule.reading}")
    lines += [
        f"  written:   {f'template {rule.template}' if rule.template else 'SHACL shape'}; severity "
        f"{rule.severity}, profile {rule.profile}, {'enabled' if rule.enabled else 'disabled'}",
        f"  not reported: {'; '.join(not_reported(rule)) or '-'}",
        f"  message:   {rule.message}",
        f"  hint:      {rule.hint or '-'}",
    ]
    if rule.spec is not None:
        lines += ["  spec:", indent(as_yaml(rule.spec))]
    lines += ["  shape:", indent(rule.shape.strip())]
    results = run_tests(domain_set, rule)
    lines.append(f"  tests ({len(results)}):" if results else "  tests: none")
    for number, (test, result) in enumerate(zip(rule.tests, results), start=1):
        line = f"    {result_line(number, result)}, {result['seconds']:.1f} s"
        lines.append("; ".join([line, *result["problems"]]))
        lines.append(indent(test[result["kind"]].strip(), "        "))
    return "\n".join(lines)


def not_reported(rule: Rule) -> list[str]:
    """Kdy se pravidlo nehlásí"""
    cases = []
    if rule.absence is True:
        cases.append("when an unreadable sentence names the reported thing")
    elif rule.absence == "any":
        cases.append("when any sentence is unreadable")
    elif rule.absence:
        cases.append(f"when an unreadable sentence names {', '.join(rule.absence)}")
    if rule.needs_paragraphs:
        cases.append("without OPD paragraphs")
    if rule.needs_zoom is True:
        cases.append("without an in-zoom")
    elif rule.needs_zoom:
        cases.append(f"without the in-zoom of {', '.join(rule.needs_zoom)}")
    if rule.needs_humans:
        cases.append("without a list of humans (the shape uses opm:isHuman)")
    return cases


def export_text(sets: list[DomainSet], profile: str) -> str:
    """Tvary normy a sad v jednom Turtle, použitelné v jakémkoli programu na SHACL"""
    combine(sets)
    graph = validate.shapes_for(profile, sets)[0] + Graph()
    for prefix, address in (("sh", str(SH)), ("opm", config.OPM_NS), ("opms", OPMS),
                            ("xsd", "http://www.w3.org/2001/XMLSchema#")):
        graph.bind(prefix, Namespace(address))
    for domain_set in sets:
        prefix = "dom" if len(sets) == 1 else f"dom_{domain_set.name}"
        graph.bind(prefix, Namespace(namespace(domain_set.name)))
    names = ", ".join(f"{domain_set.name} ({domain_set.path.name})" for domain_set in sets)
    head = (f"# SHACL shapes of ISO 19450 (opmvalid/tvary.ttl, profile {profile}) and of the domain rule sets: "
            f"{names}.\n"
            "# Exported by python -m opmvalid.domena export; one file for any SHACL engine (data: the RDF of a model "
            "with opmvalid/ontologie.ttl).\n\n")
    return head + graph.serialize(format="turtle")


# příkazy (vrací kód ukončení, None = špatné argumenty)

def check_command(args: list[str]) -> int:
    results = [check(path) for path in args]
    print("\n\n".join(format_check(result) for result in results))
    return 0 if all(result["ok"] for result in results) else 1


def list_command(args: list[str]) -> int:
    print(format_list(load(args[0])))
    return 0


def show_command(args: list[str]) -> int | None:
    if len(args) != 2:
        return None
    print(format_show(load(args[0]), args[1]))
    return 0


def export_command(args: list[str]) -> int | None:
    options, files = read_options(args, with_value=("--profile", "-o"))
    profile = options.get("--profile", "iso")
    if profile not in PROFILES[1:] or not files:
        return None
    text = export_text([load(file) for file in files], profile)
    if "-o" in options:
        Path(options["-o"]).write_text(text, encoding="utf-8", newline="\n")
        print(f"written {options['-o']}")
    else:
        print(text)
    return 0


def add_command(args: list[str]) -> int | None:
    options, rest = read_options(args, with_value=("--severity",), flags=("--no-tests", "--fresh", "--shape"),
                                 with_number=("--write",))
    severity = options.get("--severity", "E")
    if len(rest) != 2 or severity not in SEVERITIES:
        return None
    path, sentence = rest
    try:
        proposal = propose_rule(path, sentence, severity, no_tests="--no-tests" in options,
                                fresh="--fresh" in options, shape="--shape" in options)
    except domena_ai.AIError as error:
        print(f"the AI could not be asked: {error}", file=sys.stderr)
        return 2
    print(proposal_text(proposal))
    status = proposal["status"]
    if status == "outside" and not proposal["shape_asked"]:
        return 0
    if status == "unsupported" or not any(candidate["usable"] for candidate in proposal["candidates"]):
        reason = " The AI found the rule not checkable over OPL text." if status == "unsupported" else ""
        print(f"No rule to add.{reason}")
        return 1
    if "--write" not in options:
        which = " N (the sentence is ambiguous)" if status == "ambiguous" else ""
        print(f"Nothing written; add the rule with --write{which}.")
        return 0
    number = options["--write"]
    code, message = write_candidate(proposal, 1 if number is None else number, numbered=number is not None)
    print(message, file=sys.stderr if code else sys.stdout)
    return code


def read_options(args: list[str], with_value=(), flags=(), with_number=()) -> tuple[dict, list[str]]:
    """(volby, ostatní argumenty), číslo za volbou z with_number je nepovinné"""
    options = {}
    rest = []
    waiting = list(args)
    while waiting:
        arg = waiting.pop(0)
        if arg in with_value and waiting:
            options[arg] = waiting.pop(0)
        elif arg in with_number:
            options[arg] = int(waiting.pop(0)) if waiting and waiting[0].isdigit() else None
        elif arg in flags:
            options[arg] = True
        else:
            rest.append(arg)
    return options, rest


COMMANDS = {"check": check_command, "list": list_command, "show": show_command, "export": export_command,
            "add": add_command}


def main(argv: list[str]) -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    if argv and argv[0] in ("-h", "--help"):
        print(USAGE)
        return 0
    code = None
    if len(argv) > 1 and argv[0] in COMMANDS:
        try:
            code = COMMANDS[argv[0]](argv[1:])
        except DomainError as error:
            print(error, file=sys.stderr)
            return 2
    if code is None:
        print(USAGE, file=sys.stderr)
        return 2
    return code


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
