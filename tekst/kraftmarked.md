## Slik regner modellen

Hver time sorteres **salgsbudene** fra billigst til dyrest:

| Hvem | Bud (NOK/kWh) |
|---|---|
| Sol, vind, elvekraft, avfall | marginalkostnaden, nesten 0 |
| Kjernekraft | 0,10. Minst 50 % må produseres uansett (byr inn til 0) |
| Vannkraft med magasin | vannverdien (se under) |
| Batterier og bilbatterier | forventet pris resten av døgnet, pluss tap og slitasje |
| Kull, gass, gassturbin | brensel / virkningsgrad + CO₂-pris × utslipp + variabel drift |

**Kjøpsbudene** er forbruket (må dekkes, byr inn med pristaket), og fleksibelt forbruk: batterier, smart lading og elektrolysøren kjøper bare hvis prisen er lavere enn verdien av å lagre strømmen.

Markedet tar med salgsbud, billigst først, til forbruket er dekket. **Prisen** er budet fra det dyreste kraftverket som trengs. Alle som produserer, får den samme prisen. Er det ikke nok, settes prisen til **pristaket** på 46 NOK/kWh (4000 €/MWh, som i Nord Pool).

**Vannverdi:** vannet i magasinet kan brukes nå eller spares til senere. Det er verdt mer jo mindre det er igjen:

$$\text{vannverdi} = \text{vannverdi ved normal fylling} \times e^{(\text{normal fylling} - \text{fylling})/0{,}12}$$

*Normal fylling* er det fyllingen ville vært et gjennomsnittsår, med lavest fylling (15 %) i slutten av april, før snøsmeltingen. Er magasinet 12 prosentpoeng lavere enn normalt, er vannet 2,7 ganger så mye verdt. Vannverdien går aldri under 0,05 NOK/kWh, slik at vannet spares når det blåser og sola skinner. Vann som ellers ville rent over fordi magasinet er fullt, byr inn til 0.

**Batterier og andre lagre** trenger å vite hva strømmen blir verdt senere. Først kjøres året én gang uten lagrene. Det gir en prognose for prisen. Verdien av lagret strøm er snittet av prognosen de neste 24 timene. Batteriet lader når prisen er lavere enn denne verdien (justert for tap), og leverer når den er høyere.

**Inntekt** for et kraftverk er pris × produksjon summert over alle timene. **Oppnådd pris** er inntekten delt på produksjonen.
