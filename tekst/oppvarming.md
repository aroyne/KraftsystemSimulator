## Slik regner modellen: oppvarming og varmtvann

Fanen viser varmen i boligene og næringsbyggene på Energia, slik forbruket er valgt under *Forbruk → Husholdninger* og *Forbruk → Tjenesteyting og turisme*. Endrer du oppvarmingen der, endres den her.

**Varmebehovet** er varmen byggene trenger til romoppvarming og varmtvann, uansett hvordan den lages. Det kommer fra husholdnings- og tjenesteytingsmodellen.

**Oppvarmingsløsningene** dekker varmebehovet:

- **Panelovner, elkolber og elektriske beredere** gjør strøm om til like mye varme (virkningsgrad 100 %). Elektriske beredere taper i tillegg litt varme fra tanken.
- **Varmepumper** leverer varmen $Q$ med strømmen $Q/\text{COP}$. Resten, $Q - Q/\text{COP}$, er **omgivelsesvarme** hentet fra uteluft, berg eller luft innendørs. COP for luft-luft og bergvarme varierer med temperaturen time for time (se *Varme → Varmepumper*). Bereder med varmepumpe har COP ≈ 2,9, og næringsbyggenes varmepumper har en fast COP.
- **Vedovner** gir 75 % av energien i veden som varme i rommet. Resten går ut gjennom pipa.
- **Fjernvarme** kommer ferdig som varmt vann fra fjernvarmenettet (se *Varme → Fjernvarme og spillvarme*).

**Varmeflyten** (Sankey-diagrammet) fortsetter der energiflyten under *Energia i dag* slutter: strøm, ved og fjernvarme til boligene og næringsbyggene. Her kommer omgivelsesvarmen fra varmepumpene i tillegg. Den er gratis energi fra omgivelsene, og derfor gir varmepumpene mer varme enn strømmen de bruker.

**Effektfaktor for oppvarmingen samlet** er all varmen fra elektriske løsninger (panelovner, beredere og varmepumper) delt på strømmen de bruker.
