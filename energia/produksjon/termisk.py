"""
Fossil varmekraft: kull, gasskraft (kombikraftverk) og gassturbin.

Brenselet brennes, og varmen driver en turbin. Bare en del av energien i
brenselet blir strøm (virkningsgraden); resten blir spillvarme.
  - Kullkraftverk:  ca. 40 %
  - Kombikraftverk: ca. 58 % (gassturbin + dampturbin på spillvarmen)
  - Gassturbin:     ca. 38 % (enkel, billig å bygge, starter raskt)

Varmekraft kan styres etter behov. Hvor mye den faktisk produserer, avhenger
av resten av kraftsystemet. Her brukes en antatt brukstid (timer per år med
full drift) for å regne ut produksjon, utslipp og kostnader.
"""

import pandas as pd


def beregn(prod, vaer, navn="gasskraft"):
    p = prod[navn]
    tilgjengelig = p["installert_MW"] * p["tilgjengelighet"]
    # Jevn fordeling av den antatte produksjonen over året
    andel = min(p["brukstid_timer"] / 8760, p["tilgjengelighet"]) / p["tilgjengelighet"]
    res = pd.DataFrame(
        {"tilgjengelig_MW": tilgjengelig, "produksjon_MW": tilgjengelig * andel},
        index=vaer.index,
    )
    res.attrs.update(navn=navn, installert_MW=p["installert_MW"])
    return res
