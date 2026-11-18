"""Knappepaneler for notebookene (ipywidgets).

Alle panelene har samme oppbygning (grunnklassen Panel):
  1. Forutsetninger (knapper og skyveknapper)
  2. «Kjør simulering» og «Tilbakestill»
  3. Nøkkeltall, sammenlignet med forrige kjøring
  4. Plott i faner
  5. Nedlasting av CSV
"""

import copy
import io

import numpy as np
import pandas as pd
import ipywidgets as w
import matplotlib.pyplot as plt
from IPython.display import display

from energia import eksport, klima, plott, scenario
from energia.produksjon import kostnader
from energia.sektorer import husholdninger

def _bred():
    """Ny Layout for hver widget (en delt Layout ville skjult alle samtidig)."""
    return w.Layout(width="440px")
STIL = {"description_width": "190px"}


def _tall(x, desimaler=None):
    """Norsk tallformat: mellomrom som tusenskille, komma som desimaltegn."""
    if isinstance(x, str):
        return x
    if x != x:  # NaN
        return "–"
    if desimaler is None:
        desimaler = 0 if abs(x) >= 100 else 1
    return f"{x:,.{desimaler}f}".replace(",", " ").replace(".", ",")


def _overskrift(tekst):
    return w.HTML(f"<h4 style='margin:14px 0 4px 0'>{tekst}</h4>")


def _skyv(beskrivelse, min, max, step=1, heltall=True):
    klasse = w.IntSlider if heltall else w.FloatSlider
    return klasse(min=min, max=max, step=step, description=beskrivelse, style=STIL, layout=_bred(),
                  continuous_update=False)


def _velg(beskrivelse, valg):
    return w.Dropdown(options=valg, description=beskrivelse, style=STIL, layout=_bred())


# ===========================================================================
# Grunnklasse
# ===========================================================================


class Panel:
    """Felles oppbygning. Underklasser fyller inn kontroller, beregning og plott."""

    def __init__(self, kjor_straks=True):
        self.resultat = None
        self.forrige = None
        self.aar = _velg("Værår", klima.tilgjengelige_aar())
        self._lag_kontroller()
        self.knapp_kjor = w.Button(description="Kjør simulering", button_style="primary",
                                   icon="play", layout=w.Layout(width="200px", height="38px"))
        self.knapp_tilbake = w.Button(description="Tilbakestill", icon="undo",
                                      layout=w.Layout(width="200px", height="38px"))
        self.knapp_kjor.on_click(lambda _: self.kjor())
        self.knapp_tilbake.on_click(lambda _: self.tilbakestill())
        self.status = w.HTML()
        self.tabell = w.HTML()
        self.nedlasting = w.HTML()

        self._bilder = {}
        for navn in self.plott():
            self._bilder[navn] = w.Image(format="png", layout=w.Layout(width="100%", max_width="900px"))
        self.faner = w.Tab(children=list(self._bilder.values()))
        for i, navn in enumerate(self._bilder):
            self.faner.set_title(i, navn)

        self.tilbakestill()
        if kjor_straks:
            self.kjor()

    # --- Fylles inn av underklassene -------------------------------------
    def _lag_kontroller(self):
        raise NotImplementedError

    def kolonner(self):
        """Liste med kolonner; hver kolonne er en liste med widgets."""
        raise NotImplementedError

    def tilbakestill(self):
        raise NotImplementedError

    def beregn(self, vaer):
        raise NotImplementedError

    def nokkeltall(self, res):
        raise NotImplementedError

    def plott(self):
        """{fanenavn: funksjon(resultat, forrige) -> figur}"""
        raise NotImplementedError

    def filnavn(self):
        raise NotImplementedError

    def info(self, res):
        return ""

    def gyldig(self):
        """Returnerer en feilmelding hvis innstillingene ikke kan brukes."""
        return None

    # --- Felles handlinger -----------------------------------------------
    def kjor(self):
        feil = self.gyldig()
        if feil:
            self.status.value = f"<b style='color:#b54708'>{feil}</b>"
            return
        self.knapp_kjor.disabled = True
        self.knapp_kjor.description = "Regner …"
        try:
            vaer = klima.hent_vaeraar(self.aar.value)
            ny = self.beregn(vaer)
            self.forrige = self.resultat
            self.resultat = ny
            self._vis_status(vaer)
            self._vis_tabell()
            self._vis_plott()
            self._vis_nedlasting()
        finally:
            self.knapp_kjor.disabled = False
            self.knapp_kjor.description = "Kjør simulering"

    def _vis_status(self, vaer):
        linjer = vaer.attrs["rapport"].split("\n")
        self.status.value = (
            "<details><summary style='cursor:pointer;color:#52514e'>Om værdataene for "
            f"{self.aar.value}</summary><ul>" + "".join(f"<li>{l}</li>" for l in linjer)
            + "</ul></details>"
        )

    def _vis_tabell(self):
        na = self.nokkeltall(self.resultat)
        fo = self.nokkeltall(self.forrige) if self.forrige is not None else {}
        rader = []
        for k, v in na.items():
            des = 2 if "NOK/kWh" in k else None
            gammel = fo.get(k)
            endring = ""
            if not isinstance(v, str) and gammel is not None and gammel == gammel and abs(gammel) > 1e-9:
                pst = 100 * (v - gammel) / abs(gammel)
                if abs(pst) >= 0.05:
                    endring = f"{pst:+.1f} %".replace(".", ",")
            fet = "font-weight:600" if not k.startswith("  ") else "color:#52514e"
            rader.append(
                f"<tr><td style='text-align:left;padding-right:16px;{fet}'>{k.strip()}</td>"
                f"<td style='text-align:right;{fet}'>{_tall(v, des)}</td>"
                f"<td style='text-align:right;color:#9a9893'>"
                f"{_tall(gammel, des) if gammel is not None else ''}</td>"
                f"<td style='text-align:right'>{endring}</td></tr>"
            )
        self.tabell.value = (
            f"<p style='color:#52514e;margin:4px 0'>{self.info(self.resultat)}</p>"
            "<table style='border-collapse:collapse;min-width:560px'>"
            "<tr style='border-bottom:1px solid #ccc'><th style='text-align:left'>Nøkkeltall</th>"
            "<th style='text-align:right'>Denne kjøringen</th>"
            "<th style='text-align:right;color:#9a9893'>Forrige</th>"
            "<th style='text-align:right'>Endring</th></tr>" + "".join(rader) + "</table>"
        )

    def _vis_plott(self):
        for navn, lag in self.plott().items():
            fig = lag(self.resultat, self.forrige)
            buffer = io.BytesIO()
            fig.savefig(buffer, format="png", dpi=110)
            plt.close(fig)
            self._bilder[navn].value = buffer.getvalue()

    def _vis_nedlasting(self):
        navn = self.filnavn()
        eksport.lagre_csv(self.resultat, f"{navn}.csv")
        self.nedlasting.value = (
            f"<p style='margin:4px 0 6px 0'>Data for hver time i året ({len(self.resultat)} rader):</p>"
            + eksport.nedlastingslenke(self.resultat, f"{navn}.csv", "Last ned CSV for Excel", "excel")
            + eksport.nedlastingslenke(self.resultat, f"{navn}_standard.csv",
                                       "Last ned CSV (standardformat)", "standard")
            + f"<p style='color:#9a9893;font-size:0.9em'>Filen er også lagret i mappen "
            f"<code>utdata/</code> som {navn}.csv</p>"
        )

    def widget(self):
        kolonner = [w.VBox(k) for k in self.kolonner()]
        return w.VBox([
            w.HBox(kolonner, layout=w.Layout(flex_flow="row wrap", grid_gap="24px")),
            w.HBox([self.knapp_kjor, self.knapp_tilbake], layout=w.Layout(margin="16px 0")),
            self.status,
            _overskrift("Resultater"), self.tabell,
            _overskrift("Plott"), self.faner,
            _overskrift("Last ned data"), self.nedlasting,
        ])

    def _ipython_display_(self):
        display(self.widget())


# ===========================================================================
# Husholdninger
# ===========================================================================


