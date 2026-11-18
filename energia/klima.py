"""
Værdata for Energia: ett værår med timesoppløsning (8760 timer).

Dataene er ekte målinger fra Meteorologisk institutt (se data/KILDER.md):
  - Landvik (Grimstad) er «værstasjonen på sørsiden av Energia»:
    temperatur, nedbør og solinnstråling
  - Ørland (Trøndelagskysten) gir vindforholdene

Eksempel:
    from energia import klima
    vaer = klima.hent_vaeraar(2018)
    print(vaer.attrs["rapport"])

Tidsakse: norsk normaltid (UTC+1, ingen sommertid). Hver rad gjelder timen som
STARTER ved tidspunktet, f.eks. 12:00 = gjennomsnitt/sum for 12:00–13:00.
Skuddagen (29. februar) er fjernet, så alle år har 8760 timer.

Datakontroll: solinnstrålingsmåleren på Landvik har perioder med feil
(mars–mai 2016 og mars–april 2017), der den viser nesten ingenting selv om
soltidsmåleren registrerer sol hele dagen. Slike dager oppdages ved å
sammenligne de to uavhengige målingene, og innstrålingen beregnes da fra
soltimene i stedet (Ångströms formel).
"""

from functools import lru_cache
from pathlib import Path

import numpy as np
import pandas as pd

DATAMAPPE = Path(__file__).resolve().parent.parent / "data"

# Landvik målestasjon
BREDDEGRAD = 58.34
LENGDEGRAD = 8.5225

# Ångströms formel: innstråling = klarværsinnstråling × (A + B × soltidsandel).
# Tilpasset Landvik-data for 2018–2024 (mars–september), der begge målerne virker.
ANGSTROM_A = 0.25
ANGSTROM_B = 0.78

# Kriterier for sensorfeil på innstrålingsmåleren (se kontroller_solinnstraling)
MIN_KLARVAER_KWH = 1.5  # kun dager med nok sol til at sammenligningen er pålitelig
MIN_SOLTIMER = 1.0  # soltidsmåleren må ha registrert sol
MAKS_FORHOLD = 0.3  # målt < 30 % av forventet → feil
MAKS_AVSTAND_DAGER = 5  # dager mellom to feildager regnes også som feil

KORTE_HULL_TIMER = 3  # hull opp til så mange timer fylles ved interpolasjon

KOLONNER = [
    "temperatur_C",
    "solinnstraling_W_per_m2",
    "vindhastighet_m_per_s",
    "nedbor_mm",
]


# ---------------------------------------------------------------------------
# Solgeometri
# ---------------------------------------------------------------------------


def solvinkler(tid_utc):
    """Solens deklinasjon og timevinkel (radianer) for tidspunkter i UTC.

    Standard astronomiske tilnærmingsformler (NOAA). Timevinkelen er 0 når sola
    står i sør, negativ før og positiv etter.
    """
    tid_utc = pd.DatetimeIndex(tid_utc)
    dag = tid_utc.day_of_year.values
    time = tid_utc.hour.values + tid_utc.minute.values / 60
    g = 2 * np.pi / 365 * (dag - 1 + (time - 12) / 24)

    deklinasjon = (
        0.006918
        - 0.399912 * np.cos(g)
        + 0.070257 * np.sin(g)
        - 0.006758 * np.cos(2 * g)
        + 0.000907 * np.sin(2 * g)
        - 0.002697 * np.cos(3 * g)
        + 0.00148 * np.sin(3 * g)
    )
    tidsjevning_min = 229.18 * (
        0.000075
        + 0.001868 * np.cos(g)
        - 0.032077 * np.sin(g)
        - 0.014615 * np.cos(2 * g)
        - 0.040849 * np.sin(2 * g)
    )
    soltid_min = time * 60 + tidsjevning_min + 4 * LENGDEGRAD
    timevinkel = np.radians(soltid_min / 4 - 180)
    return deklinasjon, timevinkel


def sin_solhoyde(tid_utc):
    """Sinus til solhøyden over horisonten på Landvik, for tidspunkter i UTC.

    Negativ verdi betyr at sola er under horisonten.
    """
    deklinasjon, timevinkel = solvinkler(tid_utc)
    phi = np.radians(BREDDEGRAD)
    return np.sin(phi) * np.sin(deklinasjon) + np.cos(phi) * np.cos(deklinasjon) * np.cos(
        timevinkel
    )


def klarvaer_innstraling(time_start_utc, delsteg=6):
    """Innstråling på horisontal flate en skyfri dag (W/m², timesgjennomsnitt).

    Haurwitz' modell: G = 1098 · sin(h) · exp(−0,057 / sin(h)), der h er solhøyden.
    Beregnes som snitt over timen som starter ved hvert tidspunkt.
    """
    start = pd.DatetimeIndex(time_start_utc)
    verdier = []
    for k in range(delsteg):
        s = sin_solhoyde(start + pd.Timedelta(minutes=(k + 0.5) * 60 / delsteg))
        s = np.clip(s, 1e-3, None)
        verdier.append(np.where(s > 1e-3, 1098 * s * np.exp(-0.057 / s), 0.0))
    return pd.Series(np.mean(verdier, axis=0), index=time_start_utc)


