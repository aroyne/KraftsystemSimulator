"""Felles byggeklosser for nettappen (Shiny for Python).

Hver fane er en underklasse av Sektor; apper/simulator/app.py setter dem sammen med lag_app().
Det meste er felles: sidepanel med forutsetninger → «Kjør simulering» → nøkkeltall (med
forrige kjøring) → plott → CSV, og under plottet «Slik regner modellen», hentet fra tekst/.
"""

from shiny import App, module, reactive, render, ui

from energia import eksport, klima
from energia.visning import metadata, tabell_html
# Figurer, «Slik regner modellen» og stil er felles med solcelleappen (grafikk.py)
from grafikk import KATEX, REPO, STIL, forklaring_ui, forklaringer, svg_bilde  # noqa: F401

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
# Modul: ett panel (felles for alle sektorene)
# ===========================================================================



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
