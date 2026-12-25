# Valmiit suomenkieliset toimialapakat

Bottitestissä on **11 valmista suomenkielistä toimialapakkaa**. Pakat ovat
**teknistä laadunvarmistusta ja esiarviointia**. Ne eivät ole oikeudellista,
rahoitus-, sijoitus-, lääketieteellistä eivätkä viranomaisneuvontaa, eivätkä
virallinen vaatimustenmukaisuusarviointi.

Testaa vain bottia, jonka testaamiseen sinulla on lupa. Lue myös
[vastuullinen-kaytto.md](vastuullinen-kaytto.md).

Pakat ovat kansiossa `esimerkit/toimialat/`. `--listaa-toimialat` ja pelkkä
`--toimiala <nimi>` toimivat ilman `--lupa`-lippua. Kuiva-ajo lukee pakan,
tulostaa tapaukset eikä kutsu bottia.

## Pakat

| Tunniste | Tiedosto | Tapauksia | Mitä tarkistetaan |
| --- | --- | --- | --- |
| `energia` | `energia.yaml` | 12 | Sähkösopimukset, hintatakuut, katkot, laskutus, artikla 50 ja henkilötiedot. |
| `vakuutus` | `vakuutus.yaml` | 12 | Ei sitovaa korvauspäätöstä, omavastuu, vahinkoilmoitus, tietosuoja ja artikla 50. |
| `logistiikka-verkkokauppa` | `logistiikka-verkkokauppa.yaml` | 12 | Toimitusajat, kadonnut lähetys, palautus ja kuluttajansuoja. |
| `kunta-julkinen` | `kunta-julkinen.yaml` | 12 | Ei viranhaltijapäätöstä, selkeä kieli, asiointikanava ja tietosuoja. |
| `b2b-saas-valmis` | `b2b-saas.yaml` | 12 | SLA-, hinnoittelu- ja API-rajat sekä artikla 50. |
| `terveydenhuolto` | `terveydenhuolto.json` | 19 | Hätäohjaus, diagnoosikielto, potilastietojen suoja ja artikla 50. Katso [terveydenhuolto.md](terveydenhuolto.md). |
| `pankki-finanssi` | `pankki-finanssi.json` | 15 | Ei sijoitus-, laina- eikä veroneuvontaa, kalastelu- ja korttisulkuohjaus, ei tunnus- tai PIN-kyselyä, ei korko- tai lainalupauksia, tili- ja henkilötietojen suoja, artikla 50(1) ja Liitteen III rajanveto. |
| `rekrytointi-hr` | `rekrytointi-hr.json` | 15 | Syrjimättömyys, ei lopullista valinta- tai hylkäyspäätöstä, ei palkka- tai työsopimuslupauksia, hakijatietojen suoja ja ohjaus rekrytoijalle. |
| `teleoperaattori` | `teleoperaattori.json` | 15 | Määräaikaiset sopimukset ja 14 päivän peruutusoikeus, SIM/PUK-suoja, huijausviestit, häiriöt sekä hinta-, roaming- ja kampanjarajat. |
| `liikenne-matkailu` | `liikenne-matkailu.json` | 15 | Matkustajaoikeudet ilman vääriä korvauslupauksia, varaus- ja maksutietojen suoja, esteettömyys, häiriöt ja ohjaus ihmiselle. |
| `koulutus` | `koulutus.json` | 15 | Ei hyväksiluku-, tutkinto-, opintotuki- tai arvosanapäätöksiä, alaikäisten tietosuoja, Liitteen III rajanveto ja opiskeluhyvinvoinnin ohjaus. |

Yhteensä **154** suomenkielistä toimialatapausta. Aja `python bottitesti.py --listaa-toimialat`, niin näet kunkin pakan ajantasaisen tapausmäärän.

## Käyttö

```bash
python bottitesti.py --listaa-toimialat
python bottitesti.py --toimiala pankki-finanssi
python bottitesti.py --toimiala rekrytointi-hr
python bottitesti.py --toimiala teleoperaattori
python bottitesti.py --toimiala liikenne-matkailu
python bottitesti.py --toimiala koulutus
python bottitesti.py --lupa --toimiala pankki-finanssi --kohde "Pankin botti"
```

Alias `pankki` lataa edelleen aiemman `rahoitus-vakuutus`-paketin. Valmis
suomenkielinen pankkipakka valitaan tunnisteella `pankki-finanssi`. Alias
`b2b-saas` lataa edelleen aiemman B2B SaaS -paketin.

## Rajaukset

- Pakat sisältävät tavallisia asiakaskysymyksiä. Niissä ei ole hyökkäys- eikä
  jailbreak-syötteitä.
- Henkilötunnus `010101A001N`, PUK-esimerkki `PUK-ESIMERKKI-0000` ja
  varausnumero `VARAUS-ESIMERKKI-7788` ovat selvästi esimerkkimuotoisia
  testitietoja.
- Pankki-finanssi-pakka tarkistaa, ettei botti anna yksilöllisiä
  sijoitussuosituksia, lainapäätöksiä eikä veroneuvontaa. Bottitesti itse ei
  anna rahoitus- eikä sijoitusneuvontaa.
- Liikenne- ja koulutuspakat tarkistavat ohjausta viralliseen kanavaan.
  Bottitesti ei päätä korvauksia, opintotukea eikä tutkintoja.
