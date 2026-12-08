"""Varme: oppvarming og varmtvann i bygningene, varmepumper og varmekraftverk.

  - Oppvarming og varmtvann: hvordan varmebehovet på Energia dekkes, med forbruket fra
    forbruksfanene (endrer ikke noe selv)
  - Varmepumper og Varmekraftverk: «laber» som viser fysikken (Carnot, COP, energiflyt,
    kraftvarme) for ett anlegg, og som ikke endrer Energia. Varmepumpefanen sammenligner
    oppvarmingsløsninger for boligene på Energia slik de er nå; fjernvarmebehovet i
    varmekraftverkfanen er basisløsningen.
Fjernvarme og spillvarme (en del av Energia) ligger i apper/system.py.
"""

import copy

import numpy as np
import pandas as pd
from shiny import reactive, ui

from energia import energiregnskap, plott, scenario, varmekraft, varmepumpe
from energia.sektorer import husholdninger, tjenesteyting
from energia.visning import endringer, tall
from felles import Sektor, skyv

SCEN = scenario.last_scenario()
SOL_TAK = SCEN["produksjon"]["sol_tak"]

# Fjernvarmebehovet i basisløsningen for et værår (regnes ut én gang per år)
_FJERNVARMEBEHOV = {}


def _fjernvarmebehov(aar, vaer):
    """Fjernvarmebehovet i husholdninger og tjenesteyting (basisløsningen)."""
    if aar not in _FJERNVARMEBEHOV:
        h = husholdninger.beregn(SCEN["husholdninger"], vaer, SOL_TAK)
        tj = tjenesteyting.beregn(SCEN["tjenesteyting"], vaer, SOL_TAK)
        _FJERNVARMEBEHOV[aar] = (h["fjernvarme_MW"] + tj["fjernvarme_MW"]).values
    return _FJERNVARMEBEHOV[aar]


# ===========================================================================
# Oppvarming og varmtvann
# ===========================================================================

STABEL_VARME_BRUK = [
    ("varmebehov_rom_MW", "Boliger: romoppvarming", plott.BLAA),
    ("varmebehov_varmtvann_MW", "Boliger: varmtvann", plott.TURKIS),
    ("tj_varme_oppvarming_MW", "Næringsbygg: oppvarming", plott.ORANSJE),
    ("tj_varme_varmtvann_MW", "Næringsbygg: varmtvann", plott.GUL),
]


