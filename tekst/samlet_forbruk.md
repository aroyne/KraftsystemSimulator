## Kolonnene i CSV-filene

Hver rad er én time. Tallene i megawatt (MW) er derfor også energien i megawattimer (MWh) den timen. Alle filene har `temperatur_C` (utetemperatur) og `el_totalt_MW` (sum strømforbruk).

Øverst i hver fil står forutsetningene du brukte: værår, tidspunkt og alt du har endret fra basisscenarioet (linjer som begynner med `#`). I Excel havner de i de første radene. I Python: `pd.read_csv(fil, sep=";", decimal=",", comment="#")` (Excel-formatet) eller `pd.read_csv(fil, comment="#")` (standardformatet).

**Tjenesteyting:** `el_oppvarming_MW`, `el_varmtvann_MW`, `el_belysning_MW`, `el_utstyr_MW`, `el_kjoling_MW` (strøm per formål), `el_kontor_MW` osv. (strøm per byggtype), `varmebehov_MW`, `kjolebehov_MW`, `fjernvarme_MW`, og solcellekolonnene som for husholdningene.

**Industri:** `el_datasenter_MW`, `el_ammoniakk_MW`, `el_aluminium_MW`, `pue_datasenter`, `spillvarme_datasenter_MW`, `hydrogen_tonn_per_time`.

**Samlet:** `el_husholdninger_MW`, `el_tjenesteyting_MW`, `el_industri_MW`, `el_transport_MW`, `sol_tak_MW`, `el_fra_nettet_MW`, `fjernvarme_MW`, `spillvarme_datasenter_MW`.
