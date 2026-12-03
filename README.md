# Kraftsystemsimulator for Energia

Simulatorverktøy for FYS1030 (Fysikk og energiressurser) ved Universitetet i Oslo.

Verktøyet lar studentene generere syntetiske data for kraftforbruk og -produksjon
med timesoppløsning for et typisk år på den fiktive øya **Energia**. Hver sektor
har sin egen notebook med knapper for å endre forutsetninger, plott av resultatene
og nedlasting av data som CSV-fil.

> Under utvikling.

**Nettapper** (kjører Python i nettleseren; første oppstart tar litt tid):
[økt 1: forbruk](https://aroyne.github.io/KraftsystemSimulator/apper/okt1/) ·
[økt 2: varme og transport](https://aroyne.github.io/KraftsystemSimulator/apper/okt2/) ·
[økt 3: fornybar kraft](https://aroyne.github.io/KraftsystemSimulator/apper/okt3/) ·
[økt 4a: kjernekraft og fossil kraft](https://aroyne.github.io/KraftsystemSimulator/apper/okt4a/) ·
[økt 4b: kraftsystem og kraftmarked](https://aroyne.github.io/KraftsystemSimulator/apper/okt4b/)

**Notebookene uten installasjon:**
[![Binder](https://mybinder.org/badge_logo.svg)](https://mybinder.org/v2/gh/aroyne/KraftsystemSimulator/main?urlpath=lab/tree/notebooks/1_forbruk.ipynb)
(oppstarten tar 1–2 minutter; endringer lagres ikke)

## Struktur

| Mappe | Innhold |
|---|---|
| `notebooks/` | Notebookene studentene bruker – én per sektor, pluss hele systemet |
| `energia/` | Selve modellen (Python-pakke) |
| `energia/sektorer/` | Forbruk: husholdninger, tjenesteyting, industri, transport, fjernvarme |
| `energia/produksjon/` | Produksjon: vann, vind, sol, kjernekraft, termisk (kull/gass) |
| `scenario/` | Forutsetningene for Energia (lesbare YAML-filer) |
| `data/` | Værdata fra Meteorologisk institutt |
| `verktoy/` | Hjelpeskript, bl.a. nedlasting av værdata |
| `apper/` | Nettapper (Shiny for Python) som kjører i nettleseren via Shinylive |

## Kom i gang (lokalt)

```bash
conda env create -f environment.yml
conda activate energia
jupyter lab
```

## Nettappene

```bash
python apper/bygg.py --vis    # bygger til bygg/ og åpner en lokal webserver
```

Ved hver push til `main` bygges appene og legges ut på GitHub Pages
(`.github/workflows/pages.yml`). Bare de ferdigbygde filene publiseres der.

## Værdata

Værdata er hentet fra Meteorologisk institutt via [Frost API](https://frost.met.no)
og er lisensiert under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).

For å laste ned data på nytt trengs en personlig nøkkel (client ID) fra Frost,
lagret i filen `frost_client_id.txt` i rotmappen. Denne filen holdes utenfor git.
Kjør deretter `python verktoy/hent_vaerdata.py`. Se [data/KILDER.md](data/KILDER.md).

## Lisens

- **Kode** (`energia/`, `apper/`, `verktoy/`): [MIT](LICENSE)
- **Tekst, notebooks og scenariobeskrivelser** (`notebooks/`, `scenario/`, beskrivelsen av Energia):
  [Creative Commons Navngivelse 4.0 (CC BY 4.0)](https://creativecommons.org/licenses/by/4.0/deed.no)
- **Værdata** (`data/`): © Meteorologisk institutt, [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)

© 2026 Anja Røyne, Universitetet i Oslo