class HusholdningPanel(Panel):
    """Panel for husholdningssektoren. Siste resultat ligger i .resultat."""

    def __init__(self, scenarionavn="energia_basis", **kw):
        s = scenario.last_scenario(scenarionavn)
        self.basis = s["husholdninger"]
        self.sol_tak = s["produksjon"]["sol_tak"]
        super().__init__(**kw)

    def _lag_kontroller(self):
        p = self.basis
        self.isolasjon = _velg("Isolasjonsstandard",
                               [(v["navn"], k) for k, v in p["isolasjonsstandarder"].items()])
        self.innetemp = _skyv("Innetemperatur (°C)", 18, 24, 0.5, heltall=False)
        self.boligtyper = {k: _skyv(f"{k.capitalize()} (%)", 0, 100) for k in p["boligtyper"]}
        navn_oppv = {
            "panelovn": "Panelovner (%)", "luft_luft_varmepumpe": "Luft-luft-varmepumpe (%)",
            "bergvarme": "Bergvarme (%)", "fjernvarme": "Fjernvarme (%)", "ved": "Ved (%)",
        }
        self.oppvarming = {k: _skyv(navn_oppv.get(k, k), 0, 100) for k in p["oppvarming"]}
        self.sum_oppvarming = w.HTML()
        self.sum_boliger = w.HTML()
        for s in [*self.oppvarming.values(), *self.boligtyper.values()]:
            s.observe(lambda _: self._oppdater_summer(), "value")
        self.liter = _skyv("Varmtvann (liter/person/døgn)", 20, 100, 5)
        self.el_spes = _skyv("Lys og apparater (kWh/bolig/år)", 2000, 8000, 250)
        self.sol_andel = _skyv("Boliger med solceller (%)", 0, 100, 5)

    def kolonner(self):
        return [
            [_overskrift("Klima og boliger"), self.aar, self.isolasjon, self.innetemp,
             _overskrift("Boligtyper"), *self.boligtyper.values(), self.sum_boliger],
            [_overskrift("Oppvarming"), *self.oppvarming.values(), self.sum_oppvarming,
             _overskrift("Annet forbruk"), self.liter, self.el_spes,
             _overskrift("Solceller på taket"), self.sol_andel],
        ]

    def _oppdater_summer(self):
        def tekst(sliders):
            s = sum(x.value for x in sliders.values())
            farge = "#52514e" if s == 100 else "#b54708"
            merknad = "" if s == 100 else " – skaleres til 100 % når du kjører"
            return f"<span style='color:{farge}'>Sum: {s} %{merknad}</span>"
        self.sum_oppvarming.value = tekst(self.oppvarming)
        self.sum_boliger.value = tekst(self.boligtyper)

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
        self.sol_andel.value = round(100 * p["solceller"]["andel_boliger"])
        self._oppdater_summer()

    def parametre(self):
        """Forutsetningene slik de er stilt inn i panelet."""
        p = copy.deepcopy(self.basis)
        p["isolasjon"] = self.isolasjon.value
        p["innetemperatur_C"] = self.innetemp.value
        for k, s in self.boligtyper.items():
            p["boligtyper"][k]["andel"] = s.value
        p["oppvarming"] = {k: s.value for k, s in self.oppvarming.items()}
        p["varmtvann"]["liter_per_person_dogn"] = self.liter.value
        p["el_spesifikt"]["kWh_per_bolig_aar"] = self.el_spes.value
        p["solceller"]["andel_boliger"] = self.sol_andel.value / 100
        return p

    def gyldig(self):
        if sum(s.value for s in self.oppvarming.values()) == 0 or \
           sum(s.value for s in self.boligtyper.values()) == 0:
            return "Andelene kan ikke alle være 0 %."

    def beregn(self, vaer):
        return husholdninger.beregn(self.parametre(), vaer, self.sol_tak)

    def nokkeltall(self, res):
        return husholdninger.nokkeltall(res)

    def info(self, res):
        a = res.attrs
        return (f"{_tall(a['antall_boliger'])} boliger, {_tall(a['areal_m2'] / 1e6)} millioner m² "
                f"oppvarmet areal, værår {self.aar.value}")

    def plott(self):
        return {
            "Varighetskurve": lambda r, f: plott.varighetskurve(r, f),
            "Kaldeste uke": lambda r, f: plott.kaldeste_uke(r),
            "Sommeruke": lambda r, f: plott.sommeruke(r),
            "Per måned": lambda r, f: plott.maanedlig(r),
            "Mot temperatur": lambda r, f: plott.mot_temperatur(r),
            "Solceller": lambda r, f: plott.solceller_husholdning(r),
        }

    def filnavn(self):
        return f"husholdninger_{self.aar.value}_{self.isolasjon.value}"


def husholdningspanel(scenarionavn="energia_basis"):
    """Lager og viser panelet for husholdninger."""
    return HusholdningPanel(scenarionavn)


# ===========================================================================
# Kraftproduksjon
# ===========================================================================


