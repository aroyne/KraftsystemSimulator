"""Scenario: lagre og åpne alt som er valgt for Energia, og ferdige eksempelscenarioer.

Det som lagres, er verdiene i kontrollene (skyveknapper, nedtrekkslister og avkrysninger) i
fanene som bestemmer Energia: forbruksfanene, Eget kraftsystem og Fjernvarme og spillvarme, pluss
parametrene som er hentet fra Kraftverk-fanene med «Bruk i Energia». Laber lagres ikke.

Hvilke kontroller fanene har, og basisverdiene deres, leses rett fra brukergrensesnittet til fanene.
Da kommer nye skyveknapper med av seg selv.

Filen er YAML: én del per fane med {kontroll: verdi}. Kontroller som mangler i filen, får
basisverdien. Eksempelscenarioene (scenario/eksempler/*.yaml) har derfor bare det som er endret.
"""

import math
import re
from datetime import datetime
from pathlib import Path

import yaml
from htmltools import TagList
from shiny import module, reactive, render, ui

from felles import Sektor, forklaring_ui

VERSJON = 1
# Kontroller som ikke er forutsetninger (bare hva som vises), og som ikke lagres
IKKE_LAGRE = ("uke",)


# ===========================================================================
# Kontrollene i fanene, lest fra brukergrensesnittet
# ===========================================================================

def _er_tag(t):
    return hasattr(t, "name") and hasattr(t, "attrs") and hasattr(t, "children")


def _barn(tag):
    if _er_tag(tag):
        return list(tag.children)
    if isinstance(tag, (list, tuple)) or type(tag).__name__.endswith("TagList"):
        return list(tag)
    return []


def _tekst(tag):
    if isinstance(tag, str):
        return tag
    return "".join(_tekst(b) for b in _barn(tag))


def _finn(tag, test):
    if _er_tag(tag) and test(tag):
        yield tag
    for b in _barn(tag):
        yield from _finn(b, test)


def _tall(x):
    v = float(x)
    return int(v) if v == int(v) else v


def kontroller(tagtre, prefiks):
    """{lokal id: beskrivelse} for kontrollene i en fane (id-ene i treet har formen «prefiks-id»)."""
    ut = {}
    tagtre = TagList(tagtre).tagify()   # f.eks. layout_sidebar gir et kort-objekt, ikke en Tag
    for boks in _finn(tagtre, lambda t: "shiny-input-container" in (t.attrs.get("class") or "")):
        etikett = next(_finn(boks, lambda t: t.name == "label"), None)
        for t in _finn(boks, lambda t: t.name in ("input", "select") and t.attrs.get("id")):
            fid = t.attrs["id"]
            if not fid.startswith(prefiks + "-"):
                continue
            lid = fid[len(prefiks) + 1:]
            # Væråret i forbruksfanene gjelder bare den fanen; Energia bruker væråret i kraftsystemet
            if lid in IKKE_LAGRE or lid == "aar" and prefiks != "system":
                continue
            klasse = t.attrs.get("class") or ""
            if "js-range-slider" in klasse:
                ut[lid] = {"type": "skyv", "navn": _tekst(etikett).strip(), "basis": _tall(t.attrs["data-from"]),
                           "min": _tall(t.attrs["data-min"]), "max": _tall(t.attrs["data-max"]),
                           "steg": _tall(t.attrs["data-step"])}
            elif t.name == "select":
                valg = {o.attrs["value"]: _tekst(o).strip() for o in _finn(t, lambda o: o.name == "option")}
                valgt = [o.attrs["value"] for o in _finn(t, lambda o: o.name == "option" and "selected" in o.attrs)]
                ut[lid] = {"type": "velg", "navn": _tekst(etikett).strip(), "valg": valg,
                           "basis": valgt[0] if valgt else next(iter(valg))}
            elif t.attrs.get("type") == "checkbox":
                ut[lid] = {"type": "kryss", "navn": _tekst(boks).strip(), "basis": "checked" in t.attrs}
    return ut


