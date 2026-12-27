"""Doménové sady: načtení, šablony, hlášení, potlačení, příkazy a hlášení normy, které se sadou nesmí změnit

Použití:
python testy/test_domena.py [--reference]
--reference     norma se porovná na všech modelech OPCloudu
"""

from __future__ import annotations
import os
import re
import sys
import tempfile
from concurrent.futures import ProcessPoolExecutor
from functools import lru_cache
from pathlib import Path
import yaml
from rdflib import Graph
from rdflib.compare import isomorphic
from spolecne import REFERENCES, ROOT, TESTS, Results, command, invalid_models, unfilled
from pripady_sablon import TemplateCase, template_cases
from zkusebni_sady import BAD, GOOD, RULE, SHAPE, rule_set, sparql, variant, with_spec
from opmvalid import domena, rdf, rule_sets, validate

SAMPLE = ROOT / "domeny" / "knihovna.yaml"
VALID = (TESTS / "ukazka_platny.opl").read_text(encoding="utf-8")
LENDING = "Lending consumes Book.\nLending yields Loan Record.\n"
FAILING_TESTS = [RULE["tests"][0], {**RULE["tests"][1], "findings": 2}]     # druhý čeká špatný počet
WORKERS = min(8, os.cpu_count() or 4)
FOLDER = Path(tempfile.mkdtemp(prefix="opm_domena_"))

results = Results()
expect = results.expect


def write_set(case: str, data, name: str = "tst") -> Path:
    """Sada zapsaná do vlastní složky"""
    folder = FOLDER / re.sub(r"\W+", "_", case)[:60]
    folder.mkdir(parents=True, exist_ok=True)
    file = folder / f"{name}.yaml"
    text = data if isinstance(data, str) else yaml.safe_dump(data, sort_keys=False, allow_unicode=True)
    file.write_text(text, encoding="utf-8")
    return file


def load_set(case: str, data, name: str = "tst") -> domena.DomainSet:
    return domena.load(write_set(case, data, name))


def load_error(path) -> str:
    try:
        domena.load(path)
    except domena.DomainError as error:
        return str(error)
    return ""


def domain_entries(report: dict, code: str | None = None) -> list[dict]:
    """Hlášení doménových pravidel (jen jednoho s kódem code)"""
    return [entry for entry in report["entries"] if entry["domain"] and code in (None, entry["code"])]


def not_checked(report: dict, text: str) -> bool:
    """Hlásí se, že se něco nekontrolovalo?"""
    return any(entry["code"] == "NOT-CHECKED" and text in entry["message"] for entry in report["entries"])


def short(report: dict) -> list[tuple]:
    return [(entry["code"], entry["message"][:100]) for entry in report["entries"]]


# načtení

def check_loading() -> None:
    sample = domena.load(SAMPLE)
    rules = [(rule.id, rule.template) for rule in sample.rules]
    expect("example set loads (3 specs, 1 shape)",
           (sample.name, sample.prefix) == ("knihovna", "LIB") and rules == [
               ("LIB-001", "link count"), ("LIB-002", "exists"), ("LIB-003", "forbid"), ("LIB-004", None)], rules)
    expect("loading the unchanged file again gives the same object", domena.load(SAMPLE) is sample)
    shapes, rule_of = sample.shapes("iso")
    nodes = set(shapes.subjects(rdf.OPM.rule, None))
    expect("every shape node of the set maps to its rule",
           nodes <= set(rule_of) and set(rule_of.values()) == {rule.id for rule in sample.rules}, rule_of)
    expect("opm:profile added from the rule",
           {str(profile) for profile in shapes.objects(None, rdf.OPM.profile)} == {"both"})
    for name, data in GOOD:
        error = load_error(write_set(f"good {name}", data))
        expect(f"loads: {name}", not error, error)
    for name, data, wanted in BAD:
        error = load_error(write_set(f"bad {name}", data))
        expect(f"rejected: {name}", wanted in error, error or "loaded")
    expect("rejected: missing file", "cannot read the file" in load_error(FOLDER / "missing.yaml"))


