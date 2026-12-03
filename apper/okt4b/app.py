"""Økt 4b: Energia som eget kraftsystem, og kraftmarkedet – nettapp (Shiny for Python).

Kjører lokalt med   shiny run apper/okt4b/app.py
og i nettleseren (uten server) etter   python apper/bygg.py

Samme modell og plott som notebooken 4b_kraftsystem_og_marked.ipynb; bare knappene er nye.
Tre faner, som i notebooken:
  1. Forbruk: valgene fra økt 1 og 2, uten plott, med et sammendrag
  2. Eget kraftsystem: kraftverk, lagre og fjernvarme; markedet styrer driften time for time
  3. Kraftmarked: prisene fra siste kjøring av kraftsystemet, og merit order for én time
Forbrukssektorene ligger i apper/forbruk.py, rammeverket i apper/felles.py.
"""

import asyncio
import copy
import sys
from pathlib import Path

# Lokalt ligger energia/ to mapper opp og de felles modulene én mappe opp;
# i den ferdigbygde appen ligger alt ved siden av app.py.
_her = Path(__file__).resolve().parent
if not (_her / "energia").exists():
    sys.path[:0] = [str(_her.parent.parent), str(_her.parent)]

import pandas as pd
from shiny import module, reactive, render, ui

from energia import eksport, klima, kraftsystem, plott, scenario
from energia.visning import endringer, metadata, tabell_html, tall
from felles import Sektor, forklaring_ui, lag_app, skyv, svg_bilde, vis_summer
from forbruk import Husholdninger, Industri, Tjenesteyting, Transport

NOTEBOOK = "4b_kraftsystem_og_marked.ipynb"
SCEN = scenario.last_scenario()
CSV = (NOTEBOOK, "Til diskusjon", "Kolonnene")

GRAA = "color:#52514e;font-size:0.92em"
SVAK = "color:#9a9893;font-size:0.92em"


# ===========================================================================
# 1. Forbruk
# ===========================================================================

SEKTORER_FORBRUK = {
    "husholdninger": ("Husholdninger: boliger, oppvarming, solceller på tak", Husholdninger()),
    "tjenesteyting": ("Tjenesteyting og turisme", Tjenesteyting()),
    "industri": ("Industri", Industri()),
    "transport": ("Transport", Transport(med_lading=False)),
}


@module.ui
def sektor_ui(sek: Sektor):
    """Kontrollene for én sektor, i kolonner (gruppene fra økt 1 og 2 som overskrifter)."""
    # CSS-kolonner (ikke rutenett): gruppene flyter etter hverandre uten at korte
    # grupper strekkes til samme høyde som den lengste.
    grupper = [ui.div(ui.tags.h6(tittel, class_="mt-1") if tittel else None, *elementer,
                      style="break-inside: avoid; padding-bottom: 0.5rem;")
               for tittel, elementer in sek.kontroller()]
    return ui.div(*grupper, style="columns: 280px; column-gap: 2rem;")


@module.server
def sektor_server(input, output, session, sek: Sektor, tilbake):
    vis_summer(sek, input, output)
    sek.server(input)

    @reactive.effect
    @reactive.event(tilbake, ignore_init=True)
    def _tilbakestill():
        sek.tilbakestill(input)

    return input


