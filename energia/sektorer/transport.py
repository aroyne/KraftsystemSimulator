"""
Transport på Energia: personbiler, busser, ferger og tunge kjøretøy og maskiner.

Personbiler. Antall biler × km per år gir kjørelengden. En elbil bruker ca.
0,18 kWh/km, mer når det er kaldt (batteriet og kupeen må varmes). I tillegg går
ca. 10 % tapt i laderen. En bensin- eller dieselbil bruker ca. 6 liter per 100 km,
som er ca. 0,58 kWh/km: tre ganger så mye energi, fordi en forbrenningsmotor er en
varmekraftmaskin som bare gjør ca. 25–30 % av energien i drivstoffet om til arbeid.

Når bilene lades, avgjøres av ladeprofilen: når folk kommer hjem (ustyrt), om
natten (styrt), eller en blanding.

Busser og ferger lades i depot og ved kai.

Tunge kjøretøy og maskiner (varetransport, anleggsmaskiner, beredskap): energibehovet
regnes som diesel per innbygger, mest på hverdager. Den elektriske andelen bruker ca. 35 %
av energien i dieselen (elmotoren er mer effektiv) og lades om natten.
"""

import numpy as np
import pandas as pd

KOLONNER = {
    "el_personbiler_MW": "Lading av personbiler",
    "el_busser_MW": "Lading av busser",
    "el_ferger_MW": "Lading av ferger",
    "el_tunge_MW": "Lading av tunge kjøretøy og maskiner",
    "el_totalt_MW": "Strømforbruk totalt",
    "fossilt_drivstoff_MW": "Fossilt drivstoff (energi)",
    "co2_tonn": "CO₂-utslipp",
}

LADEVALG = {"hjemme": "Når folk kommer hjem (ustyrt)", "natt": "Om natten (styrt)",
            "blandet": "Halvparten av hver"}


def _profil(tid, liste):
    a = np.asarray(liste, dtype=float)
    return (a / a.sum())[tid.hour.values]


