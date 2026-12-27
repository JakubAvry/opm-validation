"""Kontroly mimo gramatiku

- nečitelná věta: kód formy, kterou asi měla být (podle slov ve větě, "consumes" -> OPM-9-006)
- velká a malá písmena ve jménech a stavech (OPM-7-004, OPM-7-021)
- odstavce OPD: kořen SD, nadpis textu, pořadí
"""

from __future__ import annotations
import re
from collections import Counter
from functools import lru_cache
from . import parser

# věta -> kód formy, platí první shoda
COND = r"(?:\boccurs if\b|^If\b|\brequires that\b)"
FORMS = [
    (r"^SD[\d.]*\b", "OPM-14-076"),     # označení odstavce co nejde přečíst
    (r"\binitiates and handles\b", "OPM-9-099"),
    (r"\binitiates (?:exactly|at least) one of\b", "OPM-12-019"),
    (r"\binitiates\b.*\bwhich\s+yields\b", "OPM-8-013"),
    (r"\binitiates\b.*\bwhich\s+(?:consists|exhibits|relates|are)\b", "OPM-6-015"),
    (r"\binitiates\b.*\bwhich\s+consumes\b", "OPM-9-092"),
    (r"\binitiates\b.*\bwhich\s+affects\b", "OPM-9-096"),
    (r"\binitiates\b.*\bwhich\s+changes\b", "OPM-9-109"),
    (r"\binitiates\b.*\bwhich\s+requires\b", "OPM-9-102"),
    (r"\boccurs if duration of\b.*\bfalls short\b", "OPM-9-168"),
    (r"\boccurs if duration of\b", "OPM-9-165"),
    (COND + r".*\byields\b", "OPM-8-013"),
    (COND + r".*\b(?:consists of|exhibits)\b", "OPM-6-015"),
    (COND + r".*\b(?:is consumed|consumes)\b", "OPM-9-132"),
    (COND + r".*\baffects\b", "OPM-9-135"),
    (COND + r".*\bchanges\b", "OPM-9-147"),
    (r"\bhandles\b.*\bif\b|^If\b.*\bhandles\b", "OPM-9-138"),
    (COND + r"(?!.*\bexists\b).*\bis\b", "OPM-9-160"),      # podmínka na stav
    (COND, "OPM-9-141"),
    (r"\bwith probability\b", "OPM-12-025"),
    (r"\b[Ee]xactly one of\b|^One of\b", "OPM-12-009"),
    (r"\b[Aa]t least one of\b", "OPM-12-012"),
    (r"\bzooms\b", "OPM-14-035"),
    (r"\bis refined by unfolding\b", "OPM-14-073"),
    (r"\bis refined by\b", "OPM-14-072"),
    (r"(?:\b|-)unfolds\b", "OPM-14-030"),
    (r"\bconsumes\b", "OPM-9-006"),
    (r"\byields\b", "OPM-9-014"),
    (r"\baffects\b", "OPM-9-020"),
    (r"\bchanges\b", "OPM-9-058"),
    (r"\bhandles?\b", "OPM-9-031"),
    (r"\brequires\b", "OPM-9-035"),
    (r"\binvokes\b", "OPM-9-125"),
    (r"\bconsists of\b", "OPM-10-029"),
    (r"\bexhibits\b", "OPM-10-041"),
    (r"\b(?:is an instance of|are instances of|are an instance of)\b", "OPM-10-072"),
    (r"\branges? from\b|\brange is\b", "OPM-11-022"),
    (r"\brelates? to\b", "OPM-10-010"),
    (r"\bare related\b", "OPM-10-019"),
    (r"\b(?:or|and) other states\b", "OPM-14-017"),
    # sloveso bez s (Printing consume Paper)
    (r"^[\w ]+ consume \w", "OPM-9-006"),
    (r"^[\w ]+ yield \w", "OPM-9-014"),
    (r"^[\w ]+ affect \w", "OPM-9-020"),
    (r"^[\w ]+ change \w", "OPM-9-058"),
    (r"^[\w ]+ require \w", "OPM-9-035"),
    (r"^[\w ]+ invoke \w", "OPM-9-125"),
]
PATH = re.compile(r"^Following path\b")
PATH_PREFIX = re.compile(r"^Following path [\w\-]+, ")
WORD = re.compile(r"[^\W\d_][\w'’\-]*")
CAPITALIZED = rf"[{parser.UPPER}][\w'’\-]*(?: [{parser.UPPER}][\w'’\-]*)*"
NAME_AND_NAME = re.compile(rf"\b{CAPITALIZED} and {CAPITALIZED}")
PARALLEL = re.compile(r"\b(?:in parallel|simultaneously|concurrently|at the same time)\b")
ANY_OTHER_STATE = re.compile(r"\bfrom any other state to (?:exactly )?one of\b")

