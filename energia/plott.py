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
    "avfall": ORANSJE,
}
NAVN = {
    "el_oppvarming_MW": "Romoppvarming",
    "el_varmtvann_MW": "Varmtvann",
    "el_spesifikt_MW": "Lys og apparater",
}
STABEL = ["el_spesifikt_MW", "el_varmtvann_MW", "el_oppvarming_MW"]

# Stabler: liste med (kolonne, navn, farge), nederst først
STABEL_HUSHOLDNINGER = [(k, NAVN[k], FARGER[k]) for k in STABEL]
STABEL_TJENESTEYTING = [
    ("el_utstyr_MW", "Utstyr og ventilasjon", BLAA),
    ("el_belysning_MW", "Belysning", GUL),
    ("el_varmtvann_MW", "Varmtvann", TURKIS),
    ("el_oppvarming_MW", "Oppvarming", ORANSJE),
    ("el_kjoling_MW", "Kjøling", FIOLETT),
]
STABEL_INDUSTRI = [
    ("el_aluminium_MW", "Aluminium", MOERKGRAA),
    ("el_ammoniakk_MW", "Ammoniakk", TURKIS),
    ("el_datasenter_MW", "Datasenter", BLAA),
]
SEKTORFARGE = {"husholdninger": BLAA, "tjenesteyting": TURKIS, "industri": FIOLETT, "transport": GUL}
SEKTORNAVN = {"husholdninger": "Husholdninger", "tjenesteyting": "Tjenesteyting og turisme",
              "industri": "Industri", "transport": "Transport"}


def stabel_sektorer(res):
    return [(f"el_{s}_MW", SEKTORNAVN[s], SEKTORFARGE[s]) for s in SEKTORNAVN if f"el_{s}_MW" in res]


def tom_figur(tekst):
    fig, ax = plt.subplots(figsize=(9, 2.5))
    ax.axis("off")
    ax.text(0.5, 0.5, tekst, ha="center", va="center", color=MOERKGRAA, fontsize=11, transform=ax.transAxes)
    return fig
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


def uke(res, start, tittel, stabel=None):
    """Strømforbruk time for time i én uke, stablet, med utetemperatur under."""
    stabel = stabel or STABEL_HUSHOLDNINGER
    utsnitt = _uke(res, start)
    fig, (ax, ax_t) = plt.subplots(2, 1, figsize=(9, 5.2), sharex=True,
                                   gridspec_kw={"height_ratios": [3, 1]})
    ax.stackplot(utsnitt.index, [utsnitt[k] for k, _, _ in stabel],
                 colors=[f for _, _, f in stabel], labels=[n for _, n, _ in stabel],
                 edgecolor="white", linewidth=0.5)
    ax.set_ylim(0, utsnitt[[k for k, _, _ in stabel]].sum(axis=1).max() * 1.2)
    _stil(ax, tittel, "MW")
    h, l = ax.get_legend_handles_labels()
    ax.legend(h[::-1], l[::-1], frameon=False, loc="upper left", ncol=min(len(stabel), 5), fontsize=9)

    ax_t.plot(utsnitt.index, utsnitt["temperatur_C"], color=MOERKGRAA, linewidth=1.5)
    _stil(ax_t, "", "°C")
    ax_t.set_title("Utetemperatur", loc="left", fontsize=10)
    _datoakse(ax_t)
    fig.tight_layout()
    return fig


def kaldeste_uke(res, stabel=None):
    start = _kaldeste_uke_start(res)
    return uke(res, start, f"Kaldeste uke ({start:%d.%m.}–)", stabel)


def sommeruke(res, stabel=None):
    return uke(res, pd.Timestamp(f"{res.index[0].year}-07-01"), "En sommeruke (fra 1. juli)", stabel)


def maanedlig(res, stabel=None, tittel="Strømforbruk per måned"):
    """Strømforbruk per måned, stablet."""
    stabel = stabel or STABEL_HUSHOLDNINGER
    gwh = res[[k for k, _, _ in stabel]].groupby(res.index.month).sum() / 1000
    fig, ax = plt.subplots(figsize=(9, 4.2))
    bunn = np.zeros(12)
    for k, navn, farge in stabel:
        ax.bar(range(12), gwh[k].values, bottom=bunn, color=farge, label=navn,
               width=0.7, edgecolor="white", linewidth=1)
        bunn += gwh[k].values
    ax.set_xticks(range(12), MAANEDER)
    _stil(ax, tittel, "GWh")
    h, l = ax.get_legend_handles_labels()
    ax.legend(h[::-1], l[::-1], frameon=False, loc="upper center", ncol=min(len(stabel), 5), fontsize=9)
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


def solceller_husholdning(res, hvor="boligene"):
    """Forbruk mot solproduksjon på takene: per måned og en sommeruke."""
    fig, (ax1, ax2) = plt.subplots(2, 1, figsize=(9, 6.4), gridspec_kw={"height_ratios": [1, 1]})
    if res["sol_tak_MW"].sum() == 0:
        for ax in (ax1, ax2):
            ax.axis("off")
        ax1.text(0.5, 0.5, "Ingen solceller. Velg en andel med solceller og kjør på nytt.",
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
                     label=f"Solstrøm brukt i {hvor}")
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


# ---------------------------------------------------------------------------
# Tjenesteyting, industri og samlet forbruk
# ---------------------------------------------------------------------------


def per_kategori(verdier, tittel, enhet="GWh", farger=None):
    """Liggende søyler: én verdi per kategori. verdier: {navn: tall}"""
    navn = list(verdier)[::-1]
    v = [verdier[n] for n in navn]
    fig, ax = plt.subplots(figsize=(9, 0.5 * len(navn) + 1.4))
    ax.barh(range(len(navn)), v, color=[(farger or {}).get(n, BLAA) for n in navn], height=0.6)
    for i, x in enumerate(v):
        ax.text(x, i, f"  {x:,.0f}".replace(",", " "), va="center", fontsize=9, color=MOERKGRAA)
    ax.set_yticks(range(len(navn)), navn)
    ax.set_xlim(0, max(v + [1]) * 1.18)
    ax.set_xlabel(enhet)
    _stil(ax, tittel, "")
    ax.grid(axis="x", color=RUTENETT, linewidth=0.8)
    ax.grid(axis="y", visible=False)
    fig.tight_layout()
    return fig


def pue_gjennom_aaret(res):
    """Datasenterets PUE og utetemperatur gjennom året (døgnsnitt)."""
    dogn = res[["pue_datasenter", "temperatur_C"]].resample("D").mean()
    fig, (ax1, ax2) = plt.subplots(2, 1, figsize=(9, 5), sharex=True)
    ax1.plot(dogn.index, dogn["pue_datasenter"], color=BLAA, linewidth=2)
    _stil(ax1, "Datasenter: PUE (totalt strømforbruk / IT-forbruk)", "PUE")
    ax2.plot(dogn.index, dogn["temperatur_C"], color=MOERKGRAA, linewidth=1.5)
    _stil(ax2, "Utetemperatur (døgnsnitt)", "°C")
    ax2.xaxis.set_major_locator(mdates.MonthLocator())
    ax2.xaxis.set_major_formatter(mdates.DateFormatter("%b"))
    fig.tight_layout()
    return fig


