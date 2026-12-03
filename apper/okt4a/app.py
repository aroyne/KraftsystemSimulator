"""Økt 4a: Kjernekraft og fossil kraft – nettapp (Shiny for Python).

Kjører lokalt med   shiny run apper/okt4a/app.py
og i nettleseren (uten server) etter   python apper/bygg.py

Samme modell og plott som notebooken 4a_kjernekraft_og_fossil.ipynb; bare knappene er nye.
Teknologifanene og kostnadssammenligningen ligger i apper/teknologi.py (de brukes også i økt 3),
resten av rammeverket i apper/felles.py.

Til forskjell fra notebooken er prisene og driftstimene felles for alle fanene: endres
gassprisen i én fane, flyttes den i de andre også. Ellers ville kostnadssammenligningen
brukt verdiene fra én av fanene uten at det synes.
"""

import sys
from pathlib import Path

# Lokalt ligger energia/ to mapper opp og de felles modulene én mappe opp;
# i den ferdigbygde appen ligger alt ved siden av app.py.
_her = Path(__file__).resolve().parent
if not (_her / "energia").exists():
    sys.path[:0] = [str(_her.parent.parent), str(_her.parent)]

from energia import produksjon, scenario
from felles import koble_skyvere, lag_app
from teknologi import Kostnader, Teknologi

NOTEBOOK = "4a_kjernekraft_og_fossil.ipynb"
PROD = produksjon.fra_scenario(scenario.last_scenario())
TEKNOLOGIER = ["kjernekraft", "kullkraft", "gasskraft", "gassturbin"]
FOSSIL = ["kullkraft", "gasskraft", "gassturbin"]

FORKLARING = [(NOTEBOOK, "Slik regner modellen")]
CSV = [(NOTEBOOK, "Kolonnene i CSV-filene")]

SEKTORER = {n: (PROD[n]["kortnavn"], Teknologi(n, PROD, FORKLARING + CSV)) for n in TEKNOLOGIER}
SEKTORER["kostnader"] = ("Sammenlign kostnader",
                         Kostnader(PROD, TEKNOLOGIER, screening=True, forklaring=FORKLARING))

# Skyveknapper som skal ha samme verdi i alle fanene: (fane, id)
FELLES = [
    [("gasskraft", "brenselspris"), ("gassturbin", "brenselspris"), ("kostnader", "gasspris")],
    [("kullkraft", "brenselspris"), ("kostnader", "kullpris")],
    [(n, "co2_pris") for n in FOSSIL] + [("kostnader", "co2")],
    *[[(n, "brukstid_timer"), ("kostnader", f"timer_{n}")] for n in FOSSIL],
]


def _koble(inputs):
    SEKTORER["kostnader"][1].andre = {n: (SEKTORER[n][1], inputs[n]) for n in TEKNOLOGIER}
    koble_skyvere(FELLES, inputs)


app = lag_app("okt4a", "Energia – økt 4a: kjernekraft og fossil kraft", SEKTORER, _koble)
