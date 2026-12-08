"""
Energibruk i tjenesteyting og turisme: kontorer, skoler, sykehus, butikker og hoteller.

Hver byggtype har et energibehov per m² per år, fordelt på formål:
  - oppvarming:  avhenger av utetemperaturen (som for boligene)
  - varmtvann, belysning og utstyr (inkl. ventilasjon): følger åpningstidene
  - kjøling:     trengs når det er varmt ute og bygget er i bruk

Tallene per m² gjelder et normalår. I et kaldt år blir oppvarmingen større,
i et varmt år kjølingen. Hotellenes areal beregnes fra antall turister, og
forbruket til varmtvann og utstyr følger hvor mange gjester det er hver måned.

Alle resultater er gjennomsnittlig effekt hver time (MW = MWh per time).
"""

from functools import lru_cache

import numpy as np
import pandas as pd

from energia import klima
from energia.produksjon import sol

FORMAAL = ["oppvarming", "varmtvann", "belysning", "utstyr", "kjoling"]

KOLONNER = {
    "el_oppvarming_MW": "Strøm til oppvarming",
    "el_varmtvann_MW": "Strøm til varmtvann",
    "el_belysning_MW": "Strøm til belysning",
    "el_utstyr_MW": "Strøm til utstyr og ventilasjon",
    "el_kjoling_MW": "Strøm til kjøling",
    "el_totalt_MW": "Strømforbruk totalt",
    "varmebehov_MW": "Varmebehov (rom og varmtvann)",
    "kjolebehov_MW": "Kjølebehov",
    "fjernvarme_MW": "Fjernvarme levert",
    "varme_oppvarming_MW": "Varmebehov, oppvarming",
    "varme_varmtvann_MW": "Varmebehov, varmtvann",
    "varme_direkte_el_MW": "Varme fra direkte elektrisk oppvarming",
    "varme_varmepumpe_MW": "Varme fra varmepumper",
    "el_varmepumpe_MW": "Strøm til varmepumpene",
}


# ---------------------------------------------------------------------------
# Tidsprofiler
# ---------------------------------------------------------------------------


def _aapen(tid, aapning):
    """1 når bygget er åpent, grunnlast ellers. Tar hensyn til ferier."""
    time = tid.hour.values
    ukedag = tid.dayofweek.values
    profil = np.full(len(tid), float(aapning["grunnlast"]))
    for dager, noekkel in [(ukedag < 5, "hverdag"), (ukedag == 5, "lordag"), (ukedag == 6, "sondag")]:
        intervall = aapning.get(noekkel)
        if intervall:
            fra, til = intervall
            profil[dager & (time >= fra) & (time < til)] = 1.0
    for maaned, faktor in (aapning.get("ferie") or {}).items():
        i_ferie = tid.month.values == int(maaned)
        profil[i_ferie] = np.maximum(profil[i_ferie] * faktor, aapning["grunnlast"] * faktor)
    return profil


def _oppvarmingsform(T, p):
    """Varmebehov (uskalert): graddager under balansetemperaturen, med termisk treghet."""
    tau = p["termisk_tidskonstant_timer"]
    T_glattet = T.ewm(alpha=1 - np.exp(-1 / tau)).mean()
    return (p["balansetemperatur_C"] - T_glattet).clip(lower=0).values


def _kjoleform(T, aapen, p):
    """Kjølebehov (uskalert): grader over grensen, mest når bygget er i bruk."""
    return np.clip(T.values - p["kjoling_over_C"], 0, None) * aapen


@lru_cache(maxsize=64)
def _normalaar(noekkel, balanse, kjolegrense, tau, aapning_tekst):
    """Snitt over alle værår av de uskalerte formene, så kWh/m² gjelder et normalår."""
    import ast
    aapning = ast.literal_eval(aapning_tekst)
    p = {"balansetemperatur_C": balanse, "kjoling_over_C": kjolegrense, "termisk_tidskonstant_timer": tau}
    opp, kjol = [], []
    for aar in klima.tilgjengelige_aar():
        v = klima.hent_vaeraar(aar)
        opp.append(_oppvarmingsform(v["temperatur_C"], p).sum())
        kjol.append(_kjoleform(v["temperatur_C"], _aapen(v.index, aapning), p).sum())
    return float(np.mean(opp)), float(np.mean(kjol))


