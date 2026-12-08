"""Felles byggeklosser for nettappen (Shiny for Python).

Hver fane er en underklasse av Sektor; apper/simulator/app.py setter dem sammen med lag_app().
Det meste er felles: sidepanel med forutsetninger → «Kjør simulering» → nøkkeltall (med
forrige kjøring) → plott → CSV, og under plottet «Slik regner modellen», hentet fra tekst/.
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


# ===========================================================================
# Små byggeklosser
# ===========================================================================


def skyv(id, tekst, min, max, verdi, step=1):
    return ui.input_slider(id, tekst, min=min, max=max, value=verdi, step=step, width="100%", sep=" ")


def rest(input, ider):
    """Andelen (i prosent) som blir igjen til «resten» når skyveknappene ider er stilt inn."""
    return max(0, 100 - sum(input[i]() for i in ider))


class Sektor:
    """Det som skiller sektorene. Tilsvarer underklassene av Panel i paneler.py."""

    oppdater_ved_visning = False   # Regnes ut på nytt hver gang fanen åpnes (samlet forbruk)
    plott_over_tabell = False      # Plottet over nøkkeltallene med hele bredden (f.eks. energiflyt)
    # «Slik regner modellen» m.m.: liste med filnavn i tekst/ (uten .md), eller
    # (filnavn, begynnelsen på avsnittstittelen) for å ta med bare noen av avsnittene
    forklaring = []

    def kontroller(self):
        """Grupper i sidepanelet (uten værår): liste med (overskrift, [UI-elementer]).
        Overskrift None betyr at elementene vises direkte, ikke i en sammenleggbar gruppe."""
        raise NotImplementedError

    def andeler(self):
        """Andeler som til sammen er 100 %: {output-id: ([skyveknapp-id-er], navn på resten)}.
        Resten har ingen skyveknapp; den vises som tekst i output-id. Går summen over 100 %,
        settes skyveknappen som ble flyttet tilbake, så resten blir 0 %."""
        return {}

    def server(self, input):
        """Ekstra reaktiv logikk i panelet, f.eks. standardverdier når en type velges.
        self.tilstand har da resultat, forrige og kjort_aar (reaktive verdier)."""

    def over_plott(self):
        """Ekstra kontroller rett over plottet (f.eks. valg av uke)."""
        return None

    def ekstra_knapper(self):
        """Knapper i sidepanelet under «Kjør simulering» og «Tilbakestill»."""
        return []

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
# Modul: ett panel (felles for alle sektorene)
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


def vis_andeler(sek, input, output):
    """Resten under skyveknappene for andeler (f.eks. panelovner), og grensen på 100 %."""
    for oid, (ider, navn) in sek.andeler().items():
        def lag(ider=ider, navn=navn):
            @render.ui
            def _rest():
                return ui.p(ui.HTML(f"{navn}: <b>{rest(input, ider):g} %</b> (resten)"), class_="small mb-2")
            return _rest
        output(id=oid)(lag())
        for i in ider:
            def grense(i=i, ider=ider):
                @reactive.effect
                @reactive.event(input[i], ignore_init=True)
                def _grense():
                    andre = sum(input[j]() for j in ider if j != i)
                    if input[i]() + andre > 100:
                        ui.update_slider(i, value=100 - andre)
            grense()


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
            *sek.ekstra_knapper(),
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
            ui.div(ui.output_ui("tabell"), class_="nokkeltall",
                   style="max-width:760px" if sek.plott_over_tabell else None),
            col_widths=(12, 12) if sek.plott_over_tabell else {"sm": (12, 12), "xl": (7, 5)},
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
    # Andre faner kan be om en ny kjøring ved å øke sek.utloser (f.eks. «Oppdater Energia»)
    utloser = sek.utloser = reactive.value(0)
    sist = {"klikk": 0, "utloser": 0}

    vis_andeler(sek, input, output)
    sek.tilstand = {"resultat": resultat, "forrige": forrige, "kjort_aar": kjort_aar}
    sek.server(input)

    @reactive.effect
    @reactive.event(input.tilbake)
    def _tilbakestill():
        ui.update_select("aar", selected=STANDARDAAR)
        sek.tilbakestill(input)

    @reactive.effect
    @reactive.event(input.kjor, aktiv, utloser, ignore_none=False)
    def _kjor():
        klikk, u = input.kjor(), utloser()
        trykket = klikk != sist["klikk"] or u != sist["utloser"]
        sist.update(klikk=klikk, utloser=u)
        if not (aktiv() or u != 0 and trykket):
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
        return svg_bilde(sek.plott(kjort_aar())[input.fane()](res, forrige()), input.fane(),
                         maks_bredde=1150 if sek.plott_over_tabell else 900)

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


def _faner(meny):
    """Fanene i menyen som (nøkkel, navn, Sektor), også de som ligger i undermenyer."""
    for punkt in meny:
        if isinstance(punkt[1], list):
            yield from punkt[1]
        else:
            yield punkt


def lag_app(tittel, meny, koble=None):
    """meny: liste med faner (nøkkel, navn, Sektor) og undermenyer (navn, [faner]).
    koble(inputs): kalles med {nøkkel: input} når serveren starter, så fanene kan hente
    verdier fra hverandre (f.eks. forbruket til kraftsystemet)."""
    def fane(nokkel, navn, sek):
        return ui.nav_panel(navn, sek.lag_ui(nokkel), value=nokkel)

    punkter = [ui.nav_menu(punkt[0], *[fane(*f) for f in punkt[1]], value=punkt[0])
               if isinstance(punkt[1], list) else fane(*punkt) for punkt in meny]
    app_ui = ui.page_navbar(
        *punkter,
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

        inputs = {nokkel: sek.lag_server(nokkel, er_valgt(nokkel)) for nokkel, _, sek in _faner(meny)}
        if koble is not None:
            koble(inputs, session)

    return App(app_ui, server)
