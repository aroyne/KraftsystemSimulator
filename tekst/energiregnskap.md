## Slik regner modellen: energiflyten

Diagrammet viser energien som strømmer gjennom Energia i løpet av året, i GWh. Bredden på hver strøm er energimengden, og fargen er energiformen.

- **Kilder (til venstre):** primærenergien. For brensel (uran, kull, avfall, naturgass, ved, bensin og diesel) er det energien i brenselet. For vann, vind og sol er det, som hos IEA og SSB, strømmen som produseres, pluss det som ikke kunne brukes. Krysser du av for det fysiske bildet, er det i stedet energien i vannet (stillingsenergi), i vinden gjennom rotorene og i solstrålingen som treffer panelene.
- **Kraftverk:** alle kraftverkene samlet. Varmekraftverkene gjør brenselet om til strøm, fjernvarme (kraftvarme og avfallsforbrenning) og spillvarme. Andelene kommer fra Carnot-modellen under *Varme → Varmekraftverk*.
- **Strøm:** produksjonen fordelt på sektorene og fjernvarmeanleggene. Strøm som bilene leverer tilbake (V2G), er trukket fra transporten, og batteriene står for et lite tap.
- **Fjernvarme:** varme fra kraftverkene, gasskjel, elkjel og varmepumper. En varmepumpe leverer strømmen den bruker pluss varmen den henter fra sjøvannet eller spillvarmen fra datasenteret.
- **Sluttbruk (til høyre):** energien som leveres til husholdningene, tjenesteytingen, industrien og transporten: strøm, fjernvarme, ved og drivstoff. Hva som skjer videre i sektorene, er ikke med. Varmepumpene i boligene og tapene i bilmotorer og vedovner vises derfor ikke.
- **Tap:** *Spillvarme* er varmen fra varmekraftverkene som ikke brukes. *Ikke utnyttet* er vann som renner forbi turbinene, og vind- og solkraft som må stoppes fordi ingen trenger strømmen (Energia har ingen kabel til fastlandet). *Tap i omdanningen* (bare i det fysiske bildet) er energien i vannet, vinden og solstrålingen som turbinene og solcellene ikke tar ut. *Andre tap* er tap i kjeler og batterier.

**Termodynamikkens 1. lov:** for hver node i midten er energien inn lik energien ut. Summen av kildene er lik sluttbruken pluss tapene.

**Det fysiske bildet:**

- **Vann:** strømmen delt på virkningsgraden til turbinen og generatoren (90 %).
- **Vind:** $\tfrac12 \rho A v^3$ for hver time, med vindhastigheten i navhøyden. Rotorarealet $A$ er valgt slik at turbinene tar ut 45 % av energien i vinden ved merkevind (Betz-grensen er 59 %).
- **Sol:** strømmen delt på virkningsgraden til panelene (20 %) og ytelsesfaktoren (80 %).

**Strøm og fjernvarme som manglet:** Er det ikke nok kraft eller fjernvarme, vises det som manglet som en egen kilde i rosa.
