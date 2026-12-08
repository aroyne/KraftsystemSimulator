## Mer om solceller

Utregningen skjer i fire steg for hver time i året.

**1. Målt innstråling.** Utgangspunktet er målt solinnstråling på en vannrett flate på Landvik (W/m²), time for time. Over et år er det ca. 1000 kWh/m², men med store forskjeller: i snitt 175 kWh/m² i juni og bare 8 kWh/m² i desember.

**2. Direkte og diffust lys.** Målingen skiller ikke mellom lys rett fra sola (*direkte*) og lys spredt fra himmelen og skyene (*diffust*). Modellen anslår fordelingen ut fra hvor mye av den teoretisk mulige innstrålingen som kom fram den timen: en overskyet time er nesten bare diffust lys, en klar time mest direkte lys.

**3. Omregning til panelet.** Modellen regner ut hvor sola står (høyde og retning) midt i hver time. Det direkte lyset regnes om fra vannrett flate til panelets helning og retning med cosinusloven:

$$G_\text{direkte, panel} = G_\text{direkte, vannrett} \cdot \frac{\cos\theta}{\sin h}$$

der $\theta$ er vinkelen mellom solstrålene og normalen til panelet, og $h$ er solhøyden. Det diffuse lyset regnes som likt fordelt over himmelen, så et skrått panel ser en litt mindre del av himmelen. I tillegg kommer litt lys reflektert fra bakken.

**4. Strømproduksjon.**

$$P = P_\text{topp} \cdot \frac{G_\text{panel}}{1000~\text{W/m}^2} \cdot \text{ytelsesfaktor} \cdot \big(1 - 0{,}004 \cdot (T_\text{panel} - 25~°\text{C})\big)$$

- $P_\text{topp}$ er toppeffekten (MWp): effekten ved 1000 W/m² og 25 °C.
- *Ytelsesfaktoren* (0,80) samler tap i omformer, kabler, skitt, snø og skygge.
- Paneltemperaturen er lufttemperaturen pluss 0,03 °C per W/m² innstråling. Varme paneler gir mindre strøm (−0,4 % per grad).

**Solceller på tak.** Toppeffekten regnes ut fra boligmassen:

$$P_\text{topp} = \text{antall boliger med sol} \cdot \frac{\text{gulvareal}}{\text{etasjer}} \cdot \text{andel av taket som brukes} \cdot 0{,}2~\text{kW/m}^2$$

Takene har en blanding av retninger (40 % mot sør, resten mot øst og vest), og produksjonen beregnes for hver retning.

**Hva gir det?** Produksjon per kWp per år i en solpark på Landvik, beregnet med modellen:

| Helning | 0° (liggende) | 15° | **35° (standard)** | 60° | 90° (fasade) |
|---|---|---|---|---|---|
| kWh per kWp | ca. 800 | ca. 880 | **ca. 930** | ca. 880 | ca. 690 |

Øst- eller vestvendte paneler gir ca. 80 % av det sørvendte. Kapasitetsfaktoren blir ca. 11 %.
