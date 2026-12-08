"""
Energia som eget kraftsystem, styrt av et kraftmarked (merit order).

Hver time gjør markedet dette:

1. Kjøpsbud. Det vanlige forbruket må dekkes uansett pris; det byr inn med
   pristaket. Fleksibelt forbruk (batterier som lader, smart lading av elbiler,
   elektrolysøren i ammoniakkfabrikken) byr bare inn hvis prisen er lav nok.

2. Salgsbud. Hvert kraftverk byr inn det det kan produsere denne timen, til
   marginalkostnaden sin (hva det koster å lage én kWh til):
     - sol, vind og elvekraft: nesten gratis, men bare når været tillater det
     - kjernekraft: billig brensel; må gå på minst 50 % (minstelast)
     - kull og gass: brensel + CO₂-pris
   Lagrene byr med verdien av energien de har lagret:
     - vannmagasinet byr med vannverdien: dyrt vann når magasinet er lavere enn
       normalt for årstiden, billig vann når det er fullt
     - batterier og bilbatterier leverer når prisen er høyere enn de forventer
       resten av døgnet, og lader når den er lavere

3. Merit order. Salgsbudene sorteres fra billigst til dyrest, og så mange tas med
   som trengs for å dekke kjøpsbudene. Prisen er budet til det dyreste
   kraftverket som trengs. Alle får den samme prisen.

4. Mangel. Er det ikke nok kraft, blir noe forbruk ikke dekket, og prisen
   settes til pristaket (som i Nord Pool).

Lagrene trenger en forventet pris for å vite hva energien er verdt. Den hentes
fra en første runde uten batterier og fleksibelt forbruk (en «prognose»).
"""

import copy
from dataclasses import dataclass, field
from functools import lru_cache

import numpy as np
import pandas as pd

from energia import klima, varmekraft, varmepumpe
from energia import produksjon as P
from energia.produksjon import kostnader, vann
from energia.sektorer import husholdninger, industri, tjenesteyting, transport

LADING = {
    "hjemme": "Ustyrt: når folk kommer hjem",
    "natt": "Fast nattlading",
    "blandet": "Halvt ustyrt, halvt natt",
    "smart": "Smart lading: lader når strømmen er billig",
    "v2g": "Smart lading + V2G: bilene leverer også strøm",
}
FLEKSIBEL_LADING = {"smart", "v2g"}

# Rekkefølge i plott og tabeller (nederst i stabelen først)
TEKNOLOGIER = ["kjernekraft", "avfall", "elvekraft", "vannkraft", "vind_land", "havvind", "sol",
               "sol_tak", "kullkraft", "gasskraft", "gassturbin", "batteri", "bilbatterier"]
NAVN = {
    "kjernekraft": "Kjernekraft", "avfall": "Avfall", "elvekraft": "Elvekraft", "vannkraft": "Vannkraft",
    "vind_land": "Vind på land", "havvind": "Havvind", "sol": "Solpark", "sol_tak": "Sol på tak",
    "kullkraft": "Kullkraft", "gasskraft": "Gasskraft", "gassturbin": "Gassturbin",
    "batteri": "Batterier", "bilbatterier": "Bilbatterier (V2G)", "ammoniakk": "Fleksibel ammoniakk",
    "mangel": "Mangel (pristak)", "ingen": "Ingen produksjon",
    "varmepumpe_fjv": "Sjøvannsvarmepumpe", "spillvarmepumpe": "Spillvarmepumpe (datasenter)",
    "elkjel": "Elkjel med varmelager", "gasskjel": "Gasskjel",
}
# Kildene til fjernvarme, i rekkefølgen de brukes
VARMEKILDER = {
    "avfall": "Avfallsforbrenning", "datasenter": "Spillvarme fra datasenter",
    "varmepumpe": "Sjøvannsvarmepumpe", "kjernekraft": "Kraftvarme: kjernekraft", "kullkraft": "Kraftvarme: kull", "gasskraft": "Kraftvarme: gass",
    "elkjel": "Elkjel og varmelager", "gasskjel": "Gasskjel",
}
# Kilder til spillvarme (varme som går tapt)
SPILLVARMEKILDER = {"kjernekraft": "Kjernekraft", "kullkraft": "Kullkraft", "gasskraft": "Gasskraft",
                    "gassturbin": "Gassturbin", "avfall": "Avfallsforbrenning", "datasenter": "Datasenter"}
VARMEANLEGG = ["varmepumpe_fjv", "spillvarmepumpe", "elkjel", "gasskjel"]  # bare varme, ikke strøm
TERMISKE = ["kullkraft", "gasskraft", "gassturbin"]


# ===========================================================================
# Valgene til studentene
# ===========================================================================


class Kurver(list):
    """Tilbudskurvene for alle timene (til merit order-plottet).

    Ligger i res.attrs, og pandas kopierer attrs fullstendig ved nesten hver operasjon på
    tabellen. Med 8760 kurver gjorde det plottene flere sekunder trege. Kurvene endres
    aldri, så de trenger ikke kopieres."""

    def __deepcopy__(self, memo):
        return self


def standardvalg(scen):
    """Energia i dag: kraftverkene i basisscenarioet (kraftsystem: basis_kraftverk)."""
    v = ingen_kraftverk(scen)
    v.update(scen["kraftsystem"].get("basis_kraftverk", {}))
    return v


def ingen_kraftverk(scen):
    """Den tomme øya: ingen kraftverk, ingen lagring og ingen fjernvarmeanlegg."""
    ks = scen["kraftsystem"]
    pr = scen["produksjon"]
    return {
        "vind_land_MW": 0, "havvind_MW": 0, "sol_MW": 0, "elvekraft_MW": 0,
        "vannkraft_MW": 0, "nedborfelt_km2": 1000,
        "magasin_andel": pr["vannkraft"]["magasin_andel_av_aarstilsig"],
        "kjernekraft_type": pr["kjernekraft"]["type"], "kjernekraft_antall": 0,
        "kullkraft_MW": 0, "gasskraft_MW": 0, "gassturbin_MW": 0, "avfall_andel": 0.0,
        "batteri_MWh": 0, "batteri_MW": 0,
        "lading": None,  # None: som i transportvalgene
        "andel_v2g": ks["bilbatterier"]["andel_v2g"],
        "laveste_v2g": ks["bilbatterier"]["laveste_ladenivaa_v2g"],
        "ammoniakk_fleks": 1.0, "hydrogenlager_dogn": 0.0,
        "vannverdi": ks["vannverdi"]["normal_NOK_per_kWh"],
        "co2_pris": pr["co2_pris_NOK_per_tonn"],
        "gasspris": pr["brensel"]["gass"]["pris_NOK_per_kWh"],
        "kullpris": pr["brensel"]["kull"]["pris_NOK_per_kWh"],
        # Fjernvarme
        "datasenter_varme": False, "varmepumpe_fjv_MW": 0, "kjernekraft_kraftvarme": False,
        "kullkraft_kraftvarme": False,
        "gasskraft_kraftvarme": False, "elkjel_MW": 0, "varmelager_MWh": 0, "gasskjel_MW": 0,
        # Andre parametre for teknologiene (navhøyde, fallhøyde, …), f.eks. fra Kraftverk-fanene:
        # {teknologi: {parameter: verdi}}. Størrelsene over gjelder likevel.
        "teknologi": {},
    }