def check_reload() -> None:
    text = SAMPLE.read_text(encoding="utf-8")
    file = write_set("reload", text, "knihovna")
    first = domena.load(file)
    file.write_text(text.replace("    severity: W\n", "    severity: I\n"), encoding="utf-8")
    os.utime(file, ns=(first.mtime, first.mtime + 1_000_000_000))
    again = domena.load(file)
    severities = {entry["severity"] for entry in domain_entries(validate.check(VALID, domain=[again]), "LIB-003")}
    expect("a changed file is read again", again is not first and severities == {"I"}, severities)


# šablony (testy/domena/sablony.txt)

def template_problems(case: TemplateCase) -> tuple[str | None, str, list[str]]:
    """(šablona, znění, chyby), běží v pracovním procesu"""
    data = rule_set({"id": "TST-001", "text": "A rule.", "spec": case.spec}, terms=case.terms)
    try:
        domain_set = load_set(f"template {case.line}", data)
    except domena.DomainError as error:
        return None, "", [str(error)]
    rule = domain_set.rules[0]
    problems = []
    if case.reading != rule.reading:
        problems.append(f"the reading should be {case.reading!r}")
    findings = [model.findings for model in case.models]
    if 0 not in findings or not any(findings):
        problems.append("needs a model with 0 reports and one with more")
    for model in case.models:
        report = validate.check(model.text, model.profile, model.humans, domain=[domain_set])
        got = len(domain_entries(report, "TST-001"))
        norm = [entry["code"] for entry in report["entries"]
                if not entry["domain"] and entry["severity"] in ("E", "W")]
        if got != model.findings or norm or unfilled(report):
            problems.append(f"model {model.lines[0]!r}: {got} reports (want {model.findings}), norm {norm}, "
                            f"unfilled {unfilled(report)}")
    return rule.template, rule.reading, problems


def check_templates(pool: ProcessPoolExecutor) -> None:
    cases = template_cases()
    templates = set()
    for case, (template, reading, problems) in zip(cases, pool.map(template_problems, cases)):
        templates.add(template)
        expect(f"template (sablony.txt:{case.line}) [{template}] {reading}", not problems, problems)
    expect("every template has cases",
           templates >= {"link count", "link only", "exists", "forbid", "property", "name", "states", "structure",
                         "order", "flow", "transition", "compare", "opd", "cycle"}, templates)


# hlášení

def check_report() -> None:
    sample = domena.load(SAMPLE)
    report = validate.check(VALID, domain=[sample])
    norm = validate.check(VALID)
    entries = domain_entries(report)
    got = [(entry["code"], entry["severity"], entry["line"]) for entry in entries]
    expect("example: reports of the set", got == [
        ("LIB-002", "E", None), ("LIB-003", "W", 5), ("LIB-001", "E", 11), ("LIB-003", "W", 12), ("LIB-003", "W", 14)],
           got)
    expect("example: reports name the set, no ISO clause",
           all(entry["domain"] == "knihovna" and entry["iso"] is None for entry in entries))
    expect("example: messages and hints filled", not unfilled(report), unfilled(report))
    expect("example: the report names the sets", (report["domains"], norm["domains"]) == (["knihovna"], []))
    expect("example: errors and warnings = norm and the set",
           (report["errors"], report["warnings"]) == (norm["errors"] + 2, norm["warnings"] + 3))
    expect("without a set no report has a domain", not domain_entries(norm))
    expect("domain None and [] are the same as no argument",
           validate.check(VALID, domain=None) == norm == validate.check(VALID, domain=[]))
    text = validate.format_text(report)
    expect("text report with the set",
           '[domain knihovna]  Fix: Add a sentence "Checking yields <Object>."' in text
           and text.rstrip().endswith("(profile iso, domain knihovna)"), text[-400:])
    text = validate.format_text(norm)
    expect("text report without a set", text.rstrip().endswith("(profile iso)") and "domain" not in text, text[-400:])


