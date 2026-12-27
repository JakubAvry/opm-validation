"""Jmenné prostory (zástupné) a cesty"""

from pathlib import Path

OPM_NS = "https://example.org/opm#"     # ontologie a tvary normy
MODEL_NS = "https://example.org/model/"     # věci, stavy a vazby jednoho modelu
DOMAIN_NS = "https://example.org/opm/domain/"       # tvary doménové sady (+ jméno sady a #)

HERE = Path(__file__).resolve().parent
ONTOLOGY = HERE / "ontologie.ttl"
DOMAINS = HERE.parent / "domeny"        # sady nabízené na webu, v podsložce local vlastní sady uživatele
