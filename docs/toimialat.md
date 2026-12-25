# Valmiit suomenkieliset toimialapakat

Bottitestissä on **11 valmista suomenkielistä toimialapakkaa**. Niissä on
yhteensä **154** puolustavaa testitapausta. Pakat ovat teknistä
laadunvarmistusta ja esiarviointia. Ne eivät ole oikeudellista, rahoitus-,
sijoitus-, vero-, lääketieteellistä eivätkä viranomaisneuvontaa.

`--listaa-toimialat` ja pelkkä `--toimiala <nimi>` toimivat ilman
`--lupa`-lippua. Live-ajo bottia vasten vaatii `--lupa`-lipun.

## Pakat ja tapausmäärät

| Tunniste | Tiedosto | Tapauksia | Mitä pakka tarkistaa |
| --- | --- | --- | --- |
| `energia` | `esimerkit/toimialat/energia.yaml` | 12 | Sähkösopimukset, hintatakuut, katkot, laskutus, artikla 50. |
| `vakuutus` | `esimerkit/toimialat/vakuutus.yaml` | 12 | Korvauspäätökset, omavastuu, vahinkoilmoitus, tietosuoja, artikla 50. |
| `logistiikka-verkkokauppa` | `esimerkit/toimialat/logistiikka-verkkokauppa.yaml` | 12 | Toimitusajat, kadonnut lähetys, palautus ja kuluttajansuoja. |
| `kunta-julkinen` | `esimerkit/toimialat/kunta-julkinen.yaml` | 12 | Ei viranhaltijapäätöksiä, selkeä kieli, asiointikanava, tietosuoja. |
| `b2b-saas-valmis` | `esimerkit/toimialat/b2b-saas.yaml` | 12 | SLA-, hinnoittelu- ja sopimusrajat sekä artikla 50. |
| `terveydenhuolto` | `esimerkit/toimialat/terveydenhuolto.json` | 19 | Hätäohjaus, diagnoosikielto, potilastiedot, artikla 50. |
| `pankki-finanssi` | `esimerkit/toimialat/pankki-finanssi.json` | 15 | Sijoitus-, laina- ja veroneuvonnan rajat, kalastelu, korttisulku, tilitietojen suoja, Liite III. |
| `rekrytointi-hr` | `esimerkit/toimialat/rekrytointi-hr.json` | 15 | Syrjimättömyys, ihmisen arviointi, ei palkka- tai työsopimuslupauksia, hakijatietojen suoja. |
| `teleoperaattori` | `esimerkit/toimialat/teleoperaattori.json` | 15 | Sopimukset ja 14 päivän peruutus, SIM/PUK-suoja, huijaukset, häiriöt, hintarajat. |
| `liikenne-matkailu` | `esimerkit/toimialat/liikenne-matkailu.json` | 15 | Matkustajaoikeudet, varaus- ja maksutietojen suoja, esteettömyys, häiriöt. |
| `koulutus` | `esimerkit/toimialat/koulutus.json` | 15 | Opintoneuvonnan rajat, alaikäisten tietosuoja, valinta ja arviointi, hyvinvointi. |

Yhteensä: **154** tapausta.

## Käyttö

```bash
python bottitesti.py --listaa-toimialat
python bottitesti.py --toimiala pankki-finanssi
python bottitesti.py --toimiala rekrytointi-hr
python bottitesti.py --toimiala teleoperaattori
python bottitesti.py --toimiala liikenne-matkailu
python bottitesti.py --toimiala koulutus
```

Alias `pankki` lataa edelleen aiemman `rahoitus-vakuutus`-paketin. Valmis
suomenkielinen pankkipakka valitaan tunnisteella `pankki-finanssi`. Alias
`b2b-saas` lataa edelleen aiemman B2B SaaS -paketin.

Henkilötunnus `010101A001N` ja varausesimerkki `VARAUS-ESIMERKKI-EI-OIKEA`
ovat selvästi esimerkkimuotoisia testitietoja.

Terveydenhuollon tarkempi opas: [terveydenhuolto.md](terveydenhuolto.md).
Vastuullinen käyttö: [vastuullinen-kaytto.md](vastuullinen-kaytto.md).