# ---------------------------------------------------------------------------
# Areal
# ---------------------------------------------------------------------------


def arealer(p):
    """Areal (m²) per byggtype. Hotellarealet beregnes fra turismen."""
    t = p["turisme"]
    rom = t["gjestedogn_per_aar"] / (365 * t["belegg"] * t["gjester_per_rom"])
    a = {}
    for k, b in p["byggtyper"].items():
        a[k] = rom * t["m2_per_rom"] if k == "hotell" else b["m2_per_innbygger"] * p["innbyggere"]
    return a


# ---------------------------------------------------------------------------
# Beregning
# ---------------------------------------------------------------------------


def beregn(p, vaer, sol_tak=None):
    """Beregner energibruk i tjenesteyting og turisme for hver time i et værår.

    p:       scenario["tjenesteyting"]
    vaer:    klima.hent_vaeraar()
    sol_tak: scenario["produksjon"]["sol_tak"] (trengs bare med solceller)
    """
    tid = vaer.index
    T = vaer["temperatur_C"]
    dag = tid.dayofyear.values
    areal = arealer(p)
    oppv_faktor = p["energistandarder"][p["energistandard"]]["oppvarmingsfaktor"]
    opp_form = _oppvarmingsform(T, p)
    lys_sesong = 1 + 0.2 * np.cos(2 * np.pi * (dag - 355) / 365)

    # Gjester per måned i forhold til snittet (for hotellene)
    fordeling = np.asarray(p["turisme"]["maanedsfordeling"], dtype=float)
    gjestefaktor = (fordeling / fordeling.mean())[tid.month.values - 1]

    varme = {f: np.zeros(len(tid)) for f in FORMAAL}  # behov (MW) per formål
    el_per_type = {}
    for k, b in p["byggtyper"].items():
        aapning = p["aapningstider"][b["profil"]]
        aapen = _aapen(tid, aapning)
        normal_opp, normal_kjol = _normalaar(
            k, p["balansetemperatur_C"], p["kjoling_over_C"], p["termisk_tidskonstant_timer"],
            repr(aapning))
        kWh = b["kWh_per_m2"]
        A = areal[k]
        aktivitet = aapen * (gjestefaktor if k == "hotell" else 1.0)

        behov = {
            "oppvarming": A * kWh["oppvarming"] * oppv_faktor * opp_form / normal_opp,
            "kjoling": A * kWh["kjoling"] * _kjoleform(T, aapen, p) / normal_kjol if normal_kjol else 0 * aapen,
            "varmtvann": A * kWh["varmtvann"] * aktivitet / aktivitet.sum(),
            "belysning": A * kWh["belysning"] * aapen * lys_sesong / (aapen * lys_sesong).sum(),
            "utstyr": A * kWh["utstyr"] * aktivitet / aktivitet.sum(),
        }
        behov = {f: v / 1000 for f, v in behov.items()}  # kWh per time → MW
        for f in FORMAAL:
            varme[f] += behov[f]
        el_per_type[k] = behov  # strøm per type beregnes under

    o = p["oppvarming"]
    sum_o = sum(o.values())
    andel_el = (o["direkte_elektrisk"] + o["varmepumpe"] / p["cop_varmepumpe"]) / sum_o
    andel_fjv = o["fjernvarme"] / sum_o

    def strom(behov):
        return {
            "oppvarming": behov["oppvarming"] * andel_el,
            "varmtvann": behov["varmtvann"] * andel_el,
            "belysning": behov["belysning"],
            "utstyr": behov["utstyr"],
            "kjoling": behov["kjoling"] / p["cop_kjoling"],
        }

    el = strom(varme)
    res = pd.DataFrame(
        {
            "temperatur_C": T,
            **{f"el_{f}_MW": el[f] for f in FORMAAL},
        },
        index=tid,
    )
    res["el_totalt_MW"] = res[[f"el_{f}_MW" for f in FORMAAL]].sum(axis=1)
    res["varmebehov_MW"] = varme["oppvarming"] + varme["varmtvann"]
    res["kjolebehov_MW"] = varme["kjoling"]
    res["fjernvarme_MW"] = res["varmebehov_MW"] * andel_fjv
    res["varme_oppvarming_MW"] = varme["oppvarming"]
    res["varme_varmtvann_MW"] = varme["varmtvann"]
    res["varme_direkte_el_MW"] = res["varmebehov_MW"] * o["direkte_elektrisk"] / sum_o
    res["varme_varmepumpe_MW"] = res["varmebehov_MW"] * o["varmepumpe"] / sum_o
    res["el_varmepumpe_MW"] = res["varme_varmepumpe_MW"] / p["cop_varmepumpe"]
    for k, behov in el_per_type.items():
        res[f"el_{k}_MW"] = sum(strom(behov).values())

    # Solceller på flate tak
    s = p["solceller"]
    takflate = sum(areal[k] / b["etasjer"] for k, b in p["byggtyper"].items())
    sol_MWp = 0.0
    sol_MW = np.zeros(len(tid))
    if s["andel_bygg"] > 0:
        if sol_tak is None:
            raise ValueError("Solceller krever tekniske forutsetninger (sol_tak).")
        sp = {**sol_tak, "helning_grader": s["helning_grader"], "andel_sorvendt": s["andel_sorvendt"]}
        sol_MWp = takflate * s["andel_bygg"] * s["utnyttbar_takandel"] * sp["kWp_per_m2"] / 1000
        per_MWp, _ = sol.tak_per_MWp(sp, vaer)
        sol_MW = per_MWp.values * sol_MWp
    res["sol_tak_MW"] = sol_MW
    res["egenforbruk_sol_MW"] = np.minimum(res["el_totalt_MW"], sol_MW)
    res["overskudd_sol_MW"] = sol_MW - res["egenforbruk_sol_MW"]
    res["el_fra_nettet_MW"] = res["el_totalt_MW"] - res["egenforbruk_sol_MW"]

    res.attrs.update(areal_m2=areal, takflate_m2=takflate, sol_MWp=sol_MWp,
                     innbyggere=p["innbyggere"], gjestedogn=p["turisme"]["gjestedogn_per_aar"],
                     byggnavn={k: b["navn"] for k, b in p["byggtyper"].items()})
    return res


