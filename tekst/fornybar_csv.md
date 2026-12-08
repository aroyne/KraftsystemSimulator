## Kolonnene i CSV-filene

Hver rad er én time; MW er derfor også MWh den timen.

Øverst i hver fil står forutsetningene du brukte: værår, tidspunkt og alt du har endret fra basisscenarioet (linjer som begynner med `#`). I Excel havner de i de første radene. I Python: `pd.read_csv(fil, sep=";", decimal=",", comment="#")` (Excel-formatet) eller `pd.read_csv(fil, comment="#")` (standardformatet).

Alle filene har `produksjon_MW` (strømproduksjonen).

**Vannkraft og elvekraft:** `temperatur_felt_C` (temperatur i nedbørfeltet, lavere enn ved stasjonen fordi feltet ligger høyere), `nedbor_felt_mm`, `snomagasin_mm` (vann som ligger som snø), `tilsig_m3_per_s` og `tilsig_MW` (vannet som renner inn, og effekten det tilsvarer), `flomtap_MW` (vann som må slippes forbi turbinene). Vannkraft med magasin har også `magasin_GWh` (energien i magasinet) og `fyllingsgrad` (0–1).
**Vind på land og havvind:** `vind_10m_m_per_s` (målt vind 10 m over bakken), `vind_navhoyde_m_per_s` (vinden i turbinens navhøyde).
**Solpark og sol på tak:** `innstraling_horisontal_W_per_m2` (målt på vannrett flate), `innstraling_panel_W_per_m2` (omregnet til panelet).
