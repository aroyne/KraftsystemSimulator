## Slik regner modellen: fjernvarme og spillvarme

**Fjernvarme:** fjernvarmebehovet fra husholdningene og tjenesteytingen (*Forbruk*) må dekkes hver time. **Avfallsforbrenningen** brukes alltid først, fordi avfallet må brennes uansett. Varmen følger strømmen, jevnt hele året, og varme som ikke trengs om sommeren, går til spille.

Resten dekkes av den kilden som gir **billigst varme den timen**, med den forventede strømprisen for timen (prognosen):

| Kilde | Kostnad per kWh varme |
|---|---|
| Spillvarme fra datasenteret (ca. 35 °C), løftet til 90 °C med varmepumpe | strømpris / COP, der COP $= 0{,}5 \cdot \frac{T_\text{varm}}{T_\text{varm} - T_\text{kald}} \approx 3{,}3$ |
| Sjøvannsvarmepumpe | strømpris / COP, COP fra Carnot med sjøtemperaturen (ca. 2,5) |
| Kraftvarme fra kjerne-, kull- eller gasskraft | (marginalkostnad for strømmen som kraftvarme − strømpris) / kWh varme per kWh strøm |
| Elkjel med varmelager | strømpris / 0,99 |
| Gasskjel | gasspris / 0,95 + CO₂ |

Når strømmen er billig, blir varmepumper og elkjel billigst. Når den er dyr, lønner det seg å lage strøm og varme samtidig i et kraftvarmeverk, fordi strømmen kan selges.

- **Kraftvarme:** kraftverket produserer varmen som trengs, og strømmen som følger med, byr inn til 0 i markedet. Resten av kraftverket byr inn som vanlig. Som kraftvarme er den elektriske virkningsgraden lavere (Carnot med kondensator ved 100 °C, som under *Varme → Varmekraftverk*), så hver kWh strøm krever mer brensel.
- **Elkjel med varmelager:** kjøper strøm i markedet og fyller lageret når strømmen er billig. Har du en gasskjel, kjøper elkjelen bare strøm som er billigere enn varme fra gasskjelen. Det elkjelen ikke dekker, tar gasskjelen.
- Det som ikke dekkes, er *mangel på fjernvarme*.

Strømmen til varmepumpene og elkjelen er en del av strømforbruket (`el_fjernvarme_MW`).

**Spillvarme:** energien i brenselet som verken blir strøm eller brukt fjernvarme. For et varmekraftverk i kondensdrift er det varmen til kjølevannet pluss tapet i røykgassen, med andelene fra Carnot-modellen under *Varme → Varmekraftverk* (for kullkraft ca. 1,5 kWh spillvarme per kWh strøm). Som kraftvarme går bare røykgasstapet tapt. For avfallsforbrenningen kommer varme som ikke trengs om sommeren i tillegg, og for datasenteret spillvarmen som ikke brukes til fjernvarme.

Anleggene du velger her, er en del av Energia, sammen med kraftverkene under *Kraftsystem → Eget kraftsystem*. **Oppdater Energia** kjører hele kraftsystemet på nytt, fordi varmeanleggene og kraftverkene påvirker hverandre gjennom strømprisen.
