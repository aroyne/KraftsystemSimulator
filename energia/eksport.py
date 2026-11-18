"""Lagring av resultater som CSV-filer.

To formater:
  - "excel": semikolon og desimalkomma, slik norsk Excel forventer
  - "standard": komma og desimalpunktum (Python, R, internasjonal Excel)
"""

import base64
from pathlib import Path

UTDATAMAPPE = Path(__file__).resolve().parent.parent / "utdata"


def til_csv_tekst(res, format="excel"):
    tabell = res.copy()
    tabell.index = tabell.index.strftime("%Y-%m-%d %H:%M")
    tabell.index.name = "tid"
    if format == "excel":
        return tabell.to_csv(sep=";", decimal=",", float_format="%.3f")
    return tabell.to_csv(float_format="%.3f")


def lagre_csv(res, filnavn, format="excel"):
    """Lagrer i mappen utdata/ og returnerer filstien."""
    UTDATAMAPPE.mkdir(exist_ok=True)
    sti = UTDATAMAPPE / filnavn
    # utf-8 med BOM gjør at Excel viser æ, ø og å riktig
    sti.write_text(til_csv_tekst(res, format), encoding="utf-8-sig")
    return sti


def nedlastingslenke(res, filnavn, tekst, format="excel"):
    """HTML-lenke som laster ned CSV-filen direkte i nettleseren."""
    data = ("﻿" + til_csv_tekst(res, format)).encode("utf-8")
    b64 = base64.b64encode(data).decode("ascii")
    return (
        f'<a download="{filnavn}" href="data:text/csv;base64,{b64}" '
        f'style="display:inline-block;padding:6px 14px;margin-right:8px;border-radius:4px;'
        f'background:#2a78d6;color:white;text-decoration:none;font-weight:600">{tekst}</a>'
    )
