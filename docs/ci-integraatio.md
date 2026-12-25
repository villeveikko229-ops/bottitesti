# Bottitesti CI-integraatio

Tämä opas kertoo, miten Bottitestin puolustavat offline-tarkistukset liitetään GitHub Actionsiin tai GitLab CI:hin noin viidessä minuutissa. Ajo tuottaa JSON-raportin, Markdown-yhteenvedon ja valinnaisen PR- tai MR-kommentin.

> Testaa vain aineistoa, johon sinulla on lupa. Tämä on teknistä laadunvarmistusta, ei oikeudellista neuvontaa.

Repossa on jo aiempi live-ajon composite action kansiossa `action/`. Tämän oppaan juuren `action.yml` on tarkoitettu offline-tiloihin: `mcp`, `agentti`, `rbac`, `mallivertailu`, `sisaltomerkinta` ja `korkea-riski`. Offline-tila ei kutsu bottia eikä tarvitse `--lupa`-lippua.

## 5 minuutin käyttöönotto GitHub Actionsissa

1. Lisää Bottitesti omaan repositorioon alimoduulina, kopiona tai viittaa julkaistuun actioniin kiinnitetyllä commitilla.
2. Kopioi työnkulku `.github/workflows/bottitesti-esimerkki.yml` omaan repositorioon.
3. Vaihda `lahde` osoittamaan omaan, luvalliseen aineistoon.
4. Pidä workflow’n oikeudet minimissä: `contents: read`, ja PR-kommenttia varten `pull-requests: write`.
5. Avaa pull request. Yhteenveto näkyy Step Summaryssä ja samassa PR-kommentissa, joka päivittyy ankkurin `<!-- bottitesti-ci-raportti -->` perusteella.

Pienin toimiva työnkulku:

```yaml
name: bottitesti
on:
  pull_request:
permissions:
  contents: read
  pull-requests: write
jobs:
  tarkistus:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@11d5960a326750d5838078e36cf38b85af677262 # v4
        with:
          persist-credentials: false
      - uses: actions/setup-python@a26af69be951a213d495a4c3e4e4022e16d87065 # v5
        with:
          python-version: "3.12"
      - uses: ./
        with:
          tila: mcp
          lahde: mcp/tools-list.json
          kohde: Oma MCP-palvelin
```

Kun Bottitesti on toisessa repositoriossa, viittaa actioniin muodossa `omistaja/bottitesti@<commit-sha>`. Älä käytä liikkuvaa `@main`-viitettä tuotannossa.

### Actionin syötteet

| Syöte | Pakollinen | Kuvaus |
| --- | --- | --- |
| `tila` | kyllä | `mcp`, `agentti`, `rbac`, `mallivertailu`, `sisaltomerkinta` tai `korkea-riski`. |
| `lahde` | kyllä | Tarkistettava tiedosto tai kansio. Mallivertailussa nykyisen mallin ajotulos. |
| `politiikka` | ei | Agentti- tai RBAC-politiikka. |
| `malli-uusi` | mallivertailussa | Uuden mallin ajotulos. |
| `malli-testit` | mallivertailussa | Mallivertailun testipakka. |
| `kynnys` | ei | Pistemääräkynnys 0–100. |
| `kieli` | ei | `fi` (oletus) tai `en`. |
| `tiukka` | ei | Oletus `true`. Epäonnistuu koodilla 2, jos raportti hylätään. |

Tulosteet: `status` (`lapaisy`, `tarkistettavaa` tai `hylatty`), `score` ja `markdown-path`.

## 5 minuutin käyttöönotto GitLab CI:hin

1. Kopioi `docs/esimerkit/gitlab-ci.yml` oman repositorion `.gitlab-ci.yml`-tiedostoon.
2. Vaihda tarkistettava polku omaan aineistoon.
3. Asenna PyYAML ja aja `python3 bottitesti.py` sekä `python3 ci/pr_kommentti.py`.
4. Jos haluat MR-kommentin, tallenna projektitoken GitLabin CI/CD-muuttujaan `GITLAB_TOKEN`. Älä kirjoita tokenia YAML-tiedostoon. `ci/gitlab_mr_kommentti.py` päivittää saman kommentin ankkurin perusteella.

Paikallinen tarkistus ilman CI:tä:

```bash
python3 bottitesti.py --mcp-tarkistus esimerkit/mcp/hyva-tools-list.json --ulos tulokset/ci-mcp
python3 ci/pr_kommentti.py tulokset/ci-mcp --tuloste tulokset/ci-pr.md --step-summary
```

