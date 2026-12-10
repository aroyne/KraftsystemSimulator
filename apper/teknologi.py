"""Kraftverk: én fane per produksjonsteknologi, og kostnadssammenligningen.

Teknologifanene er «laber»: endringene her påvirker ikke Energia før man trykker
«Bruk i Energia» (koblingen ligger i apper/system.py).
"""

import copy

import pandas as pd
from shiny import module, reactive, render, ui

from energia import klima, plott, produksjon
from energia.produksjon import kostnader
from energia.visning import endringer
from felles import Sektor, forklaring_ui, skyv, svg_bilde

# Kontroller per teknologi: (parameter, tekst, min, maks, steg). Med «%» til slutt vises
# andelen i prosent (parameteren er 0–1).
VIND = [("installert_MW", "Installert effekt (MW)", 0, 3000, 10),
        ("navhoyde_m", "Navhøyde (m)", 50, 200, 5),
        ("vindfaktor", "Vind i forhold til Ørland", 0.7, 1.5, 0.05),
        ("merkevind_m_per_s", "Full effekt ved (m/s)", 9, 16, 0.5)]
FOSSIL = [("installert_MW", "Installert effekt (MW)", 0, 3000, 10),
          ("brukstid_timer", "Driftstimer per år", 0, 8760, 100)]
KONTROLLER = {
    "vind_land": VIND,
    "havvind": VIND,
    "sol": [("installert_MW", "Installert effekt (MWp)", 0, 2000, 10),
            ("helning_grader", "Helning på panelene (°)", 0, 90, 5)],
    "sol_tak": [("andel_boliger_med_sol", "Boliger med solceller (%)", 0, 100, 5, "%"),
                ("utnyttbar_takandel", "Andel av taket som brukes (%)", 0, 100, 5, "%"),
                ("andel_sorvendt", "Andel sørvendte tak (%)", 0, 100, 5, "%"),
                ("helning_grader", "Takvinkel (°)", 0, 60, 5)],
    "vannkraft": [("nedborfelt_km2", "Nedbørfelt (km²)", 100, 15000, 10),
                  ("installert_MW", "Turbineffekt (MW)", 0, 6000, 1),
                  ("magasin_mill_m3", "Magasin (mill. m³)", 0, 6000, 1),
                  ("fallhoyde_m", "Fallhøyde (m)", 50, 1200, 1)],
    "elvekraft": [("nedborfelt_km2", "Nedbørfelt (km²)", 10, 3000, 10),
                  ("installert_MW", "Turbineffekt (MW)", 0, 1000, 5),
                  ("fallhoyde_m", "Fallhøyde (m)", 20, 800, 10)],
    "kjernekraft": [("antall_enheter", "Antall reaktorer", 0, 8, 1),
                    ("revisjon_dager", "Revisjon (dager per år)", 0, 90, 5)],
    "kullkraft": FOSSIL,
    "gasskraft": FOSSIL,
    "gassturbin": FOSSIL,
}


def _til_skyv(spek, verdi):
    return round(100 * verdi) if spek[-1] == "%" else verdi


def _fra_skyv(spek, verdi):
    return verdi / 100 if spek[-1] == "%" else verdi


# ===========================================================================
# Én teknologi
# ===========================================================================


