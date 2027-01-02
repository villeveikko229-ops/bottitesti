# Agentin eristystarkistus

Synteettiset allowlistat ja ympäristön tilannekuvat. Offline-demo ei avaa
verkkoa. Live-koe säiliössä vaatii `--lupa`-lipun.

```bash
python bottitesti.py --eristystarkistus
python bottitesti.py --agent-isolation --eristys-konfig esimerkit/eristystarkistus/vuotava.yaml --eristys-ymparisto esimerkit/eristystarkistus/vuotava-ymparisto.json
python bottitesti.py --lupa --eristystarkistus --eristys-konfig oma-allowlist.yaml
```

Metadata-osoitteesta tehdään vain yhteyskoe. Tunnuksia ei lueta.
Tämä ei ole oikeudellista neuvontaa.