def produksjonsparametre(scen, valg):
    """Produksjonsdelen av scenarioet med studentenes valg."""
    prod = P.fra_scenario(scen)
    for n, param in valg.get("teknologi", {}).items():
        prod[n].update(param)
    for n in ["vind_land", "havvind", "sol", "vannkraft", "kullkraft", "gasskraft", "gassturbin"]:
        prod[n]["installert_MW"] = valg[f"{n}_MW"]
    prod["vannkraft"]["nedborfelt_km2"] = valg["nedborfelt_km2"]
    prod["vannkraft"]["magasin_andel_av_aarstilsig"] = valg["magasin_andel"]
    # Elvekraft: nedbørfeltet skaleres med størrelsen på kraftverket
    e = prod["elvekraft"]
    e["nedborfelt_km2"] = e["nedborfelt_km2"] * valg["elvekraft_MW"] / e["installert_MW"]
    e["installert_MW"] = valg["elvekraft_MW"]
    prod["kjernekraft"]["type"] = valg["kjernekraft_type"]
    prod["kjernekraft"]["antall_enheter"] = valg["kjernekraft_antall"]
    prod["co2_pris_NOK_per_tonn"] = valg["co2_pris"]
    prod["brensel"]["gass"]["pris_NOK_per_kWh"] = valg["gasspris"]
    prod["brensel"]["kull"]["pris_NOK_per_kWh"] = valg["kullpris"]
    ks = scen["kraftsystem"]
    for n in ["batteri", "ammoniakk", "avfall"]:
        prod[n] = copy.deepcopy(ks[n])
    for n in VARMEANLEGG:
        prod[n] = copy.deepcopy(ks["fjernvarme"][n])
    return prod


def avfall_maks_MW(scen, avfall_kg=None):
    """Største avfallsanlegg (strøm, MW): brenner alt restavfallet, som kraftvarme."""
    tp = copy.deepcopy(scen["termisk"])
    if avfall_kg is not None:
        tp["avfall"]["avfall_kg_per_person_aar"] = avfall_kg
    v = varmekraft.virkningsgrader(tp, "avfall", True)
    return varmekraft.avfall_MW_brensel(tp, scen["husholdninger"]["innbyggere"]) * v["strom"]


# ===========================================================================
# Forbruket
# ===========================================================================


def forbruk(scen, fp, vaer, lading):
    """Forbruket time for time. fp: {"husholdninger": ..., "tjenesteyting": ..., "industri": ..., "transport": ...}.

    lading: en av LADING. Ved smart lading og V2G regnes bilenes energibehov per
    døgn ut her; når de faktisk lader, bestemmer markedet.
    """
    sol_tak = scen["produksjon"]["sol_tak"]
    h = husholdninger.beregn(fp["husholdninger"], vaer, sol_tak, vp=scen["varmepumper"])
    tj = tjenesteyting.beregn(fp["tjenesteyting"], vaer, sol_tak)
    ind = industri.beregn(fp["industri"], vaer)
    tp = copy.deepcopy(fp["transport"])
    tp["personbiler"]["lading"] = "natt" if lading in FLEKSIBEL_LADING else lading
    tr = transport.beregn(tp, vaer)

    a = fp["industri"]["ammoniakk"]
    elektrolyse = a["tonn_per_aar"] * a["kWh_per_kg_hydrogen"] * a["kg_hydrogen_per_kg_ammoniakk"] / 8760

    res = pd.DataFrame({
        "temperatur_C": vaer["temperatur_C"],
        "el_husholdninger_MW": h["el_totalt_MW"],
        "el_tjenesteyting_MW": tj["el_totalt_MW"],
        "el_industri_MW": ind["el_totalt_MW"],
        "el_transport_MW": tr["el_totalt_MW"],
        "el_personbiler_MW": tr["el_personbiler_MW"],
        "sol_tak_MW": h["sol_tak_MW"] + tj["sol_tak_MW"],
        "fjernvarmebehov_MW": h["fjernvarme_MW"] + tj["fjernvarme_MW"],
        "fjernvarme_husholdninger_MW": h["fjernvarme_MW"],
        "fjernvarme_tjenesteyting_MW": tj["fjernvarme_MW"],
        "ved_MW": h["ved_MW"],
        "fossilt_drivstoff_MW": tr["fossilt_drivstoff_MW"],
        "spillvarme_datasenter_MW": ind["spillvarme_datasenter_MW"],
    }, index=vaer.index)
    res.attrs.update(
        sol_tak_MWp=h.attrs["sol_MWp"] + tj.attrs["sol_MWp"],
        elektrolyse_MW=elektrolyse,
        biler=tr.attrs["biler"] * tp["personbiler"]["elbil_andel"],
        ladetap=tp["personbiler"]["ladetap"],
    )
    return res


# ===========================================================================
# Vannmagasinet: normal fyllingsgrad gjennom året og vannverdi
# ===========================================================================


@lru_cache(maxsize=16)
def _tilsig_per_dag(parametre):
    """Gjennomsnittlig tilsig (MW) for hver dag i året, over alle værårene."""
    p = dict(parametre)
    serier = [vann.tilsig(p, klima.hent_vaeraar(a))["tilsig_MW"].values for a in klima.tilgjengelige_aar()]
    return np.mean(serier, axis=0).reshape(365, 24).mean(axis=1)


def normal_fyllingsgrad(p, magasin_MWh, laveste):
    """Normal fyllingsgrad gjennom året (time for time).

    Et magasin som produserer jevnt, tappes om vinteren og fylles i snøsmeltingen.
    Kurven er fyllingen et gjennomsnittsår ville gitt, med laveste punkt = laveste.
    """
    noekler = ["nedborfelt_km2", "fallhoyde_m", "virkningsgrad", "nedborsfaktor", "avrenningsfaktor",
               "feltets_middelhoyde_moh", "temperaturfall_C_per_100m", "snogrense_C",
               "smeltefaktor_mm_per_C_dogn"]
    dag = _tilsig_per_dag(tuple((k, p[k]) for k in noekler))
    kum = np.cumsum((dag - dag.mean()) * 24)  # MWh over eller under jevn produksjon
    andel = laveste + (kum - kum.min()) / magasin_MWh
    return np.clip(np.repeat(andel, 24), 0.0, 0.98)


def vannverdi(fylling, normal, base, folsomhet, tak, laveste=0.0):
    """Vannverdien (NOK/kWh): stiger når magasinet er lavere enn normalt.

    Den går ikke under «laveste»: vann som kan lagres, er verdt mer enn vind og sol
    som ellers går tapt. (Vann som ellers ville rent over, byr inn til 0.)
    """
    return float(min(max(base * np.exp((normal - fylling) / folsomhet), laveste), 0.95 * tak))


# ===========================================================================
# Lager: batterier, bilbatterier og hydrogenlager
# ===========================================================================


@dataclass
class Lager:
    """Et energilager som kjøper og selger i markedet.

    E: energi i lageret (MWh). Under E_lav må det lades uansett pris (tvungen
    lading). forbruk: energi som tas ut av lageret hver time uten å gå via
    nettet (kjøring, hydrogen til ammoniakkfabrikken).
    """
    navn: str
    E_maks: float
    E_lav: float
    E: float
    lade_MW: np.ndarray
    utlade_MW: np.ndarray
    eta_inn: float = 1.0
    eta_ut: float = 1.0
    forbruk: np.ndarray = None
    slitasje: float = 0.0
    kapasitet: float = None  # for visning av ladenivå (hele batteriet); standard E_maks
    alternativ: float = None  # elkjel: prisen på alternativet (gasskjel); da lades det ikke for enhver pris
    nivaa: list = field(default_factory=list)
    mangel_t: list = field(default_factory=list)  # det lageret ikke kunne levere, time for time
    underskudd: float = 0.0  # MWh lageret ikke fikk (biler uten nok strøm)
    mangler_strom: bool = False  # biler og ammoniakk: det de ikke fikk, regnes som mangel på kraft

    def verdi(self, p_ref):
        """Hva lagret energi er verdt nå: forventet pris, litt mer når lageret er nesten tomt."""
        spenn = self.E_maks - self.E_lav
        soc = np.clip((self.E - self.E_lav) / spenn, 0, 1) if spenn > 1e-9 else 0.5
        v = p_ref * (1.05 - 0.10 * soc)
        return min(v, self.alternativ) if self.alternativ is not None else v


