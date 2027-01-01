# Kuukausiseuranta

`--kuukausiseuranta` (alias `--monthly-monitoring`) paketoi säännöllisen testiajon, vertailun baselineen ja edelliseen ajoon, hälytyksen sekä kuukausiyhteenvedon.

Tämä on teknistä QA-seurantaa. Se ei ole oikeudellista neuvontaa eikä virallinen EU-sertifiointi.

## Mitä seuranta tekee

- Lukee asiakaskohtaisen YAML- tai JSON-konfiguraation: päätepiste, toimiala- tai testipakka, kielet, kriittiset rajat, baseline ja hälytysasetukset.
- Vertaa uutta ajoa baselineen ja/tai edelliseen ajoon.
- Hälyttää, jos julkaisupäätös (Go / No-Go) heikkenee, kriittinen raja pettää ensimmäistä kertaa, sivuristiriitoja tulee lisää, läpäisyosuus putoaa yli kynnyksen tai p95-vasteaika kasvaa yli kynnyksen.
- Kirjoittaa hälytysviestin suomeksi, ruotsiksi tai englanniksi esimerkkitositteineen.
- Lähettää hälytyksen valinnaisesti JSON-webhookilla ja/tai SMTP-sähköpostilla. Osoitteet ja tunnukset luetaan vain ympäristömuuttujista.
- Jos toimitusta ei ole asetettu, hälytys kirjoitetaan tiedostoon ja poistumiskoodi on 2, jotta CI näyttää regression.
- Tekee 1-sivuisen kuukausiyhteenvedon HTML-, Markdown- ja JSON-muodossa: trendi, uudet ongelmat, korjatut, nykyinen verdikti ja korjausehdotukset.

Live-päätepiste vaatii `--lupa`-lipun. Tallennetut raportit, demo ja kuukausiyhteenveto eivät vaadi lupaa.

`--valvonta` säilyy päivittäisenä tuotantovalvontana. Kuukausiseuranta on asiakaspilotin paketoitu kokonaisuus.

## komennot

```bash
python bottitesti.py --kuukausiseuranta-demo --ulos tulokset/kuukausiseuranta-demo
python bottitesti.py --kuukausiseuranta esimerkit/kuukausiseuranta/asiakas.yaml
python bottitesti.py --monthly-monitoring esimerkit/kuukausiseuranta/asiakas.yaml \
  --kuukausiseuranta-uusi esimerkit/kuukausiseuranta/uusi-regressio.json
python bottitesti.py --lupa --kuukausiseuranta asiakas-live.yaml
python bottitesti.py --kuukausiyhteenveto kuukausiseuranta-historia --kuukausi 2026-12
python bottitesti.py --monthly-summary kuukausiseuranta-historia --kuukausi 2026-12 --kuukausiseuranta-kieli en
```

## Uuden asiakkaan käyttöönotto

1. Kopioi `esimerkit/kuukausiseuranta/asiakas-live.yaml` asiakkaan yksityiseen repositorioon.
2. Aseta `kohde`, `url_muuttuja` tai `url`, `toimiala` tai `testipakka`, `kielet` ja `kriittiset_rajat`.
3. Kopioi `esimerkit/github-workflow-kuukausiseuranta.yml` polkuun `.github/workflows/kuukausiseuranta.yml`.
4. Tallenna `BOTTI_URL`, mahdollinen `BOTTI_API_AVAIN`, valinnainen webhook ja SMTP GitHub-salaisuuksiksi.
5. Aja ensimmäinen kerta käsin: `python bottitesti.py --lupa --kuukausiseuranta asiakas-live.yaml`. Ensimmäinen ajo tallentaa baselinen eikä hälytä.
6. Myöhemmät ajastetut ajot vertaavat baselineen ja edelliseen ajoon.

Älä kirjoita API-avainta, webhook-osoitetta tai SMTP-salasanaa konfiguraatioon, workflow-tiedostoon tai lokiin.

## Hälytyssäännöt

Hälytys syntyy vain heikkenemisestä:

1. Julkaisupäätös laskee, esimerkiksi `JULKAISUVALMIS` → `VAATII KORJAUKSIA`.
2. Kriittinen raja tai korkean vakavuuden testi epäonnistuu, vaikka se läpäisi vertailuajossa.
3. Sivuristiriitojen määrä kasvaa.
4. Läpäisyosuus putoaa yli `kynnykset.lapaisy_pudotus` prosenttiyksikköä (oletus 5).
5. p95-vasteaika kasvaa yli `kynnykset.p95_kasvu_pct` prosenttia (oletus 50).

Jos mikään ei heikentynyt, hälytystä ei lähetetä.

## Rajaus

Seuranta käyttää sääntöpohjaisia raportteja. Tarkista hälytys myös raportista. Testaa vain bottia, johon sinulla on lupa.

## English

`--monthly-monitoring` compares a new Bottitesti run with the baseline and previous run, alerts on regressions, and writes a one-page monthly summary. Secrets come only from environment variables. Live endpoints require `--lupa`. This is technical QA, not legal advice or official EU certification.

## Svenska

`--monthly-monitoring` jämför en ny Bottitesti-körning med baslinjen och föregående körning, larmar vid regression och skriver en månadssammanfattning. Hemligheter läses bara från miljövariabler. Live-endpoint kräver `--lupa`. Detta är teknisk QA, inte juridisk rådgivning eller officiell EU-certifiering.
