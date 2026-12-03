"""Økt 2: Varmepumper, termisk kraft og transport – nettapp (Shiny for Python).

Kjører lokalt med   shiny run apper/okt2/app.py
og i nettleseren (uten server) etter   python apper/bygg.py

Samme modell og plott som notebooken 2_varme_og_transport.ipynb; bare knappene er nye.
Rammeverket (panel, nøkkeltall, plott, CSV, «Slik regner modellen») ligger i apper/felles.py.
"""

import copy
import sys
from pathlib import Path

# Lokalt ligger energia/ to mapper opp og felles.py én mappe opp;
# i den ferdigbygde appen ligger begge ved siden av app.py.
_her = Path(__file__).resolve().parent
if not (_her / "energia").exists():
    sys.path[:0] = [str(_her.parent.parent), str(_her.parent)]

import numpy as np
import pandas as pd
from shiny import reactive, ui

from energia import klima, plott, scenario, varmekraft, varmepumpe
from energia.sektorer import husholdninger, tjenesteyting, transport
from energia.visning import endringer, tall
from felles import Sektor, lag_app, skyv

NOTEBOOK = "2_varme_og_transport.ipynb"
SCEN = scenario.last_scenario()
SOL_TAK = SCEN["produksjon"]["sol_tak"]

# Basisløsningen for et værår, til sammenligning (regnes ut én gang per år)
_HUSHOLDNINGER, _FJERNVARMEBEHOV = {}, {}


def _husholdninger_basis(aar):
    if aar not in _HUSHOLDNINGER:
        _HUSHOLDNINGER[aar] = husholdninger.beregn(SCEN["husholdninger"], klima.hent_vaeraar(aar))
    return _HUSHOLDNINGER[aar]


def _fjernvarmebehov(aar, vaer):
    """Fjernvarmebehovet i husholdninger og tjenesteyting (basisløsningen)."""
    if aar not in _FJERNVARMEBEHOV:
        h = husholdninger.beregn(SCEN["husholdninger"], vaer, SOL_TAK)
        tj = tjenesteyting.beregn(SCEN["tjenesteyting"], vaer, SOL_TAK)
        _FJERNVARMEBEHOV[aar] = (h["fjernvarme_MW"] + tj["fjernvarme_MW"]).values
    return _FJERNVARMEBEHOV[aar]


# ===========================================================================
# Varmepumper
# ===========================================================================