class Teknologi(Sektor):
    """Panel for én produksjonsteknologi."""

    def __init__(self, navn, prod_basis, forklaring, til_energia=True):
        self.navn = navn
        self.til_energia = til_energia
        self.prod_basis = prod_basis
        self.p_basis = prod_basis[navn]
        self.spek = KONTROLLER[navn]
        self.forklaring = forklaring

    def _brensel(self):
        return self.p_basis.get("brensel")

    def _basis(self, navn, type=None):
        """Basisverdien for en skyveknapp. Revisjonen avhenger av reaktortypen."""
        p = self.p_basis
        if navn == "revisjon_dager":
            return p["typer"][type or p["type"]][navn]
        return p[navn]

    def server(self, input):
        if self.navn != "kjernekraft":
            return

        @reactive.effect
        @reactive.event(input.type, ignore_init=True)
        def _ny_reaktortype():
            ui.update_slider("revisjon_dager", value=self._basis("revisjon_dager", input.type()))

    def kontroller(self):
        p = self.p_basis
        elementer = []
        if self.navn == "kjernekraft":
            elementer.append(ui.input_select("type", "Reaktortype",
                                             {k: v["navn"] for k, v in p["typer"].items()}, selected=p["type"]))
        elementer += [skyv(s[0], s[1], s[2], s[3], _til_skyv(s, self._basis(s[0])), s[4]) for s in self.spek]
        b = self._brensel()
        if b is None:
            return [(None, elementer)]
        priser = [
            skyv("brenselspris", f"{b.capitalize()}pris (NOK/kWh brensel)", 0, 2,
                 self.prod_basis["brensel"][b]["pris_NOK_per_kWh"], 0.01),
            skyv("co2_pris", "CO₂-pris (NOK/tonn)", 0, 3000, self.prod_basis["co2_pris_NOK_per_tonn"], 50),
        ]
        return [(p["kortnavn"], elementer), ("Priser", priser)]

    def ekstra_knapper(self):
        if not self.til_energia:
            return []
        return [ui.input_action_button("bruk", "Bruk i Energia", class_="btn-success btn-sm"),
                ui.p("Setter dette kraftverket inn i Energia (fanen Kraftsystem → Eget kraftsystem).",
                     class_="text-muted small mb-0")]

    def tilbakestill(self, input):
        p = self.p_basis
        if self.navn == "kjernekraft":
            ui.update_select("type", selected=p["type"])
        for s in self.spek:
            ui.update_slider(s[0], value=_til_skyv(s, self._basis(s[0])))
        b = self._brensel()
        if b is not None:
            ui.update_slider("brenselspris", value=self.prod_basis["brensel"][b]["pris_NOK_per_kWh"])
            ui.update_slider("co2_pris", value=self.prod_basis["co2_pris_NOK_per_tonn"])

    def parametre(self, input):
        """Hele produksjonsdelen av scenarioet, med fanens innstillinger for denne teknologien."""
        prod = copy.deepcopy(self.prod_basis)
        if self.navn == "kjernekraft":
            prod[self.navn]["type"] = input.type()
        for s in self.spek:
            p = prod[self.navn]
            if s[0] == "revisjon_dager":
                p = p["typer"][p["type"]]
            p[s[0]] = _fra_skyv(s, input[s[0]]())
        b = self._brensel()
        if b is not None:
            prod["brensel"][b]["pris_NOK_per_kWh"] = input.brenselspris()
            prod["co2_pris_NOK_per_tonn"] = input.co2_pris()
        return prod

    def beregn(self, input, vaer):
        prod = self.parametre(input)
        res = produksjon.beregn(prod, vaer, self.navn)
        res.attrs["p"] = prod[self.navn]
        res.attrs["kostnad"] = kostnader.kostnadsoversikt(
            prod, self.navn, res["produksjon_MW"].sum(), res.attrs["installert_MW"],
            res.attrs.get("magasin_GWh", 0.0))
        res.attrs["co2_g_per_kWh"] = kostnader.co2_g_per_kWh(prod, self.navn)
        return res

    def nokkeltall(self, res, aar):
        inst = res.attrs["installert_MW"]
        GWh = res["produksjon_MW"].sum() / 1000
        k = res.attrs["kostnad"]
        t = {
            "Installert effekt (MW)": inst,
            "Årsproduksjon (GWh)": GWh,
            "Kapasitetsfaktor (%)": 100 * GWh * 1000 / (inst * 8760) if inst else float("nan"),
            "Fullasttimer (timer/år)": GWh * 1000 / inst if inst else float("nan"),
        }
        n = self.navn
        if n in ("vind_land", "havvind"):
            t["Snittvind i navhøyde (m/s)"] = res["vind_navhoyde_m_per_s"].mean()
            t["Timer med under 5 % effekt"] = float((res["produksjon_MW"] < 0.05 * inst).sum()) if inst else 0.0
        if n == "sol_tak":
            p = res.attrs["p"]
            boliger = sum(b["antall"] for b in p["boliger"].values())
            t["Boliger med solceller"] = boliger * p["andel_boliger_med_sol"]
            t["Takflate med paneler (km²)"] = inst * 1000 / p["kWp_per_m2"] / 1e6
        if n in ("sol", "sol_tak"):
            t["Produksjon per kWp (kWh)"] = GWh * 1e6 / (inst * 1000) if inst else float("nan")
            t["Timer med under 5 % effekt"] = float((res["produksjon_MW"] < 0.05 * inst).sum()) if inst else 0.0
        if n in ("vannkraft", "elvekraft"):
            t["Tilsig i år (GWh)"] = res["tilsig_MW"].sum() / 1000
            t["Flomtap (GWh)"] = res["flomtap_MW"].sum() / 1000
            if n == "vannkraft":
                t["Magasin (GWh)"] = res.attrs["magasin_GWh"]
                t["Laveste fyllingsgrad (%)"] = 100 * res["fyllingsgrad"].min()
        t.update({
            "Investering (MNOK)": k["investering_MNOK"],
            "Årskostnad (MNOK/år)": k["total_MNOK_aar"],
            "Produksjonskostnad (NOK/kWh)": k["LCOE_NOK_per_kWh"],
            "Marginalkostnad (NOK/kWh)": k["marginalkostnad_NOK_per_kWh"],
            "CO₂-utslipp (tonn/år)": GWh * res.attrs["co2_g_per_kWh"],
        })
        return t

    def info(self, res, aar):
        return f"{self.p_basis['navn']}, værår {aar}"

    def plott(self, aar):
        n = self.navn
        farge = plott.TEKNOLOGIFARGE[n]
        tittel = self.p_basis["navn"]
        P = {"Varighetskurve": lambda r, f: plott.varighetskurve(
            r, f, "produksjon_MW", f"Varighetskurve: {tittel.lower()}", farge)}

        def vinteruke(vk=None, vt="", ve=""):
            return lambda r, f: plott.produksjon_uke(
                r, pd.Timestamp(f"{r.index[0].year}-01-15"), "En vinteruke (fra 15. januar)", farge, vk, vt, ve)

        def sommeruke(vk=None, vt="", ve=""):
            return lambda r, f: plott.produksjon_uke(
                r, pd.Timestamp(f"{r.index[0].year}-07-01"), "En sommeruke (fra 1. juli)", farge, vk, vt, ve)

        if n in ("vind_land", "havvind"):
            v = ("vind_navhoyde_m_per_s", "Vindhastighet i navhøyde", "m/s")
            P["Vinteruke"] = vinteruke(*v)
            P["Sommeruke"] = sommeruke(*v)
            P["Per måned"] = lambda r, f: plott.produksjon_maaned(r, farge)
            P["Vind og effektkurve"] = lambda r, f: plott.vind_og_effektkurve(r, r.attrs["p"])
        elif n in ("sol", "sol_tak"):
            v = ("innstraling_panel_W_per_m2", "Innstråling på sørvendt panel", "W/m²")
            P["Vinteruke"] = vinteruke(*v)
            P["Sommeruke"] = sommeruke(*v)
            P["Per måned"] = lambda r, f: plott.produksjon_maaned(r, farge)
        elif n in ("vannkraft", "elvekraft"):
            P["Gjennom året"] = lambda r, f: plott.vann_aaret(r)
            P["Per måned"] = lambda r, f: plott.produksjon_maaned(r, farge)
        else:
            P["Gjennom året"] = lambda r, f: plott.produksjon_aaret(r, farge, f"{tittel}: produksjon")
        return P

    def endringer(self, input):
        return endringer(self.parametre(input), self.prod_basis, "produksjon")

    def beskrivelse(self):
        return self.p_basis["navn"].lower()

    def filnavn(self, input):
        return f"{self.navn}_{input.aar()}"