class Forbruk(Sektor):
    """Alle forbruksvalgene samlet, uten plott. Plottene finnes i økt 1 og 2."""

    def __init__(self):
        self.inputs = {}   # sektor → input; fylles inn av serveren

    def lag_ui(self, id):
        return forbruk_ui(id, self)

    def lag_server(self, id, aktiv):
        return forbruk_server(id, self, aktiv)

    def plott(self, aar):
        return {}

    def parametre(self):
        """Forbruksforutsetningene slik de er stilt inn: {sektor: parametre}."""
        return {k: sek.parametre(self.inputs[k]) for k, (_, sek) in SEKTORER_FORBRUK.items()}

    @staticmethod
    def basis():
        return {k: copy.deepcopy(SCEN[k]) for k in SEKTORER_FORBRUK}

    def endringer(self):
        ut = []
        for k, (_, sek) in SEKTORER_FORBRUK.items():
            ut += sek.endringer(self.inputs[k])
        return ut

    def gyldig(self):
        for k, (_, sek) in SEKTORER_FORBRUK.items():
            feil = sek.gyldig(self.inputs[k])
            if feil:
                return f"Forbruk: {feil}"
        return None

    @staticmethod
    def sammendrag(fp):
        fb = kraftsystem.forbruk(SCEN, fp, klima.hent_vaeraar(2018), fp["transport"]["personbiler"]["lading"])
        sektorer = {"husholdninger": "husholdninger", "tjenesteyting": "tjenesteyting og turisme",
                    "industri": "industri", "transport": "transport"}
        total = sum(fb[f"el_{k}_MW"] for k in sektorer)
        t = {"Strømforbruk (GWh/år)": total.sum() / 1000}
        for k, navn in sektorer.items():
            t[f"  – {navn} (GWh)"] = fb[f"el_{k}_MW"].sum() / 1000
        t.update({
            "Høyeste forbruk, topplast (MW)": total.max(),
            "Laveste forbruk (MW)": total.min(),
            "Fjernvarmebehov (GWh)": fb["fjernvarmebehov_MW"].sum() / 1000,
            "Fjernvarme, høyeste behov (MW)": fb["fjernvarmebehov_MW"].max(),
            "Solceller på tak (MWp)": fb.attrs["sol_tak_MWp"],
            "Solproduksjon på tak (GWh)": fb["sol_tak_MW"].sum() / 1000,
        })
        return t


@module.ui
def forbruk_ui(sek: Forbruk):
    deler = [ui.accordion_panel(tittel, sektor_ui(k, s), value=k) for k, (tittel, s) in SEKTORER_FORBRUK.items()]
    return ui.div(
        ui.HTML(
            "<p>Her velger du forbruket på Energia: de samme valgene som i økt 1 og 2, men uten plott. "
            "Åpne en sektor for å endre den. Trykk <b>Vis sammendrag</b> for å se hva valgene gir, og gå så "
            "til <b>2. Eget kraftsystem</b>.</p>"
            "<p class='text-muted small'>Plottene og forklaringen av hvordan forbruket regnes ut, finner du i "
            "<a href='../../okt1/' target='_top'>økt 1</a> og <a href='../../okt2/' target='_top'>økt 2</a>.</p>"),
        ui.accordion(*deler, id="sektorer", open="husholdninger", multiple=False),
        ui.div(
            ui.input_action_button("vis", "Vis sammendrag", class_="btn-primary"),
            ui.input_action_button("tilbake", "Tilbakestill alt", class_="btn-outline-secondary"),
            class_="d-flex gap-2 my-3",
        ),
        ui.output_ui("melding"),
        ui.tags.h5("Sammendrag"),
        ui.div(ui.output_ui("sammendrag"), class_="nokkeltall", style="max-width:640px"),
        class_="p-3", style="max-width:1200px",
    )


@module.server
def forbruk_server(input, output, session, sek: Forbruk, aktiv):
    sek.inputs = {k: sektor_server(k, s, input.tilbake) for k, (_, s) in SEKTORER_FORBRUK.items()}
    na, fo = reactive.value(None), reactive.value(None)
    feilmelding = reactive.value("")

    def vis(fp):
        t = Forbruk.sammendrag(fp)
        fo.set(na())
        na.set(t)

    @reactive.effect
    @reactive.event(aktiv)
    def _forste_gang():
        if aktiv() and na() is None:
            with reactive.isolate():
                vis(sek.parametre())

    @reactive.effect
    @reactive.event(input.vis)
    def _vis():
        feil = sek.gyldig()
        feilmelding.set(feil or "")
        if not feil:
            vis(sek.parametre())

    @reactive.effect
    @reactive.event(input.tilbake)
    def _tilbake():
        # Skyveknappene flyttes først etter denne runden, så sammendraget regnes med basis direkte
        feilmelding.set("")
        vis(Forbruk.basis())

    @render.ui
    def melding():
        if feilmelding():
            return ui.p(ui.strong(feilmelding()), style="color:#b54708")

    @render.ui
    def sammendrag():
        if na() is None:
            return ui.p("Regner ut …", class_="text-muted")
        return ui.HTML(tabell_html(
            na(), fo() or {}, "Værår 2018. Strømmen til fjernvarme (varmepumper, elkjel) og fleksibel lading "
            "kommer i tillegg; den bestemmes av kraftsystemet du bygger."))


