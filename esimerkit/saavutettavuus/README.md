# Saavutettavuustesti

Synteettiset kysymykset, vastaukset ja chat-widgetit. API-tila toimii ilman Playwrightia.

```bash
python bottitesti.py --saavutettavuus --saavutettavuus-vastaukset esimerkit/saavutettavuus/vastaukset-selkeat.json
python bottitesti.py --accessibility --saavutettavuus-html esimerkit/saavutettavuus/puutteellinen-widget.html --saavutettavuus-vastaukset esimerkit/saavutettavuus/vastaukset-puutteelliset.json
python bottitesti.py --lupa --saavutettavuus --url http://localhost:3000/chat
python bottitesti.py --lupa --saavutettavuus --saavutettavuus-selain --url http://localhost:3000/widget --profiili esimerkit/profiili-selain-widget.yaml
```

Selaintila vaatii Playwrightin ja `--lupa`-lipun. Tämä ei ole oikeudellista neuvontaa eikä sertifiointi.
