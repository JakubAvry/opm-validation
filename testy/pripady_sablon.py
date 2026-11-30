"""The cases of testy/domena/sablony.txt (format in its header), for testy/test_domena.py and testy/porovnani_jena.py."""
from __future__ import annotations

from pathlib import Path

import yaml

FILE = Path(__file__).resolve().parent / "domena" / "sablony.txt"


def template_cases(text: str | None = None) -> list:
    """Each case: line, terms, spec, reading, models (n = expected reports, opts, lines of OPL)."""
    out = []
    for n, line in enumerate((text if text is not None else FILE.read_text(encoding="utf-8")).splitlines(), 1):
        if line.startswith("//"):
            continue
        if line.startswith("@@ "):
            data = yaml.safe_load(line[3:])
            out.append({"line": n, "terms": data.pop("terms", None), "spec": data, "reading": None, "models": []})
        elif line.startswith("-> "):
            out[-1]["reading"] = line[3:].strip()
        elif line.startswith("== "):
            head = [x.strip() for x in line[3:].split("|")]
            out[-1]["models"].append({"n": int(head[0]), "opts": dict(x.split("=", 1) for x in head[1:]),
                                      "lines": []})
        elif out and out[-1]["models"]:
            out[-1]["models"][-1]["lines"].append(line)
    return out


def model_text(model: dict) -> str:
    return "\n".join(model["lines"]).strip() + "\n"


def humans_of(model: dict) -> set | None:
    return {h.strip() for h in model["opts"]["humans"].split(",")} if "humans" in model["opts"] else None


def all_in_one(cases: list) -> dict:
    """One set (domain sablony, prefix TST) with every spec of the cases as a rule TST-001, TST-002, …"""
    terms = {}
    for c in cases:
        terms.update(c["terms"] or {})
    rules = [{"id": f"TST-{i:03}", "text": "A rule.", "spec": c["spec"]} for i, c in enumerate(cases, 1)]
    return {"domain": "sablony", "prefix": "TST", "ontology": 1, "terms": terms, "rules": rules}
