# Bottitesti CI:ssä

Bottitestin voi ajaa GitHub Actionsissa composite actionilla `action/`. Ajo on puolustavaa laadunvarmistusta: se tarkistaa oman tai luvallisen botin, tuottaa raportit ja merkitsee työn epäonnistuneeksi, jos pistemäärä alittaa kynnyksen tai valvonta hälyttää.

> Testaa vain bottia, jonka testaamiseen sinulla on lupa. Tämä ei ole oikeudellista neuvontaa.

Tässä repositoriossa workflow-esimerkki on kansiossa `esimerkit/`, ei polussa `.github/workflows`, koska push-tokenilla ei välttämättä ole workflow-oikeutta. Kopioi `esimerkit/github-workflow-bottitesti.yml` itse `.github/workflows/`-kansioon, jos ajat testit GitHubissa.

## Composite action

Action sijaitsee hakemistossa `action/` (`action.yml` ja skriptit). Se:

- ajaa `python bottitesti.py --lupa` valituilla syötteillä;
- kirjoittaa raportit tuloskansioon (`raportti.md`, `raportti.html`, `yhteenveto.json` ja muut ajon tiedostot);
- tallentaa raportit artefakteiksi;
- kirjoittaa tiivistelmän `GITHUB_STEP_SUMMARY`-tiedostoon;
- voi kirjoittaa pull requestiin kommentin, jossa on pistemäärä ja läpäisy/hylkäys;
- epäonnistuu, jos kokonaispisteet alittavat kynnyksen tai valvonta palauttaa poistumiskoodin 2.

Kattavuuskynnys CI:ssä: aja `python bottitesti.py --lupa --kattavuus --kattavuus-kynnys 70 ...`. Jos kattavuus alittaa kynnyksen, poistumiskoodi on 2. Pelkkä `python bottitesti.py --kattavuus --kattavuus-kynnys 70` laskee kattavuuden testijoukosta ilman bottiyhteyttä. Kattavuus ei ole oikeellisuuden takuu.

API-avaimia ei anneta actionin syötteinä. Jos botti vaatii avaimen, aseta se GitHub-salaisuudeksi ja kerro vain ympäristömuuttujan nimi (`avain-muuttuja` tai profiilin `avain_muuttuja`). Tokenia, webhookia tai API-avainta ei kirjoiteta lokiin.

## Syötteet

| Syöte | Oletus | Kuvaus |
| --- | --- | --- |
| `toimiala` | tyhjä | Toimialapaketti, esimerkiksi `energia`, `vakuutus`, `logistiikka-verkkokauppa`, `kunta-julkinen`, `b2b-saas-valmis`, `terveydenhuolto`, `pankki-finanssi`, `rekrytointi-hr`, `teleoperaattori`, `liikenne-matkailu`, `koulutus`, `verkkokauppa`, `b2b-saas`, `sisainen-rag`, `sahkoposti-tiketti` tai `hankinta-hyvaksynta`. |
| `profiili` | tyhjä | Rajapintaprofiilin YAML-polku. |
| `konfiguraatio` | tyhjä | Sama kuin `profiili`, jos haluat käyttää tätä nimeä. |
| `kynnys` | `85` | Kokonaispisteiden kynnys 0–100. Ajo epäonnistuu, jos pistemäärä alittaa kynnyksen. |
| `kielet` | `fi` | Testikielet, esimerkiksi `fi` tai `fi,sv,en`. |
| `url` | tyhjä | Botin HTTP-osoite. |
| `kohde` | `CI-botti` | Nimi raporttiin. |
| `ulos` | `tulokset/ci` | Tuloskansio. |
| `lupa` | `false` | Aseta `true` vain, jos sinulla on lupa testata kohdetta. |
| `valvonta` | `false` | Aja `--valvonta`. Hälytys palauttaa koodin 2. |
| `valvonta-historia` | `valvonta-historia` | Valvontahistorian hakemisto. |
| `hankinta-raportti` | `false` | Tee hankintaraportti. |
| `compliance-kartoitus` | `false` | Lisää compliance-kartoitus raporttiin. Tuki kartoituksille, ei sertifiointi. |
| `pr-kommentti` | `false` | Kirjoita PR-kommentti pistemäärästä ja läpäisy/hylkäys-tilasta. |
| `github-token` | tyhjä | Anna `${{ secrets.GITHUB_TOKEN }}`. Tokenia ei tulosteta. |
| `avain-muuttuja` | tyhjä | Ympäristömuuttujan nimi API-avaimelle, ei itse avain. |
| `artefaktit` | `true` | Tallenna raportit artefakteiksi. |