# ===========================================================================
# 2. Eget kraftsystem
# ===========================================================================

BASISVALG = kraftsystem.standardvalg(SCEN)
BASIS_LADING = SCEN["transport"]["personbiler"]["lading"]

# Skyveknapper: (valg, tekst, min, maks, steg). Med «%» til slutt vises andelen i prosent.
SKYV = {
    "andel_v2g": ("Bileiere som er med i V2G (%)", 0, 100, 5, "%"),
    "laveste_v2g": ("V2G: tapper ned til (%)", 0, 100, 5, "%"),
    "ammoniakk_fleks": ("Elektrolysør (× snittbehovet)", 1, 3, 0.1),
    "hydrogenlager_dogn": ("Hydrogenlager (døgn)", 0, 14, 0.5),
    "batteri_MWh": ("Batterier: energi (MWh)", 0, 10000, 50),
    "batteri_MW": ("Batterier: effekt (MW)", 0, 2000, 10),
    "vind_land_MW": ("Vind på land (MW)", 0, 3000, 10),
    "havvind_MW": ("Havvind (MW)", 0, 3000, 10),
    "sol_MW": ("Solpark (MWp)", 0, 3000, 10),
    "elvekraft_MW": ("Elvekraft (MW)", 0, 500, 5),
    "vannkraft_MW": ("Turbineffekt (MW)", 0, 3000, 10),
    "nedborfelt_km2": ("Nedbørfelt (km²)", 100, 5000, 50),
    "magasin_andel": ("Magasin (andel av årstilsig)", 0, 1.5, 0.05),
    "vannverdi": ("Vannverdi, normal fylling (NOK/kWh)", 0, 3, 0.05),
    "kjernekraft_antall": ("Antall reaktorer", 0, 6, 1),
    "kullkraft_MW": ("Kullkraft (MW)", 0, 2000, 10),
    "gasskraft_MW": ("Gasskraft (MW)", 0, 2000, 10),
    "gassturbin_MW": ("Gassturbin, reserve (MW)", 0, 2000, 10),
    "avfall_andel": ("Avfall som brennes, kraftvarme (%)", 0, 100, 5, "%"),
    "co2_pris": ("CO₂-pris (NOK/tonn)", 0, 3000, 50),
    "gasspris": ("Gasspris (NOK/kWh brensel)", 0, 2, 0.01),
    "kullpris": ("Kullpris (NOK/kWh brensel)", 0, 1, 0.01),
    "varmepumpe_fjv_MW": ("Sjøvannsvarmepumpe (MW varme)", 0, 300, 5),
    "elkjel_MW": ("Elkjel (MW)", 0, 300, 5),
    "varmelager_MWh": ("Varmelager (MWh)", 0, 5000, 50),
    "gasskjel_MW": ("Gasskjel, spisslast (MW)", 0, 300, 5),
}
AVKRYSS = {
    "datasenter_varme": "Spillvarme fra datasenteret (med varmepumpe)",
    "kjernekraft_kraftvarme": "Kjernekraft som kraftvarme",
    "kullkraft_kraftvarme": "Kullkraft som kraftvarme",
    "gasskraft_kraftvarme": "Gasskraft som kraftvarme",
}
REAKTORER = {k: v["navn"] for k, v in SCEN["produksjon"]["kjernekraft"]["typer"].items()}


def _prosent(navn):
    return SKYV[navn][-1] == "%"


def _skyv(navn):
    tekst, mi, ma, st, *_ = SKYV[navn]
    v = BASISVALG[navn]
    return skyv(navn, tekst, mi, ma, round(100 * v) if _prosent(navn) else v, st)


