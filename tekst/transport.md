## Slik regner modellen

- **Personbiler:** 0,5 biler per innbygger × 12 000 km per år, litt mindre i helgene og litt mer om sommeren.
- **Elbilens energibruk:**

$$\text{kWh/km} = 0{,}18 \cdot \big(1 + 0{,}012 \cdot (15~°\text{C} - T_\text{døgn})\big) \quad \text{når } T_\text{døgn} < 15~°\text{C}$$

  pluss 10 % tap i laderen. Ved −10 °C blir det ca. 30 % mer.
- **Lading:** døgnets energi fordeles på timene etter en ladeprofil (se `scenario/energia_basis.yaml`).
- **Fossilbil:** 6 liter per 100 km, 9,7 kWh og 2,5 kg CO₂ per liter.
- **Busser:** 60 km per innbygger per år, elbuss 1,3 kWh/km, lades mest om natten i depot.
- **Ferger:** 3 lokale elferger, 3 GWh hver per år, lades ved kai om dagen. En dieselferge bruker ca. 2,5 ganger så mye energi.
- **Tunge kjøretøy og maskiner:** energibehovet regnes som diesel per innbygger og år: lastebiler og varebiler 600 kWh, anleggsmaskiner 400 kWh og beredskap (ambulanse, brann, politi) 20 kWh. Varetransport og anleggsmaskiner går mest på hverdager. I basis er 10 % av varetransporten og 5 % av anleggsmaskinene elektriske. Elektrisk drift bruker ca. 35 % av energien i dieselen, fordi elmotoren er mye mer effektiv enn forbrenningsmotoren, og lades om natten.

## Kolonnene i CSV-filene

Hver rad er én time; MW er derfor også MWh den timen.

Øverst i hver fil står forutsetningene du brukte: værår, tidspunkt og alt du har endret fra basisscenarioet (linjer som begynner med `#`). I Excel havner de i de første radene. I Python: `pd.read_csv(fil, sep=";", decimal=",", comment="#")` (Excel-formatet) eller `pd.read_csv(fil, comment="#")` (standardformatet).

**Varmepumper:** `temperatur_C`, `kildetemperatur_C`, `cop`, `cop_carnot`.
**Termisk kraft:** `produksjon_MW` (strøm), `fjernvarme_MW`, `fjernvarmebehov_MW`, `brensel_MW`, `spillvarme_MW`, `tap_MW`, `co2_tonn`.
**Transport:** `el_personbiler_MW`, `el_busser_MW`, `el_ferger_MW`, `el_tunge_MW`, `el_totalt_MW`, `elbil_kWh_per_km`, `fossilt_drivstoff_MW`, `co2_tonn`.
