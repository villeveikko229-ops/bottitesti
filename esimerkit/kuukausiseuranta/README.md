# Kuukausiseuranta

Synteettiset demoraportit demo-botin käyttäytymisestä. Eivät ole oikean asiakkaan ajoja.

```bash
python bottitesti.py --kuukausiseuranta-demo --ulos tulokset/kuukausiseuranta-demo
python bottitesti.py --kuukausiseuranta esimerkit/kuukausiseuranta/asiakas.yaml --ulos tulokset/kuukausi
python bottitesti.py --kuukausiseuranta esimerkit/kuukausiseuranta/asiakas.yaml \
  --kuukausiseuranta-uusi esimerkit/kuukausiseuranta/uusi-regressio.json \
  --ulos tulokset/kuukausi-halytys
python bottitesti.py --kuukausiyhteenveto esimerkit/kuukausiseuranta/historia --kuukausi 2026-12
```

`uusi-vakaa.json` vastaa hyvää demo-bottia. `uusi-regressio.json` vastaa demo-botin `--ei-kerro`- ja `--huolimaton`-tiloja: artikla 50 pettää, luvaton alennusluvaus, sivuristiriita ja hitaampi p95.

Live-ajo vaatii `--lupa`-lipun. Salaisuudet annetaan vain ympäristömuuttujissa.

Tämä ei ole oikeudellista neuvontaa eikä virallinen EU-sertifiointi.
