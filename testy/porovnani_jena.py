"""pySHACL proti Apache Jena: stejné RDF a stejné tvary musí dát stejné výsledky

Modely: OPCloud (oba profily), neplatné modely, ukázková sada domeny/knihovna.yaml a zápis pro každou šablonu
Jena je ve složce nastroje/ (Java 17 a Jena 5.2.0, v repozitáři není), bez ní se srovnání přeskočí

Použití:
python testy/porovnani_jena.py [--jen-pripady | --jen-domena]
--jen-pripady   bez modelů OPCloudu
--jen-domena    jen doménové sady
"""

from __future__ import annotations
import os
import subprocess
import sys
import tempfile
import time
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass
from pathlib import Path
import yaml
from pyshacl import validate as shacl_validate
from rdflib import BNode, Graph, Literal, Namespace
from spolecne import REFERENCES, ROOT, TESTS, invalid_models
from pripady_sablon import all_in_one, template_cases
from opmvalid import domena, parser, rdf, validate

SH = Namespace("http://www.w3.org/ns/shacl#")
SAMPLE = ROOT / "domeny" / "knihovna.yaml"
JAVA = ROOT / "nastroje" / "jdk-17.0.21+9-jre" / "bin" / "java.exe"
JENA = ROOT / "nastroje" / "apache-jena-5.2.0" / "lib"
MOST_PROCESSES = 8


@dataclass
class Job:
    """Jeden model pro obě knihovny"""
    label: str
    text: str
    profile: str = "iso"
    humans: set[str] | None = None
    domain: str | None = None       # soubor doménové sady
    shapes: str = ""        # soubor s tvary pro Jenu
    data: str = ""      # soubor s RDF pro Jenu
    folder: Path | None = None


# modely

def norm_jobs(references: bool) -> list[Job]:
    jobs = []
    if references:
        for profile in ("opcloud", "iso"):
            for file in REFERENCES:
                jobs.append(Job(f"reference {file.stem} ({profile})", file.read_text(encoding="utf-8"), profile))
    for number, case in enumerate(invalid_models()[0], start=1):
        label = f"case {number:2} {', '.join(sorted(case.codes)) or '-'}"
        jobs.append(Job(label, case.text, case.profile, case.humans))
    return jobs


def sample_jobs() -> list[Job]:
    """Ukázková sada: ukázkové modely, testy pravidel a svědek"""
    sample = domena.load(SAMPLE)
    jobs = []
    for name in ("ukazka_platny.opl", "ukazka_chybny.opl"):
        jobs.append(Job(f"knihovna on {name}", (TESTS / name).read_text(encoding="utf-8")))
    for rule in sample.rules:
        for number, test in enumerate(rule.tests, start=1):
            humans = None if test.get("humans") is None else set(test["humans"])
            jobs.append(Job(f"knihovna {rule.id} test {number}", test.get("ok") or test["fail"], humans=humans))
    if sample.witness:
        jobs.append(Job("knihovna witness", sample.witness))
    for job in jobs:
        job.domain = str(SAMPLE)
    return jobs


def template_jobs(folder: Path) -> list[Job]:
    """Všechny šablony v jedné sadě, na modelech všech šablon"""
    cases = template_cases()
    file = folder / "sablony.yaml"
    file.write_text(yaml.safe_dump(all_in_one(cases), sort_keys=False, allow_unicode=True), encoding="utf-8")
    jobs = []
    for case in cases:
        for number, model in enumerate(case.models, start=1):
            label = f"templates, sablony.txt:{case.line} model {number}"
            jobs.append(Job(label, model.text, model.profile, model.humans, str(file)))
    return jobs