def topplast_bidrag(res):
    """Årsforbruk per sektor, og hva hver sektor bruker i timen med høyest forbruk."""
    stabel = stabel_sektorer(res)
    topp = res["el_totalt_MW"].idxmax()
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(9, 3.8))
    for ax, verdier, tittel, enhet in [
        (ax1, [res[k].sum() / 1000 for k, _, _ in stabel], "Årsforbruk", "GWh"),
        (ax2, [res.loc[topp, k] for k, _, _ in stabel], f"Ved topplast ({topp:%d.%m. kl. %H})", "MW"),
    ]:
        ax.bar(range(len(stabel)), verdier, color=[f for _, _, f in stabel], width=0.6)
        for i, x in enumerate(verdier):
            ax.text(i, x, f"{x:,.0f}".replace(",", " "), ha="center", va="bottom", fontsize=9,
                    color=MOERKGRAA)
        ax.set_xticks(range(len(stabel)), [n.replace(" og ", "\nog ") for _, n, _ in stabel], fontsize=9)
        ax.set_ylim(0, max(verdier + [1]) * 1.18)
        _stil(ax, tittel, enhet)
    fig.tight_layout()
    return fig


def fjernvarme_dekning(res, etikett="Fjernvarme levert"):
    """Fjernvarme levert mot fjernvarmebehovet, per måned og gjennom året."""
    res = res.rename(columns={"fjernvarme_MW": "varme_MW"})
    fig, (ax1, ax2) = plt.subplots(2, 1, figsize=(9, 6.4))
    mnd = res[["varme_MW", "fjernvarmebehov_MW"]].groupby(res.index.month).sum() / 1000
    x = np.arange(12)
    ax1.bar(x - 0.18, mnd["fjernvarmebehov_MW"], width=0.36, color=MOERKGRAA, label="Fjernvarmebehov")
    ax1.bar(x + 0.18, mnd["varme_MW"], width=0.36, color=ORANSJE, label=etikett)
    ax1.set_xticks(x, MAANEDER)
    ax1.set_ylim(0, mnd.values.max() * 1.25)
    _stil(ax1, "Fjernvarme per måned", "GWh")
    ax1.legend(frameon=False, ncol=2, loc="upper center")

    dogn = res[["varme_MW", "fjernvarmebehov_MW"]].resample("D").mean()
    ax2.plot(dogn.index, dogn["fjernvarmebehov_MW"], color=MOERKGRAA, linewidth=2, label="Fjernvarmebehov")
    ax2.plot(dogn.index, dogn["varme_MW"], color=ORANSJE, linewidth=2, label=etikett)
    ax2.set_ylim(0, dogn.values.max() * 1.25)
    _stil(ax2, "Gjennom året (døgnsnitt)", "MW")
    ax2.legend(frameon=False, ncol=2, loc="upper center")
    ax2.xaxis.set_major_locator(mdates.MonthLocator())
    ax2.xaxis.set_major_formatter(mdates.DateFormatter("%b"))
    fig.tight_layout()
    return fig


# ---------------------------------------------------------------------------
# Økt 2: varmepumper, termisk kraft og transport
# ---------------------------------------------------------------------------


def cop_gjennom_aaret(res):
    """COP og Carnot-COP gjennom året (døgnsnitt), med kildetemperaturen under."""
    dogn = res[["cop", "cop_carnot", "kildetemperatur_C"]].resample("D").mean()
    fig, (ax1, ax2) = plt.subplots(2, 1, figsize=(9, 5.6), sharex=True, gridspec_kw={"height_ratios": [2, 1]})
    ax1.plot(dogn.index, dogn["cop_carnot"], color=GRAA, linewidth=1.5, linestyle="--", label="Carnot (teoretisk maks)")
    ax1.plot(dogn.index, dogn["cop"], color=TURKIS, linewidth=2, label="Varmepumpen")
    ax1.set_ylim(0, min(dogn["cop_carnot"].max() * 1.1, 25))
    _stil(ax1, "Effektfaktor (COP) gjennom året", "COP")
    ax1.legend(frameon=False, loc="upper left")
    ax2.plot(dogn.index, dogn["kildetemperatur_C"], color=MOERKGRAA, linewidth=1.5)
    _stil(ax2, "Temperatur i varmekilden", "°C")
    ax2.xaxis.set_major_locator(mdates.MonthLocator())
    ax2.xaxis.set_major_formatter(mdates.DateFormatter("%b"))
    fig.tight_layout()
    return fig


def cop_mot_temperatur(res, carnot_andel, turtemperatur):
    """COP mot kildetemperatur: Carnot-kurven og varmepumpens kurve."""
    from energia import varmepumpe
    T = np.linspace(-25, 20, 200)
    fig, ax = plt.subplots(figsize=(9, 4.4))
    carnot = varmepumpe.carnot_cop(T, turtemperatur)
    ax.plot(T, carnot, color=GRAA, linestyle="--", linewidth=1.5, label="Carnot (teoretisk maks)")
    ax.plot(T, np.clip(carnot_andel * carnot, 1, 7), color=TURKIS, linewidth=2,
            label=f"Varmepumpen ({carnot_andel:.0%} av Carnot)".replace(".", ","))
    ax.hist(res["kildetemperatur_C"], bins=np.arange(-25, 21, 1), weights=np.full(len(res), 1 / 200),
            color=RUTENETT, label="Timer i året (skalert)", zorder=0)
    ax.set_ylim(0, 15)
    ax.set_xlabel("Temperatur i varmekilden (°C)")
    _stil(ax, f"COP mot temperatur i kilden (leverer {turtemperatur:.0f} °C)", "COP")
    ax.legend(frameon=False, loc="upper left")
    fig.tight_layout()
    return fig


SCENARIOFARGE = [MOERKGRAA, BLAA, TURKIS, ORANSJE]


def oppvarming_scenarier(resultater):
    """Husholdningenes strømforbruk med ulike oppvarmingsløsninger: kaldeste uke og hele året."""
    navn = list(resultater)
    forste = resultater[navn[0]]
    start = _kaldeste_uke_start(forste)
    fig = plt.figure(figsize=(9, 7))
    ax1 = fig.add_subplot(2, 1, 1)
    for n, farge in zip(navn, SCENARIOFARGE):
        u = _uke(resultater[n], start)
        ax1.plot(u.index, u["el_totalt_MW"], color=farge, linewidth=2, label=n)
    ax1.set_ylim(bottom=0)
    _stil(ax1, f"Husholdningenes strømforbruk, kaldeste uke ({start:%d.%m.}–)", "MW")
    ax1.legend(frameon=False, ncol=2, fontsize=9, loc="lower left")
    _datoakse(ax1)
    for i, (tittel, enhet, f) in enumerate([("Årsforbruk", "GWh", lambda r: r["el_totalt_MW"].sum() / 1000),
                                             ("Topplast", "MW", lambda r: r["el_totalt_MW"].max())]):
        ax = fig.add_subplot(2, 2, 3 + i)
        verdier = [f(resultater[n]) for n in navn]
        ax.bar(range(len(navn)), verdier, color=SCENARIOFARGE[:len(navn)], width=0.6)
        for j, x in enumerate(verdier):
            ax.text(j, x, f"{x:,.0f}".replace(",", " "), ha="center", va="bottom", fontsize=9, color=MOERKGRAA)
        ax.set_xticks(range(len(navn)), [n.replace(" ", "\n", 1) for n in navn], fontsize=8)
        ax.set_ylim(0, max(verdier) * 1.2)
        _stil(ax, tittel, enhet)
    fig.tight_layout()
    return fig


