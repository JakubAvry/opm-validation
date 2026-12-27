"""Výběr doménového pravidla jako vzor: omezení SHACL core nebo trojice SPARQL

- ve SPARQL není vnořený SELECT ani NOT EXISTS uvnitř NOT EXISTS
- pomocné proměnné mají jméno podle věci (?this -> ?this_name)
- vazby se dědí od obecné věci, vlastnosti a části i od třídy (ISO 10.3.4.2)
"""

from __future__ import annotations
from .vocabulary import CLASS, FEATURE_ROLES, LINK_CLASS, LINK_PATTERN, MARKS, ROLE

# věc, obecné věci, třídy
ANCESTORS = "(opm:specializes|opm:instanceOf)*"
UP = "[ sh:zeroOrMorePath [ sh:alternativePath ( opm:specializes opm:instanceOf ) ] ]"
DOWN = "[ sh:zeroOrMorePath [ sh:alternativePath ( opm:hasSpecialization opm:hasInstance ) ] ]"
PARTS = f"( {UP} opm:hasPart )"


# zápis SHACL

def literal(text: str) -> str:
    """Text v uvozovkách pro Turtle a SPARQL"""
    text = text.replace("\\", "\\\\").replace('"', '\\"')
    return '"' + text.replace("\n", "\\n").replace("\r", "\\r") + '"'


def long_literal(text: str) -> str:
    """Text na víc řádků (dotaz SPARQL)"""
    text = text.replace("\\", "\\\\").replace('"""', '\\"\\"\\"')
    return f'"""{text}"""'


def literals(names, separator: str = " ") -> str:
    return separator.join(literal(name) for name in names)


def whole(pattern: str) -> str:
    """Regulární výraz na celé jméno"""
    return f"^(?:{pattern})$"


def inverse(path: str) -> str:
    return f"[ sh:inversePath {path} ]"


def prop(path: str, *constraints: str) -> str:
    return f"sh:property [ sh:path {path} ; {' ; '.join(constraints)} ]"


def has_value(path: str, value: str) -> str:
    return prop(path, f"sh:hasValue {value}")


def some_value(path: str, shape: str, least: int = 1) -> str:
    """Aspoň least hodnot cesty splňuje tvar"""
    return prop(path, f"sh:qualifiedValueShape [ {shape} ]", f"sh:qualifiedMinCount {least}")


def one_of(path: str, names) -> str:
    """Aspoň jedna hodnota cesty je jedno ze jmen"""
    return some_value(path, f"sh:in ( {literals(names)} )")


def query_constraint(query: str) -> str:
    return f"sh:sparql [ sh:prefixes opms:prefixes ; sh:select {literal(query)} ]"


def class_of(selector: dict) -> str:
    if selector["kind"] == "link":
        return "opm:" + LINK_CLASS[selector["link"]]
    return CLASS[selector["kind"]]


def role_path(kind: str, link: str) -> str:
    """Cesta SHACL k věcem na druhém konci vazby (i vazby obecné věci)"""
    roles = [f"opm:{role}" for role in ROLE[link]]
    if kind == "process":
        roles = [inverse(role) for role in roles]
    path = roles[0]
    if len(roles) > 1:
        path = f"[ sh:alternativePath ( {' '.join(roles)} ) ]"
    return f"( [ sh:zeroOrMorePath opm:specializes ] {path} )"


# výběr v SHACL Core

def core(selector: dict) -> list[str]:
    """Omezení, která splňuje právě věc z výběru (bez její třídy)"""
    return [
        *core_name(selector),
        *core_opd(selector),
        *core_properties(selector),
        *core_state(selector),
        *core_relations(selector),
        *core_place(selector),
        *core_whole(selector),
        *core_in(selector),
        *core_conditions(selector),
        *core_link(selector),
    ]


def core_node(selector: dict) -> str:
    """Omezení i s třídou, na jednom řádku"""
    return " ; ".join([f"sh:class {class_of(selector)}", *core(selector)])


def core_name(selector: dict) -> list[str]:
    path = "opm:label" if selector["kind"] == "opd" else "opm:name"
    out = []
    if "name" in selector:
        out.append(prop(path, "sh:minCount 1", f"sh:in ( {literals(selector['name'])} )"))
    if "name_matches" in selector:
        out.append(prop(path, "sh:minCount 1", f"sh:pattern {literal(whole(selector['name_matches']))}"))
    return out


