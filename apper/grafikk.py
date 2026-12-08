"""Felles for nettappene (Energia og solcelleappen): figurer, «Slik regner modellen» og stil.

Avhenger ikke av modellen for Energia, så små apper kan bruke den uten værdataene.
"""

import base64
import html
import io
import re
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from markdown_it import MarkdownIt
from shiny import ui

# ===========================================================================
# Tekst i figurene uten FreeType
# ===========================================================================
# I nettleseren kjører matplotlib som WebAssembly. Safari kompilerer koden om når den er
# brukt en stund, og da gikk det galt med FreeType (skriftkoden i matplotlib): teksten
# forsvant fra figurene etter noen bytter mellom plottfanene, eller fikk for lite plass,
# så y-aksen ble kuttet. (Jf. WebKit-feil 210105, skrift i WebAssembly.)
# Derfor brukes ikke FreeType i appene:
#   - teksten tegnes av nettleseren (svg.fonttype = "none"), i Helvetica/Arial,
#   - matplotlib måler teksten med bokstavbreddene for Helvetica (AFM-filer i ren tekst),
#     slik at det blir satt av riktig plass til den.
# Notebookene berøres ikke; de bruker FreeType som vanlig.

from matplotlib import _afm, cbook
from matplotlib.backends.backend_agg import RendererAgg
from matplotlib.backends.backend_svg import RendererSVG


def _les_afm(fil):
    with cbook._get_data_path("fonts", "afm", fil).open("rb") as f:
        return _afm.AFM(f)


_HELVETICA = {"normal": _les_afm("phvr8a.afm"), "bold": _les_afm("phvb8a.afm")}
# Skriftlisten matplotlib skriver i SVG-en (som «font-family: …» eller til slutt i «font: …»,
# avhengig av versjon) byttes ut med skriften teksten er målt med.
_FONTFAMILIE = "Helvetica, Arial, 'Liberation Sans', sans-serif"
_FONTFAMILIE_SVG = re.compile(r"'DejaVu Sans'[^;\"]*")


def _tekststorrelse(self, s, prop, ismath):
    """Bredde, høyde og nedre del (descent) av teksten, med bokstavbreddene for Helvetica."""
    vekt = prop.get_weight()
    fet = vekt in ("bold", "heavy", "black", "extra bold", "semibold", "demibold") or \
        (isinstance(vekt, (int, float)) and vekt >= 600)
    font = _HELVETICA["bold" if fet else "normal"]
    _, _, w, h, d = font.get_str_bbox_and_descent(s)
    skala = self.points_to_pixels(prop.get_size_in_points()) / 1000
    return w * skala, h * skala, d * skala


RendererAgg.get_text_width_height_descent = _tekststorrelse   # brukes av tight_layout()
RendererSVG.get_text_width_height_descent = _tekststorrelse   # brukes når SVG-en lages

REPO = "https://github.com/aroyne/KraftsystemSimulator"


# ===========================================================================
# «Slik regner modellen»: teksten ligger i tekst/*.md
# ===========================================================================
# Hver fil har ett eller flere avsnitt som begynner med «## Tittel». Hvert avsnitt vises
# som en sammenleggbar boks under plottet.


def _tekstmappe():
    her = Path(__file__).resolve().parent
    for mappe in (her / "tekst", her.parent / "tekst"):   # ferdigbygd app / lokalt
        if mappe.exists():
            return mappe
    raise FileNotFoundError("Finner ikke tekst/")


def forklaringer(fil):
    """Avsnittene i tekst/fil.md: liste med (tittel, markdown)."""
    tekst = (_tekstmappe() / f"{fil}.md").read_text(encoding="utf-8")
    deler = re.split(r"^## (.+)$", tekst, flags=re.M)
    return [(deler[i].strip(), deler[i + 1].strip()) for i in range(1, len(deler), 2)]


_MD = MarkdownIt("commonmark").enable("table")


def _markdown(tekst):
    """Markdown til HTML. Formlene ($…$ og $$…$$) holdes utenfor og tegnes av KaTeX."""
    formler = []

    def ta_vare(m):
        formler.append(m.group(0))
        return f"FORMEL{len(formler) - 1}X"

    tekst = re.sub(r"\$\$.+?\$\$|\$[^$\n]+?\$", ta_vare, tekst, flags=re.S)
    tekst = tekst.replace("`scenario/energia_basis.yaml`",
                          f"[`scenario/energia_basis.yaml`]({REPO}/blob/main/scenario/energia_basis.yaml)")
    ut = _MD.render(tekst).replace("<a href=", "<a target='_blank' href=")
    return re.sub(r"FORMEL(\d+)X", lambda m: html.escape(formler[int(m.group(1))]), ut)