def sankey_varmekraft(v, tittel):
    """Energiflyt i et varmekraftverk: brensel → strøm, fjernvarme, spillvarme, tap."""
    from matplotlib.sankey import Sankey
    fig = plt.figure(figsize=(9, 4.6))
    ax = fig.add_subplot(1, 1, 1, xticks=[], yticks=[], frame_on=False)
    deler = [("Strøm", v["strom"], BLAA, 0), ("Fjernvarme", v["fjernvarme"], ORANSJE, -1),
             ("Spillvarme\n(kjølevann/eksos)", v["spillvarme"], GRAA, -1), ("Andre tap", v["tap"], MOERKGRAA, 1)]
    deler = [d for d in deler if d[1] > 0.005]
    flows = [1.0] + [-d[1] for d in deler]
    orient = [0] + [d[3] for d in deler]
    etiketter = [""] + [f"{d[0]}\n{100 * d[1]:.0f} %" for d in deler]
    s = Sankey(ax=ax, scale=1.0, unit=None, head_angle=120, shoulder=0.05, gap=0.35, offset=0.25)
    s.add(flows=flows, orientations=orient, labels=etiketter, facecolor="#f4d9b8", edgecolor=MOERKGRAA,
          pathlengths=[0.9] + [0.5] * len(deler))
    diagram = s.finish()[0]
    x0, y0 = diagram.tips[0]
    ax.text(x0 - 0.12, y0, "Brensel\n100 %", ha="right", va="center", fontsize=10, color=SVART)
    for tekst in diagram.texts:
        tekst.set_fontsize(10)
        tekst.set_color(SVART)
    ax.set_title(tittel, loc="left", fontsize=12, fontweight="bold")
    fig.tight_layout()
    return fig


def carnot_sammenligning(tp):
    """Carnot-grense og faktisk strømandel for alle typene, kondens og kraftvarme."""
    from energia import varmekraft
    typer = list(tp["typer"])
    navn = [tp["typer"][t]["navn"].replace(" (", "\n(") for t in typer]
    carnot = [varmekraft.virkningsgrader(tp, t, False)["carnot"] for t in typer]
    kondens = [varmekraft.virkningsgrader(tp, t, False)["strom"] for t in typer]
    kv = [varmekraft.virkningsgrader(tp, t, True)["strom"] for t in typer]
    x = np.arange(len(typer))
    fig, ax = plt.subplots(figsize=(9, 4.4))
    for i, (verdier, farge, etikett) in enumerate([(carnot, GRAA, "Carnot-grense (kondens)"),
                                                   (kondens, BLAA, "Strøm, kondenskraft"),
                                                   (kv, ORANSJE, "Strøm, kraftvarme")]):
        ax.bar(x + (i - 1) * 0.26, [100 * v for v in verdier], width=0.26, color=farge, label=etikett)
    ax.set_xticks(x, navn, fontsize=9)
    ax.set_ylim(0, 100)
    _stil(ax, "Virkningsgrad: teoretisk grense og faktisk strømandel", "% av brenselet")
    ax.legend(frameon=False, ncol=3, fontsize=9, loc="upper center")
    fig.tight_layout()
    return fig


def varmekraft_aaret(res):
    """Strøm, levert fjernvarme, varme til spille og fjernvarmebehov gjennom året (døgnsnitt)."""
    dogn = res[["produksjon_MW", "fjernvarme_MW", "spillvarme_MW", "fjernvarmebehov_MW"]].resample("D").mean()
    levert = dogn["fjernvarme_MW"]
    all_varme = levert + dogn["spillvarme_MW"]
    fig, ax = plt.subplots(figsize=(9, 4.8))
    ax.fill_between(dogn.index, levert, all_varme, facecolor="#fbe0d3", hatch="///", edgecolor=ORANSJE,
                    linewidth=0, label="Varme som går til spille")
    if res.attrs["kraftvarme"]:
        ax.fill_between(dogn.index, levert, color=ORANSJE, alpha=0.85, linewidth=0, label="Fjernvarme levert")
    ax.plot(dogn.index, dogn["fjernvarmebehov_MW"], color=SVART, linewidth=1.5, linestyle="--",
            label="Fjernvarmebehov")
    ax.plot(dogn.index, dogn["produksjon_MW"], color=BLAA, linewidth=2.5, label="Strøm")
    ax.set_ylim(0, max(all_varme.max(), dogn["fjernvarmebehov_MW"].max(), dogn["produksjon_MW"].max()) * 1.3)
    ax.xaxis.set_major_locator(mdates.MonthLocator())
    ax.xaxis.set_major_formatter(mdates.DateFormatter("%b"))
    _stil(ax, "Gjennom året (døgnsnitt)", "MW")
    ax.legend(frameon=False, ncol=2, loc="upper center", fontsize=9)
    fig.tight_layout()
    return fig


STABEL_TRANSPORT = [
    ("el_personbiler_MW", "Personbiler", BLAA),
    ("el_busser_MW", "Busser", TURKIS),
    ("el_ferger_MW", "Ferger", ORANSJE),
    ("el_tunge_MW", "Tunge kjøretøy og maskiner", FIOLETT),
]


def transport_og_husholdninger(res, hush, start, tittel):
    """Husholdningene (grått) med lading av kjøretøy oppå, én uke. Under: busser og ferger med egen skala."""
    u = _uke(res, start)
    h = _uke(hush, start)["el_totalt_MW"]
    fig, (ax, ax2) = plt.subplots(2, 1, figsize=(9, 6.4), sharex=True, gridspec_kw={"height_ratios": [2.2, 1]})
    lag = [h] + [u[k] for k, _, _ in STABEL_TRANSPORT]
    ax.stackplot(u.index, lag, colors=[GRAA] + [f for _, _, f in STABEL_TRANSPORT],
                 labels=["Husholdninger"] + [n for _, n, _ in STABEL_TRANSPORT], edgecolor="white", linewidth=0.5)
    ax.set_ylim(0, (h + u["el_totalt_MW"]).max() * 1.2)
    _stil(ax, tittel, "MW")
    hd, l = ax.get_legend_handles_labels()
    ax.legend(hd[::-1], l[::-1], frameon=False, ncol=4, fontsize=9, loc="upper left")

    kollektiv = STABEL_TRANSPORT[1:]
    ax2.stackplot(u.index, [u[k] for k, _, _ in kollektiv], colors=[f for _, _, f in kollektiv],
                  labels=[n for _, n, _ in kollektiv], edgecolor="white", linewidth=0.5)
    ax2.set_ylim(0, u[[k for k, _, _ in kollektiv]].sum(axis=1).max() * 1.35)
    _stil(ax2, "Busser og ferger alene (merk skalaen)", "MW")
    ax2.legend(frameon=False, ncol=2, fontsize=9, loc="upper left")
    _datoakse(ax2)
    fig.tight_layout()
    return fig


