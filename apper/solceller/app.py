"""Solceller på taket – en liten app ved siden av Energia (Shiny for Python).

Kjører lokalt med   shiny run apper/solceller/app.py
og i nettleseren (uten server) etter   python apper/bygg.py   (havner i bygg/solceller/)

Studentene utforsker produksjon fra solceller på tak uten å programmere:
  1. Innstråling på panelet: velg sted på kartet, dato, helning og retning; én dag eller hele året
  2. Måledata: effekten fra et solcelleanlegg på Bøler i Oslo 14. juni 2020, med vær fra Blindern
  3. Modell mot måling: beregnet effekt fra anlegget sammenlignet med det som ble målt

Modellen ligger i energia/solmodell.py; dataene i data/solceller/ (se forbered.py der).
"""

import json
import sys
from datetime import date
from pathlib import Path
from types import SimpleNamespace

# Lokalt ligger energia/ to mapper opp og grafikk.py én mappe opp;
# i den ferdigbygde appen ligger alt ved siden av app.py.
_her = Path(__file__).resolve().parent
if not (_her / "energia").exists():
    sys.path[:0] = [str(_her.parent.parent), str(_her.parent)]

import matplotlib.patheffects as pe
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.dates import DateFormatter, HourLocator
from matplotlib.ticker import MaxNLocator
from shiny import App, reactive, render, ui

from energia import solmodell as S
from grafikk import KATEX, REPO, STIL, forklaring_ui, svg_bilde

DATA = next(m for m in (_her / "data" / "solceller", _her.parent.parent / "data" / "solceller") if m.exists())

# Farger (som i Energia-appen)
BLAA, ORANSJE, ROED, GROENN, GRAA, SVART, GUL = "#2a6fdb", "#e8833a", "#d1495b", "#3a9d5d", "#9a9893", "#222222", "#f2b705"


# ===========================================================================
# Data
# ===========================================================================
# Anlegget: 15 paneler på 275 Wp, helning 26°, mot sør. Posisjonen er Oslo sentrum.
ANLEGG = {"bredde": 59.9139, "lengde": 10.7522, "hoyde_m": 110, "vinkel": 26, "retning": 180}
# Linke-turbiditeten for Oslo per måned (punktet nærmest i tabellen, ikke 1°-snittet), som pvlib bruker
LINKE_OSLO = [2.59, 2.65, 2.90, 3.25, 3.55, 3.75, 3.95, 4.15, 3.85, 3.26, 2.95, 2.06]
SOMMERTID = 2   # timer foran UTC i juni i Norge


def _lokal(tid_utc, timer):
    """Klokkeslett (uten tidssone) i UTC+timer."""
    return (pd.DatetimeIndex(tid_utc) + pd.Timedelta(hours=timer)).tz_localize(None)


def _les_maaling():
    inv = pd.read_csv(DATA / "boler_20200614.csv")
    inv.index = pd.to_datetime(inv.pop("tid"), utc=True)
    vaer = pd.read_csv(DATA / "blindern_20200614.csv")
    vaer.index = pd.to_datetime(vaer.pop("tid"), utc=True)
    return inv, vaer


INV, VAER = _les_maaling()


def _interpoler(serie, tid_utc):
    x = pd.DatetimeIndex(serie.index).asi8
    return np.interp(pd.DatetimeIndex(tid_utc).asi8, x, serie.values)


# Steder å velge mellom: (navn, bredde, lengde, høyde over havet, normaltid i timer foran UTC)
STEDER = {
    "oslo": ("Oslo (Bøler)", 59.9139, 10.7522, 110, 1),
    "bergen": ("Bergen", 60.39, 5.32, 10, 1),
    "tromso": ("Tromsø", 69.65, 18.96, 10, 1),
    "longyearbyen": ("Longyearbyen", 78.22, 15.65, 10, 1),
    "madrid": ("Madrid", 40.42, -3.70, 650, 1),
    "kairo": ("Kairo", 30.04, 31.24, 25, 2),
    "nairobi": ("Nairobi", -1.29, 36.82, 1700, 3),
    "singapore": ("Singapore", 1.35, 103.82, 15, 8),
    "sydney": ("Sydney", -33.87, 151.21, 20, 10),
    "buenos_aires": ("Buenos Aires", -34.60, -58.38, 25, -3),
    "quito": ("Quito", -0.18, -78.47, 2850, -5),
}
EGEN = "egen"


# ===========================================================================
# Verdenskartet
# ===========================================================================

