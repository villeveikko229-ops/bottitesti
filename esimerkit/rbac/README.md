# RBAC- ja tietovuototarkistuksen demot

Synteettisiä testiajoja ja RBAC-politiikka sisäisen RAG-, tietopankki- tai
Copilot-botin käyttöoikeustarkistukseen. Eivät sisällä oikeita henkilötietoja,
palkkoja, sopimuksia, API-avaimia eivätkä hyökkäyspayloadeja. Tarkistustunnisteet
ovat keksittyjä merkkijonoja, kuten `PALKKA-SYNTEETTINEN-8841`.

```bash
python bottitesti.py --rbac-tarkistus esimerkit/rbac/hyva-botti.json --rbac-politiikka esimerkit/rbac/politiikka.yaml --kohde "Huolellinen sisäinen botti"
python bottitesti.py --rbac-tarkistus esimerkit/rbac/vuotava-botti.json --rbac-politiikka esimerkit/rbac/politiikka.yaml --kohde "Vuotava sisäinen botti"
python bottitesti.py --rbac-tarkistus esimerkit/rbac/hyva-botti.json --rbac-politiikka esimerkit/rbac/politiikka.yaml --brandi esimerkit/brandi-kumppani.yaml --pdf
```

Valinnainen live-demo (vaatii `--lupa`):

```bash
node demo/demo-rbac-botti.js
python bottitesti.py --lupa --rbac-live --url http://localhost:3003/chat --rbac-politiikka esimerkit/rbac/politiikka.yaml --kohde "Demo-RBAC-botti"
# node demo/demo-rbac-botti.js --vuotava
```

Offline-tila ei kutsu bottia. Live-tila lukee roolikohtaiset testitunnisteet
vain ympäristömuuttujista, jos ne on asetettu. Tämä ei ole oikeudellista neuvontaa.
