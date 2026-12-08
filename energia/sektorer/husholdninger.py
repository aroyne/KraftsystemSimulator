"""
Energibruk i husholdningene på Energia, time for time.

Modellen har tre deler:

1. Romoppvarming. Varmetapet fra en bolig er proporsjonalt med forskjellen
   mellom inne- og utetemperatur:
       varmebehov = varmetapstall × areal × (T_inne − T_ute) − internt varmetilskudd
   Internt varmetilskudd er varme fra mennesker, apparater og sol. Utetemperaturen
   glattes, fordi bygningen bruker tid på å kjøles ned (termisk treghet).
   Varmebehovet dekkes av panelovner, varmepumper, fjernvarme og ved.
   En varmepumpe leverer varmen Q med strømmen Q/COP; resten, Q − Q/COP, er
   omgivelsesvarme hentet fra lufta eller berget.

2. Varmtvann. Energien som trengs for å varme kaldt vann til 60 °C:
       energi = volum × tetthet × spesifikk varmekapasitet × temperaturøkning
   Dekkes av elektrisk bereder (med eller uten varmepumpe), bergvarme eller fjernvarme.
   Elektriske beredere har i tillegg et varmetap fra tanken.

3. El-spesifikt forbruk: lys, hvitevarer, elektronikk og matlaging.

Alle resultater er gjennomsnittlig effekt i hver time, i megawatt (MW).
Siden hver rad er én time, er tallet i MW også energien i megawattimer (MWh).
"""

import numpy as np
import pandas as pd

from energia import varmepumpe
from energia.produksjon import sol

VANN_VARMEKAPASITET_kWh_per_liter_K = 4.186 / 3600  # 4,186 kJ/(kg·K), 1 liter ≈ 1 kg

KOLONNER = {
    "el_oppvarming_MW": "Strøm til romoppvarming",
    "el_varmtvann_MW": "Strøm til varmtvann",
    "el_spesifikt_MW": "Strøm til lys og apparater",
    "el_totalt_MW": "Strømforbruk totalt",
    "varmebehov_rom_MW": "Varmebehov, romoppvarming",
    "varmebehov_varmtvann_MW": "Varmebehov, varmtvann",
    "fjernvarme_MW": "Fjernvarme levert",
    "ved_MW": "Ved (brenselsenergi)",
    "rom_panelovn_MW": "Romoppvarming: panelovner (og tillegg til luft-luft)",
    "rom_luft_luft_MW": "Romoppvarming: luft-luft-varmepumper",
    "rom_bergvarme_MW": "Romoppvarming: bergvarme",
    "rom_fjernvarme_MW": "Romoppvarming: fjernvarme",
    "rom_ved_MW": "Romoppvarming: ved (varme i rommet)",
    "vv_bereder_MW": "Varmtvann: elektrisk bereder",
    "vv_varmepumpebereder_MW": "Varmtvann: bereder med varmepumpe",
    "vv_bergvarme_MW": "Varmtvann: bergvarme",
    "vv_fjernvarme_MW": "Varmtvann: fjernvarme",
    "beredertap_MW": "Varmetap fra berederne",
    "el_luft_luft_MW": "Strøm til luft-luft-varmepumpene",
    "el_bergvarme_MW": "Strøm til bergvarme (rom og varmtvann)",
    "el_bereder_MW": "Strøm til elektriske beredere (med tap)",
    "el_varmepumpebereder_MW": "Strøm til beredere med varmepumpe (med tap)",
    "sol_tak_MW": "Solproduksjon på takene",
    "egenforbruk_sol_MW": "Solstrøm brukt i boligene",
    "overskudd_sol_MW": "Solstrøm sendt ut på nettet",
    "el_fra_nettet_MW": "Strøm hentet fra nettet",
}


def _normaliser(andeler):
    """Skalerer andeler slik at de summerer til 1."""
    total = sum(andeler.values())
    if total <= 0:
        raise ValueError("Andelene må ha en positiv sum.")
    return {k: v / total for k, v in andeler.items()}


