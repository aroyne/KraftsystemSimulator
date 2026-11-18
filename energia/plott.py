"""Standardplott for simulatoren (matplotlib).

Fargene er faste per formål og teknologi, så samme ting har samme farge i alle plott.
"""

import matplotlib.dates as mdates
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

# Kategorifarger (fast rekkefølge, fargeblindvennlig palett)
BLAA, ORANSJE, TURKIS, GUL, ROSA, GROENN, FIOLETT, ROED = (
    "#2a78d6", "#eb6834", "#1baf7a", "#eda100", "#e87ba4", "#008300", "#6250d6", "#e34948")
SVART, GRAA, MOERKGRAA, RUTENETT = "#0b0b0b", "#9a9893", "#52514e", "#e4e3df"

FARGER = {
    "el_spesifikt_MW": BLAA,
    "el_oppvarming_MW": ORANSJE,
    "el_varmtvann_MW": TURKIS,
    "el_totalt_MW": SVART,
    "sammenligning": GRAA,
    "temperatur": MOERKGRAA,
}
TEKNOLOGIFARGE = {
    "vannkraft": BLAA, "elvekraft": BLAA,
    "vind_land": TURKIS, "havvind": TURKIS,
    "sol": GUL, "sol_tak": GUL,
    "kjernekraft": FIOLETT,
    "kullkraft": MOERKGRAA, "gasskraft": ORANSJE, "gassturbin": ORANSJE,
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
    ax.grid(axis="y", color=RUTENETT, linewidth=0.8)
    ax.set_axisbelow(True)
    for side in ("top", "right"):
        ax.spines[side].set_visible(False)
    for side in ("left", "bottom"):
        ax.spines[side].set_color(GRAA)
    ax.tick_params(colors=MOERKGRAA)


def _datoakse(ax):
    ax.xaxis.set_major_formatter(mdates.DateFormatter("%d.%m."))


# ---------------------------------------------------------------------------
# Felles
# ---------------------------------------------------------------------------


def varighetskurve(res, forrige=None, kolonne="el_totalt_MW",
                   tittel="Varighetskurve for strømforbruket", farge=SVART):
    """Timene sortert fra høyest til lavest verdi."""
    fig, ax = plt.subplots(figsize=(9, 4.2))
    if forrige is not None and kolonne in forrige:
        ax.plot(np.sort(forrige[kolonne].values)[::-1], color=GRAA, linewidth=1.5,
                linestyle="--", label="Forrige kjøring")
    ax.plot(np.sort(res[kolonne].values)[::-1], color=farge, linewidth=2, label="Denne kjøringen")
    ax.set_xlim(0, 8760)
    ax.set_ylim(bottom=0)
    ax.set_xlabel("Antall timer i året med minst så høy verdi")
    _stil(ax, tittel, "MW")
    if forrige is not None:
        ax.legend(frameon=False)
    fig.tight_layout()
    return fig


def _kaldeste_uke_start(res):
    slutt = res["temperatur_C"].rolling(24 * 7).mean().idxmin()
    return (slutt - pd.Timedelta(days=7) + pd.Timedelta(hours=1)).normalize()


def _uke(res, start):
    return res.loc[start: start + pd.Timedelta(days=7) - pd.Timedelta(hours=1)]


# ---------------------------------------------------------------------------
# Husholdninger
# ---------------------------------------------------------------------------


def uke(res, start, tittel):
    """Strømforbruk time for time i én uke, fordelt på formål, med utetemperatur under."""
    utsnitt = _uke(res, start)
    fig, (ax, ax_t) = plt.subplots(2, 1, figsize=(9, 5.2), sharex=True,
                                   gridspec_kw={"height_ratios": [3, 1]})
    ax.stackplot(utsnitt.index, [utsnitt[k] for k in STABEL],
                 colors=[FARGER[k] for k in STABEL], labels=[NAVN[k] for k in STABEL],
                 edgecolor="white", linewidth=0.5)
    ax.set_ylim(0, utsnitt["el_totalt_MW"].max() * 1.2)
    _stil(ax, tittel, "MW")
    h, l = ax.get_legend_handles_labels()
    ax.legend(h[::-1], l[::-1], frameon=False, loc="upper left", ncol=3, fontsize=9)

    ax_t.plot(utsnitt.index, utsnitt["temperatur_C"], color=MOERKGRAA, linewidth=1.5)
    _stil(ax_t, "", "°C")
    ax_t.set_title("Utetemperatur", loc="left", fontsize=10)
    _datoakse(ax_t)
    fig.tight_layout()
    return fig


def kaldeste_uke(res):
    start = _kaldeste_uke_start(res)
    return uke(res, start, f"Kaldeste uke ({start:%d.%m.}–)")


def sommeruke(res):
    return uke(res, pd.Timestamp(f"{res.index[0].year}-07-01"), "En sommeruke (fra 1. juli)")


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
    ax.scatter(dogn["temperatur_C"], dogn["el_totalt_MW"], s=14, color=ORANSJE,
               alpha=0.7, edgecolor="none")
    ax.set_xlabel("Døgnmiddeltemperatur (°C)")
    ax.set_ylim(bottom=0)
    _stil(ax, "Strømforbruk mot utetemperatur (ett punkt per døgn)", "MW i snitt")
    fig.tight_layout()
    return fig


def solceller_husholdning(res):
    """Forbruk mot solproduksjon på takene: per måned og en sommeruke."""
    fig, (ax1, ax2) = plt.subplots(2, 1, figsize=(9, 6.4), gridspec_kw={"height_ratios": [1, 1]})
    if res["sol_tak_MW"].sum() == 0:
        for ax in (ax1, ax2):
            ax.axis("off")
        ax1.text(0.5, 0.5, "Ingen solceller. Velg en andel boliger med solceller og kjør på nytt.",
                 ha="center", va="center", color=MOERKGRAA, fontsize=11, transform=ax1.transAxes)
        return fig

    mnd = res[["el_totalt_MW", "sol_tak_MW"]].groupby(res.index.month).sum() / 1000
    x = np.arange(12)
    ax1.bar(x - 0.18, mnd["el_totalt_MW"], width=0.36, color=MOERKGRAA, label="Strømforbruk")
    ax1.bar(x + 0.18, mnd["sol_tak_MW"], width=0.36, color=GUL, label="Solproduksjon")
    ax1.set_xticks(x, MAANEDER)
    _stil(ax1, "Forbruk og solproduksjon per måned", "GWh")
    ax1.legend(frameon=False, ncol=2, loc="upper center")
    ax1.set_ylim(0, max(mnd.max()) * 1.2)

    start = pd.Timestamp(f"{res.index[0].year}-06-15")
    u = _uke(res, start)
    ax2.fill_between(u.index, u["egenforbruk_sol_MW"], color=GUL, linewidth=0,
                     label="Solstrøm brukt i boligene")
    ax2.fill_between(u.index, u["el_totalt_MW"], u["sol_tak_MW"],
                     where=u["sol_tak_MW"] > u["el_totalt_MW"], interpolate=True, facecolor="#fbe3b0",
                     hatch="///", edgecolor=GUL, linewidth=0, label="Overskudd sendt ut på nettet")
    ax2.plot(u.index, u["el_totalt_MW"], color=SVART, linewidth=2, label="Strømforbruk")
    ax2.set_ylim(0, max(u["sol_tak_MW"].max(), u["el_totalt_MW"].max()) * 1.2)
    _stil(ax2, "En sommeruke (fra 15. juni)", "MW")
    ax2.legend(frameon=False, ncol=3, loc="upper center", fontsize=9)
    _datoakse(ax2)
    fig.tight_layout()
    return fig


# ---------------------------------------------------------------------------
# Produksjon
# ---------------------------------------------------------------------------


def produksjon_uke(res, start, tittel, farge, vaerkolonne=None, vaertittel="", vaerenhet=""):
    """Produksjon time for time i én uke, med en værvariabel under."""
    utsnitt = _uke(res, start)
    if vaerkolonne:
        fig, (ax, ax_v) = plt.subplots(2, 1, figsize=(9, 5.2), sharex=True,
                                       gridspec_kw={"height_ratios": [3, 1]})
    else:
        fig, ax = plt.subplots(figsize=(9, 4.2))
    ax.fill_between(utsnitt.index, utsnitt["produksjon_MW"], color=farge, alpha=0.85, linewidth=0)
    ax.axhline(res.attrs["installert_MW"], color=GRAA, linestyle="--", linewidth=1)
    ax.text(utsnitt.index[0], res.attrs["installert_MW"], " installert effekt", va="bottom",
            color=MOERKGRAA, fontsize=9)
    ax.set_ylim(0, res.attrs["installert_MW"] * 1.15)
    _stil(ax, tittel, "MW")
    if vaerkolonne:
        ax_v.plot(utsnitt.index, utsnitt[vaerkolonne], color=MOERKGRAA, linewidth=1.5)
        _stil(ax_v, "", vaerenhet)
        ax_v.set_title(vaertittel, loc="left", fontsize=10)
        ax_v.set_ylim(bottom=0)
        _datoakse(ax_v)
    else:
        _datoakse(ax)
    fig.tight_layout()
    return fig


def produksjon_maaned(res, farge, tittel="Produksjon per måned"):
    gwh = res["produksjon_MW"].groupby(res.index.month).sum() / 1000
    fig, ax = plt.subplots(figsize=(9, 4.2))
    ax.bar(range(12), gwh.values, color=farge, width=0.7)
    ax.set_xticks(range(12), MAANEDER)
    _stil(ax, tittel, "GWh")
    fig.tight_layout()
    return fig


def vind_og_effektkurve(res, p):
    """Hvor ofte det blåser hvor mye, og hvor mye turbinen produserer ved hver vindhastighet."""
    from energia.produksjon import vind
    fig, (ax1, ax2) = plt.subplots(2, 1, figsize=(9, 5.6), sharex=True)
    v = res["vind_navhoyde_m_per_s"]
    ax1.hist(v, bins=np.arange(0, 36, 1), color=TURKIS, edgecolor="white", linewidth=1)
    _stil(ax1, f"Vindhastighet i navhøyde ({p['navhoyde_m']} m): timer per år", "timer")
    u = np.linspace(0, 35, 500)
    ax2.plot(u, 100 * vind.effektkurve(u, p), color=SVART, linewidth=2)
    for x, tekst in [(p["innkobling_m_per_s"], "innkobling"), (p["merkevind_m_per_s"], "full effekt"),
                     (p["utkobling_m_per_s"], "utkobling")]:
        ax2.axvline(x, color=GRAA, linestyle=":", linewidth=1)
        ax2.text(x, 104, tekst, ha="center", fontsize=9, color=MOERKGRAA)
    ax2.set_ylim(0, 115)
    ax2.set_xlabel("Vindhastighet (m/s)")
    _stil(ax2, "Effektkurve for turbinen", "% av full effekt")
    fig.tight_layout()
    return fig


def vann_aaret(res):
    """Snø, tilsig, produksjon og magasin gjennom året."""
    har_magasin = "fyllingsgrad" in res
    n = 3 if har_magasin else 2
    fig, akser = plt.subplots(n, 1, figsize=(9, 2.3 * n + 0.6), sharex=True)
    dogn = res.resample("D").mean()

    ax = akser[0]
    ax.fill_between(dogn.index, dogn["snomagasin_mm"], color=BLAA, alpha=0.35, linewidth=0)
    _stil(ax, "Snø i fjellet (vannmengde)", "mm vann")

    ax = akser[1]
    ax.plot(dogn.index, dogn["tilsig_MW"], color=BLAA, linewidth=1.5, label="Tilsig")
    ax.plot(dogn.index, dogn["produksjon_MW"], color=SVART, linewidth=2, label="Produksjon")
    ax.set_ylim(bottom=0)
    _stil(ax, "Tilsig og produksjon (døgnsnitt, som effekt)", "MW")
    ax.legend(frameon=False, loc="upper right")

    if har_magasin:
        ax = akser[2]
        ax.fill_between(dogn.index, 100 * dogn["fyllingsgrad"], color=BLAA, alpha=0.85, linewidth=0)
        ax.set_ylim(0, 105)
        _stil(ax, f"Fyllingsgrad i magasinet ({res.attrs['magasin_GWh']:.0f} GWh fullt)", "%")
    akser[-1].xaxis.set_major_locator(mdates.MonthLocator())
    akser[-1].xaxis.set_major_formatter(mdates.DateFormatter("%b"))
    fig.tight_layout()
    return fig


def produksjon_aaret(res, farge, tittel):
    """Produksjon gjennom året (døgnsnitt)."""
    dogn = res["produksjon_MW"].resample("D").mean()
    fig, ax = plt.subplots(figsize=(9, 4.2))
    ax.fill_between(dogn.index, dogn.values, color=farge, alpha=0.85, linewidth=0)
    ax.axhline(res.attrs["installert_MW"], color=GRAA, linestyle="--", linewidth=1)
    ax.set_ylim(0, res.attrs["installert_MW"] * 1.15)
    ax.xaxis.set_major_locator(mdates.MonthLocator())
    ax.xaxis.set_major_formatter(mdates.DateFormatter("%b"))
    _stil(ax, tittel, "MW (døgnsnitt)")
    fig.tight_layout()
    return fig


KOSTNADSDELER = [("kapital", BLAA), ("fast drift", ORANSJE), ("variabel drift", TURKIS),
                 ("brensel", GUL), ("CO₂", ROSA)]


def kostnad_per_kWh(oversikt):
    """Produksjonskostnad per kWh for hver teknologi, fordelt på årsak.

    oversikt: {visningsnavn: {"per_kWh": {...}, "fullasttimer": ...}}
    """
    navn = list(oversikt)[::-1]
    fig, ax = plt.subplots(figsize=(9, 0.45 * len(navn) + 1.6))
    venstre = np.zeros(len(navn))
    for del_, farge in KOSTNADSDELER:
        verdier = np.array([oversikt[n]["per_kWh"].get(del_, 0) for n in navn])
        ax.barh(range(len(navn)), verdier, left=venstre, color=farge, label=del_, height=0.65,
                edgecolor="white", linewidth=1)
        venstre += verdier
    for i, n in enumerate(navn):
        ax.text(venstre[i] + 0.02, i, f"{venstre[i]:.2f}".replace(".", ","), va="center",
                fontsize=9, color=MOERKGRAA)
    etiketter = [f"{n}  ({oversikt[n]['fullasttimer']:.0f} t)" for n in navn]
    ax.set_yticks(range(len(navn)), etiketter)
    ax.set_xlim(0, venstre.max() * 1.15)
    ax.set_xlabel("NOK/kWh")
    _stil(ax, "Produksjonskostnad per kWh (fullasttimer i parentes)", "")
    ax.grid(axis="x", color=RUTENETT, linewidth=0.8)
    ax.grid(axis="y", visible=False)
    ax.legend(frameon=False, loc="upper center", bbox_to_anchor=(0.5, -0.12 - 0.3 / len(navn)),
              ncol=len(KOSTNADSDELER), fontsize=9)
    fig.tight_layout()
    return fig


def screeningkurver(kurver):
    """Årskostnad per kW mot antall driftstimer per år, for regulerbar kraft.

    kurver: {visningsnavn: (fast_NOK_per_kW_aar, marginal_NOK_per_kWh, farge)}
    """
    timer = np.linspace(0, 8760, 200)
    fig, ax = plt.subplots(figsize=(9, 4.6))
    for navn, (fast, marg, farge) in kurver.items():
        kost = fast + marg * timer
        ax.plot(timer, kost, color=farge, linewidth=2)
        ax.text(8760, kost[-1], f" {navn}", va="center", fontsize=9, color=MOERKGRAA)
    ax.set_xlim(0, 8760)
    ax.set_ylim(bottom=0)
    ax.set_xlabel("Driftstimer per år (med full effekt)")
    _stil(ax, "Hva koster 1 kW kapasitet per år? (screeningkurver)", "NOK per kW per år")
    fig.tight_layout()
    fig.subplots_adjust(right=0.8)
    return fig
