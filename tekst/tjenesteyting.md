## Slik regner modellen

Arealet for hver byggtype er *m² per innbygger × 250 000*. Hotellarealet beregnes fra turismen:

$$\text{hotellareal} = \frac{\text{gjestedøgn per år}}{365 \cdot \text{belegg} \cdot \text{gjester per rom}} \cdot \text{m}^2~\text{per rom}$$

Hver byggtype har et årlig energibehov per m², fordelt på fem formål (se `scenario/energia_basis.yaml`). Formålene fordeles på årets timer på hver sin måte:

| Formål | Fordeling over året |
|---|---|
| Oppvarming | Proporsjonal med $T_\text{balanse} - T_\text{ute}$ når det er kaldere enn 14 °C (glidende snitt, som for boligene) |
| Kjøling | Proporsjonal med $T_\text{ute} - 12~°\text{C}$ når bygget er i bruk |
| Belysning | Følger åpningstidene, 20 % mer om vinteren enn om sommeren |
| Utstyr, ventilasjon og varmtvann | Følger åpningstidene. For hoteller også antall gjester hver måned |

Utenom åpningstid er forbruket til lys og utstyr en *grunnlast*, f.eks. 30 % for kontorer. Tallene per m² gjelder et normalår, så et kaldt værår gir mer oppvarming og et varmt år mer kjøling.

Varmebehovet dekkes av fjernvarme (40 %), varmepumper (40 %, COP 3) og direkte elektrisk (20 %). Kjølemaskinene leverer 3,5 kWh kjøling per kWh strøm.

**Solceller på flate tak:** takflaten er arealet delt på antall etasjer. 60 % av taket kan brukes, med panelene vippet 15° mot sør, øst og vest.
