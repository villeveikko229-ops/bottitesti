# Kilpailutusvertailu

`--kilpailutusvertailu` (alias `--vendor-shootout`) vertaa 2–5 asiakaspalvelubotin ehdokasta samoilla teknisillä kriteereillä ennen hankintapäätöstä.

## Mitä vertailu tekee

- Lukee hankintakonfiguraation JSON- tai YAML-muodossa, 2–5 Bottitesti-raporttia tai offline-vastausnipun.
- Pisteyttää ehdokkaat läpinäkyvillä oletuspainoilla: tekninen läpäisy 40 %, kriittiset virheet ja turvarajat 25 %, EU AI Act artikla 50 -läpinäkyvyys 20 % ja vasteaika p95 15 %, kun mittaus on saatavilla.
- Antaa verdiktit **JULKAISUVALMIS**, **JULKAISUVALMIS VARAUKSIN** ja **VAATII KORJAUKSIA**.
- Merkitsee hylkäysperusteet, tasapelit ja tilanteen, jossa yksikään ehdokas ei läpäise kriittisiä kynnyksiä.
- Kirjoittaa itsenäiset JSON-, Markdown- ja HTML-raportit ilman CDN-riippuvuuksia.

## Esimerkki

```bash
python bottitesti.py --kilpailutusvertailu esimerkit/kilpailutusvertailu/konfig.yaml --ulos tulokset/kilpailutus
python bottitesti.py --vendor-shootout esimerkit/kilpailutusvertailu/ehdokas-a.json,esimerkit/kilpailutusvertailu/ehdokas-b.json,esimerkit/kilpailutusvertailu/ehdokas-c.json
python bottitesti.py --offline-tarkistus --ulos tulokset/offline-tarkistus
```

Niputetut ehdokkaat Ehdokas A, Ehdokas B ja Ehdokas C ovat esimerkki- ja demoehdokkaita. Ne eivät ole oikeita yrityksiä, tuotteita tai asiakasreferenssejä.

## Live-tila

Konfiguraation `url`-kentät kutsuvat testipäätepisteitä vain, kun `--lupa` on annettu. Testitunnisteet luetaan ympäristömuuttujista `KILPAILUTUS_<ID>_API_AVAIN`, `KILPAILUTUS_API_AVAIN` tai `BOTTI_API_AVAIN`. Avaimia ei kirjoiteta koodiin eikä lokiin.

## Rajaus

Tämä on riippumatonta teknistä QA-vertailua hankinnan tueksi. Se ei ole oikeudellista hankintaneuvontaa, julkisen hankinnan vaatimustenmukaisuussertifiointia eikä virallinen EU-hyväksyntä.