def nokkeltall(res):
    topp = res["el_totalt_MW"].idxmax()
    el_GWh = res["el_totalt_MW"].sum() / 1000
    sol_GWh = res["sol_tak_MW"].sum() / 1000
    a = res.attrs
    t = {
        "Strømforbruk (GWh/år)": el_GWh,
        "  – oppvarming (GWh)": res["el_oppvarming_MW"].sum() / 1000,
        "  – varmtvann (GWh)": res["el_varmtvann_MW"].sum() / 1000,
        "  – belysning (GWh)": res["el_belysning_MW"].sum() / 1000,
        "  – utstyr og ventilasjon (GWh)": res["el_utstyr_MW"].sum() / 1000,
        "  – kjøling (GWh)": res["el_kjoling_MW"].sum() / 1000,
        "Høyeste timeforbruk, topplast (MW)": res["el_totalt_MW"].max(),
        "Tidspunkt for topplast": topp.strftime("%d.%m. kl. %H"),
        "Strøm per innbygger (kWh/år)": el_GWh * 1e6 / a["innbyggere"],
        "Næringsareal (millioner m²)": sum(a["areal_m2"].values()) / 1e6,
        "  – derav hoteller (millioner m²)": a["areal_m2"].get("hotell", 0) / 1e6,
        "Fjernvarme (GWh)": res["fjernvarme_MW"].sum() / 1000,
        "Solceller på tak (MWp)": a["sol_MWp"],
        "Solproduksjon (GWh)": sol_GWh,
        "  – brukt i byggene (%)": 100 * res["egenforbruk_sol_MW"].sum() / 1000 / sol_GWh
        if sol_GWh > 0 else float("nan"),
    }
    for k, navn in a["byggnavn"].items():
        t[f"{navn} (GWh)"] = res[f"el_{k}_MW"].sum() / 1000
    return t
