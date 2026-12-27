"""Stránky webu jako HTML bez CSS a JS (data dostanou hotová, nic nepočítají ani nemění)"""

from __future__ import annotations
from html import escape
from urllib.parse import quote
from . import VERSION
from .proposals import as_yaml
from .rule_sets import SEVERITIES, DomainSet, Rule, load
from .web_sets import available, is_own

PLACEHOLDER = "Put OPL here.."
PROFILES = (("iso", "ISO 19450"), ("opcloud", "OPCloud"))
LONGEST_REASON = 150        # znaků, proč sada nejde použít (ve výběru)


def whole_page(title: str, body: str, foot: str = "") -> str:
    return f"""<!doctype html>
<html lang="cs"><head><meta charset="utf-8"><title>{escape(title)}</title></head>
<body>
{body}
{foot}</body></html>
"""


def options(values, chosen: str) -> str:
    """Položky výběru <select>"""
    return "".join(f"<option{' selected' if value == chosen else ''}>{value}</option>" for value in values)


def message_page(title: str, text: str) -> str:
    """Krátká zpráva (stránka není, chyba programu)"""
    return f'<!doctype html><meta charset="utf-8"><title>{title}</title>{text}'


# kontrola OPL

def check_page(text: str, profile: str, humans: str, domain: str, result: str) -> str:
    profiles = "".join(f'<option value="{value}"{" selected" if value == profile else ""}>{label}</option>'
                       for value, label in PROFILES)
    return whole_page("Validace OPL", f"""<h1>Validace OPL</h1>
<p>OPL -> RDF -> SHACL validation</p>
<p><a href="/pravidla">Doménová pravidla</a></p>
<form method="post" action="/" accept-charset="utf-8">
<p><textarea name="text" rows="18" cols="110" placeholder="{escape(PLACEHOLDER)}">{escape(text)}</textarea></p>
<p>Profil: <select name="profile">{profiles}</select>
Domain rules: <select name="domain">{domain_options(domain)}</select>
Humans: <input name="humans" size="40" value="{escape(humans)}">
<button type="submit">Zkontrolovat</button></p>
</form>""", result)


def domain_options(chosen: str) -> str:
    items = ['<option value="">žádná</option>']
    for name, (path, reason) in available().items():
        if reason:
            items.append(f'<option value="{escape(name)}" disabled>{escape(name)} - nelze použít: '
                         f"{escape(reason[:LONGEST_REASON])}</option>")
        else:
            items.append(f'<option value="{escape(name)}"{" selected" if name == chosen else ""}>{escape(name)} - '
                         f"{escape(load(path).title)}</option>")
    return "".join(items)


def result_html(report: str, turtle: str) -> str:
    return (f'<h2 id="vysledek">Výsledek validace</h2>\n<pre>{escape(report)}</pre>\n'
            f'<h2 id="rdf">Model v RDF (Turtle)</h2>\n<pre>{escape(turtle)}</pre>\n')


def refused_html(reason: str) -> str:
    return f'<h2 id="vysledek">Výsledek validace</h2>\n<p>Nezkontrolováno: {escape(reason)}</p>\n'


# seznam sad

def rules_page(title: str, body: str, ai: dict) -> str:
    """Stránka doménových pravidel (ai = útrata a limit AI)"""
    spent = f"{ai['spent']:.3f} / {ai['max']:.2f} USD"
    return whole_page(title, body, f"<p>OPM validator {VERSION} · AI: {spent}</p>\n")


def note(message: str) -> str:
    return f"<p><b>{escape(message)}</b></p>\n" if message else ""


def table(head: str, rows: list[str]) -> str:
    return f'<table border="1" cellpadding="4">\n<tr>{head}</tr>\n' + "\n".join(rows) + "\n</table>"


def sets_page(ai: dict, message: str = "") -> str:
    rows = []
    for name, (path, reason) in available().items():
        kind = "vlastní" if is_own(path) else "ukázka"
        if reason:
            rows.append(f'<tr><td>{escape(name)}</td><td colspan="2">nelze použít: {escape(reason)}</td>'
                        f"<td>{kind}</td></tr>")
        else:
            domain_set = load(path)
            rows.append(f'<tr><td><a href="/pravidla/{quote(name)}">{escape(name)}</a></td>'
                        f"<td>{escape(domain_set.title)}</td><td>{len(domain_set.rules)}</td><td>{kind}</td></tr>")
    sets = "<p>Žádné sady.</p>"
    if rows:
        sets = table("<th>Sada</th><th>Název</th><th>Pravidel</th><th>Druh</th>", rows)
    return rules_page("Doménová pravidla", f"""<p><a href="/">Validace OPL</a></p>
<h1>Doménová pravidla</h1>
{note(message)}{sets}
<h2>Nová sada</h2>
<form method="post" action="/pravidla" accept-charset="utf-8">
<p>Jméno <input name="name" size="16" placeholder="moje"> Předpona <input name="prefix" size="6" placeholder="MOJ">
Název <input name="title" size="30" placeholder="Moje pravidla"> <button type="submit">Založit</button></p>
</form>""", ai)


