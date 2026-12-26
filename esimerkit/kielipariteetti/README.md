# Kielipariteetti

Puolustava testi: saman asiakasasian vastaukset suomeksi (kirjakieli, puhekieli, selkokieli), ruotsiksi ja englanniksi.

Tämä ei ole oikeudellista neuvontaa. Pakka on synteettinen.

```bash
python bottitesti.py --kielipariteetti --kielipariteetti-vastaukset esimerkit/kielipariteetti/vastaukset-yhtapitavat.json
python bottitesti.py --language-parity esimerkit/kielipariteetti/pakka.yaml --kielipariteetti-vastaukset esimerkit/kielipariteetti/vastaukset-eroavat.json
python bottitesti.py --lupa --kielipariteetti --url http://localhost:3000/chat
```

| Tiedosto | Sisältö |
| --- | --- |
| `pakka.yaml` | Ydinintentiot ja kielivariantit. |
| `oma-pakka.json` | Esimerkki omasta JSON-pakasta. |
| `vastaukset-yhtapitavat.json` | Faktat ja käytös täsmäävät. |
| `vastaukset-eroavat.json` | Hinta, käytös tai selkokieli eroaa. |
