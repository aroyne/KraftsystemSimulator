"""Innstråling og effekt fra solcellepaneler: solposisjon, klarværsmodell og innstråling på panelet.

Samme modeller som Python-biblioteket pvlib, skrevet med numpy så de kan kjøres i nettleseren
(solcelleappen, apper/solceller/) uten pvlib:

  - solposisjon: NOAAs algoritme (Meeus), med lysbrytning i atmosfæren
  - klarvær: Ineichen og Perez (2002), med Linke-turbiditet fra Remund mfl. (2003)
  - innstråling på et skrått panel (POA): Hay og Davies (1980), med refleksjon fra bakken
  - effekt: NOCT-modell for celletemperaturen og en temperaturkoeffisient for effekten

Vinkler er i grader. Asimut måles fra nord, med klokka: 90° = øst, 180° = sør, 270° = vest.
"""

from functools import lru_cache
from pathlib import Path

import numpy as np
import pandas as pd

SOLKONSTANT = 1366.1   # W/m², som i pvlib (Spencer)
ALBEDO = 0.25          # andel av lyset som bakken reflekterer (pvlib-standard)


def _rad(x):
    return np.radians(x)


def _grader(x):
    return np.degrees(x)


# ===========================================================================
# Solposisjon
# ===========================================================================

def solposisjon(tid, bredde, lengde):
    """Solens posisjon sett fra (bredde, lengde) til tidspunktene tid (med tidssone).

    Gir en DataFrame med zenit (vinkel fra loddlinjen), tilsynelatende zenit (med lysbrytning),
    solhøyde og asimut, i grader. NOAAs solkalkulator, som bygger på Meeus (1991)."""
    tid = pd.DatetimeIndex(tid)
    utc = tid.tz_convert("UTC")
    jd = utc.to_julian_date().values
    T = (jd - 2451545.0) / 36525.0                                   # julianske århundrer siden J2000

    L0 = np.mod(280.46646 + T * (36000.76983 + T * 0.0003032), 360)   # middellengde (°)
    M = 357.52911 + T * (35999.05029 - 0.0001537 * T)                 # middelanomali (°)
    e = 0.016708634 - T * (0.000042037 + 0.0000001267 * T)            # jordbanens eksentrisitet
    C = (np.sin(_rad(M)) * (1.914602 - T * (0.004817 + 0.000014 * T))
         + np.sin(_rad(2 * M)) * (0.019993 - 0.000101 * T) + np.sin(_rad(3 * M)) * 0.000289)
    sann_lengde = L0 + C
    omega = 125.04 - 1934.136 * T
    lambda_ = sann_lengde - 0.00569 - 0.00478 * np.sin(_rad(omega))  # tilsynelatende lengde
    eps0 = 23 + (26 + (21.448 - T * (46.815 + T * (0.00059 - T * 0.001813))) / 60) / 60
    eps = eps0 + 0.00256 * np.cos(_rad(omega))                        # jordaksens helning
    deklinasjon = _grader(np.arcsin(np.sin(_rad(eps)) * np.sin(_rad(lambda_))))

    y = np.tan(_rad(eps / 2)) ** 2
    tidsjevning = 4 * _grader(y * np.sin(2 * _rad(L0)) - 2 * e * np.sin(_rad(M))
                              + 4 * e * y * np.sin(_rad(M)) * np.cos(2 * _rad(L0))
                              - 0.5 * y * y * np.sin(4 * _rad(L0)) - 1.25 * e * e * np.sin(2 * _rad(M)))  # minutter

    minutter_utc = (utc.hour.values * 60 + utc.minute.values + utc.second.values / 60)
    soltid = np.mod(minutter_utc + tidsjevning + 4 * lengde, 1440)    # sann soltid (minutter)
    timevinkel = soltid / 4 - 180                                     # 0 når sola står høyest

    phi, d, h = _rad(bredde), _rad(deklinasjon), _rad(timevinkel)
    cos_z = np.clip(np.sin(phi) * np.sin(d) + np.cos(phi) * np.cos(d) * np.cos(h), -1, 1)
    zenit = _grader(np.arccos(cos_z))
    hoyde = 90 - zenit

    # Asimut fra nord, med klokka
    sin_z = np.sin(_rad(zenit))
    with np.errstate(invalid="ignore", divide="ignore"):
        cos_az = (np.sin(phi) * cos_z - np.sin(d)) / (np.cos(phi) * sin_z)
    az = _grader(np.arccos(np.clip(np.nan_to_num(cos_az), -1, 1)))
    asimut = np.where(timevinkel > 0, np.mod(az + 180, 360), np.mod(540 - az, 360))

    # Lysbrytning i atmosfæren løfter sola litt (NOAA)
    te = np.tan(_rad(hoyde))
    with np.errstate(invalid="ignore", divide="ignore"):
        brytning = np.select(
            [hoyde > 85, hoyde > 5, hoyde > -0.575],
            [0.0,
             58.1 / te - 0.07 / te ** 3 + 0.000086 / te ** 5,
             1735 + hoyde * (-518.2 + hoyde * (103.4 + hoyde * (-12.79 + hoyde * 0.711)))],
            -20.772 / te) / 3600
    tilsynelatende_hoyde = hoyde + brytning

    return pd.DataFrame({
        "zenit": zenit, "tilsynelatende_zenit": 90 - tilsynelatende_hoyde,
        "solhoyde": tilsynelatende_hoyde, "asimut": asimut,
    }, index=tid)