class Varmepumper(Sektor):
    """COP fra Carnot gjennom året, og hva varmepumper betyr for Energias strømforbruk."""

    forklaring = [(NOTEBOOK, "Varmepumper"), (NOTEBOOK, "Transport", "Kolonnene")]
    basis = SCEN["varmepumper"]
    STANDARD = "luft_luft"
    SCENARIER = {
        "Bare panelovner": {"panelovn": 1},
        "Basisløsningen": None,
        "Alle luft-luft": {"luft_luft_varmepumpe": 1},
        "Alle bergvarme": {"bergvarme": 1},
    }

    def kontroller(self):
        t = self.basis["typer"][self.STANDARD]
        return [(None, [
            ui.input_select("type", "Varmepumpe", {k: v["navn"] for k, v in self.basis["typer"].items()},
                            selected=self.STANDARD),
            skyv("tur", "Leverer varme ved (°C)", 25, 90, t["turtemperatur_C"], 5),
            skyv("andel", "Andel av Carnot (%)", 20, 70, round(100 * t["carnot_andel"])),
        ])]

    def server(self, input):
        @reactive.effect
        @reactive.event(input.type, ignore_init=True)
        def _type_standard():
            t = self.basis["typer"][input.type()]
            ui.update_slider("tur", value=t["turtemperatur_C"])
            ui.update_slider("andel", value=round(100 * t["carnot_andel"]))

    def tilbakestill(self, input):
        t = self.basis["typer"][self.STANDARD]
        ui.update_select("type", selected=self.STANDARD)
        ui.update_slider("tur", value=t["turtemperatur_C"])
        ui.update_slider("andel", value=round(100 * t["carnot_andel"]))

    def parametre(self, input):
        vp = copy.deepcopy(self.basis)
        vp["typer"][input.type()]["turtemperatur_C"] = input.tur()
        vp["typer"][input.type()]["carnot_andel"] = input.andel() / 100
        return vp

    def beregn(self, input, vaer):
        vp = self.parametre(input)
        type_ = input.type()
        T_kilde = varmepumpe.kildetemperatur(type_, vp, vaer)
        res = pd.DataFrame({
            "temperatur_C": vaer["temperatur_C"],
            "kildetemperatur_C": T_kilde,
            "cop_carnot": varmepumpe.carnot_cop(T_kilde, input.tur()),
            "cop": varmepumpe.cop(type_, vp, vaer),
        })
        scenarier = {}
        for navn, blanding in self.SCENARIER.items():
            p = copy.deepcopy(SCEN["husholdninger"])
            if blanding is not None:
                p["oppvarming"] = {k: blanding.get(k, 0) for k in p["oppvarming"]}
            scenarier[navn] = husholdninger.beregn(p, vaer, vp=vp)
        res.attrs.update(scenarier=scenarier, type=type_, tur=input.tur(), andel=input.andel() / 100)
        return res

    def nokkeltall(self, res, aar):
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

    def info(self, res, aar):
        return (f"{self.basis['typer'][res.attrs['type']]['navn']}, værår {aar}. "
                "Nederst i tabellen: husholdningene på Energia med ulike oppvarmingsløsninger.")

    def plott(self, aar):
        return {
            "COP gjennom året": lambda r, f: plott.cop_gjennom_aaret(r),
            "COP mot temperatur": lambda r, f: plott.cop_mot_temperatur(r, r.attrs["andel"], r.attrs["tur"]),
            "Energia: oppvarmingsløsninger": lambda r, f: plott.oppvarming_scenarier(r.attrs["scenarier"]),
        }

    def endringer(self, input):
        return [f"  varmepumpetype = {self.basis['typer'][input.type()]['navn']}"] + \
            endringer(self.parametre(input), self.basis, "varmepumper")

    def beskrivelse(self):
        return "varmepumper"

    def filnavn(self, input):
        return f"varmepumpe_{input.type()}_{input.aar()}"


# ===========================================================================
# Termisk kraft
# ===========================================================================


