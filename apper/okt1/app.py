"""Økt 1: Forbruk på Energia – nettapp (Shiny for Python).

Kjører lokalt med   shiny run apper/okt1/app.py
og i nettleseren (uten server) etter   python apper/bygg.py

Samme modell og plott som notebooken 1_forbruk.ipynb; bare knappene er nye.
Hver sektor er en Shiny-modul med samme oppbygning som notebookpanelene:
forutsetninger → «Kjør simulering» → nøkkeltall (med forrige kjøring) → plott → CSV.
"""

import base64
import copy
import io
import sys
from pathlib import Path

# Lokalt ligger energia/ to mapper opp; i den ferdigbygde appen ligger den ved siden av.
_her = Path(__file__).resolve().parent
if not (_her / "energia").exists():
    sys.path.insert(0, str(_her.parent.parent))

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd
from shiny import App, module, reactive, render, ui

from energia import eksport, klima, plott, scenario
from energia.sektorer import husholdninger, industri, tjenesteyting, transport
from energia.visning import endringer, metadata, tabell_html, tall

SCEN = scenario.last_scenario()
SOL_TAK = SCEN["produksjon"]["sol_tak"]
AAR = [str(a) for a in klima.tilgjengelige_aar()]
STANDARDAAR = "2018" if "2018" in AAR else AAR[0]


# ===========================================================================
# Felles byggeklosser
# ===========================================================================


def _skyv(id, tekst, min, max, verdi, step=1):
    return ui.input_slider(id, tekst, min=min, max=max, value=verdi, step=step, width="100%", sep=" ")


def _sumtekst(verdier):
    s = sum(verdier)
    if s == 100:
        return ui.span(f"Sum: {s:g} %", class_="text-muted small")
    return ui.span(f"Sum: {s:g} % – skaleres til 100 % når du kjører", style="color:#b54708",
                   class_="small")


class Sektor:
    """Det som skiller sektorene. Tilsvarer underklassene av Panel i paneler.py."""

    oppdater_ved_visning = False   # Samlet forbruk regnes ut på nytt hver gang fanen åpnes

    def kontroller(self):
        """Grupper i sidepanelet (uten værår): liste med (overskrift, [UI-elementer]).
        Overskrift None betyr at elementene vises direkte, ikke i en sammenleggbar gruppe."""
        raise NotImplementedError

    def summer(self):
        """{output-id: funksjon(input) -> liste med prosentverdier}"""
        return {}

    def tilbakestill(self, input):
        raise NotImplementedError

    def parametre(self, input):
        raise NotImplementedError

    def gyldig(self, input):
        return None

    def beregn(self, input, vaer):
        raise NotImplementedError

    def nokkeltall(self, res, aar):
        raise NotImplementedError

    def info(self, res, aar):
        return ""

    def plott(self, aar):
        """{fanenavn: funksjon(resultat, forrige) -> figur}"""
        raise NotImplementedError

    def endringer(self, input):
        return []

    def beskrivelse(self):
        raise NotImplementedError

    def filnavn(self, input):
        raise NotImplementedError


# ===========================================================================
# Husholdninger
# ===========================================================================

NAVN_OPPV_HUS = {
    "panelovn": "Panelovner (%)", "luft_luft_varmepumpe": "Luft-luft-varmepumpe (%)",
    "bergvarme": "Bergvarme (%)", "fjernvarme": "Fjernvarme (%)", "ved": "Ved (%)",
}


