"""Energia som helhet: oversikten («Energia i dag»), kraftsystemet og kraftmarkedet.

  - Energia i dag: nøkkeltall og plott for hele energisystemet, fra siste kjøring av kraftsystemet
  - Eget kraftsystem: kraftverk og lagre; markedet styrer driften time for time
  - Fjernvarme og spillvarme (under Varme): fjernvarmeanleggene, som er en del av kraftsystemet
  - Kraftmarked: prisene fra siste kjøring, og merit order for én time

Forbruket kommer fra forbruksfanene (apper/forbruk.py). «Bruk i Energia» i Kraftverk-fanene
(apper/teknologi.py) kobles hit med koble_kraftverk().
"""

import asyncio
import copy

import pandas as pd
from shiny import module, reactive, render, ui

from energia import eksport, energiregnskap, klima, kraftsystem, plott, scenario
from energia.visning import endringer, metadata, tabell_html, tall
from felles import Sektor, forklaring_ui, skyv, svg_bilde
from teknologi import KONTROLLER

SCEN = scenario.last_scenario()
PROD = SCEN["produksjon"]

GRAA = "color:#52514e;font-size:0.92em"
SVAK = "color:#9a9893;font-size:0.92em"


# ===========================================================================
# Forbruket på Energia
# ===========================================================================

FORBRUKSSEKTORER = ("husholdninger", "tjenesteyting", "industri", "transport")


class ForbrukIEnergia:
    """Forbruket slik det er stilt inn i forbruksfanene."""

    def __init__(self):
        self.faner = {}   # sektor → (Sektor, input); fylles inn av serveren

    def parametre(self):
        return {k: sek.parametre(inp) for k, (sek, inp) in self.faner.items()}

    def endringer(self):
        ut = []
        for sek, inp in self.faner.values():
            ut += sek.endringer(inp)
        return ut

    def gyldig(self):
        for sek, inp in self.faner.values():
            feil = sek.gyldig(inp)
            if feil:
                return f"Forbruk: {feil}"
        return None


# ===========================================================================
# Eget kraftsystem
# ===========================================================================

BASISVALG = kraftsystem.standardvalg(SCEN)
INGEN = kraftsystem.ingen_kraftverk(SCEN)
# Ustyrt lading og nattlading velges under Forbruk → Transport; her kan markedet styre ladingen
LADING = {"transport": "Som valgt under Forbruk → Transport",
          **{k: kraftsystem.LADING[k] for k in sorted(kraftsystem.FLEKSIBEL_LADING)}}