def check_choice_of_rules() -> None:
    """Vypnuté pravidlo, profil a víc sad najednou"""
    sample = domena.load(SAMPLE)
    text = SAMPLE.read_text(encoding="utf-8")
    off = load_set("off", text.replace("    severity: W\n", "    severity: W\n    enabled: false\n"), "knihovna")
    expect("a disabled rule is not reported", not domain_entries(validate.check(VALID, domain=[off]), "LIB-003"))
    opcloud = load_set("opcloud", text.replace("    severity: W\n", "    severity: W\n    profile: opcloud\n"),
                       "knihovna")
    counts = [len(domain_entries(validate.check(VALID, profile, domain=[opcloud]), "LIB-003"))
              for profile in ("iso", "opcloud")]
    expect("a rule of the OPCloud profile only", counts == [0, 3], counts)

    second = {**RULE, "id": "DRU-001", "shape": SHAPE.replace("TST-001", "DRU-001")}
    second_set = load_set("second", rule_set(second, domain="druha", prefix="DRU"), "druha")
    report = validate.check(VALID, domain=[sample, second_set])
    named = {(entry["code"].split("-")[0], entry["domain"]) for entry in domain_entries(report)}
    expect("two sets: reports of both, each with its set",
           named == {("LIB", "knihovna"), ("DRU", "druha")} and report["domains"] == ["knihovna", "druha"], named)
    third = {**RULE, "id": "LIB-009", "shape": SHAPE.replace("TST-001", "LIB-009")}
    same_prefix = load_set("same prefix", rule_set(third, domain="treti", prefix="LIB"), "treti")
    for name, sets, wanted in (("the same set twice", [sample, sample], "the set knihovna is used more than once"),
                               ("one prefix twice", [sample, same_prefix], "the prefix LIB is used more than once")):
        try:
            validate.check(VALID, domain=sets)
            error = "checked"
        except domena.DomainError as problem:
            error = str(problem)
        expect(f"rejected together: {name}", wanted in error, error)


# potlačení (co chybí může být v nečitelné větě nebo se z textu prostě nepozná)

def check_absence() -> None:
    sample = domena.load(SAMPLE)
    chance = "with chance 0,7.\n"
    returning = validate.check(f"{LENDING}Returning yields Receipt {chance}", domain=[sample])
    expect("a missing thing (LIB-002) reported",
           len(domain_entries(validate.check(LENDING, domain=[sample]), "LIB-002")) == 1)
    expect("a missing thing in an unreadable sentence: not checked",
           not domain_entries(returning, "LIB-002") and not_checked(returning, "LIB-002"), short(returning))
    no_result = "Lending consumes Book.\nLending affects Catalog System.\n"
    unreadable = validate.check(f"{no_result}Lending yields Loan Record {chance}", domain=[sample])
    expect("a missing link (LIB-001) reported",
           len(domain_entries(validate.check(no_result, domain=[sample]), "LIB-001")) == 1)
    expect("a missing link of a thing in an unreadable sentence: not checked",
           not domain_entries(unreadable, "LIB-001") and not_checked(unreadable, "LIB-001"), short(unreadable))

    unnamed = load_set("any", with_spec({"for": {"kind": "model"},
                                         "must": {"exists": {"kind": "object", "essence": "physical"}}}))
    unreadable = validate.check(f"{LENDING}Shelf can be full {chance}", domain=[unnamed])
    expect("a missing thing without a name: absence any", unnamed.rules[0].absence == "any", unnamed.rules[0].absence)
    expect("a missing thing without a name: reported, with any unreadable sentence not checked",
           len(domain_entries(validate.check(LENDING, domain=[unnamed]))) == 1 and not domain_entries(unreadable)
           and not_checked(unreadable, "TST-001"), short(unreadable))


