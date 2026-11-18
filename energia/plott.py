"""Standardplott for simulatoren (matplotlib).

Fargene er faste per formål, så samme ting har samme farge i alle plott.
"""

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

FARGER = {
    "el_spesifikt_MW": "#2a78d6",  # blå
    "el_oppvarming_MW": "#eb6834",  # oransje
    "el_varmtvann_MW": "#1baf7a",  # turkis
    "el_totalt_MW": "#0b0b0b",
    "sammenligning": "#9a9893",  # grå: forrige kjøring
    "temperatur": "#52514e",
}
NAVN = {
    "el_oppvarming_MW": "Romoppvarming",
    "el_varmtvann_MW": "Varmtvann",
    "el_spesifikt_MW": "Lys og apparater",
}
STABEL = ["el_spesifikt_MW", "el_varmtvann_MW", "el_oppvarming_MW"]
MAANEDER = ["jan", "feb", "mar", "apr", "mai", "jun", "jul", "aug", "sep", "okt", "nov", "des"]


def _stil(ax, tittel, ylabel):
    ax.set_title(tittel, loc="left", fontsize=12, fontweight="bold")
    ax.set_ylabel(ylabel)
    ax.grid(axis="y", color="#e4e3df", linewidth=0.8)
    ax.set_axisbelow(True)
    for side in ("top", "right"):
        ax.spines[side].set_visible(False)
    for side in ("left", "bottom"):
        ax.spines[side].set_color("#9a9893")
    ax.tick_params(colors="#52514e")


def varighetskurve(res, forrige=None):
    """Timene sortert fra høyest til lavest forbruk."""
    fig, ax = plt.subplots(figsize=(9, 4.2))
    if forrige is not None:
        ax.plot(np.sort(forrige["el_totalt_MW"].values)[::-1], color=FARGER["sammenligning"],
                linewidth=1.5, linestyle="--", label="Forrige kjøring")
    ax.plot(np.sort(res["el_totalt_MW"].values)[::-1], color=FARGER["el_totalt_MW"],
            linewidth=2, label="Denne kjøringen")
    ax.set_xlim(0, 8760)
    ax.set_ylim(bottom=0)
    ax.set_xlabel("Antall timer i året med minst så høyt forbruk")
    _stil(ax, "Varighetskurve for strømforbruket", "MW")
    ax.legend(frameon=False)
    fig.tight_layout()
    return fig


def uke(res, start, tittel):
    """Strømforbruk time for time i én uke, fordelt på formål, med utetemperatur under."""
    utsnitt = res.loc[start : start + pd.Timedelta(days=7) - pd.Timedelta(hours=1)]
    fig, (ax, ax_t) = plt.subplots(2, 1, figsize=(9, 5.2), sharex=True,
                                   gridspec_kw={"height_ratios": [3, 1]})
    ax.stackplot(utsnitt.index, [utsnitt[k] for k in STABEL],
                 colors=[FARGER[k] for k in STABEL], labels=[NAVN[k] for k in STABEL],
                 edgecolor="white", linewidth=0.5)
    ax.set_ylim(0, utsnitt["el_totalt_MW"].max() * 1.2)
    _stil(ax, tittel, "MW")
    h, l = ax.get_legend_handles_labels()
    ax.legend(h[::-1], l[::-1], frameon=False, loc="upper left", ncol=3, fontsize=9)

    ax_t.plot(utsnitt.index, utsnitt["temperatur_C"], color=FARGER["temperatur"], linewidth=1.5)
    _stil(ax_t, "", "°C")
    ax_t.set_title("Utetemperatur", loc="left", fontsize=10)
    ax_t.xaxis.set_major_formatter(plt.matplotlib.dates.DateFormatter("%d.%m."))
    fig.tight_layout()
    return fig


def kaldeste_uke(res):
    snitt = res["temperatur_C"].rolling(24 * 7).mean()
    slutt = snitt.idxmin()
    start = (slutt - pd.Timedelta(days=7) + pd.Timedelta(hours=1)).normalize()
    return uke(res, start, f"Kaldeste uke ({start:%d.%m.}–)")


def sommeruke(res):
    aar = res.index[0].year
    return uke(res, pd.Timestamp(f"{aar}-07-01"), "En sommeruke (fra 1. juli)")


def maanedlig(res):
    """Strømforbruk per måned, stablet etter formål."""
    gwh = res[STABEL].groupby(res.index.month).sum() / 1000
    fig, ax = plt.subplots(figsize=(9, 4.2))
    bunn = np.zeros(12)
    for k in STABEL:
        ax.bar(range(12), gwh[k].values, bottom=bunn, color=FARGER[k], label=NAVN[k],
               width=0.7, edgecolor="white", linewidth=1)
        bunn += gwh[k].values
    ax.set_xticks(range(12), MAANEDER)
    _stil(ax, "Strømforbruk per måned", "GWh")
    h, l = ax.get_legend_handles_labels()
    ax.legend(h[::-1], l[::-1], frameon=False, loc="upper center", ncol=3, fontsize=9)
    ax.set_ylim(0, bunn.max() * 1.15)
    fig.tight_layout()
    return fig


def mot_temperatur(res):
    """Døgnforbruk mot døgntemperatur: viser hvor temperaturfølsomt forbruket er."""
    dogn = res.resample("D").mean()
    fig, ax = plt.subplots(figsize=(9, 4.2))
    ax.scatter(dogn["temperatur_C"], dogn["el_totalt_MW"], s=14, color=FARGER["el_oppvarming_MW"],
               alpha=0.7, edgecolor="none")
    ax.set_xlabel("Døgnmiddeltemperatur (°C)")
    ax.set_ylim(bottom=0)
    _stil(ax, "Strømforbruk mot utetemperatur (ett punkt per døgn)", "MW i snitt")
    fig.tight_layout()
    return fig