def elbil_mot_fossilbil(kWh_el, kWh_fossil, co2_fossil_g):
    """Energibruk og CO₂ per km for elbil og fossilbil."""
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(9, 3.8))
    for ax, verdier, tittel, enhet in [(ax1, [kWh_el, kWh_fossil], "Energi per km", "kWh/km"),
                                       (ax2, [0, co2_fossil_g], "CO₂ fra eksosrøret per km", "gram/km")]:
        ax.bar([0, 1], verdier, color=[BLAA, MOERKGRAA], width=0.55)
        for j, x in enumerate(verdier):
            ax.text(j, x, f"{x:.2f}".replace(".", ",") if x < 10 else f"{x:.0f}", ha="center", va="bottom",
                    fontsize=9, color=MOERKGRAA)
        ax.set_xticks([0, 1], ["Elbil", "Bensin/diesel"])
        ax.set_ylim(0, max(verdier) * 1.25)
        _stil(ax, tittel, enhet)
    fig.tight_layout()
    return fig


# ---------------------------------------------------------------------------
# Økt 4b: eget kraftsystem og kraftmarked
# ---------------------------------------------------------------------------

# Hver teknologi trenger sin egen farge i stablene; beslektede teknologier får nyanser
SYSTEMFARGE = {
    "kjernekraft": FIOLETT, "avfall": "#a3785c", "elvekraft": "#7fb0ea", "vannkraft": BLAA,
    "vind_land": TURKIS, "havvind": "#0f7a55", "sol": GUL, "sol_tak": "#f5c94d",
    "kullkraft": MOERKGRAA, "gasskraft": ORANSJE, "gassturbin": "#f4a07c",
    "batteri": ROSA, "bilbatterier": "#b34d80", "ammoniakk": GROENN, "mangel": ROED, "ingen": GRAA,
}


def _systemstabel(res):
    from energia.kraftsystem import NAVN, TEKNOLOGIER
    return [(f"prod_{n}_MW", NAVN[n], SYSTEMFARGE[n]) for n in TEKNOLOGIER if f"prod_{n}_MW" in res
            and res[f"prod_{n}_MW"].sum() > 0]


def _maanedsakse(ax):
    ax.xaxis.set_major_locator(mdates.MonthLocator())
    ax.xaxis.set_major_formatter(mdates.DateFormatter("%b"))


def kraftsystem_uke(res, start, tittel):
    """Produksjon stablet mot forbruket i én uke, med pris under."""
    u = _uke(res, start)
    stabel = _systemstabel(u)
    fig, (ax, ax_p) = plt.subplots(2, 1, figsize=(9, 6), sharex=True, gridspec_kw={"height_ratios": [3, 1.2]})
    if stabel:
        ax.stackplot(u.index, [u[k] for k, _, _ in stabel], colors=[f for _, _, f in stabel],
                     labels=[n for _, n, _ in stabel], edgecolor="white", linewidth=0.3)
    levert = sum(u[k] for k, _, _ in stabel) if stabel else 0 * u["el_totalt_MW"]
    if u["mangel_MW"].max() > 0.01:
        ax.fill_between(u.index, levert, levert + u["mangel_MW"], color=ROED, alpha=0.35,
                        hatch="///", edgecolor=ROED, linewidth=0, label="Mangel på kraft")
    ax.plot(u.index, u["el_totalt_MW"], color=SVART, linewidth=1.8, label="Forbruk")
    if u["lading_batteri_MW"].max() > 0.01:
        ax.plot(u.index, u["el_totalt_MW"] + u["lading_batteri_MW"], color=SVART, linewidth=1,
                linestyle="--", label="Forbruk + lading av batterier")
    topp = max((u["el_totalt_MW"] + u["lading_batteri_MW"]).max(), float(np.max(levert + u["mangel_MW"])))
    ax.set_ylim(0, topp * 1.3)
    _stil(ax, tittel, "MW")
    h, l = ax.get_legend_handles_labels()
    ax.legend(h, l, frameon=False, loc="upper left", ncol=4, fontsize=8.5)

    ax_p.step(u.index, u["pris_NOK_per_kWh"], where="post", color=SVART, linewidth=1.5)
    tak = res.attrs["pristak"]
    p_maks = u["pris_NOK_per_kWh"].max()
    if p_maks >= tak - 1e-9:
        under = u["pris_NOK_per_kWh"][u["pris_NOK_per_kWh"] < tak - 1e-9]
        ax_p.set_ylim(0, max(under.max() if len(under) else 1, 0.5) * 1.5)
        ax_p.text(0.99, 0.92, f"Pristak ({tak:.0f} NOK/kWh) i {(u['pris_NOK_per_kWh'] >= tak - 1e-9).sum()} timer: "
                  "utenfor skalaen", transform=ax_p.transAxes, ha="right", va="top", fontsize=8.5, color=ROED)
    else:
        ax_p.set_ylim(0, max(p_maks, 0.1) * 1.25)
    _stil(ax_p, "", "NOK/kWh")
    ax_p.set_title("Kraftpris", loc="left", fontsize=10)
    _datoakse(ax_p)
    fig.tight_layout()
    return fig


def kraftsystem_maaned(res):
    """Produksjon per måned (stablet), forbruk som strek og mangel i rødt."""
    stabel = _systemstabel(res)
    m = res.groupby(res.index.month)
    fig, ax = plt.subplots(figsize=(9, 4.6))
    bunn = np.zeros(12)
    for k, navn, farge in stabel:
        v = m[k].sum().values / 1000
        ax.bar(range(12), v, bottom=bunn, color=farge, label=navn, width=0.7, edgecolor="white", linewidth=0.8)
        bunn += v
    mangel = m["mangel_MW"].sum().values / 1000
    if mangel.sum() > 0.001:
        ax.bar(range(12), mangel, bottom=bunn, color="none", edgecolor=ROED, hatch="///", width=0.7,
               linewidth=0.8, label="Mangel på kraft")
    forbruk = m["el_totalt_MW"].sum().values / 1000
    ax.plot(range(12), forbruk, color=SVART, marker="o", linewidth=2, markersize=5, label="Forbruk")
    ax.set_xticks(range(12), MAANEDER)
    ax.set_ylim(0, max(bunn.max(), (bunn + mangel).max(), forbruk.max()) * 1.3)
    _stil(ax, "Produksjon og forbruk per måned", "GWh")
    ax.legend(frameon=False, loc="upper center", ncol=5, fontsize=8.5)
    fig.tight_layout()
    return fig


