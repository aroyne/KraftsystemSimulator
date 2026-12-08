## Slik regner modellen: effekt fra anlegget

Modellen tar innstrålingen på panelet ($G$, i W/m²) fra klarværsmodellen (se fanen «Innstråling på panelet») for anlegget på Bøler. Fra den regnes effekten ut i tre steg.

**1. Temperaturen i cellene.** Cellene blir varmere enn lufta når sola skinner på dem. NOCT-modellen (*nominal operating cell temperature*) sier hvor mye:

$$T_c = T_\text{luft} + (\text{NOCT} - 20\,°\text{C}) \cdot \frac{G}{800\ \text{W/m}^2}$$

NOCT er celletemperaturen ved 800 W/m², 20 °C i lufta og litt vind. Den står i databladet for panelet, typisk 42–48 °C. Modellen tar ikke med at vinden kjøler panelene.

**2. Effekten fra panelene (likestrøm).** Merkeeffekten $P_\text{merke}$ er effekten ved standard testbetingelser (STC): 1000 W/m² og 25 °C i cellene. Den oppgis i Wp (watt-peak). Effekten øker omtrent proporsjonalt med innstrålingen, og avtar når cellene blir varmere:

$$P_\text{panel} = \frac{G}{1000\ \text{W/m}^2} \cdot P_\text{merke} \cdot \left(1 + \gamma \, (T_c - 25\,°\text{C})\right)$$

Temperaturkoeffisienten $\gamma$ er typisk −0,3 til −0,5 % per grad for silisiumpaneler.

**3. Vekselstrøm.** Vekselretteren gjør likestrømmen om til vekselstrøm med en virkningsgrad $\eta$ (typisk 95–98 %):

$$P_\text{AC} = P_\text{panel} \cdot N \cdot \eta$$

der $N$ er antall paneler.

**Det modellen ikke tar med:**
- skyer (modellen er for klarvær)
- skygge fra trær, piper og nabohus
- støv og snø på panelene
- at panelene utnytter lys som treffer skrått, litt dårligere (refleksjon i glasset)
- tap i ledninger
- at vekselretteren har en største effekt den kan levere

**Energien** er arealet under effektkurven. Det regnes ut med trapesmetoden både for modellen (verdier hvert 2. minutt) og for målingene (ujevne mellomrom).

**Å flytte måledataene i tid** endrer bare tidspunktene for målingene, ikke verdiene. Med det kan du teste om avviket mellom modell og måling kan skyldes en feil i tiden. Det kan for eksempel være en klokke som går feil, eller en forveksling av normaltid og sommertid.

**Anlegget på Bøler** har 15 paneler på 275 Wp, med helning 26° mot sør. Modellen bruker posisjonen til Oslo sentrum, 59,91° N, 10,75° Ø.