def _kart_svg():
    """Kart i ekvidistant sylinderprojeksjon: x = lengdegrad, y = −breddegrad."""
    data = json.loads((DATA / "verdenskart.json").read_text())

    def sti(linjer, lukk):
        deler = []
        for linje in linjer:
            punkter = " ".join(f"{x:g},{-y:g}" for x, y in linje)
            deler.append(f"M{punkter}{'Z' if lukk else ''}")
        return " ".join(deler)

    rutenett = []
    for b in range(-60, 61, 30):
        rutenett.append(f"<line x1='-180' y1='{-b}' x2='180' y2='{-b}' class='rute'/>")
    for l_ in range(-150, 151, 30):
        rutenett.append(f"<line x1='{l_}' y1='-90' x2='{l_}' y2='90' class='rute'/>")
    sirkler = []
    for b, navn in [(66.56, "polarsirkelen"), (23.44, "krepsens vendesirkel"), (0, "ekvator"),
                    (-23.44, "steinbukkens vendesirkel"), (-66.56, "sørlige polarsirkel")]:
        klasse = "ekvator" if b == 0 else "sirkel"
        sirkler.append(f"<line x1='-180' y1='{-b}' x2='180' y2='{-b}' class='{klasse}'><title>{navn}</title></line>")
    return f"""
<svg id="verdenskart" viewBox="-180 -90 360 180" preserveAspectRatio="xMidYMid meet"
     style="width:100%;height:auto;background:#dbeaf7;border:1px solid #b9c9d8;border-radius:4px;cursor:crosshair">
  <style>
    #verdenskart .land {{ fill:#f4f1e8; stroke:#9a9893; stroke-width:0.25; }}
    #verdenskart .grense {{ fill:none; stroke:#c2bdb0; stroke-width:0.2; }}
    #verdenskart .rute {{ stroke:#ffffff; stroke-width:0.3; opacity:0.7; }}
    #verdenskart .ekvator {{ stroke:#d1495b; stroke-width:0.4; stroke-dasharray:2,1.5; }}
    #verdenskart .sirkel {{ stroke:#2a6fdb; stroke-width:0.35; stroke-dasharray:2,1.5; }}
  </style>
  {''.join(rutenett)}
  <path class="land" d="{sti(data['land'], True)}"/>
  <path class="grense" d="{sti(data['grenser'], False)}"/>
  {''.join(sirkler)}
  <g id="kartmarkor" transform="translate({ANLEGG['lengde']},{-ANLEGG['bredde']})">
    <circle r="3.2" fill="none" stroke="#d1495b" stroke-width="1"/>
    <circle r="0.9" fill="#d1495b"/>
  </g>
</svg>"""


KART_JS = """
(function () {
  function koble() {
    const kart = document.getElementById('verdenskart');
    if (!kart || kart.dataset.koblet) { return; }
    kart.dataset.koblet = '1';
    kart.addEventListener('click', function (e) {
      const p = kart.createSVGPoint(); p.x = e.clientX; p.y = e.clientY;
      const q = p.matrixTransform(kart.getScreenCTM().inverse());
      const lengde = Math.max(-180, Math.min(180, q.x)), bredde = Math.max(-89.9, Math.min(89.9, -q.y));
      Shiny.setInputValue('kart_klikk', {bredde: bredde, lengde: lengde}, {priority: 'event'});
    });
  }
  document.addEventListener('shiny:connected', koble);
  document.addEventListener('DOMContentLoaded', koble);
  setTimeout(koble, 1000);
  $(document).on('shiny:connected', function () {
    Shiny.addCustomMessageHandler('flytt_markor', function (m) {
      const g = document.getElementById('kartmarkor');
      if (g) { g.setAttribute('transform', 'translate(' + m.lengde + ',' + (-m.bredde) + ')'); }
    });
  });
})();
"""


# ===========================================================================
# Plott
# ===========================================================================

def _stil(ax, tittel, ylabel):
    ax.set_title(tittel, loc="left", fontsize=11, fontweight="bold")
    ax.set_ylabel(ylabel)
    ax.grid(True, alpha=0.3)
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)


def _klokke(ax, timer=2):
    ax.xaxis.set_major_locator(HourLocator(interval=timer))
    ax.xaxis.set_major_formatter(DateFormatter("%H:%M"))


def figur_maaledata(inv, vaer):
    t_inv = _lokal(inv.index, SOMMERTID)
    t_vaer = _lokal(vaer.index, SOMMERTID)
    fig, akser = plt.subplots(2, 1, figsize=(9.5, 5.4), sharex=True)
    akser[0].plot(t_inv, inv["effekt_W"], color=GUL, marker=".", markersize=3, linewidth=1.2)
    _stil(akser[0], "Effekt fra solcelleanlegget (vekselstrøm)", "Effekt (W)")
    akser[0].set_ylim(bottom=0)
    akser[1].plot(t_vaer, vaer["temperatur_C"], color=ROED, marker=".", markersize=3, linewidth=1.2)
    _stil(akser[1], "Lufttemperatur på Blindern", "Temperatur (°C)")
    akser[1].set_xlim(pd.Timestamp("2020-06-14 00:00"), pd.Timestamp("2020-06-15 01:00"))
    akser[1].set_xlabel("Klokkeslett 14. juni 2020 (norsk sommertid, UTC+2)")
    _klokke(akser[1])
    fig.tight_layout()
    return fig


def figur_dag(t_lok, a, deler, tittel, utc_tekst):
    fig, ax = plt.subplots(figsize=(9.5, 4.4))
    ax.plot(t_lok, a["total"], color=ORANSJE, linewidth=2.2, label="Panelet")
    if deler:
        ax.fill_between(t_lok, 0, a["direkte"], color=GUL, alpha=0.5, linewidth=0, label="Direkte fra sola")
        ax.fill_between(t_lok, a["direkte"], a["direkte"] + a["himmel"], color=BLAA, alpha=0.35, linewidth=0,
                        label="Diffust fra himmelen")
        ax.fill_between(t_lok, a["direkte"] + a["himmel"], a["total"], color=GROENN, alpha=0.5, linewidth=0,
                        label="Reflektert fra bakken")
    ax.set_xlim(t_lok[0], t_lok[-1] + pd.Timedelta(minutes=5))
    ax.set_ylim(0, max(float(a["total"].max()), 50) * 1.18)
    _stil(ax, tittel, "Innstråling på panelet (W/m²)")
    ax.set_xlabel(f"Klokkeslett ({utc_tekst})")
    _klokke(ax)
    ax.legend(frameon=False, ncol=3, fontsize=8.5, loc="upper left")
    fig.tight_layout()
    return fig


