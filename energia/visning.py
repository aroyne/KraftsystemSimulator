"""Visning av resultater uten widgets: tallformat, nøkkeltallstabell og CSV-metadata.

Brukes både av notebookpanelene (paneler.py) og nettappene (apper/).
"""

import numpy as np


def tall(x, desimaler=None):
    """Norsk tallformat: mellomrom som tusenskille, komma som desimaltegn."""
    if isinstance(x, str):
        return x
    if isinstance(x, (int, np.integer)):
        return f"{x:,d}".replace(",", " ")
    if x != x:  # NaN
        return "–"
    if desimaler is None:
        desimaler = 0 if abs(x) >= 100 else 1
    return f"{x:,.{desimaler}f}".replace(",", " ").replace(".", ",")


def tabell_html(na, fo, info=""):
    """Tabell med nøkkeltall, med forrige kjøring og endring i prosent."""
    rader = []
    for k, v in na.items():
        des = 2 if "NOK/kWh" in k else None
        gammel = fo.get(k)
        endring = ""
        if not isinstance(v, str) and gammel is not None and gammel == gammel and abs(gammel) > 1e-9:
            pst = 100 * (v - gammel) / abs(gammel)
            if abs(pst) >= 0.05:
                endring = f"{pst:+.1f} %".replace(".", ",")
        fet = "font-weight:600" if not k.startswith("  ") else "color:#52514e"
        rader.append(
            f"<tr><td style='text-align:left;padding-right:16px;{fet}'>{k.strip()}</td>"
            f"<td style='text-align:right;{fet}'>{tall(v, des)}</td>"
            f"<td style='text-align:right;color:#9a9893'>"
            f"{tall(gammel, des) if gammel is not None else ''}</td>"
            f"<td style='text-align:right'>{endring}</td></tr>"
        )
    return (
        f"<p style='color:#52514e;margin:4px 0'>{info}</p>"
        "<table style='border-collapse:collapse;min-width:560px'>"
        "<tr style='border-bottom:1px solid #ccc'><th style='text-align:left'>Nøkkeltall</th>"
        "<th style='text-align:right'>Denne kjøringen</th>"
        "<th style='text-align:right;color:#9a9893'>Forrige</th>"
        "<th style='text-align:right'>Endring</th></tr>" + "".join(rader) + "</table>"
    )


def verdi(x):
    if isinstance(x, bool):
        return "ja" if x else "nei"
    if isinstance(x, float):
        return f"{x:.4g}"
    return str(x)


def endringer(ny, basis, prefiks=""):
    """Linjer med forutsetninger som er endret fra basis: «sti = ny verdi (basis: gammel)»."""
    if isinstance(ny, dict):
        ut = []
        for k, v in ny.items():
            b = basis.get(k) if isinstance(basis, dict) else None
            ut += endringer(v, b, f"{prefiks}.{k}" if prefiks else str(k))
        return ut
    tall = (int, float, np.integer, np.floating)
    if isinstance(ny, tall) and isinstance(basis, tall) and not isinstance(ny, bool):
        if abs(float(ny) - float(basis)) <= 1e-9 * max(1.0, abs(float(basis))):
            return []
    elif ny == basis:
        return []
    return [f"  {prefiks} = {verdi(ny)}  (basis: {verdi(basis) if basis is not None else '–'})"]


def metadata(beskrivelse, aar, endringer):
    """Linjene øverst i CSV-filen."""
    from datetime import datetime
    linjer = [f"Energia-simulatoren (FYS1030, UiO): {beskrivelse}",
              f"Laget {datetime.now():%d.%m.%Y kl. %H:%M}",
              f"Værår {aar} (værdata fra Meteorologisk institutt: Landvik og Ørland)"]
    if endringer:
        linjer.append("Forutsetninger som er endret fra basisscenarioet (scenario/energia_basis.yaml):")
        linjer += endringer
        linjer.append("Alt annet er som i basisscenarioet.")
    else:
        linjer.append("Alle forutsetninger er som i basisscenarioet (scenario/energia_basis.yaml).")
    linjer.append("Hver rad er én time; tall i MW er derfor også MWh den timen.")
    return linjer