class TeknologiPanel(Panel):
    """Panel for én produksjonsteknologi."""

    def __init__(self, navn, prod, scen=None, **kw):
        self.navn = navn
        self.scen = scen or scenario.last_scenario()
        self.prod_basis = prod
        self.p_basis = prod[navn]
        super().__init__(**kw)

    # --- Kontroller per teknologi ------------------------------------------
    def _lag_kontroller(self):
        n = self.navn
        self.skyv = {}  # parameternøkkel → widget
        S = self.skyv
        if n in ("vind_land", "havvind"):
            S["installert_MW"] = _skyv("Installert effekt (MW)", 0, 3000, 10)
            S["navhoyde_m"] = _skyv("Navhøyde (m)", 50, 200, 5)
            S["vindfaktor"] = _skyv("Vind i forhold til Ørland", 0.7, 1.5, 0.05, heltall=False)
            S["merkevind_m_per_s"] = _skyv("Full effekt ved (m/s)", 9, 16, 0.5, heltall=False)
        elif n == "sol":
            S["installert_MW"] = _skyv("Installert effekt (MWp)", 0, 2000, 10)
            S["helning_grader"] = _skyv("Helning på panelene (°)", 0, 90, 5)
        elif n == "sol_tak":
            def andel(tekst):
                s = _skyv(tekst, 0, 1, 0.05, heltall=False)
                s.readout_format = ".0%"
                return s
            S["andel_boliger_med_sol"] = andel("Boliger med solceller")
            S["utnyttbar_takandel"] = andel("Andel av taket som brukes")
            S["andel_sorvendt"] = andel("Andel sørvendte tak")
            S["helning_grader"] = _skyv("Takvinkel (°)", 0, 60, 5)
        elif n == "vannkraft":
            S["nedborfelt_km2"] = _skyv("Nedbørfelt (km²)", 100, 15000, 100)
            S["installert_MW"] = _skyv("Turbineffekt (MW)", 0, 6000, 50)
            S["magasin_andel_av_aarstilsig"] = _skyv("Magasin (andel av årstilsig)", 0, 1.5, 0.05,
                                                     heltall=False)
            S["fallhoyde_m"] = _skyv("Fallhøyde (m)", 50, 1200, 25)
        elif n == "elvekraft":
            S["nedborfelt_km2"] = _skyv("Nedbørfelt (km²)", 10, 3000, 10)
            S["installert_MW"] = _skyv("Turbineffekt (MW)", 0, 1000, 5)
            S["fallhoyde_m"] = _skyv("Fallhøyde (m)", 20, 800, 10)
        elif n == "kjernekraft":
            S["type"] = _velg("Reaktortype", [(v["navn"], k) for k, v in self.p_basis["typer"].items()])
            S["antall_enheter"] = _skyv("Antall reaktorer", 0, 8)
            S["revisjon_dager"] = _skyv("Revisjon (dager per år)", 0, 90, 5)
        else:  # kull og gass
            S["installert_MW"] = _skyv("Installert effekt (MW)", 0, 3000, 10)
            S["brukstid_timer"] = _skyv("Driftstimer per år", 0, 8760, 100)
        if "brensel" in self.p_basis:
            b = self.p_basis["brensel"]
            self.brenselspris = _skyv(f"{b.capitalize()}pris (NOK/kWh brensel)", 0, 2, 0.01,
                                      heltall=False)
            self.co2_pris = _skyv("CO₂-pris (NOK/tonn)", 0, 3000, 50)

    def kolonner(self):
        venstre = [_overskrift(self.p_basis["navn"]), self.aar, *self.skyv.values()]
        if "brensel" in self.p_basis:
            return [venstre, [_overskrift("Priser"), self.brenselspris, self.co2_pris]]
        return [venstre]

    def tilbakestill(self):
        self.aar.value = 2018 if 2018 in self.aar.options else self.aar.options[0]
        for k, s in self.skyv.items():
            s.value = self.p_basis[k]
        if "brensel" in self.p_basis:
            self.brenselspris.value = self.prod_basis["brensel"][self.p_basis["brensel"]]["pris_NOK_per_kWh"]
            self.co2_pris.value = self.prod_basis["co2_pris_NOK_per_tonn"]

    def parametre(self):
        """Hele produksjonsdelen av scenarioet, med panelets innstillinger for denne teknologien."""
        prod = copy.deepcopy(self.prod_basis)
        for k, s in self.skyv.items():
            prod[self.navn][k] = s.value
        if "brensel" in self.p_basis:
            prod["brensel"][self.p_basis["brensel"]]["pris_NOK_per_kWh"] = self.brenselspris.value
            prod["co2_pris_NOK_per_tonn"] = self.co2_pris.value
        return prod

    # --- Beregning ---------------------------------------------------------
    def beregn(self, vaer):
        from energia import produksjon
        prod = self.parametre()
        res = produksjon.beregn(prod, vaer, self.navn)
        res.attrs["p"] = prod[self.navn]
        res.attrs["kostnad"] = kostnader.kostnadsoversikt(
            prod, self.navn, res["produksjon_MW"].sum(), res.attrs["installert_MW"],
            res.attrs.get("magasin_GWh", 0.0))
        res.attrs["co2_g_per_kWh"] = kostnader.co2_g_per_kWh(prod, self.navn)
        res.attrs["p"] = prod[self.navn]
        return res

    def nokkeltall(self, res):
        inst = res.attrs["installert_MW"]
        GWh = res["produksjon_MW"].sum() / 1000
        k = res.attrs["kostnad"]
        t = {
            "Installert effekt (MW)": inst,
            "Årsproduksjon (GWh)": GWh,
            "Kapasitetsfaktor (%)": 100 * GWh * 1000 / (inst * 8760) if inst else float("nan"),
            "Fullasttimer (timer/år)": GWh * 1000 / inst if inst else float("nan"),
        }
        n = self.navn
        if n in ("vind_land", "havvind"):
            t["Snittvind i navhøyde (m/s)"] = res["vind_navhoyde_m_per_s"].mean()
            t["Timer med under 5 % effekt"] = float((res["produksjon_MW"] < 0.05 * inst).sum()) if inst else 0.0
        if n == "sol_tak":
            p = res.attrs["p"]
            boliger = sum(b["antall"] for b in p["boliger"].values())
            t["Boliger med solceller"] = boliger * p["andel_boliger_med_sol"]
            t["Takflate med paneler (km²)"] = inst * 1000 / p["kWp_per_m2"] / 1e6
        if n in ("sol", "sol_tak"):
            t["Produksjon per kWp (kWh)"] = GWh * 1e6 / (inst * 1000) if inst else float("nan")
            t["Timer med under 5 % effekt"] = float((res["produksjon_MW"] < 0.05 * inst).sum()) if inst else 0.0
        if n in ("vannkraft", "elvekraft"):
            t["Tilsig i år (GWh)"] = res["tilsig_MW"].sum() / 1000
            t["Flomtap (GWh)"] = res["flomtap_MW"].sum() / 1000
            if n == "vannkraft":
                t["Magasin (GWh)"] = res.attrs["magasin_GWh"]
                t["Laveste fyllingsgrad (%)"] = 100 * res["fyllingsgrad"].min()
        t.update({
            "Investering (MNOK)": k["investering_MNOK"],
            "Årskostnad (MNOK/år)": k["total_MNOK_aar"],
            "Produksjonskostnad (NOK/kWh)": k["LCOE_NOK_per_kWh"],
            "Marginalkostnad (NOK/kWh)": k["marginalkostnad_NOK_per_kWh"],
            "CO₂-utslipp (tonn/år)": GWh * res.attrs["co2_g_per_kWh"],
        })
        return t

    def info(self, res):
        return f"{self.p_basis['navn']}, værår {self.aar.value}"

    def plott(self):
        n = self.navn
        farge = plott.TEKNOLOGIFARGE[n]
        tittel = self.p_basis["navn"]
        P = {"Varighetskurve": lambda r, f: plott.varighetskurve(
            r, f, "produksjon_MW", f"Varighetskurve: {tittel.lower()}", farge)}

        def vinteruke(vk=None, vt="", ve=""):
            return lambda r, f: plott.produksjon_uke(
                r, pd_ts(f"{r.index[0].year}-01-15"), "En vinteruke (fra 15. januar)", farge, vk, vt, ve)

        def sommeruke(vk=None, vt="", ve=""):
            return lambda r, f: plott.produksjon_uke(
                r, pd_ts(f"{r.index[0].year}-07-01"), "En sommeruke (fra 1. juli)", farge, vk, vt, ve)

        if n in ("vind_land", "havvind"):
            v = ("vind_navhoyde_m_per_s", "Vindhastighet i navhøyde", "m/s")
            P["Vinteruke"] = vinteruke(*v)
            P["Sommeruke"] = sommeruke(*v)
            P["Per måned"] = lambda r, f: plott.produksjon_maaned(r, farge)
            P["Vind og effektkurve"] = lambda r, f: plott.vind_og_effektkurve(r, r.attrs["p"])
        elif n in ("sol", "sol_tak"):
            v = ("innstraling_panel_W_per_m2", "Innstråling på sørvendt panel", "W/m²")
            P["Vinteruke"] = vinteruke(*v)
            P["Sommeruke"] = sommeruke(*v)
            P["Per måned"] = lambda r, f: plott.produksjon_maaned(r, farge)
        elif n in ("vannkraft", "elvekraft"):
            P["Gjennom året"] = lambda r, f: plott.vann_aaret(r)
            P["Per måned"] = lambda r, f: plott.produksjon_maaned(r, farge)
        else:
            P["Gjennom året"] = lambda r, f: plott.produksjon_aaret(r, farge, f"{tittel}: produksjon")
        return P

    def filnavn(self):
        return f"{self.navn}_{self.aar.value}"


def _fjernvarmebehov(scen, vaer):
    """Fjernvarmebehovet i husholdninger og tjenesteyting (basisløsningen) for et værår."""
    from energia.sektorer import tjenesteyting
    h = husholdninger.beregn(scen["husholdninger"], vaer, scen["produksjon"]["sol_tak"])
    tj = tjenesteyting.beregn(scen["tjenesteyting"], vaer, scen["produksjon"]["sol_tak"])
    return (h["fjernvarme_MW"] + tj["fjernvarme_MW"]).values


def pd_ts(tekst):
    import pandas as pd
    return pd.Timestamp(tekst)


