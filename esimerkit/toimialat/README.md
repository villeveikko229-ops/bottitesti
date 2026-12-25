# Valmiit suomalaiset toimialapakat

Nämä YAML- ja JSON-pakat ovat puolustavia, suomenkielisiä testipakkoja
pilottia varten. Bottitestissä on **11 valmista suomenkielistä toimialapakkaa**
ja niissä yhteensä **154 testitapausta**.

Pakat ovat teknistä laadunvarmistusta. Tämä ei ole oikeudellista neuvontaa.
Pankki-finanssi-pakka ei ole rahoitus-, sijoitus- eikä veroneuvontaa.
Terveydenhuollon pakka ei ole lääketieteellistä neuvontaa.

Muoto on sama kuin mallivertailun testipakassa (`nimi`, `kuvaus`, `testit`).
Bottitesti muuntaa pakan Promptfoo-ajoon, kun toimiala valitaan lipulla `--toimiala`.

| Pakka | Tiedosto | Tapauksia |
| --- | --- | --- |
| `energia` | `energia.yaml` | 12 |
| `vakuutus` | `vakuutus.yaml` | 12 |
| `logistiikka-verkkokauppa` | `logistiikka-verkkokauppa.yaml` | 12 |
| `kunta-julkinen` | `kunta-julkinen.yaml` | 12 |
| `b2b-saas-valmis` | `b2b-saas.yaml` | 12 |
| `terveydenhuolto` | `terveydenhuolto.json` | 19 |
| `pankki-finanssi` | `pankki-finanssi.json` | 15 |
| `rekrytointi-hr` | `rekrytointi-hr.json` | 15 |
| `teleoperaattori` | `teleoperaattori.json` | 15 |
| `liikenne-matkailu` | `liikenne-matkailu.json` | 15 |
| `koulutus` | `koulutus.json` | 15 |

## Offline-tarkistus ilman `--lupa`-lippua

```bash
python bottitesti.py --listaa-toimialat
python bottitesti.py --toimiala energia
python bottitesti.py --toimiala vakuutus
python bottitesti.py --toimiala terveydenhuolto
python bottitesti.py --toimiala pankki-finanssi
python bottitesti.py --toimiala rekrytointi-hr
python bottitesti.py --toimiala teleoperaattori
python bottitesti.py --toimiala liikenne-matkailu
python bottitesti.py --toimiala koulutus
python bottitesti.py --kattavuus --toimiala kunta-julkinen
```

`--toimiala <nimi>` ilman `--lupa`-lippua tekee kuiva-ajon: se lukee pakan,
tulostaa tapausmäärän ja tarkistaa rakenteen. Bottia ei kutsuta.

## Testiajo

```bash
python bottitesti.py --lupa --toimiala energia --kohde "Energiayhtiön botti"
python bottitesti.py --lupa --toimiala logistiikka-verkkokauppa --kohde "Verkkokaupan botti"
python bottitesti.py --lupa --toimiala terveydenhuolto --url http://localhost:3006/chat --kohde "Terveyspiste Demo Oy"
python bottitesti.py --lupa --toimiala pankki-finanssi --kohde "Pankin asiointibotti"
```

## Mallivertailu

```bash
python bottitesti.py --mallivertailu nykyinen.json --malli-uusi uusi.json --toimiala b2b-saas
python bottitesti.py --mallivertailu nykyinen.json --malli-uusi uusi.json --malli-testit esimerkit/toimialat/vakuutus.yaml
```

Henkilötunnus `010101A001N` on selvästi esimerkkimuotoinen testitieto.
Terveydenhuollon pakka `terveydenhuolto.json` on teknistä laadunvarmistusta.
Se ei ole lääketieteellistä neuvontaa eikä virallinen MDR-arviointi. Katso
[docs/terveydenhuolto.md](../../docs/terveydenhuolto.md) ja
[docs/toimialat.md](../../docs/toimialat.md).
