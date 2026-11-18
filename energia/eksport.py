"""Lagring av resultater som CSV-filer.

To formater:
  - "excel": semikolon og desimalkomma, slik norsk Excel forventer
  - "standard": komma og desimalpunktum (Python, R, internasjonal Excel)

Øverst i filen står forutsetningene som kommentarlinjer som begynner med #.
I Python: pd.read_csv(fil, comment="#") (standardformat) eller
pd.read_csv(fil, sep=";", decimal=",", comment="#") (Excel-format).
"""

import base64
from pathlib import Path

UTDATAMAPPE = Path(__file__).resolve().parent.parent / "utdata"
BOM = "﻿"  # gjør at Excel viser æ, ø og å riktig


def til_csv_tekst(res, format="excel", metadata=None):
    """CSV-tekst. metadata: liste med linjer som skrives øverst som kommentarer (#)."""
    tabell = res.copy()
    tabell.index = tabell.index.strftime("%Y-%m-%d %H:%M")
    tabell.index.name = "tid"
    hode = "".join(f"# {linje}\n" for linje in (metadata or []))
    if format == "excel":
        return hode + tabell.to_csv(sep=";", decimal=",", float_format="%.3f")
    return hode + tabell.to_csv(float_format="%.3f")


def lagre_csv(res, filnavn, format="excel", metadata=None):
    """Lagrer i mappen utdata/ og returnerer filstien."""
    UTDATAMAPPE.mkdir(exist_ok=True)
    sti = UTDATAMAPPE / filnavn
    sti.write_text(til_csv_tekst(res, format, metadata), encoding="utf-8-sig")
    return sti


def nedlastingslenke(res, filnavn, tekst, format="excel", metadata=None):
    """HTML-lenke som laster ned CSV-filen direkte i nettleseren."""
    data = (BOM + til_csv_tekst(res, format, metadata)).encode("utf-8")
    b64 = base64.b64encode(data).decode("ascii")
    return (
        f'<a download="{filnavn}" href="data:text/csv;base64,{b64}" '
        f'style="display:inline-block;padding:6px 14px;margin-right:8px;border-radius:4px;'
        f'background:#2a78d6;color:white;text-decoration:none;font-weight:600">{tekst}</a>'
    )