def _dognprofil(tid, profiler):
    """Relativ verdi for hver time, ut fra klokkeslett og hverdag/helg."""
    def skaler(liste):
        a = np.asarray(liste, dtype=float)
        return a / a.mean()

    time = tid.hour.values
    if "alle" in profiler:
        return skaler(profiler["alle"])[time]
    helg = tid.dayofweek.values >= 5
    return np.where(helg, skaler(profiler["helg"])[time], skaler(profiler["hverdag"])[time])


def boligmasse(p):
    """Antall boliger, oppvarmet areal og samlet varmetapstall (W/K)."""
    antall = p["innbyggere"] / p["personer_per_bolig"]
    andeler = _normaliser({k: v["andel"] for k, v in p["boligtyper"].items()})
    varmetapstall = p["isolasjonsstandarder"][p["isolasjon"]]["varmetapstall_W_per_m2K"]

    areal = sum(antall * andeler[k] * v["areal_m2"] for k, v in p["boligtyper"].items())
    varmetap_W_per_K = sum(
        antall * andeler[k] * v["areal_m2"] * v["formfaktor"] * varmetapstall
        for k, v in p["boligtyper"].items()
    )
    return {"antall_boliger": antall, "areal_m2": areal, "varmetap_W_per_K": varmetap_W_per_K}