def check_kinds() -> None:
    """Věci, u kterých se z textu nepozná druh, a věci použité jako objekt i proces"""
    structural = f"{LENDING}Library consists of Shelf.\n"
    of_process = load_set("process", with_spec({"for": {"kind": "process"}, "must": {"link": "result"}}))
    of_thing = load_set("thing", with_spec({"for": {"kind": "thing"}, "must": {"name_words_max": 3}}))

    def unknown_kind(text: str, domain_set) -> list[dict]:
        report = validate.check(text, domain=[domain_set])
        return [entry for entry in report["entries"] if "whose kind" in entry["message"]]

    found = unknown_kind(structural, of_process)
    expect("things without a kind: one entry for the rules about processes",
           len(found) == 1 and found[0]["severity"] == "I" and found[0]["domain"] == "tst"
           and "(TST-001)" in found[0]["message"]
           and found[0]["message"].endswith("is not known: Library, Shelf."), found)
    expect("things without a kind: no entry for rules about things, nor without such things",
           not unknown_kind(structural, of_thing) and not unknown_kind(LENDING, of_process))
    conflict = "Lending consumes Paper.\nLending yields Book.\nBook consumes Ink.\nBook affects Shelf.\n"
    report = validate.check(conflict, domain=[domena.load(SAMPLE)])
    about_book = [entry for entry in domain_entries(report, "LIB-001") if "Book" in entry["message"]]
    expect("an object used as a process: only OPM-7-009, not the rule of the set",
           any(entry["code"] == "OPM-7-009" for entry in report["entries"]) and not about_book, short(report))


def check_paragraphs() -> None:
    in_sd = load_set("in SD", with_spec({"for": {"kind": "process", "in": "SD"}, "must": {"link": "agent"}}))
    expect("a spec with in needs OPD paragraphs", in_sd.rules[0].needs_paragraphs)
    either = "Domain rules that need them were not checked either (TST-001)"
    report = validate.check(LENDING, domain=[in_sd])
    expect("a spec with in: not checked without OPD paragraphs",
           not domain_entries(report) and not_checked(report, either), short(report))

    in_sd1 = ("SD: Lending\nLending consumes Book.\nLending yields Loan Record.\nSD1: Lending in-zoomed\n"
              "SD is refined by in-zooming Lending in SD1.\nLending zooms into Checking, in that sequence.\n"
              "Checking consumes Book.\nChecking yields Loan Record.\n")
    shown = load_set("shown", variant(
        needs_paragraphs=True,
        shape='dom:TST-001 a sh:NodeShape ; opm:rule "TST-001" ;\n    sh:targetClass opm:Process ;\n'
              '    sh:property [ sh:path ( opm:shownIn opm:label ) ; sh:hasValue "SD" ] .\n',
        message='Process "{process}" is not shown in SD.',
        tests=[{"ok": f"SD: Lending\n{LENDING}"}, {"fail": in_sd1, "findings": 1}]))
    messages = sorted(entry["message"] for entry in domain_entries(validate.check(VALID, domain=[shown])))
    expect("a shape that needs paragraphs: reported with them",
           messages == [f'Process "{name}" is not shown in SD.' for name in ("Checking", "Recording")], messages)
    flat = [line for line in VALID.splitlines() if not re.match(r"SD\d*:|OPL spec|SD is refined", line)]
    report = validate.check("\n".join(flat), domain=[shown])
    expect("a shape that needs paragraphs: not checked without them",
           not domain_entries(report) and not_checked(report, either), short(report))