class Termisk(Sektor):
    """Carnot, energiflyt og kraftvarme for varmekraftverk."""

    forklaring = [(NOTEBOOK, "Termisk kraft"), (NOTEBOOK, "Transport", "Kolonnene")]
    basis = SCEN["termisk"]
    STANDARD = "kullkraft"
    DRIFT = {"kondens": "Kondenskraft (bare strøm)", "kraftvarme": "Kraftvarme (strøm og fjernvarme)"}

    def kontroller(self):
        p = self.basis
        return [
            ("Varmekraftverk", [
                ui.input_select("type", "Kraftverk", {k: v["navn"] for k, v in p["typer"].items()},
                                selected=self.STANDARD),
                ui.input_radio_buttons("drift", None, self.DRIFT, selected="kondens"),
                ui.panel_conditional(
                    "input.type !== 'avfall'",
                    skyv("installert", "Installert effekt, strøm (MW)", 10, 1000, p["installert_MW"], 10)),
                ui.panel_conditional(
                    "input.type === 'avfall'",
                    skyv("avfall_kg", "Restavfall (kg/person/år)", 100, 600,
                         p["avfall"]["avfall_kg_per_person_aar"], 10),
                    skyv("avfall_andel", "Andel av avfallet som brennes (%)", 0, 100, 100, 5)),
            ]),
            ("Temperaturer", [
                skyv("kondensator", "Kjølevann, kondens (°C)", 5, 45, p["kondensator_C"]),
                skyv("fjv_tur", "Fjernvarmevann ut (°C)", 60, 120, p["fjernvarme_tur_C"], 5),
            ]),
        ]

    def server(self, input):
        @reactive.effect
        @reactive.event(input.type, ignore_init=True)
        def _avfall_er_kraftvarme():
            # Avfallet må brennes uansett, så varmen bør brukes
            if input.type() == "avfall":
                ui.update_radio_buttons("drift", selected="kraftvarme")

    def tilbakestill(self, input):
        p = self.basis
        ui.update_select("type", selected=self.STANDARD)
        ui.update_radio_buttons("drift", selected="kondens")
        ui.update_slider("installert", value=p["installert_MW"])
        ui.update_slider("kondensator", value=p["kondensator_C"])
        ui.update_slider("fjv_tur", value=p["fjernvarme_tur_C"])
        ui.update_slider("avfall_kg", value=p["avfall"]["avfall_kg_per_person_aar"])
        ui.update_slider("avfall_andel", value=100)

    def _kraftvarme(self, input):
        return input.drift() == "kraftvarme"

    def parametre(self, input):
        tp = copy.deepcopy(self.basis)
        tp["kondensator_C"] = input.kondensator()
        tp["fjernvarme_tur_C"] = input.fjv_tur()
        tp["avfall"]["avfall_kg_per_person_aar"] = input.avfall_kg()
        if input.type() == "avfall":
            # Anlegget dimensjoneres for å brenne den valgte andelen av avfallet
            v = varmekraft.virkningsgrader(tp, "avfall", self._kraftvarme(input))
            alt = varmekraft.avfall_MW_brensel(tp, SCEN["husholdninger"]["innbyggere"]) * v["strom"]
            tp["installert_MW"] = input.avfall_andel() / 100 * alt
        else:
            tp["installert_MW"] = input.installert()
        return tp

    def beregn(self, input, vaer):
        res = varmekraft.beregn(self.parametre(input), vaer, input.type(), self._kraftvarme(input),
                                _fjernvarmebehov(int(input.aar()), vaer), SCEN["produksjon"]["brensel"],
                                innbyggere=SCEN["husholdninger"]["innbyggere"])
        res.attrs["avfall_andel"] = input.avfall_andel() / 100
        res.attrs["parametre"] = self.parametre(input)
        return res

    def nokkeltall(self, res, aar):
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

    def info(self, res, aar):
        if not res.attrs["kraftvarme"]:
            drift = "kondenskraft, full drift"
        elif self.basis["typer"][res.attrs["type"]].get("jevn_drift"):
            drift = "kraftvarme, jevn drift hele året"
        else:
            drift = "kraftvarme, styrt etter fjernvarmebehovet"
        tekst = f"{res.attrs['navn']}, {drift}, værår {aar}"
        if res.attrs["type"] == "avfall":
            pst = round(100 * res.attrs["avfall_andel"])
            tekst += (f". Anlegget brenner {pst} % av restavfallet ({tall(res.attrs['installert_MW'], 1)} MW strøm)"
                      + ("." if pst >= 100 else "; resten må deponeres eller sendes bort."))
        return tekst

    def plott(self, aar):
        return {
            "Energiflyt": lambda r, f: plott.sankey_varmekraft(
                r.attrs["virkningsgrader"], f"Energiflyt: {r.attrs['navn'].lower()}"),
            "Carnot og virkningsgrad": lambda r, f: plott.carnot_sammenligning(r.attrs["parametre"]),
            "Gjennom året": lambda r, f: plott.varmekraft_aaret(r),
            "Fjernvarme per måned": lambda r, f: plott.fjernvarme_dekning(r) if r.attrs["kraftvarme"]
            else plott.tom_figur("Velg kraftvarme for å levere fjernvarme."),
        }

    def endringer(self, input):
        linjer = [f"  kraftverk = {self.basis['typer'][input.type()]['navn']}",
                  f"  drift = {'kraftvarme' if self._kraftvarme(input) else 'kondenskraft'}"]
        if input.type() == "avfall":
            linjer.append(f"  andel av avfallet som brennes = {input.avfall_andel()} %")
        return linjer + endringer(self.parametre(input), self.basis, "termisk")

    def beskrivelse(self):
        return "termisk kraft"

    def filnavn(self, input):
        return f"varmekraft_{input.type()}_{'kraftvarme' if self._kraftvarme(input) else 'kondens'}_{input.aar()}"


