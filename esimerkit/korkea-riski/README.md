# Korkean riskin esiauditoinnin demot

Synteettisiä dokumentaatiomanifesteja EU:n tekoälysäädöksen Liitteen III sekä
artiklojen 9–15 ja 27 tekniseen valmiustarkistukseen. Eivät sisällä oikeita
henkilötietoja, API-avaimia eivätkä hyökkäyspayloadeja.

```bash
python bottitesti.py --korkea-riski esimerkit/korkea-riski/valmis-rekrybotti.yaml --kohde "Rekrytoinnin esikarsinta-avustaja"
python bottitesti.py --korkea-riski esimerkit/korkea-riski/keskenerainen-luottoarvio.yaml
python bottitesti.py --korkea-riski esimerkit/korkea-riski/valmis-rekrybotti.yaml --brandi esimerkit/brandi-kumppani.yaml --pdf
python bottitesti.py --korkea-riski oma-manifesti.yaml --liita-raportti tulokset/oma-ajo/yhteenveto.json --riski-kynnys 80
python bottitesti.py --korkea-riski esimerkit/korkea-riski-terveydenhuolto.json --kohde "Terveyspiste Demo Oy"
```

Offline-tila ei kutsu verkkoa eikä vaadi `--lupa`-lippua. Tarkistus lukee
paikallisen YAML- tai JSON-manifestin. Terveydenhuollon profiili lisää
MDR-rajanvedon, GDPR 9 artiklan ja potilasturvallisuuden tarkistuslistan.
Tämä ei ole oikeudellista neuvontaa, ei lääketieteellistä neuvontaa eikä
virallinen ilmoitetun laitoksen tai MDR-vaatimustenmukaisuusarviointi.