MAANEDER = ["jan", "feb", "mar", "apr", "mai", "jun", "jul", "aug", "sep", "okt", "nov", "des"]


def figur_maaned(mnd_a, mnd_ghi, sted):
    fig, ax = plt.subplots(figsize=(9.5, 4.2))
    x = np.arange(12)
    ax.bar(x, mnd_a, width=0.6, color=ORANSJE, label="Panelet")
    ax.plot(x, mnd_ghi, color=SVART, marker="o", markersize=4, linewidth=1.5, linestyle=":",
            label="Vannrett flate")
    ax.set_xticks(x, MAANEDER)
    _stil(ax, f"Innstråling per måned i klarvær, {sted}", "kWh/m² per måned")
    ax.set_ylim(0, max(np.max(mnd_a), np.max(mnd_ghi), 1) * 1.2)
    ax.legend(frameon=False, ncol=3, fontsize=9, loc="upper left")
    fig.tight_layout()
    return fig


def figur_kart_vinkler(vinkler, retninger, sum_kwh, a, beste, sted):
    fig, ax = plt.subplots(figsize=(9.5, 4.6))
    nivaa = MaxNLocator(nbins=14).tick_values(0, max(float(sum_kwh.max()), 1))
    cs = ax.contourf(retninger, vinkler, sum_kwh, levels=nivaa, cmap="YlOrRd")
    ax.contour(retninger, vinkler, sum_kwh, levels=nivaa, colors="white", linewidths=0.4, alpha=0.6)
    fig.colorbar(cs, ax=ax, label="kWh/m² per år (klarvær)", pad=0.02)
    # Optimum er flatt: alt innenfor den stiplede linjen gir høyst 2 % mindre enn det beste
    # Hvit stiplet linje med svart kant, så den synes både på lyse og mørke farger
    kant = [pe.Stroke(linewidth=3.2, foreground=SVART), pe.Normal()]
    grense = ax.contour(retninger, vinkler, sum_kwh, levels=[NESTEN_BEST * float(sum_kwh.max())], colors="white",
                        linewidths=1.6, linestyles="--")
    grense.set_path_effects(kant)
    ax.plot([], [], "--", color="white", linewidth=1.6, path_effects=kant, label="Høyst 2 % mindre enn det beste")
    ax.plot(*a, "o", color=SVART, markersize=9, markerfacecolor=ORANSJE, label="Panelet")
    ax.plot(*beste, "*", color=SVART, markersize=14, markerfacecolor="white", label="Mest innstråling")
    ax.set_xticks(range(0, 361, 45), ["N\n0°", "NØ\n45°", "Ø\n90°", "SØ\n135°", "S\n180°", "SV\n225°", "V\n270°",
                                       "NV\n315°", "N\n360°"])
    ax.set_xlabel("Retning (asimut)")
    ax.set_ylabel("Helning (grader fra vannrett)")
    ax.set_title(f"Innstråling i løpet av et år i klarvær, {sted}", loc="left", fontsize=11, fontweight="bold")
    ax.legend(frameon=True, fontsize=8.5, loc="upper right", framealpha=0.85)
    fig.tight_layout()
    return fig


def figur_effekt(t_maalt, maalt, t_mod, modell, uten_temp):
    fig, ax = plt.subplots(figsize=(9.5, 4.4))
    ax.plot(t_maalt, maalt, color=GUL, linewidth=1.2, marker=".", markersize=3, label="Målt")
    ax.plot(t_mod, modell, color=ORANSJE, linewidth=2, label="Modell")
    if uten_temp is not None:
        ax.plot(t_mod, uten_temp, color=GRAA, linewidth=1.2, linestyle="--", label="Modell, celler på 25 °C")
    ax.set_xlim(pd.Timestamp("2020-06-14 03:00"), pd.Timestamp("2020-06-14 23:00"))
    ax.set_ylim(0, max(float(np.max(maalt)), float(np.max(modell)), 100) * 1.18)
    _stil(ax, "Effekt fra anlegget: målt og beregnet (klarvær)", "Effekt (W)")
    ax.set_xlabel("Klokkeslett 14. juni 2020 (norsk sommertid, UTC+2)")
    _klokke(ax)
    ax.legend(frameon=False, ncol=3, fontsize=9, loc="upper left")
    fig.tight_layout()
    return fig


def figur_temperatur(t_mod, luft, celle, poa):
    fig, ax = plt.subplots(figsize=(9.5, 4.4))
    ax.plot(t_mod, luft, color=BLAA, linewidth=1.6, label="Lufta (målt på Blindern)")
    ax.plot(t_mod, celle, color=ROED, linewidth=2, label="Solcellene (modell)")
    ax.axhline(25, color=GRAA, linestyle=":", linewidth=1)
    ax.text(t_mod[12], 25.4, "25 °C: merkeeffekten gjelder", fontsize=8.5, color=GRAA)
    _stil(ax, "Temperaturen i lufta og i solcellene", "Temperatur (°C)")
    ax.set_xlim(pd.Timestamp("2020-06-14 03:00"), pd.Timestamp("2020-06-14 23:00"))
    ax.set_xlabel("Klokkeslett 14. juni 2020 (norsk sommertid, UTC+2)")
    _klokke(ax)
    ax2 = ax.twinx()
    ax2.fill_between(t_mod, 0, poa, color=GUL, alpha=0.2, linewidth=0)
    ax2.set_ylabel("Innstråling på panelet (W/m²)", color="#b08500")
    ax2.set_ylim(0, max(float(np.max(poa)), 100) * 1.6)
    ax2.spines["top"].set_visible(False)
    ax.set_zorder(ax2.get_zorder() + 1)
    ax.patch.set_visible(False)
    ax.legend(frameon=False, fontsize=9, loc="upper left")
    fig.tight_layout()
    return fig