def core_opd(selector: dict) -> list[str]:
    """OPD bez rozkladu (leaf) a OPD, které vzniklo rozkladem (refinement)"""
    out = []
    if "leaf" in selector:
        out.append(prop(inverse("opm:parentOPD"), "sh:maxCount 0" if selector["leaf"] else "sh:minCount 1"))
    if "refinement" in selector:
        ways = []
        if selector["refinement"] in ("in-zooming", "any"):
            ways.append(prop(inverse("opm:childOPD"), "sh:minCount 1"))
        for kind in refinement_kinds(selector):
            ways.append(some_value(inverse("opm:child"), has_value("opm:kind", literal(kind))))
        out.append(f"sh:or ( {' '.join(f'[ {way} ]' for way in ways)} )")
    return out


def refinement_kinds(selector: dict) -> tuple:
    if selector["refinement"] == "any":
        return "in-zooming", "unfolding"
    return (selector["refinement"],)


def core_properties(selector: dict) -> list[str]:
    out = []
    for key in ("essence", "affiliation"):
        if key in selector:
            out.append(has_value(f"opm:{key}", literal(selector[key])))
    if "human" in selector:
        out.append(has_value("opm:isHuman", "true" if selector["human"] else "false"))
    return out


def core_state(selector: dict) -> list[str]:
    if selector["kind"] != "state":
        return []
    out = [has_value("opm:declared", "true")]
    for mark, name in MARKS.items():
        if mark in selector:
            marked = has_value(f"opm:{name}", "true")
            out.append(marked if selector[mark] else f"sh:not [ {marked} ]")
    if "of" in selector:
        out.append(prop("opm:stateOf", "sh:minCount 1", f"sh:node [ {core_node(selector['of'])} ]"))
    return out


def core_relations(selector: dict) -> list[str]:
    paths = {
        "is_a": "( [ sh:zeroOrMorePath opm:specializes ] opm:name )",
        "instance_of": "( opm:instanceOf [ sh:zeroOrMorePath opm:specializes ] opm:name )",
        "subprocess_of": "( opm:subprocessOf opm:name )",
    }
    return [one_of(path, selector[key]) for key, path in paths.items() if key in selector]


def core_place(selector: dict) -> list[str]:
    """Pořadí v rozkladu procesu a role vlastnosti (výsledek dotazu = věc do výběru nepatří)"""
    out = []
    if "position" in selector:
        sign = "<" if selector["position"] == "first" else ">"
        out.append(prop("opm:subprocessOf", "sh:minCount 1"))
        out.append(query_constraint(
            "SELECT $this WHERE { $this opm:subprocessOf ?z ; opm:stepOrder ?o . "
            f"?x opm:subprocessOf ?z ; opm:stepOrder ?xo . FILTER (?xo {sign} ?o) }}"))
    if "parallel" in selector:
        same_step = ("$this opm:subprocessOf ?z ; opm:stepOrder ?o . ?x opm:subprocessOf ?z ; opm:stepOrder ?o . "
                     "FILTER (?x != $this)")
        if selector["parallel"]:
            same_step = f"FILTER NOT EXISTS {{ {same_step} }}"
        out.append(query_constraint(f"SELECT $this WHERE {{ {same_step} }}"))
    if "feature" in selector:
        role = selector["feature"]
        if role in (True, False):
            out.append(prop(inverse("opm:hasFeature"), "sh:minCount 1" if role else "sh:maxCount 0"))
        else:
            out.append(some_value(inverse("opm:target"), has_value("opm:featureRole", literal(role))))
    return out


def core_whole(selector: dict) -> list[str]:
    """Celek nebo nositel vlastnosti je daná věc, věc pod ní nebo nad ní"""
    out = []
    for key, step in (("part_of", inverse("opm:hasPart")), ("feature_of", "opm:featureOf")):
        if key in selector:
            up = one_of(f"( {step} {UP} opm:name )", selector[key])
            down = one_of(f"( {step} {DOWN} opm:name )", selector[key])
            out.append(f"sh:or ( [ {up} ] [ {down} ] )")
    return out


