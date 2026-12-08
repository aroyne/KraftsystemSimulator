"""Forbrukssektorene: husholdninger, tjenesteyting, industri, transport og samlet forbruk.

Valgene i disse fanene er forbruket på Energia: kraftsystemet og oversikten bruker dem.
"""

import copy

import pandas as pd
from shiny import ui

from energia import klima, plott, scenario
from energia.sektorer import husholdninger, industri, tjenesteyting, transport
from energia.visning import endringer, tall
from felles import Sektor, rest, skyv as _skyv

SCEN = scenario.last_scenario()
SOL_TAK = SCEN["produksjon"]["sol_tak"]


# ===========================================================================
# Husholdninger
# ===========================================================================

NAVN_OPPV_HUS = {
    "panelovn": "Panelovner (%)", "luft_luft_varmepumpe": "Luft-luft-varmepumpe (%)",
    "bergvarme": "Bergvarme (%)", "fjernvarme": "Fjernvarme (%)", "ved": "Ved (%)",
}


# Andelene som er «resten» (uten skyveknapp), så summen alltid er 100 %
REST_BOLIG = "leilighet"
REST_OPPV_HUS = "panelovn"


class Husholdninger(Sektor):
    forklaring = ["husholdninger"]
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
                  for k, v in p["boligtyper"].items() if k != REST_BOLIG],
                ui.output_ui("rest_bolig"),
            ]),
            ("Oppvarming", [
                *[_skyv(f"oppv_{k}", NAVN_OPPV_HUS.get(k, k), 0, 100, round(100 * v))
                  for k, v in p["oppvarming"].items() if k != REST_OPPV_HUS],
                ui.output_ui("rest_oppv"),
            ]),
            ("Varmtvann og annet forbruk", [
                _skyv("liter", "Varmtvann (liter/person/døgn)", 20, 100,
                      p["varmtvann"]["liter_per_person_dogn"], 5),
                _skyv("vpb", "Beredere med varmepumpe (% av el-beredere)", 0, 100,
                      round(100 * p["varmtvann"]["andel_varmepumpebereder"]), 5),
                _skyv("el_spes", "Lys og apparater (kWh/bolig/år)", 2000, 8000,
                      p["el_spesifikt"]["kWh_per_bolig_aar"], 250),
            ]),
            ("Solceller på taket", [
                _skyv("sol", "Boliger med solceller (%)", 0, 100,
                      round(100 * p["solceller"]["andel_boliger"]), 5),
            ]),
        ]

    def andeler(self):
        return {
            "rest_bolig": ([f"bolig_{k}" for k in self.basis["boligtyper"] if k != REST_BOLIG], "Leilighet"),
            "rest_oppv": ([f"oppv_{k}" for k in self.basis["oppvarming"] if k != REST_OPPV_HUS], "Panelovner"),
        }

    def tilbakestill(self, input):
        p = self.basis
        ui.update_select("isolasjon", selected=p["isolasjon"])
        ui.update_slider("innetemp", value=p["innetemperatur_C"])
        for k, v in p["boligtyper"].items():
            if k != REST_BOLIG:
                ui.update_slider(f"bolig_{k}", value=round(100 * v["andel"]))
        for k, v in p["oppvarming"].items():
            if k != REST_OPPV_HUS:
                ui.update_slider(f"oppv_{k}", value=round(100 * v))
        ui.update_slider("liter", value=p["varmtvann"]["liter_per_person_dogn"])
        ui.update_slider("vpb", value=round(100 * p["varmtvann"]["andel_varmepumpebereder"]))
        ui.update_slider("el_spes", value=p["el_spesifikt"]["kWh_per_bolig_aar"])
        ui.update_slider("sol", value=round(100 * p["solceller"]["andel_boliger"]))

    def parametre(self, input):
        p = copy.deepcopy(self.basis)
        p["isolasjon"] = input.isolasjon()
        p["innetemperatur_C"] = input.innetemp()
        ider = self.andeler()
        for k in p["boligtyper"]:
            p["boligtyper"][k]["andel"] = (rest(input, ider["rest_bolig"][0]) if k == REST_BOLIG
                                           else input[f"bolig_{k}"]()) / 100
        p["oppvarming"] = {k: (rest(input, ider["rest_oppv"][0]) if k == REST_OPPV_HUS else input[f"oppv_{k}"]()) / 100
                           for k in p["oppvarming"]}
        p["varmtvann"]["liter_per_person_dogn"] = input.liter()
        p["varmtvann"]["andel_varmepumpebereder"] = input.vpb() / 100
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
            "Per måned": lambda r, f: plott.maanedlig(r),
            "Kaldeste uke": lambda r, f: plott.kaldeste_uke(r),
            "Sommeruke": lambda r, f: plott.sommeruke(r),
            "Varighetskurve": lambda r, f: plott.varighetskurve(r, f),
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