class Kostnadssammenligning:
    """Sammenligner kostnadene for alle teknologiene, med innstillingene fra panelene."""

    def __init__(self, hent_prod, teknologier=None, screening=True):
        from energia import produksjon
        self.hent_prod = hent_prod
        self.teknologier = teknologier or list(produksjon.MODUL)
        self.vis_screening = screening
        self.knapp = w.Button(description="Oppdater sammenligning", icon="refresh",
                              button_style="primary", layout=w.Layout(width="240px", height="38px"))
        self.knapp.on_click(lambda _: self.oppdater())
        self.forklaring = w.HTML(
            "<p style='max-width:820px'>Her sammenlignes kostnaden per kWh for teknologiene. "
            "Endre renten, prisene, investeringskostnadene og driftstimene med spakene, og trykk "
            "<b>Oppdater sammenligning</b>. "
            "<b>Tilbakestill</b> setter spakene tilbake til utgangspunktet.</p>"
            "<p style='max-width:820px;color:#52514e'>Utgangspunktet er det du har valgt i "
            "teknologifanene (størrelse, vind, helning osv.), eller basisverdiene for teknologier du "
            "ikke har åpnet. Værstyrt kraft regnes med produksjonen i et gjennomsnittlig værår; "
            "regulerbar kraft med antatt antall driftstimer.</p>")
        self.bilde1 = w.Image(format="png", layout=w.Layout(width="100%", max_width="900px"))
        self.bilde2 = w.Image(format="png", layout=w.Layout(width="100%", max_width="900px"))
        self.screening_tekst = w.HTML(
            "<p style='max-width:820px'><b>Screeningkurver</b> viser hva det koster å ha 1 kW "
            "kapasitet i et år, avhengig av hvor mange timer den brukes. Der linjene starter "
            "(0 timer) er de faste kostnadene; stigningen er marginalkostnaden. Kraftverk som "
            "skal gå hele tiden bør ha lav marginalkostnad; reservekraft som sjelden brukes bør "
            "være billig å bygge.</p>")
        self._lag_spaker()

    # --- Spaker for kostnadene -------------------------------------------
    def _har_brensel(self, prod, brensel):
        return any(prod[n].get("brensel") == brensel for n in self.teknologier)

    def _lag_spaker(self):
        from energia import scenario as sc
        prod = self.hent_prod()
        self.rente = _skyv("Rente", 0, 0.12, 0.005, heltall=False)
        self.rente.readout_format = ".1%"
        self.co2 = _skyv("CO₂-pris (NOK/tonn)", 0, 3000, 50)
        self.gasspris = _skyv("Gasspris (NOK/kWh brensel)", 0, 2, 0.01, heltall=False)
        self.kullpris = _skyv("Kullpris (NOK/kWh brensel)", 0, 1, 0.01, heltall=False)
        self.uran = _skyv("Uranbrensel og drift (NOK/kWh)", 0, 0.5, 0.01, heltall=False)
        self.timer = {n: _skyv(prod[n]["kortnavn"], 0, 8760, 100)
                      for n in self.teknologier if "brukstid_timer" in prod[n]}
        self.invest = {}
        for navn in self.teknologier:
            p = kostnader.parametre(prod, navn)
            if "investering_MNOK_per_MW" not in p:
                continue
            maks = max(10, round(3 * p["investering_MNOK_per_MW"]))
            self.invest[navn] = _skyv(f"{prod[navn]['kortnavn']}", 0, maks, 0.5, heltall=False)
        self.knapp_tilbake = w.Button(description="Tilbakestill", icon="undo",
                                      tooltip="Setter spakene tilbake til verdiene i teknologifanene",
                                      layout=w.Layout(width="200px", height="38px"))
        self.knapp_tilbake.on_click(lambda _: (self.synkroniser(), self.oppdater()))
        okonomi = [_overskrift("Økonomi"), self.rente]
        if self._har_brensel(prod, "gass") or self._har_brensel(prod, "kull"):
            okonomi.append(self.co2)
        if self._har_brensel(prod, "gass"):
            okonomi.append(self.gasspris)
        if self._har_brensel(prod, "kull"):
            okonomi.append(self.kullpris)
        if "kjernekraft" in self.teknologier:
            okonomi.append(self.uran)
        hoyre = [_overskrift("Investering (MNOK per MW)"), *self.invest.values()]
        if self.timer:
            hoyre += [_overskrift("Driftstimer per år"), *self.timer.values()]
        self.spaker = w.HBox([w.VBox(okonomi), w.VBox(hoyre)],
                             layout=w.Layout(flex_flow="row wrap", grid_gap="24px"))
        self.synkroniser()

    def synkroniser(self):
        """Setter spakene til verdiene fra teknologifanene (eller basis)."""
        prod = self.hent_prod()
        self.rente.value = prod["rente"]
        self.co2.value = prod["co2_pris_NOK_per_tonn"]
        self.gasspris.value = prod["brensel"]["gass"]["pris_NOK_per_kWh"]
        self.kullpris.value = prod["brensel"]["kull"]["pris_NOK_per_kWh"]
        for navn, s in self.invest.items():
            s.value = kostnader.parametre(prod, navn)["investering_MNOK_per_MW"]
        self.uran.value = prod["kjernekraft"]["variabel_NOK_per_kWh"]
        for navn, s in self.timer.items():
            s.value = prod[navn]["brukstid_timer"]

    def _med_spaker(self, prod):
        prod["rente"] = self.rente.value
        prod["co2_pris_NOK_per_tonn"] = self.co2.value
        prod["brensel"]["gass"]["pris_NOK_per_kWh"] = self.gasspris.value
        prod["brensel"]["kull"]["pris_NOK_per_kWh"] = self.kullpris.value
        for navn, s in self.invest.items():
            if navn == "kjernekraft":
                p = prod[navn]
                p["typer"][p["type"]]["investering_MNOK_per_MW"] = s.value
            else:
                prod[navn]["investering_MNOK_per_MW"] = s.value
        if "kjernekraft" in self.teknologier:
            prod["kjernekraft"]["variabel_NOK_per_kWh"] = self.uran.value
        for navn, s in self.timer.items():
            prod[navn]["brukstid_timer"] = s.value
        return prod

    def oppdater(self):
        from energia import produksjon
        prod = self._med_spaker(self.hent_prod())
        oversikt = {}
        aar = klima.tilgjengelige_aar()
        for navn in self.teknologier:
            p = prod[navn]
            if "investering_MNOK_per_MW" not in kostnader.parametre(prod, navn):
                continue
            if navn in ("kullkraft", "gasskraft", "gassturbin"):
                inst = p["installert_MW"]
                MWh = inst * min(p["brukstid_timer"], 8760 * p["tilgjengelighet"])
                magasin = 0.0
            else:
                MWh, magasin, inst = 0.0, 0.0, 0.0
                utvalg = aar[::3]  # noen år gir et godt snitt og går raskt
                for a in utvalg:
                    r = produksjon.beregn(prod, klima.hent_vaeraar(a), navn)
                    MWh += r["produksjon_MW"].sum() / len(utvalg)
                    magasin, inst = r.attrs.get("magasin_GWh", 0.0), r.attrs["installert_MW"]
            if inst <= 0 or MWh <= 0:
                continue
            k = kostnader.kostnadsoversikt(prod, navn, MWh, inst, magasin)
            oversikt[p["navn"]] = {"per_kWh": k["per_kWh"], "fullasttimer": MWh / inst}
        fig = plott.kostnad_per_kWh(oversikt)
        self.bilde1.value = _png(fig)
        if not self.vis_screening:
            return

        # Regulerbar kraft: kostnad per kW og år som funksjon av driftstimer
        kurver = {}
        farger = {"kjernekraft": plott.FIOLETT, "kullkraft": plott.MOERKGRAA,
                  "gasskraft": plott.ORANSJE, "gassturbin": plott.GUL}
        for navn, farge in farger.items():
            fast = kostnader.aarskostnad(prod, navn, 1.0)  # per MW: MNOK → NOK per kW = × 1000
            fast_NOK_per_kW = (fast["kapital_MNOK_aar"] + fast["fast_drift_MNOK_aar"]) * 1000
            marg = sum(kostnader.marginalkostnad(prod, navn).values())
            kurver[prod[navn]["navn"]] = (fast_NOK_per_kW, marg, farge)
        self.bilde2.value = _png(plott.screeningkurver(kurver))

    def widget(self):
        deler = [self.forklaring, self.spaker,
                 w.HBox([self.knapp, self.knapp_tilbake], layout=w.Layout(margin="16px 0")), self.bilde1]
        if self.vis_screening:
            deler += [self.screening_tekst, self.bilde2]
        return w.VBox(deler)


def _png(fig):
    buffer = io.BytesIO()
    fig.savefig(buffer, format="png", dpi=110)
    plt.close(fig)
    return buffer.getvalue()


# ===========================================================================
# Tjenesteyting og turisme
# ===========================================================================


def _prosent(tekst):
    s = _skyv(tekst, 0, 1, 0.05, heltall=False)
    s.readout_format = ".0%"
    return s