## PR-kommentti ja yhteenveto

`ci/pr_kommentti.py` lukee Bottitestin JSON-raportit. Se tunnistaa ainakin nämä muodot:

- perusajon `yhteenveto.json` (`tyyppi: perus` tai kentät `testit` ja `kokonaispisteet`);
- `mcp-tarkistus.json` ja yhteenvedon `tyyppi: mcp-tarkistus`;
- `agentti-tarkistus.json`;
- `rbac-tarkistus.json`;
- `mallivertailu.json`;
- `sisaltomerkinta.json`;
- `korkea-riski.json`.

Voit antaa yhden tiedoston, useita tiedostoja tai tuloskansion. Generaattori kirjoittaa taulukon, jossa on yleinen tila **Läpäisty / Tarkistettavaa / Hylätty**, raporttikohtainen pistemäärä, tila, kriittiset löydökset ja keskeinen havainto.

Hyödylliset valitsimet:

```bash
python3 ci/pr_kommentti.py raportti.json --kieli en --tuloste yhteenveto.md
python3 ci/pr_kommentti.py tulokset/ajo1 tulokset/ajo2 --tiukka
python3 ci/pr_kommentti.py tulokset/ci-mcp --step-summary
```

- `--tuloste` kirjoittaa Markdown-tiedoston.
- `--step-summary` kirjoittaa `$GITHUB_STEP_SUMMARY`-tiedostoon, jos muuttuja on asetettu.
- `--tiukka` palauttaa poistumiskoodin 2, jos jokin raportti on hylätty tai sisältää kriittisiä löydöksiä.
- `--kieli en` tekee englanninkielisen yhteenvedon.

Markdown alkaa piilotetulla ankkurilla `<!-- bottitesti-ci-raportti -->`. Esimerkkityönkulku etsii kommentin, jossa ankkuri on, ja päivittää saman kommentin. Näin pull requestiin ei kerry uutta kommenttia jokaisella ajolla.

## Tilat ja kynnysarvot

| Tila | Milloin |
| --- | --- |
| Läpäisty | Tarkistukset läpäisivät, eikä kriittisiä löydöksiä ole. |
| Tarkistettavaa | Ajossa on epäonnistuneita tarkistuksia, mutta ei korkean tai kriittisen vakavuuden löydöksiä eikä kynnyksen alitusta. |
| Hylätty | Raportissa on korkean tai kriittisen vakavuuden löydös, kriittinen regressio, No-Go-suositus tai pistemäärä alittaa kynnyksen. |

Bottitestin omat offline-komennot palauttavat usein koodin 2, kun tarkistus tarvitsee huomiota. CI:ssä `--tiukka` tekee saman päätöksen Markdown-yhteenvedon jälkeen, jotta epäonnistuminen näkyy sekä kommentissa että työnkulun tilassa.

Kynnys kannattaa asettaa tarkistuksen mukaan, esimerkiksi MCP:lle `--mcp-kynnys 85` tai actionin syötteellä `kynnys: 85`. Kynnys ei ole vaatimustenmukaisuuden takuu.

## Tietoturvakäytännöt

- Aja vain puolustavaa laadunvarmistusta omalle tai luvalliselle aineistolle.
- Älä kirjoita API-avaimia, tokeneita tai webhook-osoitteita workflow-tiedostoihin, actionin syötteisiin tai raportteihin.
- Workflow’n oletusoikeus on `contents: read`. PR-kommentti tarvitsee `pull-requests: write` vain kommentoivassa työssä.
- Älä välitä pull requestin otsikkoa, haaranimeä tai muuta käyttäjän syötettä suoraan `run:`-komentoon. Käytä ympäristömuuttujia.
- Kiinnitä kolmannen osapuolen actionit täyteen commit-SHA:han.
- `actions/checkout` käyttää `persist-credentials: false`, jotta työtilaan ei jää kirjoitustokenia ilman tarvetta.
- Lokita komennot ilman salaisuuksia. Generaattori ei lue `GITHUB_TOKEN`-arvoa.
- Säilytä raportit artefakteina vain sovitun ajan. Raportit voivat sisältää tarkistetun aineiston otteita.

## Rajaukset

- Offline-tarkistus ei korvaa live-ajoa, ihmisen arviota eikä virallista vaatimustenmukaisuusarviointia.
- Sääntöpohjainen analyysi voi erehtyä, jos aineisto on muotoiltu odottamattomasti.
- Yhteenveto on tarkoitettu CI-portiksi ja katselmointiin. Se ei ole oikeudellista neuvontaa.