# ===========================================================================
# Klarvær
# ===========================================================================

def ekstraterrestrisk(tid):
    """Innstrålingen vinkelrett på solstrålene utenfor atmosfæren (W/m²), Spencer (1971)."""
    dag = pd.DatetimeIndex(tid).dayofyear.values
    B = 2 * np.pi * (dag - 1) / 365
    return SOLKONSTANT * (1.00011 + 0.034221 * np.cos(B) + 0.00128 * np.sin(B)
                          + 0.000719 * np.cos(2 * B) + 0.000077 * np.sin(2 * B))


def luftmasse(tilsynelatende_zenit, hoyde_m=0.0):
    """Hvor mye atmosfære lyset går gjennom, i forhold til rett ned ved havnivå.
    Kasten og Young (1989), korrigert for lufttrykket i høyden."""
    z = np.asarray(tilsynelatende_zenit, dtype=float)
    with np.errstate(invalid="ignore"):
        relativ = 1 / (np.cos(_rad(z)) + 0.50572 * (96.07995 - z) ** -1.6364)
    relativ = np.where(z < 90, relativ, np.nan)
    trykk = 100 * ((44331.514 - hoyde_m) / 11880.516) ** (1 / 0.1902632)
    return relativ * trykk / 101325


def _linkefil():
    her = Path(__file__).resolve().parent
    for mappe in (her.parent / "data" / "solceller", her / "data" / "solceller"):
        if (mappe / "linke.npz").exists():
            return mappe / "linke.npz"
    raise FileNotFoundError("Finner ikke data/solceller/linke.npz")


@lru_cache(maxsize=1)
def _linkegrid():
    return np.load(_linkefil())["linke"]


def linke_maaned(bredde, lengde):
    """Linke-turbiditeten (uklarheten i lufta) midt i hver måned, jan–des, på et 1°-rutenett."""
    rad = int(np.clip(np.floor(90 - bredde), 0, 179))
    kol = int(np.clip(np.floor(lengde + 180), 0, 359))
    return _linkegrid()[rad, kol, :].astype(float) / 20


def linke(tid, bredde, lengde, maaned=None):
    """Linke-turbiditeten interpolert mellom månedene (verdiene gjelder midt i måneden), som i pvlib."""
    lts = np.asarray(maaned if maaned is not None else linke_maaned(bredde, lengde), dtype=float)
    tid = pd.DatetimeIndex(tid).tz_convert("UTC")
    lts = np.concatenate([[lts[-1]], lts, [lts[0]]])
    ut = np.empty(len(tid))
    for skuddaar in (False, True):
        dager = np.array([31, 29 if skuddaar else 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31])
        midt = np.concatenate([[-dager[-1] / 2], np.cumsum(dager) - dager / 2, [sum(dager) + dager[0] / 2]])
        valgt = tid.is_leap_year == skuddaar
        ut[valgt] = np.interp(tid.dayofyear.values[valgt], midt, lts)
    return ut