BEFORE_STATE = {"from", "to", "be", "or", "state", "is"}        # za těmito slovy je stav
# čtení, která po opravě písmen nic neznamenají
TAGGED = ("tagged_", "reciprocal", "opc_reciprocal")
GENERALIZATION = ("gen_", "ax_gen")


# slova gramatiky a čitelnost

@lru_cache(maxsize=1)
def reserved() -> frozenset:
    """Slova gramatiky (consumes, of, from, physical), nejsou součástí jména ani stavu"""
    terminals = parser.grammar().terminals      # gramatika zároveň naplní parser.KEYWORDS
    words = {word.lower() for word in parser.KEYWORDS.values()}
    for terminal in terminals:
        pattern = terminal.pattern
        if type(pattern).__name__ == "PatternStr" and re.fullmatch(r"[A-Za-z\-]+", pattern.value):
            words.add(pattern.value.lower())
        elif terminal.name in ("PROP", "MARK"):
            alternatives = re.search(r"\(\?:([a-z|]+)\)", pattern.value)
            if alternatives:
                words.update(alternatives.group(1).split("|"))
    return frozenset(words)


def reading(text: str) -> str | None:
    """Druh věty (None = nečitelná)"""
    sentence = parser.parse_sentence(text)
    if not sentence.ok or parser.verb_tag(sentence) is not None:
        return None
    return parser.root(sentence.tree).data


# velká a malá písmena

def capital_states(text: str, words: list[re.Match]) -> list[tuple[int, int]]:
    """Stavy s velkým písmenem [(první slovo, poslední slovo)]"""
    listing = re.search(r"\bcan be\b", text)
    runs = []
    first = 1
    while first < len(words):
        previous = words[first - 1]
        in_list = False     # za čárkou v "X can be a, B, or c"
        if listing and words[first].start() > listing.end():
            in_list = text[previous.end():words[first].start()].strip() == ","
        is_state = previous.group().lower() in BEFORE_STATE or in_list
        if not is_state or not words[first].group()[0].isupper():
            first += 1
            continue
        last = first
        while last + 1 < len(words):
            following = words[last + 1].group()
            if not following[0].isupper() or following.lower() in reserved():
                break
            last += 1
        runs.append((first, last))
        first = last + 1
    return runs


def fix_states(text: str, words: list[re.Match]) -> tuple | None:
    """Stav s velkým písmenem (OPM-7-021)"""
    runs = capital_states(text, words)
    if not runs:
        return None
    fixed = list(text)
    wrong = []
    for first, last in runs:
        wrong.append(text[words[first].start():words[last].end()])
        for word in words[first:last + 1]:
            fixed[word.start():word.end()] = word.group().lower()
    fixed = "".join(fixed)
    if reading(fixed) is None:
        return None
    return "OPM-7-021", ", ".join(wrong), fixed


def lowercase_runs(words: list[re.Match]) -> list[list[int]]:
    """Slova s malým písmenem, která nejsou z gramatiky (skupiny za sebou)"""
    runs = [[]]
    for number, word in enumerate(words):
        if word.group()[0].islower() and word.group().lower() not in reserved():
            runs[-1].append(number)
        elif runs[-1]:
            runs.append([])
    return [run for run in runs if run]


def fix_names(text: str, words: list[re.Match]) -> tuple | None:
    """Jméno s malým písmenem (OPM-7-004), zkusí se všechna najednou a pak po jednom"""
    runs = lowercase_runs(words)
    everything = [number for run in runs for number in run]
    for chosen in [everything, *runs]:
        if not chosen:
            continue
        fixed = list(text)
        for number in chosen:
            fixed[words[number].start()] = words[number].group()[0].upper()
        fixed = "".join(fixed)
        kind = reading(fixed)
        if kind is None or kind.startswith(TAGGED):
            continue
        after_is = any(number > 0 and words[number - 1].group().lower() in ("is", "are") for number in chosen)
        if kind.startswith(GENERALIZATION) and after_is:
            continue
        if re.search(r"\bis (?:initial|final|default)$", text) and "mark" not in kind:
            continue
        return "OPM-7-004", text[words[chosen[0]].start():words[chosen[-1]].end()], fixed
    return None