class TjenesteytingPanel(Panel):
    """Panel for tjenesteyting og turisme."""

    def __init__(self, scenarionavn="energia_basis", **kw):
        s = scenario.last_scenario(scenarionavn)
        self.basis = s["tjenesteyting"]
        self.sol_tak = s["produksjon"]["sol_tak"]
        super().__init__(**kw)

    def _lag_kontroller(self):
        p = self.basis
        self.standard = _velg("Energistandard", [(v["navn"], k) for k, v in p["energistandarder"].items()])
        self.gjestedogn = _skyv("Gjestedøgn per år (millioner)", 0, 6, 0.1, heltall=False)
        self.areal = {k: _skyv(f"{b['navn']} (m²/innbygger)", 0, 15, 0.5, heltall=False)
                      for k, b in p["byggtyper"].items() if k != "hotell"}
        navn = {"fjernvarme": "Fjernvarme (%)", "varmepumpe": "Varmepumpe (%)",
                "direkte_elektrisk": "Direkte elektrisk (%)"}
        self.oppvarming = {k: _skyv(navn[k], 0, 100) for k in p["oppvarming"]}
        self.sum_oppvarming = w.HTML()
        for s in self.oppvarming.values():
            s.observe(lambda _: self._oppdater_sum(), "value")
        self.sol_andel = _skyv("Bygg med solceller (%)", 0, 100, 5)

    def _oppdater_sum(self):
        s = sum(x.value for x in self.oppvarming.values())
        farge = "#52514e" if s == 100 else "#b54708"
        merknad = "" if s == 100 else " – skaleres til 100 % når du kjører"
        self.sum_oppvarming.value = f"<span style='color:{farge}'>Sum: {s} %{merknad}</span>"

    def kolonner(self):
        return [
            [_overskrift("Klima og bygg"), self.aar, self.standard,
             _overskrift("Areal per innbygger"), *self.areal.values(),
             _overskrift("Turisme"), self.gjestedogn],
            [_overskrift("Oppvarming"), *self.oppvarming.values(), self.sum_oppvarming,
             _overskrift("Solceller på flate tak"), self.sol_andel],
        ]

    def tilbakestill(self):
        p = self.basis
        self.aar.value = 2018 if 2018 in self.aar.options else self.aar.options[0]
        self.standard.value = p["energistandard"]
        self.gjestedogn.value = p["turisme"]["gjestedogn_per_aar"] / 1e6
        for k, s in self.areal.items():
            s.value = p["byggtyper"][k]["m2_per_innbygger"]
        for k, s in self.oppvarming.items():
            s.value = round(100 * p["oppvarming"][k])
        self.sol_andel.value = round(100 * p["solceller"]["andel_bygg"])
        self._oppdater_sum()

    def parametre(self):
        p = copy.deepcopy(self.basis)
        p["energistandard"] = self.standard.value
        p["turisme"]["gjestedogn_per_aar"] = self.gjestedogn.value * 1e6
        for k, s in self.areal.items():
            p["byggtyper"][k]["m2_per_innbygger"] = s.value
        p["oppvarming"] = {k: s.value for k, s in self.oppvarming.items()}
        p["solceller"]["andel_bygg"] = self.sol_andel.value / 100
        return p

    def gyldig(self):
        if sum(s.value for s in self.oppvarming.values()) == 0:
            return "Andelene for oppvarming kan ikke alle være 0 %."

    def beregn(self, vaer):
        from energia.sektorer import tjenesteyting
        return tjenesteyting.beregn(self.parametre(), vaer, self.sol_tak)

    def nokkeltall(self, res):
        from energia.sektorer import tjenesteyting
        return tjenesteyting.nokkeltall(res)

    def info(self, res):
        return (f"{_tall(sum(res.attrs['areal_m2'].values()) / 1e6)} millioner m² næringsbygg, "
                f"{_tall(res.attrs['gjestedogn'] / 1e6)} millioner gjestedøgn, værår {self.aar.value}")

    def plott(self):
        S = plott.STABEL_TJENESTEYTING
        return {
            "Varighetskurve": lambda r, f: plott.varighetskurve(r, f),
            "Kaldeste uke": lambda r, f: plott.kaldeste_uke(r, S),
            "Sommeruke": lambda r, f: plott.sommeruke(r, S),
            "Per måned": lambda r, f: plott.maanedlig(r, S),
            "Per byggtype": lambda r, f: plott.per_kategori(
                {n: r[f"el_{k}_MW"].sum() / 1000 for k, n in r.attrs["byggnavn"].items()},
                "Strømforbruk per byggtype"),
            "Solceller": lambda r, f: plott.solceller_husholdning(r, "byggene"),
        }

    def filnavn(self):
        return f"tjenesteyting_{self.aar.value}"


# ===========================================================================
# Industri
# ===========================================================================


_HUSHOLDNINGER_GWH = {}


def _husholdninger_basis_GWh(aar):
    """Strømforbruket i husholdningene (basisløsningen), til sammenligning."""
    if aar not in _HUSHOLDNINGER_GWH:
        s = scenario.last_scenario()
        r = husholdninger.beregn(s["husholdninger"], klima.hent_vaeraar(aar))
        _HUSHOLDNINGER_GWH[aar] = r["el_totalt_MW"].sum() / 1000
    return _HUSHOLDNINGER_GWH[aar]


class IndustriPanel(Panel):
    """Panel for kraftkrevende industri. Basisløsningen har ingen industri."""

    def __init__(self, scenarionavn="energia_basis", **kw):
        self.basis = scenario.last_scenario(scenarionavn)["industri"]
        super().__init__(**kw)

    def _lag_kontroller(self):
        self.it_last = _skyv("Datasenter: IT-last (MW)", 0, 1000, 10)
        self.ammoniakk = _skyv("Ammoniakk (1000 tonn/år)", 0, 1000, 10)
        self.aluminium = _skyv("Aluminium (1000 tonn/år)", 0, 600, 10)

    def kolonner(self):
        return [[_overskrift("Industri på Energia"), self.aar, self.it_last, self.ammoniakk, self.aluminium]]

    def tilbakestill(self):
        p = self.basis
        self.aar.value = 2018 if 2018 in self.aar.options else self.aar.options[0]
        self.it_last.value = p["datasenter"]["it_last_MW"]
        self.ammoniakk.value = round(p["ammoniakk"]["tonn_per_aar"] / 1000)
        self.aluminium.value = round(p["aluminium"]["tonn_per_aar"] / 1000)

    def parametre(self):
        p = copy.deepcopy(self.basis)
        p["datasenter"]["it_last_MW"] = self.it_last.value
        p["ammoniakk"]["tonn_per_aar"] = self.ammoniakk.value * 1000
        p["aluminium"]["tonn_per_aar"] = self.aluminium.value * 1000
        return p

    def beregn(self, vaer):
        from energia.sektorer import industri
        return industri.beregn(self.parametre(), vaer)

    def nokkeltall(self, res):
        from energia.sektorer import industri
        return industri.nokkeltall(res, _husholdninger_basis_GWh(self.aar.value))

    def info(self, res):
        if res["el_totalt_MW"].sum() == 0:
            return "Ingen industri ennå. Legg til industri med skyveknappene og kjør simuleringen."
        return f"Værår {self.aar.value}"

    def plott(self):
        S = plott.STABEL_INDUSTRI
        tom = "Ingen industri valgt ennå. Legg til industri med skyveknappene."

        def hvis_industri(lag):
            return lambda r, f: lag(r, f) if r["el_totalt_MW"].sum() > 0 else plott.tom_figur(tom)

        def sammenligning(r, f):
            verdier = {"Husholdninger (basis)": _husholdninger_basis_GWh(self.aar.value)}
            for k, navn, _ in S[::-1]:
                verdier[navn] = r[k].sum() / 1000
            farger = {"Husholdninger (basis)": plott.GRAA, **{n: fa for _, n, fa in S}}
            return plott.per_kategori(verdier, "Årlig strømforbruk sammenlignet med husholdningene",
                                      "GWh", farger)

        return {
            "Sammenlignet med husholdningene": sammenligning,
            "Per måned": hvis_industri(lambda r, f: plott.maanedlig(r, S)),
            "Varighetskurve": hvis_industri(lambda r, f: plott.varighetskurve(r, f)),
            "Datasenter": lambda r, f: plott.pue_gjennom_aaret(r) if r["el_datasenter_MW"].sum() > 0
            else plott.tom_figur("Ikke noe datasenter valgt."),
        }

    def filnavn(self):
        return f"industri_{self.aar.value}"


# ===========================================================================
# Samlet forbruk
# ===========================================================================