BASIS_LADING = "transport"
# Beholdes når alle kraftverkene fjernes
PRISER = ("co2_pris", "gasspris", "kullpris", "vannverdi")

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
    "elvekraft_MW": ("Elvekraft (MW)", 0, 1000, 5),
    "vannkraft_MW": ("Turbineffekt (MW)", 0, 6000, 1),
    "nedborfelt_km2": ("Nedbørfelt (km²)", 100, 15000, 10),
    "magasin_mill_m3": ("Magasin (mill. m³)", 0, 6000, 1),
    "vannverdi": ("Vannverdi, normal fylling (NOK/kWh)", 0, 3, 0.05),
    "kjernekraft_antall": ("Antall reaktorer", 0, 8, 1),
    "kullkraft_MW": ("Kullkraft (MW)", 0, 3000, 10),
    "gasskraft_MW": ("Gasskraft (MW)", 0, 3000, 10),
    "gassturbin_MW": ("Gassturbin, reserve (MW)", 0, 3000, 10),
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
# Fjernvarmeanleggene velges under Varme → Fjernvarme og spillvarme
VARME = ("varmepumpe_fjv_MW", "elkjel_MW", "varmelager_MWh", "gasskjel_MW", *AVKRYSS)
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
    """Kraftverk, lagre og fjernvarmeanlegg på Energia. Markedet styrer driften time for time.

    Utgangspunktet er Energia i dag (basis_kraftverk i scenarioet). Forbruket kommer fra
    forbruksfanene, og «Bruk i Energia» i Kraftverk-fanene setter kraftverk inn her."""

    forklaring = ["kraftsystem", "kraftsystem_csv"]

    def __init__(self, forbruk):
        self.forbruk = forbruk
        self.fjernvarme_input = None   # fanen Varme → Fjernvarme og spillvarme; fylles inn av serveren

    def kontroller(self):
        return [
            (None, [ui.output_ui("forbruk_info"), ui.output_ui("teknologi_info"),
                    ui.input_action_button("tom", "Fjern alle kraftverk", class_="btn-outline-danger btn-sm")]),
            ("Elbiler og ammoniakk", [
                ui.input_select("lading", "Lading av elbiler", LADING, selected=BASIS_LADING),
                ui.panel_conditional("input.lading === 'v2g'", _skyv("andel_v2g"), _skyv("laveste_v2g")),
                ui.output_ui("nh3_info"),
                _skyv("ammoniakk_fleks"), _skyv("hydrogenlager_dogn"),
            ]),
            ("Batterier", [_skyv("batteri_MWh"), _skyv("batteri_MW")]),
            ("Værstyrt kraft", [_skyv("vind_land_MW"), _skyv("havvind_MW"), _skyv("sol_MW"),
                                _skyv("elvekraft_MW"), ui.output_ui("sol_info")]),
            ("Vannkraft med magasin", [_skyv("vannkraft_MW"), _skyv("nedborfelt_km2"), _skyv("magasin_mill_m3"),
                                       _skyv("vannverdi")]),
            ("Regulerbar varmekraft", [
                ui.input_select("kjernekraft_type", "Reaktortype", REAKTORER, selected=BASISVALG["kjernekraft_type"]),
                _skyv("kjernekraft_antall"), _skyv("kullkraft_MW"), _skyv("gasskraft_MW"), _skyv("gassturbin_MW"),
                _skyv("avfall_andel"), ui.output_ui("avfall_info"),
            ]),
            ("Priser", [_skyv("co2_pris"), _skyv("gasspris"), _skyv("kullpris")]),
            ("Fjernvarme", [ui.output_ui("fjv_valgt")]),
        ]

    def tilbakestill(self, input):
        ui.update_select("lading", selected=BASIS_LADING)
        ui.update_select("kjernekraft_type", selected=BASISVALG["kjernekraft_type"])
        for navn in SKYV:
            if navn not in VARME:
                v = BASISVALG[navn]
                ui.update_slider(navn, value=round(100 * v) if _prosent(navn) else v)
        ui.update_select("uke", selected="0")
        self.teknologi.set({})

    def valg(self, input):
        v = dict(BASISVALG)
        for navn in SKYV:
            if navn not in VARME:
                v[navn] = input[navn]() / 100 if _prosent(navn) else input[navn]()
        if self.fjernvarme_input is not None:
            v.update(fjernvarme_valg(self.fjernvarme_input))
        lading = input.lading()
        v.update(lading=None if lading == "transport" else lading, kjernekraft_type=input.kjernekraft_type(),
                 teknologi=copy.deepcopy(self.teknologi()))
        return v

    def parametre(self, input):
        return self.valg(input)

    def gyldig(self, input):
        return self.forbruk.gyldig()

    def beregn(self, input, vaer):
        fp = self.forbruk.parametre()
        valg = self.valg(input)
        res = kraftsystem.simuler(SCEN, fp, valg, vaer, kurver=True)
        res.attrs["forbruk"] = fp
        res.attrs["valg"] = valg
        return res

    def nokkeltall(self, res, aar):
        return kraftsystem.nokkeltall_system(res)

    def info(self, res, aar, med_test=True):
        timer = int((res["mangel_MW"] > 0.01).sum())
        if not res.attrs["oversikt"]:
            return ("Øya har ingen kraftverk ennå. Bygg kraftverk med skyveknappene, og trykk "
                    "<b>Kjør simulering</b>.")
        test = " Test også de andre værårene (knappen under)." if med_test else ""
        dom = (f"<b style='color:#1a7f37'>Ingen mangel på kraft i {aar}.</b>{test}" if timer == 0 else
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
            "Mangel og overskudd": lambda r, f: plott.mangel_og_overskudd(r),
            "Kostnader": lambda r, f: plott.systemkostnader(r.attrs["oversikt"], r["el_totalt_MW"].sum() / 1000),
        }

    def endringer(self, input):
        return endringer(self.valg(input), BASISVALG, "kraftsystem") + self.forbruk.endringer()

    def beskrivelse(self):
        return "eget kraftsystem"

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
        # Andre parametre fra Kraftverk-fanene («Bruk i Energia»): {teknologi: {parameter: verdi}}
        self.teknologi = reactive.value({})

        @render.ui
        def forbruk_info():
            tekst = ("Dette er kraftverkene, lagrene og fjernvarmeanleggene på Energia. Forbruket "
                     "(boliger, næringsbygg, industri og transport) velger du under <b>Forbruk</b>.")
            res = resultat()
            if res is not None and self.forbruk.parametre() != res.attrs["forbruk"]:
                tekst += ("<br><b style='color:#b54708'>Forbruket er endret siden siste kjøring – trykk "
                          "Kjør simulering.</b>")
            return ui.div(ui.HTML(tekst), style=GRAA)

        @render.ui
        def teknologi_info():
            linjer = teknologi_tekst(self.teknologi())
            if not linjer:
                return None
            return ui.div(ui.HTML("Fra Kraftverk-fanene:<br>" + "<br>".join(linjer)), style=GRAA)

        @reactive.effect
        @reactive.event(input.tom)
        def _fjern_alle():
            # Fjernvarmeanleggene nullstilles i koble_fjernvarme (de ligger i en annen fane)
            for navn in SKYV:
                if navn not in PRISER and navn not in VARME:
                    v = INGEN[navn]
                    ui.update_slider(navn, value=round(100 * v) if _prosent(navn) else v)
            self.teknologi.set({})

        @render.ui
        def nh3_info():
            a = self.forbruk.parametre()["industri"]["ammoniakk"]["tonn_per_aar"]
            if a > 0:
                return ui.HTML(f"<span style='{GRAA}'>{tall(a / 1000)} 000 tonn ammoniakk per år. En større "
                               "elektrolysør og et hydrogenlager lar fabrikken bruke mer strøm når den er billig.</span>")
            return ui.HTML(f"<span style='{SVAK}'>Ingen ammoniakkfabrikk ennå (velges under Forbruk → Industri). "
                           "Spakene under har ingen virkning.</span>")

        @render.ui
        def sol_info():
            res = resultat()
            if res is None:
                return None
            mwp = res.attrs["sol_tak_MWp"]
            if mwp > 0:
                return ui.HTML(f"<span style='{GRAA}'>Sol på tak: {tall(mwp)} MWp (fra Forbruk → Husholdninger)</span>")
            return ui.HTML(f"<span style='{SVAK}'>Sol på tak: ingen (velges under Forbruk → Husholdninger)</span>")

        @render.ui
        def avfall_info():
            tp = SCEN["termisk"]
            tonn = SCEN["husholdninger"]["innbyggere"] * tp["avfall"]["avfall_kg_per_person_aar"] / 1000
            a = input.avfall_andel() / 100
            return ui.HTML(f"<span style='{GRAA}'>{tall(a * tonn)} av {tall(tonn)} tonn restavfall brennes: "
                           f"{tall(a * kraftsystem.avfall_maks_MW(SCEN), 1)} MW strøm, pluss fjernvarme</span>")

        @render.ui
        def fjv_valgt():
            linjer = fjernvarme_tekst(self.valg(input)) if self.fjernvarme_input is not None else []
            return ui.div(ui.HTML("<br>".join(linjer + [
                "Fjernvarmeanleggene velger du under <b>Varme → Fjernvarme og spillvarme</b>."])), style=GRAA)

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
# Fjernvarme og spillvarme
# ===========================================================================
# Anleggene er en del av kraftsystemet (de bruker strøm og spillvarme, og markedet styrer dem time
# for time), men velges i en egen fane under Varme. Kraftsystem.valg() leser dem herfra.