class Husholdninger(Sektor):
    basis = SCEN["husholdninger"]

    def kontroller(self):
        p = self.basis
        return [
            ("Klima og boliger", [
                ui.input_select("isolasjon", "Isolasjonsstandard",
                                {k: v["navn"] for k, v in p["isolasjonsstandarder"].items()},
                                selected=p["isolasjon"]),
                _skyv("innetemp", "Innetemperatur (°C)", 18, 24, p["innetemperatur_C"], 0.5),
            ]),
            ("Boligtyper", [
                *[_skyv(f"bolig_{k}", f"{k.capitalize()} (%)", 0, 100, round(100 * v["andel"]))
                  for k, v in p["boligtyper"].items()],
                ui.output_ui("sum_bolig"),
            ]),
            ("Oppvarming", [
                *[_skyv(f"oppv_{k}", NAVN_OPPV_HUS.get(k, k), 0, 100, round(100 * v))
                  for k, v in p["oppvarming"].items()],
                ui.output_ui("sum_oppv"),
            ]),
            ("Annet forbruk", [
                _skyv("liter", "Varmtvann (liter/person/døgn)", 20, 100,
                      p["varmtvann"]["liter_per_person_dogn"], 5),
                _skyv("el_spes", "Lys og apparater (kWh/bolig/år)", 2000, 8000,
                      p["el_spesifikt"]["kWh_per_bolig_aar"], 250),
            ]),
            ("Solceller på taket", [
                _skyv("sol", "Boliger med solceller (%)", 0, 100,
                      round(100 * p["solceller"]["andel_boliger"]), 5),
            ]),
        ]

    def summer(self):
        return {
            "sum_bolig": lambda i: [i[f"bolig_{k}"]() for k in self.basis["boligtyper"]],
            "sum_oppv": lambda i: [i[f"oppv_{k}"]() for k in self.basis["oppvarming"]],
        }

    def tilbakestill(self, input):
        p = self.basis
        ui.update_select("isolasjon", selected=p["isolasjon"])
        ui.update_slider("innetemp", value=p["innetemperatur_C"])
        for k, v in p["boligtyper"].items():
            ui.update_slider(f"bolig_{k}", value=round(100 * v["andel"]))
        for k, v in p["oppvarming"].items():
            ui.update_slider(f"oppv_{k}", value=round(100 * v))
        ui.update_slider("liter", value=p["varmtvann"]["liter_per_person_dogn"])
        ui.update_slider("el_spes", value=p["el_spesifikt"]["kWh_per_bolig_aar"])
        ui.update_slider("sol", value=round(100 * p["solceller"]["andel_boliger"]))

    def parametre(self, input):
        p = copy.deepcopy(self.basis)
        p["isolasjon"] = input.isolasjon()
        p["innetemperatur_C"] = input.innetemp()
        for k in p["boligtyper"]:
            p["boligtyper"][k]["andel"] = input[f"bolig_{k}"]() / 100
        p["oppvarming"] = {k: input[f"oppv_{k}"]() / 100 for k in p["oppvarming"]}
        p["varmtvann"]["liter_per_person_dogn"] = input.liter()
        p["el_spesifikt"]["kWh_per_bolig_aar"] = input.el_spes()
        p["solceller"]["andel_boliger"] = input.sol() / 100
        return p

    def gyldig(self, input):
        p = self.parametre(input)
        if sum(p["oppvarming"].values()) == 0 or sum(b["andel"] for b in p["boligtyper"].values()) == 0:
            return "Andelene kan ikke alle være 0 %."

    def beregn(self, input, vaer):
        return husholdninger.beregn(self.parametre(input), vaer, SOL_TAK)

    def nokkeltall(self, res, aar):
        return husholdninger.nokkeltall(res)

    def info(self, res, aar):
        a = res.attrs
        return (f"{tall(a['antall_boliger'])} boliger, {tall(a['areal_m2'] / 1e6)} millioner m² "
                f"oppvarmet areal, værår {aar}")

    def plott(self, aar):
        return {
            "Varighetskurve": lambda r, f: plott.varighetskurve(r, f),
            "Kaldeste uke": lambda r, f: plott.kaldeste_uke(r),
            "Sommeruke": lambda r, f: plott.sommeruke(r),
            "Per måned": lambda r, f: plott.maanedlig(r),
            "Mot temperatur": lambda r, f: plott.mot_temperatur(r),
            "Solceller": lambda r, f: plott.solceller_husholdning(r),
        }

    def endringer(self, input):
        return endringer(self.parametre(input), self.basis, "husholdninger")

    def beskrivelse(self):
        return "husholdninger"

    def filnavn(self, input):
        return f"husholdninger_{input.aar()}_{input.isolasjon()}"


