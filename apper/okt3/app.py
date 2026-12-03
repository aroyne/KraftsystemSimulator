"""Økt 3: Vannkraft, vindkraft og solkraft – nettapp (Shiny for Python).

Kjører lokalt med   shiny run apper/okt3/app.py
og i nettleseren (uten server) etter   python apper/bygg.py

Samme modell og plott som notebooken 3_fornybar_kraft.ipynb; bare knappene er nye.
Teknologifanene og kostnadssammenligningen ligger i apper/teknologi.py (de brukes også i økt 4a),
resten av rammeverket i apper/felles.py.
"""

import sys
from pathlib import Path

# Lokalt ligger energia/ to mapper opp og de felles modulene én mappe opp;
# i den ferdigbygde appen ligger alt ved siden av app.py.
_her = Path(__file__).resolve().parent
if not (_her / "energia").exists():
    sys.path[:0] = [str(_her.parent.parent), str(_her.parent)]

from energia import produksjon, scenario
from felles import lag_app
from teknologi import Kostnader, Teknologi

NOTEBOOK = "3_fornybar_kraft.ipynb"
PROD = produksjon.fra_scenario(scenario.last_scenario())
TEKNOLOGIER = ["vannkraft", "elvekraft", "vind_land", "havvind", "sol", "sol_tak"]

# «Slik regner modellen» gjelder alle teknologiene; «Mer om solceller» bare solkraft
FELLES = [(NOTEBOOK, "Slik regner modellen")]
CSV = [(NOTEBOOK, "Kolonnene i CSV-filene")]
SOL = [(NOTEBOOK, "Mer om solceller")]

SEKTORER = {
    n: (PROD[n]["kortnavn"], Teknologi(n, PROD, FELLES + (SOL if n.startswith("sol") else []) + CSV))
    for n in TEKNOLOGIER
}
SEKTORER["kostnader"] = ("Sammenlign kostnader", Kostnader(PROD, TEKNOLOGIER, screening=False, forklaring=FELLES))


def _koble(inputs):
    SEKTORER["kostnader"][1].andre = {n: (SEKTORER[n][1], inputs[n]) for n in TEKNOLOGIER}


app = lag_app("okt3", "Energia – økt 3: fornybar kraft", SEKTORER, _koble)
