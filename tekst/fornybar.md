## Slik regner modellen

**Vannkraft.** Vann som faller høyden $h$ gir energien $E = m\,g\,h$. Med virkningsgrad $\eta$ gir hver kubikkmeter vann

$$E = \rho\,g\,h\,\eta \qquad (\rho = 1000~\text{kg/m}^3,\; g = 9{,}81~\text{m/s}^2)$$

Med 543 m fallhøyde og 87 % virkningsgrad gir 1 m³ vann ca. 1,3 kWh. Nedbøren i fjellet kommer som snø om vinteren og smelter om våren. Et magasin lagrer vannet til det trengs; et elvekraftverk må produsere det elva gir.

Vannstanden i magasinet varierer mellom høyeste og laveste regulerte vannstand (HRV 585 moh. og LRV 460 moh.). Modellen forenkler dette og regner med den gjennomsnittlige fallhøyden, 543 m, hele tiden. Magasinet oppgis i millioner m³ vann.

**Vind.** Effekten i vinden som blåser gjennom rotoren er

$$P = \tfrac{1}{2}\,\rho\,A\,v^3$$

der $\rho \approx 1{,}25$ kg/m³ er luftens tetthet, $A$ er arealet rotoren sveiper over og $v$ er vindhastigheten. Dobbel vindhastighet gir åtte ganger så mye effekt! Vinden er målt 10 m over bakken på Ørland, og blir regnet om til turbinens navhøyde, der det blåser mer.

**Sol.** Solinnstrålingen er målt på Landvik og regnes om til panelets helning og retning. Se *Mer om solceller* nedenfor.

**Kostnader.** Årskostnaden er investeringen fordelt over levetiden (som avdrag og renter på et lån), pluss drift. *Produksjonskostnaden* er alle kostnadene delt på produksjonen.

Alle forutsetningene står i filen `scenario/energia_basis.yaml`.
