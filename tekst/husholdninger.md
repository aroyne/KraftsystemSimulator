## Slik regner modellen

**Romoppvarming.** Et hus taper varme gjennom vegger, vinduer, tak og ventilasjon. Varmetapet er større jo kaldere det er ute:

$$\text{varmebehov} = \text{varmetapstall} \times \text{areal} \times (T_\text{inne} - T_\text{ute}) - \text{internt varmetilskudd}$$

*Varmetapstallet* sier hvor godt huset er isolert (lavt tall = godt isolert). *Internt varmetilskudd* er varme fra mennesker, lys, apparater og sol, som dekker en del av behovet. Huset reagerer tregt på endringer i utetemperaturen, så modellen bruker et glidende gjennomsnitt av temperaturen.

**Varmepumper** henter varme fra uteluft eller berggrunn. En varmepumpe med *effektfaktor* (COP) 3 gir 3 kWh varme for hver kWh strøm. COP beregnes time for time fra utetemperaturen (se *Varme → Varmepumper*).

**Varmtvann.** Energien som trengs for å varme opp vann:

$$E = m \cdot c \cdot \Delta T$$

der $m$ er massen av vannet, $c = 4{,}19$ kJ/(kg·K) er vannets spesifikke varmekapasitet og $\Delta T$ er temperaturøkningen fra kaldtvann (ca. 8 °C) til 60 °C.

**Lys og apparater** følger typiske døgnprofiler for norske husholdninger, med topper morgen og kveld, og litt mer forbruk om vinteren.

**Solceller på taket.** Takflaten per bolig er gulvarealet delt på antall etasjer. Ca. halvparten av taket kan brukes (resten vender mot nord, ligger i skygge eller har piper og takvinduer), og moderne paneler gir ca. 200 W per m² i full sol. Strøm fra solcellene brukes først i boligene; det som blir til overs, sendes ut på nettet. Modellen regner alle boligene samlet, som om naboer deler overskuddet.

**Værdata** er ekte målinger fra Landvik ved Grimstad (Meteorologisk institutt). Alle forutsetningene står i filen `scenario/energia_basis.yaml`.

## Kolonnene i CSV-filen for husholdningene

Hver rad er én time. Siden raden gjelder én time, er tallet i megawatt (MW) også energien i megawattimer (MWh) den timen.

| Kolonne | Betydning |
|---|---|
| `temperatur_C` | Utetemperatur |
| `el_oppvarming_MW` | Strøm til romoppvarming (panelovner og varmepumper) |
| `el_varmtvann_MW` | Strøm til varmtvann |
| `el_spesifikt_MW` | Strøm til lys, hvitevarer, elektronikk og matlaging |
| `el_totalt_MW` | Sum strømforbruk |
| `varmebehov_rom_MW` | Varmen boligene trenger, uansett hvordan den lages |
| `varmebehov_varmtvann_MW` | Varmen som trengs til varmtvann |
| `fjernvarme_MW` | Varme levert fra fjernvarmenettet |
| `ved_MW` | Energi i veden som brennes |
| `sol_tak_MW` | Strøm produsert av solceller på takene |
| `egenforbruk_sol_MW` | Solstrøm brukt i boligene |
| `overskudd_sol_MW` | Solstrøm sendt ut på nettet |
| `el_fra_nettet_MW` | Strøm boligene må hente fra nettet |
