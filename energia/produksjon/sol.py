"""
Solkraft.

1. Innstrålingen måles på en horisontal flate på Landvik. Solpaneler står
   skrått mot sør og fanger mer sol, særlig når sola står lavt. Innstrålingen
   deles i direkte sollys (fra solskiva) og diffust lys (fra himmelen), og hver
   del regnes om til panelets helning.

2. Effekt = toppeffekt × (innstråling på panelet / 1000 W/m²) × ytelsesfaktor
   × temperaturkorreksjon. Toppeffekten (MWp) er målt ved 1000 W/m² og 25 °C.
   Panelene yter dårligere når de blir varme.
"""

import numpy as np
import pandas as pd

from energia import klima

SOLKONSTANT = 1361  # W/m² utenfor atmosfæren


def innstraling_paa_panel(vaer, helning_grader, bakkerefleksjon):
    """Innstråling på et sørvendt panel med gitt helning (W/m²)."""
    # Midt i timen, i UTC (normaltid − 1 time)
    tid_utc = vaer.index - pd.Timedelta(hours=1) + pd.Timedelta(minutes=30)
    dekl, timevinkel = klima.solvinkler(tid_utc.tz_localize("UTC"))
    phi = np.radians(klima.BREDDEGRAD)
    beta = np.radians(helning_grader)

    sin_h = np.sin(phi) * np.sin(dekl) + np.cos(phi) * np.cos(dekl) * np.cos(timevinkel)
    cos_inn = (np.sin(dekl) * np.sin(phi - beta)
               + np.cos(dekl) * np.cos(phi - beta) * np.cos(timevinkel))

    G = vaer["solinnstraling_W_per_m2"].values
    dag = vaer.index.dayofyear.values
    G0 = SOLKONSTANT * (1 + 0.033 * np.cos(2 * np.pi * dag / 365)) * np.clip(sin_h, 0, None)

    # Andel diffust lys ut fra hvor klart det er (Erbs' modell)
    kt = np.where(G0 > 10, np.clip(G / np.maximum(G0, 1), 0, 1), 1.0)
    diffus_andel = np.where(
        kt <= 0.22, 1 - 0.09 * kt,
        np.where(kt <= 0.80,
                 0.9511 - 0.1604 * kt + 4.388 * kt**2 - 16.638 * kt**3 + 12.336 * kt**4,
                 0.165))
    diffus = G * diffus_andel
    direkte_horisontal = G - diffus

    # Direkte lys: omregnet fra horisontal flate til panelet (begrenset ved lav sol)
    forhold = np.where(sin_h > 0.05, np.clip(cos_inn, 0, None) / np.maximum(sin_h, 0.05), 0)
    forhold = np.clip(forhold, 0, 5)
    G_panel = (direkte_horisontal * forhold
               + diffus * (1 + np.cos(beta)) / 2
               + G * bakkerefleksjon * (1 - np.cos(beta)) / 2)
    return pd.Series(G_panel, index=vaer.index)


def beregn(prod, vaer, navn="sol"):
    p = prod[navn]
    G_panel = innstraling_paa_panel(vaer, p["helning_grader"], p["bakkerefleksjon"])
    T_panel = vaer["temperatur_C"] + p["oppvarming_C_per_W_per_m2"] * G_panel
    temperaturfaktor = 1 - p["temperaturkoeffisient_per_C"] * (T_panel - 25)
    andel = (G_panel / 1000) * p["ytelsesfaktor"] * temperaturfaktor
    res = pd.DataFrame(
        {
            "innstraling_horisontal_W_per_m2": vaer["solinnstraling_W_per_m2"],
            "innstraling_panel_W_per_m2": G_panel,
            "paneltemperatur_C": T_panel.where(G_panel > 0),
            "produksjon_MW": (andel * p["installert_MW"]).clip(lower=0, upper=p["installert_MW"]),
        },
        index=vaer.index,
    )
    res.attrs.update(navn=navn, installert_MW=p["installert_MW"])
    return res