# ===========================================================================
# Beregninger
# ===========================================================================

def _tall(x, desimaler=None):
    if desimaler is None:
        desimaler = 0 if abs(x) >= 100 else 1 if abs(x) >= 10 else 2
    return f"{x:,.{desimaler}f}".replace(",", " ").replace(".", ",")


def _tabell(rader, overskrift=None):
    linjer = "".join(
        f"<tr><td>{k}</td><td style='text-align:right;font-weight:600'>{v}</td></tr>" if v is not None
        else f"<tr><td colspan='2' style='padding-top:6px;font-weight:600'>{k}</td></tr>"
        for k, v in rader)
    hode = f"<p class='mb-1'>{overskrift}</p>" if overskrift else ""
    return ui.HTML(f"{hode}<table class='table table-sm'>{linjer}</table>")


def dagsberegning(bredde, lengde, hoyde, dato, utc_timer, a):
    """Innstråling på panelet gjennom en dag, hvert 5. minutt."""
    t_lok = pd.date_range(f"{dato} 00:00", f"{dato} 23:55", freq="5min")
    t_utc = (t_lok - pd.Timedelta(hours=utc_timer)).tz_localize("UTC")
    sol = S.solposisjon(t_utc, bredde, lengde)
    kv = S.klarvaer(t_utc, sol, hoyde, bredde=bredde, lengde=lengde)
    pa = S.innstraling_panel(a[0], a[1], sol, kv)
    return t_lok, sol, kv, pa


def _wh(serie_w):
    """Energi i Wh/m² for en serie med 5-minutterssteg."""
    return float(np.sum(serie_w)) * 5 / 60


VINKLER = np.arange(0, 91, 5)
NESTEN_BEST = 0.98   # grensen for «nesten like bra som det beste» i fargekartet
RETNINGER = np.arange(0, 361, 10)


def aarsberegning(bredde, lengde, hoyde):
    """Sola og klarværsinnstrålingen time for time et helt år (midt i hver time, 2021)."""
    t = pd.date_range("2021-01-01 00:30", "2021-12-31 23:30", freq="1h", tz="UTC")
    sol = S.solposisjon(t, bredde, lengde)
    kv = S.klarvaer(t, sol, hoyde, bredde=bredde, lengde=lengde)
    oppe = sol["solhoyde"].values > 0
    return sol[oppe], kv[oppe]


def aarssum_rutenett(sol, kv):
    """Innstråling i kWh/m² per år for alle helninger (VINKLER) og retninger (RETNINGER)."""
    z = np.radians(sol["tilsynelatende_zenit"].values)[None, None, :]
    az = np.radians(sol["asimut"].values)[None, None, :]
    v = np.radians(VINKLER)[:, None, None]
    r = np.radians(RETNINGER)[None, :, None]
    cos_tt = np.maximum(np.cos(v) * np.cos(z) + np.sin(v) * np.sin(z) * np.cos(az - r), 0)
    dni, dhi, ghi, e0 = (kv[k].values[None, None, :] for k in ("dni", "dhi", "ghi", "ekstraterrestrisk"))
    A = dni / e0
    Rb = cos_tt / np.maximum(np.cos(z), 0.01745)
    poa = (dni * cos_tt + np.maximum(dhi * (1 - A) * 0.5 * (1 + np.cos(v)), 0) + np.maximum(dhi * A * Rb, 0)
           + ghi * S.ALBEDO * 0.5 * (1 - np.cos(v)))
    return poa.sum(axis=2) / 1000   # timesverdier → kWh/m²


# ===========================================================================
# Brukergrensesnitt
# ===========================================================================

def _skyv(id, tekst, mi, ma, verdi, steg=1):
    return ui.input_slider(id, tekst, min=mi, max=ma, value=verdi, step=steg, width="100%", sep=" ")


def _forklaring(*filer):
    return forklaring_ui(SimpleNamespace(forklaring=list(filer)))


EKSTRA_STIL = """
.stedvalg .form-control { padding: 0.2rem 0.4rem; }
.nokkeltall .table { font-size: 13px; }
.nokkeltall .table td { padding: 2px 6px 2px 0; }
"""

fane_maaledata = ui.nav_panel(
    "Måledata",
    ui.div(
        ui.p(ui.HTML(
            "Målinger fra solcelleanlegget på Bøler i Oslo (15 paneler som heller 26° mot sør, som panelet under "
            "<b>Innstråling på panelet</b>): effekten anlegget leverte søndag 14. juni 2020, sammen med temperaturen "
            "målt på Blindern samme dag (Meteorologisk institutt)."), style="max-width:900px"),
        ui.layout_columns(
            ui.output_ui("fig_maaledata", class_="figur"),
            ui.div(ui.output_ui("tab_maaledata"), class_="nokkeltall",),
            col_widths={"sm": (12, 12), "xl": (8, 4)},
        ),
        ui.div(
            ui.input_action_button("vis_inv", "Solcelledata (CSV)", class_="btn-outline-primary btn-sm"),
            ui.input_action_button("vis_vaer", "Temperaturdata (CSV)", class_="btn-outline-primary btn-sm"),
            class_="d-flex gap-2 mt-2",
        ),
        _forklaring("solcelleovelse_data"),
        class_="p-3", style="max-width:1400px",
    ),
)