# ===========================================================================
# Kostnadssammenligning
# ===========================================================================

INTRO = (
    "<p>Her sammenlignes kostnaden per kWh for teknologiene. Endre renten, prisene, "
    "investeringskostnadene og driftstimene med spakene, og trykk <b>Oppdater sammenligning</b>. "
    "<b>Tilbakestill</b> setter spakene tilbake til basisverdiene.</p>"
    "<p class='text-muted'>Utgangspunktet er det du har valgt i teknologifanene (størrelse, vind, "
    "helning osv.). Værstyrt kraft regnes med produksjonen i et gjennomsnittlig værår; "
    "regulerbar kraft med antatt antall driftstimer.</p>"
)
SCREENING = (
    "<p><b>Screeningkurver</b> viser hva det koster å ha 1 kW kapasitet i et år, avhengig av hvor "
    "mange timer den brukes. Der linjene starter (0 timer) er de faste kostnadene; stigningen er "
    "marginalkostnaden. Kraftverk som skal gå hele tiden bør ha lav marginalkostnad; reservekraft "
    "som sjelden brukes bør være billig å bygge.</p>"
)
REGULERBAR = ("kullkraft", "gasskraft", "gassturbin")


class Kostnader(Sektor):
    """Sammenligner kostnadene for teknologiene, med innstillingene fra teknologifanene."""

    def __init__(self, prod_basis, teknologier, screening, forklaring=()):
        self.prod_basis = prod_basis
        self.teknologier = teknologier
        self.screening = screening
        self.forklaring = list(forklaring)
        self.andre = {}   # teknologi → (Teknologi, input fra den fanen); fylles inn av serveren

    def lag_ui(self, id):
        return kostnad_ui(id, self)

    def lag_server(self, id, aktiv):
        return kostnad_server(id, self, aktiv)

    def plott(self, aar):
        return {}

    # --- Spakene -----------------------------------------------------------
    def _har_brensel(self, brensel):
        return any(self.prod_basis[n].get("brensel") == brensel for n in self.teknologier)

    def _med_invest(self):
        return [n for n in self.teknologier
                if "investering_MNOK_per_MW" in kostnader.parametre(self.prod_basis, n)]

    def _med_timer(self):
        return [n for n in self.teknologier if "brukstid_timer" in self.prod_basis[n]]

    def hent_prod(self):
        """Produksjonsscenarioet med innstillingene fra teknologifanene."""
        prod = copy.deepcopy(self.prod_basis)
        for navn, (sek, inp) in self.andre.items():
            fra = sek.parametre(inp)
            prod[navn] = fra[navn]
            b = sek._brensel()
            if b is not None:
                prod["brensel"][b] = fra["brensel"][b]
                prod["co2_pris_NOK_per_tonn"] = fra["co2_pris_NOK_per_tonn"]
        return prod

    def verdier_fra(self, prod):
        """Spakenes verdier slik de er i produksjonsscenarioet (for Tilbakestill)."""
        v = {"rente": 100 * prod["rente"], "co2": prod["co2_pris_NOK_per_tonn"],
             "gasspris": prod["brensel"]["gass"]["pris_NOK_per_kWh"],
             "kullpris": prod["brensel"]["kull"]["pris_NOK_per_kWh"],
             "uran": prod["kjernekraft"]["variabel_NOK_per_kWh"]}
        for n in self._med_invest():
            v[f"inv_{n}"] = kostnader.parametre(prod, n)["investering_MNOK_per_MW"]
        for n in self._med_timer():
            v[f"timer_{n}"] = prod[n]["brukstid_timer"]
        return v

    def spaker(self):
        """Gruppene med spaker i sidepanelet: liste med (overskrift, [(id, tekst, min, maks, steg)])."""
        okonomi = [("rente", "Rente (%)", 0, 12, 0.5)]
        if self._har_brensel("gass") or self._har_brensel("kull"):
            okonomi.append(("co2", "CO₂-pris (NOK/tonn)", 0, 3000, 50))
        if self._har_brensel("gass"):
            okonomi.append(("gasspris", "Gasspris (NOK/kWh brensel)", 0, 2, 0.01))
        if self._har_brensel("kull"):
            # Samme skala som i kullkraftfanen, siden verdien er felles
            okonomi.append(("kullpris", "Kullpris (NOK/kWh brensel)", 0, 2, 0.01))
        if "kjernekraft" in self.teknologier:
            okonomi.append(("uran", "Uranbrensel og drift (NOK/kWh)", 0, 0.5, 0.01))
        grupper = [("Økonomi", okonomi)]
        invest = []
        for n in self._med_invest():
            basis = kostnader.parametre(self.prod_basis, n)["investering_MNOK_per_MW"]
            invest.append((f"inv_{n}", self.prod_basis[n]["kortnavn"], 0, max(10, round(3 * basis)), 0.5))
        grupper.append(("Investering (MNOK per MW)", invest))
        if self._med_timer():
            grupper.append(("Driftstimer per år", [(f"timer_{n}", self.prod_basis[n]["kortnavn"], 0, 8760, 100)
                                                   for n in self._med_timer()]))
        return grupper

    def _med_spaker(self, prod, v):
        prod["rente"] = v["rente"] / 100
        prod["co2_pris_NOK_per_tonn"] = v.get("co2", prod["co2_pris_NOK_per_tonn"])
        prod["brensel"]["gass"]["pris_NOK_per_kWh"] = v.get("gasspris", prod["brensel"]["gass"]["pris_NOK_per_kWh"])
        prod["brensel"]["kull"]["pris_NOK_per_kWh"] = v.get("kullpris", prod["brensel"]["kull"]["pris_NOK_per_kWh"])
        for n in self._med_invest():
            if n == "kjernekraft":
                p = prod[n]
                p["typer"][p["type"]]["investering_MNOK_per_MW"] = v[f"inv_{n}"]
            else:
                prod[n]["investering_MNOK_per_MW"] = v[f"inv_{n}"]
        if "kjernekraft" in self.teknologier:
            prod["kjernekraft"]["variabel_NOK_per_kWh"] = v["uran"]
        for n in self._med_timer():
            prod[n]["brukstid_timer"] = v[f"timer_{n}"]
        return prod

    # --- Beregning ---------------------------------------------------------
    def figurer(self, v):
        """Kostnad per kWh (og screeningkurver) med spakenes verdier v."""
        prod = self._med_spaker(self.hent_prod(), v)
        oversikt = {}
        aar = klima.tilgjengelige_aar()
        for navn in self.teknologier:
            p = prod[navn]
            if "investering_MNOK_per_MW" not in kostnader.parametre(prod, navn):
                continue
            if navn in REGULERBAR:
                inst = p["installert_MW"]
                MWh = inst * min(p["brukstid_timer"], 8760 * p["tilgjengelighet"])
                magasin = 0.0
            else:
                MWh, magasin, inst = 0.0, 0.0, 0.0
                utvalg = aar[::3]  # noen år gir et godt snitt og går raskt
                for a in utvalg:
                    r = produksjon.beregn(prod, klima.hent_vaeraar(a), navn)
                    MWh += r["produksjon_MW"].sum() / len(utvalg)
                    magasin, inst = r.attrs.get("magasin_GWh", 0.0), r.attrs["installert_MW"]
            if inst <= 0 or MWh <= 0:
                continue
            k = kostnader.kostnadsoversikt(prod, navn, MWh, inst, magasin)
            oversikt[p["navn"]] = {"per_kWh": k["per_kWh"], "fullasttimer": MWh / inst}
        figurer = [plott.kostnad_per_kWh(oversikt)]
        if self.screening:
            # Regulerbar kraft: kostnad per kW og år som funksjon av driftstimer
            kurver = {}
            farger = {"kjernekraft": plott.FIOLETT, "kullkraft": plott.MOERKGRAA,
                      "gasskraft": plott.ORANSJE, "gassturbin": plott.GUL}
            for navn, farge in farger.items():
                fast = kostnader.aarskostnad(prod, navn, 1.0)  # per MW: MNOK → NOK per kW = × 1000
                fast_NOK_per_kW = (fast["kapital_MNOK_aar"] + fast["fast_drift_MNOK_aar"]) * 1000
                marg = sum(kostnader.marginalkostnad(prod, navn).values())
                kurver[prod[navn]["navn"]] = (fast_NOK_per_kW, marg, farge)
            figurer.append(plott.screeningkurver(kurver))
        return figurer