# ===========================================================================
# Tjenesteyting og turisme
# ===========================================================================

NAVN_OPPV_TJ = {"fjernvarme": "Fjernvarme (%)", "varmepumpe": "Varmepumpe (%)",
                "direkte_elektrisk": "Direkte elektrisk (%)"}


class Tjenesteyting(Sektor):
    basis = SCEN["tjenesteyting"]

    def _bygg(self):
        return {k: b for k, b in self.basis["byggtyper"].items() if k != "hotell"}

    def kontroller(self):
        p = self.basis
        return [
            ("Bygg og turisme", [
                ui.input_select("standard", "Energistandard",
                                {k: v["navn"] for k, v in p["energistandarder"].items()},
                                selected=p["energistandard"]),
                _skyv("gjestedogn", "Gjestedøgn per år (millioner)", 0, 6,
                      p["turisme"]["gjestedogn_per_aar"] / 1e6, 0.1),
            ]),
            ("Areal per innbygger", [
                _skyv(f"areal_{k}", f"{b['navn']} (m²/innbygger)", 0, 15, b["m2_per_innbygger"], 0.5)
                for k, b in self._bygg().items()
            ]),
            ("Oppvarming", [
                *[_skyv(f"oppv_{k}", NAVN_OPPV_TJ[k], 0, 100, round(100 * v))
                  for k, v in p["oppvarming"].items()],
                ui.output_ui("sum_oppv"),
            ]),
            ("Solceller på flate tak", [
                _skyv("sol", "Bygg med solceller (%)", 0, 100,
                      round(100 * p["solceller"]["andel_bygg"]), 5),
            ]),
        ]

    def summer(self):
        return {"sum_oppv": lambda i: [i[f"oppv_{k}"]() for k in self.basis["oppvarming"]]}

    def tilbakestill(self, input):
        p = self.basis
        ui.update_select("standard", selected=p["energistandard"])
        for k, b in self._bygg().items():
            ui.update_slider(f"areal_{k}", value=b["m2_per_innbygger"])
        ui.update_slider("gjestedogn", value=p["turisme"]["gjestedogn_per_aar"] / 1e6)
        for k, v in p["oppvarming"].items():
            ui.update_slider(f"oppv_{k}", value=round(100 * v))
        ui.update_slider("sol", value=round(100 * p["solceller"]["andel_bygg"]))

    def parametre(self, input):
        p = copy.deepcopy(self.basis)
        p["energistandard"] = input.standard()
        p["turisme"]["gjestedogn_per_aar"] = input.gjestedogn() * 1e6
        for k in self._bygg():
            p["byggtyper"][k]["m2_per_innbygger"] = input[f"areal_{k}"]()
        p["oppvarming"] = {k: input[f"oppv_{k}"]() / 100 for k in p["oppvarming"]}
        p["solceller"]["andel_bygg"] = input.sol() / 100
        return p

    def gyldig(self, input):
        if sum(self.parametre(input)["oppvarming"].values()) == 0:
            return "Andelene for oppvarming kan ikke alle være 0 %."

    def beregn(self, input, vaer):
        return tjenesteyting.beregn(self.parametre(input), vaer, SOL_TAK)

    def nokkeltall(self, res, aar):
        return tjenesteyting.nokkeltall(res)

    def info(self, res, aar):
        return (f"{tall(sum(res.attrs['areal_m2'].values()) / 1e6)} millioner m² næringsbygg, "
                f"{tall(res.attrs['gjestedogn'] / 1e6)} millioner gjestedøgn, værår {aar}")

    def plott(self, aar):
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

    def endringer(self, input):
        return endringer(self.parametre(input), self.basis, "tjenesteyting")

    def beskrivelse(self):
        return "tjenesteyting og turisme"

    def filnavn(self, input):
        return f"tjenesteyting_{input.aar()}"