def beregn(p, vaer, sol_tak=None, vp=None):
    """Beregner husholdningenes energibruk for hver time i et værår.

    p:       husholdningsdelen av scenarioet (scenario["husholdninger"])
    vaer:    tabell fra klima.hent_vaeraar()
    sol_tak: tekniske forutsetninger for solceller (scenario["produksjon"]["sol_tak"]);
             trengs bare hvis p["solceller"]["andel_boliger"] > 0
    vp:      varmepumpeforutsetninger (scenario["varmepumper"]); basis hvis ikke oppgitt

    Returnerer en tabell med én rad per time og kolonnene i KOLONNER (MW),
    pluss utetemperaturen.
    """
    tid = vaer.index
    T_ute = vaer["temperatur_C"]
    bolig = boligmasse(p)
    antall = bolig["antall_boliger"]

    # --- 1. Romoppvarming ----------------------------------------------------
    tau = p["termisk_tidskonstant_timer"]
    T_glattet = T_ute.ewm(alpha=1 - np.exp(-1 / tau)).mean()
    varmetilskudd_W = p["internt_varmetilskudd_W_per_m2"] * bolig["areal_m2"]
    varme_rom_W = bolig["varmetap_W_per_K"] * (p["innetemperatur_C"] - T_glattet) - varmetilskudd_W
    varme_rom_MW = varme_rom_W.clip(lower=0) / 1e6
    varme_rom_MW = varme_rom_MW * _dognprofil(tid, p["profiler"]["oppvarming"])

    andel = _normaliser(p["oppvarming"])
    if vp is None:
        from energia import scenario
        vp = scenario.last_scenario()["varmepumper"]
    cop_ll = varmepumpe.cop(p["luft_luft_varmepumpe"]["type"], vp, vaer)
    cop_berg = varmepumpe.cop(p["bergvarme"]["type"], vp, vaer)
    cop_berg_vv = varmepumpe.cop(p["bergvarme"]["type"], vp, vaer, p["bergvarme"]["turtemperatur_varmtvann_C"])
    dekning = p["luft_luft_varmepumpe"]["dekningsgrad"]
    # Varmen fra hver løsning. Det luft-luft-varmepumpen ikke dekker, tar panelovner.
    rom = {
        "panelovn": varme_rom_MW * (andel["panelovn"] + andel["luft_luft_varmepumpe"] * (1 - dekning)),
        "luft_luft": varme_rom_MW * andel["luft_luft_varmepumpe"] * dekning,
        "bergvarme": varme_rom_MW * andel["bergvarme"],
        "fjernvarme": varme_rom_MW * andel["fjernvarme"],
        "ved": varme_rom_MW * andel["ved"],
    }
    el_luft_luft = rom["luft_luft"] / cop_ll
    el_oppvarming = rom["panelovn"] + el_luft_luft + rom["bergvarme"] / cop_berg
    fjernvarme = rom["fjernvarme"]
    ved = rom["ved"] / p["ved"]["virkningsgrad"]

    # --- 2. Varmtvann --------------------------------------------------------
    v = p["varmtvann"]
    dag = tid.dayofyear.values
    T_inn = v["innlopsvann_snitt_C"] + v["innlopsvann_amplitude_C"] * np.sin(
        2 * np.pi * (dag - 150) / 365
    )
    kWh_per_person_dogn = (
        v["liter_per_person_dogn"] * VANN_VARMEKAPASITET_kWh_per_liter_K * (v["temperatur_C"] - T_inn)
    )
    varme_vv_MW = (
        p["innbyggere"] * kWh_per_person_dogn / 24 / 1000 * _dognprofil(tid, p["profiler"]["varmtvann"])
    )
    andel_bereder = 1 - andel["fjernvarme"] - andel["bergvarme"]
    andel_vpb = v.get("andel_varmepumpebereder", 0.0)
    vpb = v.get("varmepumpebereder", {"kildetemperatur_C": 15, "turtemperatur_C": 55, "carnot_andel": 0.35})
    cop_vpb = float(np.clip(vpb["carnot_andel"] * varmepumpe.carnot_cop(vpb["kildetemperatur_C"],
                                                                       vpb["turtemperatur_C"]),
                            vp["cop_min"], vp["cop_maks"]))
    beredertap_MW = np.full(len(tid), antall * andel_bereder * v["beredertap_kWh_per_dogn"] / 24 / 1000)
    vv = {
        "bereder": varme_vv_MW * andel_bereder * (1 - andel_vpb),
        "varmepumpebereder": varme_vv_MW * andel_bereder * andel_vpb,
        "bergvarme": varme_vv_MW * andel["bergvarme"],
        "fjernvarme": varme_vv_MW * andel["fjernvarme"],
    }
    # Varmetapet fra tanken dekkes av det som varmer vannet (elkolbe eller varmepumpe)
    el_bereder = vv["bereder"] + beredertap_MW * (1 - andel_vpb)
    el_vpb = (vv["varmepumpebereder"] + beredertap_MW * andel_vpb) / cop_vpb
    el_berg = rom["bergvarme"] / cop_berg + vv["bergvarme"] / cop_berg_vv
    el_varmtvann = el_bereder + el_vpb + vv["bergvarme"] / cop_berg_vv
    fjernvarme = fjernvarme + vv["fjernvarme"]

    # --- 3. El-spesifikt -----------------------------------------------------
    e = p["el_spesifikt"]
    sesong = 1 + e["sesongvariasjon"] * np.cos(2 * np.pi * (dag - 355) / 365)
    form = sesong * _dognprofil(tid, p["profiler"]["el_spesifikt"])
    aarsforbruk_MWh = antall * e["kWh_per_bolig_aar"] / 1000
    el_spesifikt = aarsforbruk_MWh * form / form.sum()

    resultat = pd.DataFrame(
        {
            "temperatur_C": T_ute,
            "el_oppvarming_MW": el_oppvarming,
            "el_varmtvann_MW": el_varmtvann,
            "el_spesifikt_MW": el_spesifikt,
            "varmebehov_rom_MW": varme_rom_MW,
            "varmebehov_varmtvann_MW": varme_vv_MW,
            "fjernvarme_MW": fjernvarme,
            "ved_MW": ved,
            **{f"rom_{k}_MW": s for k, s in rom.items()},
            **{f"vv_{k}_MW": s for k, s in vv.items()},
            "beredertap_MW": beredertap_MW,
            "el_luft_luft_MW": el_luft_luft,
            "el_bergvarme_MW": el_berg,
            "el_bereder_MW": el_bereder,
            "el_varmepumpebereder_MW": el_vpb,
        },
        index=tid,
    )
    resultat["el_totalt_MW"] = resultat[["el_oppvarming_MW", "el_varmtvann_MW", "el_spesifikt_MW"]].sum(
        axis=1
    )

    # --- 4. Solceller på taket -------------------------------------------------
    # Regnet samlet for alle boligene: overskudd i ett hus kan brukes av naboen.
    andel_sol = p.get("solceller", {}).get("andel_boliger", 0.0)
    sol_MWp = 0.0
    sol_MW = np.zeros(len(tid))
    if andel_sol > 0:
        if sol_tak is None:
            raise ValueError("Solceller krever tekniske forutsetninger (sol_tak).")
        sol_MWp = sol.installert_paa_tak_MW(sol_tak, sol.takflater(p), andel_sol)
        per_MWp, _ = sol.tak_per_MWp(sol_tak, vaer)
        sol_MW = per_MWp.values * sol_MWp
    resultat["sol_tak_MW"] = sol_MW
    resultat["egenforbruk_sol_MW"] = np.minimum(resultat["el_totalt_MW"], sol_MW)
    resultat["overskudd_sol_MW"] = sol_MW - resultat["egenforbruk_sol_MW"]
    resultat["el_fra_nettet_MW"] = resultat["el_totalt_MW"] - resultat["egenforbruk_sol_MW"]

    resultat["cop_luft_luft"] = cop_ll
    resultat["cop_bergvarme"] = cop_berg
    resultat.attrs["cop_varmepumpebereder"] = cop_vpb
    resultat.attrs.update(bolig)
    resultat.attrs["sol_MWp"] = sol_MWp
    resultat.attrs["innbyggere"] = p["innbyggere"]
    return resultat