class SamletPanel(Panel):
    """Alle forbrukssektorene lagt sammen, med innstillingene fra de andre fanene."""

    def __init__(self, hent_paneler, scenarionavn="energia_basis", **kw):
        self.hent_paneler = hent_paneler
        self.scen = scenario.last_scenario(scenarionavn)
        self.kilder = {}
        super().__init__(**kw)

    def _lag_kontroller(self):
        self.forklaring = w.HTML(
            "<p style='max-width:600px'>Her legges sektorene sammen, med innstillingene du har valgt i "
            "de andre fanene. Sektorer du ikke har åpnet, får basisløsningen (industri: ingen). "
            "Transport (økt 2) er med som i basisløsningen: alle kjøretøy elektriske, lading når folk "
            "kommer hjem.</p>")

    def kolonner(self):
        return [[_overskrift("Samlet forbruk"), self.forklaring, self.aar]]

    def tilbakestill(self):
        self.aar.value = 2018 if 2018 in self.aar.options else self.aar.options[0]

    def beregn(self, vaer):
        from energia.sektorer import industri, tjenesteyting, transport
        paneler = self.hent_paneler()
        s = self.scen
        sol_tak = s["produksjon"]["sol_tak"]

        def param(nokkel, standard):
            panel = paneler.get(nokkel)
            self.kilder[nokkel] = "dine innstillinger" if panel is not None else "basis"
            return panel.parametre() if panel is not None else standard

        h = husholdninger.beregn(param("husholdninger", s["husholdninger"]), vaer, sol_tak)
        tj = tjenesteyting.beregn(param("tjenesteyting", s["tjenesteyting"]), vaer, sol_tak)
        ind = industri.beregn(param("industri", s["industri"]), vaer)
        tr = transport.beregn(param("transport", s["transport"]), vaer)
        res = pd.DataFrame({
            "temperatur_C": vaer["temperatur_C"],
            "el_husholdninger_MW": h["el_totalt_MW"],
            "el_tjenesteyting_MW": tj["el_totalt_MW"],
            "el_industri_MW": ind["el_totalt_MW"],
            "el_transport_MW": tr["el_totalt_MW"],
        })
        sektorer = ["el_husholdninger_MW", "el_tjenesteyting_MW", "el_industri_MW", "el_transport_MW"]
        res["el_totalt_MW"] = res[sektorer].sum(axis=1)
        res["sol_tak_MW"] = h["sol_tak_MW"] + tj["sol_tak_MW"]
        res["el_fra_nettet_MW"] = (h["el_fra_nettet_MW"] + tj["el_fra_nettet_MW"] + ind["el_totalt_MW"]
                                   + tr["el_totalt_MW"])
        res["fjernvarme_MW"] = h["fjernvarme_MW"] + tj["fjernvarme_MW"]
        res["spillvarme_datasenter_MW"] = ind["spillvarme_datasenter_MW"]
        res.attrs["innbyggere"] = s["husholdninger"]["innbyggere"]
        return res

    def nokkeltall(self, res):
        topp = res["el_totalt_MW"].idxmax()
        GWh = res["el_totalt_MW"].sum() / 1000
        return {
            "Strømforbruk (GWh/år)": GWh,
            "  – husholdninger (GWh)": res["el_husholdninger_MW"].sum() / 1000,
            "  – tjenesteyting og turisme (GWh)": res["el_tjenesteyting_MW"].sum() / 1000,
            "  – industri (GWh)": res["el_industri_MW"].sum() / 1000,
            "  – transport (GWh)": res["el_transport_MW"].sum() / 1000,
            "Høyeste timeforbruk, topplast (MW)": res["el_totalt_MW"].max(),
            "Tidspunkt for topplast": topp.strftime("%d.%m. kl. %H"),
            "Laveste timeforbruk (MW)": res["el_totalt_MW"].min(),
            "Strøm per innbygger (kWh/år)": GWh * 1e6 / res.attrs["innbyggere"],
            "Solproduksjon på tak (GWh)": res["sol_tak_MW"].sum() / 1000,
            "Strøm hentet fra nettet (GWh)": res["el_fra_nettet_MW"].sum() / 1000,
            "Fjernvarmebehov (GWh)": res["fjernvarme_MW"].sum() / 1000,
            "Spillvarme fra datasenter (GWh)": res["spillvarme_datasenter_MW"].sum() / 1000,
        }

    def info(self, res):
        navn = {"husholdninger": "Husholdninger", "tjenesteyting": "Tjenesteyting", "industri": "Industri",
                "transport": "Transport (økt 2)"}
        deler = [f"{navn[k]}: {v}" for k, v in self.kilder.items()]
        return f"Værår {self.aar.value}. " + " · ".join(deler)

    def plott(self):
        def S(r):
            return plott.stabel_sektorer(r)
        return {
            "Kaldeste uke": lambda r, f: plott.kaldeste_uke(r, S(r)),
            "Sommeruke": lambda r, f: plott.sommeruke(r, S(r)),
            "Per måned": lambda r, f: plott.maanedlig(r, S(r)),
            "Varighetskurve": lambda r, f: plott.varighetskurve(r, f),
            "Sektorer og topplast": lambda r, f: plott.topplast_bidrag(r),
        }

    def filnavn(self):
        return f"samlet_forbruk_{self.aar.value}"


# ===========================================================================
# Økt 2: varmepumper
# ===========================================================================


def _husholdninger_basis(aar):
    """Husholdningene i basisløsningen for et værår (til sammenligning)."""
    if aar not in _HUSHOLDNINGER_RES:
        s = scenario.last_scenario()
        _HUSHOLDNINGER_RES[aar] = husholdninger.beregn(s["husholdninger"], klima.hent_vaeraar(aar))
    return _HUSHOLDNINGER_RES[aar]


_HUSHOLDNINGER_RES = {}


class VarmepumpePanel(Panel):
    """COP fra Carnot gjennom året, og hva varmepumper betyr for Energias strømforbruk."""

    SCENARIER = {
        "Bare panelovner": {"panelovn": 1},
        "Basisløsningen": None,
        "Alle luft-luft": {"luft_luft_varmepumpe": 1},
        "Alle bergvarme": {"bergvarme": 1},
    }

    def __init__(self, scenarionavn="energia_basis", **kw):
        self.scen = scenario.last_scenario(scenarionavn)
        self.vp_basis = self.scen["varmepumper"]
        super().__init__(**kw)

    def _lag_kontroller(self):
        self.type = _velg("Varmepumpe", [(v["navn"], k) for k, v in self.vp_basis["typer"].items()])
        self.tur = _skyv("Leverer varme ved (°C)", 25, 90, 5)
        self.andel = _skyv("Andel av Carnot", 0.2, 0.7, 0.01, heltall=False)
        self.andel.readout_format = ".0%"
        self.type.observe(lambda _: self._type_standard(), "value")

    def _type_standard(self):
        t = self.vp_basis["typer"][self.type.value]
        self.tur.value = t["turtemperatur_C"]
        self.andel.value = t["carnot_andel"]

    def kolonner(self):
        return [[_overskrift("Varmepumpe"), self.aar, self.type, self.tur, self.andel]]

    def tilbakestill(self):
        self.aar.value = 2018 if 2018 in self.aar.options else self.aar.options[0]
        self.type.value = "luft_luft"
        self._type_standard()

    def parametre(self):
        vp = copy.deepcopy(self.vp_basis)
        vp["typer"][self.type.value]["turtemperatur_C"] = self.tur.value
        vp["typer"][self.type.value]["carnot_andel"] = self.andel.value
        return vp

    def beregn(self, vaer):
        from energia import varmepumpe
        vp = self.parametre()
        T_kilde = varmepumpe.kildetemperatur(self.type.value, vp, vaer)
        res = pd.DataFrame({
            "temperatur_C": vaer["temperatur_C"],
            "kildetemperatur_C": T_kilde,
            "cop_carnot": varmepumpe.carnot_cop(T_kilde, self.tur.value),
            "cop": varmepumpe.cop(self.type.value, vp, vaer),
        })
        scenarier = {}
        for navn, blanding in self.SCENARIER.items():
            p = copy.deepcopy(self.scen["husholdninger"])
            if blanding is not None:
                p["oppvarming"] = {k: blanding.get(k, 0) for k in p["oppvarming"]}
            scenarier[navn] = husholdninger.beregn(p, vaer, vp=vp)
        res.attrs["scenarier"] = scenarier
        return res

    def nokkeltall(self, res):
        vekt = np.clip(15 - res["temperatur_C"].values, 0, None)  # vekt: når det trengs oppvarming
        t = {
            "COP, snitt i fyringssesongen": float(np.average(res["cop"], weights=vekt)),
            "COP, laveste time": res["cop"].min(),
            "Carnot-COP, snitt i fyringssesongen": float(np.average(res["cop_carnot"], weights=vekt)),
            "Laveste temperatur i varmekilden (°C)": res["kildetemperatur_C"].min(),
        }
        for navn, r in res.attrs["scenarier"].items():
            t[f"{navn}: strøm (GWh)"] = r["el_totalt_MW"].sum() / 1000
            t[f"  – topplast (MW)  [{navn.lower()}]"] = r["el_totalt_MW"].max()
        return t

    def info(self, res):
        return (f"{self.vp_basis['typer'][self.type.value]['navn']}, værår {self.aar.value}. "
                "Nederst i tabellen: husholdningene på Energia med ulike oppvarmingsløsninger.")

    def plott(self):
        return {
            "COP gjennom året": lambda r, f: plott.cop_gjennom_aaret(r),
            "COP mot temperatur": lambda r, f: plott.cop_mot_temperatur(r, self.andel.value, self.tur.value),
            "Energia: oppvarmingsløsninger": lambda r, f: plott.oppvarming_scenarier(r.attrs["scenarier"]),
        }

    def filnavn(self):
        return f"varmepumpe_{self.type.value}_{self.aar.value}"


# ===========================================================================
# Økt 2: termisk kraft
# ===========================================================================