# ===========================================================================
# Industri
# ===========================================================================

_HUSHOLDNINGER_GWH = {}


def _husholdninger_basis_GWh(aar):
    """Strømforbruket i husholdningene (basisløsningen), til sammenligning."""
    if aar not in _HUSHOLDNINGER_GWH:
        r = husholdninger.beregn(SCEN["husholdninger"], klima.hent_vaeraar(aar))
        _HUSHOLDNINGER_GWH[aar] = r["el_totalt_MW"].sum() / 1000
    return _HUSHOLDNINGER_GWH[aar]


class Industri(Sektor):
    basis = SCEN["industri"]

    def kontroller(self):
        p = self.basis
        return [(None, [
            _skyv("it_last", "Datasenter: IT-last (MW)", 0, 1000, p["datasenter"]["it_last_MW"], 10),
            _skyv("ammoniakk", "Ammoniakk (1000 tonn/år)", 0, 1000,
                  round(p["ammoniakk"]["tonn_per_aar"] / 1000), 10),
            _skyv("aluminium", "Aluminium (1000 tonn/år)", 0, 600,
                  round(p["aluminium"]["tonn_per_aar"] / 1000), 10),
        ])]

    def tilbakestill(self, input):
        p = self.basis
        ui.update_slider("it_last", value=p["datasenter"]["it_last_MW"])
        ui.update_slider("ammoniakk", value=round(p["ammoniakk"]["tonn_per_aar"] / 1000))
        ui.update_slider("aluminium", value=round(p["aluminium"]["tonn_per_aar"] / 1000))

    def parametre(self, input):
        p = copy.deepcopy(self.basis)
        p["datasenter"]["it_last_MW"] = input.it_last()
        p["ammoniakk"]["tonn_per_aar"] = input.ammoniakk() * 1000
        p["aluminium"]["tonn_per_aar"] = input.aluminium() * 1000
        return p

    def beregn(self, input, vaer):
        return industri.beregn(self.parametre(input), vaer)

    def nokkeltall(self, res, aar):
        return industri.nokkeltall(res, _husholdninger_basis_GWh(aar))

    def info(self, res, aar):
        if res["el_totalt_MW"].sum() == 0:
            return "Ingen industri ennå. Legg til industri med skyveknappene og kjør simuleringen."
        return f"Værår {aar}"

    def plott(self, aar):
        S = plott.STABEL_INDUSTRI
        tom = "Ingen industri valgt ennå. Legg til industri med skyveknappene."

        def hvis_industri(lag):
            return lambda r, f: lag(r, f) if r["el_totalt_MW"].sum() > 0 else plott.tom_figur(tom)

        def sammenligning(r, f):
            verdier = {"Husholdninger (basis)": _husholdninger_basis_GWh(aar)}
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

    def endringer(self, input):
        return endringer(self.parametre(input), self.basis, "industri")

    def beskrivelse(self):
        return "industri"

    def filnavn(self, input):
        return f"industri_{input.aar()}"


# ===========================================================================
# Samlet forbruk
# ===========================================================================


