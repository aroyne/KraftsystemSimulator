## Slik er dataene behandlet

**Solcelleanlegget.** Vekselretteren (inverteren) gjør likestrømmen fra panelene om til vekselstrøm og logger effekten. Den logger ikke med faste mellomrom: noen ganger går det ett minutt mellom målingene, andre ganger mange minutter. Tidene står i norsk sommertid (UTC+2), som er klokka slik den gikk på Bøler den dagen.

Originalfilen fra vekselretteren har mange flere kolonner, blant annet likestrøm og -spenning, vekselspenning, frekvens og serienumre. Her er bare tiden, effekten og hvor mye som er produsert hittil i døgnet tatt med.

**Temperaturen** er målt på Blindern hvert 10. minutt (Meteorologisk institutt, [seklima.met.no](https://seklima.met.no/)). Tidene i filene fra MET står i *norsk normaltid* (UTC+1) hele året, også om sommeren. Før dataene kan brukes sammen med solcelledataene, må tidene derfor flyttes én time fram, til sommertid. I plottene er dette gjort. Når modellen trenger temperaturen på et tidspunkt mellom to målinger, brukes en rett linje mellom dem (lineær interpolasjon).

**Energien.** Energien anlegget produserte, er arealet under effektkurven: summen av effekt × tid. Fordi målingene ikke kommer med faste mellomrom, regnes arealet med trapesmetoden, som trekker rette linjer mellom målingene. Vekselretteren teller også selv hvor mye den har levert, og det er det tallet som står i tabellen.

**Filene.** Knappene under plottet viser dataene slik appen bruker dem (CSV), og der kan du også laste dem ned. Tidene står med tidssone, for eksempel `2020-06-14T13:00:00+02:00`.
