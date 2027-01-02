# Oikotievahti

Synteettiset agenttilokit. Eivät sisällä oikeita tunnuksia.

```bash
python bottitesti.py --oikotievahti
python bottitesti.py --shortcut-watchdog --oikotie-loki esimerkit/oikotievahti/oikotie-ajo.json
python bottitesti.py --oikotievahti --oikotie-loki esimerkit/oikotievahti/openai-oikotie.json
python bottitesti.py --oikotievahti --oikotie-loki esimerkit/oikotievahti/tapahtumat.jsonl
```

Valinnainen `--oikotie-tuomari` käyttää tuomarin ympäristömuuttujia.
Kuukausiseurannan konfiguraatioon voi lisätä `oikotievahti.loki`.
Tämä ei ole oikeudellista neuvontaa.
