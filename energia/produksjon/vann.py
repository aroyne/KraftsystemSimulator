"""
Vannkraft.

1. Tilsig. Nedbøren i fjellet er større enn på Landvik (nedbørsfaktor), og det
   er kaldere (temperaturen faller ca. 0,6 °C per 100 m). Under ca. 0 °C kommer
   nedbøren som snø og blir liggende til våren. Snøen smelter i takt med hvor
   mange grader det er over 0 (graddagsmetoden). En del av vannet fordamper
   (avrenningsfaktor). Myr, grunnvann og innsjøer forsinker vannet på vei til
   kraftverket.

2. Energi. Vann som faller høyden h gir energien E = m · g · h. Med
   virkningsgrad η blir hver kubikkmeter vann til
       E = ρ · g · h · η     (ρ = 1000 kg/m³, g = 9,81 m/s²)
   Med 543 m fallhøyde og η = 0,87 gir 1 m³ vann ca. 1,3 kWh.

3. Magasin. Vannet kan lagres og brukes når det trengs. Her produserer
   kraftverket jevnt gjennom året (normalårets snittilsig). Blir magasinet fullt,
   kjøres turbinene for fullt, og det som ikke får plass renner over (flomtap).
   Blir det tomt, kan kraftverket bare produsere det som renner inn.
   Elvekraftverk har ikke magasin og produserer det elva gir.
"""

from functools import lru_cache

import numpy as np
import pandas as pd

from energia import klima

RHO = 1000  # kg/m³
G = 9.81  # m/s²
FORSINKELSE_TIMER = 10 * 24  # tidskonstant for myr, grunnvann og innsjøer


def kWh_per_m3(p):
    return RHO * G * p["fallhoyde_m"] * p["virkningsgrad"] / 3.6e6


def magasin_GWh(p):
    """Energien i et fullt magasin, regnet som strøm ut av kraftverket."""
    return p["magasin_mill_m3"] * kWh_per_m3(p)  # mill. m³ · kWh/m³ = GWh


def _snø_og_avrenning(nedbor_mm, T_felt, p):
    """Snømodell og naturlig forsinkelse, time for time. Returnerer (snø_mm, avrenning_mm)."""
    smelt_per_time = p["smeltefaktor_mm_per_C_dogn"] / 24
    k = 1 / FORSINKELSE_TIMER
    n = len(nedbor_mm)

    def kjør(sno, lager):
        sno_ut = np.empty(n)
        ut = np.empty(n)
        for i in range(n):
            T = T_felt[i]
            if T < p["snogrense_C"]:
                sno += nedbor_mm[i]
                regn = 0.0
            else:
                regn = nedbor_mm[i]
            smelt = min(sno, smelt_per_time * T) if T > 0 else 0.0
            sno -= smelt
            lager += (regn + smelt) * p["avrenningsfaktor"]
            utlop = lager * k
            lager -= utlop
            sno_ut[i] = sno
            ut[i] = utlop
        return sno_ut, ut, sno, lager

    # Starttilstand: kjør året én gang først, og bruk tilstanden ved årets slutt
    _, _, sno0, lager0 = kjør(0.0, 0.0)
    sno_ut, ut, _, _ = kjør(sno0, lager0)
    return sno_ut, ut


def tilsig(p, vaer):
    """Tilsig til kraftverket, time for time."""
    T_felt = vaer["temperatur_C"].values - p["temperaturfall_C_per_100m"] * p["feltets_middelhoyde_moh"] / 100
    nedbor = vaer["nedbor_mm"].values * p["nedborsfaktor"]
    sno, avrenning_mm = _snø_og_avrenning(nedbor, T_felt, p)
    m3_per_time = avrenning_mm / 1000 * p["nedborfelt_km2"] * 1e6
    return pd.DataFrame(
        {
            "temperatur_felt_C": T_felt,
            "nedbor_felt_mm": nedbor,
            "snomagasin_mm": sno,  # vannmengden som ligger som snø
            "tilsig_m3_per_s": m3_per_time / 3600,
            "tilsig_MW": m3_per_time * kWh_per_m3(p) / 1000,
        },
        index=vaer.index,
    )


@lru_cache(maxsize=32)
def _normalaarstilsig_GWh(parametre):
    p = dict(parametre)
    aar = klima.tilgjengelige_aar()
    return float(np.mean([tilsig(p, klima.hent_vaeraar(a))["tilsig_MW"].sum() / 1000 for a in aar]))


def normalaarstilsig_GWh(p):
    """Gjennomsnittlig årstilsig (som energi) over alle værårene."""
    noekler = ["nedborfelt_km2", "fallhoyde_m", "virkningsgrad", "nedborsfaktor", "avrenningsfaktor",
               "feltets_middelhoyde_moh", "temperaturfall_C_per_100m", "snogrense_C",
               "smeltefaktor_mm_per_C_dogn"]
    return _normalaarstilsig_GWh(tuple((k, p[k]) for k in noekler))


def kjor_magasin(tilsig_MW, onsket_MW, magasin_GWh, turbin_MW, start_GWh):
    """Kjører et magasinkraftverk time for time.

    tilsig_MW, onsket_MW: tidsserier (MW). Kraftverket prøver å levere onsket_MW,
    begrenset av turbinene og vannet i magasinet. Returnerer (produksjon, fylling, flomtap).
    """
    n = len(tilsig_MW)
    prod = np.empty(n)
    fylling = np.empty(n)
    flomtap = np.empty(n)
    M = start_GWh * 1000  # MWh
    Mmaks = magasin_GWh * 1000
    for i in range(n):
        M += tilsig_MW[i]
        p = min(onsket_MW[i], turbin_MW, M)
        M -= p
        tap = 0.0
        if M > Mmaks:  # fullt magasin: kjør mer, resten renner over
            ekstra = min(M - Mmaks, turbin_MW - p)
            p += ekstra
            M -= ekstra
            tap = max(M - Mmaks, 0.0)
            M -= tap
        prod[i], fylling[i], flomtap[i] = p, M, tap
    return prod, fylling / 1000, flomtap


def beregn(prod, vaer, navn="vannkraft"):
    p = prod[navn]
    t = tilsig(p, vaer)
    res = t.copy()

    if "magasin_mill_m3" in p:  # magasinkraftverk
        normal = normalaarstilsig_GWh(p)
        magasin = magasin_GWh(p)
        jevn_MW = normal * 1000 / 8760
        produksjon, fylling, flomtap = kjor_magasin(
            t["tilsig_MW"].values, np.full(len(t), jevn_MW), magasin,
            p["installert_MW"], p["startfylling"] * magasin)
        res["magasin_GWh"] = fylling
        res["fyllingsgrad"] = fylling / magasin if magasin > 0 else 0.0
        res.attrs.update(magasin_GWh=magasin, normalaarstilsig_GWh=normal)
    else:  # elvekraft: produserer det elva gir
        produksjon = np.minimum(t["tilsig_MW"].values, p["installert_MW"])
        flomtap = t["tilsig_MW"].values - produksjon
        res.attrs.update(magasin_GWh=0.0)

    res["produksjon_MW"] = produksjon
    res["flomtap_MW"] = flomtap
    res.attrs.update(navn=navn, installert_MW=p["installert_MW"])
    return res