def klarvaer(tid, sol, hoyde_m=0.0, linke_turbiditet=None, bredde=None, lengde=None):
    """Innstråling en skyfri dag: global (GHI), direkte (DNI) og diffus (DHI), i W/m².
    Ineichen og Perez (2002), som pvlib.clearsky.ineichen."""
    tl = linke_turbiditet if linke_turbiditet is not None else linke(tid, bredde, lengde)
    am = luftmasse(sol["tilsynelatende_zenit"].values, hoyde_m)
    E0 = ekstraterrestrisk(tid)
    cos_z = np.maximum(np.cos(_rad(sol["tilsynelatende_zenit"].values)), 0)
    fh1, fh2 = np.exp(-hoyde_m / 8000), np.exp(-hoyde_m / 1250)
    cg1, cg2 = 5.09e-05 * hoyde_m + 0.868, 3.92e-05 * hoyde_m + 0.0387
    ghi = cg1 * E0 * cos_z * np.fmax(np.exp(-cg2 * am * (fh1 + fh2 * (tl - 1))), 0)
    ghi = np.nan_to_num(ghi)
    b = 0.664 + 0.163 / fh1
    bnci = E0 * np.fmax(np.nan_to_num(b * np.exp(-0.09 * am * (tl - 1))), 0)
    with np.errstate(divide="ignore", invalid="ignore"):
        bnci_2 = ghi * np.fmin(np.fmax((1 - (0.1 - 0.2 * np.exp(-tl)) / (0.1 + 0.882 / fh1)) / cos_z, 0), 1e20)
    dni = np.nan_to_num(np.minimum(bnci, bnci_2))
    dhi = ghi - dni * cos_z
    return pd.DataFrame({"ghi": ghi, "dni": dni, "dhi": dhi, "ekstraterrestrisk": E0}, index=sol.index)


# ===========================================================================
# Innstråling på panelet
# ===========================================================================

def cos_innfall(vinkel, retning, sol):
    """Cosinus til vinkelen mellom solstrålene og normalen til panelet (negativ: sola er bak panelet)."""
    z, a = _rad(sol["tilsynelatende_zenit"].values), _rad(sol["asimut"].values)
    v, r = _rad(vinkel), _rad(retning)
    return np.cos(v) * np.cos(z) + np.sin(v) * np.sin(z) * np.cos(a - r)


def innstraling_panel(vinkel, retning, sol, kv, albedo=ALBEDO):
    """Innstråling på et panel med helning vinkel (fra vannrett) mot retning (asimut), i W/m².

    Direkte stråling, diffus stråling fra himmelen (Hay og Davies: en del kommer fra området rundt
    sola, resten jevnt fra hele himmelen) og lys som reflekteres fra bakken."""
    cos_tt = np.maximum(cos_innfall(vinkel, retning, sol), 0)
    direkte = np.maximum(kv["dni"].values * cos_tt, 0)
    Rb = cos_tt / np.maximum(np.cos(_rad(sol["tilsynelatende_zenit"].values)), 0.01745)
    A = kv["dni"].values / kv["ekstraterrestrisk"].values                # anisotropi-indeks
    himmel = (np.maximum(kv["dhi"].values * (1 - A) * 0.5 * (1 + np.cos(_rad(vinkel))), 0)
              + np.maximum(kv["dhi"].values * A * Rb, 0))
    bakke = kv["ghi"].values * albedo * 0.5 * (1 - np.cos(_rad(vinkel)))
    return pd.DataFrame({"direkte": direkte, "himmel": himmel, "bakke": bakke,
                         "total": np.nan_to_num(direkte + himmel + bakke)}, index=sol.index)


# ===========================================================================
# Effekt
# ===========================================================================

def celletemperatur(lufttemp, poa, noct=45.0):
    """Temperaturen i solcellene: varmere enn lufta, mer jo sterkere sola skinner (NOCT-modellen)."""
    return lufttemp + (noct - 20.0) * poa / 800.0


def effekt_ac(poa, lufttemp, pmp=275.0, gamma=-0.004, antall=15, virkningsgrad_vekselretter=0.96, noct=45.0):
    """Vekselstrømseffekten fra anlegget (W): panelenes merkeeffekt skaleres med innstrålingen
    (merkeeffekten gjelder ved 1000 W/m² og 25 °C i cellene) og korrigeres for celletemperaturen."""
    tc = celletemperatur(lufttemp, poa, noct)
    return poa / 1000.0 * pmp * (1 + gamma * (tc - 25.0)) * antall * virkningsgrad_vekselretter


def energi_kWh(serie):
    """Energien (kWh) i en effektserie (W), integrert med trapesmetoden over tiden."""
    timer = (serie.index - serie.index[0]).total_seconds().values / 3600
    trapes = getattr(np, "trapezoid", None) or np.trapz
    return float(trapes(serie.values, timer)) / 1000 if len(serie) > 1 else 0.0