def _lag_lagre(scen, fb, valg, lading):
    """Lagrene som er valgt. Returnerer (lagre, fleksibelt forbruk som fast last i prognosen)."""
    ks = scen["kraftsystem"]
    n = len(fb)
    time = fb.index.hour.values
    lagre = []
    fast_i_prognose = np.zeros(n)

    # Stasjonære batterier
    if valg["batteri_MWh"] > 0 and valg["batteri_MW"] > 0:
        eta = np.sqrt(ks["batteri"]["virkningsgrad"])
        M = valg["batteri_MWh"]
        lagre.append(Lager("batteri", M, 0.0, 0.5 * M, np.full(n, valg["batteri_MW"]),
                           np.full(n, valg["batteri_MW"]), eta, eta))

    # Elbilene: ett felles «batteri» for hele bilparken
    if lading in FLEKSIBEL_LADING and fb.attrs["biler"] > 0:
        b = ks["bilbatterier"]
        C = fb.attrs["biler"] * b["kWh_per_bil"] / 1000
        andel = valg["andel_v2g"] if lading == "v2g" else 0.0
        lav = andel * valg["laveste_v2g"] + (1 - andel) * b["laveste_ladenivaa_smart"]
        tilkoblet = np.asarray(b["tilkoblet"])[time]
        lade = fb.attrs["biler"] * tilkoblet * b["lader_kW"] / 1000
        # Døgnets energi (fra nettet) fordeles på kjøretimene; ladetapet regnes i eta_inn
        dogn = fb["el_personbiler_MW"].groupby(fb.index.normalize()).transform("sum").values
        kj = np.asarray(b["kjoring"], dtype=float)
        kjoring = dogn * (kj / kj.sum())[time] / (1 + fb.attrs["ladetap"])
        lagre.append(Lager("bilbatterier", b["hoyeste_ladenivaa"] * C, lav * C,
                           (lav + b["hoyeste_ladenivaa"]) / 2 * C, lade, andel * lade,
                           1 / (1 + fb.attrs["ladetap"]), 1 - b["utladingstap"], kjoring,
                           b["slitasje_NOK_per_kWh"] if andel > 0 else 0.0, C, mangler_strom=True))
        fast_i_prognose += fb["el_personbiler_MW"].values

    # Ammoniakk: elektrolysøren kan gå raskere enn snittet og lagre hydrogen
    snitt = fb.attrs["elektrolyse_MW"]
    if snitt > 0 and (valg["ammoniakk_fleks"] > 1 or valg["hydrogenlager_dogn"] > 0):
        M = valg["hydrogenlager_dogn"] * 24 * snitt
        lagre.append(Lager("ammoniakk", M, 0.0, 0.5 * M, np.full(n, valg["ammoniakk_fleks"] * snitt),
                           np.zeros(n), 1.0, 1.0, np.full(n, snitt), mangler_strom=True))
        fast_i_prognose += snitt
    return lagre, fast_i_prognose


# ===========================================================================
# Fjernvarme
# ===========================================================================


def kraftvarme_virkningsgrader(scen, prod, navn):
    """Kjerne-, kull- eller gasskraftverk som kraftvarme (fra Carnot-modellen i økt 2).

    Returnerer (brenselsfaktor, MW varme per MW strøm). Kraftvarme gir lavere elektrisk
    virkningsgrad, fordi varmen tas ut ved høyere temperatur; brenselsfaktor er hvor mye
    mer brensel hver kWh strøm da krever (virkningsgrad kondens / virkningsgrad kraftvarme).
    """
    kv = varmekraft.virkningsgrader(scen["termisk"], navn, True)
    kond = varmekraft.virkningsgrader(scen["termisk"], navn, False)
    return kond["strom"] / kv["strom"], kv["fjernvarme"] / kv["strom"]


def varmeplan(scen, prod, valg, fb, vaer, avfall_el_MW, kjerne_tilg=None, strompris=None):
    """Hvem dekker fjernvarmen, time for time (før strømmarkedet).

    Avfallet brukes alltid først (det må brennes uansett). Deretter brukes kildene i
    rekkefølge etter hva en kWh varme koster denne timen, med strompris (NOK/kWh,
    prognosen for timen):
      - varmepumper (datasenter, sjøvann): strømpris / COP
      - kraftvarme: (marginalkostnad for strømmen som kraftvarme − strømpris) / varme per strøm
        (strømmen selges, så kraftvarme blir billig når strømmen er dyr)
      - elkjel med varmelager og gasskjel («resten»): den billigste av strømpris / virkningsgrad
        og gasskjelens kostnad. Elkjelen kjøper strøm i markedet; det den ikke dekker, tar gasskjelen.
    Uten strompris brukes en fast rekkefølge: datasenter, sjøvann, kraftvarme, resten.
    Returnerer en ordbok med tidsserier (MW).
    """
    fv = scen["kraftsystem"]["fjernvarme"]
    vp = scen["varmepumper"]
    T_fjv = scen["termisk"]["fjernvarme_tur_C"]
    behov = fb["fjernvarmebehov_MW"].values.copy()
    n = len(behov)
    plan = {"behov": behov.copy()}

    # Avfall: varmen følger strømmen (jevn drift); det som ikke trengs, blir spillvarme
    v = varmekraft.virkningsgrader(scen["termisk"], "avfall", True)
    avfall_varme = np.full(n, avfall_el_MW * v["fjernvarme"] / v["strom"])
    plan["avfall"] = np.minimum(behov, avfall_varme)
    plan["avfall_spillvarme"] = avfall_varme - plan["avfall"]
    rest = behov - plan["avfall"]

    p = np.zeros(n) if strompris is None else np.asarray(strompris)
    kilder = {}  # navn → (kapasitet MW varme, kostnad NOK/kWh varme, MW strøm per MW varme (+ forbruk, − produksjon))

    # Spillvarme fra datasenteret, løftet til fjernvarmetemperatur med varmepumpe
    plan["cop_datasenter"] = 0.0
    if valg["datasenter_varme"]:
        cop = float(np.clip(vp["typer"]["sjovann"]["carnot_andel"]
                            * varmepumpe.carnot_cop(fv["datasenter_spillvarme_C"], T_fjv), vp["cop_min"], vp["cop_maks"]))
        kilder["datasenter"] = (fb["spillvarme_datasenter_MW"].values * cop / (cop - 1), p / cop, 1 / cop)
        plan["cop_datasenter"] = cop

    # Sjøvannsvarmepumpe
    cop_sjo = varmepumpe.cop("sjovann", vp, vaer)
    plan["cop_varmepumpe"] = cop_sjo
    if valg["varmepumpe_fjv_MW"] > 0:
        kilder["varmepumpe"] = (np.full(n, float(valg["varmepumpe_fjv_MW"])), p / cop_sjo, 1 / cop_sjo)

    # Kraftvarme: strømmen følger varmen
    for navn in ["kjernekraft", "kullkraft", "gasskraft"]:
        if navn == "kjernekraft":
            tilg = kjerne_tilg if kjerne_tilg is not None else np.zeros(n)  # null under revisjon
        else:
            tilg = np.full(n, prod[navn]["installert_MW"] * prod[navn]["tilgjengelighet"])
        if valg.get(f"{navn}_kraftvarme") and tilg.max() > 0:
            faktor, varme_per_el = kraftvarme_virkningsgrader(scen, prod, navn)
            marg = kostnader.marginalkostnad(prod, navn)
            marg_kv = (marg["brensel"] + marg["co2"]) * faktor + marg["drift"] * (faktor if navn == "kjernekraft" else 1)
            kilder[navn] = (tilg * varme_per_el, (marg_kv - p) / varme_per_el, -1 / varme_per_el)

    # Resten: elkjel (med varmelager) og gasskjel
    eta_kjel = prod["elkjel"]["virkningsgrad"]
    rest_kap = valg["elkjel_MW"] * eta_kjel + valg["gasskjel_MW"]
    rest_kost = np.full(n, np.inf)
    if valg["elkjel_MW"] > 0:
        rest_kost = np.minimum(rest_kost, p / eta_kjel)
    if valg["gasskjel_MW"] > 0:
        rest_kost = np.minimum(rest_kost, sum(kostnader.marginalkostnad(prod, "gasskjel").values()))

    levert = {k: np.zeros(n) for k in kilder}
    til_rest = np.zeros(n)
    navn_liste = list(kilder)
    for t in range(n):
        R = rest[t]
        if R <= 0:
            continue
        if strompris is None:
            rekke = navn_liste
            rest_forst = False
        else:
            rekke = sorted(navn_liste, key=lambda k: kilder[k][1][t])
            rest_forst = True
        brukt_rest = False
        for k in rekke:
            if rest_forst and not brukt_rest and kilder[k][1][t] > rest_kost[t]:
                q = min(R, rest_kap)  # elkjel/gasskjel er billigere enn resten av kildene
                til_rest[t] += q
                R -= q
                brukt_rest = True
            q = min(R, kilder[k][0][t])
            levert[k][t] = q
            R -= q
            if R <= 0:
                break
        til_rest[t] += max(R, 0.0)

    for k in ["datasenter", "varmepumpe", "kjernekraft", "kullkraft", "gasskraft"]:
        plan[k] = levert.get(k, np.zeros(n))
    plan["el_datasenter"] = levert["datasenter"] * kilder["datasenter"][2] if "datasenter" in kilder else np.zeros(n)
    plan["el_varmepumpe"] = levert["varmepumpe"] * kilder["varmepumpe"][2] if "varmepumpe" in kilder else np.zeros(n)
    plan["kraftvarme_el"] = {k: -levert[k] * kilder[k][2] for k in ["kjernekraft", "kullkraft", "gasskraft"]
                             if k in kilder}
    plan["rest"] = til_rest
    return plan


