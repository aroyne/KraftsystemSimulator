"""Felles byggeklosser for nettappene (Shiny for Python).

Hver app (apper/oktN/app.py) definerer sine sektorer som underklasser av Sektor og kaller
lag_app(). Alt annet er felles: sidepanel med forutsetninger → «Kjør simulering» →
nøkkeltall (med forrige kjøring) → plott → CSV, og under plottet «Slik regner modellen»,
hentet fra notebooken for økten.
"""

import base64
import html
import io
import json
import re
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from markdown_it import MarkdownIt
from shiny import App, module, reactive, render, ui

from energia import eksport, klima
from energia.visning import metadata, tabell_html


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
AAR = [str(a) for a in klima.tilgjengelige_aar()]
STANDARDAAR = "2018" if "2018" in AAR else AAR[0]

# Appene som finnes (mappe under apper/ → navn i menyen). Brukes til lenkene mellom øktene.
OKTER = {
    "okt1": "Økt 1: forbruk",
    "okt2": "Økt 2: varme og transport",
    "okt3": "Økt 3: fornybar kraft",
    "okt4a": "Økt 4a: kjernekraft og fossil kraft",
    "okt4b": "Økt 4b: kraftsystem og kraftmarked",
}


# ===========================================================================
# Små byggeklosser
# ===========================================================================


def skyv(id, tekst, min, max, verdi, step=1):
    return ui.input_slider(id, tekst, min=min, max=max, value=verdi, step=step, width="100%", sep=" ")


def sumtekst(verdier):
    s = sum(verdier)
    if s == 100:
        return ui.span(f"Sum: {s:g} %", class_="text-muted small")
    return ui.span(f"Sum: {s:g} % – skaleres til 100 % når du kjører", style="color:#b54708",
                   class_="small")


class Sektor:
    """Det som skiller sektorene. Tilsvarer underklassene av Panel i paneler.py."""

    oppdater_ved_visning = False   # Regnes ut på nytt hver gang fanen åpnes (samlet forbruk)
    # «Slik regner modellen» m.m.: liste med (notebookfil, «## overskrift») eller
    # (notebookfil, «## overskrift», begynnelsen på delavsnittets tittel) for å ta med bare noe
    forklaring = []

    def kontroller(self):
        """Grupper i sidepanelet (uten værår): liste med (overskrift, [UI-elementer]).
        Overskrift None betyr at elementene vises direkte, ikke i en sammenleggbar gruppe."""
        raise NotImplementedError

    def summer(self):
        """{output-id: funksjon(input) -> liste med prosentverdier}"""
        return {}

    def server(self, input):
        """Ekstra reaktiv logikk i panelet, f.eks. standardverdier når en type velges.
        self.tilstand har da resultat, forrige og kjort_aar (reaktive verdier)."""

    def over_plott(self):
        """Ekstra kontroller rett over plottet (f.eks. valg av uke)."""
        return None

    def under_panel(self):
        """Ekstra innhold under plottet og nøkkeltallene (f.eks. test av alle værårene)."""
        return None

    def tilbakestill(self, input):
        raise NotImplementedError

    def parametre(self, input):
        raise NotImplementedError

    def gyldig(self, input):
        return None

    def beregn(self, input, vaer):
        raise NotImplementedError

    def nokkeltall(self, res, aar):
        raise NotImplementedError

    def info(self, res, aar):
        return ""

    def plott(self, aar):
        """{fanenavn: funksjon(resultat, forrige) -> figur}"""
        raise NotImplementedError

    def endringer(self, input):
        return []

    def beskrivelse(self):
        raise NotImplementedError

    def filnavn(self, input):
        raise NotImplementedError

    # Faner med en annen oppbygning (f.eks. kostnadssammenligningen) overstyrer disse to
    def lag_ui(self, id):
        return panel_ui(id, self)

    def lag_server(self, id, aktiv):
        return panel_server(id, self, aktiv)


# ===========================================================================
# «Slik regner modellen»: teksten hentes fra notebookene
# ===========================================================================

# Delavsnitt som tas med (dokumentasjon). «Ting å utforske» og «Til diskusjon» hører til
# det pedagogiske opplegget og ligger på semestersiden.
_MED = ("Slik regner modellen", "Kolonnene i CSV-fil", "Mer om")


