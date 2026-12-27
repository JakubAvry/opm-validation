"""Čtení textu OPL

Text -> odstavce OPD ("SD: name", "SD1: name") a věty -> strom každé věty podle gramatiky (opl.lark)
- nic se neopravuje ani nedomýšlí
- u nečitelné věty se ví kde čtení skončilo a co se tam čekalo

Použití:
python -m opmvalid.parser <model.opl>       vypíše věty a jejich druh
"""

from __future__ import annotations
import copy
import re
import sys
from collections import defaultdict
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path
from lark import Lark, Tree
from lark.exceptions import UnexpectedCharacters, UnexpectedEOF
from . import trees

GRAMMAR = Path(__file__).resolve().parent / "opl.lark"

# písmena včetně diakritiky
ACCENTED = [chr(code) for code in range(0xC0, 0x180)]
UPPER = "A-Z" + "".join(letter for letter in ACCENTED if letter.isupper())
LOWER = "a-z" + "".join(letter for letter in ACCENTED if letter.islower())

# řádky
PARAGRAPH = re.compile(r"^\s*(?:#\s*)?(SD\d*(?:\.\d+)*)\s*(?::\s*(.*))?$")
TITLE = re.compile(r"^\s*OPL specification of (.+?)\s*$", re.I)
END = re.compile(r"^\s*End of OPL specification of (.+?)\s*$", re.I)
NUMBERING = re.compile(r"^(\s*)\d+\.\s+")
SENTENCE_END = re.compile(rf"(?<=\.)\s+(?=[{UPPER}])")

# slova gramatiky
KEYWORD = re.compile(r'"([a-z][a-z\-]*)"(?!i)')
TERMINAL = re.compile(r"\s*[A-Z_][A-Z0-9_]*(?:\.\d+)?\s*:")
WORD_CHARS = r"\w#&'’\/+\-"     # / s lomítkem, výraz se vkládá do gramatiky mezi /.../
KEYWORDS: dict = {}     # terminál -> slovo (naplní grammar)

# co čekala gramatika, slovy pro autora
EXPECTED = {
    "NAME": "<Name>",
    "STATE": "<state>",
    "TAG": "<tag>",
    "UNIT": "<unit>",
    "NUMBER": "<number>",
    "NUMWORD": "<number>",
    "PROP": "<physical|informatical|systemic|environmental>",
    "MARK": "<initial|final|default>",
    "OPD": "<OPD label>",
    "PROB": "<probability>",
    "LABEL": "<label>",
    "PARAM": "<parameter>",
    "UNFOLD_KIND": "<part-unfolds|...>",
    "MPARAM": "<parameter>",
    "MEXPR": "<expression>",
    "RELOP": "<relation>",
}
SINGLE = ("1", "one", "an optional", "at least one")

# věty, které říkají stavy objektu
DECLARING = ("state_enum", "state_enum_open", "single_state", "state_mark", "states_mark", "ax_combined_state")
STATE_LIST = re.compile(rf"^(?P<obj>[{UPPER}][\w'’\-&]*(?: [{UPPER}#][\w'’\-&]*)*) can be (?P<states>.+?)\.?$")
SEPARATOR = re.compile(r",\s*(?:or\s+|and\s+)?|\s+or\s+|\s+and\s+")
# "Awaiting test Sample": víceslovný stav s velkým písmenem na začátku věty
INITIAL_STATE = re.compile(
    rf"^(?P<path>Following path [\w\-]+, )?[{UPPER}][\w'’\-&]*(?:[ ]+[{LOWER}0-9&][\w'’\-&]*)+[ ]+[{UPPER}#]")
VERB_TAG = re.compile(
    r"^(?:handles?|requires?|consumes?|yields?|affects?|changes?|invokes?|initiates?|exhibits?)[ ]+(?=\S)")
# "Printing consume Paper": sloveso bez s, exhibit ne ("Accessories exhibit Status")
VERBS_WITHOUT_S = ("consume", "yield", "affect", "require", "change", "invoke", "initiate")


@dataclass
class Sentence:
    """Jedna věta (bez tečky)"""
    line: int
    column: int
    text: str
    opd: str | None     # odstavec OPD, None = text bez odstavců
    tree: Tree | None = None
    error: dict | None = None       # nečitelná věta: column, near, expected
    dialect: set = field(default_factory=set)       # opcloud, annex_a, figure = forma mimo text normy

    @property
    def ok(self) -> bool:
        return self.tree is not None


@dataclass
class Document:
    sentences: list[Sentence]
    paragraphs: list[tuple]     # (označení, jméno, řádek)
    title: str | None = None


# gramatika

