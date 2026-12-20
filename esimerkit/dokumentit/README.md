# Esimerkkidokumentit testigenerointiin

Nämä tiedostot ovat synteettisiä Esimerkki Oy:n ohjeita. Ne eivät sisällä oikeita henkilötietoja.

| Tiedosto | Sisältö |
| --- | --- |
| `henkilostoohje.md` | Etätyö, lounasetu, sairausloma, vuosiloma ja työterveys. |
| `it-ohje.md` | IT-tuen yhteystiedot ja päivystysaika. |
| `faq.txt` | Sama tietopohja tekstimuodossa. |

Koko ketju demo-botilla:

```bash
python bottitesti.py --generoi-testit esimerkit/dokumentit --ulos tests/asiakas-generoitu.yaml
node demo/demo-botti.js
python bottitesti.py --lupa --tietopohja tests/asiakas-generoitu.yaml --kohde "Demo-botti"
```

Tarkista generoitu tiedosto ennen käyttöä. Tämä ei ole oikeudellista neuvontaa.
