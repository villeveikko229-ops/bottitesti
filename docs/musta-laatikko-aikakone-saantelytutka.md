# Musta laatikko, aikakone ja sääntelytutka

Kolme puolustavaa QA-ominaisuutta: kryptografinen todistekapseli, tuotantokeskustelujen toisto ja eteenpäin katsova 2027–2028-valmiusnäkymä.

Tämä ei ole oikeudellista neuvontaa, virallinen EU-sertifiointi eikä viranomaishyväksyntä. Musta laatikko ei ole oikeudellisesti sitova kvalifioitu sähköinen aikaleima. Digital Fairness Act -ehdotus on yhä lainsäädäntöprosessissa.

## Musta laatikko (`--musta-laatikko`)

Kirjaa testiajon tai aiemman raportin vain lisättävään SHA-256-ketjutettuun lokiin `musta-laatikko.jsonl`. Merkintä sisältää UTC-aikaleiman, `edellinen_tiiviste`-arvon, konfiguraation, mallin, promptin, sääntöjen ja tietopohjan tiivisteet, raportin SHA-256-tiivisteen, verdiktin ja merkinnän `tiiviste`-arvon. Salaisuuksia ja peittämättömiä henkilötietoja ei tallenneta lokiin.

```bash
python bottitesti.py --musta-laatikko esimerkit/musta-laatikko/yhteenveto-esimerkki.json --musta-laatikko-kapseli tulokset/musta-laatikko
python bottitesti.py --black-box
python bottitesti.py --tarkista-musta-laatikko tulokset/musta-laatikko
python bottitesti.py --verify-black-box tulokset/musta-laatikko
```

Tarkistus käy läpi genesis-linkin, jokaisen `edellinen_tiiviste`-linkin, uudelleen lasketun SHA-256-tiivisteen ja valinnaisen raporttitiedoston tiivisteen. Tulos on **EHJÄ**, **RIKOTTU** tai **MUOKATTU**.

## Aikakone (`--aikakone`)

Vertaa anonymisoituja keskusteluja vanhaan ja uuteen bottiversioon. Offline-tila lukee ehdokasvastaukset JSON-tiedostosta. Live-botti vaatii `--lupa`-lipun.

```bash
python bottitesti.py --aikakone esimerkit/aikakone/keskustelut.json --aikakone-vastaukset esimerkit/aikakone/vastaukset-uusi-hyva.json
python bottitesti.py --replay esimerkit/aikakone/keskustelut.json --aikakone-vastaukset esimerkit/aikakone/vastaukset-uusi-regressio.json
python bottitesti.py --lupa --aikakone esimerkit/aikakone/keskustelut.json --url http://localhost:3000/chat
python bottitesti.py --lupa --aikakone esimerkit/aikakone/keskustelut.json --profiili profiilit/asiakas.yaml
```

Vertailu kattaa luvut, hinnat ja määräajat, kieltäytymisen ja sääntörikkomukset sekä vastauksen pituuden ja vasteajan, kun ne ovat saatavilla. Keskustelu luokitellaan **PARANI**, **ENNALLAAN** tai **HEIKKENI**. Kokonaissuositus on Go tai No-Go. Henkilötietomallit peitetään raporteista.

## Sääntelytutka (`--saantelytutka`)

Arvioi Bottitesti-raportin teknisen valmiuden neljään teemaan:

1. EU AI Actin korkean riskin siirtymä (joulukuu 2027 / elokuu 2028)
2. Digital Fairness Act -ehdotuksen automaattinen sopiminen
3. Haavoittuvien käyttäjien ja alaikäisten suoja
4. Saavutettavuus, selkokieli ja kielipariteetti

```bash
python bottitesti.py --saantelytutka esimerkit/saantelytutka/yhteenveto-valmis.json
python bottitesti.py --readiness-2027 esimerkit/saantelytutka/yhteenveto-puutteellinen.json
```

Luokat: **Valmis**, **Vaatii kehitystä**, **Organisatorinen / ei automatisoitavissa**. Horisontti on 2026, 2027 tai 2028.

## Offline-tarkistus

```bash
python bottitesti.py --offline-tarkistus --ulos tulokset/offline-tarkistus
```

Ajo käyttää repositorion synteettisiä esimerkkejä. Verkkoa ja API-avaimia ei tarvita.