class Samlet(Sektor):
    """Alle sektorene lagt sammen, med innstillingene fra de andre fanene."""

    oppdater_ved_visning = True

    def __init__(self):
        self.andre = {}     # nøkkel -> (Sektor, input fra den modulen); fylles inn av serveren

    def kontroller(self):
        return [(None, [ui.p(
            "Her legges sektorene sammen, med innstillingene du har valgt i de andre fanene. "
            "Transport (økt 2) er med som i basisløsningen: alle kjøretøy elektriske, lading når "
            "folk kommer hjem.", class_="small")])]

    def tilbakestill(self, input):
        pass

    def _param(self, nokkel):
        sek, inp = self.andre[nokkel]
        return sek.parametre(inp)

    def beregn(self, input, vaer):
        h = husholdninger.beregn(self._param("husholdninger"), vaer, SOL_TAK)
        tj = tjenesteyting.beregn(self._param("tjenesteyting"), vaer, SOL_TAK)
        ind = industri.beregn(self._param("industri"), vaer)
        tr = transport.beregn(SCEN["transport"], vaer)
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
        res.attrs["innbyggere"] = SCEN["husholdninger"]["innbyggere"]
        res.attrs["kilder"] = {
            k: "dine innstillinger" if sek.endringer(inp) else "basis"
            for k, (sek, inp) in self.andre.items()
        }
        return res

    def nokkeltall(self, res, aar):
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

    def info(self, res, aar):
        navn = {"husholdninger": "Husholdninger", "tjenesteyting": "Tjenesteyting",
                "industri": "Industri"}
        deler = [f"{navn[k]}: {v}" for k, v in res.attrs["kilder"].items()]
        return f"Værår {aar}. " + " · ".join(deler + ["Transport (økt 2): basis"])

    def plott(self, aar):
        S = plott.stabel_sektorer
        return {
            "Kaldeste uke": lambda r, f: plott.kaldeste_uke(r, S(r)),
            "Sommeruke": lambda r, f: plott.sommeruke(r, S(r)),
            "Per måned": lambda r, f: plott.maanedlig(r, S(r)),
            "Varighetskurve": lambda r, f: plott.varighetskurve(r, f),
            "Sektorer og topplast": lambda r, f: plott.topplast_bidrag(r),
        }

    def endringer(self, input):
        ut = []
        for sek, inp in self.andre.values():
            ut += sek.endringer(inp)
        return ut

    def beskrivelse(self):
        return "samlet forbruk (transport som i basis)"

    def filnavn(self, input):
        return f"samlet_forbruk_{input.aar()}"


# ===========================================================================
# Modul: ett panel (felles for alle sektorene)
# ===========================================================================


def _sidepanel_innhold(sek):
    """Grupper med kontroller: sammenleggbare (én åpen om gangen) eller rett i panelet."""
    ut, grupper, titler = [], [], []
    for tittel, elementer in sek.kontroller():
        if tittel is None:
            ut += elementer
        else:
            grupper.append(ui.accordion_panel(tittel, *elementer, value=tittel))
            titler.append(tittel)
    if grupper:
        ut.append(ui.accordion(*grupper, id="grupper", open=titler[0], multiple=False))
    return ut


@module.ui
def panel_ui(sek: Sektor):
    plottfaner = list(sek.plott(int(STANDARDAAR)))
    return ui.layout_sidebar(
        ui.sidebar(
            ui.input_select("aar", "Værår", AAR, selected=STANDARDAAR),
            *_sidepanel_innhold(sek),
            ui.output_ui("melding"),
            ui.input_action_button("kjor", "Kjør simulering", class_="btn-primary"),
            ui.input_action_button("tilbake", "Tilbakestill", class_="btn-outline-secondary btn-sm"),
            ui.div(
                ui.download_button("csv_excel", "CSV for Excel", class_="btn-outline-primary btn-sm"),
                ui.download_button("csv_standard", "CSV standard", class_="btn-outline-primary btn-sm"),
                class_="d-flex gap-2 mt-2",
            ),
            ui.output_ui("om_nedlasting"),
            width=320,
        ),
        ui.navset_underline(*[ui.nav_panel(navn, value=navn) for navn in plottfaner], id="fane"),
        ui.layout_columns(
            ui.output_ui("figur", class_="figur"),
            ui.div(ui.output_ui("tabell"), class_="nokkeltall"),
            col_widths={"sm": (12, 12), "xl": (7, 5)},
        ),
        ui.output_ui("vaerinfo"),
    )