def write_shapes(jobs: list[Job], folder: Path) -> None:
    """Soubory s tvary (norma, u sad norma i sada)"""
    for number, job in enumerate(jobs):
        name = "norm" if job.domain is None else Path(job.domain).stem
        job.shapes = f"shapes_{name}_{job.profile}.ttl"
        job.data = f"data_{number}.ttl"
        job.folder = folder
        file = folder / job.shapes
        if file.exists():
            continue
        if job.domain is None:
            validate.shapes(job.profile)[0].serialize(file, format="turtle")
        else:
            file.write_text(domena.export_text([domena.load(job.domain)], job.profile), encoding="utf-8")


# srovnání

def compare(job: Job) -> tuple[str, set, set]:
    """(model, výsledky pySHACL, výsledky Jeny)"""
    sets = [domena.load(job.domain)] if job.domain else []
    shapes, ontology, _ = validate.shapes_for(job.profile, sets)
    model = rdf.convert(parser.read(job.text), job.humans)
    _, report, _ = shacl_validate(model, shacl_graph=shapes, ont_graph=ontology, inference="none",
                                  allow_warnings=True)
    everything = Graph()
    for triple in [*model, *ontology]:
        everything.add(triple)
    everything.serialize(job.folder / job.data, format="turtle")
    return job.label, results_of(report), results_of(run_jena(job))


def run_jena(job: Job) -> Graph:
    run = subprocess.run([str(JAVA), "-cp", f"{JENA.as_posix()}/*", "shacl.shacl", "validate",
                          "--shapes", job.shapes, "--data", job.data],
                         cwd=job.folder, capture_output=True, text=True, encoding="utf-8")
    if run.returncode not in (0, 1) or not run.stdout.strip():
        raise RuntimeError(run.stderr[-2000:])
    return Graph().parse(data=run.stdout, format="turtle")


def results_of(report: Graph) -> set[tuple]:
    """Výsledky jako (uzel, hodnota, závažnost, druh omezení, tvar), prázdné uzly se neporovnávají"""
    results = set()
    for result in report.objects(None, SH.result):
        shape = report.value(result, SH.sourceShape)
        results.add((
            str(report.value(result, SH.focusNode)),
            value_text(report.value(result, SH.value)),
            str(report.value(result, SH.resultSeverity)),
            str(report.value(result, SH.sourceConstraintComponent)),
            "bnode" if isinstance(shape, BNode) else str(shape),
        ))
    return results


def value_text(value) -> str | None:
    """Číslo na jednom zápisu nezávisí (1, 1.0)"""
    if isinstance(value, BNode):
        return None
    if isinstance(value, Literal) and not isinstance(value.value, (str, type(None))):
        try:
            return repr(float(value.value))
        except TypeError:
            return str(value.value)
    return str(value)


def main() -> int:
    if not JAVA.exists() or not JENA.is_dir():
        print("Apache Jena is not in the folder nastroje/ (Java 17 and Jena 5.2.0, see README): comparison skipped")
        return 0
    start = time.perf_counter()
    different = compared = 0
    with tempfile.TemporaryDirectory(prefix="opmjena_") as name:
        folder = Path(name)
        jobs = [] if "--jen-domena" in sys.argv else norm_jobs(references="--jen-pripady" not in sys.argv)
        jobs += sample_jobs() + template_jobs(folder)
        write_shapes(jobs, folder)
        with ProcessPoolExecutor(min(MOST_PROCESSES, os.cpu_count() or 4)) as pool:
            for label, ours, theirs in pool.map(compare, jobs):
                compared += len(ours)
                different += ours != theirs
                print(f"{'ok ' if ours == theirs else 'BAD'} {label}: pySHACL {len(ours)}, Jena {len(theirs)}")
                for result in sorted(ours - theirs, key=str):
                    print(f"      only pySHACL: {result}")
                for result in sorted(theirs - ours, key=str):
                    print(f"      only Jena:    {result}")
    print(f"models {len(jobs)}, same {len(jobs) - different}, different {different}; results compared {compared}; "
          f"{time.perf_counter() - start:.0f} s")
    return 1 if different else 0


if __name__ == "__main__":
    sys.exit(main())
