"""
Vindkraft.

1. Vinden måles 10 m over bakken på Ørland. Turbinens nav står mye høyere, der
   det blåser mer. Vindprofilen (potenslov):
       v_nav = v_10m × (h_nav / 10 m)^α
   α (ruhetseksponenten) er større over ujevnt terreng enn over hav.

2. Effekten i vinden gjennom rotoren er P = ½ · ρ · A · v³. Turbinen følger
   dette fra innkoblingsvind (ca. 3 m/s) til merkevind (ca. 12 m/s), der den
   når full effekt. Over utkoblingsvind (25 m/s) stopper den.

3. Fratrekk for vaketap (turbiner som står i le av hverandre) og tilgjengelighet
   (stans for vedlikehold og feil).
"""

import numpy as np
import pandas as pd


def vind_i_navhoyde(v10, p):
    return v10 * p["vindfaktor"] * (p["navhoyde_m"] / 10) ** p["ruhetseksponent"]


def effektkurve(v, p):
    """Andel av full effekt ved vindhastighet v (m/s)."""
    v = np.asarray(v, dtype=float)
    inn, merke, ut = p["innkobling_m_per_s"], p["merkevind_m_per_s"], p["utkobling_m_per_s"]
    andel = np.clip((v**3 - inn**3) / (merke**3 - inn**3), 0, 1)
    andel[(v < inn) | (v >= ut)] = 0
    return andel


def beregn(prod, vaer, navn="vind_land"):
    p = prod[navn]
    v_nav = vind_i_navhoyde(vaer["vindhastighet_m_per_s"], p)
    andel = effektkurve(v_nav.values, p) * (1 - p["vaketap"]) * p["tilgjengelighet"]
    res = pd.DataFrame(
        {
            "vind_10m_m_per_s": vaer["vindhastighet_m_per_s"],
            "vind_navhoyde_m_per_s": v_nav,
            "produksjon_MW": andel * p["installert_MW"],
        },
        index=vaer.index,
    )
    res.attrs.update(navn=navn, installert_MW=p["installert_MW"])
    return res
