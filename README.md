# OPM validator

Validace OPL (Object-Process Language, ISO 19450:2024) pravidly SHACL. Každé hlášení má kód pravidla, řádek
a sloupec, větu, článek normy a radu k opravě.

```
OPL → parser (Lark, gramatika podle Annex A) → RDF (ontologie podle Annex C) → SHACL (pySHACL) → hlášení
```

- `katalog/pravidla.yaml`: jediný zdroj pravidel (509 záznamů, každé „shall“ a „should“ normy); generují se z něj
  tvary SHACL (`opmvalid/tvary.ttl`) i texty hlášení.
- Kontrola: gramatika (115 pravidel) a SHACL (119 pravidel v 53 tvarech: 30 Core, 23 SPARQL).
- Profily `iso` (výchozí) a `opcloud` (znění vět OPCloudu a jeho dvě pravidla navíc).
- Závažnost: E (shall), W (should), I (informace).
- Doménová pravidla: vlastní pravidla nad normou, i zadaná anglickou větou (níže).

Popis, doklad správnosti a seznam tvarů a nálezů v normě: [`zprava/OPL_SHACL_validation.pdf`](zprava/OPL_SHACL_validation.pdf).

## Spuštění

Python 3.10+, `pip install -r requirements.txt`.

```
python -m opmvalid.web [--port 8766] [--no-browser] [--timeout 120] [--ai-max-usd 1]
python -m opmvalid model.opl [--profile iso|opcloud] [--format text|json] [--humans "A, B"] [--turtle out.ttl]
                             [--domain domeny/knihovna.yaml ...]
python -m opmvalid slozka/ [--format json]    # každý *.opl ve složce i podsložkách, výsledek po souborech
python -m opmvalid --version
python katalog/pravidlo.py 9-036 [--run]      # jedno pravidlo: katalog, tvar SHACL, testy
```

- `--humans`: kdo v modelu je člověk (pravidla o agentovi a nástroji); bez něj se tato pravidla nekontrolují.
- Návratový kód: 0 bez chyb, 1 chyby, 2 vstup nejde přečíst.
- Výsledek v JSON nese verzi validátoru (`"validator": "2.0.3"`), textový souhrn také.
- API: `POST /api/check`, JSON `{"text": "...", "profile": "iso", "humans": ["Operator"], "domain": ["knihovna"]}`
  → hlášení jako JSON; `domain` jsou jména sad (nepovinné).

## Doménová pravidla

Vlastní pravidla nad normou: sada v YAML (`domeny/<jméno>.yaml`, ukázka `domeny/knihovna.yaml`, vlastní sady
v `domeny/local/`). Norma se nemění, hlášení sady mají její kód (`LIB-001`).

```
python -m opmvalid model.opl --domain domeny/knihovna.yaml
python -m opmvalid.domena check domeny/knihovna.yaml    # testy pravidel sady
python -m opmvalid.domena add domeny/local/moje.yaml "Every process must yield something." [--write]
python -m opmvalid.domena --help                        # list, show, export, další volby
```

- Pravidlo je `spec` (šablona, SHACL vyrobí program; přehled v [`domeny/SABLONY.md`](domeny/SABLONY.md)), nebo
  `shape` (tvar SHACL napsaný přímo). Každé má testovací modely `ok` a `fail`.
- `add`: AI převede anglickou větu na šablonu, mimo šablony na žádost napíše tvar SHACL (`--shape`); zapíše se jen
  pravidlo, jehož testy projdou. Klíč `OPENAI_API_KEY` (prostředí nebo `.env`), model v `opmvalid/domena_ai.py`.
- Web: výběr sady u kontroly, správa sad na `/pravidla` (tam se zakládá i nová sada; nebo kopie `knihovna.yaml`
  s jiným `domain` a `prefix`).

## Testy

```
python testy/vse.py [--jena]
```

Platné věty (`testy/vety_platne.txt`), neplatné modely s očekávanými kódy, jeden na každý tvar SHACL
(`testy/vety_neplatne.txt`), model z nové domény, web proti CLI, převod do RDF, 18 modelů z OPCloudu
(`testy/reference/`), doménové sady a šablony (`testy/test_domena.py`, `testy/domena/sablony.txt`), vrstva AI
bez sítě (`testy/test_domena_ai.py`).

Volitelné, jinak se přeskočí:
- `katalog/pokryti.py` a citace normy v `pravidlo.py` čtou text normy po stranách (`iso/sNNN.txt`, v `.gitignore`).
  Z PDF normy ho vytvoří `pip install pypdf` a `python katalog/iso_text.py <ISO_19450_2024.pdf>`; jinou cestu dá
  `OPM_ISO_PAGES`.
- `--jena` srovná pySHACL s Apache Jena 5.2.0; potřebuje `nastroje/jdk-17.0.21+9-jre/` (Temurin JRE 17)
  a `nastroje/apache-jena-5.2.0/`.

## Struktura

```
opmvalid/   parser.py, opl.lark, rdf.py, ontologie.ttl, tvary.ttl, validate.py, syntax.py, web.py, __main__.py,
            domena.py (sady), sablony.py (šablony -> SHACL), domena_ai.py (věta -> pravidlo)
katalog/    pravidla.yaml, tvary.py (generuje tvary SHACL), pravidlo.py, pokryti.py, iso_text.py
domeny/     sady doménových pravidel (knihovna.yaml; local/ vlastní), SABLONY.md
testy/      testy a jejich data
zprava/     zpráva v PDF
```

## Změny

**2.0.3** (opravy):
- Stejný vstup dává vždy stejná hlášení ve stejném pořadí.
- Změna do jednoho z více stavů podle přílohy A („changes X from a to b or c“, „from a or b to c“) už není chyba.
- Tvar „X exhibits A of X.“ z obrázku C.2 normy už není chyba; v profilu ISO je jen informace I (nález N-063).
- Rady s hotovou větou: podmínka a změna téhož objektu jedinou větou (OPM-8-004), změny do více stavů,
  „from any other state“ (OPM-12-009), jméno s „of“ (OPM-10-050).