def joined_names(sentences: list) -> set[str]:
    """Dvojice "<Name> and <Name>" aspoň ve dvou větách (možná jedno jméno s malým "and")"""
    count = Counter()
    for sentence in sentences:
        count.update(set(NAME_AND_NAME.findall(sentence.text)))
    return {pair for pair, number in count.items() if number >= 2}


def fix_and(text: str, joined: set[str]) -> tuple | None:
    """Jméno s malým "and": Order Preparing and Sending (OPM-7-004)"""
    for match in NAME_AND_NAME.finditer(text):
        if match.group() in joined:
            fixed = text[:match.start()] + match.group().replace(" and ", " And ") + text[match.end():]
            kind = reading(fixed)
            if kind is not None and not kind.startswith(TAGGED + GENERALIZATION):
                return "OPM-7-004", match.group(), fixed
    return None


# nečitelná věta

def form_values(rule: str, text: str, whole: str) -> dict:
    """Hodnoty do hlášení, které potřebuje jen některá forma (case = varianta rady)

    whole = věta i se jménem cesty
    """
    if rule == "OPM-14-076":
        label = text.split()[0]
        return {"detail": f'"{text}" is neither a sentence nor a paragraph label; write "{label}: <name>"'}
    if rule == "OPM-12-009" and ANY_OTHER_STATE.search(text):
        return {"case": "any_other_state", "suggestion": re.sub(r"\s+from any other state to\b", " to", whole) + "."}
    if rule == "OPM-14-035":
        values = {"process": re.split(r"\s+(?:from\s+\S+\s+)?zooms\b", text)[0]}
        if PARALLEL.search(text):
            values["case"] = "parallel"
        elif re.search(r"\bzooms in (?:to\b|(?!SD))", text):
            values["case"] = "into"
        return values
    return {}


def explain(sentence: parser.Sentence, joined: set[str] = frozenset()) -> tuple[str, dict]:
    """(kód, hodnoty do hlášení) pro nečitelnou větu, joined = výsledek joined_names"""
    text = sentence.text
    near = sentence.error["near"].strip()[:25]
    where = f'near "{near}"' if near else "at the end"
    expected = ", ".join(sentence.error["expected"][:8])
    detail = f"reading stopped at column {sentence.error['column']}, {where}; expected {expected}"
    values = {"sentence": text, "detail": detail}
    if re.search(r"\bis by default\b", text):
        values["detail"] = ('"is by default" is not a sentence form of ISO 19450 (it occurs only in the informative '
                            'Annex C); for a value write "<Attribute> of <Object> is <value>"')
        return "SYNTAX", values

    words = list(WORD.finditer(text))
    found = fix_states(text, words) or fix_names(text, words) or fix_and(text, joined)
    if found:
        rule, wrong, fixed = found
        return rule, {**values, "name": wrong, "state": wrong, "suggestion": fixed}
    if PATH.match(text) and not PATH_PREFIX.match(text):
        return "OPM-13-003", values
    text = PATH_PREFIX.sub("", text)
    for pattern, rule in FORMS:
        if re.search(pattern, text):
            return rule, {**values, **form_values(rule, text, sentence.text)}
    return "SYNTAX", values


# odstavce OPD

def label_order(label: str) -> tuple:
    """Pořadí OPD: SD, SD1, SD2, SD1.1, SD1.2, SD2.1"""
    numbers = [int(number) for number in re.findall(r"\d+", label)]
    return len(numbers), numbers


def document(doc: parser.Document, profile: str) -> list[tuple]:
    """Kontrola odstavců: [(kód, řádek, sloupec, nadpis, hodnoty do hlášení)]"""
    if not doc.paragraphs:
        return []

    def heading(label: str, name: str | None) -> str:
        return f"{label}: {name}" if name else label

    found = []
    labels = [label for label, _, _ in doc.paragraphs]
    first_label, first_name, first_line = doc.paragraphs[0]
    if "SD" not in labels:
        found.append(("OPM-14-066", first_line, 1, heading(first_label, first_name), {"label": first_label}))
    if profile == "iso" and doc.title is None:
        found.append(("OPM-14-078", first_line, 1, heading(first_label, first_name), {}))
    for (label, name, line), expected in zip(doc.paragraphs, sorted(labels, key=label_order)):
        if label != expected:
            values = {"detail": f"{label} comes before {expected}"}
            found.append(("OPM-14-079", line, 1, heading(label, name), values))
            break
    return found