def check_zoom() -> None:
    """Pravidla o podprocesech a jejich pořadí potřebují větu s rozkladem"""
    recording_first = {"before": {"name": "Checking"}}
    of_lending = load_set("zoom", with_spec({
        "for": {"kind": "process", "name": "Recording", "subprocess_of": "Lending"}, "must": recording_first}))
    order = with_spec({"for": {"kind": "process", "name": "Recording"}, "must": recording_first})
    any_order = load_set("order", order)
    text = ("Checking consumes Book.\nChecking yields Approval.\nRecording consumes Approval.\n"
            "Recording yields Loan Record.\n")
    zoom = " zooms into Checking and Recording, in that sequence.\n"
    report = validate.check(f"Lending{zoom}{text}", domain=[of_lending])
    expect("subprocess_of: reported with the in-zoom", len(domain_entries(report, "TST-001")) == 1, short(report))
    for name, model in (("without an in-zoom", text), ("with another in-zoom", f"Reviewing{zoom}{text}")):
        report = validate.check(model, domain=[of_lending])
        expect(f"subprocess_of: not checked {name}",
               not domain_entries(report, "TST-001") and not_checked(report, "TST-001"), short(report))
    report = validate.check(text, domain=[any_order])
    expect("an order rule: not checked without any in-zoom",
           not domain_entries(report, "TST-001") and not_checked(report, "any process"), short(report))

    # effect před pozdějším vytvořením objektu hlásí norma
    flow = load_set("flow", with_spec({"for": {"kind": "process"}, "must": {"no_use_before_yield": True}}))
    report = validate.check("Assembling zooms into Painting and Mixing, in that sequence.\nMixing consumes Pigment.\n"
                            "Mixing yields Primer.\nPainting affects Primer.\nPainting consumes Part.\n"
                            "Painting yields Painted Part.\n", domain=[flow])
    expect("no_use_before_yield: an effect is reported by the norm only (OPM-14-088)",
           not domain_entries(report, "TST-001")
           and any(entry["code"] == "OPM-14-088" for entry in report["entries"]), short(report))


def check_humans() -> None:
    """Pravidlo s opm:isHuman potřebuje seznam lidí"""
    text = f"Librarian handles Lending.\n{LENDING}"
    tests = [{"ok": text, "humans": ["Librarian"]}, {"fail": text, "humans": [], "findings": 1}]
    core = ('dom:TST-001 a sh:NodeShape ; opm:rule "TST-001" ;\n    sh:targetSubjectsOf opm:agentOf ;\n'
            '    sh:property [ sh:path opm:isHuman ; sh:hasValue true ] .\n')
    query = sparql("SELECT $this WHERE { ?o opm:agentOf $this ; opm:isHuman false }")
    for name, shape in (("Core", core), ("SPARQL", query)):
        humans = load_set(f"humans {name}",
                          variant(shape=shape, message='Agent "{thing}" is not a human.', tests=tests))
        expect(f"humans ({name}): the rule is known to need them", humans.rules[0].needs_humans)
        counts = [len(domain_entries(validate.check(text, humans=people, domain=[humans])))
                  for people in ({"Librarian"}, set())]
        expect(f"humans ({name}): the agent a human, and not", counts == [0, 1], counts)
        report = validate.check(text, domain=[humans])
        expect(f"humans ({name}): not checked without the list",
               not domain_entries(report)
               and not_checked(report, "Domain rules that need it were not checked either (TST-001)"), short(report))
    expect("humans: another rule does not need them", not load_set("plain", rule_set(RULE)).rules[0].needs_humans)


# testy pravidel a svědek (příkaz check)

