"""
Laster ned værdata fra Meteorologisk institutt (Frost API) for Energia-simulatoren.

Energia er en fiktiv øy. Værdataene er ekte målinger fra norske stasjoner:
  - Landvik (SN38140, Grimstad): temperatur, nedbør, soltimer og solinnstråling
  - Ørland III (SN71550, Trøndelagskysten): vind

Bruk (fra rotmappen i repoet):
    python verktoy/hent_vaerdata.py                  # standard: 2015–2024
    python verktoy/hent_vaerdata.py --fra 2018 --til 2020

Krever en personlig nøkkel (client ID) fra https://frost.met.no, lagret i filen
frost_client_id.txt i rotmappen, eller i miljøvariabelen FROST_CLIENT_ID.

Resultat (i mappen data/):
    landvik_time.csv   timesverdier, Landvik
    orland_time.csv    timesverdier, Ørland
    landvik_dogn.csv   døgnverdier, Landvik
    KILDER.md          kildeangivelse og lisens

Alle tidspunkter er i UTC. Manglende målinger står som tomme celler; de fylles
ikke her, men i selve modellen, slik at rådataene er uendret fra MET.
"""

import argparse
import os
import sys
from datetime import date
from pathlib import Path

import pandas as pd
import requests

ROT = Path(__file__).resolve().parent.parent
DATAMAPPE = ROT / "data"
FROST_URL = "https://frost.met.no/observations/v0.jsonld"

# Hver datafil: stasjon, tidsoppløsning, og {Frost-element: kolonnenavn i CSV}
DATASETT = {
    "landvik_time": {
        "stasjon": "SN38140",
        "frekvens": "h",
        "elementer": {
            "air_temperature": "temperatur_C",
            "sum(precipitation_amount PT1H)": "nedbor_mm",
            "sum(duration_of_sunshine PT1H)": "soltid_min",
            "mean(surface_downwelling_shortwave_flux_in_air PT1H)": "solinnstraling_W_per_m2",
        },
    },
    "orland_time": {
        "stasjon": "SN71550",
        "frekvens": "h",
        "elementer": {
            "wind_speed": "vindhastighet_m_per_s",
            "air_temperature": "temperatur_C",
        },
    },
    "landvik_dogn": {
        "stasjon": "SN38140",
        "frekvens": "D",
        "elementer": {
            "mean(air_temperature P1D)": "temperatur_snitt_C",
            "min(air_temperature P1D)": "temperatur_min_C",
            "max(air_temperature P1D)": "temperatur_maks_C",
            "sum(precipitation_amount P1D)": "nedbor_mm",
            "sum(duration_of_sunshine P1D)": "soltimer_h",
        },
    },
}


def les_client_id():
    """Henter Frost-nøkkelen fra miljøvariabel eller fil."""
    nokkel = os.environ.get("FROST_CLIENT_ID")
    if nokkel:
        return nokkel.strip()
    fil = ROT / "frost_client_id.txt"
    if fil.exists():
        return fil.read_text().strip()
    sys.exit(
        "Fant ingen Frost-nøkkel. Registrer deg på https://frost.met.no og legg "
        "nøkkelen i filen frost_client_id.txt i rotmappen."
    )


def hent_ett_aar(client_id, stasjon, elementer, aar, oppløsning):
    """Henter alle elementene for én stasjon og ett år. Returnerer en lang tabell."""
    parametre = {
        "sources": stasjon,
        "elements": ",".join(elementer),
        "referencetime": f"{aar}-01-01/{aar + 1}-01-01",
        # 'default' gir hovedserien når en stasjon har flere sensorer/høyder
        "levels": "default",
        "timeoffsets": "default",
        # Noen stasjoner har også 10- og 30-minutters serier; vi vil bare ha én
        "timeresolutions": oppløsning,
    }
    svar = requests.get(FROST_URL, params=parametre, auth=(client_id, ""), timeout=120)
    if svar.status_code == 404:  # ingen data for denne perioden
        return pd.DataFrame(columns=["tid", "element", "verdi"])
    svar.raise_for_status()

    rader = []
    for tidspunkt in svar.json()["data"]:
        for obs in tidspunkt["observations"]:
            rader.append(
                {
                    "tid": tidspunkt["referenceTime"],
                    "element": obs["elementId"],
                    "verdi": obs["value"],
                }
            )
    return pd.DataFrame(rader)