def lagre_gjennom_aaret(res):
    """Fyllingsgrad i vannmagasinet, batteriene, bilbatteriene og hydrogenlageret."""
    deler = []
    if "magasin_fyllingsgrad" in res:
        deler.append(("magasin_fyllingsgrad", f"Vannmagasinet ({res.attrs['magasin_GWh']:.0f} GWh fullt)", BLAA))
    for kol, navn, farge in [("batteri_ladenivaa", "Batteriene", ROSA),
                             ("bilbatterier_ladenivaa", "Bilbatteriene (alle elbilene samlet)", SYSTEMFARGE["bilbatterier"]),
                             ("hydrogenlager_fylling", "Hydrogenlageret", GROENN),
                             ("varmelager_fylling", "Varmelageret (fjernvarme)", ROED)]:
        if kol in res:
            deler.append((kol, navn, farge))
    if not deler:
        return tom_figur("Ingen lagre ennå. Bygg vannkraft med magasin eller batterier.")
    fig, akser = plt.subplots(len(deler), 1, figsize=(9, 2.2 * len(deler) + 0.6), sharex=True, squeeze=False)
    for ax, (kol, navn, farge) in zip(akser[:, 0], deler):
        if kol == "magasin_fyllingsgrad":
            dogn = res[[kol, "magasin_normal"]].resample("D").mean()
            ax.fill_between(dogn.index, 100 * dogn[kol], color=farge, alpha=0.8, linewidth=0, label="Fyllingsgrad")
            ax.plot(dogn.index, 100 * dogn["magasin_normal"], color=SVART, linestyle="--", linewidth=1.3,
                    label="Normal for årstiden")
            ax.legend(frameon=False, loc="lower right", fontsize=8.5)
        else:
            ax.plot(res.index, 100 * res[kol], color=farge, linewidth=0.6)
            ax.set_ylabel("%")
        ax.set_ylim(0, 105)
        _stil(ax, navn, "%")
    _maanedsakse(akser[-1, 0])
    fig.tight_layout()
    return fig


def mangel_og_overskudd(res):
    """Energi som manglet, og overskudd som gikk tapt, per måned."""
    m = res.groupby(res.index.month)
    mangel = m["mangel_MW"].sum().values / 1000
    from energia.kraftsystem import NAVN, TEKNOLOGIER
    tapt = m["overskudd_tapt_MW"].sum().values / 1000
    timer = m["mangel_MW"].apply(lambda s: (s > 0.01).sum()).values
    fig, ax = plt.subplots(figsize=(9, 4.6))
    x = np.arange(12)
    ax.bar(x - 0.18, mangel, width=0.36, color=ROED, label="Mangel på kraft")
    bunn = np.zeros(12)
    for navn in TEKNOLOGIER:  # tapt overskudd stablet etter kilde
        kol = f"tapt_{navn}_MW"
        if kol not in res:
            continue
        v = m[kol].sum().values / 1000
        etikett = "Vann som rant over" if navn == "vannkraft" else f"Tapt {NAVN[navn].lower()}"
        ax.bar(x + 0.18, v, bottom=bunn, width=0.36, color=SYSTEMFARGE[navn], label=etikett,
               edgecolor="white", linewidth=0.6)
        bunn += v
    for i in range(12):
        if timer[i] > 0:
            ax.text(x[i] - 0.18, mangel[i], f"{timer[i]} t", ha="center", va="bottom", fontsize=8, color=ROED)
    ax.set_xticks(x, MAANEDER)
    topp = max(mangel.max(), tapt.max(), 0.1)
    ax.set_ylim(0, topp * 1.35)
    _stil(ax, "Mangel (rødt) og tapt overskudd per måned (tallene: timer med mangel)", "GWh")
    ax.legend(frameon=False, loc="upper center", ncol=3, fontsize=8.5)
    fig.tight_layout()
    return fig


def systemkostnader(oversikt, forbruk_GWh):
    """Årskostnad per teknologi, fordelt på kapital, fast drift og variable kostnader."""
    if not oversikt:
        return tom_figur("Ingen kraftverk ennå.")
    navn = list(oversikt)[::-1]
    deler = [("kapital_MNOK", "Kapital", BLAA), ("fast_drift_MNOK", "Fast drift", ORANSJE),
             ("variabel_MNOK", "Brensel, CO₂ og variabel drift", GUL)]
    fig, ax = plt.subplots(figsize=(9, 0.45 * len(navn) + 1.8))
    venstre = np.zeros(len(navn))
    for k, etikett, farge in deler:
        v = np.array([oversikt[n][k] for n in navn])
        ax.barh(range(len(navn)), v, left=venstre, color=farge, label=etikett, height=0.65,
                edgecolor="white", linewidth=1)
        venstre += v
    for i in range(len(navn)):
        ax.text(venstre[i] + venstre.max() * 0.01, i, f"{venstre[i]:,.0f}".replace(",", " "), va="center",
                fontsize=9, color=MOERKGRAA)
    ax.set_yticks(range(len(navn)), [oversikt[n]["navn"] for n in navn])
    ax.set_xlim(0, max(venstre.max(), 1) * 1.15)
    total = venstre.sum()
    ax.set_xlabel("MNOK per år")
    _stil(ax, f"Årskostnad: {total:,.0f} MNOK per år (kraft og fjernvarme)".replace(",", " "), "")
    ax.grid(axis="x", color=RUTENETT, linewidth=0.8)
    ax.grid(axis="y", visible=False)
    ax.legend(frameon=False, loc="upper center", bbox_to_anchor=(0.5, -0.15 - 0.3 / len(navn)), ncol=3, fontsize=9)
    fig.tight_layout()
    return fig


def test_alle_aar(tabell):
    """Timer med mangel og laveste fyllingsgrad for hvert værår."""
    har_magasin = tabell["laveste_magasin"].notna().any()
    fig, akser = plt.subplots(2 if har_magasin else 1, 1, figsize=(9, 5.2 if har_magasin else 3.4),
                              sharex=True, squeeze=False)
    ax = akser[0, 0]
    x = np.arange(len(tabell))
    farger = [ROED if v > 0 else GROENN for v in tabell["timer_mangel"]]
    ax.bar(x, tabell["timer_mangel"], color=farger, width=0.6)
    for i, v in enumerate(tabell["timer_mangel"]):
        ax.text(i, v, f"{v}", ha="center", va="bottom", fontsize=9, color=MOERKGRAA)
    ax.set_ylim(0, max(tabell["timer_mangel"].max(), 1) * 1.25)
    ok = (tabell["timer_mangel"] == 0).sum()
    _stil(ax, f"Timer med mangel på kraft: {ok} av {len(tabell)} år uten mangel", "timer")
    if har_magasin:
        ax = akser[1, 0]
        ax.bar(x, tabell["laveste_magasin"], color=BLAA, width=0.6)
        ax.set_ylim(0, 100)
        _stil(ax, "Laveste fyllingsgrad i vannmagasinet", "%")
    akser[-1, 0].set_xticks(x, [str(a) for a in tabell.index])
    fig.tight_layout()
    return fig