def core_in(selector: dict) -> list[str]:
    if "in" not in selector:
        return []
    path = "opm:inOPD" if selector["kind"] == "link" else "opm:shownIn"
    if selector["in"] == ("leaf",):
        return [some_value(path, prop(inverse("opm:parentOPD"), "sh:maxCount 0"))]
    return [one_of(f"( {path} opm:label )", selector["in"])]


def core_conditions(selector: dict) -> list[str]:
    out = []
    if "has" in selector:
        out.append(core_condition(selector["has"], selector["kind"]))
    if "has_not" in selector:
        out.append(f"sh:not [ {core_condition(selector['has_not'], selector['kind'])} ]")
    return out


def core_condition(condition: dict, kind: str) -> str:
    if "consists_of" in condition:
        return some_value(PARTS, core_node(condition["consists_of"]), condition["min"])
    if condition.get("link") in ROLE:
        path = role_path(kind, condition["link"])
        if "with" in condition:
            return some_value(path, core_node(condition["with"]), condition["min"])
        return prop(path, f"sh:minCount {condition['min']}")
    # ostatní v core nejdou
    return query_constraint(f"SELECT $this WHERE {{ FILTER NOT EXISTS {{ {meets(condition, kind, 'this')} }} }}")


def core_link(selector: dict) -> list[str]:
    """Konce, stav a modifikátor vazby"""
    out = []
    for end in ("object", "process"):
        if end in selector:
            out.append(prop(f"opm:{end}", "sh:minCount 1", f"sh:node [ {core_node(selector[end])} ]"))
    if "state" in selector:
        path = "[ sh:alternativePath ( opm:state opm:fromState opm:toState ) ]"
        out.append(some_value(path, prop("opm:name", f"sh:in ( {literals(selector['state'])} )")))
    if selector.get("modifier") == "none":
        out.append(prop("opm:modifier", "sh:maxCount 0"))
    elif "modifier" in selector:
        out.append(has_value("opm:modifier", literal(selector["modifier"])))
    return out


# výběr ve SPARQL

def sparql(selector: dict, var: str) -> list[str]:
    """Trojice a filtry, které splňuje věc ?var z výběru (kromě vazeb)"""
    return [
        f"?{var} a {class_of(selector)} .",
        *sparql_state(selector, var),
        *sparql_name_and_opd(selector, var),
        *sparql_properties(selector, var),
        *sparql_relations(selector, var),
        *sparql_place(selector, var),
        *sparql_whole(selector, var),
        *sparql_in(selector, var),
        *sparql_conditions(selector, var),
    ]


def is_in(value: str, names) -> str:
    return f"FILTER ({value} IN ({literals(names, ', ')}))"


def without(pattern: str, var: str) -> str:
    """Vzor, který přidává ?var, neplatí"""
    return f"OPTIONAL {{ {pattern} }} FILTER (!BOUND(?{var}))"


def different(variables: list[str]) -> list[str]:
    """Každé dvě proměnné mají jinou hodnotu"""
    filters = []
    for i, one in enumerate(variables):
        for other in variables[i + 1:]:
            filters.append(f"FILTER (?{one} != ?{other})")
    return filters


def sparql_state(selector: dict, var: str) -> list[str]:
    if selector["kind"] != "state":
        return []
    out = [f"?{var} opm:declared true ."]
    for mark, name in MARKS.items():
        if mark not in selector:
            continue
        if selector[mark]:
            out.append(f"?{var} opm:{name} true .")
        else:
            found = f"{var}_{mark}"
            out.append(without(f"?{var} opm:{name} ?{found} FILTER (?{found} = true)", found))
    if "of" in selector:
        out.append(f"?{var} opm:stateOf ?{var}_of .")
        out += sparql(selector["of"], f"{var}_of")
    return out


def sparql_name_and_opd(selector: dict, var: str) -> list[str]:
    out = []
    if "name" in selector or "name_matches" in selector:
        name = "opm:label" if selector["kind"] == "opd" else "opm:name"
        out.append(f"?{var} {name} ?{var}_name .")
    if "leaf" in selector:
        child = f"?{var}_sub opm:parentOPD ?{var}"
        out.append(without(child, f"{var}_sub") if selector["leaf"] else f"{child} .")
    if "refinement" in selector:
        ways = []
        if selector["refinement"] in ("in-zooming", "any"):
            ways.append(f"{{ ?{var}_made opm:childOPD ?{var} }}")
        kinds = is_in(f"?{var}_how", refinement_kinds(selector))
        ways.append(f"{{ ?{var}_made opm:child ?{var} ; opm:kind ?{var}_how . {kinds} }}")
        out.append(f"FILTER EXISTS {{ {' UNION '.join(ways)} }}")
    if "name" in selector:
        out.append(is_in(f"?{var}_name", selector["name"]))
    if "name_matches" in selector:
        out.append(f"FILTER (REGEX(?{var}_name, {literal(whole(selector['name_matches']))}))")
    return out