def bounded(text: str) -> str:
    """Gramatika, kde slova z pravidel (in, of, consumes) platí jen jako celá slova a písmena jsou i s diakritikou

    Lexer jinak zkouší i kusy slov: "Bulletin Publishing" by přečetl jako "Bullet" + "in" + "Publishing"
    """
    def terminal(match: re.Match) -> str:
        name = "_KW_" + match.group(1).upper().replace("-", "_")
        KEYWORDS[name] = match.group(1)
        return name

    lines = []
    for line in text.splitlines():
        rule, slashes, comment = line.partition("//")
        if not TERMINAL.match(rule):        # definice terminálů zůstanou
            line = KEYWORD.sub(terminal, rule) + slashes + comment
        lines.append(line)
    for name, word in sorted(KEYWORDS.items()):
        lines.append(f"{name}: /(?<![{WORD_CHARS}]){re.escape(word)}(?![{WORD_CHARS}])/")
    return "\n".join(lines).replace("A-Z", UPPER).replace("a-z", LOWER) + "\n"


@lru_cache(maxsize=1)
def grammar() -> Lark:
    return Lark(bounded(GRAMMAR.read_text(encoding="utf-8")), start="start", parser="earley",
                lexer="dynamic_complete", ambiguity="resolve", propagate_positions=True)


def expected_words(terminals) -> list[str]:
    """Co se na místě chyby čekalo (slova, u jmen a čísel druh)"""
    words = set()
    for terminal in terminals:
        word = EXPECTED.get(terminal) or KEYWORDS.get(terminal)
        if word is None:
            try:
                word = grammar().get_terminal(terminal).pattern.value
            except KeyError:
                word = terminal
        words.add(word)
    return sorted(words)


# dialekt

def is_plural(obj: Tree) -> bool:
    """Víc kusů objektu (sloveso "handle" je pak správně)"""
    multiplicity = trees.first(obj, "mult")
    return multiplicity is not None and trees.all_words(multiplicity).lower() not in SINGLE


def one_agent_handle(tree: Tree) -> bool:
    """ "Agent handle Process": množné číslo slovesa u jednoho agenta (N-015)"""
    if not trees.first(tree, "verb_handle"):
        return False
    listed = trees.first(tree, "obj_list")
    agents = trees.children(listed, "obj") if listed else []
    return len(agents) == 1 and not is_plural(agents[0])


def owner_repeated(tree: Tree) -> bool:
    """ "Kettle exhibits Capacity of Kettle." (obrázek C.2, N-063)"""
    exhibitor = trees.names(tree)[0]
    for features in trees.children(tree, "feat_list"):
        for obj in trees.children(features, "obj"):
            for feature in trees.children(obj, "feature"):
                if trees.name(feature).endswith(f" of {exhibitor}"):
                    return True
    return False


def dialect_of(tree: Tree) -> set[str]:
    found = set()
    for node in tree.iter_subtrees():
        rule = str(node.data)
        if rule.startswith("opc_"):
            found.add("opcloud")
        elif rule.startswith("ax_"):
            found.add("annex_a")
        elif rule.startswith("fig_"):
            found.add("figure")
        elif rule == "agent" and one_agent_handle(node):
            found.add("annex_a")
        elif rule == "exhibition" and owner_repeated(node):
            found |= {"figure", "figure_c2"}
    return found


# jedna věta

@lru_cache(maxsize=20000)
def parsed(text: str) -> tuple:
    """(strom, dialekt, None) nebo (None, None, (pozice chyby, co se čekalo))"""
    try:
        tree = grammar().parse(text)
        return tree, frozenset(dialect_of(tree)), None
    except UnexpectedEOF as error:      # věta skončila moc brzo
        return None, None, (len(text), expected_words(error.expected))
    except UnexpectedCharacters as error:
        return None, None, (error.pos_in_stream, expected_words(error.allowed or []))


def parse_sentence(text: str, line: int = 1, column: int = 1, opd: str | None = None) -> Sentence:
    sentence = Sentence(line, column, text, opd)
    tree, dialect, error = parsed(text)
    if tree is not None:
        sentence.tree = copy.deepcopy(tree)     # strom v cache se nesmí změnit
        sentence.dialect = set(dialect)
    else:
        position, expected = error
        set_error(sentence, position, expected)
    return sentence


def set_error(sentence: Sentence, position: int, expected: list[str]) -> None:
    sentence.tree = None
    sentence.dialect = set()
    sentence.error = {
        "column": sentence.column + position,
        "near": sentence.text[position:position + 30],
        "expected": list(expected),
    }


def root(tree: Tree) -> Tree:
    """Uzel věty (bez jména cesty)"""
    node = tree.children[0]
    if node.data == "path_sentence":
        node = trees.children(node)[0]
    return node


# celý text