@module.ui
def kostnad_ui(sek: Kostnader):
    v = sek.verdier_fra(sek.prod_basis)
    grupper = [ui.accordion_panel(tittel, *[skyv(id, tekst, mi, ma, v[id], st) for id, tekst, mi, ma, st in spaker],
                                  value=tittel)
               for tittel, spaker in sek.spaker()]
    hoved = [ui.HTML(INTRO), ui.output_ui("figur1")]
    if sek.screening:
        hoved += [ui.HTML(SCREENING), ui.output_ui("figur2")]
    return ui.layout_sidebar(
        ui.sidebar(
            ui.accordion(*grupper, id="grupper", open=sek.spaker()[0][0], multiple=False),
            ui.input_action_button("kjor", "Oppdater sammenligning", class_="btn-primary"),
            ui.input_action_button("tilbake", "Tilbakestill", class_="btn-outline-secondary btn-sm"),
            width=320,
        ),
        ui.div(*hoved, style="max-width:900px"),
        forklaring_ui(sek),
    )


@module.server
def kostnad_server(input, output, session, sek: Kostnader, aktiv):
    figurer = reactive.value(None)
    synkronisert = {"ja": False}

    def ider():
        return [id for _, spaker in sek.spaker() for id, *_ in spaker]

    def fra_spakene():
        return {id: input[id]() for id in ider()}

    def synkroniser():
        """Spakene settes til verdiene fra teknologifanene. Gir verdiene direkte,
        siden spakene i nettleseren først oppdateres etter at denne runden er ferdig."""
        v = sek.verdier_fra(sek.hent_prod())
        for id in ider():
            ui.update_slider(id, value=v[id])
        return v

    def regn(v):
        with ui.Progress() as fremdrift:
            fremdrift.set(message="Regner …")
            figurer.set([svg_bilde(f) for f in sek.figurer(v)])

    @reactive.effect
    @reactive.event(aktiv)
    def _vis():
        # Regnes ut hver gang fanen åpnes, så den stemmer med teknologifanene.
        # Første gang settes spakene til utgangspunktet.
        if not aktiv():
            return
        with reactive.isolate():
            if not synkronisert["ja"]:
                synkronisert["ja"] = True
                regn(synkroniser())
            else:
                regn(fra_spakene())

    @reactive.effect
    @reactive.event(input.kjor)
    def _oppdater():
        regn(fra_spakene())

    @reactive.effect
    @reactive.event(input.tilbake)
    def _tilbakestill():
        # Tilbake til basis. Priser og driftstimer som er felles med teknologifanene
        # (økt 4a), flyttes der også.
        v = sek.verdier_fra(sek.prod_basis)
        for id in ider():
            ui.update_slider(id, value=v[id])
        regn(v)

    @render.ui
    def figur1():
        f = figurer()
        return f[0] if f else ui.p("Regner ut …", class_="text-muted")

    @render.ui
    def figur2():
        f = figurer()
        return f[1] if f and len(f) > 1 else None

    return input