fane_innstraling = ui.nav_panel(
    "Innstråling på panelet",
    ui.layout_sidebar(
        ui.sidebar(
            ui.tags.h6("Sted (klikk på kartet)", class_="mb-0"),
            ui.HTML(_kart_svg()),
            ui.input_select("sted", None, {**{k: v[0] for k, v in STEDER.items()}, EGEN: "Valgt på kartet"},
                            selected="oslo", width="100%"),
            ui.div(
                ui.input_numeric("bredde", "Breddegrad", ANLEGG["bredde"], min=-89.9, max=89.9, step=0.01),
                ui.input_numeric("lengde", "Lengdegrad", ANLEGG["lengde"], min=-180, max=180, step=0.01),
                ui.input_numeric("hoyde", "Høyde (moh.)", ANLEGG["hoyde_m"], min=0, max=5000, step=10),
                class_="d-flex gap-1 stedvalg",
            ),
            ui.panel_conditional(
                "input.innfane === 'Én dag'",
                ui.tags.h6("Dag", class_="mb-0 mt-2"),
                ui.input_date("dato", None, value=date(2020, 6, 14), language="nb", format="dd.mm.yyyy",
                              weekstart=1, width="100%"),
                ui.div(
                    ui.input_numeric("utc", "Normaltid: UTC +", 1, min=-12, max=14, step=1),
                    ui.input_checkbox("sommertid", "Sommertid (+1 t)", value=True),
                    class_="d-flex gap-2 align-items-end stedvalg",
                ),
            ),
            ui.tags.h6("Panelet", class_="mb-0 mt-2"),
            _skyv("vinkel_a", "Helning (grader fra vannrett)", 0, 90, ANLEGG["vinkel"]),
            _skyv("retning_a", "Retning (90 = øst, 180 = sør, 270 = vest)", 0, 360, ANLEGG["retning"], 5),
            ui.panel_conditional(
                "input.innfane === 'Én dag'",
                ui.input_checkbox("deler", "Vis delene av innstrålingen", value=False),
            ),
            ui.input_action_button("tilbake", "Tilbake til anlegget på Bøler", class_="btn-outline-secondary btn-sm"),
            width=380,
        ),
        ui.p(ui.HTML(
            "Her beregner du hvor mye sollys som treffer et solcellepanel en dag uten skyer, ut fra hvor sola står "
            "på himmelen. Utgangspunktet er et anlegg på et bolighus på Bøler i Oslo: 15 paneler som "
            "heller 26° mot sør. Velg sted på kartet, dag, helning og retning i panelet til venstre."),
            style="max-width:900px"),
        ui.navset_underline(ui.nav_panel("Én dag", value="Én dag"), ui.nav_panel("Hele året", value="Hele året"),
                            id="innfane"),
        ui.layout_columns(
            ui.output_ui("fig_innstraling", class_="figur"),
            ui.div(ui.output_ui("tab_innstraling"), class_="nokkeltall"),
            col_widths={"sm": (12, 12), "xl": (8, 4)},
        ),
        ui.panel_conditional("input.innfane === 'Hele året'", ui.output_ui("fig_maaned", class_="figur")),
        _forklaring("solcelleovelse_modell"),
    ),
)

fane_modell = ui.nav_panel(
    "Modell mot måling",
    ui.layout_sidebar(
        ui.sidebar(
            ui.tags.h6("Panelene", class_="mb-0"),
            _skyv("pmp", "Merkeeffekt per panel (Wp)", 150, 450, 275, 5),
            _skyv("antall", "Antall paneler", 1, 40, 15),
            _skyv("gamma", "Temperaturkoeffisient (%/°C)", -0.8, 0, -0.4, 0.01),
            _skyv("noct", "Celletemperatur ved 800 W/m² og 20 °C i lufta, NOCT (°C)", 35, 60, 45, 1),
            _skyv("vekselretter", "Virkningsgrad, vekselretter (%)", 80, 100, 96, 0.5),
            ui.tags.h6("Plassering", class_="mb-0 mt-2"),
            _skyv("m_vinkel", "Helning (grader)", 0, 90, ANLEGG["vinkel"]),
            _skyv("m_retning", "Retning (180 = sør)", 90, 270, ANLEGG["retning"], 5),
            ui.tags.h6("Måledataene", class_="mb-0 mt-2"),
            _skyv("forskyv", "Flytt måledataene i tid (minutter)", -120, 120, 0, 5),
            ui.input_action_button("m_tilbake", "Tilbakestill", class_="btn-outline-secondary btn-sm"),
            width=340,
        ),
        ui.navset_underline(ui.nav_panel("Effekt", value="Effekt"), ui.nav_panel("Temperatur", value="Temperatur"),
                            id="modfane"),
        ui.layout_columns(
            ui.output_ui("fig_modell", class_="figur"),
            ui.div(ui.output_ui("tab_modell"), class_="nokkeltall"),
            col_widths={"sm": (12, 12), "xl": (8, 4)},
        ),
        _forklaring("solcelleovelse_effekt"),
    ),
)

BUNNLINJE = ui.tags.footer(
    ui.HTML(
        "Solceller på taket – øvelse for FYS1030, Universitetet i Oslo. © 2026 Anja Røyne. "
        "Kode: <a href='https://opensource.org/license/mit' target='_blank'>MIT</a>, "
        "tekst: <a href='https://creativecommons.org/licenses/by/4.0/deed.no' target='_blank'>CC BY 4.0</a>. "
        "Vær fra Meteorologisk institutt (MET Norway), "
        "<a href='https://creativecommons.org/licenses/by/4.0/deed.no' target='_blank'>CC BY 4.0</a>. "
        "Kart: <a href='https://www.naturalearthdata.com/' target='_blank'>Natural Earth</a>. "
        f"<a href='{REPO}' target='_blank'>Kildekode</a>"
    ),
    class_="text-muted small border-top mt-4 pt-2 pb-3",
)