def check_rule_tests() -> None:
    for file in sorted((ROOT / "domeny").glob("*.yaml")):
        result = domena.check(file)
        expect(f"check passes on the set {file.name} (with a witness)", result["ok"] and result["witness"],
               domena.format_check(result))
    yields = {"id": "TST-001", "text": "Every process yields.",
              "spec": {"for": {"kind": "process"}, "must": {"link": "result", "min": 1}}}
    none = {"id": "TST-002", "text": "No process yields.",
            "spec": {"for": {"kind": "process"}, "must": {"link": "result", "max": 0}}}
    # (co se zkouší, sada, projde, text ve výsledku)
    cases = [
        ("a set that cannot be loaded (Core)", variant(shape=SHAPE.replace("opm:yieldedBy", "opm:yieldBy")), False,
         "the set cannot be loaded"),
        ("a set that cannot be loaded (SPARQL)",
         variant(shape=sparql("SELECT $this WHERE { VALUES ?v { 1 } $this opm:name ?n }")), False,
         "VALUES is not allowed"),
        ("wrong number of reports", variant(tests=FAILING_TESTS), False, "1 reports of TST-001, want 2"),
        ("a model not valid by the norm",
         variant(tests=[{"ok": "Lending yields Loan Record.\n"}, RULE["tests"][1]]), False,
         "the model is not valid by the norm (E OPM-8-008 line 1)"),
        ("a disabled rule is tested too", variant(enabled=False, tests=FAILING_TESTS), False, "(disabled)"),
        ("no witness: passes with a warning", rule_set(RULE), True, "W   witness    none"),
        ("rules against each other: the witness fails", rule_set(yields, none, witness=LENDING), False,
         "FAILED (witness)"),
        ("the failing witness names the rule", rule_set(yields, none, witness=LENDING), False, "TST-002"),
        ("the witness is checked against enabled rules only",
         rule_set({**none, "enabled": False}, witness=LENDING), True, "ok  witness"),
    ]
    for name, data, passes, wanted in cases:
        result = domena.check(write_set(f"check {name}", data))
        text = domena.format_check(result)
        expect(f"check: {name}", result["ok"] == passes and wanted in text, text)
    both = rule_set({**yields, "profile": "opcloud"}, {**yields, "id": "TST-002"}, witness=LENDING)
    profiles = domena.check(write_set("check profiles", both))["witness"]["profiles"]
    expect("check: the witness runs in every profile of the rules", profiles == ["iso", "opcloud"], profiles)


# příkazy

def check_domain_commands() -> None:
    """python -m opmvalid.domena"""
    sample = domena.load(SAMPLE)
    for profile in ("iso", "opcloud"):
        exported = Graph().parse(data=domena.export_text([sample], profile), format="turtle")
        expect(f"export ({profile}): the shapes the validator runs",
               isomorphic(exported, validate.shapes_for(profile, [sample])[0]))

    def run(*args) -> tuple:
        return command(*map(str, args), module="opmvalid.domena")

    failing = write_set("command", variant(tests=FAILING_TESTS))
    second = write_set("command second", rule_set(domain="druha", prefix="DRU"), "druha")
    turtle = FOLDER / "export.ttl"
    # (příkaz, argumenty, kód ukončení, co musí být ve výstupu)
    cases = [
        ("check", ("check", SAMPLE), 0, ["check knihovna.yaml: passed"]),
        ("check of a failing set", ("check", failing), 1, ["FAILED"]),
        ("list", ("list", SAMPLE), 0, ["LIB-001", "LIB-004", "No instrument link is allowed."]),
        ("show", ("show", SAMPLE, "LIB-001"), 0,
         ["reading:   Every process yields", "spec:", "sh:inversePath opm:yieldedBy", "ok  test 2 (fail)"]),
        ("show of an unknown rule", ("show", SAMPLE, "LIB-099"), 2, ["no rule LIB-099"]),
        ("export of two sets", ("export", SAMPLE, second, "--profile", "opcloud", "-o", turtle), 0, ["written"]),
        ("no arguments", (), 2, ["python -m opmvalid.domena"]),
        ("an unknown command", ("validate", SAMPLE), 2, ["python -m opmvalid.domena"]),
        ("a wrong profile", ("export", SAMPLE, "--profile", "xyz"), 2, ["python -m opmvalid.domena"]),
        ("--help", ("--help",), 0, ["check"]),
    ]
    for name, args, wanted_code, wanted in cases:
        code, out, err = run(*args)
        expect(f"command {name}: exit {wanted_code}",
               code == wanted_code and all(text in out + err for text in wanted), (code, out[-300:], err[-300:]))
    text = turtle.read_text(encoding="utf-8")
    expect("export of two sets: both namespaces, readable Turtle",
           "@prefix dom_knihovna:" in text and len(Graph().parse(data=text, format="turtle")) > 0)


