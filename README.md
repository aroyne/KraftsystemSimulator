# Kraftsystemsimulator for Energia

Simulatorverktøy for FYS1030 (Fysikk og energiressurser) ved Universitetet i Oslo.

Verktøyet lar studentene generere syntetiske data for kraftforbruk og -produksjon
med timesoppløsning for et typisk år på den fiktive øya **Energia**. Hver sektor
har sin egen notebook med knapper for å endre forutsetninger, plott av resultatene
og nedlasting av data som CSV-fil.

> Under utvikling.

**Prøv uten installasjon:**
[![Binder](https://mybinder.org/badge_logo.svg)](https://mybinder.org/v2/gh/aroyne/KraftsystemSimulator/main?urlpath=lab/tree/notebooks/01_husholdninger.ipynb)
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

## Kom i gang (lokalt)

```bash
conda env create -f environment.yml
conda activate energia
jupyter lab
```

## Værdata

Værdata er hentet fra Meteorologisk institutt via [Frost API](https://frost.met.no)
og er lisensiert under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).

For å laste ned data på nytt trengs en personlig nøkkel (client ID) fra Frost,
lagret i filen `frost_client_id.txt` i rotmappen. Denne filen holdes utenfor git.
Kjør deretter `python verktoy/hent_vaerdata.py`. Se [data/KILDER.md](data/KILDER.md).

## Lisens

- **Kode** (`energia/`, `verktoy/`): [MIT](LICENSE)
- **Tekst, notebooks og scenariobeskrivelser** (`notebooks/`, `scenario/`, beskrivelsen av Energia):
  [Creative Commons Navngivelse 4.0 (CC BY 4.0)](https://creativecommons.org/licenses/by/4.0/deed.no)
- **Værdata** (`data/`): © Meteorologisk institutt, [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)

© 2026 Anja Røyne, Universitetet i Oslo
