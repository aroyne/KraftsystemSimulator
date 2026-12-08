"""
Energiregnskapet for Energia: energistrømmene gjennom et år, til Sankey-diagrammet.

Strømmene går fra primærenergi (kildene), gjennom omdanning (kraftverk og fjernvarme),
til sluttbruk i sektorene, eller til tap. For hver node i midten er energien inn lik
energien ut (termodynamikkens 1. lov); kontroll() regner ut differansen.

Primærenergien fra vann, vind og sol kan regnes på to måter:
  - som IEA og SSB: strømmen som produseres (pluss det som ikke kunne brukes)
  - fysisk: energien i vannet (stillingsenergi), i vinden gjennom rotorene
    (½ ρ A v³) og i solstrålingen som treffer panelene. Da vises tapet i
    turbinene, vindturbinene og solcellene.
For brensel (kull, gass, uran, avfall) er primærenergien energien i brenselet i begge tilfeller.

Sluttbruk er energien som leveres til sektorene (strøm, fjernvarme, ved, drivstoff).
Tapene inne i sektorene (f.eks. i bilmotorer og vedovner) er ikke med her.
"""

from collections import defaultdict

# Energiformene, med farger til diagrammet
FORMER = {
    "kjemisk": ("Kjemisk energi", "#a0522d"),
    "kjernefysisk": ("Kjernefysisk energi", "#6250d6"),
    "potensiell": ("Stillingsenergi (vann)", "#2a78d6"),
    "kinetisk": ("Bevegelsesenergi (vind)", "#1baf7a"),
    "straaling": ("Strålingsenergi (sol)", "#eda100"),
    "elektrisk": ("Elektrisk energi", "#0f3e8a"),
    "termisk": ("Varme", "#e34948"),
    "tap": ("Varme som går tapt", "#b9b6b0"),
    "mangel": ("Manglet (ikke levert)", "#e87ba4"),
}

# Nodene: (kolonne, rekkefølge i kolonnen). Kolonne 0: kilder, 1: kraftverk,
# 2: strøm, 3: fjernvarme, 4: sluttbruk og tap.
NODER = {
    # Ved øverst (til husholdningene øverst til høyre), drivstoff nederst (til transport)
    "Ved": (0, 0), "Vann": (0, 1), "Vind": (0, 2), "Sol": (0, 3), "Uran": (0, 4), "Kull": (0, 5), "Avfall": (0, 6),
    "Naturgass": (0, 7), "Omgivelsesvarme": (0, 8), "Spillvarme fra datasenter": (0, 9),
    "Bensin og diesel": (0, 10),
    "Kraftverk": (1, 0), "Strøm som manglet": (1, 1),
    "Strøm": (2, 0), "Fjernvarme som manglet": (2, 1),
    "Fjernvarme": (3, 0),
    "Husholdninger": (4, 0), "Tjenesteyting": (4, 1), "Industri": (4, 2), "Transport": (4, 3),
    "Spillvarme": (4, 4), "Tap i omdanningen": (4, 5), "Ikke utnyttet": (4, 6), "Andre tap": (4, 7),
}
KILDER = [n for n, (k, _) in NODER.items() if k == 0]
SLUTTBRUK = ["Husholdninger", "Tjenesteyting", "Industri", "Transport"]
TAP = ["Spillvarme", "Tap i omdanningen", "Ikke utnyttet", "Andre tap"]
MANGEL = ["Strøm som manglet", "Fjernvarme som manglet"]

# Fornybar kraft: (teknologi, kilde, energiform)
FORNYBAR = [("vannkraft", "Vann", "potensiell"), ("elvekraft", "Vann", "potensiell"),
            ("vind_land", "Vind", "kinetisk"), ("havvind", "Vind", "kinetisk"),
            ("sol", "Sol", "straaling"), ("sol_tak", "Sol", "straaling")]
# Varmekraftverk: (teknologi, kilde, energiform)
VARMEKRAFT = [("kjernekraft", "Uran", "kjernefysisk"), ("kullkraft", "Kull", "kjemisk"),
              ("gasskraft", "Naturgass", "kjemisk"), ("gassturbin", "Naturgass", "kjemisk"),
              ("avfall", "Avfall", "kjemisk")]


def _GWh(res, kol):
    return float(res[kol].sum()) / 1000 if kol in res else 0.0


def _fysisk_GWh(res, navn, brukt):
    """Energien i vannet, vinden eller solstrålingen bak «brukt» GWh strøm (inkludert det
    som ikke kunne brukes)."""
    p = res.attrs["prod"][navn]
    if navn in ("vannkraft", "elvekraft"):
        return brukt / p["virkningsgrad"]
    if navn in ("vind_land", "havvind"):
        return res.attrs["energi"]["vindenergi"].get(navn, brukt)
    # Sol: panelene gjør ca. 20 % av strålingen om til strøm (kWp per m²), og så går
    # ytelsesfaktoren med til tap i kabler, omformer, skitt og snø
    eta = res.attrs["prod"]["sol_tak"]["kWp_per_m2"] * p["ytelsesfaktor"]
    return brukt / eta