# ---------------------------------------------------------------------------
# Innlesing av rådata
# ---------------------------------------------------------------------------


@lru_cache(maxsize=None)
def _les_raadata():
    """Leser MET-filene og legger dem på en felles tidsakse.

    Frost oppgir summer/snitt over en time med tidsstempel ved SLUTTEN av timen,
    og øyeblikksverdier (temperatur, vind) ved selve tidspunktet. Her gjøres alt
    om til «timen som starter ved tidspunktet», fortsatt i UTC.
    """
    landvik = pd.read_csv(DATAMAPPE / "landvik_time.csv", index_col=0, parse_dates=True)
    orland = pd.read_csv(DATAMAPPE / "orland_time.csv", index_col=0, parse_dates=True)

    # Summer og snitt: verdien merket kl. 12 gjelder 11–12 → flytt til start av timen
    timesum = landvik[["nedbor_mm", "soltid_min", "solinnstraling_W_per_m2"]].shift(
        -1, freq="h"
    )

    # Øyeblikksverdier: snitt av verdiene ved start og slutt av timen
    def timesnitt(serie):
        return ((serie + serie.shift(-1)) / 2).fillna(serie)

    df = pd.DataFrame(
        {
            "temperatur_C": timesnitt(landvik["temperatur_C"]),
            "vindhastighet_m_per_s": timesnitt(orland["vindhastighet_m_per_s"]),
        }
    ).join(timesum, how="outer")

    df["solinnstraling_W_per_m2"] = df["solinnstraling_W_per_m2"].clip(lower=0)
    df["nedbor_mm"] = df["nedbor_mm"].clip(lower=0)
    df["klarvaer_W_per_m2"] = klarvaer_innstraling(df.index)
    return df


def tilgjengelige_aar():
    """Liste over hele værår som finnes i datafilene."""
    normaltid = _les_raadata().index.tz_convert(None) + pd.Timedelta(hours=1)
    timer_per_aar = pd.Series(1, index=normaltid).groupby(normaltid.year).sum()
    return [int(a) for a, n in timer_per_aar.items() if n >= 8760]


# ---------------------------------------------------------------------------
# Datakontroll
# ---------------------------------------------------------------------------


def kontroller_solinnstraling(df=None):
    """Finner dager der innstrålingsmåleren har feilet.

    Metode: for hver dag sammenlignes målt innstråling med det soltimene tilsier
    (Ångströms formel). Er målt verdi under 30 % av forventet på en dag med
    registrert sol, regnes måleren som defekt. Overskyede dager som ligger
    mellom to feildager regnes også som feil, siden måleren neppe har reparert
    seg selv for en dag.

    Returnerer en tabell per dag (UTC) med kolonnen «feil» (True/False).
    """
    if df is None:
        df = _les_raadata()

    soltimer = df["soltid_min"].resample("D").sum(min_count=20) / 60
    sola_oppe = (df["klarvaer_W_per_m2"] > 20).resample("D").sum()
    dag = pd.DataFrame(
        {
            "maalt_kWh_per_m2": df["solinnstraling_W_per_m2"].resample("D").sum() / 1000,
            "klarvaer_kWh_per_m2": df["klarvaer_W_per_m2"].resample("D").sum() / 1000,
            "soltimer": soltimer,
            "soltidsandel": (soltimer / sola_oppe.replace(0, np.nan)).clip(upper=1),
        }
    )
    dag["forventet_kWh_per_m2"] = dag["klarvaer_kWh_per_m2"] * (
        ANGSTROM_A + ANGSTROM_B * dag["soltidsandel"]
    )
    forhold = dag["maalt_kWh_per_m2"] / dag["forventet_kWh_per_m2"]

    feil = (
        (dag["klarvaer_kWh_per_m2"] >= MIN_KLARVAER_KWH)
        & (dag["soltimer"] >= MIN_SOLTIMER)
        & (forhold < MAKS_FORHOLD)
    )

    # Fyll inn dagene mellom to feildager som ligger tett
    posisjoner = np.flatnonzero(feil.values)
    for a, b in zip(posisjoner[:-1], posisjoner[1:]):
        if b - a <= MAKS_AVSTAND_DAGER:
            feil.iloc[a : b + 1] = True

    dag["feil"] = feil
    return dag


# ---------------------------------------------------------------------------
# Rensing og utfylling
# ---------------------------------------------------------------------------


