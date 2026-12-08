"""Energia – energisystemsimulator (Shiny for Python).

Kjører lokalt med   shiny run apper/simulator/app.py
og i nettleseren (uten server) etter   python apper/bygg.py

Én app for hele energisystemet på Energia. Forbruksfanene og Eget kraftsystem er Energia slik
den er nå; Energia i dag viser helheten. Varme- og Kraftverk-fanene er «laber» for ett anlegg;
«Bruk i Energia» i Kraftverk-fanene setter kraftverket inn i Energia.

Fanene ligger i modulene ved siden av: forbruk.py, varme.py, teknologi.py, system.py og lagring.py.
Rammeverket (panel, nøkkeltall, plott, CSV, «Slik regner modellen») ligger i felles.py.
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
from forbruk import Husholdninger, Industri, Samlet, Tjenesteyting, Transport
from lagring import Lagring
from system import (FORBRUKSSEKTORER, Fjernvarme, ForbrukIEnergia, Kraftsystem, Marked, Oversikt, koble_fjernvarme,
                    koble_kraftverk)
from teknologi import Kostnader, Teknologi
from varme import Oppvarming, Termisk, Varmepumper

SCEN = scenario.last_scenario()
PROD = produksjon.fra_scenario(SCEN)
# Kraftverk-fanene starter med kraftverkene Energia har; de andre har standardstørrelsen fra scenarioet
_BASIS = SCEN["kraftsystem"]["basis_kraftverk"]
for _n in ["vannkraft", "elvekraft", "vind_land", "havvind", "sol", "kullkraft", "gasskraft", "gassturbin"]:
    if _BASIS.get(f"{_n}_MW", 0) > 0:
        PROD[_n]["installert_MW"] = _BASIS[f"{_n}_MW"]
if "nedborfelt_km2" in _BASIS:
    PROD["vannkraft"]["nedborfelt_km2"] = _BASIS["nedborfelt_km2"]

# --- Forbruk ---------------------------------------------------------------
FORBRUK = {
    "husholdninger": ("Husholdninger", Husholdninger()),
    "tjenesteyting": ("Tjenesteyting og turisme", Tjenesteyting()),
    "industri": ("Industri", Industri()),
    "transport": ("Transport", Transport()),
}
SAMLET = Samlet()

# --- Kraftverk -------------------------------------------------------------
FORNYBAR = ["vannkraft", "elvekraft", "vind_land", "havvind", "sol", "sol_tak"]
TERMISK = ["kjernekraft", "kullkraft", "gasskraft", "gassturbin"]
FOSSIL = ["kullkraft", "gasskraft", "gassturbin"]


def _forklaring(navn):
    if navn in FORNYBAR:
        return ["fornybar"] + (["solceller"] if navn.startswith("sol") else []) + ["fornybar_csv"]
    return ["kjernekraft_fossil", "kjernekraft_fossil_csv"]


KRAFTVERK = {n: Teknologi(n, PROD, _forklaring(n)) for n in FORNYBAR + TERMISK}
KOSTNADER = Kostnader(PROD, FORNYBAR + TERMISK, screening=True, forklaring=["fornybar", "kjernekraft_fossil"])

# Skyveknapper som skal ha samme verdi i Kraftverk-fanene og kostnadssammenligningen: (fane, id)
FELLES_SKYV = [
    [("gasskraft", "brenselspris"), ("gassturbin", "brenselspris"), ("kostnader", "gasspris")],
    [("kullkraft", "brenselspris"), ("kostnader", "kullpris")],
    [(n, "co2_pris") for n in FOSSIL] + [("kostnader", "co2")],
    *[[(n, "brukstid_timer"), ("kostnader", f"timer_{n}")] for n in FOSSIL],
]

# --- Energia som helhet ----------------------------------------------------
FORBRUK_I_ENERGIA = ForbrukIEnergia()
SYSTEM = Kraftsystem(FORBRUK_I_ENERGIA)
MARKED = Marked(SYSTEM)
OVERSIKT = Oversikt(SYSTEM)

# --- Varme -----------------------------------------------------------------
OPPVARMING = Oppvarming()
FJERNVARME = Fjernvarme(SYSTEM)
VARMEPUMPER = Varmepumper()

# --- Scenario: lagre og åpne alt som bestemmer Energia ----------------------
LAGRING = Lagring([(k, navn, sek) for k, (navn, sek) in FORBRUK.items()]
                  + [("system", "Eget kraftsystem", SYSTEM), ("fjernvarme", "Fjernvarme og spillvarme", FJERNVARME)],
                  SYSTEM)

MENY = [
    ("oversikt", "Energia i dag", OVERSIKT),
    ("Forbruk", [(k, navn, sek) for k, (navn, sek) in FORBRUK.items()]
     + [("samlet", "Samlet forbruk", SAMLET)]),
    ("Varme", [("oppvarming", "Oppvarming og varmtvann", OPPVARMING),
               ("fjernvarme", "Fjernvarme og spillvarme", FJERNVARME),
               ("varmepumper", "Varmepumper", VARMEPUMPER),
               ("varmekraftverk", "Varmekraftverk", Termisk())]),
    ("Kraftverk", [(n, PROD[n]["kortnavn"], KRAFTVERK[n]) for n in FORNYBAR + TERMISK]
     + [("kostnader", "Sammenlign kostnader", KOSTNADER)]),
    ("Kraftsystem", [("system", "Eget kraftsystem", SYSTEM), ("marked", "Kraftmarked", MARKED)]),
    ("scenario", "Scenario", LAGRING),
]


def _koble(inputs, session):
    faner = {k: (sek, inputs[k]) for k, (_, sek) in FORBRUK.items()}
    SAMLET.andre = faner
    FORBRUK_I_ENERGIA.faner = {k: faner[k] for k in FORBRUKSSEKTORER}
    KOSTNADER.andre = {n: (KRAFTVERK[n], inputs[n]) for n in KRAFTVERK}
    koble_skyvere(FELLES_SKYV, inputs)
    MARKED.system_input = inputs["system"]
    OVERSIKT.system_input = inputs["system"]
    koble_kraftverk(SYSTEM, KRAFTVERK, inputs)
    koble_fjernvarme(SYSTEM, FJERNVARME, inputs)
    OPPVARMING.andre = {k: faner[k] for k in ("husholdninger", "tjenesteyting")}
    VARMEPUMPER.husholdninger = faner["husholdninger"]
    LAGRING.alle = {k: (sek, inputs[k]) for k, _, sek in LAGRING.faner}


app = lag_app("Energia – energisystemsimulator", MENY, _koble)