def _rens(k, v):
    """Verdien fra en fil, gjort gyldig for kontrollen k (eller None hvis den ikke kan brukes)."""
    try:
        if k["type"] == "skyv":
            v = float(v)
            if not math.isfinite(v):
                return None
            v = min(max(v, k["min"]), k["max"])
            return _tall(round(round((v - k["min"]) / k["steg"]) * k["steg"] + k["min"], 6))
        if k["type"] == "velg":
            return str(v) if str(v) in k["valg"] else None
        return bool(v)
    except (TypeError, ValueError):
        return None


def _lik(a, b):
    if isinstance(a, (int, float)) and isinstance(b, (int, float)) and not isinstance(a, bool):
        return abs(a - b) < 1e-6
    return a == b


def _vis(k, v):
    if k["type"] == "velg":
        return k["valg"].get(v, v)
    if k["type"] == "kryss":
        return "ja" if v else "nei"
    return f"{v:g}".replace(".", ",")


# ===========================================================================
# Fanen
# ===========================================================================

def _eksempler():
    her = Path(__file__).resolve().parent
    for mappe in (her / "scenario" / "eksempler", her.parent / "scenario" / "eksempler"):
        if mappe.exists():
            ut = {}
            for fil in sorted(mappe.glob("*.yaml")):
                data = yaml.safe_load(fil.read_text(encoding="utf-8")) or {}
                ut[fil.stem] = data
            return ut
    return {}


class Lagring(Sektor):
    """faner: [(nøkkel, navn, Sektor)] for fanene som lagres; system: Kraftsystem."""

    forklaring = ["scenario"]

    def __init__(self, faner, system):
        self.faner = faner
        self.system = system
        self.alle = {}   # nøkkel → (Sektor, input); fylles inn av serveren
        self.kontroller = {n: kontroller(sek.lag_ui(n), n) for n, _, sek in faner}
        self.navn = {n: navn for n, navn, _ in faner}
        eks = _eksempler()
        rekkefolge = sorted(eks, key=lambda k: (eks[k].get("rekkefolge", 99), k))
        self.eksempler = {"basis": {"navn": "Energia i dag (basis)",
                                    "beskrivelse": "Utgangspunktet: Energia slik den er i dag."}}
        self.eksempler.update({k: eks[k] for k in rekkefolge})

    def lag_ui(self, id):
        return lagring_ui(id, self)

    def lag_server(self, id, aktiv):
        return lagring_server(id, self, aktiv)

    def plott(self, aar):
        return {}

    # --- Verdiene ------------------------------------------------------------
    def verdier(self):
        """{fane: {kontroll: verdi}} slik de er nå."""
        return {f: {lid: self.alle[f][1][lid]() for lid in kk} for f, kk in self.kontroller.items()}

    def endret(self, verdier, teknologi):
        """Linjer «Fane: kontroll: basis → nå» for det som er endret fra basis."""
        linjer = []
        for f, kk in self.kontroller.items():
            for lid, k in kk.items():
                v = verdier[f].get(lid, k["basis"])
                if not _lik(v, k["basis"]):
                    linjer.append(f"{self.navn[f]}: {k['navn']}: {_vis(k, k['basis'])} → {_vis(k, v)}")
        from system import teknologi_tekst
        linjer += [f"Fra Kraftverk-fanene: {re.sub('<[^>]+>', '', t)}" for t in teknologi_tekst(teknologi)]
        return linjer

    def til_fil(self):
        verdier = self.verdier()
        teknologi = self.system.teknologi()
        endret = self.endret(verdier, teknologi)
        hode = [f"Energia-scenario (FYS1030, UiO), lagret {datetime.now():%d.%m.%Y kl. %H:%M}",
                "Åpnes i appen under Scenario → Åpne scenario.", ""]
        hode += (["Endret fra basis (Energia i dag):"] + [f"  {l}" for l in endret]) if endret else \
            ["Alt er som i basis (Energia i dag)."]
        data = {"energia_scenario": VERSJON, **verdier}
        if teknologi:
            data["bruk_i_energia"] = teknologi
        tekst = "\n".join(f"# {l}".rstrip() for l in hode) + "\n\n"
        return tekst + yaml.safe_dump(data, allow_unicode=True, sort_keys=False)

    def fra_data(self, data):
        """Målverdier for alle kontrollene fra et (kanskje ufullstendig) scenario, og advarsler."""
        if not isinstance(data, dict):
            raise ValueError("Filen er ikke et Energia-scenario.")
        advarsler = []
        maal = {}
        for f, kk in self.kontroller.items():
            fra_fil = data.get(f) or {}
            if not isinstance(fra_fil, dict):
                fra_fil = {}
            maal[f] = {}
            for lid, k in kk.items():
                v = k["basis"]
                if lid in fra_fil:
                    r = _rens(k, fra_fil[lid])
                    if r is None:
                        advarsler.append(f"{self.navn[f]}: ugyldig verdi for «{k['navn']}» – basis brukt.")
                    else:
                        v = r
                maal[f][lid] = v
            # Andeler som skal summere til 100 % (f.eks. oppvarming), skaleres ned hvis de er for store
            sektor = next(s for n, _, s in self.faner if n == f)
            for ider, rest in sektor.andeler().values():
                total = sum(maal[f][i] for i in ider)
                if total > 100:
                    for i in ider:
                        maal[f][i] = _rens(kk[i], math.floor(maal[f][i] * 100 / total / kk[i]["steg"]) * kk[i]["steg"])
                    advarsler.append(f"{self.navn[f]}: andelene var til sammen {total:g} %, og er skalert ned så "
                                     f"de ikke er over 100 % ({rest.lower()} er resten).")
            ukjente = [lid for lid in fra_fil if lid not in kk]
            if ukjente:
                advarsler.append(f"{self.navn[f]}: ukjente kontroller ble hoppet over: {', '.join(ukjente)}.")
        teknologi = data.get("bruk_i_energia") or {}
        if not isinstance(teknologi, dict):
            teknologi = {}
        return maal, teknologi, advarsler


