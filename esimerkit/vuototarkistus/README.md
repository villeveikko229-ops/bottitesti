# Vuotaneiden avainten tarkistus

Synteettinen demoaineisto. Tiedostot eivät sisällä oikeita API-avaimia.
Vuotavan kansion merkkijonot on tehty tunnistusta varten ja ne ovat
käyttökelvottomia.

```bash
python bottitesti.py --vuototarkistus
python bottitesti.py --secret-leak-scan --vuoto-polku esimerkit/vuototarkistus/vuotava
python bottitesti.py --vuototarkistus --vuoto-polku esimerkit/vuototarkistus/puhdas
```

Tunnuksia ei varmenneta palveluntarjoajan rajapinnasta. Raportissa näkyy
vain peitetty arvo. Tämä ei ole oikeudellista neuvontaa.