def fjernvarme_valg(input):
    """Fjernvarmeanleggene slik de er valgt i fanen."""
    return {navn: input[navn]() for navn in VARME}


def fjernvarme_tekst(valg):
    """Kort oppsummering av fjernvarmeanleggene, til Eget kraftsystem."""
    navn = {"datasenter_varme": "spillvarme fra datasenteret", "kjernekraft_kraftvarme": "kjernekraft som kraftvarme",
            "kullkraft_kraftvarme": "kullkraft som kraftvarme", "gasskraft_kraftvarme": "gasskraft som kraftvarme"}
    deler = [navn[n] for n in AVKRYSS if valg[n]]
    for n, tekst, enhet in [("varmepumpe_fjv_MW", "sjøvannsvarmepumpe", "MW"), ("elkjel_MW", "elkjel", "MW"),
                            ("varmelager_MWh", "varmelager", "MWh"), ("gasskjel_MW", "gasskjel", "MW")]:
        if valg[n] > 0:
            deler.append(f"{tekst} {tall(valg[n])} {enhet}")
    if valg["avfall_andel"] > 0:
        deler.insert(0, "avfallsforbrenningen")
    return ["Fjernvarme: " + (", ".join(deler) if deler else "ingen anlegg") + "."]


PLOTT_FJERNVARME = {
    "Gjennom året": lambda r, f: plott.fjernvarme_system(r),
    "Per måned": lambda r, f: plott.fjernvarme_maaned(r),
    "Varighetskurve": lambda r, f: plott.varighetskurve(r, f, "fjernvarmebehov_MW",
                                                        "Varighetskurve for fjernvarmebehovet"),
    "Spillvarme": lambda r, f: plott.spillvarme_system(r),
}