class TermiskPanel(Panel):
    """Carnot, energiflyt og kraftvarme for varmekraftverk."""

    def __init__(self, scenarionavn="energia_basis", **kw):
        self.scen = scenario.last_scenario(scenarionavn)
        self.tp_basis = self.scen["termisk"]
        super().__init__(**kw)

    def _lag_kontroller(self):
        self.type = _velg("Kraftverk", [(v["navn"], k) for k, v in self.tp_basis["typer"].items()])
        self.drift = w.ToggleButtons(options=[("Kondenskraft (bare strøm)", False),
                                              ("Kraftvarme (strøm og fjernvarme)", True)],
                                     style={"button_width": "230px"})
        self.installert = _skyv("Installert effekt, strøm (MW)", 10, 1000, 10)
        self.avfall_kg = _skyv("Restavfall (kg/person/år)", 100, 600, 10)
        self.avfall_MW = _skyv("Installert effekt, strøm (MW)", 0.1, 10, 0.1, heltall=False)
        self.type.observe(lambda _: self._type_standard(), "value")
        self.avfall_kg.observe(lambda _: self._avfall_maks(), "value")
        self.drift.observe(lambda _: self._avfall_maks(), "value")
        self.kondensator = _skyv("Kjølevann, kondens (°C)", 5, 45, 1)
        self.fjv_tur = _skyv("Fjernvarmevann ut (°C)", 60, 120, 5)

    def _type_standard(self):
        """Avfallsforbrenning: maks effekt er det som trengs for å brenne alt avfallet."""
        avfall = self.type.value == "avfall"
        self.installert.layout.display = "none" if avfall else ""
        self.avfall_kg.layout.display = "" if avfall else "none"
        self.avfall_MW.layout.display = "" if avfall else "none"
        if avfall:
            self.drift.value = True
            self._avfall_maks(fyll=True)

    def _avfall_maks(self, fyll=False):
        """Setter maks på effekt-spaken til det som brenner alt avfallet (avhenger av driftsform)."""
        from energia import varmekraft
        tp = self.parametre()
        v = varmekraft.virkningsgrader(tp, "avfall", self.drift.value)
        maks = round(varmekraft.avfall_MW_brensel(tp, self.scen["husholdninger"]["innbyggere"]) * v["strom"], 1)
        gammel_maks = self.avfall_MW.max
        self.avfall_MW.max = max(maks, 0.1)
        if fyll or self.avfall_MW.value >= gammel_maks - 0.05 or self.avfall_MW.value > maks:
            self.avfall_MW.value = maks

    def kolonner(self):
        return [[_overskrift("Varmekraftverk"), self.aar, self.type, self.drift, self.installert,
                 self.avfall_kg, self.avfall_MW,
                 _overskrift("Temperaturer"), self.kondensator, self.fjv_tur]]

    def tilbakestill(self):
        self.aar.value = 2018 if 2018 in self.aar.options else self.aar.options[0]
        self.type.value = "kullkraft"
        self.drift.value = False
        self.installert.value = self.tp_basis["installert_MW"]
        self.kondensator.value = self.tp_basis["kondensator_C"]
        self.fjv_tur.value = self.tp_basis["fjernvarme_tur_C"]
        self.avfall_kg.value = self.tp_basis["avfall"]["avfall_kg_per_person_aar"]
        self._type_standard()

    def parametre(self):
        tp = copy.deepcopy(self.tp_basis)
        tp["installert_MW"] = self.avfall_MW.value if self.type.value == "avfall" else self.installert.value
        tp["kondensator_C"] = self.kondensator.value
        tp["fjernvarme_tur_C"] = self.fjv_tur.value
        tp["avfall"]["avfall_kg_per_person_aar"] = self.avfall_kg.value
        return tp

    def beregn(self, vaer):
        from energia import varmekraft
        return varmekraft.beregn(self.parametre(), vaer, self.type.value, self.drift.value,
                                 _fjernvarmebehov(self.scen, vaer), self.scen["produksjon"]["brensel"],
                                 innbyggere=self.scen["husholdninger"]["innbyggere"])

    def nokkeltall(self, res):
        v = res.attrs["virkningsgrader"]
        el = res["produksjon_MW"].sum() / 1000
        varme = res["fjernvarme_MW"].sum() / 1000
        behov = res["fjernvarmebehov_MW"].sum() / 1000
        co2 = res["co2_tonn"].sum()
        t = {}
        if "avfall_tonn" in res.attrs:
            t["Restavfall på Energia (tonn/år)"] = res.attrs["avfall_tonn"]
            t["  – brent i anlegget (tonn/år)"] = res.attrs["avfall_brent_tonn"]
            t["  – må håndteres på annen måte (tonn/år)"] = res.attrs["avfall_tonn"] - res.attrs["avfall_brent_tonn"]
        t.update({
            "Carnot-grense (%)": 100 * v["carnot"],
            "Strøm (% av brenselet)": 100 * v["strom"],
            "Fjernvarme (% av brenselet)": 100 * v["fjernvarme"],
            "Spillvarme (% av brenselet)": 100 * v["spillvarme"],
            "Spillvarme som ikke blir brukt (GWh/år)": res["spillvarme_MW"].sum() / 1000,
            "Utnyttet totalt (%)": 100 * (v["strom"] + v["fjernvarme"]),
            "Strømproduksjon (GWh/år)": el,
            "Fjernvarme levert (GWh/år)": varme,
            "Brensel (GWh/år)": res["brensel_MW"].sum() / 1000,
            "Andel av fjernvarmebehovet dekket (%)": 100 * varme / behov if behov else float("nan"),
            "CO₂-utslipp (tonn/år)": co2,
            "CO₂ per kWh strøm (gram)": co2 / el if el else float("nan"),
            "CO₂ per kWh strøm + varme (gram)": co2 / (el + varme) if el + varme else float("nan"),
        })
        return t

    def info(self, res):
        if not res.attrs["kraftvarme"]:
            drift = "kondenskraft, full drift"
        elif self.tp_basis["typer"][res.attrs["type"]].get("jevn_drift"):
            drift = "kraftvarme, jevn drift hele året"
        else:
            drift = "kraftvarme, styrt etter fjernvarmebehovet"
        tekst = f"{res.attrs['navn']}, {drift}, værår {self.aar.value}"
        if res.attrs["type"] == "avfall":
            tekst += (". Største mulige anlegg (maks på spaken) brenner alt restavfallet; "
                      "et mindre anlegg gir avfall som må deponeres eller sendes bort.")
        return tekst

    def plott(self):
        return {
            "Energiflyt": lambda r, f: plott.sankey_varmekraft(
                r.attrs["virkningsgrader"], f"Energiflyt: {r.attrs['navn'].lower()}"),
            "Carnot og virkningsgrad": lambda r, f: plott.carnot_sammenligning(self.parametre()),
            "Gjennom året": lambda r, f: plott.varmekraft_aaret(r),
            "Fjernvarme per måned": lambda r, f: plott.fjernvarme_dekning(r) if r.attrs["kraftvarme"]
            else plott.tom_figur("Velg kraftvarme for å levere fjernvarme."),
        }

    def filnavn(self):
        return f"varmekraft_{self.type.value}_{'kraftvarme' if self.drift.value else 'kondens'}_{self.aar.value}"


# ===========================================================================
# Økt 2: transport
# ===========================================================================


