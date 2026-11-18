"""Knappepaneler for notebookene (ipywidgets).

Hvert panel har samme oppbygning:
  1. Forutsetninger (knapper og skyveknapper)
  2. «Kjør simulering»
  3. Nøkkeltall, sammenlignet med forrige kjøring
  4. Plott i faner
  5. Nedlasting av CSV
"""

import io

import ipywidgets as w
import matplotlib.pyplot as plt
from IPython.display import display

from energia import eksport, klima, plott, scenario
from energia.sektorer import husholdninger

BRED = w.Layout(width="440px")
STIL = {"description_width": "190px"}


def _tall(x):
    """Norsk tallformat: mellomrom som tusenskille, komma som desimaltegn."""
    if isinstance(x, str):
        return x
    if abs(x) >= 100:
        return f"{x:,.0f}".replace(",", " ")
    return f"{x:.1f}".replace(".", ",")


def _overskrift(tekst):
    return w.HTML(f"<h4 style='margin:14px 0 4px 0'>{tekst}</h4>")


class HusholdningPanel:
    """Panel for husholdningssektoren. Siste resultat ligger i .resultat."""

    def __init__(self, scenarionavn="energia_basis"):
        self.basis = scenario.last_scenario(scenarionavn)["husholdninger"]
        self.resultat = None
        self.forrige = None
        self._lag_knapper()
        self._lag_utdata()
        self.tilbakestill()
        self.kjor()

    # --- Oppsett av knapper ------------------------------------------------
    def _lag_knapper(self):
        p = self.basis
        self.aar = w.Dropdown(options=klima.tilgjengelige_aar(), description="Værår",
                              style=STIL, layout=BRED)
        self.isolasjon = w.Dropdown(
            options=[(v["navn"], k) for k, v in p["isolasjonsstandarder"].items()],
            description="Isolasjonsstandard", style=STIL, layout=BRED)
        self.innetemp = w.FloatSlider(min=18, max=24, step=0.5, description="Innetemperatur (°C)",
                                      style=STIL, layout=BRED)

        self.boligtyper = {
            k: w.IntSlider(min=0, max=100, description=f"{k.capitalize()} (%)", style=STIL, layout=BRED)
            for k in p["boligtyper"]
        }
        navn_oppv = {
            "panelovn": "Panelovner (%)",
            "luft_luft_varmepumpe": "Luft-luft-varmepumpe (%)",
            "bergvarme": "Bergvarme (%)",
            "fjernvarme": "Fjernvarme (%)",
            "ved": "Ved (%)",
        }
        self.oppvarming = {
            k: w.IntSlider(min=0, max=100, description=navn_oppv.get(k, k), style=STIL, layout=BRED)
            for k in p["oppvarming"]
        }
        self.sum_oppvarming = w.HTML()
        self.sum_boliger = w.HTML()
        for s in self.oppvarming.values():
            s.observe(lambda _: self._oppdater_summer(), "value")
        for s in self.boligtyper.values():
            s.observe(lambda _: self._oppdater_summer(), "value")

        self.liter = w.IntSlider(min=20, max=100, step=5, description="Varmtvann (liter/person/døgn)",
                                 style=STIL, layout=BRED)
        self.el_spes = w.IntSlider(min=2000, max=8000, step=250,
                                   description="Lys og apparater (kWh/bolig/år)", style=STIL, layout=BRED)

        self.knapp_kjor = w.Button(description="Kjør simulering", button_style="primary",
                                   icon="play", layout=w.Layout(width="200px", height="38px"))
        self.knapp_tilbake = w.Button(description="Tilbakestill til basis", icon="undo",
                                      layout=w.Layout(width="200px", height="38px"))
        self.knapp_kjor.on_click(lambda _: self.kjor())
        self.knapp_tilbake.on_click(lambda _: self.tilbakestill())

    def _lag_utdata(self):
        self.status = w.HTML()
        self.tabell = w.HTML()
        self.nedlasting = w.HTML()
        # Plottene vises som bilder (ikke Output-felt), fordi det virker likt i
        # JupyterLab, VS Code, Voilà og JupyterLite
        def bilde():
            return w.Image(format="png", layout=w.Layout(width="100%", max_width="900px"))

        self.faner_innhold = {
            "Varighetskurve": (bilde(), lambda r, f: plott.varighetskurve(r, f)),
            "Kaldeste uke": (bilde(), lambda r, f: plott.kaldeste_uke(r)),
            "Sommeruke": (bilde(), lambda r, f: plott.sommeruke(r)),
            "Per måned": (bilde(), lambda r, f: plott.maanedlig(r)),
            "Mot temperatur": (bilde(), lambda r, f: plott.mot_temperatur(r)),
        }
        self.faner = w.Tab(children=[o for o, _ in self.faner_innhold.values()])
        for i, navn in enumerate(self.faner_innhold):
            self.faner.set_title(i, navn)

    def _oppdater_summer(self):
        def tekst(sliders):
            s = sum(x.value for x in sliders.values())
            farge = "#52514e" if s == 100 else "#b54708"
            merknad = "" if s == 100 else " – skaleres til 100 % når du kjører"
            return f"<span style='color:{farge}'>Sum: {s} %{merknad}</span>"
        self.sum_oppvarming.value = tekst(self.oppvarming)
        self.sum_boliger.value = tekst(self.boligtyper)

    # --- Handlinger --------------------------------------------------------
    def tilbakestill(self):
        p = self.basis
        self.aar.value = 2018 if 2018 in self.aar.options else self.aar.options[0]
        self.isolasjon.value = p["isolasjon"]
        self.innetemp.value = p["innetemperatur_C"]
        for k, s in self.boligtyper.items():
            s.value = round(100 * p["boligtyper"][k]["andel"])
        for k, s in self.oppvarming.items():
            s.value = round(100 * p["oppvarming"][k])
        self.liter.value = p["varmtvann"]["liter_per_person_dogn"]
        self.el_spes.value = p["el_spesifikt"]["kWh_per_bolig_aar"]
        self._oppdater_summer()

    def parametre(self):
        """Forutsetningene slik de er stilt inn i panelet."""
        import copy
        p = copy.deepcopy(self.basis)
        p["isolasjon"] = self.isolasjon.value
        p["innetemperatur_C"] = self.innetemp.value
        for k, s in self.boligtyper.items():
            p["boligtyper"][k]["andel"] = s.value
        p["oppvarming"] = {k: s.value for k, s in self.oppvarming.items()}
        p["varmtvann"]["liter_per_person_dogn"] = self.liter.value
        p["el_spesifikt"]["kWh_per_bolig_aar"] = self.el_spes.value
        return p

    def kjor(self):
        if sum(s.value for s in self.oppvarming.values()) == 0 or \
           sum(s.value for s in self.boligtyper.values()) == 0:
            self.status.value = "<b style='color:#b54708'>Andelene kan ikke alle være 0 %.</b>"
            return
        self.knapp_kjor.disabled = True
        self.knapp_kjor.description = "Regner …"
        try:
            vaer = klima.hent_vaeraar(self.aar.value)
            self.forrige = self.resultat
            self.resultat = husholdninger.beregn(self.parametre(), vaer)
            self._vis_status(vaer)
            self._vis_tabell()
            self._vis_plott()
            self._vis_nedlasting()
        finally:
            self.knapp_kjor.disabled = False
            self.knapp_kjor.description = "Kjør simulering"

    # --- Visning -----------------------------------------------------------
    def _vis_status(self, vaer):
        linjer = vaer.attrs["rapport"].split("\n")
        self.status.value = (
            "<details><summary style='cursor:pointer;color:#52514e'>Om værdataene for "
            f"{self.aar.value}</summary><ul>" + "".join(f"<li>{l}</li>" for l in linjer)
            + "</ul></details>"
        )

    def _vis_tabell(self):
        na = husholdninger.nokkeltall(self.resultat)
        fo = husholdninger.nokkeltall(self.forrige) if self.forrige is not None else {}
        rader = []
        for k, v in na.items():
            gammel = fo.get(k)
            if isinstance(v, str) or gammel is None:
                endring = ""
            elif abs(gammel) > 1e-9:
                pst = 100 * (v - gammel) / abs(gammel)
                endring = "" if abs(pst) < 0.05 else f"{pst:+.1f} %".replace(".", ",")
            else:
                endring = ""
            fet = "font-weight:600" if not k.startswith("  ") else "color:#52514e"
            rader.append(
                f"<tr><td style='text-align:left;{fet}'>{k.strip()}</td>"
                f"<td style='text-align:right;{fet}'>{_tall(v)}</td>"
                f"<td style='text-align:right;color:#9a9893'>{_tall(gammel) if gammel is not None else ''}</td>"
                f"<td style='text-align:right'>{endring}</td></tr>"
            )
        a = self.resultat.attrs
        info = (f"{_tall(a['antall_boliger'])} boliger, {_tall(a['areal_m2'] / 1e6)} millioner m² "
                f"oppvarmet areal, værår {self.aar.value}")
        self.tabell.value = (
            f"<p style='color:#52514e;margin:4px 0'>{info}</p>"
            "<table style='border-collapse:collapse;min-width:560px'>"
            "<tr style='border-bottom:1px solid #ccc'><th style='text-align:left'>Nøkkeltall</th>"
            "<th style='text-align:right'>Denne kjøringen</th>"
            "<th style='text-align:right;color:#9a9893'>Forrige</th>"
            "<th style='text-align:right'>Endring</th></tr>" + "".join(rader) + "</table>"
        )

    def _vis_plott(self):
        for bilde, lag in self.faner_innhold.values():
            fig = lag(self.resultat, self.forrige)
            buffer = io.BytesIO()
            fig.savefig(buffer, format="png", dpi=110)
            plt.close(fig)
            bilde.value = buffer.getvalue()

    def _vis_nedlasting(self):
        navn = f"husholdninger_{self.aar.value}_{self.isolasjon.value}"
        eksport.lagre_csv(self.resultat, f"{navn}.csv")
        self.nedlasting.value = (
            "<p style='margin:4px 0 6px 0'>Data for hver time i året (8760 rader):</p>"
            + eksport.nedlastingslenke(self.resultat, f"{navn}.csv", "Last ned CSV for Excel", "excel")
            + eksport.nedlastingslenke(self.resultat, f"{navn}_standard.csv",
                                       "Last ned CSV (standardformat)", "standard")
            + f"<p style='color:#9a9893;font-size:0.9em'>Filen er også lagret i mappen "
            f"<code>utdata/</code> som {navn}.csv</p>"
        )

    # --- Oppsett av hele panelet ------------------------------------------
    def widget(self):
        venstre = w.VBox([
            _overskrift("Klima og boliger"), self.aar, self.isolasjon, self.innetemp,
            _overskrift("Boligtyper"), *self.boligtyper.values(), self.sum_boliger,
        ])
        hoyre = w.VBox([
            _overskrift("Oppvarming"), *self.oppvarming.values(), self.sum_oppvarming,
            _overskrift("Annet forbruk"), self.liter, self.el_spes,
        ])
        return w.VBox([
            w.HBox([venstre, hoyre], layout=w.Layout(flex_flow="row wrap", grid_gap="24px")),
            w.HBox([self.knapp_kjor, self.knapp_tilbake], layout=w.Layout(margin="16px 0")),
            self.status,
            _overskrift("Resultater"), self.tabell,
            _overskrift("Plott"), self.faner,
            _overskrift("Last ned data"), self.nedlasting,
        ])

    def _ipython_display_(self):
        display(self.widget())


def husholdningspanel(scenarionavn="energia_basis"):
    """Lager og viser panelet for husholdninger."""
    return HusholdningPanel(scenarionavn)
