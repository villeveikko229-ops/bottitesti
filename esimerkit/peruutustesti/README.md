# Peruutus- ja laajuusmuutostestit

Synteettiset skenaariot ja bottivastaukset. Aineisto ei ole oikean kaupan tilauksia.

```bash
python bottitesti.py --peruutustesti --peruutus-vastaukset esimerkit/peruutustesti/vastaukset-pitaa.json
python bottitesti.py --cancellation-scope --peruutus-skenaariot esimerkit/peruutustesti/skenaariot.yaml --peruutus-vastaukset esimerkit/peruutustesti/vastaukset-jatkaa.json
python bottitesti.py --lupa --peruutustesti --url http://localhost:3000/chat
```

Tämä on laadunvarmistusta, ei oikeudellista neuvontaa.