REST_OPPV_TJ = "direkte_elektrisk"
NAVN_OPPV_TJ = {"fjernvarme": "Fjernvarme (%)", "varmepumpe": "Varmepumpe (%)",
                "direkte_elektrisk": "Direkte elektrisk (%)"}


class Tjenesteyting(Sektor):
    forklaring = ["tjenesteyting", "samlet_forbruk"]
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
                  for k, v in p["oppvarming"].items() if k != REST_OPPV_TJ],
                ui.output_ui("rest_oppv"),
            ]),
            ("Solceller på flate tak", [
                _skyv("sol", "Bygg med solceller (%)", 0, 100,
                      round(100 * p["solceller"]["andel_bygg"]), 5),
            ]),
        ]

    def andeler(self):
        return {"rest_oppv": ([f"oppv_{k}" for k in self.basis["oppvarming"] if k != REST_OPPV_TJ],
                              "Direkte elektrisk")}

    def tilbakestill(self, input):
        p = self.basis
        ui.update_select("standard", selected=p["energistandard"])
        for k, b in self._bygg().items():
            ui.update_slider(f"areal_{k}", value=b["m2_per_innbygger"])
        ui.update_slider("gjestedogn", value=p["turisme"]["gjestedogn_per_aar"] / 1e6)
        for k, v in p["oppvarming"].items():
            if k != REST_OPPV_TJ:
                ui.update_slider(f"oppv_{k}", value=round(100 * v))
        ui.update_slider("sol", value=round(100 * p["solceller"]["andel_bygg"]))

    def parametre(self, input):
        p = copy.deepcopy(self.basis)
        p["energistandard"] = input.standard()
        p["turisme"]["gjestedogn_per_aar"] = input.gjestedogn() * 1e6
        for k in self._bygg():
            p["byggtyper"][k]["m2_per_innbygger"] = input[f"areal_{k}"]()
        ider = self.andeler()["rest_oppv"][0]
        p["oppvarming"] = {k: (rest(input, ider) if k == REST_OPPV_TJ else input[f"oppv_{k}"]()) / 100
                           for k in p["oppvarming"]}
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
            "Per måned": lambda r, f: plott.maanedlig(r, S),
            "Kaldeste uke": lambda r, f: plott.kaldeste_uke(r, S),
            "Sommeruke": lambda r, f: plott.sommeruke(r, S),
            "Varighetskurve": lambda r, f: plott.varighetskurve(r, f),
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
    forklaring = ["industri", "samlet_forbruk"]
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
# Transport
# ===========================================================================

# Basisløsningen for et værår, til sammenligning (regnes ut én gang per år)
_HUSHOLDNINGER = {}


def _husholdninger_basis(aar):
    if aar not in _HUSHOLDNINGER:
        _HUSHOLDNINGER[aar] = husholdninger.beregn(SCEN["husholdninger"], klima.hent_vaeraar(aar))
    return _HUSHOLDNINGER[aar]