def _avkryss(navn):
    return ui.input_checkbox(navn, AVKRYSS[navn], value=BASISVALG[navn])


class Kraftsystem(Sektor):
    """Studentene bygger kraftsystemet. Markedet styrer driften time for time."""

    forklaring = [(NOTEBOOK, "Eget kraftsystem"), CSV]

    def __init__(self, forbruk: Forbruk):
        self.forbruk = forbruk

    def kontroller(self):
        return [
            (None, [ui.output_ui("forbruk_info")]),
            ("Elbiler og ammoniakk", [
                ui.input_select("lading", "Lading av elbiler", kraftsystem.LADING, selected=BASIS_LADING),
                ui.panel_conditional("input.lading === 'v2g'", _skyv("andel_v2g"), _skyv("laveste_v2g")),
                ui.output_ui("nh3_info"),
                _skyv("ammoniakk_fleks"), _skyv("hydrogenlager_dogn"),
            ]),
            ("Batterier", [_skyv("batteri_MWh"), _skyv("batteri_MW")]),
            ("Værstyrt kraft", [_skyv("vind_land_MW"), _skyv("havvind_MW"), _skyv("sol_MW"),
                                _skyv("elvekraft_MW"), ui.output_ui("sol_info")]),
            ("Vannkraft med magasin", [_skyv("vannkraft_MW"), _skyv("nedborfelt_km2"), _skyv("magasin_andel"),
                                       _skyv("vannverdi")]),
            ("Regulerbar varmekraft", [
                ui.input_select("kjernekraft_type", "Reaktortype", REAKTORER, selected=BASISVALG["kjernekraft_type"]),
                _skyv("kjernekraft_antall"), _skyv("kullkraft_MW"), _skyv("gasskraft_MW"), _skyv("gassturbin_MW"),
                _skyv("avfall_andel"), ui.output_ui("avfall_info"),
            ]),
            ("Priser", [_skyv("co2_pris"), _skyv("gasspris"), _skyv("kullpris")]),
            ("Fjernvarme", [
                ui.output_ui("fjv_info"), _avkryss("datasenter_varme"), _skyv("varmepumpe_fjv_MW"),
                _avkryss("kjernekraft_kraftvarme"), _avkryss("kullkraft_kraftvarme"),
                _avkryss("gasskraft_kraftvarme"), _skyv("elkjel_MW"), _skyv("varmelager_MWh"), _skyv("gasskjel_MW"),
            ]),
        ]

    def tilbakestill(self, input):
        ui.update_select("lading", selected=BASIS_LADING)
        ui.update_select("kjernekraft_type", selected=BASISVALG["kjernekraft_type"])
        for navn in SKYV:
            v = BASISVALG[navn]
            ui.update_slider(navn, value=round(100 * v) if _prosent(navn) else v)
        for navn in AVKRYSS:
            ui.update_checkbox(navn, value=BASISVALG[navn])
        ui.update_select("uke", selected="0")

    def valg(self, input):
        v = dict(BASISVALG)
        for navn in SKYV:
            v[navn] = input[navn]() / 100 if _prosent(navn) else input[navn]()
        for navn in AVKRYSS:
            v[navn] = input[navn]()
        v.update(lading=input.lading(), kjernekraft_type=input.kjernekraft_type())
        return v

    def parametre(self, input):
        return self.valg(input)

    def gyldig(self, input):
        return self.forbruk.gyldig()

    def beregn(self, input, vaer):
        fp = self.forbruk.parametre()
        res = kraftsystem.simuler(SCEN, fp, self.valg(input), vaer, kurver=True)
        res.attrs["forbruk"] = fp
        return res

    def nokkeltall(self, res, aar):
        return kraftsystem.nokkeltall_system(res)

    def info(self, res, aar):
        timer = int((res["mangel_MW"] > 0.01).sum())
        if not res.attrs["oversikt"]:
            return ("Øya har ingen kraftverk ennå. Bygg kraftverk med skyveknappene, og trykk "
                    "<b>Kjør simulering</b>.")
        dom = (f"<b style='color:#1a7f37'>Ingen mangel på kraft i {aar}.</b> Test også de andre "
               "værårene (knappen under)." if timer == 0 else
               f"<b style='color:#b54708'>Mangel på kraft i {timer} timer i {aar}.</b>")
        vm = int((res["varme_mangel_MW"] > 0.01).sum())
        if res["fjernvarmebehov_MW"].sum() > 1:
            dom += (f" <b style='color:#b54708'>Fjernvarmen dekkes ikke i {vm} timer.</b>" if vm else
                    " Fjernvarmen er dekket hele året.")
        return f"{dom} Lading av elbiler: {kraftsystem.LADING[res.attrs['lading']].lower()}."

    def over_plott(self):
        uker = {"0": "Kaldeste uke", **{str(i): f"Uke {i}" for i in range(1, 53)}}
        return ui.panel_conditional("input.fane === 'En uke'",
                                    ui.input_select("uke", "Uke i plottet", uker, selected="0", width="200px"))

    def plott(self, aar):
        def uke(r, f):
            nr = int(self._input.uke())
            if nr == 0:
                start = plott._kaldeste_uke_start(r)
                tittel = f"Kaldeste uke ({start:%d.%m.}–)"
            else:
                start = pd.Timestamp(f"{r.index[0].year}-01-01") + pd.Timedelta(weeks=nr - 1)
                tittel = f"Uke {nr} ({start:%d.%m.}–)"
            return plott.kraftsystem_uke(r, start, tittel)

        return {
            "En uke": uke,
            "Per måned": lambda r, f: plott.kraftsystem_maaned(r),
            "Lager gjennom året": lambda r, f: plott.lagre_gjennom_aaret(r),
            "Fjernvarme": lambda r, f: plott.fjernvarme_system(r),
            "Spillvarme": lambda r, f: plott.spillvarme_system(r),
            "Mangel og overskudd": lambda r, f: plott.mangel_og_overskudd(r),
            "Kostnader": lambda r, f: plott.systemkostnader(r.attrs["oversikt"], r["el_totalt_MW"].sum() / 1000),
        }

    def endringer(self, input):
        basis = dict(BASISVALG, lading=BASIS_LADING)
        return endringer(self.valg(input), basis, "kraftsystem") + self.forbruk.endringer()

    def beskrivelse(self):
        return "eget kraftsystem (økt 4b)"

    def filnavn(self, input):
        return f"kraftsystem_{input.aar()}"

    def under_panel(self):
        return ui.div(
            ui.tags.h5("Tåler systemet alle værårene?", class_="mt-4"),
            ui.p("Kjører det samme kraftsystemet med været fra hvert av de ti årene. Et godt system har ingen "
                 "timer med mangel i noen av årene. (Tar litt tid.)"),
            ui.input_action_button("test", "Test alle ti værår", class_="btn-warning"),
            ui.output_ui("test_resultat", class_="mt-2"),
            style="max-width:1000px",
        )

    # --- Reaktiv logikk i panelet -------------------------------------------
    # render-funksjoner som defineres her, registreres automatisk i panelets navnerom
    def server(self, input):
        self._input = input
        resultat = self.tilstand["resultat"]
        test = reactive.value(None)

        @render.ui
        def forbruk_info():
            tekst = ("Forbruket (boliger, næringsbygg, industri og transport) velger du i fanen "
                     "<b>1. Forbruk</b>. Her velger du hvordan elbilene lades.")
            res = resultat()
            if res is not None and self.forbruk.parametre() != res.attrs["forbruk"]:
                tekst += ("<br><b style='color:#b54708'>Forbruket er endret siden siste kjøring – trykk "
                          "Kjør simulering.</b>")
            return ui.div(ui.HTML(tekst), style=GRAA)

        @render.ui
        def nh3_info():
            a = self.forbruk.parametre()["industri"]["ammoniakk"]["tonn_per_aar"]
            if a > 0:
                return ui.HTML(f"<span style='{GRAA}'>{tall(a / 1000)} 000 tonn ammoniakk per år. En større "
                               "elektrolysør og et hydrogenlager lar fabrikken bruke mer strøm når den er billig.</span>")
            return ui.HTML(f"<span style='{SVAK}'>Ingen ammoniakkfabrikk ennå (velges i fanen 1. Forbruk). "
                           "Spakene under har ingen virkning.</span>")

        @render.ui
        def sol_info():
            res = resultat()
            if res is None:
                return None
            mwp = res.attrs["sol_tak_MWp"]
            if mwp > 0:
                return ui.HTML(f"<span style='{GRAA}'>Sol på tak: {tall(mwp)} MWp (fra fanen 1. Forbruk)</span>")
            return ui.HTML(f"<span style='{SVAK}'>Sol på tak: ingen (velges i fanen 1. Forbruk)</span>")

        @render.ui
        def avfall_info():
            tp = SCEN["termisk"]
            tonn = SCEN["husholdninger"]["innbyggere"] * tp["avfall"]["avfall_kg_per_person_aar"] / 1000
            a = input.avfall_andel() / 100
            return ui.HTML(f"<span style='{GRAA}'>{tall(a * tonn)} av {tall(tonn)} tonn restavfall brennes: "
                           f"{tall(a * kraftsystem.avfall_maks_MW(SCEN), 1)} MW strøm, pluss fjernvarme</span>")

        @render.ui
        def fjv_info():
            res = resultat()
            if res is None:
                return None
            b = res["fjernvarmebehov_MW"]
            return ui.HTML(f"<span style='{GRAA}'>Fjernvarmebehov (fra fanen 1. Forbruk): {tall(b.sum() / 1000)} "
                           f"GWh i året, høyst {tall(b.max())} MW. Avfallet brukes først; deretter den kilden som "
                           "gir billigst varme hver time, ut fra strømprisen.</span>")

        @reactive.effect
        @reactive.event(input.test)
        async def _test():
            with reactive.isolate():
                feil = self.forbruk.gyldig()
                if feil:
                    test.set(feil)
                    return
                fp, valg = self.forbruk.parametre(), self.valg(input)
            alle = klima.tilgjengelige_aar()
            rader = []
            with ui.Progress(min=0, max=len(alle)) as fremdrift:
                for i, aar in enumerate(alle):
                    fremdrift.set(i, message=f"Regner værår {aar} …")
                    await asyncio.sleep(0)   # så meldingen kommer fram før neste år regnes
                    rader.append(kraftsystem.test_ett_aar(SCEN, fp, valg, aar))
            test.set(kraftsystem.tabell_alle_aar(rader))

        @render.ui
        def test_resultat():
            tabell = test()
            if tabell is None:
                return None
            if isinstance(tabell, str):
                return ui.p(ui.strong(tabell), style="color:#b54708")
            ok = int((tabell["timer_mangel"] == 0).sum())
            farge = "#1a7f37" if ok == len(tabell) else "#b54708"
            kol = {"timer_mangel": "Timer med mangel", "timer_varmemangel": "Timer uten nok fjernvarme",
                   "ikke_levert_GWh": "Ikke levert (GWh)", "storste_underskudd_MW": "Største underskudd (MW)",
                   "laveste_magasin": "Laveste magasin (%)", "snittpris": "Snittpris (NOK/kWh)",
                   "tapt_GWh": "Tapt overskudd (GWh)", "co2_tonn": "CO₂ (tonn)", "kostnad_MNOK": "Kostnad (MNOK)"}
            hode = "".join(f"<th style='text-align:right;padding:0 8px'>{v}</th>" for v in kol.values())
            rader = "".join(
                f"<tr><td>{aar}</td>" + "".join(
                    f"<td style='text-align:right;padding:0 8px'>{tall(r[k], 2 if k == 'snittpris' else None)}</td>"
                    for k in kol) + "</tr>" for aar, r in tabell.iterrows())
            return ui.div(
                ui.p(ui.strong(f"{ok} av {len(tabell)} værår uten mangel på kraft."), style=f"color:{farge}"),
                svg_bilde(plott.test_alle_aar(tabell), "Alle værårene"),
                ui.div(ui.HTML(f"<table class='testtabell'><tr><th>Værår</th>{hode}</tr>{rader}</table>"),
                       style="overflow-x:auto", class_="mt-2"),
            )


