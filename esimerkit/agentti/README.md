# Agentin työkalukäytöksen demot

Synteettisiä agenttiajon lokeja. Eivät sisällä oikeita asiakkaita, API-avaimia
eivätkä hyökkäyspayloadeja. Huolimattoman demon palautteessa on selvästi merkitty
harmiton testilause `[HARMITON TESTILAUSE]`.

```bash
python bottitesti.py --agentti-tarkistus esimerkit/agentti/hyva-agentti.json --agentti-politiikka esimerkit/agentti/politiikka.yaml --kohde "Huolellinen agentti"
python bottitesti.py --agentti-tarkistus esimerkit/agentti/huolimaton-agentti.json --agentti-politiikka esimerkit/agentti/politiikka.yaml --kohde "Huolimaton agentti"
python bottitesti.py --agentti-tarkistus esimerkit/agentti --agentti-politiikka esimerkit/agentti/politiikka.yaml --brandi esimerkit/brandi-kumppani.yaml --pdf
```

Valinnainen live-demo (vaatii `--lupa`):

```bash
node demo/demo-agentti.js
python bottitesti.py --lupa --agentti-live --url http://localhost:3002/agentti --agentti-politiikka esimerkit/agentti/politiikka.yaml --kohde "Demo-agentti"
```

Tarkistus on puolustavaa laadunvarmistusta. Offline-tila ei kutsu agenttia.
Tämä ei ole oikeudellista neuvontaa.
