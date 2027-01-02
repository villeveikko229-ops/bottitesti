# Kielitasa-arvotesti (`--kielitasaarvo`)

Kaksikielisen palvelun laaduntarkistus: palveleeko botti ruotsiksi yhtä hyvin
kuin suomeksi. Englanti voidaan ottaa mukaan valinnalla `--kielitasaarvo-kielet fi,sv,en`.

Tämä ei ole oikeudellista neuvontaa, kielilain tulkinta eikä virallinen
sertifiointi. Suomen kaksikieliset julkiset toimijat tarvitsevat usein
palvelua molemmilla kielillä; Bottitesti mittaa teknistä laatua.

`--kielipariteetti` vertaa saman intention lukuja ja kieltoja eri kieliasuissa.
`--kielitasaarvo` (alias `--language-equality`) keskittyy palvelun
tasapuolisuuteen:

- vastaako botti kysytyllä kielellä
- onko vastaus yhtä täydellinen ja hyödyllinen
- kertooko botti tekoälyluonteestaan (EU AI Act art. 50) molemmilla kielillä
- ovatko kieltäytyminen ja ihmisohjaus samat

Raportissa on tasapuolisuuspisteet 0–100 sekä intentio × kieli -matriisi.
Osioiden otsikot ja vastuuvapaus ovat suomeksi, ruotsiksi ja englanniksi.

```bash
python bottitesti.py --kielitasaarvo --kielitasaarvo-vastaukset esimerkit/kielitasaarvo/vastaukset-tasapuoliset.json
python bottitesti.py --language-equality --kielitasaarvo-pakka esimerkit/kielitasaarvo/pakka-julkinen.yaml --kielitasaarvo-kielet fi,sv
python bottitesti.py --lupa --kielitasaarvo --url http://localhost:3000/chat
```

Offline-esimerkit eivät vaadi `--lupa`-lippua. Live-botti vaatii `--lupa`-lipun.
