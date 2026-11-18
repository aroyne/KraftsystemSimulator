"""
Varmekraft: hvor mye av energien i brenselet blir til strøm, og hvor blir resten av?

Carnots virkningsgrad er den høyeste andelen av varmen som kan bli arbeid:

    η_Carnot = 1 − T_kald / T_varm          (temperaturer i kelvin)

T_varm er temperaturen på dampen eller forbrenningsgassen, T_kald er temperaturen
der spillvarmen avgis (kondensatoren). Ekte kraftverk når en andel av Carnot.

Kondenskraft: spillvarmen avgis til sjøvann ved ca. 30 °C og går tapt.

Kraftvarme: spillvarmen tas ut ved høyere temperatur, slik at den kan varme
fjernvarmevannet (ca. 90 °C). Da øker T_kald, Carnot-grensen synker, og
strømandelen blir lavere. Til gjengjeld blir nesten all resten nyttig varme.

Energibalanse (per kWh brensel):
    brensel = strøm + nyttig varme (fjernvarme) + spillvarme + tap (røykgass)
"""

import numpy as np
import pandas as pd

KELVIN = 273.15


def virkningsgrader(tp, type_navn, kraftvarme):
    """Andel av brenselet som blir strøm, fjernvarme, spillvarme og tap."""
    t = tp["typer"][type_navn]
    T_varm = t["T_varm_C"] + KELVIN
    T_kald_kondens = tp["kondensator_C"] + KELVIN
    T_kald_kv = tp["fjernvarme_tur_C"] + tp["kondensator_over_fjernvarme_C"] + KELVIN

    carnot_kondens = 1 - T_kald_kondens / T_varm
    el_kondens = t["carnot_andel"] * carnot_kondens
    if not kraftvarme:
        return {"carnot": carnot_kondens, "strom": el_kondens, "fjernvarme": 0.0,
                "spillvarme": 1 - el_kondens - t["tap"], "tap": t["tap"]}

    if t["kraftvarme_paavirker_el"]:
        carnot = 1 - T_kald_kv / T_varm
        el = t["carnot_andel"] * carnot
    else:  # gassturbin: varmen hentes fra eksosen, strømmen påvirkes ikke
        carnot, el = carnot_kondens, el_kondens
    return {"carnot": carnot, "strom": el, "fjernvarme": 1 - el - t["tap"], "spillvarme": 0.0,
            "tap": t["tap"]}


def avfall_MW_brensel(tp, innbyggere):
    """Brenselseffekt (MW) avfallet på øya holder til, gjennom året."""
    a = tp["avfall"]
    MWh = innbyggere * a["avfall_kg_per_person_aar"] / 1000 * a["brennverdi_kWh_per_kg"]  # tonn × kWh/kg
    return MWh / (8760 * tp["tilgjengelighet"])


def beregn(tp, vaer, type_navn, kraftvarme, fjernvarmebehov_MW=None, brensel=None, innbyggere=None):
    """Drift time for time.

    Kondenskraft: full effekt (× tilgjengelighet) hele året.
    Kraftvarme: styres etter fjernvarmebehovet; strømmen følger varmen.
    Typer med jevn_drift (avfall) går jevnt; varme som ikke trengs, blir spillvarme.
    Avfallsforbrenning: kan ikke brenne mer enn avfallsmengden (innbyggere × kg per person).
    brensel: {"kull": {...co2_kg_per_kWh}, "gass": {...}} for CO₂.
    """
    v = virkningsgrader(tp, type_navn, kraftvarme)
    inst = tp["installert_MW"]
    if type_navn == "avfall" and innbyggere:
        # Kan ikke brenne mer avfall enn det som finnes
        inst = min(inst, avfall_MW_brensel(tp, innbyggere) * v["strom"])
    n = len(vaer)
    jevn = tp["typer"][type_navn].get("jevn_drift", False)
    overskuddsvarme = np.zeros(n)
    if kraftvarme and jevn:
        # Går jevnt (f.eks. avfall som må brennes); varme som ikke trengs, blir spillvarme
        behov = np.zeros(n) if fjernvarmebehov_MW is None else np.asarray(fjernvarmebehov_MW)
        el = np.full(n, inst * tp["tilgjengelighet"])
        produsert = el * v["fjernvarme"] / v["strom"]
        varme = np.minimum(behov, produsert)
        overskuddsvarme = produsert - varme
    elif kraftvarme:
        varmekapasitet = inst * v["fjernvarme"] / v["strom"] * tp["tilgjengelighet"]
        behov = np.zeros(n) if fjernvarmebehov_MW is None else np.asarray(fjernvarmebehov_MW)
        varme = np.minimum(behov, varmekapasitet)
        el = varme * v["strom"] / v["fjernvarme"]
    else:
        el = np.full(n, inst * tp["tilgjengelighet"])
        varme = np.zeros(n)
        behov = np.zeros(n) if fjernvarmebehov_MW is None else np.asarray(fjernvarmebehov_MW)
    brensel_MW = el / v["strom"]
    b = tp["typer"][type_navn]["brensel"]
    co2_kg_per_kWh = (brensel or {}).get(b, {}).get("co2_kg_per_kWh", 0.0)
    res = pd.DataFrame(
        {
            "produksjon_MW": el,
            "fjernvarme_MW": varme,
            "fjernvarmebehov_MW": behov,
            "brensel_MW": brensel_MW,
            "spillvarme_MW": brensel_MW * v["spillvarme"] + overskuddsvarme,
            "tap_MW": brensel_MW * v["tap"],
            "co2_tonn": brensel_MW * co2_kg_per_kWh,  # MWh × kg/kWh = tonn
        },
        index=vaer.index,
    )
    if type_navn == "avfall" and innbyggere:
        res.attrs["avfall_tonn"] = innbyggere * tp["avfall"]["avfall_kg_per_person_aar"] / 1000
        res.attrs["avfall_brent_tonn"] = res["brensel_MW"].sum() / tp["avfall"]["brennverdi_kWh_per_kg"]
    res.attrs.update(virkningsgrader=v, installert_MW=inst, type=type_navn, kraftvarme=kraftvarme,
                     navn=tp["typer"][type_navn]["navn"])
    return res
