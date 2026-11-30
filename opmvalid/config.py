"""Settings in one place: namespaces (placeholders) and file locations."""
from pathlib import Path

OPM_NS = "https://example.org/opm#"        # ontology and shapes
MODEL_NS = "https://example.org/model/"    # things, states and links of one model
DOMAIN_NS = "https://example.org/opm/domain/"  # shapes of a domain rule set: DOMAIN_NS + <name of the set> + "#"

HERE = Path(__file__).resolve().parent
ONTOLOGY = HERE / "ontologie.ttl"
DOMAINS = HERE.parent / "domeny"           # domain rule sets offered by the web page; DOMAINS / "local" = the user's