def beregn(p, vaer):
    """p: scenario["transport"], vaer: klima.hent_vaeraar()"""
    tid = vaer.index
    T = vaer["temperatur_C"]
    d = p["drivstoff"]
    prof = p["ladeprofiler"]

    # --- Personbiler ---------------------------------------------------------
    b = p["personbiler"]
    biler = p["innbyggere"] * b["biler_per_innbygger"]
    km_per_dag = biler * b["km_per_bil_aar"] / 365
    # Litt mindre kjøring i helgene, litt mer om sommeren
    ukefaktor = np.where(tid.dayofweek.values >= 5, 0.85, 1.06)
    sesong = 1 + 0.08 * np.cos(2 * np.pi * (tid.dayofyear.values - 200) / 365)
    km_dogn = pd.Series(km_per_dag * ukefaktor * sesong, index=tid)

    # Energibruk per km avhenger av døgnets temperatur
    T_dogn = T.groupby(tid.normalize()).transform("mean")
    kWh_per_km = b["elbil_kWh_per_km"] * (1 + b["kuldetillegg_per_C"] * np.clip(
        b["kuldetillegg_under_C"] - T_dogn.values, 0, None))
    el_dogn_MWh = km_dogn.values * b["elbil_andel"] * kWh_per_km * (1 + b["ladetap"]) / 1000

    if b["lading"] == "blandet":
        form = 0.5 * _profil(tid, prof["hjemme"]) + 0.5 * _profil(tid, prof["natt"])
    else:
        form = _profil(tid, prof[b["lading"]])
    # Døgnets energi fordeles over døgnets timer etter ladeprofilen
    el_bil = el_dogn_MWh / 24 * form * 24

    fossil_bil_MW = (km_dogn.values * (1 - b["elbil_andel"]) * b["fossilbil_liter_per_100km"] / 100
                     * d["kWh_per_liter"] / 1000 / 24)

    # --- Busser --------------------------------------------------------------
    bu = p["busser"]
    buss_km_dag = p["innbyggere"] * bu["km_per_innbygger_aar"] / 365 * ukefaktor
    el_buss = buss_km_dag * bu["elbuss_andel"] * bu["elbuss_kWh_per_km"] / 1000 * _profil(tid, prof["buss"])
    fossil_buss_MW = (buss_km_dag * (1 - bu["elbuss_andel"]) * bu["dieselbuss_liter_per_km"]
                      * d["kWh_per_liter"] / 1000 / 24)

    # --- Ferger --------------------------------------------------------------
    f = p["ferger"]
    ferge_MWh_dag = f["antall"] * f["GWh_per_ferge_aar"] * 1000 / 365
    el_ferge = np.full(len(tid), ferge_MWh_dag * f["elferge_andel"]) * _profil(tid, prof["ferge"])
    fossil_ferge_MW = np.full(len(tid), ferge_MWh_dag * (1 - f["elferge_andel"]) * f["diesel_faktor"] / 24)

    # --- Tunge kjøretøy og maskiner -------------------------------------------
    tu = p.get("tunge", {"el_faktor": 0.35, "typer": {}})
    helg = tid.dayofweek.values >= 5
    natt = _profil(tid, prof["natt"])
    el_tunge = np.zeros(len(tid))
    fossil_tunge_MW = np.zeros(len(tid))
    for t in tu["typer"].values():
        h = t["helgefaktor"]
        dagfaktor = np.where(helg, h, (7 - 2 * h) / 5)   # snittet over uka blir 1
        MWh_dag = p["innbyggere"] * t["kWh_diesel_per_innbygger_aar"] / 1000 / 365 * dagfaktor
        fossil_tunge_MW += MWh_dag * (1 - t["el_andel"]) / 24
        el_tunge += MWh_dag * t["el_andel"] * tu["el_faktor"] * natt

    fossil = fossil_bil_MW + fossil_buss_MW + fossil_ferge_MW + fossil_tunge_MW
    res = pd.DataFrame(
        {
            "temperatur_C": T,
            "el_personbiler_MW": el_bil,
            "el_busser_MW": el_buss,
            "el_ferger_MW": el_ferge,
            "el_tunge_MW": el_tunge,
            "elbil_kWh_per_km": kWh_per_km,
            "fossilt_drivstoff_MW": fossil,
            "co2_tonn": fossil / d["kWh_per_liter"] * d["co2_kg_per_liter"],  # MWh → 1000 l × kg/l = tonn
        },
        index=tid,
    )
    res["el_totalt_MW"] = res[["el_personbiler_MW", "el_busser_MW", "el_ferger_MW", "el_tunge_MW"]].sum(axis=1)
    res.attrs.update(biler=biler, p=p)
    return res


def nokkeltall(res, husholdninger=None):
    """husholdninger: resultat fra husholdningsmodellen, for å se effekten på topplasten."""
    p = res.attrs["p"]
    b = p["personbiler"]
    GWh = res["el_totalt_MW"].sum() / 1000
    t = {
        "Strømforbruk (GWh/år)": GWh,
        "  – personbiler (GWh)": res["el_personbiler_MW"].sum() / 1000,
        "  – busser (GWh)": res["el_busser_MW"].sum() / 1000,
        "  – ferger (GWh)": res["el_ferger_MW"].sum() / 1000,
        "  – tunge kjøretøy og maskiner (GWh)": res["el_tunge_MW"].sum() / 1000,
        "Høyeste lading (MW)": res["el_totalt_MW"].max(),
        "Tidspunkt for høyeste lading": res["el_totalt_MW"].idxmax().strftime("%d.%m. kl. %H"),
        "Antall personbiler": res.attrs["biler"],
        "Elbil: snitt energibruk (kWh/km)": res["elbil_kWh_per_km"].mean(),
        "Elbil: energibruk kaldeste dag (kWh/km)": res["elbil_kWh_per_km"].max(),
        "Fossilbil: energibruk (kWh/km)": b["fossilbil_liter_per_100km"] / 100 * p["drivstoff"]["kWh_per_liter"],
        "Fossilt drivstoff (GWh)": res["fossilt_drivstoff_MW"].sum() / 1000,
        "CO₂-utslipp (tonn/år)": res["co2_tonn"].sum(),
    }
    if husholdninger is not None:
        sum_ = husholdninger["el_totalt_MW"] + res["el_totalt_MW"]
        t["Husholdninger alene: topplast (MW)"] = husholdninger["el_totalt_MW"].max()
        t["Husholdninger + transport: topplast (MW)"] = sum_.max()
    return t
