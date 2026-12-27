"""Společné pro testy: cesty, testovací modely a výpis výsledků"""

from __future__ import annotations
import subprocess
import sys
from dataclasses import dataclass, field
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TESTS = ROOT / "testy"
REFERENCES = sorted((TESTS / "reference").glob("case*.opl"))        # modely ověřené v OPCloudu
VALID_SENTENCES = TESTS / "vety_platne.txt"
INVALID_MODELS = TESTS / "vety_neplatne.txt"

sys.path.insert(0, str(ROOT))
sys.stdout.reconfigure(encoding="utf-8")


# testovací modely

@dataclass
class ValidSentence:
    """Řádek z vety_platne.txt"""
    dialect: str
    kind: str       # pravidlo gramatiky
    rules: list[str]        # kódy katalogu, které věta ukazuje
    text: str


@dataclass
class Case:
    """Neplatný model z vety_neplatne.txt"""
    codes: set[str]     # chyby a varování, které musí dát
    options: dict       # humans, profile, info, covers
    lines: list[str] = field(default_factory=list)

    @property
    def text(self) -> str:
        return "\n".join(self.lines)

    @property
    def profile(self) -> str:
        return self.options.get("profile", "iso")

    @property
    def humans(self) -> set[str] | None:
        return names(self.options.get("humans"))

    @property
    def info(self) -> set[str]:
        return names(self.options.get("info")) or set()


def names(text: str | None) -> set[str] | None:
    """ "A, B" -> {A, B} """
    if text is None:
        return None
    return {name.strip() for name in text.split(",") if name.strip()}


def valid_sentences() -> list[ValidSentence]:
    sentences = []
    for line in VALID_SENTENCES.read_text(encoding="utf-8").splitlines():
        if line.strip() and not line.startswith("#"):
            dialect, kind, rules, text = line.split("\t", 3)
            sentences.append(ValidSentence(dialect, kind, [rule.strip() for rule in rules.split(",")], text.strip()))
    return sentences


def invalid_models() -> tuple[list[Case], dict]:
    """(modely, kód -> proč pravidlo vlastní model nemá)"""
    cases = []
    explained = {}
    for line in INVALID_MODELS.read_text(encoding="utf-8").splitlines():
        if line.startswith("//"):
            continue
        if line.startswith("!! "):
            code, reason = line.removeprefix("!! ").split(":", 1)
            explained[code.strip()] = reason.strip()
        elif line.startswith("== "):
            codes, *options = [part.strip() for part in line.removeprefix("== ").split("|")]
            cases.append(Case(set() if codes == "-" else names(codes), dict(part.split("=", 1) for part in options)))
        elif cases:
            cases[-1].lines.append(line)
    return cases, explained


# hlášení

def unfilled(report: dict) -> list[dict]:
    """Hlášení, kde v textu chybí hodnota (…)"""
    return [entry for entry in report["entries"] if "…" in entry["message"] or "…" in (entry["hint"] or "")]


def codes_of(report: dict, severities: str = "EW") -> set[str]:
    return {entry["code"] for entry in report["entries"] if entry["severity"] in severities}


def command(*args, module: str = "opmvalid") -> tuple[int, str, str]:
    """Validátor z příkazové řádky (kód ukončení, výstup, chybový výstup)"""
    run = subprocess.run([sys.executable, "-m", module, *args], cwd=ROOT, capture_output=True, text=True,
                         encoding="utf-8")
    return run.returncode, run.stdout, run.stderr


# výsledky

class Results:
    """Počítá a vypisuje výsledky jednoho skriptu"""

    def __init__(self):
        self.ok = 0
        self.bad = 0

    def expect(self, name: str, passed, info="") -> None:
        if passed:
            self.ok += 1
            print(f"ok  {name}")
        else:
            self.bad += 1
            print(f"BAD {name}  {str(info)[:600]}")

    def finish(self) -> int:
        """Souhrn a kód ukončení"""
        print(f"\nTOTAL ok {self.ok}, bad {self.bad}")
        return 1 if self.bad else 0
