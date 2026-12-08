# Kraftsystemsimulator for Energia

Simulatorverktøy for FYS1030 (Fysikk og energiressurser) ved Universitetet i Oslo.

Simulatoren regner ut energisystemet på den fiktive øya **Energia** time for time
gjennom et år: forbruk, varme, kraftverk, kraftsystem og kraftmarked. Studentene
endrer forutsetningene med knapper, ser resultatene i plott og kan laste ned data
som CSV-fil. Seminaroppgavene ligger på emnesiden.

> Under utvikling.

**Nettappen** (kjører Python i nettleseren; første oppstart tar litt tid):
[Energia – energisystemsimulator](https://aroyne.github.io/KraftsystemSimulator/)

**Solceller på taket** (egen liten app til solcelleøvelsen, uten programmering):
[Solceller på taket](https://aroyne.github.io/KraftsystemSimulator/solceller/)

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
| `data/` | Værdata fra Meteorologisk institutt; `data/solceller/` har dataene til solcelleappen |
| `verktoy/` | Hjelpeskript, bl.a. nedlasting av værdata |
| `apper/` | Nettappene (Shiny for Python) som kjører i nettleseren via Shinylive: Energia (`apper/simulator/`) og Solceller på taket (`apper/solceller/`) |
| `tekst/` | «Slik regner modellen»: forklaringene som vises i appen (markdown) |

## Kom i gang (lokalt)

```bash
conda env create -f environment.yml
conda activate energia
jupyter lab
```

## Nettappen

```bash
python apper/bygg.py --vis    # bygger til bygg/ og åpner en lokal webserver
```

Energia havner øverst i `bygg/`, solcelleappen i `bygg/solceller/`. Lokalt uten bygging:
`shiny run apper/simulator/app.py` eller `shiny run apper/solceller/app.py`.

Ved hver push til `main` bygges appen og legges ut på GitHub Pages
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