# ===========================================================================
# Markedet
# ===========================================================================


def _klarer(tilbud, bud):
    """Merit order for én time.

    tilbud: [(pris, rang, MW, navn)]   bud: [(pris, MW, navn)]
    Returnerer (solgt per tilbud, kjøpt per bud, prissetter-indeks).
    """
    rekkefolge = sorted(range(len(tilbud)), key=lambda k: (tilbud[k][0], tilbud[k][1]))
    bud_rekke = sorted(range(len(bud)), key=lambda k: -bud[k][0])
    solgt = [0.0] * len(tilbud)
    kjopt = [0.0] * len(bud)
    i = j = 0
    sist = None
    while i < len(rekkefolge) and j < len(bud_rekke):
        s, d = rekkefolge[i], bud_rekke[j]
        if tilbud[s][0] > bud[d][0]:
            break
        q = min(tilbud[s][2] - solgt[s], bud[d][1] - kjopt[d])
        solgt[s] += q
        kjopt[d] += q
        sist = s
        if solgt[s] >= tilbud[s][2] - 1e-9:
            i += 1
        if kjopt[d] >= bud[d][1] - 1e-9:
            j += 1
    return solgt, kjopt, sist


def _kjor(n, fast_last, vaerstyrt, kjerne, vannk, termiske, lagre, tak, p_ref, kurver=False, tvunget=None):
    """Kjører markedet time for time. Returnerer en ordbok med tidsserier."""
    ut = {k: np.zeros(n) for k in ["pris", "mangel", "tapt", "flomtap", "vannverdi", "magasin"]}
    lager_mangel = {lg.navn: np.zeros(n) for lg in lagre if lg.mangler_strom}
    prod = {}
    tapt = {}  # overskudd som går tapt, per kilde
    lading = {lg.navn: np.zeros(n) for lg in lagre}
    prissetter = np.empty(n, dtype=object)
    alle_kurver = [] if kurver else None
    M = vannk["start"] if vannk else 0.0
    tvunget = tvunget or {}  # kraftvarme: strøm som følger varmen og må produseres

    for t in range(n):
        tilbud = []
        for navn, (arr, pris) in vaerstyrt.items():
            if arr[t] > 0:
                tilbud.append((pris, 2, arr[t], navn))
        if kjerne is not None and kjerne["tilg"][t] > 0:
            minst = kjerne["tilg"][t] * kjerne["minstelast"]
            if "kjernekraft" in tvunget:  # kraftvarme: strømmen som følger varmen må produseres
                minst = min(max(minst, tvunget["kjernekraft"][t]), kjerne["tilg"][t])
            tilbud.append((0.0, 1, minst, "kjernekraft"))
            tilbud.append((kjerne["pris"], 3, kjerne["tilg"][t] - minst, "kjernekraft"))
        if vannk:
            M += vannk["tilsig"][t]
            over = min(max(M - vannk["M_maks"], 0.0), vannk["turbin"])
            if over > 0:  # må kjøres, ellers renner vannet over
                tilbud.append((0.0, 0, over, "vannkraft"))
            fyll = M / vannk["M_maks"] if vannk["M_maks"] > 0 else 1.0
            vv = vannverdi(fyll, vannk["normal"][t], vannk["base"], vannk["folsomhet"], tak, vannk["laveste"])
            ut["vannverdi"][t] = vv
            resten = min(vannk["turbin"] - over, M - over)
            if resten > 0:
                tilbud.append((vv, 4, resten, "vannkraft"))
        for navn, (MW, pris) in termiske.items():
            fast_kv = tvunget[navn][t] if navn in tvunget else 0.0
            if fast_kv > 0:
                tilbud.append((0.0, 1, fast_kv, navn))
            if MW[t] - fast_kv > 1e-6:
                tilbud.append((pris, 5, MW[t] - fast_kv, navn))

        fast = fast_last[t]
        bud = []
        tvungen = {}
        underskudd_for = {}
        for lg in lagre:
            underskudd_for[lg.navn] = max(lg.E_lav - lg.E, 0.0)
            if lg.forbruk is not None:
                lg.E -= lg.forbruk[t]
            v = lg.verdi(p_ref[t])
            behov = min(max(lg.E_lav - lg.E, 0.0) / lg.eta_inn, lg.lade_MW[t])
            if lg.alternativ is None:
                tv = behov  # må lades uansett pris
            else:
                tv = 0.0  # kjøper bare hvis strømmen er billigere enn alternativet
                if behov > 1e-6:
                    bud.append((min(lg.alternativ * lg.eta_inn, 0.99 * tak), behov, lg.navn))
            tvungen[lg.navn] = tv
            fast += tv
            plass = max(lg.E_maks - lg.E - behov * lg.eta_inn, 0.0) / lg.eta_inn
            q = min(lg.lade_MW[t] - behov, plass)
            if q > 1e-6:
                bud.append((min(v * lg.eta_inn, 0.99 * tak), q, lg.navn))
            ut_q = min(lg.utlade_MW[t], max(lg.E - lg.E_lav, 0.0) * lg.eta_ut)
            if ut_q > 1e-6:
                tilbud.append((min(v / lg.eta_ut + lg.slitasje, 0.99 * tak), 6, ut_q, lg.navn))
        bud.append((tak * 2, fast, "fast"))

        solgt, kjopt, sist = _klarer(tilbud, bud)

        # Fordel salget per teknologi
        per = {}
        for (pris, rang, MW, navn), q in zip(tilbud, solgt):
            per[navn] = per.get(navn, 0.0) + q
            if navn in vaerstyrt or rang == 1:  # rang 1: må produseres (kjernekraftens minstelast, kraftvarme)
                ut["tapt"][t] += MW - q
                tapt.setdefault(navn, np.zeros(n))[t] += MW - q
        for navn, q in per.items():
            prod.setdefault(navn, np.zeros(n))[t] = q
        kjopt_per = {}
        for (_, _, navn), q in zip(bud, kjopt):
            kjopt_per[navn] = kjopt_per.get(navn, 0.0) + q
        udekket = fast - kjopt_per["fast"]  # fast forbruk og tvungen lading som ikke fikk strøm
        andel_dekket = kjopt_per["fast"] / fast if fast > 0 else 1.0
        # Mangel: det faste forbruket som ikke ble dekket. Lagrene (biler, ammoniakk) legges til
        # under, med det de faktisk gikk glipp av denne timen (ikke hele ladebehovet hver time).
        mangel = fast_last[t] * (1 - andel_dekket)
        if udekket > 1e-6:
            ut["pris"][t] = tak
            prissetter[t] = "mangel"
        elif sist is None:
            prissetter[t] = "ingen"
        else:
            ut["pris"][t] = tilbud[sist][0]
            prissetter[t] = tilbud[sist][3]

        # Oppdater lagrene
        for lg in lagre:
            inn = kjopt_per.get(lg.navn, 0.0) + tvungen[lg.navn] * andel_dekket
            lading[lg.navn][t] = inn
            lg.E += inn * lg.eta_inn - per.get(lg.navn, 0.0) / lg.eta_ut
            mangler = 0.0
            if lg.E < 0:
                mangler = -lg.E
                lg.underskudd += mangler
                lg.E = 0.0
            lg.mangel_t.append(mangler)
            lg.nivaa.append(lg.E)
            if lg.mangler_strom:
                # Det lageret gikk glipp av: hvor mye dypere under laveste nivå det kom (bare når
                # den tvungne ladingen ikke fikk strøm), pluss det som manglet helt (tomt lager).
                # Regnet om til strøm fra nettet.
                tv_udekket = tvungen[lg.navn] * (1 - andel_dekket)
                dypere = max(max(lg.E_lav - lg.E, 0.0) - underskudd_for[lg.navn], 0.0) / lg.eta_inn
                m_lg = min(dypere, tv_udekket) + mangler / lg.eta_inn
                lager_mangel[lg.navn][t] = m_lg
                mangel += m_lg
        mangel = mangel if mangel > 1e-6 else 0.0
        ut["mangel"][t] = mangel
        if vannk:
            M -= per.get("vannkraft", 0.0)
            tap = max(M - vannk["M_maks"], 0.0)
            M -= tap
            ut["flomtap"][t] = tap
            ut["magasin"][t] = M
        if kurver:
            alle_kurver.append([(p, MW, navn) for p, _, MW, navn in sorted(tilbud, key=lambda b: (b[0], b[1]))])
    ut.update(prod=prod, tapt_per=tapt, lading=lading, prissetter=prissetter, kurver=alle_kurver,
              lager_mangel=lager_mangel)
    return ut


