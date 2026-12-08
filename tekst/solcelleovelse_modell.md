## Slik regner modellen: solens posisjon

For hvert tidspunkt regnes det ut hvor på himmelen sola står, sett fra stedet du har valgt:

- **Solhøyden** er vinkelen over horisonten. Zenitvinkelen $\theta_z = 90° - \text{solhøyden}$ er vinkelen fra loddlinjen.
- **Asimut** er retningen til sola langs horisonten, målt fra nord med klokka: 90° er øst, 180° er sør og 270° er vest.

Begge avhenger av breddegraden, av datoen (jordaksen heller 23,4° i forhold til jordbanen, så sola står høyest på himmelen i juni på den nordlige halvkulen) og av tiden på døgnet. Modellen bruker formlene til NOAA (Meeus). Den regner også med at atmosfæren bøyer lyset litt (lysbrytning), så sola ses litt over horisonten før den egentlig er der.

**Klokkeslett.** Klokka følger en tidssone, ikke sola. Normaltid er UTC + et helt antall timer, og om sommeren stilles klokka én time fram i mange land. Når du klikker på kartet, foreslås tidssonen ut fra lengdegraden (15° per time). Virkelige tidssoner følger ofte landegrensene; Spania bruker for eksempel UTC+1, selv om lengdegraden passer med UTC. Derfor kan sola stå høyest godt etter kl. 12.

## Slik regner modellen: innstråling i klarvær

Utenfor atmosfæren er innstrålingen vinkelrett på solstrålene om lag 1366 W/m² (solkonstanten). Den varierer med ±3 % gjennom året, fordi avstanden til sola varierer. På vei gjennom atmosfæren blir lyset svekket og spredt. Jo lavere sola står, desto lenger vei gjennom lufta (større *luftmasse*), og desto mer svekkes lyset.

Modellen er klarværsmodellen til Ineichen og Perez (2002), som pvlib også bruker. Den gir tre størrelser:

- **DNI** (direkte normalstråling): lyset rett fra sola, målt vinkelrett på strålene
- **DHI** (diffus horisontal stråling): lyset som er spredt i atmosfæren og kommer fra hele himmelen
- **GHI** (global horisontal stråling): alt lyset på en vannrett flate, $\text{GHI} = \text{DNI} \cos\theta_z + \text{DHI}$

Hvor klar lufta er (støv, vanndamp, partikler), beskrives av *Linke-turbiditeten*. Den varierer med sted og årstid, og hentes fra en database med månedsverdier (Remund mfl., 2003). I appen er databasen forenklet til ett tall per grad bredde og lengde. Høyden over havet betyr også noe: høyt til fjells er det mindre luft over deg.

Modellen gjelder en dag **uten skyer**. Skyer kan ta bort det meste av den direkte strålingen. Derfor er den virkelige innstrålingen lavere, særlig i et land med mye skyer.

## Slik regner modellen: innstråling på panelet

Panelet har en **helning** $\beta$ (0° er vannrett, 90° er loddrett, som på en vegg) og en **retning** (asimut, som for sola). Innstrålingen på panelet (POA, *plane of array*) har tre deler:

1. **Direkte stråling fra sola:** $\text{DNI} \cdot \cos\theta$. Her er $\theta$ vinkelen mellom solstrålene og normalen til panelet. Står sola bak panelet, er denne delen null.
2. **Diffus stråling fra himmelen**, etter modellen til Hay og Davies (1980). En del av det diffuse lyset kommer fra området rundt sola og behandles som direkte stråling. Resten kommer jevnt fra den delen av himmelen panelet ser, $(1 + \cos\beta)/2$.
3. **Lys som reflekteres fra bakken:** $\text{GHI} \cdot \rho \cdot (1 - \cos\beta)/2$. Her er $\rho = 0{,}25$ andelen bakken reflekterer (albedo). Snø reflekterer mye mer.

**Energien i løpet av en dag** er summen av innstrålingen ganger tiden, altså arealet under kurven: $E = \sum P \, \Delta t$. Med verdier hvert 5. minutt blir $\Delta t = 5/60$ time, og W/m² ganger timer gir Wh/m².

**Hele året:** Innstrålingen regnes for hver time i et helt år, for alle helninger (hver 5. grad) og retninger (hver 10. grad). Fargekartet viser summen over året, og stjernen viser den beste kombinasjonen. Alt innenfor den stiplede linjen gir høyst 2 % mindre enn det beste. Optimum er altså flatt: helning og retning kan variere en god del uten at det betyr mye for hvor mye energi panelet får.

## Kilder

- NOAA Solar Calculator (formler fra J. Meeus, *Astronomical Algorithms*, 1991)
- P. Ineichen og R. Perez (2002): A new airmass independent formulation for the Linke turbidity coefficient. *Solar Energy* 73, 151–157
- J. Remund mfl. (2003): Worldwide Linke turbidity information. ISES Solar World Congress. Tabellen følger med [pvlib](https://pvlib-python.readthedocs.io/)
- J. E. Hay og J. A. Davies (1980): Calculations of the solar radiation incident on an inclined surface
- Modellene gir det samme som Python-biblioteket [pvlib](https://pvlib-python.readthedocs.io/) (versjon 0.16), innenfor noen få W/m²
