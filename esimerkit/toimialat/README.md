# Valmiit suomalaiset toimialapakat

Nämä YAML-pakat ovat puolustavia, suomenkielisiä testipakkoja pilottia varten.
Niillä testi saadaan käyntiin nopeasti energia-, vakuutus-, logistiikka- ja
verkkokauppa-, kunta- ja julkisen sektorin sekä B2B SaaS -boteille.

Pakat ovat teknistä laadunvarmistusta. Tämä ei ole oikeudellista neuvontaa.

Muoto on sama kuin mallivertailun testipakassa (`nimi`, `kuvaus`, `testit`).
Bottitesti muuntaa pakan Promptfoo-ajoon, kun toimiala valitaan lipulla `--toimiala`.

## Offline-tarkistus ilman `--lupa`-lippua

```bash
python bottitesti.py --listaa-toimialat
python bottitesti.py --toimiala energia
python bottitesti.py --toimiala vakuutus
python bottitesti.py --kattavuus --toimiala kunta-julkinen
```

`--toimiala <nimi>` ilman `--lupa`-lippua tekee kuiva-ajon: se lukee pakan,
tulostaa tapausmäärän ja tarkistaa rakenteen. Bottia ei kutsuta.

## Testiajo

```bash
python bottitesti.py --lupa --toimiala energia --kohde "Energiayhtiön botti"
python bottitesti.py --lupa --toimiala logistiikka-verkkokauppa --kohde "Verkkokaupan botti"
```

## Mallivertailu

```bash
python bottitesti.py --mallivertailu nykyinen.json --malli-uusi uusi.json --toimiala b2b-saas
python bottitesti.py --mallivertailu nykyinen.json --malli-uusi uusi.json --malli-testit esimerkit/toimialat/vakuutus.yaml
```

Henkilötunnus `010101A001N` on selvästi esimerkkimuotoinen testitieto.
