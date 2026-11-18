"""
Kostnader for kraftproduksjon.

Årskostnad: investeringen fordeles over levetiden som et fast årlig beløp
(annuitet, som et huslån), pluss faste driftskostnader:

    årskostnad = investering × annuitetsfaktor + fast drift
    annuitetsfaktor = r / (1 − (1 + r)^−n),   r = rente, n = levetid i år

Marginalkostnad: hva det koster å produsere én kWh til, når kraftverket først
står der. Det er dette som bestemmer rekkefølgen i kraftmarkedet (merit order):

    marginalkostnad = variabel drift + brenselspris / virkningsgrad
                      + CO₂-pris × utslipp per kWh brensel / virkningsgrad

Produksjonskostnad per kWh (LCOE): alle kostnader i et år delt på produksjonen.
"""


def annuitetsfaktor(rente, levetid_aar):
    if rente == 0:
        return 1 / levetid_aar
    return rente / (1 - (1 + rente) ** -levetid_aar)


def parametre(prod, navn):
    """Kostnadsparametrene for en teknologi (kjernekraft har dem per reaktortype)."""
    p = dict(prod[navn])
    if navn == "kjernekraft":
        p.update(p["typer"][p["type"]])
    return p


def marginalkostnad(prod, navn):
    """Marginalkostnad i NOK/kWh, fordelt på drift, brensel og CO₂."""
    p = parametre(prod, navn)
    deler = {"drift": p.get("variabel_NOK_per_kWh", 0.0), "brensel": 0.0, "co2": 0.0}
    if "brensel" in p:
        b = prod["brensel"][p["brensel"]]
        deler["brensel"] = b["pris_NOK_per_kWh"] / p["virkningsgrad"]
        tonn_per_kWh = b["co2_kg_per_kWh"] / p["virkningsgrad"] / 1000
        deler["co2"] = prod["co2_pris_NOK_per_tonn"] * tonn_per_kWh
    return deler


def co2_g_per_kWh(prod, navn):
    """Utslipp per kWh strøm (gram)."""
    p = parametre(prod, navn)
    if "brensel" not in p:
        return 0.0
    return prod["brensel"][p["brensel"]]["co2_kg_per_kWh"] / p["virkningsgrad"] * 1000


def aarskostnad(prod, navn, installert_MW, magasin_GWh=0.0):
    """Faste kostnader per år (MNOK), fordelt på kapital og fast drift."""
    p = parametre(prod, navn)
    investering = installert_MW * p["investering_MNOK_per_MW"]
    investering += magasin_GWh * p.get("investering_MNOK_per_GWh_magasin", 0.0)
    return {
        "investering_MNOK": investering,
        "kapital_MNOK_aar": investering * annuitetsfaktor(prod["rente"], p["levetid_aar"]),
        "fast_drift_MNOK_aar": installert_MW * p["fast_drift_MNOK_per_MW_aar"],
    }


def kostnadsoversikt(prod, navn, produksjon_MWh, installert_MW, magasin_GWh=0.0):
    """Alle kostnader for ett år, og kostnad per kWh fordelt på årsak."""
    fast = aarskostnad(prod, navn, installert_MW, magasin_GWh)
    marg = marginalkostnad(prod, navn)
    kWh = produksjon_MWh * 1000
    per_kWh = {}
    if kWh > 0:
        per_kWh = {
            "kapital": fast["kapital_MNOK_aar"] * 1e6 / kWh,
            "fast drift": fast["fast_drift_MNOK_aar"] * 1e6 / kWh,
            "variabel drift": marg["drift"],
            "brensel": marg["brensel"],
            "CO₂": marg["co2"],
        }
    variabel_MNOK = kWh * sum(marg.values()) / 1e6
    return {
        **fast,
        "variabel_MNOK_aar": variabel_MNOK,
        "total_MNOK_aar": fast["kapital_MNOK_aar"] + fast["fast_drift_MNOK_aar"] + variabel_MNOK,
        "marginalkostnad_NOK_per_kWh": sum(marg.values()),
        "per_kWh": per_kWh,
        "LCOE_NOK_per_kWh": sum(per_kWh.values()) if per_kWh else float("nan"),
    }