# jedna sada

def set_page(name: str, ai: dict, message: str = "", proposal: str = "", sentence: str = "", severity: str = "E",
             delete: str | None = None) -> str:
    """Pravidla sady, u vlastní i návrh z věty a úpravy

    proposal = hotové HTML návrhu, delete = kód pravidla, u kterého se ptáme na smazání
    """
    sets = available()
    if name not in sets:
        return sets_page(ai, f"Sada {name!r} není k dispozici.")
    path, reason = sets[name]
    if reason:
        return sets_page(ai, f"Sada {name} nelze použít: {reason}")
    domain_set = load(path)
    own = is_own(path)
    form = sentence_form(name, sentence, severity) if own else "<p>Ukázková sada, jen ke čtení.</p>"
    question = delete_form(name, domain_set, delete) if delete else ""
    rules = "<p>Zatím žádná pravidla.</p>"
    if domain_set.rules:
        head = "<th>Kód</th><th>Stav</th><th>Závažnost</th><th>Pravidlo</th>" + ("<th></th>" if own else "")
        rules = table(head, [rule_row(name, rule, own) for rule in domain_set.rules])
    links = '<p><a href="/">Validace OPL</a> · <a href="/pravidla">Sady</a></p>'
    return rules_page(f"{name} - doménová pravidla", f"""{links}
<h1>{escape(name)} - {escape(domain_set.title)}</h1>
{note(message)}{form}
{proposal}{question}<h2>Pravidla</h2>
{rules}""", ai)


def set_form(name: str, content: str, **fields) -> str:
    """Formulář stránky sady (fields = skrytá pole)"""
    hidden = "".join(f'<input type="hidden" name="{key}" value="{escape(str(value))}">'
                     for key, value in fields.items())
    return f'<form method="post" action="/pravidla/{quote(name)}" accept-charset="utf-8">{hidden}{content}</form>'


def sentence_form(name: str, sentence: str, severity: str) -> str:
    return set_form(name, f"""
<p><textarea name="sentence" rows="2" cols="100"
placeholder="Every process must yield something.">{escape(sentence)}</textarea></p>
<p>Závažnost <select name="severity">{options(SEVERITIES, severity)}</select>
<button name="action" value="propose">Navrhnout pravidlo</button></p>
""")


def delete_form(name: str, domain_set: DomainSet, rule_id: str) -> str:
    rule = next(rule for rule in domain_set.rules if rule.id == rule_id)
    question = (f"<p><b>Smazat {escape(rule_id)}: {escape(rule.reading or rule.text)}?</b> "
                '<button name="action" value="delete_yes">Smazat</button> '
                f'<a href="/pravidla/{quote(name)}">Zpět</a></p>')
    return set_form(name, question, rule=rule_id) + "\n"


def rule_row(name: str, rule: Rule, own: bool) -> str:
    details = f"<p>Věta: {escape(rule.text)}</p>"
    if rule.spec is not None:
        details += f"<pre>{escape(as_yaml(rule.spec))}</pre>"
    details += f"<pre>{escape(rule.shape.strip())}</pre>\n<p>Testů: {len(rule.tests)}</p>"
    cells = (f"<td>{escape(rule.id)}</td><td>{'zapnuto' if rule.enabled else 'vypnuto'}</td>"
             f"<td>{rule.severity}</td><td><details><summary>{escape(rule.reading or rule.text)}</summary>\n"
             f"{details}</details></td>")
    if own:
        buttons = (f'<button name="action" value="toggle">{"Vypnout" if rule.enabled else "Zapnout"}</button> '
                   f'<select name="severity">{options(SEVERITIES, rule.severity)}</select> '
                   '<button name="action" value="severity">Změnit</button> '
                   '<button name="action" value="delete">Smazat</button>')
        cells += f"<td>{set_form(name, buttons, rule=rule.id)}</td>"
    return f"<tr>{cells}</tr>"


