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


def innstraling_paa_panel(vaer, helning_grader, bakkerefleksjon, retning_grader=0):
    """Innstråling på et panel med gitt helning og retning (W/m²).

    retning_grader: 0 = sør, −90 = øst, +90 = vest.
    """
    # Midt i timen, i UTC (normaltid − 1 time)
    tid_utc = vaer.index - pd.Timedelta(hours=1) + pd.Timedelta(minutes=30)
    dekl, omega = klima.solvinkler(tid_utc.tz_localize("UTC"))
    phi = np.radians(klima.BREDDEGRAD)
    beta = np.radians(helning_grader)
    gamma = np.radians(retning_grader)

    sin_h = np.sin(phi) * np.sin(dekl) + np.cos(phi) * np.cos(dekl) * np.cos(omega)
    # Vinkel mellom sollyset og panelets normal (Duffie & Beckman, likning 1.6.2)
    cos_inn = (np.sin(dekl) * np.sin(phi) * np.cos(beta)
               - np.sin(dekl) * np.cos(phi) * np.sin(beta) * np.cos(gamma)
               + np.cos(dekl) * np.cos(phi) * np.cos(beta) * np.cos(omega)
               + np.cos(dekl) * np.sin(phi) * np.sin(beta) * np.cos(gamma) * np.cos(omega)
               + np.cos(dekl) * np.sin(beta) * np.sin(gamma) * np.sin(omega))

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


def _per_MWp(p, vaer, retning_grader=0):
    """Produksjon (MW) per installert MWp, og innstrålingen på panelet."""
    G_panel = innstraling_paa_panel(vaer, p["helning_grader"], p["bakkerefleksjon"], retning_grader)
    T_panel = vaer["temperatur_C"] + p["oppvarming_C_per_W_per_m2"] * G_panel
    temperaturfaktor = 1 - p["temperaturkoeffisient_per_C"] * (T_panel - 25)
    andel = ((G_panel / 1000) * p["ytelsesfaktor"] * temperaturfaktor).clip(0, 1)
    return andel, G_panel


# --- Solceller på tak -------------------------------------------------------


def takflater(husholdninger):
    """Antall boliger og takflate per bolig, ut fra boligmassen i husholdningsscenarioet."""
    antall = husholdninger["innbyggere"] / husholdninger["personer_per_bolig"]
    typer = husholdninger["boligtyper"]
    sum_andel = sum(t["andel"] for t in typer.values())
    return {
        k: {"antall": antall * t["andel"] / sum_andel, "takflate_m2": t["areal_m2"] / t["etasjer"]}
        for k, t in typer.items()
    }


def installert_paa_tak_MW(p, boliger, andel_boliger):
    """Toppeffekt (MWp) når en andel av boligene får solceller på taket."""
    m2 = sum(b["antall"] * b["takflate_m2"] for b in boliger.values())
    return m2 * andel_boliger * p["utnyttbar_takandel"] * p["kWp_per_m2"] / 1000


def tak_per_MWp(p, vaer):
    """Produksjon per MWp for en blanding av sør-, øst- og vestvendte tak."""
    s = p["andel_sorvendt"]
    sor, G = _per_MWp(p, vaer, 0)
    ost, _ = _per_MWp(p, vaer, -90)
    vest, _ = _per_MWp(p, vaer, 90)
    return s * sor + (1 - s) / 2 * (ost + vest), G


def beregn(prod, vaer, navn="sol"):
    p = prod[navn]
    if navn == "sol_tak":
        installert = installert_paa_tak_MW(p, p["boliger"], p["andel_boliger_med_sol"])
        andel, G_panel = tak_per_MWp(p, vaer)
    else:
        installert = p["installert_MW"]
        andel, G_panel = _per_MWp(p, vaer)
    res = pd.DataFrame(
        {
            "innstraling_horisontal_W_per_m2": vaer["solinnstraling_W_per_m2"],
            "innstraling_panel_W_per_m2": G_panel,
            "produksjon_MW": andel * installert,
        },
        index=vaer.index,
    )
    res.attrs.update(navn=navn, installert_MW=installert)
    return res
