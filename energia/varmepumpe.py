"""
Varmepumper: effektfaktor (COP) fra Carnot.

En varmepumpe flytter varme fra en kald kilde (uteluft, berg, sjøvann) til et
varmere sted (inneluft, gulvvarme, fjernvarmevann). Den teoretisk beste
effektfaktoren er Carnots:

    COP_Carnot = T_varm / (T_varm − T_kald)        (temperaturer i kelvin)

Ekte varmepumper når en andel av dette (varmevekslere, kompressor, avriming):

    COP = andel av Carnot × COP_Carnot

Jo mindre temperaturforskjell, desto bedre COP. Derfor virker en luft-luft-
varmepumpe dårligst når det er kaldest ute, og bergvarme med gulvvarme best.
"""

import numpy as np
import pandas as pd

KELVIN = 273.15


def carnot_cop(T_kald_C, T_varm_C):
    """Carnots effektfaktor. Temperaturforskjellen settes til minst 5 K."""
    T_kald = np.asarray(T_kald_C, dtype=float) + KELVIN
    T_varm = np.asarray(T_varm_C, dtype=float) + KELVIN
    return T_varm / np.maximum(T_varm - T_kald, 5.0)


def sjotemperatur(tid, s):
    """Sjøtemperatur gjennom året (sinus, kaldest i mars)."""
    dag = pd.DatetimeIndex(tid).dayofyear.values
    return s["snitt_C"] - s["amplitude_C"] * np.cos(2 * np.pi * (dag - s["kaldest_dag"]) / 365)


def kildetemperatur(type_navn, vp, vaer):
    """Temperaturen til varmekilden, time for time (°C)."""
    kilde = vp["typer"][type_navn]["kilde"]
    if kilde == "uteluft":
        return vaer["temperatur_C"].values
    if kilde == "berg":
        return np.full(len(vaer), float(vp["bergtemperatur_C"]))
    if kilde == "sjo":
        return sjotemperatur(vaer.index, vp["sjovann"])
    raise ValueError(f"Ukjent varmekilde: {kilde}")


def cop(type_navn, vp, vaer, turtemperatur_C=None):
    """Effektfaktor time for time for en varmepumpetype."""
    t = vp["typer"][type_navn]
    T_varm = t["turtemperatur_C"] if turtemperatur_C is None else turtemperatur_C
    verdi = t["carnot_andel"] * carnot_cop(kildetemperatur(type_navn, vp, vaer), T_varm)
    return np.clip(verdi, vp["cop_min"], vp["cop_maks"])
