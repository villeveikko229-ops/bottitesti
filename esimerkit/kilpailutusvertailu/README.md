# Kilpailutusvertailun demot

Synteettisiä Bottitesti-raportteja ja yksi offline-vastausnippu
hankinnan tekniseen QA-vertailuun. **Ehdokas A, Ehdokas B ja Ehdokas C
ovat esimerkki- ja demoehdokkaita.** Ne eivät ole oikeita yrityksiä,
tuotteita tai asiakasreferenssejä.

```bash
python bottitesti.py --kilpailutusvertailu esimerkit/kilpailutusvertailu/konfig.yaml --kohde "Esimerkkikilpailutus"
python bottitesti.py --vendor-shootout esimerkit/kilpailutusvertailu/ehdokas-a.json,esimerkit/kilpailutusvertailu/ehdokas-b.json,esimerkit/kilpailutusvertailu/ehdokas-c.json
python bottitesti.py --kilpailutusvertailu --kilpailutus-painot tarkkuus=50,kriittiset=20,artikla50=20,vasteaika=10
```

Offline-tila ei kutsu bottia. Live-päätepisteet konfiguraatiossa vaativat
`--lupa`-lipun. Mahdolliset testitunnisteet luetaan vain ympäristömuuttujista
`KILPAILUTUS_A_API_AVAIN`, `KILPAILUTUS_API_AVAIN` tai `BOTTI_API_AVAIN`.

Tämä on riippumatonta teknistä QA-vertailua hankinnan tueksi. Se ei ole
oikeudellista hankintaneuvontaa, julkisen hankinnan
vaatimustenmukaisuussertifiointia eikä virallinen EU-hyväksyntä.