# ===========================================================================
# Hele simuleringen
# ===========================================================================


def simuler(scen, fp, valg, vaer, kurver=False):
    """Simulerer et værår. fp: forbruksforutsetninger, valg: kraftverk og lagring."""
    ks = scen["kraftsystem"]
    tak = ks["pristak_NOK_per_kWh"]
    prod = produksjonsparametre(scen, valg)
    lading = valg["lading"] or fp["transport"]["personbiler"]["lading"]
    fb = forbruk(scen, fp, vaer, lading)
    n = len(vaer)
    flex = lading in FLEKSIBEL_LADING

    # Fast forbruk (det som ikke er fleksibelt)
    a = fp["industri"]["ammoniakk"]
    lagre, fleks_fast = _lag_lagre(scen, fb, valg, lading)
    lager_navn = {lg.navn for lg in lagre}
    sektorer = fb[["el_husholdninger_MW", "el_tjenesteyting_MW", "el_industri_MW", "el_transport_MW"]]
    fast_last = sektorer.sum(axis=1).values.copy()
    if "bilbatterier" in lager_navn:
        fast_last -= fb["el_personbiler_MW"].values
    if "ammoniakk" in lager_navn:
        fast_last -= fb.attrs["elektrolyse_MW"]

    # Produksjon som været bestemmer: (tilgjengelig MW, marginalkostnad)
    vaerstyrt = {}
    vindenergi = {}   # energien i vinden gjennom rotorene (GWh), til energiregnskapet
    for navn in ["vind_land", "havvind", "sol", "elvekraft"]:
        if prod[navn]["installert_MW"] > 0:
            r = P.beregn(prod, vaer, navn)
            vaerstyrt[navn] = (r["produksjon_MW"].values, sum(kostnader.marginalkostnad(prod, navn).values()))
            if "vind_navhoyde_m_per_s" in r:
                # P = ½ ρ A v³. Rotorarealet A er slik at turbinene tar ut andelen cp_merkevind
                # av energien i vinden ved merkevind (full effekt)
                pv_ = prod[navn]
                A = pv_["installert_MW"] * 1e6 / (pv_["cp_merkevind"] * 0.5 * 1.225 * pv_["merkevind_m_per_s"] ** 3)
                vindenergi[navn] = float((0.5 * 1.225 * A * r["vind_navhoyde_m_per_s"] ** 3).sum()) / 1e9
    if fb.attrs["sol_tak_MWp"] > 0:
        vaerstyrt["sol_tak"] = (fb["sol_tak_MW"].values, 0.0)
    # Avfall: andelen av restavfallet som brennes bestemmer størrelsen på anlegget
    avfall_MW = valg["avfall_andel"] * avfall_maks_MW(scen)
    if avfall_MW > 0:
        vaerstyrt["avfall"] = (np.full(n, avfall_MW * scen["termisk"]["tilgjengelighet"]), 0.0)

    kjerne = None
    if valg["kjernekraft_antall"] > 0:
        r = P.beregn(prod, vaer, "kjernekraft")
        kjerne = {"tilg": r["tilgjengelig_MW"].values, "minstelast": prod["kjernekraft"]["minstelast"],
                  "pris": sum(kostnader.marginalkostnad(prod, "kjernekraft").values())}

    vannk = None
    pv = prod["vannkraft"]
    if pv["installert_MW"] > 0:
        normalaar = vann.normalaarstilsig_GWh(pv)
        M_maks = pv["magasin_andel_av_aarstilsig"] * normalaar * 1000
        if M_maks > 0:
            normal = normal_fyllingsgrad(pv, M_maks, ks["vannverdi"]["laveste_normalfylling"])
        else:
            normal = np.ones(n)
        vannk = {"tilsig": vann.tilsig(pv, vaer)["tilsig_MW"].values, "turbin": pv["installert_MW"],
                 "M_maks": M_maks, "start": normal[0] * M_maks, "normal": normal,
                 "base": valg["vannverdi"], "folsomhet": ks["vannverdi"]["folsomhet"],
                 "laveste": min(ks["vannverdi"]["laveste_NOK_per_kWh"], valg["vannverdi"])}

    termiske = {navn: (np.full(n, prod[navn]["installert_MW"] * prod[navn]["tilgjengelighet"]),
                       sum(kostnader.marginalkostnad(prod, navn).values()))
                for navn in TERMISKE if prod[navn]["installert_MW"] > 0}

    # Fjernvarme. Runde 1 bruker en fast rekkefølge; runde 2 velger etter prisen fra runde 1
    avfall_el = avfall_MW * scen["termisk"]["tilgjengelighet"]
    kjerne_tilg = kjerne["tilg"] if kjerne else None
    eta = prod["elkjel"]["virkningsgrad"]
    gasskjel_pris = sum(kostnader.marginalkostnad(prod, "gasskjel").values())
    vplan0 = varmeplan(scen, prod, valg, fb, vaer, avfall_el, kjerne_tilg)
    fast0 = fast_last + vplan0["el_datasenter"] + vplan0["el_varmepumpe"] + fleks_fast
    if valg["elkjel_MW"] > 0:
        fast0 += np.minimum(vplan0["rest"] / eta, valg["elkjel_MW"])
    har_varmevalg = valg["elkjel_MW"] > 0 or valg["varmepumpe_fjv_MW"] > 0 or valg["datasenter_varme"] or \
        any(valg.get(f"{k}_kraftvarme") for k in ["kjernekraft", "kullkraft", "gasskraft"])

    # Runde 1 (prognose): uten lagre, fleksibelt forbruk som fast last
    if lagre or har_varmevalg:
        uten = _kjor(n, fast0, vaerstyrt, kjerne, vannk, termiske, [], tak, np.zeros(n),
                     tvunget=vplan0["kraftvarme_el"])
        p_time = uten["pris"]
        p1 = pd.Series(p_time[::-1]).rolling(ks["prisvindu_timer"], min_periods=1).mean().values[::-1]
    else:
        p_time = p1 = np.zeros(n)

    vplan = varmeplan(scen, prod, valg, fb, vaer, avfall_el, kjerne_tilg, strompris=p_time) if har_varmevalg \
        else vplan0
    el_fjv_fast = vplan["el_datasenter"] + vplan["el_varmepumpe"]
    fast_last += el_fjv_fast
    if valg["elkjel_MW"] > 0:
        M = valg["varmelager_MWh"]
        lagre.append(Lager("elkjel", M, 0.0, 0.5 * M, np.full(n, valg["elkjel_MW"]), np.zeros(n), eta, 1.0,
                           vplan["rest"], alternativ=gasskjel_pris if valg["gasskjel_MW"] > 0 else None))
    m = _kjor(n, fast_last, vaerstyrt, kjerne, vannk, termiske, lagre, tak, p1, kurver,
              tvunget=vplan["kraftvarme_el"])

    # Det elkjelen ikke dekket, tar gasskjelen; resten er mangel på fjernvarme
    elkjel = next((lg for lg in lagre if lg.navn == "elkjel"), None)
    udekket = np.asarray(elkjel.mangel_t) if elkjel else vplan["rest"].copy()
    varme_elkjel = vplan["rest"] - udekket
    varme_gasskjel = np.minimum(udekket, valg["gasskjel_MW"])
    varme_mangel = udekket - varme_gasskjel

    # --- Resultattabell ----------------------------------------------------
    res = pd.DataFrame(index=vaer.index)
    res["temperatur_C"] = fb["temperatur_C"]
    for k in ["el_husholdninger_MW", "el_tjenesteyting_MW", "el_industri_MW", "el_transport_MW",
              "fjernvarme_husholdninger_MW", "fjernvarme_tjenesteyting_MW", "ved_MW", "fossilt_drivstoff_MW"]:
        res[k] = fb[k]
    # Fleksibelt forbruk: det som ble kjøpt, pluss det som manglet (så forbruket er det som trengtes,
    # og mangelen en del av det, som for det faste forbruket)
    lm = m["lager_mangel"]
    if "bilbatterier" in m["lading"]:
        res["el_transport_MW"] = (res["el_transport_MW"] - fb["el_personbiler_MW"] + m["lading"]["bilbatterier"]
                                  + lm["bilbatterier"])
    if "ammoniakk" in m["lading"]:
        res["el_industri_MW"] = (res["el_industri_MW"] - fb.attrs["elektrolyse_MW"] + m["lading"]["ammoniakk"]
                                 + lm["ammoniakk"])
    res["el_fjernvarme_MW"] = el_fjv_fast + m["lading"].get("elkjel", np.zeros(n))
    res["el_totalt_MW"] = res[["el_husholdninger_MW", "el_tjenesteyting_MW", "el_industri_MW",
                               "el_transport_MW", "el_fjernvarme_MW"]].sum(axis=1)
    res["lading_batteri_MW"] = m["lading"].get("batteri", np.zeros(n))
    for navn in TEKNOLOGIER:
        if navn in m["prod"]:
            res[f"prod_{navn}_MW"] = m["prod"][navn]
    res["mangel_MW"] = m["mangel"]
    res["overskudd_tapt_MW"] = m["tapt"] + m["flomtap"]
    for navn in TEKNOLOGIER:  # tapt overskudd per kilde (vannkraft: vann som renner over)
        serie = m["flomtap"] if navn == "vannkraft" and vannk else m["tapt_per"].get(navn)
        if serie is not None and serie.sum() > 1e-6:
            res[f"tapt_{navn}_MW"] = serie
    res["pris_NOK_per_kWh"] = m["pris"]
    res["prissetter"] = [NAVN.get(p, p) for p in m["prissetter"]]
    if vannk:
        res["magasin_fyllingsgrad"] = m["magasin"] / vannk["M_maks"] if vannk["M_maks"] > 0 else 0.0
        res["magasin_normal"] = vannk["normal"]
        res["vannverdi_NOK_per_kWh"] = m["vannverdi"]
        res["vann_flomtap_MW"] = m["flomtap"]
    # Fjernvarme
    res["fjernvarmebehov_MW"] = vplan["behov"]
    for k, serie in [("avfall", vplan["avfall"]), ("datasenter", vplan["datasenter"]),
                     ("varmepumpe", vplan["varmepumpe"]), ("kjernekraft", vplan["kjernekraft"]),
                     ("kullkraft", vplan["kullkraft"]),
                     ("gasskraft", vplan["gasskraft"]), ("elkjel", varme_elkjel), ("gasskjel", varme_gasskjel)]:
        if serie.sum() > 1e-6:
            res[f"varme_{k}_MW"] = serie
    res["varme_mangel_MW"] = varme_mangel

    # Spillvarme: energien i brenselet som ikke blir strøm eller brukt fjernvarme (Carnot-modellen fra økt 2)
    tp = scen["termisk"]
    for navn in ["kjernekraft", "kullkraft", "gasskraft", "gassturbin", "avfall"]:
        kol = f"prod_{navn}_MW"
        if kol not in res:
            continue
        el = res[kol].values
        kond = varmekraft.virkningsgrader(tp, navn, False)
        kv = varmekraft.virkningsgrader(tp, navn, True)
        if navn == "avfall":  # kraftvarme hele tiden; varme som ikke trengs, går til spille
            spill = el * kv["tap"] / kv["strom"] + vplan["avfall_spillvarme"]
        else:
            el_kv = np.minimum(vplan["kraftvarme_el"].get(navn, np.zeros(n)), el)
            el_kond = el - el_kv
            spill = el_kond * (kond["spillvarme"] + kond["tap"]) / kond["strom"] + el_kv * kv["tap"] / kv["strom"]
        if spill.sum() > 1e-6:
            res[f"spillvarme_{navn}_MW"] = spill
    if fb["spillvarme_datasenter_MW"].sum() > 1e-6:
        cop = vplan["cop_datasenter"]
        brukt = vplan["datasenter"] * (cop - 1) / cop if cop else 0.0
        res["spillvarme_datasenter_MW"] = fb["spillvarme_datasenter_MW"].values - brukt
    spillkol = [c for c in res.columns if c.startswith("spillvarme_")]
    res["spillvarme_totalt_MW"] = res[spillkol].sum(axis=1) if spillkol else 0.0
    # Til energiregnskapet (årssummer i GWh)
    cop = vplan["cop_datasenter"]
    res.attrs["energi"] = {
        "el_fjernvarme": {"datasenter": vplan["el_datasenter"].sum() / 1000,
                          "varmepumpe": vplan["el_varmepumpe"].sum() / 1000,
                          "elkjel": m["lading"].get("elkjel", np.zeros(n)).sum() / 1000},
        "spillvarme_brukt_datasenter": float((vplan["datasenter"] * (cop - 1) / cop).sum()) / 1000 if cop else 0.0,
        "brensel_gasskjel": varme_gasskjel.sum() / prod["gasskjel"]["virkningsgrad"] / 1000,
        "vindenergi": vindenergi,
    }
    res.attrs["prod"] = prod
    for lg in lagre:
        kol = {"batteri": "batteri_ladenivaa", "bilbatterier": "bilbatterier_ladenivaa",
               "ammoniakk": "hydrogenlager_fylling", "elkjel": "varmelager_fylling"}[lg.navn]
        kap = lg.kapasitet or lg.E_maks
        res[kol] = np.asarray(lg.nivaa) / kap if kap > 0 else 0.0

    # --- Kostnader, inntekter og CO₂ per teknologi --------------------------
    pris = res["pris_NOK_per_kWh"].values
    oversikt = {}

    def legg_til(navn, MWh, inst, magasin_GWh=0.0, inntekt=None, ekstra_MNOK=0.0, co2=None):
        k = kostnader.kostnadsoversikt(prod, navn, MWh, inst, magasin_GWh)
        if inntekt is None:
            inntekt = float((pris * res[f"prod_{navn}_MW"].values).sum()) / 1000
        oversikt[navn] = {
            "navn": NAVN[navn], "installert_MW": inst, "produksjon_GWh": MWh / 1000,
            "aarskostnad_MNOK": k["total_MNOK_aar"] + ekstra_MNOK,
            "kapital_MNOK": k["kapital_MNOK_aar"], "fast_drift_MNOK": k["fast_drift_MNOK_aar"],
            "variabel_MNOK": k["variabel_MNOK_aar"] + ekstra_MNOK,
            "inntekt_MNOK": inntekt,
            "co2_tonn": MWh * kostnader.co2_g_per_kWh(prod, navn) / 1000 if co2 is None else co2,
        }

    for navn in ["vind_land", "havvind", "sol", "elvekraft", "vannkraft", "kullkraft", "gasskraft", "gassturbin"]:
        if prod[navn]["installert_MW"] > 0:
            MWh = res.get(f"prod_{navn}_MW", pd.Series(0.0)).sum()
            if f"prod_{navn}_MW" not in res:
                res[f"prod_{navn}_MW"] = 0.0
            mag = vannk["M_maks"] / 1000 if navn == "vannkraft" else 0.0
            ekstra, co2 = 0.0, None
            if navn in vplan["kraftvarme_el"]:
                # Strømmen som følger varmen, lages med lavere elektrisk virkningsgrad (mer brensel)
                faktor, _ = kraftvarme_virkningsgrader(scen, prod, navn)
                kv_MWh = vplan["kraftvarme_el"][navn].sum()
                marg = kostnader.marginalkostnad(prod, navn)
                ekstra = kv_MWh * (marg["brensel"] + marg["co2"]) * (faktor - 1) / 1000
                co2 = (MWh + kv_MWh * (faktor - 1)) * kostnader.co2_g_per_kWh(prod, navn) / 1000
            legg_til(navn, MWh, prod[navn]["installert_MW"], mag, ekstra_MNOK=ekstra, co2=co2)
            if navn in vplan["kraftvarme_el"]:
                oversikt[navn]["navn"] += " (kraftvarme)"

    # Anlegg som bare lager varme (ingen inntekt i strømmarkedet)
    varmeanlegg = [("varmepumpe_fjv", valg["varmepumpe_fjv_MW"], vplan["varmepumpe"], 0.0),
                   ("spillvarmepumpe", float(vplan["datasenter"].max()), vplan["datasenter"], 0.0),
                   ("elkjel", valg["elkjel_MW"], varme_elkjel, valg["varmelager_MWh"] / 1000),
                   ("gasskjel", valg["gasskjel_MW"], varme_gasskjel, 0.0)]
    for navn, inst, varme, lager_GWh in varmeanlegg:
        if inst > 0:
            MWh = float(varme.sum())
            k = kostnader.kostnadsoversikt(prod, navn, MWh, inst, lager_GWh)
            oversikt[navn] = {
                "navn": NAVN[navn], "installert_MW": inst, "produksjon_GWh": 0.0, "varme_GWh": MWh / 1000,
                "aarskostnad_MNOK": k["total_MNOK_aar"], "kapital_MNOK": k["kapital_MNOK_aar"],
                "fast_drift_MNOK": k["fast_drift_MNOK_aar"], "variabel_MNOK": k["variabel_MNOK_aar"],
                "inntekt_MNOK": 0.0, "co2_tonn": MWh * kostnader.co2_g_per_kWh(prod, navn) / 1000,
                "varme": True}
    if "sol_tak" in vaerstyrt:
        legg_til("sol_tak", res["prod_sol_tak_MW"].sum(), fb.attrs["sol_tak_MWp"])
    if kjerne is not None:
        inst = prod["kjernekraft"]["typer"][prod["kjernekraft"]["type"]]["effekt_per_enhet_MW"] * valg["kjernekraft_antall"]
        ekstra = 0.0
        if "kjernekraft" in vplan["kraftvarme_el"]:
            # Mer uran per kWh strøm når varmen tas ut ved høyere temperatur
            faktor, _ = kraftvarme_virkningsgrader(scen, prod, "kjernekraft")
            ekstra = (vplan["kraftvarme_el"]["kjernekraft"].sum() * prod["kjernekraft"]["variabel_NOK_per_kWh"]
                      * (faktor - 1) / 1000)
        legg_til("kjernekraft", res["prod_kjernekraft_MW"].sum(), inst, ekstra_MNOK=ekstra)
        if "kjernekraft" in vplan["kraftvarme_el"]:
            oversikt["kjernekraft"]["navn"] += " (kraftvarme)"
    if "avfall" in vaerstyrt:
        v = varmekraft.virkningsgrader(scen["termisk"], "avfall", True)
        MWh = res["prod_avfall_MW"].sum()
        co2 = MWh / v["strom"] * prod["brensel"]["avfall"]["co2_kg_per_kWh"]
        legg_til("avfall", MWh, avfall_MW, co2=co2)
    for lg in lagre:
        ut_MWh = res.get(f"prod_{lg.navn}_MW", pd.Series(0.0)).sum()
        inntekt = float((pris * (res[f"prod_{lg.navn}_MW"].values if f"prod_{lg.navn}_MW" in res else 0)
                         - pris * m["lading"][lg.navn]).sum()) / 1000
        if lg.navn == "batteri":
            legg_til("batteri", ut_MWh, valg["batteri_MW"], valg["batteri_MWh"] / 1000, inntekt)
        elif lg.navn == "bilbatterier":
            # Ingen investering (bilene finnes); kostnaden er ekstra slitasje
            if ut_MWh > 0:
                oversikt["bilbatterier"] = {
                    "navn": NAVN["bilbatterier"], "installert_MW": float(lg.utlade_MW.max()),
                    "produksjon_GWh": ut_MWh / 1000,
                    "aarskostnad_MNOK": ut_MWh * lg.slitasje / 1000, "kapital_MNOK": 0.0,
                    "fast_drift_MNOK": 0.0, "variabel_MNOK": ut_MWh * lg.slitasje / 1000,
                    "inntekt_MNOK": float((pris * res["prod_bilbatterier_MW"].values).sum()) / 1000,
                    "co2_tonn": 0.0}
        elif lg.navn == "elkjel":
            pass  # regnet med blant varmeanleggene over
        elif lg.navn == "ammoniakk":
            ekstra = (valg["ammoniakk_fleks"] - 1) * fb.attrs["elektrolyse_MW"]
            k = kostnader.kostnadsoversikt(prod, "ammoniakk", 0.0, ekstra, lg.E_maks / 1000)
            oversikt["ammoniakk"] = {
                "navn": NAVN["ammoniakk"], "installert_MW": ekstra, "produksjon_GWh": 0.0,
                "aarskostnad_MNOK": k["total_MNOK_aar"], "kapital_MNOK": k["kapital_MNOK_aar"],
                "fast_drift_MNOK": k["fast_drift_MNOK_aar"], "variabel_MNOK": 0.0,
                "inntekt_MNOK": 0.0, "co2_tonn": 0.0}

    res.attrs.update(
        oversikt=oversikt, pristak=tak, lading=lading, valg=copy.deepcopy(valg),
        sol_tak_MWp=fb.attrs["sol_tak_MWp"], kurver=Kurver(m["kurver"]) if m["kurver"] is not None else None,
        magasin_GWh=vannk["M_maks"] / 1000 if vannk else 0.0,
        lager={lg.navn: {"E_maks_MWh": lg.E_maks, "underskudd_MWh": lg.underskudd,
                         "lade_maks_MW": float(lg.lade_MW.max()), "utlade_maks_MW": float(lg.utlade_MW.max())}
               for lg in lagre},
        elektrolyse_MW=fb.attrs["elektrolyse_MW"], aar=vaer.index[0].year,
        cop_datasenter=vplan["cop_datasenter"],
        ammoniakk_tonn=a["tonn_per_aar"],
    )
    return res


