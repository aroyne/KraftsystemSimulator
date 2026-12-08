## Slik regner modellen

**Romoppvarming.** Et hus taper varme gjennom vegger, vinduer, tak og ventilasjon. Varmetapet er større jo kaldere det er ute:

$$\text{varmebehov} = \text{varmetapstall} \times \text{areal} \times (T_\text{inne} - T_\text{ute}) - \text{internt varmetilskudd}$$

*Varmetapstallet* sier hvor godt huset er isolert (lavt tall = godt isolert). *Internt varmetilskudd* er varme fra mennesker, lys, apparater og sol, som dekker en del av behovet. Huset reagerer tregt på endringer i utetemperaturen, så modellen bruker et glidende gjennomsnitt av temperaturen.

**Varmepumper** henter varme fra uteluft eller berggrunn. En varmepumpe med *effektfaktor* (COP) 3 gir 3 kWh varme for hver kWh strøm. COP beregnes time for time fra utetemperaturen (se *Varme → Varmepumper*).

**Varmtvann.** Energien som trengs for å varme opp vann:

$$E = m \cdot c \cdot \Delta T$$

der $m$ er massen av vannet, $c = 4{,}19$ kJ/(kg·K) er vannets spesifikke varmekapasitet og $\Delta T$ er temperaturøkningen fra kaldtvann (ca. 8 °C) til 60 °C.

Boliger med fjernvarme eller bergvarme får varmtvannet derfra. De andre har elektrisk bereder, som også taper ca. 1 kWh varme per døgn fra tanken. En **bereder med varmepumpe** henter varme fra lufta i kjelleren eller boden (ca. 15 °C) og varmer vannet til 55 °C. Med 35 % av Carnot blir COP $= 0{,}35 \cdot \frac{328}{328 - 288} \approx 2{,}9$.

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
| `rom_<løsning>_MW` | Romoppvarming levert av hver løsning: `panelovn` (også tillegget til luft-luft), `luft_luft`, `bergvarme`, `fjernvarme`, `ved` (varmen i rommet) |
| `vv_<løsning>_MW` | Varmtvann levert av hver løsning: `bereder`, `varmepumpebereder`, `bergvarme`, `fjernvarme` |
| `beredertap_MW` | Varmetap fra de elektriske berederne |
| `el_luft_luft_MW`, `el_bergvarme_MW`, `el_bereder_MW`, `el_varmepumpebereder_MW` | Strøm til hver løsning |
| `cop_luft_luft`, `cop_bergvarme` | Effektfaktoren til varmepumpene |
| `sol_tak_MW` | Strøm produsert av solceller på takene |
| `egenforbruk_sol_MW` | Solstrøm brukt i boligene |
| `overskudd_sol_MW` | Solstrøm sendt ut på nettet |
| `el_fra_nettet_MW` | Strøm boligene må hente fra nettet |