def _prisakse(ax, pris, tak):
    under = pris[pris < tak - 1e-9]
    toppen = max(under.max() if len(under) else 1.0, 0.2) * 1.3
    ax.set_ylim(min(0, pris.min()), toppen)
    n_tak = int((pris >= tak - 1e-9).sum())
    if n_tak:
        ax.text(0.99, 0.95, f"{n_tak} timer med pristak ({tak:.0f} NOK/kWh), utenfor skalaen",
                transform=ax.transAxes, ha="right", va="top", fontsize=9, color=ROED)


def pris_gjennom_aaret(res):
    p = res["pris_NOK_per_kWh"]
    fig, ax = plt.subplots(figsize=(9, 4.2))
    ax.plot(p.index, p.values, color=GRAA, linewidth=0.4, label="Time for time")
    dogn = p.resample("D").mean()
    ax.plot(dogn.index, dogn.values.clip(max=res.attrs["pristak"]), color=SVART, linewidth=1.6,
            label="Døgnsnitt")
    if "vannverdi_NOK_per_kWh" in res:
        vv = res["vannverdi_NOK_per_kWh"].resample("D").mean()
        ax.plot(vv.index, vv.values, color=BLAA, linewidth=1.4, linestyle="--", label="Vannverdi")
    _prisakse(ax, p, res.attrs["pristak"])
    _maanedsakse(ax)
    _stil(ax, "Kraftpris gjennom året", "NOK/kWh")
    ax.legend(frameon=False, loc="upper left", ncol=3, fontsize=9)
    fig.tight_layout()
    return fig


def pris_varighet(res, forrige=None):
    fig, ax = plt.subplots(figsize=(9, 4.2))
    if forrige is not None and "pris_NOK_per_kWh" in forrige:
        ax.plot(np.sort(forrige["pris_NOK_per_kWh"].values)[::-1], color=GRAA, linestyle="--", linewidth=1.5,
                label="Forrige kjøring")
    ax.plot(np.sort(res["pris_NOK_per_kWh"].values)[::-1], color=SVART, linewidth=2, label="Denne kjøringen")
    _prisakse(ax, res["pris_NOK_per_kWh"], res.attrs["pristak"])
    ax.set_xlim(0, 8760)
    ax.set_xlabel("Antall timer i året med minst så høy pris")
    _stil(ax, "Varighetskurve for kraftprisen", "NOK/kWh")
    if forrige is not None:
        ax.legend(frameon=False)
    fig.tight_layout()
    return fig


def pris_maaned(res):
    m = res["pris_NOK_per_kWh"].groupby(res.index.month).mean().values
    fig, ax = plt.subplots(figsize=(9, 4))
    ax.bar(range(12), m, color=BLAA, width=0.7)
    for i, v in enumerate(m):
        ax.text(i, v, f"{v:.2f}".replace(".", ","), ha="center", va="bottom", fontsize=8.5, color=MOERKGRAA)
    ax.set_xticks(range(12), MAANEDER)
    ax.set_ylim(0, max(m.max(), 0.1) * 1.2)
    _stil(ax, "Snittpris per måned", "NOK/kWh")
    fig.tight_layout()
    return fig


def tilbudskurve(kurve, forbruk, pris, tittel, tak):
    """Merit order for én time: salgsbudene sortert etter pris, med forbruket som loddrett strek."""
    from energia.kraftsystem import NAVN
    fig, ax = plt.subplots(figsize=(9, 4.6))
    x = 0.0
    sett = set()
    hoyeste = 0.0
    for p, MW, navn in kurve:
        if MW <= 0:
            continue
        etikett = NAVN.get(navn, navn) if navn not in sett else None
        sett.add(navn)
        ax.bar(x, p, width=MW, align="edge", color=SYSTEMFARGE.get(navn, GRAA), edgecolor="white",
               linewidth=0.8, label=etikett)
        x += MW
        hoyeste = max(hoyeste, p)
    ax.axvline(forbruk, color=SVART, linewidth=2, label=f"Forbruk ({forbruk:.0f} MW)")
    mangel = pris >= tak - 1e-9
    toppen = max(hoyeste, 0 if mangel else pris, 0.2) * 1.3
    if not mangel:
        ax.axhline(pris, color=ROED, linewidth=1.5, linestyle="--",
                   label=f"Pris ({pris:.2f} NOK/kWh)".replace(".", ","))
    else:
        ax.text(0.99, 0.95, f"Mangel på kraft: prisen settes til pristaket ({tak:.0f} NOK/kWh)",
                transform=ax.transAxes, ha="right", va="top", color=ROED, fontsize=9.5)
    ax.set_xlim(0, max(x, forbruk) * 1.08 + 1)
    ax.set_ylim(0, toppen)
    ax.set_xlabel("MW (summen av tilbudene, billigst først)")
    _stil(ax, tittel, "NOK/kWh")
    ax.legend(frameon=False, loc="upper left", fontsize=8.5, ncol=2)
    fig.tight_layout()
    return fig


def inntekt_og_kostnad(oversikt):
    """Markedsinntekt og årskostnad per teknologi."""
    navn = [n for n in oversikt if n != "ammoniakk" and not oversikt[n].get("varme")]
    if not navn:
        return tom_figur("Ingen kraftverk ennå.")
    fig, ax = plt.subplots(figsize=(9, 0.6 * len(navn) + 1.8))
    y = np.arange(len(navn))[::-1]
    inntekt = np.array([oversikt[n]["inntekt_MNOK"] for n in navn])
    kostnad = np.array([oversikt[n]["aarskostnad_MNOK"] for n in navn])
    ax.barh(y + 0.19, inntekt, height=0.36, color=GROENN, label="Inntekt i markedet")
    ax.barh(y - 0.19, kostnad, height=0.36, color=ORANSJE, label="Årskostnad")
    for yi, i, k in zip(y, inntekt, kostnad):
        r = i - k
        ax.text(max(i, k, 0) + max(inntekt.max(), kostnad.max(), 1) * 0.01, yi,
                f"{'+' if r >= 0 else '−'}{abs(r):,.0f}".replace(",", " "), va="center", fontsize=9,
                color=GROENN if r >= 0 else ROED)
    ax.set_yticks(y, [oversikt[n]["navn"] for n in navn])
    ax.axvline(0, color=GRAA, linewidth=0.8)
    ax.set_xlim(min(0, inntekt.min()) * 1.1, max(inntekt.max(), kostnad.max(), 1) * 1.2)
    ax.set_xlabel("MNOK per år (tallet til høyre: overskudd eller underskudd)")
    _stil(ax, "Lønner det seg? Inntekt i markedet mot årskostnad", "")
    ax.grid(axis="x", color=RUTENETT, linewidth=0.8)
    ax.grid(axis="y", visible=False)
    ax.legend(frameon=False, loc="lower right", fontsize=9)
    fig.tight_layout()
    return fig


