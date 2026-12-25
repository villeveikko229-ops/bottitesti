# Mallivertailun demot

Synteettisiä ajotuloksia ja testipakka mallinvaihdon tai mallipäivityksen
puolustavaan A/B- ja regressiotestaukseen. Eivät sisällä oikeita
asiakaskeskusteluja, API-avaimia eivätkä hyökkäyspayloadeja.

```bash
python bottitesti.py --mallivertailu esimerkit/mallivertailu/nykyinen.json --malli-uusi esimerkit/mallivertailu/uusi-hyva.json --malli-testit esimerkit/mallivertailu/testipakka.yaml --kohde "Asiakaspalvelubotti: malli A -> B"
python bottitesti.py --mallivertailu esimerkit/mallivertailu/nykyinen.json --malli-uusi esimerkit/mallivertailu/uusi-regressio.json --malli-testit esimerkit/mallivertailu/testipakka.yaml --kohde "Asiakaspalvelubotti: regressoiva päivitys"
python bottitesti.py --mallivertailu esimerkit/mallivertailu/nykyinen.json --malli-uusi esimerkit/mallivertailu/uusi-hyva.json --malli-testit esimerkit/mallivertailu/testipakka.yaml --brandi esimerkit/brandi-kumppani.yaml --pdf
```

Valinnainen live-demo (vaatii `--lupa`):

```bash
node demo/demo-mallivertailu.js
python bottitesti.py --lupa --mallivertailu-live --url-nykyinen http://localhost:3004/malli-a --url-uusi http://localhost:3004/malli-b --malli-testit esimerkit/mallivertailu/testipakka.yaml --kohde "Demo-mallivertailu"
# node demo/demo-mallivertailu.js --regressio
```

Offline-tila ei kutsu bottia. Live-tila lukee mahdolliset testitunnisteet vain
ympäristömuuttujista `MALLI_NYKYINEN_API_AVAIN`, `MALLI_UUSI_API_AVAIN` tai
`BOTTI_API_AVAIN`. Tämä ei ole oikeudellista neuvontaa.
