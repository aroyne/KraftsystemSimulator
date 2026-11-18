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

import ipywidgets as w
import matplotlib.pyplot as plt
from IPython.display import display

from energia import eksport, klima, plott, scenario
from energia.produksjon import kostnader
from energia.sektorer import husholdninger

BRED = w.Layout(width="440px")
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
    return klasse(min=min, max=max, step=step, description=beskrivelse, style=STIL, layout=BRED,
                  continuous_update=False)


def _velg(beskrivelse, valg):
    return w.Dropdown(options=valg, description=beskrivelse, style=STIL, layout=BRED)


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

    def __init__(self, navn, prod, **kw):
        self.navn = navn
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


def pd_ts(tekst):
    import pandas as pd
    return pd.Timestamp(tekst)


class Kostnadssammenligning:
    """Sammenligner kostnadene for alle teknologiene, med innstillingene fra panelene."""

    def __init__(self, hent_prod):
        self.hent_prod = hent_prod
        self.knapp = w.Button(description="Oppdater sammenligning", icon="refresh",
                              button_style="primary", layout=w.Layout(width="240px", height="38px"))
        self.knapp.on_click(lambda _: self.oppdater())
        self.forklaring = w.HTML(
            "<p style='max-width:820px'>Her sammenlignes alle teknologiene med innstillingene du har "
            "valgt i de andre fanene (eller basisverdiene hvis du ikke har åpnet fanen). "
            "Værstyrt kraft regnes med produksjonen i et gjennomsnittlig værår; regulerbar kraft med "
            "antatt antall driftstimer.</p>")
        self.bilde1 = w.Image(format="png", layout=w.Layout(width="100%", max_width="900px"))
        self.bilde2 = w.Image(format="png", layout=w.Layout(width="100%", max_width="900px"))
        self.screening_tekst = w.HTML(
            "<p style='max-width:820px'><b>Screeningkurver</b> viser hva det koster å ha 1 kW "
            "kapasitet i et år, avhengig av hvor mange timer den brukes. Der linjene starter "
            "(0 timer) er de faste kostnadene; stigningen er marginalkostnaden. Kraftverk som "
            "skal gå hele tiden bør ha lav marginalkostnad; reservekraft som sjelden brukes bør "
            "være billig å bygge.</p>")

    def oppdater(self):
        from energia import produksjon
        prod = self.hent_prod()
        oversikt = {}
        aar = klima.tilgjengelige_aar()
        for navn in produksjon.MODUL:
            p = prod[navn]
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
        return w.VBox([self.forklaring, self.knapp, self.bilde1, self.screening_tekst, self.bilde2])


def _png(fig):
    buffer = io.BytesIO()
    fig.savefig(buffer, format="png", dpi=110)
    plt.close(fig)
    return buffer.getvalue()


class ProduksjonPanel:
    """Velg én teknologi om gangen, pluss en fane som sammenligner kostnadene."""

    VALG = [
        ("Vind på land", "vind_land"), ("Havvind", "havvind"), ("Solpark", "sol"),
        ("Sol på tak", "sol_tak"),
        ("Vannkraft", "vannkraft"), ("Elvekraft", "elvekraft"), ("Kjernekraft", "kjernekraft"),
        ("Kullkraft", "kullkraft"), ("Gasskraft", "gasskraft"), ("Gassturbin", "gassturbin"),
        ("Sammenlign kostnader", "_kostnader"),
    ]

    def __init__(self, scenarionavn="energia_basis"):
        from energia import produksjon
        self.prod_basis = produksjon.fra_scenario(scenario.last_scenario(scenarionavn))
        self.paneler = {}
        self.sammenligning = Kostnadssammenligning(self.parametre)
        self.velger = w.ToggleButtons(options=self.VALG, value="vind_land",
                                      style={"button_width": "150px"})
        self.innhold = w.VBox()
        self.velger.observe(lambda _: self._vis(), "value")
        self._vis()

    @property
    def panel(self):
        """Panelet for teknologien som er valgt nå."""
        return self.paneler.get(self.velger.value)

    @property
    def resultat(self):
        return self.panel.resultat if self.panel else None

    def parametre(self):
        """Produksjonsscenarioet med innstillingene fra alle panelene som er åpnet."""
        prod = copy.deepcopy(self.prod_basis)
        for navn, panel in self.paneler.items():
            fra_panel = panel.parametre()
            prod[navn] = fra_panel[navn]
            if "brensel" in panel.p_basis:
                b = panel.p_basis["brensel"]
                prod["brensel"][b] = fra_panel["brensel"][b]
                prod["co2_pris_NOK_per_tonn"] = fra_panel["co2_pris_NOK_per_tonn"]
        return prod

    def _vis(self):
        valg = self.velger.value
        if valg == "_kostnader":
            self.innhold.children = [self.sammenligning.widget()]
            self.sammenligning.oppdater()
            return
        if valg not in self.paneler:
            self.paneler[valg] = TeknologiPanel(valg, self.prod_basis)
        self.innhold.children = [self.paneler[valg].widget()]

    def _ipython_display_(self):
        display(w.VBox([w.HTML("<b>Velg teknologi:</b>"), self.velger, self.innhold]))


def produksjonspanel(scenarionavn="energia_basis"):
    """Lager og viser panelet for kraftproduksjon."""
    return ProduksjonPanel(scenarionavn)
