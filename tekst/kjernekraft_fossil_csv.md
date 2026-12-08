## Kolonnene i CSV-filene

Hver rad er én time; MW er derfor også MWh den timen.

Øverst i hver fil står forutsetningene du brukte: værår, tidspunkt og alt du har endret fra basisscenarioet (linjer som begynner med `#`). I Excel havner de i de første radene. I Python: `pd.read_csv(fil, sep=";", decimal=",", comment="#")` (Excel-formatet) eller `pd.read_csv(fil, comment="#")` (standardformatet).

- `tilgjengelig_MW`: effekten kraftverket kan levere den timen: installert effekt ganget med tilgjengeligheten (andelen av tiden kraftverket ikke står på grunn av feil og vedlikehold). For kjernekraft er reaktorene som har revisjon, trukket fra.
- `produksjon_MW`: strømproduksjonen. Kjernekraft produserer alt som er tilgjengelig. For kull og gass er produksjonen spredt jevnt over året, slik at den til sammen tilsvarer driftstimene du har valgt.
