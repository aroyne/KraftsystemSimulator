## Slik regner modellen

Simuleringen går time for time gjennom året. Hver time:

1. **Forbruket** fra fanen *Forbruk* må dekkes. Solceller på tak er med som produksjon.
2. **Tilgjengelig produksjon** regnes ut med de samme modellene som under *Kraftverk*: vind fra vindhastigheten, sol fra innstrålingen, elvekraft og tilsig til magasinet fra nedbør og snøsmelting, kjernekraft med revisjon om sommeren. Varmekraftverk kan levere installert effekt × tilgjengelighet. Avfallsforbrenningen går jevnt som kraftvarme. Du velger hvor stor andel av restavfallet som brennes; alt avfallet gir ca. 5 MW strøm.
3. **Markedet** bestemmer hvem som produserer (se *Kraftmarked* under). Det gir den billigste driften med kraftverkene og lagrene du har bygget.
4. **Mangel:** er ikke tilgjengelig produksjon og lagring nok, blir noe forbruk ikke dekket. For elbiler med smart lading eller V2G og for fleksibel ammoniakk er mangelen det de faktisk gikk glipp av: kjøringen bilbatteriene ikke fikk dekket og hydrogenet fabrikken manglet. Ladebehovet som står udekket time etter time, telles bare én gang. Dette regnes også med i forbruket, så mangelen er alltid en del av forbruket.
5. **Overskudd:** sol, vind og avfall som ikke trengs og ikke kan lagres, går tapt. Det samme gjør vann som renner over når magasinet er fullt.

**Vannmagasinet:** fyllingen endres med $\text{tilsig} - \text{produksjon}$. Magasinstørrelsen er en andel av et normalt års tilsig. Året starter med normal fylling for 1. januar.

**Batterier:** energi (MWh) og effekt (MW) velges hver for seg. 90 % av strømmen kommer tilbake (tur–retur).

**Elbilene** regnes som ett stort batteri: antall elbiler × 60 kWh. Kjøringen tapper batteriet etter en fast døgnprofil (samme energi per døgn som i transportmodellen).
- **Ustyrt lading og nattlading:** fast ladeprofil, som under *Forbruk → Transport*.
- **Smart lading:** bilene lader når strømmen er billig. Batteriet holdes mellom 65 % og 80 %. Kommer det under 65 %, lades det uansett pris.
- **V2G:** bilene kan også levere strøm tilbake. Deltakerne godtar at batteriet tappes ned til nivået du velger. Effekten begrenses av hvor mange biler som står koblet til en lader på 7 kW (ca. 85 % om natten, 30 % midt på dagen). Hver kWh som leveres tilbake, gir 0,40 NOK i ekstra slitasje på batteriet.

**Ammoniakkfabrikken** må lage like mye ammoniakk hele året. En elektrolysør som er større enn snittbehovet, kan lage ekstra hydrogen når strømmen er billig og lagre det. Når strømmen er dyr, går fabrikken på hydrogen fra lageret.

**Fjernvarme:** fjernvarmebehovet fra husholdningene og tjenesteytingen (fanen *Forbruk*) må dekkes hver time. **Avfallsforbrenningen** brukes alltid først, fordi avfallet må brennes uansett. Varmen følger strømmen, jevnt hele året, og varme som ikke trengs om sommeren, går til spille.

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

**Kostnader:** årskostnad = investering × annuitetsfaktor + fast drift + brensel og CO₂ (som under *Kraftverk → Sammenlign kostnader*). Kostnad per kWh = samlet årskostnad / strømforbruket. Bilbatteriene har ingen investering (bilene finnes allerede), bare slitasje. Avfallsforbrenningen betales av avfallsgebyret og regnes som gratis her. Varmeanleggene (varmepumper, elkjel, gasskjel) får ingen inntekt i strømmarkedet, og varmesalg fra kraftvarmeverkene er ikke med i inntektene.