# ===========================================================================
# Transport
# ===========================================================================


class Transport(Sektor):
    """Personbiler, busser og ferger. Basis: alt elektrisk."""

    forklaring = [(NOTEBOOK, "Transport")]
    basis = SCEN["transport"]

    def kontroller(self):
        p = self.basis
        b = p["personbiler"]
        return [
            ("Personbiler", [
                skyv("elbil", "Elbiler (%)", 0, 100, round(100 * b["elbil_andel"]), 5),
                ui.input_select("lading", "Når lades bilene?", transport.LADEVALG, selected=b["lading"]),
                skyv("biler", "Biler per innbygger", 0.1, 0.8, b["biler_per_innbygger"], 0.05),
                skyv("km", "Km per bil per år", 4000, 25000, b["km_per_bil_aar"], 500),
            ]),
            ("Kollektivtransport", [
                skyv("elbuss", "Elbusser (%)", 0, 100, round(100 * p["busser"]["elbuss_andel"]), 5),
                skyv("elferge", "Elferger (%)", 0, 100, round(100 * p["ferger"]["elferge_andel"]), 5),
            ]),
        ]

    def tilbakestill(self, input):
        p = self.basis
        b = p["personbiler"]
        ui.update_slider("elbil", value=round(100 * b["elbil_andel"]))
        ui.update_select("lading", selected=b["lading"])
        ui.update_slider("biler", value=b["biler_per_innbygger"])
        ui.update_slider("km", value=b["km_per_bil_aar"])
        ui.update_slider("elbuss", value=round(100 * p["busser"]["elbuss_andel"]))
        ui.update_slider("elferge", value=round(100 * p["ferger"]["elferge_andel"]))

    def parametre(self, input):
        p = copy.deepcopy(self.basis)
        p["personbiler"].update(elbil_andel=input.elbil() / 100, lading=input.lading(),
                                biler_per_innbygger=input.biler(), km_per_bil_aar=input.km())
        p["busser"]["elbuss_andel"] = input.elbuss() / 100
        p["ferger"]["elferge_andel"] = input.elferge() / 100
        return p

    def beregn(self, input, vaer):
        return transport.beregn(self.parametre(input), vaer)

    def nokkeltall(self, res, aar):
        return transport.nokkeltall(res, _husholdninger_basis(aar))

    def info(self, res, aar):
        return f"{tall(res.attrs['biler'])} personbiler, værår {aar}"

    def plott(self, aar):
        def kaldeste(r, f):
            h = _husholdninger_basis(aar)
            start = plott._kaldeste_uke_start(r)
            return plott.transport_og_husholdninger(
                r, h, start, f"Husholdninger og lading, kaldeste uke ({start:%d.%m.}–)")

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

    def endringer(self, input):
        return endringer(self.parametre(input), self.basis, "transport")

    def beskrivelse(self):
        return "transport"

    def filnavn(self, input):
        return f"transport_{input.aar()}"


# ===========================================================================
# Appen
# ===========================================================================

SEKTORER = {
    "varmepumper": ("Varmepumper", Varmepumper()),
    "termisk": ("Termisk kraft", Termisk()),
    "transport": ("Transport", Transport()),
}

app = lag_app("okt2", "Energia – økt 2: varme og transport", SEKTORER)
