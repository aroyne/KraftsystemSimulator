"""Kraftproduksjon: vind, sol, vannkraft, kjernekraft og fossil varmekraft.

Alle modulene har samme grensesnitt:

    resultat = modul.beregn(prod, vaer, navn)

der prod er produksjonsdelen av scenarioet, vaer er et værår fra klima.hent_vaeraar,
og navn er teknologiens nøkkel i scenariofilen (f.eks. "vind_land").
Resultatet har kolonnen produksjon_MW (gjennomsnittlig effekt hver time = MWh).
"""

from energia.produksjon import kjernekraft, sol, termisk, vann, vind

# Teknologi → modulen som beregner den
MODUL = {
    "vind_land": vind,
    "havvind": vind,
    "sol": sol,
    "vannkraft": vann,
    "elvekraft": vann,
    "kjernekraft": kjernekraft,
    "kullkraft": termisk,
    "gasskraft": termisk,
    "gassturbin": termisk,
}

# Værstyrt produksjon kan ikke styres; regulerbar kan skrus opp og ned
VAERSTYRT = {"vind_land", "havvind", "sol", "elvekraft"}


def beregn(prod, vaer, navn):
    """Beregner produksjon for én teknologi."""
    return MODUL[navn].beregn(prod, vaer, navn)