def check_command_line() -> None:
    """python -m opmvalid --domain"""
    model = str(TESTS / "ukazka_platny.opl")
    code, out, err = command(model, "--domain", str(SAMPLE))
    expect("--domain: exit 1 for the errors of the set",
           code == 1 and out.rstrip().endswith("(profile iso, domain knihovna)"), (code, out[-300:], err))
    _, out, _ = command(model, "--domain", str(SAMPLE), "--format", "json")
    expect("--domain with JSON = validate.check",
           yaml.safe_load(out) == validate.check(VALID, domain=[domena.load(SAMPLE)]), out[:300])
    broken = write_set("command broken", variant(shape=SHAPE.replace("opm:yieldedBy", "opm:yieldBy")))
    code, _, err = command(model, "--domain", str(broken))
    expect("--domain with a broken set: exit 2 and the reason",
           code == 2 and "TST-001" in err and "opm:yieldBy" in err and "Traceback" not in err, (code, err))
    code, _, err = command(model, "--domain", str(SAMPLE), "--domain", str(SAMPLE))
    expect("--domain with the same set twice: exit 2", code == 2 and "more than once" in err, (code, err))


# norma se sadou a bez ní

@lru_cache(maxsize=1)
def sample_codes() -> set[str]:
    return set(rule_sets.records([domena.load(SAMPLE)]))


def norm_entries(report: dict) -> list[dict]:
    """Hlášení normy, z hlášení NOT-CHECKED bez kódů doménových pravidel"""
    def only_norm(match: re.Match) -> str:
        return f"({', '.join(code for code in match.group(1).split(', ') if code not in sample_codes())})"

    entries = []
    for entry in report["entries"]:
        if entry["domain"]:
            continue
        if entry["code"] == "NOT-CHECKED":
            message = re.sub(r"\(([^()]*)\)", only_norm, entry["message"])
            message = re.sub(r" Domain rules that need (them|it) were not checked either \(\)\.", "", message)
            if "()" in message:     # týkalo se jen doménových pravidel
                continue
            entry = {**entry, "message": message}
        entries.append(entry)
    return entries


def norm_unchanged(model: tuple) -> bool:
    """Běží v pracovním procesu"""
    _, text, profile, humans = model
    norm = validate.check(text, profile, humans)
    both = validate.check(text, profile, humans, domain=[domena.load(SAMPLE)])
    severities = [entry["severity"] for entry in domain_entries(both)]
    return (norm_entries(both) == norm["entries"]
            and (both["sentences"], both["unreadable"]) == (norm["sentences"], norm["unreadable"])
            and both["errors"] - norm["errors"] == severities.count("E")
            and both["warnings"] - norm["warnings"] == severities.count("W")
            and not unfilled(both))


def check_norm_unchanged(pool: ProcessPoolExecutor) -> None:
    models = [(name, (TESTS / name).read_text(encoding="utf-8"), "iso", None)
              for name in ("ukazka_platny.opl", "ukazka_chybny.opl")]
    for number, case in enumerate(invalid_models()[0], start=1):
        models.append((f"invalid case {number}", case.text, case.profile, case.humans))
    references = sorted(REFERENCES, key=lambda file: file.stat().st_size)
    if "--reference" not in sys.argv:
        references = references[:2]
    models += [(file.stem, file.read_text(encoding="utf-8"), "opcloud", None) for file in references]
    changed = [model[0] for model, same in zip(models, pool.map(norm_unchanged, models)) if not same]
    expect(f"norm unchanged with the set on {len(models)} models ({len(references)} references)", not changed, changed)


def main() -> int:
    check_loading()
    check_reload()
    with ProcessPoolExecutor(WORKERS) as pool:
        check_templates(pool)
        check_norm_unchanged(pool)
    check_report()
    check_choice_of_rules()
    check_absence()
    check_kinds()
    check_paragraphs()
    check_zoom()
    check_humans()
    check_rule_tests()
    check_domain_commands()
    check_command_line()
    return results.finish()


if __name__ == "__main__":
    sys.exit(main())