def sparql_properties(selector: dict, var: str) -> list[str]:
    out = []
    for key in ("essence", "affiliation"):
        if key in selector:
            out.append(f"?{var} opm:{key} {literal(selector[key])} .")
    if "human" in selector:
        out.append(f"?{var} opm:isHuman {'true' if selector['human'] else 'false'} .")
    return out


def sparql_relations(selector: dict, var: str) -> list[str]:
    out = []
    for key, path, found in (("is_a", "opm:specializes*", f"?{var}_isa"),
                             ("instance_of", "opm:instanceOf/opm:specializes*", f"?{var}_cls"),
                             ("subprocess_of", "opm:subprocessOf", f"?{var}_zoomed")):
        if key in selector:
            out.append(f"?{var} {path} {found} . {found} opm:name {found}_name .")
            out.append(is_in(f"{found}_name", selector[key]))
    return out


def sparql_place(selector: dict, var: str) -> list[str]:
    """Pořadí v rozkladu procesu a role vlastnosti"""
    out = []
    if "position" in selector:
        sign = "<" if selector["position"] == "first" else ">"
        other = (f"?{var}_px opm:subprocessOf ?{var}_pz ; opm:stepOrder ?{var}_pxo . "
                 f"FILTER (?{var}_pxo {sign} ?{var}_po)")
        out.append(f"?{var} opm:subprocessOf ?{var}_pz ; opm:stepOrder ?{var}_po . {without(other, f'{var}_px')}")
    if "parallel" in selector:
        same_step = (f"?{var} opm:subprocessOf ?{var}_qz ; opm:stepOrder ?{var}_qo . "
                     f"?{var}_qx opm:subprocessOf ?{var}_qz ; opm:stepOrder ?{var}_qo . FILTER (?{var}_qx != ?{var})")
        if selector["parallel"]:
            out.append(f"FILTER EXISTS {{ {same_step} }}")
        else:
            out.append(without(same_step, f"{var}_qx"))
    if "feature" in selector:
        role = selector["feature"]
        if role is True:
            out.append(f"?{var}_fe opm:hasFeature ?{var} .")
        elif role is False:
            out.append(without(f"?{var}_fe opm:hasFeature ?{var}", f"{var}_fe"))
        else:
            out.append(f"?{var}_fe opm:target ?{var} ; opm:featureRole {literal(role)} .")
    return out


def sparql_whole(selector: dict, var: str) -> list[str]:
    """Celek nebo nositel vlastnosti ?var_w je daná věc ?var_x, věc pod ní nebo nad ní"""
    out = []
    for key, step in (("part_of", f"?{var}_w opm:hasPart ?{var} ."),
                      ("feature_of", f"?{var} opm:featureOf ?{var}_w .")):
        if key in selector:
            out.append(step)
            out.append(f"?{var}_x opm:name ?{var}_x_name .")
            out.append(is_in(f"?{var}_x_name", selector[key]))
            out.append(f"{{ ?{var}_w {ANCESTORS} ?{var}_x }} UNION {{ ?{var}_x {ANCESTORS} ?{var}_w }}")
    return out


def sparql_in(selector: dict, var: str) -> list[str]:
    if "in" not in selector:
        return []
    path = "opm:inOPD" if selector["kind"] == "link" else "opm:shownIn"
    out = [f"?{var} {path} ?{var}_opd ."]
    if selector["in"] == ("leaf",):
        out.append(without(f"?{var}_sub opm:parentOPD ?{var}_opd", f"{var}_sub"))
    else:
        out.append(f"?{var}_opd opm:label ?{var}_label .")
        out.append(is_in(f"?{var}_label", selector["in"]))
    return out