def split_line(line: str) -> list[tuple[int, str]]:
    """Věty na řádku [(sloupec, věta)]"""
    body = NUMBERING.sub(r"\1", line, count=1)      # číslování "1. "
    shift = len(line) - len(body)
    sentences = []
    position = 0
    for part in SENTENCE_END.split(body.strip()):
        position = body.find(part, position)
        text = part.strip().rstrip(".").strip()
        if text:
            sentences.append((position + 1 + shift, text))
        position += len(part)
    return sentences


def read(text: str) -> Document:
    """Odstavce a věty celého textu"""
    document = Document([], [])
    opd = None
    text = text.removeprefix("\ufeff")      # BOM z Windows
    text = re.sub("[\u00a0\u202f]", " ", text)      # pevné mezery
    for number, line in enumerate(text.splitlines(), start=1):
        title = TITLE.match(line)
        paragraph = PARAGRAPH.match(line)
        if not line.strip() or END.match(line):
            continue
        if title:
            document.title = title.group(1)
        elif paragraph:
            opd = paragraph.group(1)
            name = (paragraph.group(2) or "").strip()
            document.paragraphs.append((opd, name or None, number))
        else:
            for column, sentence in split_line(line):
                document.sentences.append(parse_sentence(sentence, number, column, opd))
    read_initial_states(document.sentences)
    reject_verb_tags(document.sentences)
    return document


def declared_states(sentences: list[Sentence]) -> dict:
    """Objekt -> jeho stavy v celém textu"""
    declared = defaultdict(set)
    for sentence in sentences:
        if not sentence.ok:     # i z nečitelné "X can be a, B or c." se stavy poznají
            match = STATE_LIST.match(sentence.text)
            if match:
                states = [state.strip().lower() for state in SEPARATOR.split(match.group("states"))]
                declared[match.group("obj")].update(state for state in states if state)
            continue
        tree = root(sentence.tree)
        if tree.data in DECLARING and trees.names(tree):
            declared[trees.names(tree)[0]].update(trees.all_states(tree))
    return declared


def read_initial_states(sentences: list[Sentence]) -> None:
    """Víceslovný stav na začátku věty má velké písmeno ("On duty Nurse handles ...", 9.4.1)

    Věta se zkusí znovu s malým, platí jen když text říká, že objekt přesně ten stav má
    """
    declared = declared_states(sentences)
    for sentence in sentences:
        match = None if sentence.ok else INITIAL_STATE.match(sentence.text)
        if not match:
            continue
        start = len(match.group("path") or "")
        text = sentence.text[:start] + sentence.text[start].lower() + sentence.text[start + 1:]
        again = parse_sentence(text, sentence.line, sentence.column, sentence.opd)
        if not again.ok:
            continue
        for node in again.tree.iter_subtrees_topdown():
            if node.data == "obj" and trees.start_of(node) == start:
                states = trees.states(node)
                names = trees.names(node)
                if states and names and states[0] in declared.get(names[0], ()):
                    sentence.tree = again.tree
                    sentence.dialect = again.dialect
                    sentence.error = None
                break


def verb_tag(sentence: Sentence) -> tuple | None:
    """(pozice chyby, co se čekalo), když je věta přečtená jako tag začínající slovesem OPL (None = není)"""
    if not sentence.ok:
        return None
    tree = root(sentence.tree)
    if tree.data != "tagged_uni":
        return None
    tag = next(child for child in tree.children if not isinstance(child, Tree))
    verb = str(tag).split()[0]
    if verb in VERBS_WITHOUT_S:
        return tag.start_pos, [f"{verb}s"]
    match = VERB_TAG.match(str(tag))
    return (tag.start_pos + match.end(), ["<Name>"]) if match else None


def reject_verb_tags(sentences: list[Sentence]) -> None:
    """ "Nurse handles blood Collecting." není tag "handles blood", ale agent a špatně napsané jméno"""
    for sentence in sentences:
        error = verb_tag(sentence)
        if error is not None:
            set_error(sentence, *error)


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    document = read(Path(sys.argv[1]).read_text(encoding="utf-8"))
    unreadable = 0
    for sentence in document.sentences:
        if sentence.ok:
            dialect = f"  [{', '.join(sorted(sentence.dialect))}]" if sentence.dialect else ""
            print(f"{sentence.line:4}  ok  {root(sentence.tree).data}{dialect}  {sentence.text[:70]}")
        else:
            unreadable += 1
            print(f"{sentence.line:4}  ERR col {sentence.error['column']}: {sentence.text[:70]} | "
                  f"expected {sentence.error['expected'][:6]}")
    labels = [label for label, _, _ in document.paragraphs]
    print(f"sentences {len(document.sentences)}, unreadable {unreadable}, paragraphs {labels}")
    return 1 if unreadable else 0


if __name__ == "__main__":
    sys.exit(main())
