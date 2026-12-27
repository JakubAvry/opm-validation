"""Model z nové domény (půjčování knih): platný model, jedna chyba po druhé a příkazová řádka

Použití:
python testy/test_nova_domena.py
"""

from __future__ import annotations
import json
import sys
import tempfile
from pathlib import Path
from rdflib import Graph
from spolecne import Results, codes_of, command
from opmvalid import VERSION, validate

BASE = """OPL specification of Book Lending
SD: Book Lending
Book can be available or lent.
Librarian handles Lending.
Lending requires Catalog System.
Lending changes Book from available to lent.
Lending yields Loan Record.
SD1: Lending in-zoomed
SD is refined by in-zooming Lending in SD1.
Lending zooms into Checking and Recording, in that sequence.
Librarian handles Checking.
Checking requires Catalog System.
Checking changes Book from available to lent.
Recording requires Catalog System.
Recording yields Loan Record."""

HUMANS = {"Librarian"}


def replace(old: str, new: str) -> str:
    assert BASE.count(old) == 1, old
    return BASE.replace(old, new)


def add_after(line: str, extra: str) -> str:
    return replace(line, f"{line}\n{extra}")


# (co je v modelu, model, očekávané chyby a varování, lidé, profil)
CASES = [
    ("valid model", BASE, set(), HUMANS, "iso"),
    ("valid model, OPCloud profile", BASE, set(), HUMANS, "opcloud"),
    ("undeclared state", replace("available or lent.", "available or reserved."), {"OPM-9-036"}, HUMANS, "iso"),
    ("agent not human", BASE, {"OPM-9-028"}, {"Clerk"}, "iso"),
    ("instrument is human", BASE, {"OPM-9-032"}, {"Librarian", "Catalog System"}, "iso"),
    # dvě věty "Recording yields" jsou v profilu OPCloud chyba i samy (OPM-12-002), v profilu ISO jen informace (N-062)
    ("thing both object and process", add_after("Recording yields Loan Record.", "Recording yields Checking."),
     {"OPM-7-009"}, HUMANS, "iso"),
    ("thing both object and process, OPCloud profile",
     add_after("Recording yields Loan Record.", "Recording yields Checking."),
     {"OPM-7-009", "OPM-12-002"}, HUMANS, "opcloud"),
    ("two procedural links", add_after("Checking changes Book from available to lent.", "Checking affects Book."),
     {"OPM-8-004"}, HUMANS, "iso"),
    ("subprocess transforms nothing",
     replace("into Checking and Recording, in that sequence.",
             "into Checking, Recording, and Greeting, in that sequence.\nLibrarian handles Greeting."),
     {"OPM-8-002"}, HUMANS, "iso"),
    ("two systemic processes in SD",
     add_after("Lending yields Loan Record.", "Librarian handles Returning.\n"
               "Returning changes Book from lent to available."),
     {"OPM-14-068"}, HUMANS, "iso"),
    ("consumption at the in-zoomed process",
     add_after("Recording yields Loan Record.", "Lending consumes Request Form."),
     {"OPM-14-051"}, HUMANS, "iso"),
    ("probabilities do not add up",
     replace("Recording yields Loan Record.",
             "Recording yields Loan Record with probability 0,6 or Error Note with probability 0,3."),
     {"OPM-12-023"}, HUMANS, "iso"),
    ("two default states", add_after("Book can be available or lent.",
                                     "State available of Book is default.\nState lent of Book is default."),
     {"OPM-7-023"}, HUMANS, "iso"),
    ("process name not a gerund", BASE.replace("Recording", "Record Creation"), {"OPM-B-007"}, HUMANS, "iso"),
    ("lowercase name", replace("Librarian handles Lending.", "librarian handles Lending."),
     {"OPM-7-004"}, HUMANS, "iso"),
    ("unfinished sentence", add_after("Recording yields Loan Record.", "Checking consumes"),
     {"OPM-9-006"}, HUMANS, "iso"),
    ("no recognisable form", add_after("Recording yields Loan Record.", "Book Lending quickly."),
     {"SYNTAX"}, HUMANS, "iso"),
    ("missing title", BASE.split("\n", 1)[1], {"OPM-14-078"}, HUMANS, "iso"),
]


def check_models(results: Results) -> None:
    for name, model, expected, humans, profile in CASES:
        report = validate.check(model, profile, humans)
        results.expect(name, codes_of(report) == expected, f"want {sorted(expected)}, got {sorted(codes_of(report))}")