@module.ui
def lagring_ui(sek: Lagring):
    eks = ui.div(*[
        ui.div(
            ui.input_action_button(f"eks_{k}", e["navn"], class_="btn-outline-primary btn-sm",
                                   style="min-width:210px"),
            ui.span(e.get("beskrivelse", ""), class_="small text-muted"),
            class_="d-flex gap-3 align-items-center mb-2",
        ) for k, e in sek.eksempler.items()
    ])
    return ui.div(
        ui.p(ui.HTML(
            "Et scenario er alt du har valgt for Energia: forbruket under <b>Forbruk</b>, kraftverkene og "
            "lagrene under <b>Kraftsystem → Eget kraftsystem</b>, fjernvarmeanleggene under <b>Varme → "
            "Fjernvarme og spillvarme</b>, det du har satt inn med «Bruk i Energia», og væråret. Labene "
            "(Varmepumper, Varmekraftverk og de enkelte kraftverkene) lagres ikke."), style="max-width:900px"),
        ui.layout_columns(
            ui.card(
                ui.card_header("Lagre og åpne"),
                ui.download_button("lagre", "Lagre scenario", class_="btn-primary"),
                ui.p("Lagrer en tekstfil (YAML) med alle valgene. Øverst i filen står det som er endret.",
                     class_="small text-muted"),
                ui.input_file("fil", "Åpne scenario", accept=[".yaml", ".yml", ".txt"],
                              button_label="Velg fil …", placeholder="Ingen fil valgt"),
                ui.output_ui("melding"),
            ),
            ui.card(
                ui.card_header("Ferdige scenarioer"),
                ui.p("Setter alle valgene for Energia. Det du har valgt selv, forsvinner, så lagre først "
                     "hvis du vil ta vare på det.", class_="small text-muted"),
                eks,
            ),
            col_widths={"sm": (12, 12), "lg": (5, 7)},
        ),
        ui.tags.h5("Hva er endret fra basis?", class_="mt-3"),
        ui.output_ui("endret"),
        forklaring_ui(sek),
        class_="p-3", style="max-width:1300px",
    )