def nokkeltall_fjernvarme(res):
    """Fjernvarmedelen av nøkkeltallene for kraftsystemet."""
    alle = kraftsystem.nokkeltall_system(res)
    t = {}
    med = False
    for k, v in alle.items():
        if k == "Fjernvarmebehov (GWh)":
            med = True
            t[k] = v
            t["  – boliger (GWh)"] = res["fjernvarme_husholdninger_MW"].sum() / 1000
            t["  – næringsbygg (GWh)"] = res["fjernvarme_tjenesteyting_MW"].sum() / 1000
            t["Høyeste fjernvarmebehov (MW)"] = res["fjernvarmebehov_MW"].max()
            t["Varmen leveres av"] = ""
            continue
        if k.startswith("CO₂"):
            break
        if med:
            t[k] = v
    t["Årskostnad, fjernvarmeanlegg (MNOK/år)"] = alle["Årskostnad, fjernvarmeanlegg (MNOK/år)"]
    return t


def status_ui(system, system_input):
    """Linjen ved «Oppdater Energia»: er resultatet fra det som er valgt nå?"""
    feil = system.forbruk.gyldig()
    if feil:
        return ui.span(ui.strong(feil), style="color:#b54708")
    r = system.tilstand["resultat"]()
    if r is None:
        return ui.span("Regner ut …", class_="text-muted")
    if system.forbruk.parametre() != r.attrs["forbruk"] or system.valg(system_input) != r.attrs["valg"]:
        return ui.span(ui.strong("Du har endret noe siden siste kjøring – trykk Oppdater Energia."),
                       style="color:#b54708")
    return ui.span(f"Værår {system.tilstand['kjort_aar']()} (velges under Kraftsystem → Eget kraftsystem).",
                   class_="text-muted")


class Fjernvarme(Sektor):
    """Fjernvarmeanleggene på Energia, og spillvarmen som kan brukes i dem."""

    forklaring = ["fjernvarme", "kraftsystem_csv"]

    def __init__(self, system: Kraftsystem):
        self.system = system
        self.system_input = None   # fylles inn av serveren

    def lag_ui(self, id):
        return fjernvarme_ui(id, self)

    def lag_server(self, id, aktiv):
        return fjernvarme_server(id, self, aktiv)

    def plott(self, aar):
        return PLOTT_FJERNVARME