# příkazová řádka

def check_command_line(results: Results, folder: Path) -> None:
    valid = folder / "valid.opl"
    valid.write_text(f"{BASE}\n", encoding="utf-8")
    broken = folder / "broken.opl"
    broken.write_text(replace("available or lent.", "available or reserved."), encoding="utf-8")
    humans = ("--humans", "Librarian")

    code, out, err = command(str(valid), *humans)
    results.expect("valid model: exit 0", code == 0, (code, out, err))
    results.expect("the version in the text summary", f"OPM validator {VERSION}: " in out, out)
    code, out, _ = command(str(broken), *humans)
    results.expect("model with an error: exit 1", code == 1, code)
    results.expect("text report names line and code", "line 6" in out and "OPM-9-036" in out, out)
    code, _, err = command(str(folder / "missing.opl"))
    results.expect("missing file: exit 2, no traceback", code == 2 and "Traceback" not in err, (code, err))
    code, out, err = command("--version")
    results.expect("--version", code == 0 and out.strip() == f"OPM validator {VERSION}", (code, out, err))

    _, out, _ = command(str(broken), "--format", "json", *humans)
    report = json.loads(out)
    errors = [(entry["code"], entry["line"]) for entry in report["entries"] if entry["severity"] == "E"]
    results.expect("JSON report: the error with its line", errors == [("OPM-9-036", 6)], errors)
    results.expect("the version in the JSON report", report["validator"] == VERSION, report["validator"])

    turtle = folder / "model.ttl"
    command(str(valid), *humans, "--turtle", str(turtle))
    results.expect("Turtle written and readable", len(Graph().parse(turtle, format="turtle")) > 0)


def check_encodings(results: Results, folder: Path) -> None:
    """Soubory z editorů ve Windows"""
    bom = b"\xef\xbb\xbf"
    text = f"{BASE}\n"
    crlf = text.replace("\n", "\r\n")
    spaces = "\n\n" + BASE.replace("\n", "  \n") + "\n\n"
    file = folder / "encoding.opl"
    for name, data in (("UTF-8 with BOM", bom + text.encode()), ("CRLF line endings", crlf.encode()),
                       ("BOM and CRLF", bom + crlf.encode()), ("trailing spaces and blank lines", spaces.encode())):
        file.write_bytes(data)
        code, out, err = command(str(file), "--humans", "Librarian")
        results.expect(f"{name}: same as a plain file", code == 0, (code, out, err))
    file.write_bytes(b"")
    code, out, err = command(str(file))
    results.expect("empty file: error EMPTY, exit 1", code == 1 and "EMPTY" in out and "Traceback" not in err,
                   (code, out, err))


def check_folder(results: Results, folder: Path) -> None:
    models = folder / "models"
    (models / "sub").mkdir(parents=True)
    (models / "a.opl").write_text(f"{BASE}\n", encoding="utf-8")
    (models / "sub" / "b.opl").write_text(f"{BASE}\nLending consumes\n", encoding="utf-8")
    code, out, _ = command(str(models), "--humans", "Librarian", "--format", "json")
    data = json.loads(out)
    files = [(item["file"], item["report"]["errors"] > 0) for item in data["files"]]
    results.expect("a folder (JSON): reports by path, exit 1 for the error in sub/b.opl",
                   code == 1 and data["validator"] == VERSION and files == [("a.opl", False), ("sub/b.opl", True)],
                   (code, files))
    code, out, _ = command(str(models), "--humans", "Librarian")
    results.expect("a folder (text): each report headed by its path",
                   code == 1 and "== a.opl\n" in out and "== sub/b.opl\n" in out, out)
    code, _, err = command(str(models), "--turtle", str(folder / "x.ttl"))
    results.expect("a folder with --turtle: exit 2 and why", code == 2 and "--turtle needs one model" in err, err)
    code, _, _ = command(str(folder / "missing_folder"))
    results.expect("a missing folder: exit 2", code == 2, code)


def main() -> int:
    results = Results()
    check_models(results)
    with tempfile.TemporaryDirectory() as name:
        check_command_line(results, Path(name))
        check_encodings(results, Path(name))
        check_folder(results, Path(name))
    return results.finish()


if __name__ == "__main__":
    sys.exit(main())
