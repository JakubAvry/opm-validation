# OPM validator

Kontrola modelů v OPL (Object-Process Language) podle ISO 19450:2024 pomocí pravidel SHACL.

```
OPL -> parser (gramatika podle přílohy A) -> RDF (ontologie podle přílohy C) -> SHACL -> hlášení
```

- **Hlášení** = kód pravidla, řádek a sloupec, věta, článek normy a rada k opravě.
- **Závažnost:** E (norma říká "shall"), W ("should"), I (informace).
- **Profily:** `iso` (výchozí) a `opcloud` (znění vět z OPCloudu a dvě pravidla navíc).
- Katalog má 509 záznamů, každé "shall" a "should" normy. Program z nich kontroluje 233: 114 gramatikou a 119 pomocí SHACL.

## Ukázka

```
Operator handles Printing.
Paper can be blank or printed.
Printing requires Paper.
Printing changes Paper from blank to printed.
```

```
E OPM-8-004   line 4, col 1: "Paper" is linked to "Printing" twice (instrument in line 3, effect in line 4);
              an object links to a process by only one procedural link.
    "Printing changes Paper from blank to printed"
    [ISO 8.1.2]  Fix: Keep only the strongest link (...), here the effect link: "Printing changes Paper
                 from blank to printed." Leave "Paper" out of "Printing requires Paper."
```

Popis, ověření a seznam nálezů v normě: [`zprava/OPL_SHACL_validation.pdf`](zprava/OPL_SHACL_validation.pdf).

Validátor používá [OPM LLM tester](https://github.com/JakubAvry/opm-llm-tester), měření toho, jak dobře píšou OPL jazykové modely.

## Instalace

Python 3.10 a novější.

```
git clone https://github.com/JakubAvry/opm-validation
pip install -r opm-validation/requirements.txt
```

## Spuštění

```
python -m opmvalid.web                                  # web na http://127.0.0.1:8766
python -m opmvalid model.opl --humans "Operator"        # jeden model
python -m opmvalid slozka/ --format json                # všechny .opl ve složce, výstup JSON
python -m opmvalid model.opl --turtle model.ttl         # uloží i model v RDF
```

- `--humans` říká, kdo je v modelu člověk. Bez něj se pravidla o agentech nekontrolují.
- Návratový kód: 0 bez chyb, 1 s chybami, 2 když vstup nejde přečíst.
- API webu: `POST /api/check` s JSON `{"text": "...", "profile": "iso", "humans": ["Operator"]}`.

## Doménová pravidla

Vlastní pravidla navíc k normě. Píšou se do YAML, ukázka je [`domeny/knihovna.yaml`](domeny/knihovna.yaml).

```
for:  {kind: process}
must: {link: result, min: 1}        # Every process yields at least one object
```

```
python -m opmvalid model.opl --domain domeny/knihovna.yaml
python -m opmvalid.domena check domeny/knihovna.yaml    # spustí testy pravidel
python -m opmvalid.domena add domeny/local/moje.yaml "Every process must yield something." --write
```

- Šablony pravidel s příklady: [`domeny/SABLONY.md`](domeny/SABLONY.md). Co se do nich nevejde, jde napsat přímo v SHACL.
- `add` nechá pravidlo z anglické věty navrhnout AI (klíč `OPENAI_API_KEY`). Zapíše se jen když projdou jeho testy.
- Vlastní sady patří do `domeny/local/`, zakládat a upravovat jdou i na webu.
- Popis, ověření a měření AI: [`zprava/OPL_domain_rules.pdf`](zprava/OPL_domain_rules.pdf).

## Struktura

```
opmvalid/       validátor: parser, převod do RDF, tvary SHACL, hlášení, doménová pravidla, web
katalog/        pravidla.yaml = všechna pravidla normy, generují se z něj tvary SHACL i texty hlášení
domeny/         sady doménových pravidel a přehled šablon
testy/          testy, platné věty, chybné modely, 18 modelů z OPCloudu
zprava/         zprávy v PDF
```

## Testy

```
python testy/vse.py                     # všechny testy (+- 3min)
python katalog/pravidlo.py 9-036        # jedno pravidlo: norma, tvar SHACL, testy
```

- `--jena` porovná výsledky i s Apache Jena 5.2.0 (`nastroje/apache-jena-5.2.0/` a `nastroje/jdk-17.0.21+9-jre/`).
- Text normy v repu není, je chráněný. Kontroly, které ho potřebují, se bez něj přeskočí. Z PDF ho připraví `katalog/iso_text.py`.

## Změny

**2.0.4**
- Přepsaný kód a české komentáře.
- Méně falešných hlášení (OPM-10-037, 14-055, 14-088), opravený převod vět "from any other state to" a "can be either / one of".
- Sloveso bez "s" ("Printing consume Paper.") je chyba.
- Čtou se i jména začínající písmenem s diakritikou.
- Přesnější rada u dvojité vazby (OPM-8-004).
- Rychlejší kontrola modelů, kde se opakují stejné věty.
