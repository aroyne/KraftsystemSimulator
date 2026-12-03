"""Økt 1: Forbruk på Energia – nettapp (Shiny for Python).

Kjører lokalt med   shiny run apper/okt1/app.py
og i nettleseren (uten server) etter   python apper/bygg.py

Samme modell og plott som notebooken 1_forbruk.ipynb; bare knappene er nye.
Rammeverket (panel, nøkkeltall, plott, CSV, «Slik regner modellen») ligger i apper/felles.py.
"""

import sys
from pathlib import Path

# Lokalt ligger energia/ to mapper opp og felles.py én mappe opp;
# i den ferdigbygde appen ligger begge ved siden av app.py.
_her = Path(__file__).resolve().parent
if not (_her / "energia").exists():
    sys.path[:0] = [str(_her.parent.parent), str(_her.parent)]

import pandas as pd
from shiny import ui

from energia import plott, scenario
from energia.sektorer import husholdninger, industri, tjenesteyting, transport
from felles import Sektor, lag_app
from forbruk import Husholdninger, Industri, Tjenesteyting

NOTEBOOK = "1_forbruk.ipynb"
SCEN = scenario.last_scenario()
SOL_TAK = SCEN["produksjon"]["sol_tak"]

# ===========================================================================
# Samlet forbruk
# ===========================================================================


class Samlet(Sektor):
    forklaring = [(NOTEBOOK, "Samlet forbruk")]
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
# Appen
# ===========================================================================

SEKTORER = {
    "husholdninger": ("Husholdninger", Husholdninger()),
    "tjenesteyting": ("Tjenesteyting og turisme", Tjenesteyting()),
    "industri": ("Industri", Industri()),
    "samlet": ("Samlet forbruk", Samlet()),
}


def _koble(inputs):
    SEKTORER["samlet"][1].andre = {
        k: (SEKTORER[k][1], inputs[k]) for k in ("husholdninger", "tjenesteyting", "industri")
    }


app = lag_app("okt1", "Energia – økt 1: forbruk", SEKTORER, _koble)