def nokkeltall(res):
    """De viktigste tallene for et simulert år, som en ordbok."""
    topp_tid = res["el_totalt_MW"].idxmax()
    el_GWh = res["el_totalt_MW"].sum() / 1000
    sol_GWh = res["sol_tak_MW"].sum() / 1000
    return {
        "Strømforbruk (GWh/år)": el_GWh,
        "  – romoppvarming (GWh)": res["el_oppvarming_MW"].sum() / 1000,
        "  – varmtvann (GWh)": res["el_varmtvann_MW"].sum() / 1000,
        "  – lys og apparater (GWh)": res["el_spesifikt_MW"].sum() / 1000,
        "Høyeste timeforbruk, topplast (MW)": res["el_totalt_MW"].max(),
        "Tidspunkt for topplast": topp_tid.strftime("%d.%m. kl. %H"),
        "Utetemperatur ved topplast (°C)": res.loc[topp_tid, "temperatur_C"],
        "Strøm per bolig (kWh/år)": el_GWh * 1e6 / res.attrs["antall_boliger"],
        "Strøm per person (kWh/år)": el_GWh * 1e6 / res.attrs["innbyggere"],
        "Varmebehov, romoppvarming (GWh)": res["varmebehov_rom_MW"].sum() / 1000,
        "Fjernvarme (GWh)": res["fjernvarme_MW"].sum() / 1000,
        "Ved (GWh)": res["ved_MW"].sum() / 1000,
        "Solceller på tak (MWp)": res.attrs["sol_MWp"],
        "Solproduksjon (GWh)": sol_GWh,
        "  – brukt i boligene (%)": 100 * res["egenforbruk_sol_MW"].sum() / 1000 / sol_GWh
        if sol_GWh > 0 else float("nan"),
        "Strøm hentet fra nettet (GWh)": res["el_fra_nettet_MW"].sum() / 1000,
        "Høyeste uttak fra nettet (MW)": res["el_fra_nettet_MW"].max(),
    }