def sparql_conditions(selector: dict, var: str) -> list[str]:
    out = []
    if "has" in selector:
        out.append(f"FILTER EXISTS {{ {meets(selector['has'], selector['kind'], var)} }}")
    if "has_not" in selector:
        out.append(f"FILTER NOT EXISTS {{ {meets(selector['has_not'], selector['kind'], var)} }}")
    return out


# podmínky a vztahy věci ?var ve SPARQL

def meets(condition: dict, kind: str, var: str) -> str:
    """?var splňuje podmínku (has)"""
    if "link" in condition:
        return meets_link(condition, kind, var)
    if "consists_of" in condition:
        return meets_parts(condition, var)
    for key, role in FEATURE_ROLES.items():
        if key in condition:
            features = [features_of(var, f"{var}_c{i}", name, role) for i, name in enumerate(condition[key])]
            return " ".join(features)
    return meets_states(condition, var)


def meets_link(condition: dict, kind: str, var: str) -> str:
    """Aspoň min různých věcí na druhém konci vazby"""
    others = [f"{var}_h{i}" for i in range(condition["min"])]
    out = []
    for other in others:
        out.append(linked(kind, condition["link"], var, other, other))
        if "with" in condition:
            out += sparql(condition["with"], other)
    return " ".join(out + different(others))


def meets_parts(condition: dict, var: str) -> str:
    parts = [f"{var}_c{i}" for i in range(condition["min"])]
    out = []
    for part in parts:
        out.append(parts_of(var, part))
        out += sparql(condition["consists_of"], part)
    return " ".join(out + different(parts))


def meets_states(condition: dict, var: str) -> str:
    if "state_marked" in condition:
        state = f"{var}_c0"
        return f"{states_of(var, state)} ?{state} opm:{MARKS[condition['state_marked']]} true ."
    out = []
    if "states" in condition:
        for i, name in enumerate(condition["states"]):
            out.append(f"{states_of(var, f'{var}_c{i}')} ?{var}_c{i} opm:name {literal(name)} .")
        return " ".join(out)
    states = [f"{var}_c{i}" for i in range(condition["states_min"])]
    for state in states:
        out.append(f"{states_of(var, state)} ?{state} opm:name ?{state}_n .")
    return " ".join(out + different([f"{state}_n" for state in states]))


def linked(kind: str, link: str, var: str, other: str, helper: str) -> str:
    """?var nebo jeho obecná věc má vazbu link s ?other (helper = začátek jmen pomocných proměnných)"""
    one = f"?{helper}_g"
    if link not in ROLE:
        found = LINK_PATTERN[(kind, link)].format(link=f"?{helper}_l", one=one, other=f"?{other}")
    else:
        path = "|".join(f"opm:{role}" for role in ROLE[link])
        if len(ROLE[link]) > 1:
            path = f"({path})"
        found = f"?{other} {path} {one} ." if kind == "process" else f"{one} {path} ?{other} ."
    return f"?{var} opm:specializes* {one} . {found}"


def features_of(var: str, feature: str, name: str, role: str | None) -> str:
    """?feature je vlastnost ?var se jménem name (role = attribute, operation nebo None)"""
    owner = f"?{feature}_x"
    found = (f"?{var} {ANCESTORS} {owner} . {owner} opm:hasFeature ?{feature} . "
             f"?{feature} opm:featureName {literal(name)} .")
    if role:
        found += f" ?{feature}_l opm:source {owner} ; opm:target ?{feature} ; opm:featureRole {literal(role)} ."
    return found


def parts_of(var: str, part: str) -> str:
    """?part je část ?var"""
    return f"?{var} {ANCESTORS} ?{part}_x . ?{part}_x opm:hasPart ?{part} ."


def states_of(var: str, state: str) -> str:
    """?state je stav ?var

    Atribut má i hodnoty stejně pojmenovaného atributu obecných věcí a tříd nositele, stavy objektu se nedědí
    """
    return (f"{{ ?{state} opm:stateOf ?{var} ; opm:declared true . }} UNION "
            f"{{ ?{var} opm:featureOf ?{state}_x ; opm:featureName ?{state}_f . "
            f"?{state}_x (opm:specializes|opm:instanceOf)+ ?{state}_a . "
            f"?{state}_af opm:featureOf ?{state}_a ; opm:featureName ?{state}_f . "
            f"?{state} opm:stateOf ?{state}_af ; opm:declared true . }}")