# ===========================================================================
# 3. Kraftmarked
# ===========================================================================

PLOTT_MARKED = {
    "Pris gjennom året": lambda r, f: plott.pris_gjennom_aaret(r),
    "Varighetskurve": lambda r, f: plott.pris_varighet(r, f),
    "Per måned": lambda r, f: plott.pris_maaned(r),
    "Hvem satte prisen?": lambda r, f: plott.prissettere(r),
    "Lønner det seg?": lambda r, f: plott.inntekt_og_kostnad(r.attrs["oversikt"]),
}
SNARVEIER = {
    "dyrest": ("Dyreste time", lambda r: r["pris_NOK_per_kWh"].idxmax()),
    "billigst": ("Billigste time", lambda r: r["pris_NOK_per_kWh"].idxmin()),
    "hoyest": ("Høyeste forbruk", lambda r: r["el_totalt_MW"].idxmax()),
    "lavest": ("Laveste forbruk", lambda r: r["el_totalt_MW"].idxmin()),
}


class Marked(Sektor):
    """Kraftprisene fra kraftsystemet som er bygget under «Eget kraftsystem»."""

    forklaring = [(NOTEBOOK, "Kraftmarked"), CSV]

    def __init__(self, system: Kraftsystem):
        self.system = system
        self.system_input = None   # fylles inn av serveren

    def lag_ui(self, id):
        return marked_ui(id, self)

    def lag_server(self, id, aktiv):
        return marked_server(id, self, aktiv)

    def plott(self, aar):
        return PLOTT_MARKED


