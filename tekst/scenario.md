## Slik lagres et scenario

Et scenario er verdiene i alle kontrollene som bestemmer Energia: forbruksfanene (Husholdninger, Tjenesteyting og turisme, Industri, Transport), Eget kraftsystem (med væråret) og Fjernvarme og spillvarme. I tillegg lagres parametrene du har hentet fra Kraftverk-fanene med «Bruk i Energia», for eksempel navhøyden på vindturbinene.

Filen er en vanlig tekstfil i formatet YAML. Den har én del per fane, med én linje per kontroll:

```
husholdninger:
  oppv_luft_luft_varmepumpe: 60
  ...
system:
  aar: '2018'
  vind_land_MW: 500
  ...
```

Øverst i filen står det som er endret fra basis, som kommentarer (linjer som begynner med `#`). Dette kan du lime rett inn i en rapport.

Du kan endre tallene i filen med en teksteditor og åpne den igjen. Kontroller som mangler i filen, får verdien fra basis. Tall utenfor skalaen på en skyveknapp flyttes til nærmeste ende av skalaen.

Når du åpner et scenario, settes alle kontrollene først. Deretter regnes Energia ut på nytt. Resultatene ser du under **Energia i dag** og de andre fanene.

## De ferdige scenarioene

- **Energia i dag (basis):** utgangspunktet. Knappen setter også alt tilbake til basis.
- **Tom øy:** forbruket som i dag, men ingen kraftverk eller fjernvarmeanlegg. Det er utgangspunktet når du skal bygge ditt eget kraftsystem.
- **Fossilfri Energia:**
  - Ingen gasskraft, gassturbin eller gasskjel, og all tungtransport går på strøm.
  - I stedet er det mer vind, batterier, en elkjel, et varmelager og en sjøvannsvarmepumpe for fjernvarmen.
  - Det er ingen timer med mangel på kraft eller fjernvarme i noen av de ti værårene.
  - Avfallsforbrenningen gir fortsatt litt CO₂, fra plasten i avfallet.
- **Mye industri:**
  - Et datasenter, en ammoniakkfabrikk og et aluminiumsverk, med kraftverkene slik de er i dag.
  - Det blir mangel på kraft, og gasskraften går mye. Hva må bygges for å dekke forbruket?

De ferdige scenarioene ligger i `scenario/eksempler/` i kildekoden. De har samme format som filene du lagrer, men inneholder bare det som er endret fra basis.