def _notebookmappe():
    her = Path(__file__).resolve().parent
    for mappe in (her / "notebooks", her.parent / "notebooks"):   # ferdigbygd app / lokalt
        if mappe.exists():
            return mappe
    raise FileNotFoundError("Finner ikke notebooks/")


def forklaringer(notebook, seksjon):
    """Delavsnittene om modellen under «## seksjon» i notebooken: liste med (tittel, markdown).
    Er «## seksjon» selv et slikt avsnitt (f.eks. «## Slik regner modellen»), tas hele med.

    Et delavsnitt går til neste overskrift på samme eller høyere nivå. Ligger det under en
    annen overskrift (f.eks. «### Avfallsforbrenning» → «#### Slik regner modellen»), får
    tittelen den overskriften med.
    """
    nb = json.loads((_notebookmappe() / notebook).read_text(encoding="utf-8"))
    linjer = []
    for celle in nb["cells"]:
        if celle["cell_type"] == "markdown":
            linjer += "".join(celle["source"]).split("\n") + [""]
    ut, i_seksjon, stabel, aktiv = [], False, {}, None
    for linje in linjer:
        m = re.match(r"^(#{1,6})\s+(.*)$", linje)
        if m:
            niva, tittel = len(m.group(1)), m.group(2).strip()
            if aktiv is not None and niva <= aktiv[0]:
                ut.append((aktiv[1], "\n".join(aktiv[2]).strip()))
                aktiv = None
            if aktiv is not None:              # underoverskrift i et avsnitt som tas med
                aktiv[2].append(linje)
                continue
            if niva <= 2:
                i_seksjon = niva == 2 and tittel == seksjon
                stabel = {}
                if i_seksjon and tittel.startswith(_MED):   # hele «## Slik regner modellen» o.l.
                    aktiv = (2, tittel, [])
                continue
            stabel = {n: t for n, t in stabel.items() if n < niva}
            stabel[niva] = tittel
            if i_seksjon and aktiv is None and tittel.startswith(_MED):
                foreldre = [stabel[n] for n in sorted(stabel) if n < niva]
                aktiv = (niva, ": ".join([tittel] + [f.lower() for f in foreldre]), [])
            continue
        if aktiv is not None:
            aktiv[2].append(linje)
    if aktiv is not None:
        ut.append((aktiv[1], "\n".join(aktiv[2]).strip()))
    # Skillestreken før neste del av notebooken hører ikke med
    return [(t, re.sub(r"\n-{3,}\s*$", "", x).strip()) for t, x in ut]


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
        notebook, seksjon, *treff = kilde
        deler += [(t, x) for t, x in forklaringer(notebook, seksjon) if not treff or t.startswith(treff[0])]
    if not deler:
        return None
    return ui.div(
        *[ui.tags.details(ui.tags.summary(tittel), ui.HTML(_markdown(tekst)), class_="forklaring")
          for tittel, tekst in deler],
        class_="mt-3",
    )


# ===========================================================================
# Modul: ett panel (felles for alle sektorene)
# ===========================================================================