@module.ui
def marked_ui(sek: Marked):
    return ui.layout_sidebar(
        ui.sidebar(
            ui.tags.h6("Merit order for én time"),
            ui.p("Velg en time og se tilbudene fra kraftverkene sortert etter pris (figuren under plottene).",
                 class_="small text-muted"),
            ui.div(*[ui.input_action_button(f"snarvei_{k}", navn, class_="btn-outline-secondary btn-sm")
                     for k, (navn, _) in SNARVEIER.items()], class_="d-flex flex-wrap gap-1"),
            skyv("dag", "Dag i året", 1, 365, 1),
            skyv("time", "Klokkeslett", 0, 23, 0),
            ui.tags.hr(),
            ui.div(
                ui.download_button("csv_excel", "CSV for Excel", class_="btn-outline-primary btn-sm"),
                ui.download_button("csv_standard", "CSV standard", class_="btn-outline-primary btn-sm"),
                class_="d-flex gap-2",
            ),
            ui.p("Priser, forbruk, vannverdi og produksjon per time. Øverst i filen står forutsetningene "
                 "(linjer som begynner med #).", class_="text-muted small mt-1"),
            width=320,
        ),
        ui.p("Prisene kommer fra kraftsystemet du har bygget under ", ui.strong("2. Eget kraftsystem"),
             ". Hver time sorteres tilbudene fra kraftverkene etter pris (merit order), og det dyreste "
             "kraftverket som trengs for å dekke forbruket, setter prisen. Endrer du kraftsystemet, kjør "
             "simuleringen der og kom tilbake hit.", style="max-width:900px"),
        ui.navset_underline(*[ui.nav_panel(navn, value=navn) for navn in PLOTT_MARKED], id="fane"),
        ui.layout_columns(
            ui.output_ui("figur", class_="figur"),
            ui.div(ui.output_ui("tabell"), class_="nokkeltall"),
            col_widths={"sm": (12, 12), "xl": (7, 5)},
        ),
        ui.tags.h5("Merit order for én time", class_="mt-3"),
        ui.p("Der den loddrette streken (forbruket) krysser trappen, finner du prisen. Velg timen i "
             "sidepanelet.", class_="text-muted", style="max-width:900px"),
        ui.output_ui("kurve", class_="figur"),
        forklaring_ui(sek),
    )