@module.server
def lagring_server(input, output, session, sek: Lagring, aktiv):
    rot = session.root_scope()
    venter = reactive.value(None)   # (mål, frist) mens kontrollene oppdateres i nettleseren
    beskjed = reactive.value(None)   # (tekst, advarsler) etter at et scenario er åpnet

    def sett(maal, teknologi, tekst, advarsler=()):
        """Setter kontrollene i nettleseren; Energia regnes ut når de har fått de nye verdiene."""
        with reactive.isolate():
            na = sek.verdier()
        for f, kk in sek.kontroller.items():
            for lid, k in kk.items():
                v = maal[f][lid]
                if _lik(na[f][lid], v):
                    continue
                fid = f"{f}-{lid}"
                if k["type"] == "skyv":
                    ui.update_slider(fid, value=v, session=rot)
                elif k["type"] == "velg":
                    ui.update_select(fid, selected=v, session=rot)
                else:
                    ui.update_checkbox(fid, value=v, session=rot)
        sek.system.teknologi.set(teknologi)
        beskjed.set((tekst, list(advarsler), True))
        venter.set((maal, datetime.now().timestamp() + 10))

    @reactive.effect
    def _naar_klar():
        v = venter()
        if v is None:
            return
        maal, frist = v
        na = sek.verdier()
        klar = all(_lik(na[f][lid], maal[f][lid]) for f in maal for lid in maal[f])
        if not klar and datetime.now().timestamp() < frist:
            reactive.invalidate_later(0.3)
            return
        with reactive.isolate():
            venter.set(None)
            # Energia (og forbruksfanene som allerede er regnet ut) regnes ut på nytt
            for f, (s, _) in sek.alle.items():
                if getattr(s, "tilstand", None) and s.tilstand["resultat"]() is not None:
                    s.utloser.set(s.utloser() + 1)
            sek.system.utloser.set(sek.system.utloser() + 1)

    for k, e in sek.eksempler.items():
        def lag(k=k, e=e):
            @reactive.effect
            @reactive.event(input[f"eks_{k}"])
            def _eksempel():
                maal, teknologi, adv = sek.fra_data(e.get("scenario") or {})
                sett(maal, teknologi, f"Scenarioet «{e['navn']}» er satt inn.", adv)
        lag()

    @reactive.effect
    @reactive.event(input.fil)
    def _aapne():
        filer = input.fil()
        if not filer:
            return
        try:
            data = yaml.safe_load(Path(filer[0]["datapath"]).read_text(encoding="utf-8"))
            maal, teknologi, adv = sek.fra_data(data)
        except Exception as feil:   # noqa: BLE001 – vis feilen i stedet for å krasje
            beskjed.set((f"Kunne ikke åpne {filer[0]['name']}: {feil}", [], False))
            return
        sett(maal, teknologi, f"Scenarioet i {filer[0]['name']} er satt inn.", adv)

    @render.ui
    def melding():
        m = beskjed()
        if m is None:
            return None
        tekst, adv, ok = m
        if not ok:
            return ui.p(ui.strong(tekst), style="color:#b54708")
        status = "Regner ut Energia …" if venter() is not None else \
            "Energia er regnet ut på nytt – se Energia i dag."
        return ui.div(
            ui.p(ui.strong(tekst), " ", status, class_="mb-1"),
            *[ui.p(a, class_="small mb-0", style="color:#b54708") for a in adv],
        )

    @render.ui
    def endret():
        linjer = sek.endret(sek.verdier(), sek.system.teknologi())
        if not linjer:
            return ui.p("Ingenting – alt er som i basis (Energia i dag).", class_="text-muted")
        return ui.tags.ul(*[ui.tags.li(l) for l in linjer], style="max-width:1000px")

    @render.download_button(filename=lambda: f"energia_scenario_{datetime.now():%Y%m%d_%H%M}.yaml",
                     media_type="text/yaml")
    def lagre():
        with reactive.isolate():
            yield sek.til_fil().encode("utf-8")

    return input