# ===========================================================================
# Nøkkeltall
# ===========================================================================


def produksjonskolonner(res):
    return [f"prod_{n}_MW" for n in TEKNOLOGIER if f"prod_{n}_MW" in res]


def nokkeltall_system(res):
    o = res.attrs["oversikt"]
    forbruk_GWh = res["el_totalt_MW"].sum() / 1000
    kostnad = sum(v["aarskostnad_MNOK"] for v in o.values())
    prod_kol = produksjonskolonner(res)
    lagerkol = [f"prod_{n}_MW" for n in ("batteri", "bilbatterier") if f"prod_{n}_MW" in res]
    produsert = res[[k for k in prod_kol if k not in lagerkol]].sum().sum() / 1000
    fossil = sum(res[f"prod_{n}_MW"].sum() for n in TERMISKE if f"prod_{n}_MW" in res) / 1000
    mangel = res["mangel_MW"]
    t = {
        "Strømforbruk (GWh/år)": forbruk_GWh,
        "Høyeste forbruk, topplast (MW)": res["el_totalt_MW"].max(),
        "Timer med mangel på kraft": int((mangel > 0.01).sum()),
        "Største underskudd (MW)": mangel.max(),
        "Strøm som ikke ble levert (GWh)": mangel.sum() / 1000,
        "Produsert (GWh)": produsert,
    }
    for navn in TEKNOLOGIER:
        if f"prod_{navn}_MW" in res and navn not in ("batteri", "bilbatterier"):
            t[f"  – {NAVN[navn].lower()} (GWh)"] = res[f"prod_{navn}_MW"].sum() / 1000
    t["Overskudd som gikk tapt (GWh)"] = res["overskudd_tapt_MW"].sum() / 1000
    for navn in TEKNOLOGIER:
        if f"tapt_{navn}_MW" in res:
            tekst = "vann som rant over" if navn == "vannkraft" else f"fra {NAVN[navn].lower()}"
            t[f"  – {tekst} (GWh)"] = res[f"tapt_{navn}_MW"].sum() / 1000
    t["Fossil andel av produksjonen (%)"] = 100 * fossil / produsert if produsert else float("nan")
    if "magasin_fyllingsgrad" in res:
        t["Magasin (GWh)"] = res.attrs["magasin_GWh"]
        t["Laveste fyllingsgrad i magasinet (%)"] = 100 * res["magasin_fyllingsgrad"].min()
    for navn, tekst in [("batteri", "Batterier"), ("bilbatterier", "Bilbatterier")]:
        if f"prod_{navn}_MW" in res:
            t[f"{tekst}: levert (GWh)"] = res[f"prod_{navn}_MW"].sum() / 1000
            E = res.attrs["lager"][navn]["E_maks_MWh"]
            if E > 0:
                t[f"{tekst}: fulle sykluser per år"] = res[f"prod_{navn}_MW"].sum() / E
    if res.attrs["lager"].get("bilbatterier", {}).get("underskudd_MWh", 0) > 1:
        t["Bilbatterier: strøm som manglet til kjøring (MWh)"] = res.attrs["lager"]["bilbatterier"]["underskudd_MWh"]
    # Fjernvarme
    behov = res["fjernvarmebehov_MW"].sum() / 1000
    t["Fjernvarmebehov (GWh)"] = behov
    for k, tekst in VARMEKILDER.items():
        if f"varme_{k}_MW" in res:
            t[f"  – {tekst.lower()} (GWh)"] = res[f"varme_{k}_MW"].sum() / 1000
    vm = res["varme_mangel_MW"]
    t["Timer med mangel på fjernvarme"] = int((vm > 0.01).sum())
    t["Fjernvarme som ikke ble levert (GWh)"] = vm.sum() / 1000
    t["Strøm brukt til fjernvarme (GWh)"] = res["el_fjernvarme_MW"].sum() / 1000
    t["Spillvarme som går tapt (GWh)"] = res["spillvarme_totalt_MW"].sum() / 1000
    for k, tekst in SPILLVARMEKILDER.items():
        if f"spillvarme_{k}_MW" in res:
            t[f"  – spillvarme fra {tekst.lower()} (GWh)"] = res[f"spillvarme_{k}_MW"].sum() / 1000

    kraft = sum(v["aarskostnad_MNOK"] for v in o.values() if not v.get("varme"))
    varme = kostnad - kraft
    t["CO₂-utslipp (tonn/år)"] = sum(v["co2_tonn"] for v in o.values())
    t["Årskostnad, kraftverk og lagre (MNOK/år)"] = kraft
    t["Årskostnad, fjernvarmeanlegg (MNOK/år)"] = varme
    t["Samlet årskostnad (MNOK/år)"] = kostnad
    t["Kraftkostnad per kWh strøm (NOK/kWh)"] = kraft / forbruk_GWh if forbruk_GWh else float("nan")
    return t