def hent_datasett(client_id, navn, oppsett, fra_aar, til_aar):
    """Henter et helt datasett år for år og lager én bred tabell med fast tidsakse."""
    deler = []
    for aar in range(fra_aar, til_aar + 1):
        print(f"  {navn}: {aar} ...", end=" ", flush=True)
        oppløsning = "P1D" if oppsett["frekvens"] == "D" else "PT1H"
        df = hent_ett_aar(client_id, oppsett["stasjon"], oppsett["elementer"], aar, oppløsning)
        print(f"{len(df)} målinger")
        deler.append(df)

    lang = pd.concat(deler, ignore_index=True)
    lang["tid"] = pd.to_datetime(lang["tid"], utc=True)
    bred = lang.pivot_table(index="tid", columns="element", values="verdi", aggfunc="first")
    bred = bred.rename(columns=oppsett["elementer"])

    # Fast tidsakse uten hull, så manglende målinger blir synlige som tomme celler
    if oppsett["frekvens"] == "D":
        bred.index = bred.index.normalize()
    fullt = pd.date_range(
        f"{fra_aar}-01-01", f"{til_aar}-12-31 23:00", freq=oppsett["frekvens"], tz="UTC"
    )
    bred = bred.reindex(fullt)
    bred.index.name = "tid_utc"

    # Kolonner i fast rekkefølge, også om et element mangler helt
    kolonner = list(oppsett["elementer"].values())
    return bred.reindex(columns=kolonner)


def skriv_kilder(fra_aar, til_aar):
    tekst = f"""# Kilder for værdata

Værdataene i denne mappen er hentet fra **Meteorologisk institutt** via
[Frost API](https://frost.met.no) den {date.today().isoformat()}, for årene {fra_aar}–{til_aar}.

Lisens: [Creative Commons Navngivelse 4.0 (CC BY 4.0)](https://creativecommons.org/licenses/by/4.0/).
Kildeangivelse: «Data fra Meteorologisk institutt (MET Norway)».

| Fil | Stasjon | Innhold |
|---|---|---|
| `landvik_time.csv` | Landvik, SN38140 (Grimstad) | temperatur, nedbør, soltid, solinnstråling – per time |
| `orland_time.csv` | Ørland III, SN71550 | vindhastighet (10 m), temperatur – per time |
| `landvik_dogn.csv` | Landvik, SN38140 (Grimstad) | døgnsnitt/min/maks temperatur, nedbør, soltimer |

Alle tidspunkter er i UTC. Tomme celler betyr at målingen mangler hos MET.

Energia er en fiktiv øy. Dataene fra Landvik brukes som «værstasjonen på sørsiden
av øya», og vinddata fra Ørland representerer vindforhold som på trøndelagskysten.

Dataene lastes ned på nytt med `python verktoy/hent_vaerdata.py`.
"""
    (DATAMAPPE / "KILDER.md").write_text(tekst, encoding="utf-8")


def main():
    parser = argparse.ArgumentParser(description="Last ned værdata fra MET Frost.")
    parser.add_argument("--fra", type=int, default=2015, help="første år (standard 2015)")
    parser.add_argument("--til", type=int, default=2024, help="siste år (standard 2024)")
    args = parser.parse_args()

    client_id = les_client_id()
    DATAMAPPE.mkdir(exist_ok=True)

    for navn, oppsett in DATASETT.items():
        print(f"Henter {navn} ({oppsett['stasjon']})")
        df = hent_datasett(client_id, navn, oppsett, args.fra, args.til)
        fil = DATAMAPPE / f"{navn}.csv"
        df.to_csv(fil, float_format="%.2f")

        mangler = df.isna().mean() * 100
        print(f"  Lagret {fil.relative_to(ROT)}: {len(df)} rader")
        for kolonne, andel in mangler.items():
            print(f"    {kolonne:28s} mangler {andel:5.1f} %")

    skriv_kilder(args.fra, args.til)
    print("Ferdig. Se data/KILDER.md for kildeangivelse.")


if __name__ == "__main__":
    main()
