"""Lager datafilene til solcelleappen (apper/solceller/) fra originalfilene.

Kjøres én gang, av den som vedlikeholder appen (studentene trenger det ikke):

    python data/solceller/forbered.py ORIGINALMAPPE LINKE.h5 LAND.geojson GRENSER.geojson

  ORIGINALMAPPE    mappen med solceller_data_200614.xlsx og temp.csv
  LINKE.h5         LinkeTurbidities.h5 fra pvlib (pvlib/data/)
  LAND.geojson     ne_110m_land.geojson fra Natural Earth
  GRENSER.geojson  ne_110m_admin_0_boundary_lines_land.geojson fra Natural Earth

Krever i tillegg pandas, numpy, openpyxl og h5py. Lager:

  boler_20200614.csv     effekten fra vekselretteren (bare tid og effekt, uten serienumre)
  blindern_20200614.csv  temperaturen på Blindern (MET), tid i norsk normaltid (UTC+1)
  linke.npz              Linke-turbiditet per måned på et rutenett med 1° oppløsning (×20, uint8)
  verdenskart.json       land og landegrenser (lengde, bredde) med 0,1° oppløsning
"""

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

UT = Path(__file__).resolve().parent


def inverter(mappe):
    df = pd.read_excel(mappe / "solceller_data_200614.xlsx", header=3)
    ut = pd.DataFrame({
        # Vekselretteren logger i lokal tid (sommertid, UTC+2, i juni)
        "tid": pd.to_datetime(df["Time"]).dt.tz_localize("Europe/Oslo"),
        "effekt_W": df["AC Output Total Power (Active)(W)"].astype(float),
        "produsert_hittil_kWh": df["Daily Generation (Active)(kWh)"].astype(float),
    })
    ut["tid"] = ut["tid"].map(lambda t: t.isoformat())
    ut.to_csv(UT / "boler_20200614.csv", index=False)


def vaer(mappe):
    serier = {}
    for fil, navn in [("temp.csv", "temperatur_C")]:
        r = pd.read_csv(mappe / fil, sep=";", dtype=str, encoding="utf-8-sig")
        tid = pd.to_datetime(r.iloc[:, 2], dayfirst=True, errors="coerce")
        v = pd.to_numeric(r.iloc[:, 3].str.replace(",", "."), errors="coerce")
        s = pd.Series(v.values, index=tid).dropna()
        s = s[s.index.notna()]
        # «Norsk normaltid» er UTC+1 hele året
        s.index = s.index.tz_localize("Etc/GMT-1")
        serier[navn] = s
    ut = pd.DataFrame(serier)
    ut.index = [t.isoformat() for t in ut.index]
    ut.index.name = "tid"
    ut.to_csv(UT / "blindern_20200614.csv")


def linke(fil):
    import h5py
    with h5py.File(fil, "r") as f:
        lt = f["LinkeTurbidity"][:]          # 2160 × 4320 × 12, 1/12°, ×20
    # Snitt over blokker på 12 × 12 punkter: 1° × 1°, rad 0 er 90° N, kolonne 0 er 180° V
    blokk = lt.reshape(180, 12, 360, 12, 12).astype(float).mean(axis=(1, 3))
    np.savez_compressed(UT / "linke.npz", linke=np.round(blokk).astype(np.uint8))


def kart(land, grenser):
    def linjer(fil, ringer):
        ut = []
        for f in json.loads(Path(fil).read_text())["features"]:
            g = f["geometry"]
            deler = {"Polygon": [g["coordinates"]], "MultiPolygon": g["coordinates"],
                     "LineString": [[g["coordinates"]]], "MultiLineString": [g["coordinates"]]}[g["type"]]
            for del_ in deler:
                for ring in (del_ if ringer else del_):
                    ut.append([[round(x, 1), round(y, 1)] for x, y in ring])
        return ut
    data = {"land": linjer(land, True), "grenser": linjer(grenser, False)}
    (UT / "verdenskart.json").write_text(json.dumps(data, separators=(",", ":")))


if __name__ == "__main__":
    mappe, linke_h5, land, grenser = sys.argv[1:5]
    inverter(Path(mappe))
    vaer(Path(mappe))
    linke(linke_h5)
    kart(land, grenser)
    print("Ferdig:", *sorted(p.name for p in UT.iterdir()))
