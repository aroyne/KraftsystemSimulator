# Data til solcelleappen (apper/solceller/)

Filene lages fra originalene med `forbered.py` i denne mappen.

| Fil | Innhold | Kilde og lisens |
|---|---|---|
| `boler_20200614.csv` | Effekt (vekselstrøm) og produsert energi fra et solcelleanlegg på et bolighus på Bøler i Oslo, 14. juni 2020. 15 paneler på 275 Wp, helning 26° mot sør. Tid i norsk sommertid (UTC+2). | Logg fra vekselretteren, publisert med tillatelse fra eieren. Serienumre og andre kolonner er fjernet. |
| `blindern_20200614.csv` | Lufttemperatur på Oslo – Blindern (SN18700), hvert 10. minutt, 14.–15. juni 2020. Tid i norsk normaltid (UTC+1). | Meteorologisk institutt (MET Norway), [seklima.met.no](https://seklima.met.no/), [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) |
| `linke.npz` | Linke-turbiditet per måned, snitt over ruter på 1° × 1° (verdi × 20). | Remund mfl. (2003), *Worldwide Linke turbidity information*, ISES Solar World Congress; tabellen som følger med [pvlib](https://github.com/pvlib/pvlib-python) (BSD-3). |
| `verdenskart.json` | Land og landegrenser, forenklet til 0,1°. | [Natural Earth](https://www.naturalearthdata.com/), 1:110 m (fritt, «public domain») |