@module.server
def panel_server(input, output, session, sek: Sektor, aktiv):
    resultat = reactive.value(None)
    forrige = reactive.value(None)
    feilmelding = reactive.value("")
    kjort_aar = reactive.value(int(STANDARDAAR))
    sist_klikk = {"n": 0}

    for oid, verdier in sek.summer().items():
        def lag(verdier=verdier):
            @render.ui
            def _sum():
                return _sumtekst(verdier(input))
            return _sum
        output(id=oid)(lag())

    @reactive.effect
    @reactive.event(input.tilbake)
    def _tilbakestill():
        ui.update_select("aar", selected=STANDARDAAR)
        sek.tilbakestill(input)

    @reactive.effect
    @reactive.event(input.kjor, aktiv, ignore_none=False)
    def _kjor():
        klikk = input.kjor()
        trykket = klikk != sist_klikk["n"]
        sist_klikk["n"] = klikk
        if not aktiv():
            return
        with reactive.isolate():
            if not (trykket or resultat() is None or sek.oppdater_ved_visning):
                return
            feil = sek.gyldig(input)
            if feil:
                feilmelding.set(feil)
                return
            feilmelding.set("")
            aar = int(input.aar())
            with ui.Progress() as fremdrift:
                fremdrift.set(message="Regner …")
                vaer = klima.hent_vaeraar(aar)
                ny = sek.beregn(input, vaer)
            ny.attrs["vaerrapport"] = vaer.attrs["rapport"]
            kjort_aar.set(aar)
            forrige.set(resultat())
            resultat.set(ny)

    @render.ui
    def melding():
        if feilmelding():
            return ui.p(ui.strong(feilmelding()), style="color:#b54708", class_="small mb-0")

    @render.ui
    def vaerinfo():
        res = resultat()
        if res is None:
            return None
        linjer = res.attrs["vaerrapport"].split("\n")
        return ui.tags.details(
            ui.tags.summary(f"Om værdataene for {kjort_aar()}", class_="text-muted",
                            style="cursor:pointer"),
            ui.tags.ul(*[ui.tags.li(l) for l in linjer]),
        )

    @render.ui
    def tabell():
        res = resultat()
        if res is None:
            return ui.p("Regner ut …", class_="text-muted")
        aar = kjort_aar()
        fo = sek.nokkeltall(forrige(), aar) if forrige() is not None else {}
        return ui.HTML(tabell_html(sek.nokkeltall(res, aar), fo, sek.info(res, aar)))

    @render.ui
    def figur():
        # Figuren lages som SVG i sin egen størrelse (som i notebookene) og skaleres av
        # nettleseren. SVG i stedet for PNG: da tegner nettleseren selv tekst og linjer.
        # (Safari mistet tekst og linjer når matplotlib tegnet PNG i nettleseren.)
        res = resultat()
        if res is None:
            return None
        fig = sek.plott(kjort_aar())[input.fane()](res, forrige())
        buffer = io.BytesIO()
        with plt.rc_context({"svg.fonttype": "none"}):   # tekst som tekst, ikke som kurver
            fig.savefig(buffer, format="svg")
        plt.close(fig)
        b64 = base64.b64encode(buffer.getvalue()).decode("ascii")
        return ui.img(src=f"data:image/svg+xml;base64,{b64}", alt=input.fane(),
                      style="width:100%;height:auto;max-width:900px")

    @render.ui
    def om_nedlasting():
        res = resultat()
        if res is None:
            return None
        return ui.p(f"Data for hver time i året ({len(res)} rader). Øverst i filen står "
                    "forutsetningene du har brukt (linjer som begynner med #).",
                    class_="text-muted small mt-1")

    def _csv(format):
        with reactive.isolate():
            meta = metadata(sek.beskrivelse(), kjort_aar(), sek.endringer(input))
            tekst = eksport.til_csv_tekst(resultat(), format, meta)
        return (eksport.BOM + tekst).encode("utf-8")

    @render.download_button(filename=lambda: f"{sek.filnavn(input)}.csv", media_type="text/csv")
    def csv_excel():
        yield _csv("excel")

    @render.download_button(filename=lambda: f"{sek.filnavn(input)}_standard.csv", media_type="text/csv")
    def csv_standard():
        yield _csv("standard")

    return input