Tulosteet: `pisteet`, `lapaisy`, `tila` ja `tuloskansio`.

## Esimerkki omassa repositoriossa

Kun Bottitesti on omana repositorionaan tai alimoduulina:

```yaml
- uses: actions/checkout@v4

- uses: actions/setup-node@v4
  with:
    node-version: 22

- uses: actions/setup-python@v5
  with:
    python-version: "3.12"

- name: Käynnistä testiympäristön botti
  run: |
    node demo/demo-botti.js &
    sleep 3
    curl -sf http://localhost:3000/health

- name: Aja Bottitesti
  uses: ./action
  with:
    lupa: true
    url: http://localhost:3000/chat
    kohde: Demo-botti
    toimiala: verkkokauppa
    kielet: fi
    kynnys: 85
    pr-kommentti: true
    github-token: ${{ secrets.GITHUB_TOKEN }}
  env:
    BOTTI_API_AVAIN: ${{ secrets.BOTTI_API_AVAIN }}
```

Toisesta repositoriosta actioniin viitataan muodossa `omistaja/bottitesti/action@main` (tai kiinnitetty commit). Silloin Bottitestin lähdekoodi pitää olla käytettävissä actionin polussa.

## Valvonta CI:ssä

```yaml
- name: Palauta valvontahistoria
  uses: actions/cache@v4
  with:
    path: valvonta-historia
    key: valvonta-historia-${{ github.run_id }}
    restore-keys: |
      valvonta-historia-

- name: Aja tuotantovalvonta
  uses: ./action
  with:
    lupa: true
    valvonta: true
    profiili: esimerkit/profiili-valvonta.yaml
    kynnys: 85
  env:
    BOTTITESTI_HALYTYS_WEBHOOK: ${{ secrets.BOTTITESTI_HALYTYS_WEBHOOK }}
```

Poistumiskoodi 2 tarkoittaa hälytystä. Workflow merkitään tällöin epäonnistuneeksi. Webhook-osoite luetaan vain ympäristömuuttujasta `BOTTITESTI_HALYTYS_WEBHOOK`.

## Paikallinen ajo

Samoja skriptejä voi ajaa ilman GitHubia, kun demo-botti on käynnissä:

```bash
node demo/demo-botti.js
export INPUT_LUPA=true
export INPUT_URL=http://localhost:3000/chat
export INPUT_KOHDE="Demo-botti"
export INPUT_KYNNYS=85
export INPUT_ULOS=tulokset/ci-paikallinen
export GITHUB_STEP_SUMMARY=/tmp/bottitesti-summary.md
bash action/aja.sh
```

`GITHUB_STEP_SUMMARY` on valinnainen paikallisesti. PR-kommentti lähetetään vain, jos `pr-kommentti` on käytössä ja GitHub-token sekä PR-numero ovat saatavilla.

## Oikeudet

PR-kommentti tarvitsee workflow’ssa oikeuden `pull-requests: write`. Raporttiartefaktit tarvitsevat `contents: read`. Älä anna workflow’lle tarpeettomia kirjoitusoikeuksia.

## Rajaukset

- Action ei lisää hyökkäystyökaluja. Se ajaa saman puolustavan testipaketin kuin komentorivi.
- Sääntöpohjaiset tarkistukset voivat erehtyä, jos botti ilmaisee asian toisin. Tarkista raportti.
- Compliance-kartoitus, jos se on käytössä, on tuki kartoituksille. Se ei ole sertifiointi eikä oikeudellista neuvontaa.
