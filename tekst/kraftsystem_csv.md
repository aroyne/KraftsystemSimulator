## Kolonnene i CSV-filene

Hver rad er én time; MW er derfor også MWh den timen.

Øverst i hver fil står forutsetningene du brukte: værår, tidspunkt og alt du har endret fra basisscenarioet (linjer som begynner med `#`). I Excel havner de i de første radene. I Python: `pd.read_csv(fil, sep=";", decimal=",", comment="#")` (Excel-formatet) eller `pd.read_csv(fil, comment="#")` (standardformatet).

**Kraftsystem:** `el_husholdninger_MW`, `el_tjenesteyting_MW`, `el_industri_MW` (med fleksibel ammoniakk), `el_transport_MW` (med smart lading), `el_totalt_MW`, `lading_batteri_MW`, `prod_<teknologi>_MW` (produksjon per teknologi, batterier og bilbatterier er det de leverer), `mangel_MW`, `overskudd_tapt_MW` (sum), `tapt_<kilde>_MW` (tapt overskudd per kilde; `tapt_vannkraft_MW` er vann som rant over), `pris_NOK_per_kWh`, `prissetter`, `magasin_fyllingsgrad`, `magasin_normal`, `vannverdi_NOK_per_kWh`, `vann_flomtap_MW`, `batteri_ladenivaa`, `bilbatterier_ladenivaa`, `hydrogenlager_fylling`, `varmelager_fylling` (andeler, 0–1), `el_fjernvarme_MW` (strøm til varmepumper og elkjel), `fjernvarmebehov_MW`, `varme_<kilde>_MW` (fjernvarme per kilde), `varme_mangel_MW`, `spillvarme_<kilde>_MW` og `spillvarme_totalt_MW` (varme som går tapt), `fjernvarme_husholdninger_MW` og `fjernvarme_tjenesteyting_MW` (fjernvarmebehovet per sektor), `ved_MW` (energien i veden som brennes i boligene), `fossilt_drivstoff_MW` (energien i bensinen og dieselen i transporten).

**Kraftmarked:** forbruk, pris, prissetter, vannverdi og produksjon per teknologi.