@module.ui
def fjernvarme_ui(sek: Fjernvarme):
    return ui.layout_sidebar(
        ui.sidebar(
            ui.output_ui("behov"),
            ui.tags.h6("Spillvarme"),
            _avkryss("datasenter_varme"), _skyv("varmepumpe_fjv_MW"),
            _avkryss("kjernekraft_kraftvarme"), _avkryss("kullkraft_kraftvarme"), _avkryss("gasskraft_kraftvarme"),
            ui.output_ui("kraftvarme_info"),
            ui.tags.h6("Andre varmekilder og lager"),
            _skyv("elkjel_MW"), _skyv("varmelager_MWh"), _skyv("gasskjel_MW"),
            ui.input_action_button("tilbake", "Tilbakestill fjernvarmen", class_="btn-outline-secondary btn-sm"),
            width=340,
        ),
        ui.p(ui.HTML(
            "Fjernvarmen leverer varmt vann i rør til boliger og næringsbygg. Hvor mye som trengs, velger du "
            "under <b>Forbruk</b> (andelen med fjernvarme). Her velger du anleggene som lager varmen. "
            "Avfallsforbrenningen (under <b>Kraftsystem → Eget kraftsystem</b>) leverer alltid først; "
            "deretter brukes den kilden som gir billigst varme hver time, ut fra strømprisen."),
            style="max-width:900px"),
        ui.div(
            ui.input_action_button("oppdater", "Oppdater Energia", class_="btn-primary"),
            ui.output_ui("status"),
            class_="d-flex gap-3 align-items-center mb-3",
        ),
        ui.navset_underline(*[ui.nav_panel(navn, value=navn) for navn in PLOTT_FJERNVARME], id="fane"),
        ui.layout_columns(
            ui.output_ui("figur", class_="figur"),
            ui.div(ui.output_ui("tabell"), class_="nokkeltall"),
            col_widths={"sm": (12, 12), "xl": (7, 5)},
        ),
        forklaring_ui(sek),
    )


@module.server
def fjernvarme_server(input, output, session, sek: Fjernvarme, aktiv):
    system = sek.system

    def res():
        return system.tilstand["resultat"]()

    def kjor():
        system.utloser.set(system.utloser() + 1)

    @reactive.effect
    @reactive.event(aktiv)
    def _forste_gang():
        if aktiv():
            with reactive.isolate():
                if res() is None:
                    kjor()

    @reactive.effect
    @reactive.event(input.oppdater)
    def _oppdater():
        with reactive.isolate():
            kjor()

    @reactive.effect
    @reactive.event(input.tilbake)
    def _tilbake():
        for navn in VARME:
            if navn in AVKRYSS:
                ui.update_checkbox(navn, value=BASISVALG[navn])
            else:
                ui.update_slider(navn, value=BASISVALG[navn])

    @render.ui
    def status():
        return status_ui(system, sek.system_input)

    @render.ui
    def behov():
        r = res()
        if r is None:
            return None
        b = r["fjernvarmebehov_MW"]
        return ui.p(ui.HTML(f"Fjernvarmebehov (fra Forbruk): <b>{tall(b.sum() / 1000)} GWh</b> i året, "
                            f"høyst {tall(b.max())} MW."), style=GRAA)

    @render.ui
    def kraftvarme_info():
        r = res()
        if r is None:
            return None
        valgt = [n.split("_")[0] for n in AVKRYSS if n.endswith("_kraftvarme") and input[n]()]
        mangler = [PROD[n]["kortnavn"].lower() for n in valgt if f"prod_{n}_MW" not in r]
        if not mangler:
            return None
        return ui.p(ui.HTML(f"Energia har ingen {' eller '.join(mangler)} ennå, så den avkrysningen har ingen "
                            "virkning. Bygg kraftverket under <b>Kraftsystem → Eget kraftsystem</b>."), style=SVAK)

    @render.ui
    def tabell():
        r = res()
        if r is None:
            return None
        forrige = system.tilstand["forrige"]()
        fo = nokkeltall_fjernvarme(forrige) if forrige is not None else {}
        vm = int((r["varme_mangel_MW"] > 0.01).sum())
        info = (f"<b style='color:#b54708'>Fjernvarmen dekkes ikke i {vm} timer.</b>" if vm else
                "<b style='color:#1a7f37'>Fjernvarmen er dekket hele året.</b>")
        if r["fjernvarmebehov_MW"].sum() < 1:
            info = "Ingen fjernvarme i forbruket. Velg en andel fjernvarme under Forbruk."
        return ui.HTML(tabell_html(nokkeltall_fjernvarme(r), fo, info))

    @render.ui
    def figur():
        r = res()
        if r is None:
            return None
        return svg_bilde(PLOTT_FJERNVARME[input.fane()](r, system.tilstand["forrige"]()), input.fane())

    return input


