"""Pokusy pro test webu: jedna změna v ukazka_platny.opl a chyby, které musí dát"""

from __future__ import annotations
from dataclasses import dataclass
from spolecne import TESTS

VALID = TESTS / "ukazka_platny.opl"
INVALID = TESTS / "ukazka_chybny.opl"


@dataclass
class Experiment:
    name: str
    text: str
    expected: list[str]     # "E OPM-9-036"
    humans: str = "Librarian"


def experiments() -> list[Experiment]:
    model = VALID.read_text(encoding="utf-8")
    lines = model.splitlines()

    def changed(number: int, line: str) -> str:
        return "\n".join([*lines[:number - 1], line, *lines[number:]]) + "\n"

    def added(after: int, *new: str) -> str:
        return "\n".join([*lines[:after], *new, *lines[after:]]) + "\n"

    def at_end(line: str) -> str:
        return f"{model.rstrip()}\n{line}\n"

    greeting = changed(10, "Lending zooms into Checking, Recording, and Greeting, in that sequence.")
    lending_state = changed(3, "Book can be available or lending.").replace("to lent.", "to lending.")
    return [
        Experiment("undeclared state", changed(3, "Book can be available or reserved."), ["E OPM-9-036"]),
        Experiment("agent is not a human", model, ["E OPM-9-028"], humans="Clerk"),
        Experiment("instrument is a human", model, ["E OPM-9-032"], humans="Librarian, Catalog System"),
        Experiment("two links of one object", added(13, "Checking affects Book."), ["E OPM-8-004"]),
        Experiment("subprocess that transforms nothing", f"{greeting}Librarian handles Greeting.\n", ["E OPM-8-002"]),
        Experiment("second systemic process in SD",
                   added(7, "Librarian handles Returning.", "Returning changes Book from lent to available."),
                   ["E OPM-14-068"]),
        Experiment("link of the in-zoomed process", at_end("Lending consumes Request Form."), ["E OPM-14-051"]),
        Experiment("probabilities do not add up",
                   changed(15, "Recording yields Loan Record with probability 0,6 or Error Note with probability 0,3."),
                   ["E OPM-12-023"]),
        Experiment("two default states",
                   added(3, "State available of Book is default.", "State lent of Book is default."),
                   ["E OPM-7-023"]),
        Experiment("process name is not a gerund", model.replace("Recording", "Record Creation"), ["W OPM-B-007"]),
        Experiment("state named as an activity", lending_state, ["W OPM-B-008"]),
        Experiment("name in lower case", changed(4, "librarian handles Lending."), ["E OPM-7-004"]),
        Experiment("unfinished sentence", at_end("Checking consumes"), ["E OPM-9-006"]),
        Experiment("no recognisable form", at_end("Book Lending quickly."), ["E SYNTAX"]),
        Experiment("no title", "\n".join(lines[1:]) + "\n", ["W OPM-14-078"]),
        Experiment("object and process at once", at_end("Recording yields Checking."), ["E OPM-7-009"]),
    ]
