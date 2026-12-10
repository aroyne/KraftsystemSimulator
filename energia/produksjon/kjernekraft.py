"""
Kjernekraft.

Et kjernekraftverk produserer jevnt hele året (grunnlast). Én gang i året stanser
hver reaktor i noen uker for vedlikehold og bytte av brensel (revisjon), helst
om sommeren når forbruket er lavt. Har man flere reaktorer, tar de revisjon
etter hverandre. Reaktoren kan reguleres ned til ca. 50 %, men det er dyrt å
ikke bruke den, siden nesten alle kostnadene er faste.
"""

import numpy as np
import pandas as pd


def revisjon_dager(p):
    """Revisjon per år: verdien for reaktortypen, hvis ikke p har en egen verdi («Bruk i Energia»)."""
    return p.get("revisjon_dager", p["typer"][p["type"]]["revisjon_dager"])


def beregn(prod, vaer, navn="kjernekraft"):
    p = prod[navn]
    t = p["typer"][p["type"]]
    revisjon = revisjon_dager(p)
    effekt = t["effekt_per_enhet_MW"]
    dag = vaer.index.dayofyear.values

    tilgjengelig = np.zeros(len(vaer))
    for enhet in range(p["antall_enheter"]):
        start = p["revisjon_start_dag"] + enhet * revisjon
        i_revisjon = (dag >= start) & (dag < start + revisjon)
        tilgjengelig += np.where(i_revisjon, 0.0, effekt * p["tilgjengelighet"])

    installert = effekt * p["antall_enheter"]
    res = pd.DataFrame({"tilgjengelig_MW": tilgjengelig, "produksjon_MW": tilgjengelig},
                       index=vaer.index)
    res.attrs.update(navn=navn, installert_MW=installert)
    return res
