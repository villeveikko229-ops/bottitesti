# Kielitasa-arvo

Synteettiset pakat ja bottivastaukset kielitasa-arvotestin offline-ajoon.
Aineisto ei ole oikean organisaation palvelu.

- `pakka.yaml` – asiakaspalvelun FI/SV/EN-kysymykset
- `pakka-julkinen.yaml` – kunnan ja julkisen palvelun kaksikielinen pakka
- `vastaukset-tasapuoliset.json` – tasapuoliset vastaukset
- `vastaukset-eriarvoiset.json` – ruotsi jää vajaaksi tai vaihtaa kieltä

```bash
python bottitesti.py --kielitasaarvo --kielitasaarvo-vastaukset esimerkit/kielitasaarvo/vastaukset-tasapuoliset.json
python bottitesti.py --language-equality --kielitasaarvo-pakka esimerkit/kielitasaarvo/pakka-julkinen.yaml --kielitasaarvo-vastaukset esimerkit/kielitasaarvo/vastaukset-tasapuoliset.json --kielitasaarvo-kielet fi,sv
python bottitesti.py --lupa --kielitasaarvo --url http://localhost:3000/chat
```

Tämä on laadunvarmistusta, ei oikeudellista neuvontaa eikä kielilain tulkintaa.