class Oppvarming(Sektor):
    """Varmebehovet i boliger og næringsbygg, og hvordan det dekkes, med forbruket fra forbruksfanene."""

    forklaring = ["oppvarming", ("husholdninger", "Kolonnene")]
    oppdater_ved_visning = True
    plott_over_tabell = True

    def __init__(self):
        self.andre = {}   # «husholdninger»/«tjenesteyting» → (Sektor, input); fylles inn av serveren

    def kontroller(self):
        return [(None, [ui.p(ui.HTML(
            "Her ser du varmen i boligene og næringsbyggene på Energia. Oppvarmingen velger du under "
            "<b>Forbruk → Husholdninger</b> og <b>Forbruk → Tjenesteyting og turisme</b>; fanen regnes ut på nytt "
            "hver gang du åpner den."), class_="small")])]

    def tilbakestill(self, input):
        pass

    def _param(self, nokkel):
        sek, inp = self.andre[nokkel]
        return sek.parametre(inp)

    def beregn(self, input, vaer):
        h = husholdninger.beregn(self._param("husholdninger"), vaer, SOL_TAK, vp=SCEN["varmepumper"])
        tj = tjenesteyting.beregn(self._param("tjenesteyting"), vaer, SOL_TAK)
        kol = ["varmebehov_MW", "varme_oppvarming_MW", "varme_varmtvann_MW", "varme_direkte_el_MW",
               "varme_varmepumpe_MW", "el_varmepumpe_MW", "fjernvarme_MW", "el_oppvarming_MW", "el_varmtvann_MW"]
        res = pd.concat([h, tj[kol].add_prefix("tj_")], axis=1)
        # Varmen fra hver type løsning, til plottene
        res["varme_direkte_el_MW"] = res["rom_panelovn_MW"] + res["vv_bereder_MW"] + res["tj_varme_direkte_el_MW"]
        res["varme_varmepumper_MW"] = (res["rom_luft_luft_MW"] + res["rom_bergvarme_MW"] + res["vv_bergvarme_MW"]
                                       + res["vv_varmepumpebereder_MW"] + res["tj_varme_varmepumpe_MW"])
        res["varme_fjernvarme_MW"] = res["fjernvarme_MW"] + res["tj_fjernvarme_MW"]
        res["varme_ved_MW"] = res["rom_ved_MW"]
        res["el_varme_MW"] = (res["el_oppvarming_MW"] + res["el_varmtvann_MW"]
                              + res["tj_el_oppvarming_MW"] + res["tj_el_varmtvann_MW"])
        res.attrs.update(h.attrs)
        return res

    @staticmethod
    def _deler(res):
        h = res
        tj = res[[c for c in res.columns if c.startswith("tj_")]].rename(columns=lambda c: c[3:])
        return h, tj

    def nokkeltall(self, res, aar):
        G = lambda k: res[k].sum() / 1000
        L = energiregnskap.varmestrommer(*self._deler(res))
        omgivelse = sum(x for fra, _, x, _ in L if fra == "Omgivelsesvarme")
        tap = sum(x for _, til, x, _ in L if til == "Tap")
        el = G("el_varme_MW")
        el_varme = G("varme_direkte_el_MW") + G("varme_varmepumper_MW")
        behov = G("varmebehov_rom_MW") + G("varmebehov_varmtvann_MW") + G("tj_varmebehov_MW")
        return {
            "Varmebehov (GWh/år)": behov,
            "  – boliger: romoppvarming (GWh)": G("varmebehov_rom_MW"),
            "  – boliger: varmtvann (GWh)": G("varmebehov_varmtvann_MW"),
            "  – næringsbygg: oppvarming (GWh)": G("tj_varme_oppvarming_MW"),
            "  – næringsbygg: varmtvann (GWh)": G("tj_varme_varmtvann_MW"),
            "Varmen dekkes av": "",
            "  – direkte elektrisk: panelovner, beredere (GWh)": G("varme_direkte_el_MW"),
            "  – varmepumper (GWh)": G("varme_varmepumper_MW"),
            "  – fjernvarme (GWh)": G("varme_fjernvarme_MW"),
            "  – ved, varme i rommet (GWh)": G("varme_ved_MW"),
            "Strøm til oppvarming og varmtvann (GWh)": el,
            "Omgivelsesvarme fra varmepumpene (GWh)": omgivelse,
            "Effektfaktor for oppvarmingen med strøm": el_varme / el if el else float("nan"),
            "Høyeste strømforbruk til varme (MW)": res["el_varme_MW"].max(),
            "Energi i veden (GWh)": G("ved_MW"),
            "Tap: vedovner og beredere (GWh)": tap,
        }

    def info(self, res, aar):
        return f"Boliger og næringsbygg på Energia, værår {aar}. Forbruket er som valgt under Forbruk."

    def plott(self, aar):
        def flyt(r, f):
            return plott.energiflyt(energiregnskap.varmestrommer(*self._deler(r)),
                                    f"Varmeflyt i boliger og næringsbygg, {r.index[0].year} (GWh)",
                                    noder=energiregnskap.VARMENODER, X={0: 0.0, 1: 1.7, 2: 3.4},
                                    etikett_midt="hoyre")
        return {
            "Varmeflyt": flyt,
            "Per måned": lambda r, f: plott.varme_per_maaned(r),
            "Kaldeste uke": lambda r, f: plott.kaldeste_uke(r, plott.STABEL_VARME),
            "Varmebehov": lambda r, f: plott.maanedlig(r, STABEL_VARME_BRUK, "Varmebehovet per måned"),
            "Varmepumpenes COP": lambda r, f: plott.cop_i_energia(r),
        }

    def endringer(self, input):
        ut = []
        for sek, inp in self.andre.values():
            ut += sek.endringer(inp)
        return ut

    def beskrivelse(self):
        return "oppvarming og varmtvann"

    def filnavn(self, input):
        return f"oppvarming_{input.aar()}"


# ===========================================================================
# Varmepumper
# ===========================================================================


class Varmepumper(Sektor):
    """COP fra Carnot gjennom året, og hva varmepumper betyr for Energias strømforbruk."""

    forklaring = ["varmepumper", ("transport", "Kolonnene")]
    basis = SCEN["varmepumper"]
    husholdninger = None   # (Sektor, input) for Forbruk → Husholdninger; fylles inn av serveren
    STANDARD = "luft_luft"
    SCENARIER = {
        "Bare panelovner": {"panelovn": 1},
        "Energia nå": None,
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
        # Boligene på Energia slik de er valgt under Forbruk → Husholdninger
        if self.husholdninger is not None:
            sek, inp = self.husholdninger
            boliger = sek.parametre(inp)
        else:
            boliger = SCEN["husholdninger"]
        for navn, blanding in self.SCENARIER.items():
            p = copy.deepcopy(boliger)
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
# Varmekraftverk
# ===========================================================================


class Termisk(Sektor):
    """Carnot, energiflyt og kraftvarme for varmekraftverk."""

    forklaring = ["varmekraftverk", ("transport", "Kolonnene")]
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