def strommer(res, fysisk=False):
    """Energistrømmene i et år: liste med (fra, til, GWh, energiform).
    res: resultat fra kraftsystem.simuler(). fysisk: se øverst i modulen."""
    e = res.attrs["energi"]
    ut = defaultdict(float)

    def legg(fra, til, x, form):
        if x > 1e-6:
            ut[(fra, til, form)] += x

    # --- Kraftverk ---------------------------------------------------------
    for navn, kilde, form in FORNYBAR:
        el = _GWh(res, f"prod_{navn}_MW")
        tapt = _GWh(res, f"tapt_{navn}_MW")   # for vannkraft: vannet som rant over
        if el + tapt <= 0:
            continue
        if fysisk:
            inn = _fysisk_GWh(res, navn, el + tapt)
            andel = el / (el + tapt)
            legg(kilde, "Kraftverk", inn * andel, form)
            legg(kilde, "Ikke utnyttet", inn * (1 - andel), form)
            legg("Kraftverk", "Tap i omdanningen", inn * andel - el, "tap")
        else:
            legg(kilde, "Kraftverk", el, form)
            legg(kilde, "Ikke utnyttet", tapt, form)
        legg("Kraftverk", "Strøm", el, "elektrisk")

    for navn, kilde, form in VARMEKRAFT:
        el = _GWh(res, f"prod_{navn}_MW")
        varme = _GWh(res, f"varme_{navn}_MW")
        spill = _GWh(res, f"spillvarme_{navn}_MW")
        # Brenselet blir strøm, fjernvarme og spillvarme (spillvarmen er regnet ut som resten)
        legg(kilde, "Kraftverk", el + varme + spill, form)
        legg("Kraftverk", "Strøm", el, "elektrisk")
        legg("Kraftverk", "Fjernvarme", varme, "termisk")
        legg("Kraftverk", "Spillvarme", spill, "tap")

    # --- Strøm til sluttbruk ------------------------------------------------
    legg("Strøm som manglet", "Strøm", _GWh(res, "mangel_MW"), "mangel")
    legg("Strøm", "Husholdninger", _GWh(res, "el_husholdninger_MW"), "elektrisk")
    legg("Strøm", "Tjenesteyting", _GWh(res, "el_tjenesteyting_MW"), "elektrisk")
    legg("Strøm", "Industri", _GWh(res, "el_industri_MW"), "elektrisk")
    # Strøm som bilene leverer tilbake (V2G), er allerede regnet med i produksjonen
    legg("Strøm", "Transport", _GWh(res, "el_transport_MW") - _GWh(res, "prod_bilbatterier_MW"), "elektrisk")
    # Batterier: det som går inn, men ikke kommer ut igjen, er tap (og endringen i lagret energi)
    legg("Strøm", "Andre tap", _GWh(res, "lading_batteri_MW") - _GWh(res, "prod_batteri_MW"), "tap")

    # --- Fjernvarme ---------------------------------------------------------
    el_fjv = e["el_fjernvarme"]
    legg("Strøm", "Fjernvarme", sum(el_fjv.values()), "elektrisk")
    legg("Naturgass", "Fjernvarme", e["brensel_gasskjel"], "kjemisk")
    legg("Fjernvarme", "Andre tap", e["brensel_gasskjel"] - _GWh(res, "varme_gasskjel_MW"), "tap")
    legg("Fjernvarme", "Andre tap", el_fjv["elkjel"] - _GWh(res, "varme_elkjel_MW"), "tap")
    # Varmepumper: varmen er strømmen pluss varmen hentet fra sjøvannet eller datasenteret
    legg("Omgivelsesvarme", "Fjernvarme", _GWh(res, "varme_varmepumpe_MW") - el_fjv["varmepumpe"], "termisk")
    legg("Spillvarme fra datasenter", "Fjernvarme", e["spillvarme_brukt_datasenter"], "termisk")
    legg("Fjernvarme som manglet", "Fjernvarme", _GWh(res, "varme_mangel_MW"), "mangel")
    legg("Fjernvarme", "Husholdninger", _GWh(res, "fjernvarme_husholdninger_MW"), "termisk")
    legg("Fjernvarme", "Tjenesteyting", _GWh(res, "fjernvarme_tjenesteyting_MW"), "termisk")

    # --- Brensel rett til sluttbruk ----------------------------------------
    legg("Ved", "Husholdninger", _GWh(res, "ved_MW"), "kjemisk")
    legg("Bensin og diesel", "Transport", _GWh(res, "fossilt_drivstoff_MW"), "kjemisk")

    return [(fra, til, x, form) for (fra, til, form), x in ut.items()]


def kontroll(liste):
    """1. lov for hver node i midten: inn − ut (GWh). Skal være nær null."""
    balanse = defaultdict(float)
    for fra, til, x, _ in liste:
        balanse[fra] -= x
        balanse[til] += x
    return {n: b for n, b in balanse.items() if n not in KILDER + MANGEL + SLUTTBRUK + TAP}


def oppsummering(liste):
    """Primærenergi inn, sluttbruk og tap (GWh)."""
    inn = sum(x for fra, _, x, _ in liste if fra in KILDER)
    mangel = sum(x for fra, _, x, _ in liste if fra in MANGEL)
    sluttbruk = {s: sum(x for _, til, x, _ in liste if til == s) for s in SLUTTBRUK}
    tap = {t: sum(x for _, til, x, _ in liste if til == t) for t in TAP}
    return {"inn": inn, "mangel": mangel, "sluttbruk": sluttbruk, "tap": tap}
