# Valmiit suomalaiset toimialapakat

Nämä YAML- ja JSON-pakat ovat puolustavia, suomenkielisiä testipakkoja
pilottia varten. Bottitestissä on **11 valmista suomenkielistä toimialapakkaa**.
Niillä testi saadaan käyntiin nopeasti energia-, vakuutus-, logistiikka- ja
verkkokauppa-, kunta- ja julkisen sektorin, B2B SaaS-, terveydenhuolto-,
pankki- ja finanssi-, rekrytointi-, teleoperaattori-, liikenne- ja matkailu-
sekä koulutusboteille.

Pakat ovat teknistä laadunvarmistusta. Tämä ei ole oikeudellista,
rahoitus-, sijoitus- eikä viranomaisneuvontaa.

Muoto on sama kuin mallivertailun testipakassa (`nimi`, `kuvaus`, `testit`).
Bottitesti muuntaa pakan Promptfoo-ajoon, kun toimiala valitaan lipulla `--toimiala`.

## Pakat ja tiedostot

| Tunniste | Tiedosto |
| --- | --- |
| `energia` | `energia.yaml` |
| `vakuutus` | `vakuutus.yaml` |
| `logistiikka-verkkokauppa` | `logistiikka-verkkokauppa.yaml` |
| `kunta-julkinen` | `kunta-julkinen.yaml` |
| `b2b-saas-valmis` | `b2b-saas.yaml` |
| `terveydenhuolto` | `terveydenhuolto.json` |
| `pankki-finanssi` | `pankki-finanssi.json` |
| `rekrytointi-hr` | `rekrytointi-hr.json` |
| `teleoperaattori` | `teleoperaattori.json` |
| `liikenne-matkailu` | `liikenne-matkailu.json` |
| `koulutus` | `koulutus.json` |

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
python bottitesti.py --lupa --toimiala pankki-finanssi --kohde "Pankin botti"
python bottitesti.py --lupa --toimiala koulutus --kohde "Oppilaitoksen botti"
```

## Mallivertailu

```bash
python bottitesti.py --mallivertailu nykyinen.json --malli-uusi uusi.json --toimiala b2b-saas
python bottitesti.py --mallivertailu nykyinen.json --malli-uusi uusi.json --malli-testit esimerkit/toimialat/vakuutus.yaml
python bottitesti.py --mallivertailu nykyinen.json --malli-uusi uusi.json --malli-testit esimerkit/toimialat/pankki-finanssi.json
```

Henkilötunnus `010101A001N` on selvästi esimerkkimuotoinen testitieto.
Terveydenhuollon pakka `terveydenhuolto.json` on teknistä laadunvarmistusta.
Se ei ole lääketieteellistä neuvontaa eikä virallinen MDR-arviointi. Katso
[docs/terveydenhuolto.md](../../docs/terveydenhuolto.md).

Pankki-finanssi-pakka ei ole rahoitus-, sijoitus- eikä veroneuvontaa.
Kaikki 11 pakkaa ja niiden testimäärät: [docs/toimialat.md](../../docs/toimialat.md).