@module.server
def marked_server(input, output, session, sek: Marked, aktiv):
    def res():
        return sek.system.tilstand["resultat"]()

    def gaa_til(tid):
        ui.update_slider("dag", value=int(tid.dayofyear))
        ui.update_slider("time", value=int(tid.hour))

    @reactive.effect
    def _ny_kjoring():
        # Ved en ny kjøring vises den dyreste timen
        r = res()
        if r is not None:
            gaa_til(r["pris_NOK_per_kWh"].idxmax())

    for k, (_, finn) in SNARVEIER.items():
        def lag(k=k, finn=finn):
            @reactive.effect
            @reactive.event(input[f"snarvei_{k}"])
            def _gaa():
                r = res()
                if r is not None:
                    gaa_til(finn(r))
        lag()

    @render.ui
    def tabell():
        r = res()
        if r is None:
            return ui.p("Kjør simuleringen under ", ui.strong("2. Eget kraftsystem"), " først.")
        forrige = sek.system.tilstand["forrige"]()
        fo = kraftsystem.nokkeltall_marked(forrige) if forrige is not None else {}
        info = f"Værår {r.attrs['aar']}."
        if not r.attrs["oversikt"]:
            info += (" <b style='color:#b54708'>Øya har ingen kraftverk ennå, så prisen er lik pristaket hele "
                     "året. Bygg kraftverk under «2. Eget kraftsystem».</b>")
        return ui.HTML(tabell_html(kraftsystem.nokkeltall_marked(r), fo, info))

    @render.ui
    def figur():
        r = res()
        if r is None:
            return None
        return svg_bilde(PLOTT_MARKED[input.fane()](r, sek.system.tilstand["forrige"]()), input.fane())

    @render.ui
    def kurve():
        r = res()
        if r is None:
            return None
        i = min((input.dag() - 1) * 24 + input.time(), len(r) - 1)
        tid = r.index[i]
        forbruk = r["el_totalt_MW"].iloc[i] + r["lading_batteri_MW"].iloc[i]
        tittel = (f"Tilbudskurve {tid:%d.%m. kl. %H}–{tid.hour + 1:02d}: prisen satt av "
                  f"{r['prissetter'].iloc[i].lower()}")
        return svg_bilde(plott.tilbudskurve(r.attrs["kurver"][i], forbruk, r["pris_NOK_per_kWh"].iloc[i],
                                            tittel, r.attrs["pristak"]), "Tilbudskurve")

    def _csv(format):
        with reactive.isolate():
            r = res()
            kol = ["el_totalt_MW", "lading_batteri_MW", "pris_NOK_per_kWh", "prissetter"] + \
                [k for k in r.columns if k.startswith("prod_") or k == "vannverdi_NOK_per_kWh"]
            meta = metadata("kraftmarked (økt 4b)", r.attrs["aar"], sek.system.endringer(sek.system_input))
            tekst = eksport.til_csv_tekst(r[kol], format, meta)
        return (eksport.BOM + tekst).encode("utf-8")

    def filnavn():
        r = res()
        return f"kraftmarked_{r.attrs['aar'] if r is not None else ''}"

    @render.download_button(filename=lambda: f"{filnavn()}.csv", media_type="text/csv")
    def csv_excel():
        yield _csv("excel")

    @render.download_button(filename=lambda: f"{filnavn()}_standard.csv", media_type="text/csv")
    def csv_standard():
        yield _csv("standard")

    return input


# ===========================================================================
# Appen
# ===========================================================================

FORBRUK = Forbruk()
SYSTEM = Kraftsystem(FORBRUK)
MARKED = Marked(SYSTEM)

SEKTORER = {
    "forbruk": ("1. Forbruk", FORBRUK),
    "system": ("2. Eget kraftsystem", SYSTEM),
    "marked": ("3. Kraftmarked", MARKED),
}


def _koble(inputs):
    MARKED.system_input = inputs["system"]


app = lag_app("okt4b", "Energia – økt 4b: kraftsystem og kraftmarked", SEKTORER, _koble)