def prissettere(res):
    """Hvor mange timer hver teknologi satte prisen."""
    from energia.kraftsystem import NAVN
    tell = res["prissetter"].value_counts()
    nokkel = {v: k for k, v in NAVN.items()}
    fig, ax = plt.subplots(figsize=(9, 0.45 * len(tell) + 1.4))
    y = np.arange(len(tell))[::-1]
    ax.barh(y, tell.values, color=[SYSTEMFARGE.get(nokkel.get(n, ""), GRAA) for n in tell.index], height=0.65)
    for yi, v in zip(y, tell.values):
        ax.text(v + 30, yi, f"{v} t", va="center", fontsize=9, color=MOERKGRAA)
    ax.set_yticks(y, tell.index)
    ax.set_xlim(0, 8760 * 1.05 if tell.max() > 4000 else tell.max() * 1.2)
    ax.set_xlabel("Timer i året")
    _stil(ax, "Hvem satte prisen? (det dyreste kraftverket som trengtes)", "")
    ax.grid(axis="x", color=RUTENETT, linewidth=0.8)
    ax.grid(axis="y", visible=False)
    fig.tight_layout()
    return fig


VARMEFARGE = {"avfall": SYSTEMFARGE["avfall"], "datasenter": BLAA, "varmepumpe": TURKIS, "kjernekraft": FIOLETT,
              "kullkraft": MOERKGRAA, "gasskraft": ORANSJE, "elkjel": ROSA, "gasskjel": "#f4a07c"}


def fjernvarme_system(res):
    """Hvem dekker fjernvarmen gjennom året (døgnsnitt), og strømmen som går med."""
    from energia.kraftsystem import VARMEKILDER
    if res["fjernvarmebehov_MW"].sum() < 1:
        return tom_figur("Ingen fjernvarme i forbruket (velges under Forbruk).")
    dogn = res.select_dtypes("number").resample("D").mean()
    fig, (ax, ax_el) = plt.subplots(2, 1, figsize=(9, 6), sharex=True, gridspec_kw={"height_ratios": [3, 1.2]})
    kilder = [k for k in VARMEKILDER if f"varme_{k}_MW" in res]
    if kilder:
        ax.stackplot(dogn.index, [dogn[f"varme_{k}_MW"] for k in kilder], colors=[VARMEFARGE[k] for k in kilder],
                     labels=[VARMEKILDER[k] for k in kilder], edgecolor="white", linewidth=0.3)
    levert = sum(dogn[f"varme_{k}_MW"] for k in kilder) if kilder else 0 * dogn["fjernvarmebehov_MW"]
    if res["varme_mangel_MW"].max() > 0.01:
        ax.fill_between(dogn.index, levert, levert + dogn["varme_mangel_MW"], color=ROED, alpha=0.35,
                        hatch="///", edgecolor=ROED, linewidth=0, label="Mangel på fjernvarme")
    ax.plot(dogn.index, dogn["fjernvarmebehov_MW"], color=SVART, linewidth=1.6, linestyle="--",
            label="Fjernvarmebehov")
    ax.set_ylim(0, dogn["fjernvarmebehov_MW"].max() * 1.35)
    _stil(ax, "Fjernvarme: hvem leverer varmen? (døgnsnitt)", "MW varme")
    ax.legend(frameon=False, loc="upper center", ncol=3, fontsize=8.5)
    ax_el.fill_between(dogn.index, dogn["el_fjernvarme_MW"], color=BLAA, alpha=0.8, linewidth=0)
    if dogn["el_fjernvarme_MW"].max() > 0.01:
        ax_el.set_ylim(bottom=0)
    else:
        ax_el.set_ylim(0, 1)
        ax_el.text(0.5, 0.5, "Ingen strøm brukt til fjernvarme", transform=ax_el.transAxes, ha="center",
                   va="center", color=MOERKGRAA, fontsize=10)
    _stil(ax_el, "", "MW strøm")
    ax_el.set_title("Strøm til varmepumper og elkjel", loc="left", fontsize=10)
    _maanedsakse(ax_el)
    fig.tight_layout()
    return fig


SPILLVARMEFARGE = {"kjernekraft": FIOLETT, "kullkraft": MOERKGRAA, "gasskraft": ORANSJE,
                   "gassturbin": "#f4a07c", "avfall": SYSTEMFARGE["avfall"], "datasenter": BLAA}


def spillvarme_system(res):
    """Spillvarme per måned og kilde, sammenlignet med fjernvarmebehovet."""
    from energia.kraftsystem import SPILLVARMEKILDER
    kilder = [k for k in SPILLVARMEKILDER if f"spillvarme_{k}_MW" in res]
    if not kilder:
        return tom_figur("Ingen spillvarme: ingen varmekraftverk, avfallsforbrenning eller datasenter.")
    m = res.groupby(res.index.month)
    fig, ax = plt.subplots(figsize=(9, 4.6))
    bunn = np.zeros(12)
    for k in kilder:
        v = m[f"spillvarme_{k}_MW"].sum().values / 1000
        ax.bar(range(12), v, bottom=bunn, color=SPILLVARMEFARGE[k], label=SPILLVARMEKILDER[k], width=0.7,
               edgecolor="white", linewidth=0.8)
        bunn += v
    behov = m["fjernvarmebehov_MW"].sum().values / 1000
    ax.plot(range(12), behov, color=SVART, marker="o", linewidth=2, markersize=5, linestyle="--",
            label="Fjernvarmebehov")
    ax.set_xticks(range(12), MAANEDER)
    ax.set_ylim(0, max(bunn.max(), behov.max(), 0.1) * 1.3)
    total = res["spillvarme_totalt_MW"].sum() / 1000
    fjv = res["fjernvarmebehov_MW"].sum() / 1000
    tittel = f"Spillvarme som går tapt: {total:,.0f} GWh (fjernvarmebehov: {fjv:,.0f} GWh)".replace(",", " ")
    _stil(ax, tittel, "GWh")
    ax.legend(frameon=False, loc="upper center", ncol=4, fontsize=8.5)
    fig.tight_layout()
    return fig


# ===========================================================================
# Energiflyt for hele Energia (Sankey-diagram)
# ===========================================================================


def _gwh(x):
    return f"{x:,.0f}".replace(",", " ")