def nokkeltall_marked(res):
    p = res["pris_NOK_per_kWh"]
    last = res["el_totalt_MW"] + res["lading_batteri_MW"]
    tak = res.attrs["pristak"]
    t = {
        "Snittpris over året (NOK/kWh)": p.mean(),
        "Snittpris for forbrukerne (NOK/kWh)": float((p * last).sum() / last.sum()),
        "Høyeste pris (NOK/kWh)": p.max(),
        "Laveste pris (NOK/kWh)": p.min(),
        "Timer med pristak (mangel)": int((p >= tak - 1e-9).sum()),
        "Timer med nesten gratis strøm (under 5 øre)": int((p < 0.05).sum()),
        "Forbrukernes strømregning (MNOK/år)": float((p * res["el_totalt_MW"]).sum()) / 1000,
    }
    for navn, o in res.attrs["oversikt"].items():
        if o["produksjon_GWh"] > 0 and navn not in ("batteri", "bilbatterier", "ammoniakk"):
            t[f"{o['navn']}: oppnådd pris (NOK/kWh)"] = o["inntekt_MNOK"] / o["produksjon_GWh"]
    return t


def test_alle_aar(scen, fp, valg, fremdrift=None):
    """Kjører systemet for alle værårene. Returnerer en tabell med ett år per rad."""
    rader = []
    for aar in klima.tilgjengelige_aar():
        if fremdrift:
            fremdrift(aar)
        rader.append(test_ett_aar(scen, fp, valg, aar))
    return tabell_alle_aar(rader)


def tabell_alle_aar(rader):
    return pd.DataFrame(rader).set_index("aar")


def test_ett_aar(scen, fp, valg, aar):
    """Én rad i test_alle_aar (egen funksjon, så nettappen kan vise fremdriften)."""
    r = simuler(scen, fp, valg, klima.hent_vaeraar(aar))
    return {
        "aar": aar,
        "timer_mangel": int((r["mangel_MW"] > 0.01).sum()),
        "timer_varmemangel": int((r["varme_mangel_MW"] > 0.01).sum()),
        "ikke_levert_GWh": r["mangel_MW"].sum() / 1000,
        "storste_underskudd_MW": r["mangel_MW"].max(),
        "laveste_magasin": 100 * r["magasin_fyllingsgrad"].min() if "magasin_fyllingsgrad" in r else np.nan,
        "snittpris": r["pris_NOK_per_kWh"].mean(),
        "tapt_GWh": r["overskudd_tapt_MW"].sum() / 1000,
        "co2_tonn": sum(v["co2_tonn"] for v in r.attrs["oversikt"].values()),
        "kostnad_MNOK": sum(v["aarskostnad_MNOK"] for v in r.attrs["oversikt"].values()),
    }
