"""Všechny testy najednou: každý skript s výsledkem a časem

Použití:
python testy/vse.py [--jena] [--serial]
--jena      i srovnání s Apache Jena
--serial    jeden po druhém (jinak běží současně)
"""

from __future__ import annotations
import os
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from spolecne import ROOT

TESTS = {
    "testy/test_gramatika.py": "valid sentences: dialect and kind of every sentence",
    "testy/test_neplatne.py": "invalid models: exactly the expected codes, messages filled",
    "testy/test_rady.py": "hints with a ready sentence",
    "testy/test_nova_domena.py": "new domain (book lending) and the command line",
    "testy/test_web.py": "web page and API give the same as the library and the command line",
    "testy/test_domena.py": "domain rule sets: checks on load, reports, the norm unchanged with a set",
    "testy/test_domena_ai.py": "AI layer and the command add without the network (fake answers of the API)",
    "testy/mereni_nl.py": "measurement set of the AI layer: the meant rules give the expected reports (no API)",
    "testy/test_rdf.py": "OPL -> RDF of all references and valid sentences",
    "testy/pokryti_referenci.py": "every sentence of the OPCloud references readable",
    "testy/validace_referenci.py": "validator on the references (no unfilled message)",
    "katalog/tvary.py --check": "shapes generated from the catalogue, statuses agree",
    "katalog/pokryti.py": "every shall / should of the norm has a catalogue record",
}
JENA = {"testy/porovnani_jena.py": "pySHACL and Apache Jena give the same results"}
SHOWN_LINES = 15        # řádků výstupu, když test neprojde


def run(script: str) -> tuple:
    """(kód ukončení, řádky výstupu, vteřiny)"""
    start = time.time()
    done = subprocess.run([sys.executable, *script.split()], cwd=ROOT, capture_output=True, text=True,
                          encoding="utf-8", errors="replace")
    lines = [line for line in (done.stdout + done.stderr).splitlines() if line.strip()]
    return done.returncode, lines, time.time() - start


def main() -> int:
    tests = {**TESTS, **JENA} if "--jena" in sys.argv else TESTS
    workers = 1 if "--serial" in sys.argv else min(len(tests), os.cpu_count() or 4)
    start = time.time()
    failed = 0
    with ThreadPoolExecutor(workers) as pool:
        running = {pool.submit(run, script): script for script in tests}
        for done in as_completed(running):
            script = running[done]
            code, lines, seconds = done.result()
            print(f"{'BAD' if code else 'ok '} {script:<30} {seconds:5.0f} s  {tests[script]}")
            print(f"      {lines[-1] if lines else '(no output)'}", flush=True)
            if code:
                failed += 1
                for line in lines[-SHOWN_LINES:-1]:
                    print(f"      {line}")
    print(f"\n{len(tests) - failed} of {len(tests)} passed; {time.time() - start:.0f} s")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