def koble_fjernvarme(system: Kraftsystem, fjernvarme: Fjernvarme, inputs, fane="fjernvarme"):
    """Kraftsystemet leser fjernvarmeanleggene fra fanen, og «Fjern alle kraftverk» nullstiller dem."""
    system.fjernvarme_input = inputs[fane]
    fjernvarme.system_input = inputs["system"]

    @reactive.effect
    @reactive.event(inputs["system"]["tom"], ignore_init=True)
    def _fjern_alle():
        for navn in VARME:
            if navn in AVKRYSS:
                ui.update_checkbox(f"{fane}-{navn}", value=INGEN[navn])
            else:
                ui.update_slider(f"{fane}-{navn}", value=INGEN[navn])



# ===========================================================================
# Kraftmarked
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

    forklaring = ["kraftmarked", "kraftsystem_csv"]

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
        ui.p("Prisene kommer fra kraftsystemet du har bygget under ", ui.strong("Kraftsystem → Eget kraftsystem"),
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
            return ui.p("Kjør simuleringen under ", ui.strong("Eget kraftsystem"), " eller ", ui.strong("Energia i dag"),
                        " først.")
        forrige = sek.system.tilstand["forrige"]()
        fo = kraftsystem.nokkeltall_marked(forrige) if forrige is not None else {}
        info = f"Værår {r.attrs['aar']}."
        if not r.attrs["oversikt"]:
            info += (" <b style='color:#b54708'>Øya har ingen kraftverk ennå, så prisen er lik pristaket hele "
                     "året. Bygg kraftverk under «Eget kraftsystem».</b>")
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
            meta = metadata("kraftmarked", r.attrs["aar"], sek.system.endringer(sek.system_input))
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
# «Bruk i Energia»: fra Kraftverk-fanene til kraftsystemet
# ===========================================================================

# Parametrene i Kraftverk-fanen som har en skyveknapp i Eget kraftsystem
STORRELSE = {
    "vind_land": {"installert_MW": "vind_land_MW"},
    "havvind": {"installert_MW": "havvind_MW"},
    "sol": {"installert_MW": "sol_MW"},
    "vannkraft": {"installert_MW": "vannkraft_MW", "nedborfelt_km2": "nedborfelt_km2",
                  "magasin_mill_m3": "magasin_mill_m3"},
    "elvekraft": {"installert_MW": "elvekraft_MW"},
    "kjernekraft": {"antall_enheter": "kjernekraft_antall"},
    "kullkraft": {"installert_MW": "kullkraft_MW"},
    "gasskraft": {"installert_MW": "gasskraft_MW"},
    "gassturbin": {"installert_MW": "gassturbin_MW"},
}
# Andre parametre som følger med (kraftsystemet har ingen skyveknapper for dem).
# Elvekraft: nedbørfeltet hører sammen med turbineffekten (det skaleres med den i kraftsystemet).
ANDRE = {
    "vind_land": ["navhoyde_m", "vindfaktor", "merkevind_m_per_s"],
    "havvind": ["navhoyde_m", "vindfaktor", "merkevind_m_per_s"],
    "sol": ["helning_grader"],
    "vannkraft": ["fallhoyde_m"],
    "elvekraft": ["nedborfelt_km2", "installert_MW", "fallhoyde_m"],
    "kjernekraft": ["revisjon_dager"],   # bare hvis den er endret fra basis for reaktortypen
}
# Driftstimene for kull og gass følger ikke med: i kraftsystemet bestemmer markedet driften.


def _ledetekst(navn, param):
    for s in KONTROLLER.get(navn, []):
        if s[0] == param:
            return s[1]
    return param


def teknologi_tekst(teknologi):
    """Linjer som viser parametrene fra Kraftverk-fanene (de som ikke har egne skyveknapper)."""
    linjer = []
    for navn, param in teknologi.items():
        deler = [f"{_ledetekst(navn, k)}: {tall(v)}" for k, v in param.items()
                 if k not in STORRELSE.get(navn, {})]
        if deler:
            linjer.append(f"<b>{PROD[navn]['kortnavn']}</b>: " + ", ".join(deler))
    return linjer


def koble_kraftverk(system: Kraftsystem, kraftverk, inputs):
    """kraftverk: {teknologi: Teknologi-fanen}. Knappen «Bruk i Energia» i hver fane flytter
    kraftverket over i Eget kraftsystem."""
    for navn, sek in kraftverk.items():
        _koble_ett(system, navn, sek, inputs)


def _koble_ett(system, navn, sek, inputs):
    @reactive.effect
    @reactive.event(inputs[navn]["bruk"], ignore_init=True)
    def _bruk():
        with reactive.isolate():
            p = sek.parametre(inputs[navn])[navn]
            if navn == "sol_tak":
                andel = round(100 * p["andel_boliger_med_sol"])
                ui.update_slider("husholdninger-sol", value=andel)
                ui.notification_show(
                    f"Solceller på {andel} % av boligene er satt inn under Forbruk → Husholdninger. "
                    "(Takandel, retning og takvinkel følger ikke med.) Trykk «Oppdater Energia» under "
                    "Energia i dag for å se virkningen.", duration=10)
                return
            for param, id in STORRELSE[navn].items():
                ui.update_slider(f"system-{id}", value=p[param])
            if navn == "kjernekraft":
                ui.update_select("system-kjernekraft_type", selected=p["type"])
            tek = dict(system.teknologi())
            if navn in ANDRE:
                if navn == "kjernekraft":
                    # Bare hvis revisjonen er endret, så basisverdien ellers følger reaktortypen
                    d = p["typer"][p["type"]]["revisjon_dager"]
                    endret = d != PROD[navn]["typer"][p["type"]]["revisjon_dager"]
                    tek[navn] = {"revisjon_dager": d} if endret else {}
                else:
                    tek[navn] = {k: p[k] for k in ANDRE[navn]}
            system.teknologi.set(tek)
        storrelse = (f"{p['antall_enheter']} reaktorer" if navn == "kjernekraft"
                     else f"{tall(p['installert_MW'])} MW")
        ui.notification_show(
            f"{PROD[navn]['kortnavn']} ({storrelse}) er satt inn i Energia, under Kraftsystem → Eget "
            "kraftsystem. Trykk «Oppdater Energia» under Energia i dag for å se virkningen.", duration=10)


# ===========================================================================
# Energia i dag
# ===========================================================================

INTRO = (
    "<p>Slik ser energisystemet på Energia ut nå, time for time gjennom et helt år: forbruket du har "
    "valgt under <b>Forbruk</b>, kraftverkene og lagrene under <b>Kraftsystem → Eget kraftsystem</b> "
    "og fjernvarmeanleggene under <b>Varme → Fjernvarme og spillvarme</b>. Utgangspunktet er Energia i dag: mest vannkraft, pluss "
    "vind, litt sol, avfallsforbrenning og gasskraft i reserve.</p>"
)

def _energiflyt(r, fysisk):
    tittel = f"Energiflyt på Energia i {r.index[0].year} (GWh)"
    if fysisk:
        tittel += ": fysisk energi i vann, vind og sol"
    return plott.energiflyt(energiregnskap.strommer(r, fysisk), tittel)


PLOTT_OVERSIKT = {
    "Energiflyt": None,   # trenger avkrysningen for det fysiske bildet; se figur() under
    "Strøm per måned": lambda r: plott.kraftsystem_maaned(r),
    "Forbruk per måned": lambda r: plott.maanedlig(r, plott.stabel_sektorer(r) + [
        ("el_fjernvarme_MW", "Fjernvarme (varmepumper, elkjel)", plott.GRAA)]),
    "Kaldeste uke": lambda r: plott.kraftsystem_uke(
        r, plott._kaldeste_uke_start(r), f"Kaldeste uke ({plott._kaldeste_uke_start(r):%d.%m.}–)"),
}


def nokkeltall_oversikt(res):
    t = {"Strømforbruk (GWh/år)": res["el_totalt_MW"].sum() / 1000}
    for s in FORBRUKSSEKTORER:
        t[f"  – {plott.SEKTORNAVN[s].lower()} (GWh)"] = res[f"el_{s}_MW"].sum() / 1000
    if res["el_fjernvarme_MW"].sum() > 0:
        t["  – fjernvarme: varmepumper og elkjel (GWh)"] = res["el_fjernvarme_MW"].sum() / 1000
    d = SCEN["transport"]["drivstoff"]
    for k, v in kraftsystem.nokkeltall_system(res).items():
        if k == "CO₂-utslipp (tonn/år)":
            # Transporten (bensin og diesel) i tillegg til kraft og fjernvarme. Ved regnes som CO₂-nøytral.
            transport = res["fossilt_drivstoff_MW"].sum() / d["kWh_per_liter"] * d["co2_kg_per_liter"]
            t["CO₂-utslipp (tonn/år)"] = v + transport
            t["  – kraft og fjernvarme (tonn)"] = v
            t["  – transport: bensin og diesel (tonn)"] = transport
        elif k != "Strømforbruk (GWh/år)":
            t[k] = v
    return t


class Oversikt(Sektor):
    """Hele energisystemet: viser siste kjøring av kraftsystemet, og kan be om en ny."""

    forklaring = ["energiregnskap"]

    def __init__(self, system: Kraftsystem):
        self.system = system
        self.system_input = None   # fylles inn av serveren

    def lag_ui(self, id):
        return oversikt_ui(id, self)

    def lag_server(self, id, aktiv):
        return oversikt_server(id, self, aktiv)

    def plott(self, aar):
        return {}


@module.ui
def oversikt_ui(sek: Oversikt):
    return ui.div(
        ui.HTML(INTRO),
        ui.div(
            ui.input_action_button("oppdater", "Oppdater Energia", class_="btn-primary"),
            ui.output_ui("status"),
            class_="d-flex gap-3 align-items-center mb-3",
        ),
        ui.navset_underline(*[ui.nav_panel(navn, value=navn) for navn in PLOTT_OVERSIKT], id="fane"),
        # Plottet over tabellen, så Sankey-diagrammet får hele bredden
        ui.layout_columns(
            ui.div(
                ui.panel_conditional(
                    "input.fane === 'Energiflyt'",
                    ui.input_checkbox("fysisk", "Vis energien i vannet, vinden og solstrålingen (fysisk), ikke "
                                      "bare strømmen som produseres (som IEA og SSB)", value=False, width="100%")),
                ui.output_ui("figur", class_="figur"),
                ui.panel_conditional("input.fane === 'Energiflyt'", ui.output_ui("regnskap")),
            ),
            ui.div(ui.output_ui("tabell"), class_="nokkeltall", style="max-width:760px"),
            col_widths=(12, 12),
        ),
        forklaring_ui(sek),
        class_="p-3", style="max-width:1400px",
    )


@module.server
def oversikt_server(input, output, session, sek: Oversikt, aktiv):
    system = sek.system

    def res():
        return system.tilstand["resultat"]()

    def kjor():
        system.utloser.set(system.utloser() + 1)

    @reactive.effect
    @reactive.event(aktiv)
    def _forste_gang():
        if aktiv():
            with reactive.isolate():
                if res() is None:
                    kjor()

    @reactive.effect
    @reactive.event(input.oppdater)
    def _oppdater():
        with reactive.isolate():
            kjor()

    @render.ui
    def status():
        return status_ui(system, sek.system_input)

    @render.ui
    def tabell():
        r = res()
        if r is None:
            return None
        forrige = system.tilstand["forrige"]()
        fo = nokkeltall_oversikt(forrige) if forrige is not None else {}
        return ui.HTML(tabell_html(nokkeltall_oversikt(r), fo, system.info(r, system.tilstand["kjort_aar"](), med_test=False)))

    @render.ui
    def figur():
        r = res()
        if r is None:
            return None
        if input.fane() == "Energiflyt":
            return svg_bilde(_energiflyt(r, input.fysisk()), "Energiflyt", maks_bredde=1150)
        return svg_bilde(PLOTT_OVERSIKT[input.fane()](r), input.fane())

    @render.ui
    def regnskap():
        r = res()
        if r is None:
            return None
        o = energiregnskap.oppsummering(energiregnskap.strommer(r, input.fysisk()))
        slutt, tap = sum(o["sluttbruk"].values()), sum(o["tap"].values())
        tekst = (f"<b>1. lov:</b> inn {tall(o['inn'] + o['mangel'])} GWh = sluttbruk {tall(slutt)} GWh "
                 f"+ tap {tall(tap)} GWh. ")
        if o["inn"] > 0:
            tekst += f"Av primærenergien ender {tall(100 * slutt / o['inn'])} % som sluttbruk. "
        if o["mangel"] > 0.5:
            tekst += (f"<b style='color:#b54708'>{tall(o['mangel'])} GWh strøm eller fjernvarme manglet "
                      "(rosa).</b>")
        return ui.p(ui.HTML(tekst), style="max-width:900px", class_="small")

    return input