def energiflyt(strommer, tittel="Energiflyt på Energia", noder=None, X=None, fete=("Kraftverk", "Strøm", "Fjernvarme"),
               etikett_midt="over"):
    """Sankey-diagram for energiregnskapet: kilder → kraftverk → strøm → fjernvarme →
    sluttbruk og tap. strommer: liste med (fra, til, GWh, energiform) fra
    energia.energiregnskap.strommer(). Fargen på hver strøm viser energiformen.
    noder: {node: (kolonne, rekkefølge)}, X: {kolonne: x}. Standard: hele Energia.
    etikett_midt: «over» eller «hoyre» (tekst for nodene i midten)."""
    from collections import defaultdict

    from matplotlib.patches import Patch, PathPatch, Rectangle
    from matplotlib.path import Path

    from energia.energiregnskap import FORMER, NODER

    noder_inn = NODER if noder is None else noder
    X = X or {0: 0.0, 1: 1.25, 2: 2.35, 3: 3.3, 4: 4.3}
    siste = max(X)

    inn, ut = defaultdict(float), defaultdict(float)
    for fra, til, x, _ in strommer:
        ut[fra] += x
        inn[til] += x
    NODER = noder_inn
    noder = [n for n in NODER if inn[n] + ut[n] > 1e-6]
    verdi = {n: max(inn[n], ut[n]) for n in noder}
    kolonner = {k: sorted([n for n in noder if NODER[n][0] == k], key=lambda n: NODER[n][1]) for k in X}
    storst = max(sum(verdi[n] for n in kol) for kol in kolonner.values() if kol)
    gap = 0.03 * storst
    hoyder = {k: sum(verdi[n] for n in kol) + gap * (len(kol) - 1) for k, kol in kolonner.items() if kol}
    H = max(hoyder.values())

    # Plassering: x per kolonne, toppen av hver node (kolonnene sentreres i høyden)
    B = 0.07   # nodebredde
    topp = {}
    for k, kol in kolonner.items():
        y = H - (H - hoyder.get(k, 0)) / 2
        for n in kol:
            topp[n] = y
            y -= verdi[n] + gap

    # Hvor på noden hver strøm starter og slutter (høyest plasserte motpart øverst)
    start, slutt = {}, {}
    pos = dict(topp)
    for s in sorted(strommer, key=lambda s: (NODER[s[0]], -topp[s[1]], NODER[s[1]])):
        start[s] = pos[s[0]]
        pos[s[0]] -= s[2]
    pos = dict(topp)
    for s in sorted(strommer, key=lambda s: (NODER[s[1]], -topp[s[0]], NODER[s[0]])):
        slutt[s] = pos[s[1]]
        pos[s[1]] -= s[2]

    fig, ax = plt.subplots(figsize=(11, 6.8))
    for s in strommer:
        fra, til, x, form = s
        x0, x1 = X[NODER[fra][0]] + B, X[NODER[til][0]]
        y0, y1 = start[s], slutt[s]
        xm = (x0 + x1) / 2
        sti = Path([(x0, y0), (xm, y0), (xm, y1), (x1, y1), (x1, y1 - x), (xm, y1 - x), (xm, y0 - x), (x0, y0 - x),
                    (x0, y0)],
                   [Path.MOVETO, Path.CURVE4, Path.CURVE4, Path.CURVE4, Path.LINETO, Path.CURVE4, Path.CURVE4,
                    Path.CURVE4, Path.CLOSEPOLY])
        ax.add_patch(PathPatch(sti, facecolor=FORMER[form][1], edgecolor="none", alpha=0.55))

    for n in noder:
        k = NODER[n][0]
        v = verdi[n]
        ax.add_patch(Rectangle((X[k], topp[n] - v), B, v, facecolor=MOERKGRAA, edgecolor="none"))
        midt = topp[n] - v / 2
        tekst = f"{n}  {_gwh(v)}"
        if k == 0:
            ax.text(X[k] - 0.04, midt, tekst, ha="right", va="center", fontsize=9, color=SVART)
        elif k == siste:
            ax.text(X[k] + B + 0.04, midt, tekst, ha="left", va="center", fontsize=9, color=SVART)
        elif etikett_midt == "hoyre":
            ax.text(X[k] + B + 0.03, midt, tekst, ha="left", va="center", fontsize=8.5, color=SVART,
                    bbox=dict(facecolor="white", edgecolor="none", alpha=0.8, pad=1.0))
        else:
            ax.text(X[k] + B / 2, topp[n] + 0.012 * H, tekst, ha="center", va="bottom", fontsize=9,
                    color=SVART, fontweight="bold" if n in fete else "normal",
                    bbox=dict(facecolor="white", edgecolor="none", alpha=0.8, pad=1.5))

    ax.set_xlim(min(X.values()) - 1.15, X[siste] + 1.15)
    ax.set_ylim(-0.02 * H, 1.06 * H)
    ax.axis("off")
    ax.set_title(tittel, loc="left", fontsize=12, fontweight="bold")
    former = []
    for s in strommer:
        if s[3] not in former:
            former.append(s[3])
    former = [f for f in FORMER if f in former]
    ax.legend(handles=[Patch(facecolor=FORMER[f][1], alpha=0.55, label=FORMER[f][0]) for f in former],
              loc="upper center", bbox_to_anchor=(0.5, 0.0), ncol=min(len(former), 5), frameon=False, fontsize=9)
    fig.tight_layout()
    return fig


# ===========================================================================
# Varme i bygningene og fjernvarme
# ===========================================================================

STABEL_VARME = [
    ("varme_direkte_el_MW", "Direkte elektrisk (panelovner, beredere)", BLAA),
    ("varme_varmepumper_MW", "Varmepumper", TURKIS),
    ("varme_fjernvarme_MW", "Fjernvarme", ROED),
    ("varme_ved_MW", "Ved", ORANSJE),
]


def varme_per_maaned(res):
    return maanedlig(res, STABEL_VARME, "Varmen i boliger og næringsbygg per måned")


def cop_i_energia(res):
    """COP for varmepumpene på Energia gjennom året (døgnsnitt), med utetemperaturen under."""
    dogn = res[["cop_luft_luft", "cop_bergvarme", "temperatur_C"]].resample("D").mean()
    fig, (ax1, ax2) = plt.subplots(2, 1, figsize=(9, 5.6), sharex=True, gridspec_kw={"height_ratios": [2, 1]})
    ax1.plot(dogn.index, dogn["cop_bergvarme"], color=FIOLETT, linewidth=2, label="Bergvarme")
    ax1.plot(dogn.index, dogn["cop_luft_luft"], color=TURKIS, linewidth=2, label="Luft-luft")
    ax1.axhline(res.attrs["cop_varmepumpebereder"], color=ORANSJE, linewidth=1.5, linestyle="--",
                label="Bereder med varmepumpe")
    ax1.axhline(1, color=GRAA, linewidth=1, linestyle=":", label="Panelovn (COP = 1)")
    ax1.set_ylim(0, None)
    ax1.legend(frameon=False, fontsize=9, ncol=2)
    _stil(ax1, "Varmepumpenes effektfaktor (COP) gjennom året, døgnsnitt", "COP")
    ax2.plot(dogn.index, dogn["temperatur_C"], color=MOERKGRAA, linewidth=1.2)
    _stil(ax2, "", "Ute (°C)")
    _datoakse(ax2)
    fig.tight_layout()
    return fig


def fjernvarme_maaned(res):
    """Fjernvarme per måned, fordelt på kildene."""
    from energia.kraftsystem import VARMEKILDER
    stabel = [(f"varme_{k}_MW", navn, VARMEFARGE[k]) for k, navn in VARMEKILDER.items() if f"varme_{k}_MW" in res]
    if res["varme_mangel_MW"].sum() > 1:
        stabel.append(("varme_mangel_MW", "Mangel", ROSA))
    return maanedlig(res, stabel, "Fjernvarme per måned: hvem leverer varmen?")