@lru_cache(maxsize=None)
def _rensede_data():
    """Alle år, med sensorfeil rettet og hull fylt. Returnerer (data, logg)."""
    df = _les_raadata().copy()
    logg = pd.DataFrame(False, index=df.index, columns=KOLONNER)
    logg["sensorfeil_sol"] = False

    # 1) Sensorfeil i innstrålingen: beregn fra soltimene i stedet
    feildager = kontroller_solinnstraling(df)
    feiltimer = df.index.normalize().isin(feildager.index[feildager["feil"]])
    soltidsandel_time = (df["soltid_min"] / 60).clip(0, 1)
    fra_soltid = df["klarvaer_W_per_m2"] * (ANGSTROM_A + ANGSTROM_B * soltidsandel_time)
    erstatt = feiltimer & fra_soltid.notna()
    df.loc[erstatt, "solinnstraling_W_per_m2"] = fra_soltid[erstatt]
    logg.loc[erstatt, "sensorfeil_sol"] = True
    df.loc[feiltimer & ~erstatt, "solinnstraling_W_per_m2"] = np.nan

    # 2) Korte hull: lineær interpolasjon mellom nabotimene
    for kol in KOLONNER:
        mangler = df[kol].isna()
        df[kol] = df[kol].interpolate(limit=KORTE_HULL_TIMER, limit_area="inside")
        logg[kol] |= mangler & df[kol].notna()

    # 3a) Lange hull i nedbøren: døgnserien er komplett, så døgnsummen fordeles
    #     jevnt på timene som mangler den dagen
    mangler = df["nedbor_mm"].isna()
    if mangler.any():
        dogn = pd.read_csv(DATAMAPPE / "landvik_dogn.csv", index_col=0, parse_dates=True)
        dato = df.index.normalize()
        dognsum = dogn["nedbor_mm"].reindex(dato).values
        kjent_sum = df["nedbor_mm"].fillna(0).groupby(dato).transform("sum").values
        timer_mangler = mangler.groupby(dato).transform("sum").values
        rest = np.clip(dognsum - kjent_sum, 0, None) / np.maximum(timer_mangler, 1)
        df.loc[mangler, "nedbor_mm"] = rest[mangler.values]
        logg["nedbor_mm"] |= mangler & df["nedbor_mm"].notna()

    # 3b) Øvrige lange hull: snitt av samme dag og time i de andre årene
    for kol in KOLONNER:
        mangler = df[kol].isna()
        if mangler.any():
            noekkel = [df.index.day_of_year, df.index.hour]
            snitt = df[kol].groupby(noekkel).transform("mean")
            df.loc[mangler, kol] = snitt[mangler]
            logg[kol] |= mangler

    # Om natten er det mørkt, uansett hva utfyllingen gir
    df.loc[df["klarvaer_W_per_m2"] == 0, "solinnstraling_W_per_m2"] = 0.0
    return df, logg


def hent_vaeraar(aar):
    """Henter ett værår i norsk normaltid: 8760 timer, alle hull fylt.

    Kolonner:
        temperatur_C              lufttemperatur (Landvik)
        solinnstraling_W_per_m2   innstråling på horisontal flate (Landvik)
        vindhastighet_m_per_s     vind i 10 m høyde (Ørland)
        nedbor_mm                 nedbør per time (Landvik)

    I df.attrs["rapport"] står en kort tekst om hva som er rettet eller fylt inn.
    """
    data, logg = _rensede_data()

    # Normaltid = UTC + 1 time
    def til_normaltid(tabell):
        tabell = tabell.copy()
        tabell.index = tabell.index.tz_convert(None) + pd.Timedelta(hours=1)
        return tabell.loc[str(aar)]

    vaer = til_normaltid(data[KOLONNER])
    logg = til_normaltid(logg)

    # Fjern skuddagen
    skuddag = (vaer.index.month == 2) & (vaer.index.day == 29)
    vaer, logg = vaer[~skuddag], logg[~skuddag]

    if len(vaer) != 8760:
        raise ValueError(
            f"Værår {aar} har {len(vaer)} timer, ikke 8760. "
            f"Tilgjengelige år: {tilgjengelige_aar()}"
        )
    vaer.index.name = "tid"

    rapport = [f"Værår {aar}: målinger fra Landvik (temperatur, sol, nedbør) og Ørland (vind)."]
    if logg["sensorfeil_sol"].any():
        dager = logg.index[logg["sensorfeil_sol"]].normalize().nunique()
        rapport.append(
            f"Solinnstråling: {dager} dager med feil på måleren er erstattet med "
            "verdier beregnet fra målte soltimer."
        )
    navn = {
        "temperatur_C": "Temperatur",
        "solinnstraling_W_per_m2": "Solinnstråling",
        "vindhastighet_m_per_s": "Vind",
        "nedbor_mm": "Nedbør",
    }
    for kol in KOLONNER:
        n = int(logg[kol].sum())
        if n:
            rapport.append(f"{navn[kol]}: {n} timer manglet og er fylt inn.")

    vaer.attrs["rapport"] = "\n".join(rapport)
    return vaer
