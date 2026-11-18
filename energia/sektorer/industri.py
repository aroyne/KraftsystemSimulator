"""
Kraftkrevende industri: datasenter, grønn ammoniakk og aluminium.

Alle tre har nesten jevnt forbruk døgnet rundt, hele året. Basisløsningen
har ingen industri; studentene velger selv hva som skal etableres.

Datasenter. Serverne (IT-lasten) bruker strøm, og nesten all strømmen blir til
varme som må kjøles bort. PUE (Power Usage Effectiveness) = totalt strømforbruk
/ IT-forbruk. I et kjølig klima er PUE ca. 1,1; når det er varmt ute, trengs
mer kjøling. Spillvarmen (ca. 30–40 °C) kan brukes i fjernvarmenettet med en
varmepumpe.

Grønn ammoniakk (NH₃). Hydrogen lages ved elektrolyse av vann (2 H₂O → 2 H₂ + O₂),
ca. 52 kWh per kg hydrogen. Nitrogen hentes fra lufta, og ammoniakk lages i
Haber–Bosch-prosessen: N₂ + 3 H₂ → 2 NH₃. Hver kg ammoniakk trenger 0,178 kg
hydrogen (3 × 2 / 34 i molmasse).

Aluminium. Aluminiumoksid (Al₂O₃) fra importert bauksitt løses i smeltet kryolitt
og spaltes med elektrisk strøm (Hall–Héroult): ca. 14 MWh per tonn aluminium.
"""

import numpy as np
import pandas as pd

KOLONNER = {
    "el_datasenter_MW": "Datasenter",
    "el_ammoniakk_MW": "Ammoniakkfabrikk",
    "el_aluminium_MW": "Aluminiumsverk",
    "el_totalt_MW": "Strømforbruk totalt",
    "spillvarme_datasenter_MW": "Spillvarme fra datasenteret",
}


def MWh_per_tonn_ammoniakk(a):
    return a["kWh_per_kg_hydrogen"] * a["kg_hydrogen_per_kg_ammoniakk"] + a["kWh_per_kg_ovrig"]


def beregn(p, vaer):
    """p: scenario["industri"], vaer: klima.hent_vaeraar()"""
    T = vaer["temperatur_C"].values
    n = len(vaer)

    d = p["datasenter"]
    pue = d["pue_basis"] + d["pue_okning_per_C"] * np.clip(T - d["pue_okning_over_C"], 0, None)
    el_dc = d["it_last_MW"] * pue

    a = p["ammoniakk"]
    el_nh3 = np.full(n, a["tonn_per_aar"] * MWh_per_tonn_ammoniakk(a) / 8760)

    al = p["aluminium"]
    el_al = np.full(n, al["tonn_per_aar"] * al["MWh_per_tonn"] / 8760)

    res = pd.DataFrame(
        {
            "temperatur_C": vaer["temperatur_C"],
            "el_datasenter_MW": el_dc,
            "el_ammoniakk_MW": el_nh3,
            "el_aluminium_MW": el_al,
            "pue_datasenter": pue,
            "spillvarme_datasenter_MW": d["it_last_MW"] * d["spillvarme_andel"],
            "hydrogen_tonn_per_time": a["tonn_per_aar"] * a["kg_hydrogen_per_kg_ammoniakk"] / 8760,
        },
        index=vaer.index,
    )
    res["el_totalt_MW"] = res[["el_datasenter_MW", "el_ammoniakk_MW", "el_aluminium_MW"]].sum(axis=1)
    res.attrs.update(p=p)
    return res


def nokkeltall(res, husholdninger_GWh=None):
    p = res.attrs["p"]
    GWh = res["el_totalt_MW"].sum() / 1000
    t = {
        "Strømforbruk (GWh/år)": GWh,
        "  – datasenter (GWh)": res["el_datasenter_MW"].sum() / 1000,
        "  – ammoniakk (GWh)": res["el_ammoniakk_MW"].sum() / 1000,
        "  – aluminium (GWh)": res["el_aluminium_MW"].sum() / 1000,
        "Effekt, snitt (MW)": res["el_totalt_MW"].mean(),
        "Effekt, høyeste (MW)": res["el_totalt_MW"].max(),
    }
    if husholdninger_GWh:
        t["I forhold til husholdningene (ganger)"] = GWh / husholdninger_GWh
    t.update({
        "Datasenter: PUE, snitt": res["pue_datasenter"].mean(),
        "Datasenter: spillvarme (GWh)": res["spillvarme_datasenter_MW"].sum() / 1000,
        "Ammoniakk: hydrogen (tonn/år)": res["hydrogen_tonn_per_time"].sum(),
        "Ammoniakk: strøm per tonn (MWh)": MWh_per_tonn_ammoniakk(p["ammoniakk"]),
    })
    return t