def svg_bilde(fig, alt=""):
    """Figuren som SVG i sin egen størrelse (som i notebookene), skalert av nettleseren.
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
                  style="width:100%;height:auto;max-width:900px")


def _sidepanel_innhold(sek):
    """Grupper med kontroller: sammenleggbare (én åpen om gangen) eller rett i panelet."""
    ut, grupper, titler = [], [], []
    for tittel, elementer in sek.kontroller():
        if tittel is None:
            ut += elementer
        else:
            grupper.append(ui.accordion_panel(tittel, *elementer, value=tittel))
            titler.append(tittel)
    if grupper:
        ut.append(ui.accordion(*grupper, id="grupper", open=titler[0], multiple=False))
    return ut


def vis_summer(sek, input, output):
    """Summen av prosentandelene under skyveknappene (f.eks. boligtyper)."""
    for oid, verdier in sek.summer().items():
        def lag(verdier=verdier):
            @render.ui
            def _sum():
                return sumtekst(verdier(input))
            return _sum
        output(id=oid)(lag())


@module.ui
def panel_ui(sek: Sektor):
    plottfaner = list(sek.plott(int(STANDARDAAR)))
    return ui.layout_sidebar(
        ui.sidebar(
            ui.input_select("aar", "Værår", AAR, selected=STANDARDAAR),
            *_sidepanel_innhold(sek),
            ui.output_ui("melding"),
            ui.input_action_button("kjor", "Kjør simulering", class_="btn-primary"),
            ui.input_action_button("tilbake", "Tilbakestill", class_="btn-outline-secondary btn-sm"),
            ui.div(
                ui.download_button("csv_excel", "CSV for Excel", class_="btn-outline-primary btn-sm"),
                ui.download_button("csv_standard", "CSV standard", class_="btn-outline-primary btn-sm"),
                class_="d-flex gap-2 mt-2",
            ),
            ui.output_ui("om_nedlasting"),
            width=320,
        ),
        ui.navset_underline(*[ui.nav_panel(navn, value=navn) for navn in plottfaner], id="fane"),
        ui.layout_columns(
            ui.div(sek.over_plott(), ui.output_ui("figur", class_="figur")),
            ui.div(ui.output_ui("tabell"), class_="nokkeltall"),
            col_widths={"sm": (12, 12), "xl": (7, 5)},
        ),
        ui.output_ui("vaerinfo"),
        sek.under_panel(),
        forklaring_ui(sek),
    )


@module.server
def panel_server(input, output, session, sek: Sektor, aktiv):
    resultat = reactive.value(None)
    forrige = reactive.value(None)
    feilmelding = reactive.value("")
    kjort_aar = reactive.value(int(STANDARDAAR))
    sist_klikk = {"n": 0}

    vis_summer(sek, input, output)
    sek.tilstand = {"resultat": resultat, "forrige": forrige, "kjort_aar": kjort_aar}
    sek.server(input)

    @reactive.effect
    @reactive.event(input.tilbake)
    def _tilbakestill():
        ui.update_select("aar", selected=STANDARDAAR)
        sek.tilbakestill(input)

    @reactive.effect
    @reactive.event(input.kjor, aktiv, ignore_none=False)
    def _kjor():
        klikk = input.kjor()
        trykket = klikk != sist_klikk["n"]
        sist_klikk["n"] = klikk
        if not aktiv():
            return
        with reactive.isolate():
            if not (trykket or resultat() is None or sek.oppdater_ved_visning):
                return
            feil = sek.gyldig(input)
            if feil:
                feilmelding.set(feil)
                return
            feilmelding.set("")
            aar = int(input.aar())
            with ui.Progress() as fremdrift:
                fremdrift.set(message="Regner …")
                vaer = klima.hent_vaeraar(aar)
                ny = sek.beregn(input, vaer)
            ny.attrs["vaerrapport"] = vaer.attrs["rapport"]
            kjort_aar.set(aar)
            forrige.set(resultat())
            resultat.set(ny)

    @render.ui
    def melding():
        if feilmelding():
            return ui.p(ui.strong(feilmelding()), style="color:#b54708", class_="small mb-0")

    @render.ui
    def vaerinfo():
        res = resultat()
        if res is None:
            return None
        linjer = res.attrs["vaerrapport"].split("\n")
        return ui.tags.details(
            ui.tags.summary(f"Om værdataene for {kjort_aar()}", class_="text-muted",
                            style="cursor:pointer"),
            ui.tags.ul(*[ui.tags.li(l) for l in linjer]),
        )

    @render.ui
    def tabell():
        res = resultat()
        if res is None:
            return ui.p("Regner ut …", class_="text-muted")
        aar = kjort_aar()
        fo = sek.nokkeltall(forrige(), aar) if forrige() is not None else {}
        return ui.HTML(tabell_html(sek.nokkeltall(res, aar), fo, sek.info(res, aar)))

    @render.ui
    def figur():
        res = resultat()
        if res is None:
            return None
        return svg_bilde(sek.plott(kjort_aar())[input.fane()](res, forrige()), input.fane())

    @render.ui
    def om_nedlasting():
        res = resultat()
        if res is None:
            return None
        return ui.p(f"Data for hver time i året ({len(res)} rader). Øverst i filen står "
                    "forutsetningene du har brukt (linjer som begynner med #).",
                    class_="text-muted small mt-1")

    def _csv(format):
        with reactive.isolate():
            meta = metadata(sek.beskrivelse(), kjort_aar(), sek.endringer(input))
            tekst = eksport.til_csv_tekst(resultat(), format, meta)
        return (eksport.BOM + tekst).encode("utf-8")

    @render.download_button(filename=lambda: f"{sek.filnavn(input)}.csv", media_type="text/csv")
    def csv_excel():
        yield _csv("excel")

    @render.download_button(filename=lambda: f"{sek.filnavn(input)}_standard.csv", media_type="text/csv")
    def csv_standard():
        yield _csv("standard")

    return input


# ===========================================================================
# Appen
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
/* Tabellen fra «Test alle ti værår» (økt 4b) */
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

BUNNLINJE = ui.tags.footer(
    ui.HTML(
        "Energia-simulatoren for FYS1030, Universitetet i Oslo. © 2026 Anja Røyne. "
        "Kode: <a href='https://opensource.org/license/mit' target='_blank'>MIT</a>, "
        "tekst: <a href='https://creativecommons.org/licenses/by/4.0/deed.no' target='_blank'>CC BY 4.0</a>. "
        "Værdata fra Meteorologisk institutt (MET Norway), "
        "<a href='https://creativecommons.org/licenses/by/4.0/deed.no' target='_blank'>CC BY 4.0</a>. "
        f"<a href='{REPO}' target='_blank'>Kildekode</a>"
    ),
    class_="text-muted small border-top mt-4 pt-2 pb-3",
)


def _andre_okter(denne):
    return ui.nav_menu(
        "Andre økter",
        # Shinylive kjører appen i en iframe i apper/oktN/app_…/: lenkene må gå to nivåer opp
        # og åpnes i hele vinduet (_top)
        *[ui.nav_control(ui.a(navn, href=f"../../{mappe}/", target="_top")) for mappe, navn in OKTER.items()
          if mappe != denne],
        align="right",
    )


def koble_skyvere(grupper, inputs):
    """Skyveknapper i ulike faner som skal ha samme verdi (f.eks. gassprisen).
    grupper: liste med grupper [(fane, id), ...]. Endres én, flyttes de andre etter.

    Når en skyveknapp flyttes av koden, sender nettleseren verdien tilbake. Den meldingen
    skal ikke sendes videre: ellers kan en gammel verdi sprette tilbake mens noen drar.
    """
    for gruppe in grupper:
        venter = {}   # (fane, id) → verdien den er satt til av koden
        for fane, id in gruppe:
            _koble_en(fane, id, gruppe, inputs, venter)


def _koble_en(fane, id, gruppe, inputs, venter):
    @reactive.effect
    @reactive.event(inputs[fane][id], ignore_init=True)
    def _flytt_de_andre():
        v = inputs[fane][id]()
        if (fane, id) in venter:
            if venter.pop((fane, id)) == v:
                return        # bare svaret på at koden flyttet den
        for fane2, id2 in gruppe:
            if (fane2, id2) == (fane, id):
                continue
            with reactive.isolate():
                naa = inputs[fane2][id2]()
            if naa != v:
                venter[(fane2, id2)] = v
                ui.update_slider(f"{fane2}-{id2}", value=v)


def lag_app(okt, tittel, sektorer, koble=None):
    """sektorer: {nøkkel: (fanenavn, Sektor)}.
    koble(inputs): kalles med {nøkkel: input} når serveren starter (f.eks. for samlet forbruk)."""
    app_ui = ui.page_navbar(
        *[ui.nav_panel(navn, sek.lag_ui(nokkel), value=nokkel)
          for nokkel, (navn, sek) in sektorer.items()],
        ui.nav_spacer(),
        _andre_okter(okt),
        id="sektor",
        title=tittel,
        header=ui.TagList(ui.tags.style(STIL), KATEX),
        footer=BUNNLINJE,
        fillable=False,
        lang="nb",
    )

    def server(input, output, session):
        def er_valgt(nokkel):
            @reactive.calc
            def aktiv():
                return input.sektor() == nokkel
            return aktiv

        inputs = {nokkel: sek.lag_server(nokkel, er_valgt(nokkel))
                  for nokkel, (_, sek) in sektorer.items()}
        if koble is not None:
            koble(inputs)

    return App(app_ui, server)
