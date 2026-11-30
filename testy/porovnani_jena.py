"""pySHACL and Apache Jena SHACL on the same RDF and the same shapes: the references, the invalid models of
testy/vety_neplatne.txt and the domain rule sets (the example set, every template); the results are compared as
sets (focus node, value, severity, constraint component, shape).

Jena: nastroje/ (Java 17 and Jena 5.2.0, not in the repository); each model runs in its own process.

Usage (in the repository root): python testy/porovnani_jena.py [--jen-pripady | --jen-domena]
"""
from __future__ import annotations

import os
import subprocess
import sys
import tempfile
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import yaml
from pyshacl import validate as shacl_validate
from rdflib import RDF, BNode, Graph, Literal, Namespace

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "testy"))
from opmvalid import domena, parser, rdf, validate  # noqa: E402
from pripady_sablon import all_in_one, humans_of, model_text, template_cases  # noqa: E402
from test_neplatne import cases  # noqa: E402

SAMPLE = ROOT / "domeny" / "knihovna.yaml"

SH = Namespace("http://www.w3.org/ns/shacl#")
JAVA = ROOT / "nastroje" / "jdk-17.0.21+9-jre" / "bin" / "java.exe"
JENA_LIB = (ROOT / "nastroje" / "apache-jena-5.2.0" / "lib").as_posix() + "/*"
REFERENCE = ROOT / "testy" / "reference"   # OPCloud reference models


def key_set(report: Graph) -> set:
    out = set()
    for r in report.objects(None, SH.result):       # the results of the report (pySHACL nests more in sh:detail)
        value = report.value(r, SH.value)
        if isinstance(value, Literal) and value.value is not None and not isinstance(value.value, str):
            value = repr(float(value.value)) if isinstance(value.value, (int, float)) or hasattr(value.value, "as_tuple") \
                else str(value.value)
        shape = report.value(r, SH.sourceShape)
        out.add((str(report.value(r, SH.focusNode)), None if isinstance(value, BNode) else str(value),
                 str(report.value(r, SH.resultSeverity)), str(report.value(r, SH.sourceConstraintComponent)),
                 "bnode" if isinstance(shape, BNode) else str(shape)))
    return out


def jena(tmp: Path, shapes_file: str, data_file: str) -> Graph:
    run = subprocess.run([str(JAVA), "-cp", JENA_LIB, "shacl.shacl", "validate", "--shapes", shapes_file,
                          "--data", data_file], cwd=tmp, capture_output=True, text=True, encoding="utf-8")
    if run.returncode not in (0, 1) or not run.stdout.strip():
        raise RuntimeError(run.stderr[-2000:])
    return Graph().parse(data=run.stdout, format="turtle")


def models(only_cases: bool) -> list:
    out = []
    if not only_cases:
        for profile in ("opcloud", "iso"):
            for f in sorted(REFERENCE.glob("case*.opl")):
                out.append((f"reference {f.stem} ({profile})", f.read_text(encoding="utf-8"), profile, None))
    explained = {}
    for n, c in enumerate(cases((ROOT / "testy" / "vety_neplatne.txt").read_text(encoding="utf-8"), explained), 1):
        humans = set(c["opts"]["humans"].split(",")) if "humans" in c["opts"] else None
        label = f"case {n:2} {', '.join(sorted(c['codes'])) or '-'}"
        out.append((label, "\n".join(c["lines"]), c["opts"].get("profile", "iso"), humans))
    return out


def domain_models(tmp: Path) -> list:
    """(label, text, profile, humans, set): the example set and one set with every template."""
    sample, out = domena.load(SAMPLE), []
    for name in ("ukazka_platny.opl", "ukazka_chybny.opl"):
        out.append((f"knihovna on {name}", (ROOT / "testy" / name).read_text(encoding="utf-8"), "iso", None, sample))
    for r in sample.rules:
        for j, t in enumerate(r.tests, 1):
            out.append((f"knihovna {r.id} test {j}", t.get("ok") or t.get("fail"), "iso",
                        set(t["humans"]) if t.get("humans") is not None else None, sample))
    if sample.witness:
        out.append(("knihovna witness", sample.witness, "iso", None, sample))
    found = template_cases()
    folder = tmp / "sets"
    folder.mkdir()
    (folder / "sablony.yaml").write_text(yaml.safe_dump(all_in_one(found), sort_keys=False, allow_unicode=True),
                                         encoding="utf-8")
    every = domena.load(folder / "sablony.yaml")
    for c in found:
        for j, m in enumerate(c["models"], 1):
            out.append((f"templates, sablony.txt:{c['line']} model {j}", model_text(m),
                        m["opts"].get("profile", "iso"), humans_of(m), every))
    return out


def compare_one(job: tuple) -> tuple:
    """One model in both engines (runs in a worker process): (label, results of pySHACL, results of Jena)."""
    label, text, profile, humans, set_path, tmp, n, shapes_file = job
    sets = [domena.load(set_path)] if set_path else []
    shape_graph, onto, _ = validate.shapes_for(profile, sets)
    g = rdf.convert(parser.read(text), humans)
    _, py_report, _ = shacl_validate(g, shacl_graph=shape_graph, ont_graph=onto, inference="none",
                                     allow_warnings=True)
    data = Graph()
    for t in g:
        data.add(t)
    for t in onto:
        data.add(t)
    data.serialize(Path(tmp) / f"data_{n}.ttl", format="turtle")
    return label, key_set(py_report), key_set(jena(Path(tmp), shapes_file, f"data_{n}.ttl"))


def main(argv: list[str]) -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    if not JAVA.exists() or not (ROOT / "nastroje" / "apache-jena-5.2.0" / "lib").is_dir():
        print("Apache Jena není ve složce nastroje/ (Java 17 + Jena 5.2.0, návod v README): srovnání se přeskakuje.")
        return 0
    t0 = time.perf_counter()
    bad = total = 0
    with tempfile.TemporaryDirectory(prefix="opmjena_") as d:
        tmp = Path(d)
        for profile in ("iso", "opcloud"):
            validate.shapes(profile)[0].serialize(tmp / f"shapes_{profile}.ttl", format="turtle")
        items = [] if "--jen-domena" in argv else [m + (None,) for m in models("--jen-pripady" in argv)]
        items += domain_models(tmp)
        jobs = []
        for n, (label, text, profile, humans, dset) in enumerate(items):
            shapes_file = f"shapes_{profile}.ttl" if dset is None else f"shapes_{dset.name}_{profile}.ttl"
            if dset is not None and not (tmp / shapes_file).exists():   # the file the export command writes
                (tmp / shapes_file).write_text(domena.export_text([dset], profile), encoding="utf-8")
            jobs.append((label, text, profile, humans, str(dset.path) if dset else None, str(tmp), n, shapes_file))
        # each model in its own process (pySHACL and the Java of Jena), at most 8 at a time; results in order
        with ProcessPoolExecutor(max_workers=min(8, os.cpu_count() or 4)) as pool:
            for label, a, b in pool.map(compare_one, jobs):
                total += len(a)
                same = a == b
                bad += not same
                print(f"{'ok ' if same else 'BAD'} {label}: pySHACL {len(a)}, Jena {len(b)}")
                for k in sorted(a - b):
                    print("      only pySHACL:", k)
                for k in sorted(b - a):
                    print("      only Jena:   ", k)
    print(f"models {len(jobs)}, same {len(jobs) - bad}, different {bad}; results compared {total}; "
          f"{time.perf_counter() - t0:.0f} s")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
