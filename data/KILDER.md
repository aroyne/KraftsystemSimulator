# Kilder for værdata

Værdataene i denne mappen er hentet fra **Meteorologisk institutt** via
[Frost API](https://frost.met.no) den 2026-11-18, for årene 2015–2024.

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