# návrh AI

def proposal_html(name: str, proposal: dict, usd: float) -> str:
    """Kandidáti s výsledky testů a tlačítkem Přidat"""
    status = proposal["status"]
    asked = proposal["shape_asked"]
    fields = {"sentence": proposal["sentence"], "severity": proposal["severity"]}
    shaped = {"shape": "1"} if asked else {}
    parts = ["<h2>Návrh</h2>", f"<p>&quot;{escape(proposal['sentence'])}&quot;</p>"]
    if status == "ambiguous":
        parts.append(f"<p>Nejasná věta: {escape(proposal['note'])}</p>")
    if status == "unsupported":
        parts.append(f"<p>AI pravidlo odmítla: {escape(proposal['note'])}</p>")
    if status == "outside" and not asked:
        parts.append(f"<p><b>Požadavek je mimo šablony.</b> {escape(proposal['note'])}</p>")
        button = ('<p><button name="action" value="shape">Vygenerovat pravidlo SHACL pomocí AI</button> '
                  f"({escape(proposal['shape_model'])}: trvá déle a stojí víc)</p>")
        parts.append(set_form(name, button, **fields))
    if asked and proposal["shape_status"] != "ok":
        parts.append(f"<p>AI tvar SHACL nenapsala: {escape(proposal['shape_note'])}</p>")

    candidates = [] if status == "unsupported" else proposal["candidates"]
    if not candidates and status not in ("unsupported", "outside"):
        parts.append("<p>Žádný kandidát.</p>")
    for candidate in candidates:
        if len(candidates) > 1:
            parts.append(f"<h3>Kandidát {candidate['n']}</h3>")
        parts += candidate_parts(candidate)
        if candidate["passed"]:
            button = '<button name="action" value="write">Přidat do sady</button>'
            parts.append(set_form(name, button, **fields, candidate=candidate["n"], **shaped))
        if candidate["usable"]:
            parts.append(candidate_details(candidate))
    again = f'<p><button name="action" value="again">Navrhnout znovu</button> Cena: {usd:.3f} USD</p>'
    parts.append(set_form(name, again, **fields, **shaped))
    return "\n".join(parts) + "\n"


def candidate_parts(candidate: dict) -> list[str]:
    """Znění, předpoklady a kolik testů prošlo"""
    if not candidate["usable"]:
        return [f"<p>Nejde použít: {escape('; '.join(candidate['problems']))}</p>"]
    reading = candidate["reading"] or "Tvar SHACL napsaný AI (žádná šablona nesedí)."
    parts = [f"<p><b>{escape(reading)}</b></p>"]
    if candidate["raw"] and candidate["rule"].get("needs_paragraphs"):
        parts.append("<p>Potřebuje odstavce OPD (bez nich se nekontroluje).</p>")
    if candidate["assumptions"]:
        items = "".join(f"<li>{escape(assumption)}</li>" for assumption in candidate["assumptions"])
        parts.append(f"<ul>{items}</ul>")
    results = candidate["results"]
    passed = sum(not result["problems"] for result in results)
    parts.append(f"<p>Testy: {passed} z {len(results)} prošly</p>" if results else "<p>Bez testů</p>")
    return parts


def candidate_details(candidate: dict) -> str:
    """Zápis, tvar SHACL a testy (rozbalovací)"""
    parts = ["<details><summary>Podrobnosti</summary>"]
    spec = candidate["rule"].get("spec")
    if spec is not None:
        parts.append(f"<p>Zápis</p>\n<pre>{escape(as_yaml(spec))}</pre>")
    parts.append(f"<p>SHACL</p>\n<pre>{escape(candidate['shape'].strip())}</pre>")
    rows = []
    for number, result in enumerate(candidate["results"], start=1):
        rows.append(f"<tr><td>{number}</td><td>{result['kind']}</td><td>{result['got']}</td><td>{result['want']}</td>"
                    f"<td>{escape('; '.join(result['problems'])) or 'ok'}</td>"
                    f"<td><pre>{escape(result['opl'].strip())}</pre></td></tr>")
    if rows:
        head = "<th>#</th><th>Druh</th><th>Hlášení</th><th>Očekáváno</th><th>Výsledek</th><th>Model</th>"
        parts.append(f"<p>Testy</p>\n{table(head, rows)}")
    parts.append("</details>")
    return "\n".join(parts)