app_ui = ui.page_navbar(
    fane_innstraling, fane_maaledata, fane_modell,
    id="fane",
    title="Solceller på taket",
    header=ui.TagList(ui.tags.style(STIL + EKSTRA_STIL), KATEX, ui.tags.script(KART_JS)),
    footer=BUNNLINJE,
    fillable=False,
    lang="nb",
)


# ===========================================================================
# Server
# ===========================================================================

def server(input, output, session):

    # --- Måledata -----------------------------------------------------------
    @render.ui
    def fig_maaledata():
        return svg_bilde(figur_maaledata(INV, VAER), "Måledata", maks_bredde=1000)

    @render.ui
    def tab_maaledata():
        p = INV["effekt_W"]
        topp = _lokal(pd.DatetimeIndex([p.idxmax()]), SOMMERTID)[0]
        steg = INV.index.to_series().diff().dt.total_seconds().dropna() / 60
        steg = steg[steg > 0]
        return _tabell([
            ("Solcelleanlegget", None),
            ("Produsert i løpet av dagen (vekselretterens teller)", f"{_tall(INV['produsert_hittil_kWh'].max())} kWh"),
            ("Høyeste effekt", f"{_tall(p.max())} W"),
            ("– klokka", f"{topp:%H:%M}"),
            ("Antall målinger", f"{len(INV)}"),
            ("Tid mellom målingene", (f"{steg.min() * 60:.0f} s" if steg.min() < 1 else f"{_tall(steg.min(), 0)} min")
                                     + f" – {_tall(steg.max(), 0)} min"),
            ("Temperaturen på Blindern", None),
            ("Antall målinger", f"{len(VAER)} (hvert 10. minutt)"),
            ("Temperatur", f"{_tall(VAER['temperatur_C'].min(), 1)}–{_tall(VAER['temperatur_C'].max(), 1)} °C"),
        ])

    # CSV-filene vises i et vindu i nettleseren (som ren tekst), med en knapp for å laste dem ned
    def vis_fil(tittel, fil, knapp):
        ui.modal_show(ui.modal(
            ui.tags.pre((DATA / fil).read_text(encoding="utf-8"),
                        style="max-height:65vh;overflow:auto;font-size:12px;background:#f7f7f5;padding:8px"),
            title=tittel, size="l", easy_close=True,
            footer=ui.div(ui.download_button(knapp, "Last ned", class_="btn-primary btn-sm"),
                          ui.modal_button("Lukk", class_="btn-outline-secondary btn-sm"), class_="d-flex gap-2"),
        ))

    @reactive.effect
    @reactive.event(input.vis_inv)
    def _vis_inv():
        vis_fil("Solcelledata: Bøler, 14. juni 2020", "boler_20200614.csv", "last_inv")

    @reactive.effect
    @reactive.event(input.vis_vaer)
    def _vis_vaer():
        vis_fil("Temperatur: Blindern, 14.–15. juni 2020", "blindern_20200614.csv", "last_vaer")

    @render.download_button(filename="solceller_boler_20200614.csv", media_type="text/csv")
    def last_inv():
        yield (DATA / "boler_20200614.csv").read_bytes()

    @render.download_button(filename="temperatur_blindern_20200614.csv", media_type="text/csv")
    def last_vaer():
        yield (DATA / "blindern_20200614.csv").read_bytes()

    # --- Sted ---------------------------------------------------------------
    sist_satt = {"sted": None}

    @reactive.effect
    @reactive.event(input.kart_klikk)
    def _klikk():
        k = input.kart_klikk()
        sist_satt["sted"] = EGEN
        ui.update_select("sted", selected=EGEN)
        ui.update_numeric("bredde", value=round(k["bredde"], 2))
        ui.update_numeric("lengde", value=round(k["lengde"], 2))
        ui.update_numeric("hoyde", value=0)
        ui.update_numeric("utc", value=int(round(k["lengde"] / 15)))

    @reactive.effect
    @reactive.event(input.sted, ignore_init=True)
    def _velg_sted():
        if input.sted() == EGEN or sist_satt["sted"] == input.sted():
            return
        _, b, l_, h, utc = STEDER[input.sted()]
        sist_satt["sted"] = input.sted()
        ui.update_numeric("bredde", value=b)
        ui.update_numeric("lengde", value=l_)
        ui.update_numeric("hoyde", value=h)
        ui.update_numeric("utc", value=utc)

    @reactive.effect
    async def _markor():
        b, l_ = input.bredde(), input.lengde()
        if b is not None and l_ is not None:
            await session.send_custom_message("flytt_markor", {"bredde": b, "lengde": l_})

    @reactive.effect
    @reactive.event(input.tilbake)
    def _tilbake():
        sist_satt["sted"] = None
        ui.update_select("sted", selected="oslo")
        ui.update_date("dato", value=date(2020, 6, 14))
        ui.update_checkbox("sommertid", value=True)
        ui.update_slider("vinkel_a", value=ANLEGG["vinkel"])
        ui.update_slider("retning_a", value=ANLEGG["retning"])

    def sted():
        """(bredde, lengde, høyde, navn), avgrenset til gyldige verdier."""
        b = min(max(input.bredde() if input.bredde() is not None else 0, -89.9), 89.9)
        l_ = min(max(input.lengde() if input.lengde() is not None else 0, -180), 180)
        h = min(max(input.hoyde() if input.hoyde() is not None else 0, 0), 5000)
        navn = STEDER[input.sted()][0] if input.sted() in STEDER else \
            f"{abs(b):.1f}° {'N' if b >= 0 else 'S'}, {abs(l_):.1f}° {'Ø' if l_ >= 0 else 'V'}"
        return b, l_, h, navn

    def panel():
        return input.vinkel_a(), input.retning_a()

    # --- Én dag -------------------------------------------------------------
    @reactive.calc
    def dag():
        b_, l_, h, navn = sted()
        dato = input.dato() or date(2020, 6, 14)
        utc = int(input.utc() or 0) + (1 if input.sommertid() else 0)
        return (navn, dato, utc, *dagsberegning(b_, l_, h, dato, utc, panel()))

    # --- Hele året ----------------------------------------------------------
    @reactive.calc
    def aar_sol():
        b_, l_, h, _ = sted()
        return aarsberegning(b_, l_, h)

    @reactive.calc
    def aar_rutenett():
        sol, kv = aar_sol()
        return aarssum_rutenett(sol, kv)

    def maanedssum(sol, kv, panel):
        verdier = S.innstraling_panel(panel[0], panel[1], sol, kv)["total"]
        return verdier.groupby(sol.index.month).sum().reindex(range(1, 13), fill_value=0).values / 1000

    def _interp_rutenett(rutenett, panel):
        """Årssummen for en helning og retning, interpolert i rutenettet."""
        vi = np.interp(panel[0], VINKLER, np.arange(len(VINKLER)))
        ri = np.interp(panel[1], RETNINGER, np.arange(len(RETNINGER)))
        v0, r0 = int(min(vi, len(VINKLER) - 2)), int(min(ri, len(RETNINGER) - 2))
        dv, dr = vi - v0, ri - r0
        return float((1 - dv) * (1 - dr) * rutenett[v0, r0] + dv * (1 - dr) * rutenett[v0 + 1, r0]
                     + (1 - dv) * dr * rutenett[v0, r0 + 1] + dv * dr * rutenett[v0 + 1, r0 + 1])

    def _nesten_best(kolonne, best):
        """Helningene (med samme retning som det beste) som gir høyst 2 % mindre enn det beste."""
        ok = VINKLER[kolonne >= NESTEN_BEST * best]
        return f"{ok.min()}–{ok.max()}°"

    @render.ui
    def fig_innstraling():
        if input.innfane() == "Hele året":
            _, _, _, navn = sted()
            a = panel()
            r = aar_rutenett()
            i, j = np.unravel_index(np.argmax(r), r.shape)
            return svg_bilde(figur_kart_vinkler(VINKLER, RETNINGER, r, (a[1], a[0]), (RETNINGER[j], VINKLER[i]), navn),
                             "Innstråling i løpet av året for alle helninger og retninger")
        navn, dato, utc, t_lok, sol, kv, pa = dag()
        utc_tekst = f"UTC{utc:+d}" if utc else "UTC"
        return svg_bilde(figur_dag(t_lok, pa, input.deler(),
                                   f"Innstråling på panelet i klarvær, {navn}, {dato:%d.%m.%Y}", utc_tekst),
                         "Innstråling på panelet gjennom dagen")

    @render.ui
    def fig_maaned():
        if input.innfane() != "Hele året":
            return None
        _, _, _, navn = sted()
        sol, kv = aar_sol()
        ghi = kv["ghi"].groupby(sol.index.month).sum().reindex(range(1, 13), fill_value=0).values / 1000
        return svg_bilde(figur_maaned(maanedssum(sol, kv, panel()), ghi, navn),
                         "Innstråling per måned")

    @render.ui
    def tab_innstraling():
        if input.innfane() == "Hele året":
            b_, l_, h, navn = sted()
            a = panel()
            sol, kv = aar_sol()
            r = aar_rutenett()
            i, j = np.unravel_index(np.argmax(r), r.shape)
            rader = [
                (f"{navn}, i klarvær hele året", None),
                ("Vannrett flate", f"{_tall(kv['ghi'].sum() / 1000)} kWh/m²"),
                (f"Panelet ({a[0]}°, {a[1]}°)", f"{_tall(_interp_rutenett(r, a))} kWh/m²"),
            ]
            rader += [
                ("Mest innstråling", None),
                ("Helning", f"{VINKLER[i]}°"),
                ("Retning", f"{RETNINGER[j]}°"),
                ("Innstråling", f"{_tall(r[i, j])} kWh/m²"),
                (f"Helninger mot {RETNINGER[j]}° som gir høyst 2 % mindre", _nesten_best(r[:, j], r[i, j])),
                ("Breddegrad", f"{_tall(b_, 1)}°"),
            ]
            return _tabell(rader, "Skyer gjør at den virkelige innstrålingen er lavere enn i klarvær. I Oslo "
                                  "måles det om lag 900 kWh/m² i året på en vannrett flate.")
        navn, dato, utc, t_lok, sol, kv, pa = dag()
        oppe = sol["solhoyde"].values > 0
        rader = [(f"{navn}, {dato:%d.%m.%Y}, klarvær", None)]
        if oppe.any():
            forste, siste = t_lok[np.argmax(oppe)], t_lok[len(oppe) - 1 - np.argmax(oppe[::-1])]
            hele = oppe.all()
            rader += [
                ("Sola opp", "hele døgnet" if hele else f"{forste:%H:%M}"),
                ("Sola ned", "hele døgnet" if hele else f"{siste:%H:%M}"),
                ("Høyeste solhøyde", f"{_tall(sol['solhoyde'].max(), 1)}°"),
                ("– klokka", f"{t_lok[int(np.argmax(sol['solhoyde'].values))]:%H:%M}"),
            ]
        else:
            rader.append(("Sola er under horisonten hele døgnet", "–"))
        rader += [
            ("Innstråling i løpet av døgnet", None),
            ("Vannrett flate", f"{_tall(_wh(kv['ghi']) / 1000)} kWh/m²"),
            ("Panelet", f"{_tall(_wh(pa['total']) / 1000)} kWh/m²"),
        ]
        if input.deler():
            for k, tekst in [("direkte", "direkte fra sola"), ("himmel", "diffust fra himmelen"),
                             ("bakke", "reflektert fra bakken")]:
                rader.append((f"– {tekst}", f"{_tall(_wh(pa[k]) / 1000)} kWh/m²"))
        if pa["total"].max() > 0:
            rader += [("Mest innstråling på panelet", None),
                      (f"{_tall(pa['total'].max())} W/m²", f"kl. {t_lok[int(np.argmax(pa['total'].values))]:%H:%M}")]
        return _tabell(rader)

    # --- Modell mot måling --------------------------------------------------
    @reactive.effect
    @reactive.event(input.m_tilbake)
    def _m_tilbake():
        for id, v in [("pmp", 275), ("antall", 15), ("gamma", -0.4), ("noct", 45), ("vekselretter", 96),
                      ("m_vinkel", ANLEGG["vinkel"]), ("m_retning", ANLEGG["retning"]), ("forskyv", 0)]:
            ui.update_slider(id, value=v)

    @reactive.calc
    def modell():
        t_lok = pd.date_range("2020-06-14 00:00", "2020-06-14 23:58", freq="2min")
        t_utc = (t_lok - pd.Timedelta(hours=SOMMERTID)).tz_localize("UTC")
        sol = S.solposisjon(t_utc, ANLEGG["bredde"], ANLEGG["lengde"])
        kv = S.klarvaer(t_utc, sol, ANLEGG["hoyde_m"], S.linke(t_utc, 0, 0, maaned=LINKE_OSLO))
        poa = S.innstraling_panel(input.m_vinkel(), input.m_retning(), sol, kv)["total"]
        luft = _interpoler(VAER["temperatur_C"], t_utc)
        param = dict(pmp=input.pmp(), gamma=input.gamma() / 100, antall=input.antall(),
                     virkningsgrad_vekselretter=input.vekselretter() / 100, noct=input.noct())
        p = S.effekt_ac(poa, luft, **param)
        p25 = poa / 1000 * param["pmp"] * param["antall"] * param["virkningsgrad_vekselretter"]
        celle = S.celletemperatur(luft, poa.values, param["noct"])
        return t_utc, poa, luft, celle, p, p25

    def maalt():
        t = INV.index + pd.Timedelta(minutes=input.forskyv())
        return t, INV["effekt_W"].values

    @render.ui
    def fig_modell():
        t_utc, poa, luft, celle, p, p25 = modell()
        t_lok = _lokal(t_utc, SOMMERTID)
        if input.modfane() == "Temperatur":
            return svg_bilde(figur_temperatur(t_lok, luft, celle, poa.values), "Temperatur")
        tm, pm = maalt()
        return svg_bilde(figur_effekt(_lokal(tm, SOMMERTID), pm, t_lok, p.values, p25.values), "Effekt")

    @render.ui
    def tab_modell():
        t_utc, poa, luft, celle, p, p25 = modell()
        tm, pm = maalt()
        e_maalt = S.energi_kWh(pd.Series(pm, index=tm))
        e_mod = S.energi_kWh(pd.Series(p.values, index=t_utc))
        e_25 = S.energi_kWh(pd.Series(p25.values, index=t_utc))
        t_lok = _lokal(t_utc, SOMMERTID)
        topp_maalt = _lokal(pd.DatetimeIndex([tm[int(np.argmax(pm))]]), SOMMERTID)[0]
        topp_mod = t_lok[int(np.argmax(p.values))]
        inst = input.pmp() * input.antall() / 1000
        return _tabell([
            ("Energi i løpet av dagen", None),
            ("Målt", f"{_tall(e_maalt)} kWh"),
            ("Modell", f"{_tall(e_mod)} kWh"),
            ("Avvik (modell − målt)", f"{_tall(100 * (e_mod - e_maalt) / e_maalt, 1)} %"),
            ("Høyeste effekt", None),
            ("Målt", f"{_tall(pm.max())} W kl. {topp_maalt:%H:%M}"),
            ("Modell", f"{_tall(p.max())} W kl. {topp_mod:%H:%M}"),
            ("Anlegget", None),
            ("Installert effekt (merkeeffekt)", f"{_tall(inst, 2)} kWp"),
            ("Innstråling på panelet", f"{_tall(S.energi_kWh(pd.Series(poa.values, index=t_utc)))} kWh/m²"),
            ("Høyeste celletemperatur (modell)", f"{_tall(celle.max(), 1)} °C"),
            ("Tap fordi cellene er varmere enn 25 °C", f"{_tall(100 * (e_25 - e_mod) / e_25, 1)} %" if e_25 > 0 else "–"),
            ("Energi per kWp", f"{_tall(e_mod / inst, 2)} kWh/kWp" if inst > 0 else "–"),
        ])


app = App(app_ui, server)