class Transport(Sektor):
    """Personbiler, busser og ferger. Basis: alt elektrisk."""

    forklaring = ["transport"]
    basis = SCEN["transport"]

    def __init__(self, med_lading=True):
        self.med_lading = med_lading   # False: ladingen velges et annet sted

    def kontroller(self):
        p = self.basis
        b = p["personbiler"]
        return [
            ("Personbiler", [
                _skyv("elbil", "Elbiler (%)", 0, 100, round(100 * b["elbil_andel"]), 5),
                *([ui.input_select("lading", "Når lades bilene?", transport.LADEVALG, selected=b["lading"])]
                  if self.med_lading else []),
                _skyv("biler", "Biler per innbygger", 0.1, 0.8, b["biler_per_innbygger"], 0.05),
                _skyv("km", "Km per bil per år", 4000, 25000, b["km_per_bil_aar"], 500),
            ]),
            ("Kollektivtransport", [
                _skyv("elbuss", "Elbusser (%)", 0, 100, round(100 * p["busser"]["elbuss_andel"]), 5),
                _skyv("elferge", "Elferger (%)", 0, 100, round(100 * p["ferger"]["elferge_andel"]), 5),
            ]),
            ("Tunge kjøretøy og maskiner", [
                _skyv(f"tunge_{k}", f"{t['navn']}: elektrisk (%)", 0, 100, round(100 * t["el_andel"]), 5)
                for k, t in p["tunge"]["typer"].items()
            ]),
        ]

    def tilbakestill(self, input):
        p = self.basis
        b = p["personbiler"]
        ui.update_slider("elbil", value=round(100 * b["elbil_andel"]))
        if self.med_lading:
            ui.update_select("lading", selected=b["lading"])
        ui.update_slider("biler", value=b["biler_per_innbygger"])
        ui.update_slider("km", value=b["km_per_bil_aar"])
        ui.update_slider("elbuss", value=round(100 * p["busser"]["elbuss_andel"]))
        ui.update_slider("elferge", value=round(100 * p["ferger"]["elferge_andel"]))
        for k, t in p["tunge"]["typer"].items():
            ui.update_slider(f"tunge_{k}", value=round(100 * t["el_andel"]))

    def parametre(self, input):
        p = copy.deepcopy(self.basis)
        p["personbiler"].update(elbil_andel=input.elbil() / 100,
                                lading=input.lading() if self.med_lading else p["personbiler"]["lading"],
                                biler_per_innbygger=input.biler(), km_per_bil_aar=input.km())
        p["busser"]["elbuss_andel"] = input.elbuss() / 100
        p["ferger"]["elferge_andel"] = input.elferge() / 100
        for k, t in p["tunge"]["typer"].items():
            t["el_andel"] = input[f"tunge_{k}"]() / 100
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
# Samlet forbruk
# ===========================================================================

SEKTORER = ("husholdninger", "tjenesteyting", "industri", "transport")


class Samlet(Sektor):
    """Alle sektorene lagt sammen, med innstillingene fra de andre forbruksfanene."""

    forklaring = ["samlet_forbruk"]
    oppdater_ved_visning = True

    def __init__(self):
        self.andre = {}     # nøkkel -> (Sektor, input fra den fanen); fylles inn av serveren

    def kontroller(self):
        return [(None, [ui.p(
            "Her legges sektorene sammen, med innstillingene du har valgt i de andre forbruksfanene "
            "(husholdninger, tjenesteyting og turisme, industri og transport).", class_="small")])]

    def tilbakestill(self, input):
        pass

    def _param(self, nokkel):
        sek, inp = self.andre[nokkel]
        return sek.parametre(inp)

    def beregn(self, input, vaer):
        h = husholdninger.beregn(self._param("husholdninger"), vaer, SOL_TAK)
        tj = tjenesteyting.beregn(self._param("tjenesteyting"), vaer, SOL_TAK)
        ind = industri.beregn(self._param("industri"), vaer)
        tr = transport.beregn(self._param("transport"), vaer)
        res = pd.DataFrame({
            "temperatur_C": vaer["temperatur_C"],
            "el_husholdninger_MW": h["el_totalt_MW"],
            "el_tjenesteyting_MW": tj["el_totalt_MW"],
            "el_industri_MW": ind["el_totalt_MW"],
            "el_transport_MW": tr["el_totalt_MW"],
        })
        res["el_totalt_MW"] = res[[f"el_{s}_MW" for s in SEKTORER]].sum(axis=1)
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
                "industri": "Industri", "transport": "Transport"}
        deler = [f"{navn[k]}: {v}" for k, v in res.attrs["kilder"].items()]
        return f"Værår {aar}. " + " · ".join(deler)

    def plott(self, aar):
        S = plott.stabel_sektorer
        return {
            "Per måned": lambda r, f: plott.maanedlig(r, S(r)),
            "Kaldeste uke": lambda r, f: plott.kaldeste_uke(r, S(r)),
            "Sommeruke": lambda r, f: plott.sommeruke(r, S(r)),
            "Varighetskurve": lambda r, f: plott.varighetskurve(r, f),
            "Sektorer og topplast": lambda r, f: plott.topplast_bidrag(r),
        }

    def endringer(self, input):
        ut = []
        for sek, inp in self.andre.values():
            ut += sek.endringer(inp)
        return ut

    def beskrivelse(self):
        return "samlet forbruk"

    def filnavn(self, input):
        return f"samlet_forbruk_{input.aar()}"