class TransportPanel(Panel):
    """Personbiler, busser og ferger. Basis: alt elektrisk."""

    def __init__(self, scenarionavn="energia_basis", **kw):
        self.basis = scenario.last_scenario(scenarionavn)["transport"]
        super().__init__(**kw)

    def _lag_kontroller(self):
        from energia.sektorer import transport
        self.elbil = _skyv("Elbiler (%)", 0, 100, 5)
        self.lading = _velg("Når lades bilene?", [(v, k) for k, v in transport.LADEVALG.items()])
        self.biler = _skyv("Biler per innbygger", 0.1, 0.8, 0.05, heltall=False)
        self.km = _skyv("Km per bil per år", 4000, 25000, 500)
        self.elbuss = _skyv("Elbusser (%)", 0, 100, 5)
        self.elferge = _skyv("Elferger (%)", 0, 100, 5)

    def kolonner(self):
        return [[_overskrift("Personbiler"), self.aar, self.elbil, self.lading, self.biler, self.km],
                [_overskrift("Kollektivtransport"), self.elbuss, self.elferge]]

    def tilbakestill(self):
        p = self.basis
        self.aar.value = 2018 if 2018 in self.aar.options else self.aar.options[0]
        self.elbil.value = round(100 * p["personbiler"]["elbil_andel"])
        self.lading.value = p["personbiler"]["lading"]
        self.biler.value = p["personbiler"]["biler_per_innbygger"]
        self.km.value = p["personbiler"]["km_per_bil_aar"]
        self.elbuss.value = round(100 * p["busser"]["elbuss_andel"])
        self.elferge.value = round(100 * p["ferger"]["elferge_andel"])

    def parametre(self):
        p = copy.deepcopy(self.basis)
        p["personbiler"].update(elbil_andel=self.elbil.value / 100, lading=self.lading.value,
                                biler_per_innbygger=self.biler.value, km_per_bil_aar=self.km.value)
        p["busser"]["elbuss_andel"] = self.elbuss.value / 100
        p["ferger"]["elferge_andel"] = self.elferge.value / 100
        return p

    def beregn(self, vaer):
        from energia.sektorer import transport
        return transport.beregn(self.parametre(), vaer)

    def nokkeltall(self, res):
        from energia.sektorer import transport
        return transport.nokkeltall(res, _husholdninger_basis(self.aar.value))

    def info(self, res):
        return f"{_tall(res.attrs['biler'])} personbiler, værår {self.aar.value}"

    def plott(self):
        def kaldeste(r, f):
            h = _husholdninger_basis(self.aar.value)
            start = plott._kaldeste_uke_start(r)
            return plott.transport_og_husholdninger(r, h, start, f"Husholdninger og lading, kaldeste uke ({start:%d.%m.}–)")

        def fossil(r, f):
            p = r.attrs["p"]
            b, d = p["personbiler"], p["drivstoff"]
            liter_per_km = b["fossilbil_liter_per_100km"] / 100
            return plott.elbil_mot_fossilbil(r["elbil_kWh_per_km"].mean() * (1 + b["ladetap"]),
                                             liter_per_km * d["kWh_per_liter"],
                                             liter_per_km * d["co2_kg_per_liter"] * 1000)

        return {
            "Kaldeste uke": kaldeste,
            "Per måned": lambda r, f: plott.maanedlig(r, plott.STABEL_TRANSPORT),
            "Varighetskurve": lambda r, f: plott.varighetskurve(r, f),
            "Elbil mot fossilbil": fossil,
        }

    def filnavn(self):
        return f"transport_{self.aar.value}"


# ===========================================================================
# Velger: én notebook per økt, med faner som velges med knapper
# ===========================================================================


class Plassholder:
    """Vises for deler av simulatoren som ikke er laget ennå."""

    def __init__(self, tittel, tekst):
        self.tittel = tittel
        self.tekst = tekst
        self.resultat = None

    def widget(self):
        return w.HTML(
            "<div style='max-width:820px;padding:12px 16px;margin-top:12px;border-left:4px solid #9a9893;"
            f"background:rgba(154,152,147,0.10)'><b>{self.tittel} – kommer</b>{self.tekst}</div>")


class Velgerpanel:
    """Knapper øverst for å velge én del om gangen.

    valg: liste med (etikett, nøkkel, fabrikk), der fabrikk() lager et panel
    (med .widget()). Panelene lages først når de velges.
    """

    def __init__(self, valg, ledetekst="Velg:"):
        self._valg = {nokkel: fabrikk for _, nokkel, fabrikk in valg}
        self.paneler = {}
        self.ledetekst = ledetekst
        self.velger = w.ToggleButtons(options=[(e, n) for e, n, _ in valg],
                                      style={"button_width": "170px"})
        self.innhold = w.VBox()
        self.velger.observe(lambda _: self._vis(), "value")
        self._vis()

    @property
    def panel(self):
        """Panelet som er valgt nå."""
        return self.paneler.get(self.velger.value)

    @property
    def resultat(self):
        """Resultatet fra panelet som er valgt nå."""
        return getattr(self.panel, "resultat", None)

    def _vis(self):
        nokkel = self.velger.value
        if nokkel not in self.paneler:
            self.paneler[nokkel] = self._valg[nokkel]()
        panel = self.paneler[nokkel]
        if isinstance(panel, Kostnadssammenligning):
            panel.synkroniser()
            panel.oppdater()
        elif isinstance(panel, SamletPanel) and panel.resultat is not None:
            panel.kjor()
        self.innhold.children = [panel.widget()]

    def _ipython_display_(self):
        display(w.VBox([w.HTML(f"<b>{self.ledetekst}</b>"), self.velger, self.innhold]))


class ProduksjonVelger(Velgerpanel):
    """Velger for produksjonsteknologier, med felles kostnadssammenligning."""

    def __init__(self, teknologier, screening, scenarionavn="energia_basis"):
        from energia import produksjon
        self.scen = scenario.last_scenario(scenarionavn)
        self.prod_basis = produksjon.fra_scenario(self.scen)
        valg = [(self.prod_basis[n]["kortnavn"], n, self._fabrikk(n)) for n in teknologier]
        valg.append(("Sammenlign kostnader", "_kostnader",
                     lambda: Kostnadssammenligning(self.parametre, teknologier, screening)))
        super().__init__(valg, "Velg teknologi:")

    def _fabrikk(self, navn):
        return lambda: TeknologiPanel(navn, self.prod_basis, self.scen)

    def parametre(self):
        """Produksjonsscenarioet med innstillingene fra alle teknologipanelene som er åpnet."""
        prod = copy.deepcopy(self.prod_basis)
        for navn, panel in self.paneler.items():
            if not isinstance(panel, TeknologiPanel):
                continue
            fra_panel = panel.parametre()
            prod[navn] = fra_panel[navn]
            if "brensel" in panel.p_basis:
                b = panel.p_basis["brensel"]
                prod["brensel"][b] = fra_panel["brensel"][b]
                prod["co2_pris_NOK_per_tonn"] = fra_panel["co2_pris_NOK_per_tonn"]
        return prod


# ===========================================================================
# Én funksjon per økt
# ===========================================================================


def okt1_forbruk():
    """Økt 1: forbruk i alle sektorer."""
    velger = None

    def samlet():
        return SamletPanel(lambda: {k: p for k, p in velger.paneler.items() if k != "samlet"})

    velger = Velgerpanel([
        ("Husholdninger", "husholdninger", HusholdningPanel),
        ("Tjenesteyting og turisme", "tjenesteyting", TjenesteytingPanel),
        ("Industri", "industri", IndustriPanel),
        ("Samlet forbruk", "samlet", samlet),
    ], "Velg sektor:")
    return velger


def okt2_varme_og_transport():
    """Økt 2: varmepumper, termisk kraft og transport."""
    return Velgerpanel([
        ("Varmepumper", "varmepumper", VarmepumpePanel),
        ("Termisk kraft", "termisk", TermiskPanel),
        ("Transport", "transport", TransportPanel),
    ], "Velg tema:")


def okt3_fornybar():
    """Økt 3: vannkraft, vindkraft og solkraft."""
    return ProduksjonVelger(
        ["vannkraft", "elvekraft", "vind_land", "havvind", "sol", "sol_tak"], screening=False)


def okt4a_kjernekraft_og_fossil():
    """Økt 4a: kjernekraft og fossil kraft, med kostnader."""
    return ProduksjonVelger(["kjernekraft", "kullkraft", "gasskraft", "gassturbin"], screening=True)


def okt4b_kraftsystem_og_marked():
    """Økt 4b: Energia som eget kraftsystem, og kraftmarkedet."""
    return Velgerpanel([
        ("Eget kraftsystem", "system", lambda: Plassholder(
            "Energia som eget kraftsystem",
            "<ul><li>Øya starter uten kraftverk – dere bygger opp fra egne valg</li>"
            "<li>Alt forbruk mot all produksjon, time for time, med batterier og vannmagasin</li>"
            "<li>Mål: aldri mangel på kraft. Antall timer med underskudd, største underskudd, "
            "overskudd som går tapt</li><li>Test mot alle ti værårene: tåler systemet det "
            "verste året?</li><li>Samlet årskostnad og CO₂-utslipp</li></ul>")),
        ("Kraftmarked", "marked", lambda: Plassholder(
            "Kraftmarked",
            "<ul><li>Merit order: kraftverkene sorteres etter marginalkostnad; det dyreste som "
            "trengs, setter prisen hver time</li><li>Vannverdi: vannet i magasinet er mer verdt "
            "jo lavere magasinet er</li><li>Batterier lader når prisen er lav</li>"
            "<li>Kraftpris time for time gjennom året, og inntekt per teknologi</li></ul>")),
    ], "Velg del:")