# ===========================================================================
# Appen
# ===========================================================================

SEKTORER = {
    "husholdninger": ("Husholdninger", Husholdninger()),
    "tjenesteyting": ("Tjenesteyting og turisme", Tjenesteyting()),
    "industri": ("Industri", Industri()),
    "samlet": ("Samlet forbruk", Samlet()),
}

STIL = """
html { font-size: 14px; }
.bslib-sidebar-layout > .sidebar > .sidebar-content { gap: 0.6rem; padding-top: 1rem; }
.shiny-input-container { margin-bottom: 0.2rem; }
.shiny-input-container .control-label { margin-bottom: 0; font-size: 0.93rem; }
/* Kompakte skyveknapper: uten min/maks og rutenett, verdien står over håndtaket */
.irs--shiny .irs-min, .irs--shiny .irs-max, .irs--shiny .irs-grid { display: none !important; }
.irs--shiny { height: 46px; }
.irs--shiny .irs-line, .irs--shiny .irs-bar { top: 32px; }
.irs--shiny .irs-handle { top: 24px; }
.irs--shiny .irs-single { top: 4px; font-size: 0.8rem; }
.accordion-button { padding: 0.5rem 0.75rem; font-weight: 600; font-size: 0.95rem; }
.accordion-body { padding: 0.5rem 0.75rem; }
.nokkeltall table { min-width: 0 !important; width: 100%; font-size: 13px; }
.nokkeltall td, .nokkeltall th { padding: 2px 6px 2px 0; }
.nokkeltall p { font-size: 13px; }
/* Ikke ton ned plottet mens et nytt regnes ut */
.figur.recalculating { opacity: 1 !important; }
.nav-underline { margin-bottom: 0.5rem; }
"""

app_ui = ui.page_navbar(
    *[ui.nav_panel(navn, panel_ui(nokkel, sek), value=nokkel)
      for nokkel, (navn, sek) in SEKTORER.items()],
    id="sektor",
    title="Energia – økt 1: forbruk",
    header=ui.tags.style(STIL),
    footer=ui.tags.footer(
        ui.HTML(
            "Energia-simulatoren for FYS1030, Universitetet i Oslo. © 2026 Anja Røyne. "
            "Kode: <a href='https://opensource.org/license/mit'>MIT</a>, "
            "tekst: <a href='https://creativecommons.org/licenses/by/4.0/deed.no'>CC BY 4.0</a>. "
            "Værdata fra Meteorologisk institutt (MET Norway), "
            "<a href='https://creativecommons.org/licenses/by/4.0/deed.no'>CC BY 4.0</a>. "
            "<a href='https://github.com/aroyne/KraftsystemSimulator'>Kildekode</a>"
        ),
        class_="text-muted small border-top mt-4 pt-2 pb-3",
    ),
    fillable=False,
    lang="nb",
)


def server(input, output, session):
    def er_valgt(nokkel):
        @reactive.calc
        def aktiv():
            return input.sektor() == nokkel
        return aktiv

    inputs = {}
    for nokkel, (_, sek) in SEKTORER.items():
        inputs[nokkel] = panel_server(nokkel, sek, er_valgt(nokkel))
    SEKTORER["samlet"][1].andre = {
        k: (SEKTORER[k][1], inputs[k]) for k in ("husholdninger", "tjenesteyting", "industri")
    }


app = App(app_ui, server)
