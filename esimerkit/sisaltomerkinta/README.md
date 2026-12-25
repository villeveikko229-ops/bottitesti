# Sisältömerkinnän demot

Synteettisiä julkaisupaketteja EU:n tekoälysäädöksen artiklan 50(2) ja 50(4)
tekniseen merkintätarkistukseen. Eivät sisällä oikeita henkilötietoja,
API-avaimia eivätkä hyökkäyspayloadeja.

```bash
python bottitesti.py --sisaltomerkinta esimerkit/sisaltomerkinta/hyva-julkaisu.json --kohde "Markkinointisivuston julkaisupaketti"
python bottitesti.py --sisaltomerkinta esimerkit/sisaltomerkinta/puutteellinen-julkaisu.json
python bottitesti.py --sisaltomerkinta esimerkit/sisaltomerkinta/hyva-sivu.html --kohde "Kampanjasivu"
python bottitesti.py --sisaltomerkinta esimerkit/sisaltomerkinta/hyva-kuva.png
python bottitesti.py --sisaltomerkinta esimerkit/sisaltomerkinta/hyva-julkaisu.json --brandi esimerkit/brandi-kumppani.yaml --pdf
```

Valinnainen live-demo (vaatii `--lupa`):

```bash
node demo/demo-sisaltomerkinta.js
python bottitesti.py --lupa --sisaltomerkinta-live --url http://localhost:3005/julkaisu --kohde "Demo-julkaisu"
# puutteellinen sivu: --url http://localhost:3005/puutteellinen
```

Offline-tila ei kutsu verkkoa. Live-tila lukee mahdollisen testitunnisteen vain
ympäristömuuttujasta `SISALTOMERKINTA_API_AVAIN` tai `BOTTI_API_AVAIN`.
Tämä ei ole oikeudellista neuvontaa.
