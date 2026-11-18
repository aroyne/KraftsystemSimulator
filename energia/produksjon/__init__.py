"""Kraftproduksjon: vind, sol, vannkraft, kjernekraft og fossil varmekraft.

Alle modulene har samme grensesnitt:

    resultat = modul.beregn(prod, vaer, navn)

der prod er produksjonsdelen av scenarioet, vaer er et værår fra klima.hent_vaeraar,
og navn er teknologiens nøkkel i scenariofilen (f.eks. "vind_land").
Resultatet har kolonnen produksjon_MW (gjennomsnittlig effekt hver time = MWh).
"""

import copy

from energia.produksjon import kjernekraft, sol, termisk, vann, vind

# Teknologi → modulen som beregner den
MODUL = {
    "vind_land": vind,
    "havvind": vind,
    "sol": sol,
    "sol_tak": sol,
    "vannkraft": vann,
    "elvekraft": vann,
    "kjernekraft": kjernekraft,
    "kullkraft": termisk,
    "gasskraft": termisk,
    "gassturbin": termisk,
}

# Værstyrt produksjon kan ikke styres; regulerbar kan skrus opp og ned
VAERSTYRT = {"vind_land", "havvind", "sol", "sol_tak", "elvekraft"}


def fra_scenario(scenario):
    """Produksjonsdelen av et scenario, klar til bruk.

    Solceller på tak trenger boligmassen fra husholdningsdelen for å vite hvor
    mye takflate som finnes.
    """
    prod = copy.deepcopy(scenario["produksjon"])
    prod["sol_tak"]["boliger"] = sol.takflater(scenario["husholdninger"])
    return prod


def beregn(prod, vaer, navn):
    """Beregner produksjon for én teknologi."""
    return MODUL[navn].beregn(prod, vaer, navn)
