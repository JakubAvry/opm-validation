"""Převod do RDF: všechny modely OPCloudu a platné věty se převedou bez chyby

Každý použitý pojem opm: (z převodu i z tvarů) musí být v ontologie.ttl
Chyba převodu se má nahlásit (INTERNAL), ne shodit validátor

Použití:
python testy/test_rdf.py
"""

from __future__ import annotations
import sys
from rdflib import RDF, Graph, URIRef
from spolecne import REFERENCES, Results, invalid_models, valid_sentences
from opmvalid import config, parser, rdf, validate

USED = set()        # pojmy opm: ze všech převodů

# věta -> co z ní musí být v RDF (stavy změny, nebo dvojice specializace a obecná věc)
CHANGES = {
    "Printing changes Paper from blank to printed.": {"from blank", "to printed"},
    "Printing changes Paper from blank.": {"from blank"},
    "Printing changes Paper to printed.": {"to printed"},
    "Printing changes Paper to state printed.": {"to printed"},
    "Printing changes Paper from blank to any other state.": {"from blank"},
    "Printing changes Paper from any other state to printed.": {"to printed"},
    "Printing changes Paper from blank or used to printed.": {"from blank", "from used", "to printed"},
    "Printing changes Paper from blank to exactly one of printed or torn.": {"from blank", "to printed", "to torn"},
}
GENERALS = {
    "Car is a Vehicle.": {("Car", "Vehicle")},
    "Car and Truck are Vehicles.\nVehicle is physical.": {("Car", "Vehicle"), ("Truck", "Vehicle")},
    "Vehicle can be either Car or Truck.": {("Car", "Vehicle"), ("Truck", "Vehicle")},
    "Vehicle can be one of Car, Truck, or Bus.": {("Car", "Vehicle"), ("Truck", "Vehicle"), ("Bus", "Vehicle")},
}

# věta se zápornou podmínkou -> vazba musí být NegationLink
NEGATIONS = [
    "Printing occurs if Paper does not exist, otherwise Printing is skipped.",
    "Printing requires that Paper does not exist, otherwise Printing is skipped.",
    "If Paper does not exist then Printing occurs, otherwise bypass Printing.",
    "Clerk handles Printing if Clerk does not exist, else Printing is skipped.",
]
# různá jména, která by bez rozlišení měla stejnou adresu
SIMILAR = "Order_Checking affects Order.\nOrder Checking affects Order.\nDoor can be zavřený or zavřené."


def convert(text: str, humans: set | None = None) -> tuple:
    """(graf, nepřevedené věty)"""
    graph = rdf.convert(parser.read(text), humans)
    USED.update(graph.predicates(), graph.objects(None, RDF.type))
    failed = [f"{graph.value(sentence, rdf.OPM.text)} ({reason})"
              for sentence, reason in graph.subject_objects(rdf.OPM.unconverted)]
    return graph, failed


def check_references(results: Results) -> None:
    for file in REFERENCES:
        graph, failed = convert(file.read_text(encoding="utf-8"))
        results.expect(f"{file.name}: {len(graph)} triples", not failed, failed)


def check_sentences(results: Results) -> None:
    """Každá věta se přečte a přidá něco kromě uzlu věty"""
    empty_model = set(rdf.convert(parser.read("")))
    wrong = []
    sentences = valid_sentences()
    for sentence in sentences:
        read = parser.read(sentence.text).sentences
        graph, failed = convert(sentence.text)
        own = [triple for triple in graph if triple not in empty_model and triple[0] != rdf.M["s1_1"]]
        if failed or not own or len(read) != 1 or not read[0].ok:
            wrong.append((sentence.text, failed))
    results.expect(f"{len(sentences)} valid sentences converted", not wrong, wrong)


def check_meaning(results: Results) -> None:
    """Stavy změny, směr generalizace, záporné podmínky a podobná jména"""
    def name(node) -> str:
        return str(graph.value(node, rdf.OPM.name))

    for text, expected in CHANGES.items():
        graph, _ = convert(text)
        states = {f"from {name(state)}" for state in graph.objects(None, rdf.OPM.fromState)}
        states |= {f"to {name(state)}" for state in graph.objects(None, rdf.OPM.toState)}
        results.expect(text, states == expected, states)
    for text, expected in GENERALS.items():
        graph, _ = convert(text)
        pairs = {(name(special), name(general)) for special, general in graph.subject_objects(rdf.OPM.specializes)}
        results.expect(text.splitlines()[0], pairs == expected, pairs)
    for text in NEGATIONS:
        graph, _ = convert(text)
        links = list(graph.subjects(RDF.type, rdf.OPM.NegationLink))
        results.expect(text, len(links) == 1, links)
    graph, _ = convert(SIMILAR)
    named = {name(node) for node in graph.subjects(rdf.OPM.name, None)}
    nodes = set(graph.subjects(rdf.OPM.name, None))
    results.expect("similar names are different nodes", len(named) == len(nodes) == 6, sorted(named))


def check_ontology(results: Results) -> None:
    for case in invalid_models()[0]:
        convert(case.text, case.humans)
    shapes = Graph().parse(config.HERE / "tvary.ttl")
    for triple in shapes:
        USED.update(triple)
    used = {term for term in USED if isinstance(term, URIRef) and term.startswith(config.OPM_NS)}
    declared = set(Graph().parse(config.ONTOLOGY).subjects(RDF.type, None))
    results.expect(f"{len(used)} classes and properties declared in the ontology", used <= declared, used - declared)


def check_internal_error(results: Results) -> None:
    """Věta, na které převod spadne, se nahlásí a ostatní se zkontrolují"""
    original = rdf.Builder.invocation

    def broken(self, tree):
        raise ValueError("test")

    rdf.Builder.invocation = broken
    try:
        report = validate.check("Brewing consumes Leaf.\nHeating yields Steam.\nBrewing invokes Serving.\n")
    finally:
        rdf.Builder.invocation = original
    errors = {(entry["code"], entry["line"]) for entry in report["entries"] if entry["severity"] == "E"}
    # chybějící výstup Brewing se nehlásí, může být ve větě, která spadla
    results.expect("a defect of the converter is reported", errors == {("INTERNAL", 3), ("OPM-8-008", 2)}, errors)


def main() -> int:
    results = Results()
    check_references(results)
    check_sentences(results)
    check_meaning(results)
    check_ontology(results)
    check_internal_error(results)
    return results.finish()


if __name__ == "__main__":
    sys.exit(main())
