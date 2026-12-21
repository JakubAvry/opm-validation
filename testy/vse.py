"""All tests in one run: each script with its exit code, result line and time; the scripts run at the same time.

Usage: python testy/vse.py [--jena] [--serial]
"""
from __future__ import annotations

import os
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TESTS = [
    ("testy/test_gramatika.py", "valid sentences: dialect and kind of every sentence"),
    ("testy/test_neplatne.py", "invalid models: exactly the expected codes, messages filled"),
    ("testy/test_rady.py", "hints with a ready sentence (double links, alternatives, names with of)"),
    ("testy/test_nova_domena.py", "new domain (book lending) and the command line"),
    ("testy/test_web.py", "web page and API give the same as the library and the command line"),
    ("testy/test_domena.py", "domain rule sets: checks on load, reports, the norm unchanged with a set"),
    ("testy/test_domena_ai.py", "AI layer and the command add without the network (fake answers of the API)"),
    ("testy/mereni_nl.py", "measurement set of the AI layer: the meant rules give the expected reports (no API)"),
    ("testy/test_rdf.py", "OPL -> RDF of all references and valid sentences"),
    ("testy/pokryti_referenci.py", "every sentence of the OPCloud references readable"),
    ("testy/validace_referenci.py", "validator on the references (no unfilled message)"),
    ("katalog/tvary.py --check", "shapes generated from the catalogue, statuses agree"),
    ("katalog/pokryti.py", "every shall / should of the norm has a catalogue record"),
]


def run(cmd: str) -> tuple:
    t = time.time()
    r = subprocess.run([sys.executable, *cmd.split()], cwd=ROOT, capture_output=True, text=True,
                       encoding="utf-8", errors="replace")
    return r, time.time() - t


def report(cmd: str, what: str, r, seconds: float) -> bool:
    lines = [x for x in (r.stdout + r.stderr).splitlines() if x.strip()]
    ok = r.returncode == 0
    print(f"{'ok ' if ok else 'BAD'} {cmd:<30} {seconds:5.0f} s  {what}")
    # the result line: the last one, or for the reference reading the line with the totals
    result = next((x for x in lines if x.startswith("vět ") and "přečteno" in x), lines[-1] if lines else None)
    print(f"      {result or '(no output)'}", flush=True)
    if not ok:
        for x in lines[-15:-1]:
            print(f"      {x}")
    return ok


def main(argv: list[str]) -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    tests = TESTS + ([("testy/porovnani_jena.py", "pySHACL and Apache Jena give the same results")]
                     if "--jena" in argv else [])
    start, failed, total = time.time(), 0, 0.0
    if "--serial" in argv:
        for cmd, what in tests:
            r, seconds = run(cmd)
            total += seconds
            failed += not report(cmd, what, r, seconds)
    else:
        with ThreadPoolExecutor(max_workers=min(len(tests), os.cpu_count() or 4)) as pool:
            running = {pool.submit(run, cmd): (cmd, what) for cmd, what in tests}
            for done in as_completed(running):
                r, seconds = done.result()
                total += seconds
                failed += not report(*running[done], r, seconds)
    print(f"\n{len(tests) - failed} of {len(tests)} passed; {time.time() - start:.0f} s "
          f"({total:.0f} s of the scripts{', at the same time' if '--serial' not in argv else ''})")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