def forklaring_ui(sek):
    deler = []
    for kilde in sek.forklaring:
        fil, *treff = (kilde,) if isinstance(kilde, str) else kilde
        deler += [(t, x) for t, x in forklaringer(fil) if not treff or t.startswith(treff[0])]
    if not deler:
        return None
    return ui.div(
        *[ui.tags.details(ui.tags.summary(tittel), ui.HTML(_markdown(tekst)), class_="forklaring")
          for tittel, tekst in deler],
        class_="mt-3",
    )


# ===========================================================================
# Figurer
# ===========================================================================


def svg_bilde(fig, alt="", maks_bredde=900):
    """Figuren som SVG i sin egen størrelse (som i matplotlib), skalert av nettleseren.
    SVG i stedet for PNG: da tegner nettleseren selv tekst og linjer, og matplotlibs
    tegnekode i WebAssembly brukes ikke. (Safari mistet tekst og linjer med PNG.)"""
    buffer = io.BytesIO()
    # Teksten tegnes av nettleseren i Helvetica/Arial, som den er målt med (se øverst).
    # Faste ID-er og uten tidsstempel, så samme figur gir samme fil.
    with plt.rc_context({"svg.fonttype": "none", "svg.hashsalt": "energia"}):
        fig.savefig(buffer, format="svg", metadata={"Date": None})
    plt.close(fig)
    svg = _FONTFAMILIE_SVG.sub(_FONTFAMILIE, buffer.getvalue().decode("utf-8"))
    b64 = base64.b64encode(svg.encode("utf-8")).decode("ascii")
    return ui.img(src=f"data:image/svg+xml;base64,{b64}", alt=alt,
                  style=f"width:100%;height:auto;max-width:{maks_bredde}px")


# ===========================================================================
# Stil
# ===========================================================================

STIL = """
html { font-size: 14px; }
.bslib-sidebar-layout > .sidebar > .sidebar-content { gap: 0.6rem; padding-top: 1rem; }
.shiny-input-container { margin-bottom: 0.2rem; }
.shiny-input-container .control-label { margin-bottom: 0; font-size: 0.93rem; }
/* Kompakte skyveknapper: uten min/maks og rutenett, verdien står over håndtaket */
.irs--shiny .irs-min, .irs--shiny .irs-max, .irs--shiny .irs-grid { display: none !important; }
.irs--shiny { height: 46px; }
.irs--shiny .irs-line, .irs--shiny .irs-bar { top: 32px; }
.irs--shiny .irs-handle { top: 24px; }
.irs--shiny .irs-single { top: 4px; font-size: 0.8rem; }
.accordion-button { padding: 0.5rem 0.75rem; font-weight: 600; font-size: 0.95rem; }
.accordion-body { padding: 0.5rem 0.75rem; }
.nokkeltall table { min-width: 0 !important; width: 100%; font-size: 13px; }
.nokkeltall td, .nokkeltall th { padding: 2px 6px 2px 0; }
.nokkeltall p { font-size: 13px; }
/* Ikke ton ned plottet mens et nytt regnes ut */
.figur.recalculating { opacity: 1 !important; }
.nav-underline { margin-bottom: 0.5rem; }
/* Slik regner modellen */
details.forklaring { border-top: 1px solid #dee2e6; padding: 0.4rem 0; max-width: 900px; }
details.forklaring > summary { cursor: pointer; font-weight: 600; }
details.forklaring[open] > summary { margin-bottom: 0.5rem; }
details.forklaring table { border-collapse: collapse; margin: 0.5rem 0 1rem 0; font-size: 13px; }
details.forklaring th, details.forklaring td { border-bottom: 1px solid #dee2e6; padding: 3px 10px 3px 0;
  text-align: left; vertical-align: top; }
details.forklaring .katex-display { overflow-x: auto; overflow-y: hidden; }
/* Tabellen fra «Test alle ti værår» (kraftsystemet) */
table.testtabell { border-collapse: collapse; font-size: 13px; }
table.testtabell th { vertical-align: bottom; border-bottom: 1px solid #ccc; }
table.testtabell td, table.testtabell th { padding: 2px 8px; }
"""

# Formlene tegnes med KaTeX (hentes fra nettet første gang siden åpnes).
_KATEX = "https://cdn.jsdelivr.net/npm/katex@0.16.11/dist/"
KATEX = ui.TagList(
    ui.tags.link(rel="stylesheet", href=_KATEX + "katex.min.css"),
    ui.tags.script(src=_KATEX + "katex.min.js", defer=True),
    ui.tags.script(src=_KATEX + "contrib/auto-render.min.js", defer=True,
                   onload="document.querySelectorAll('details.forklaring').forEach(e => "
                          "renderMathInElement(e, {delimiters: ["
                          "{left: '$$', right: '$$', display: true},"
                          "{left: '$', right: '$', display: false}], throwOnError: false}))"),
)
