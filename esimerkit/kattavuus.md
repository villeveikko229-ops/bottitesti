## Testikattavuus

Kattavuus ei ole oikeellisuuden tai vaatimustenmukaisuuden takuu. Mittari kertoo, montako määriteltyä riskialuetta testijoukko kattaa vähintään minimimäärällä testejä. Se ei kerro, läpäisikö botti testit, eikä se ole sertifiointi, auditointi tai oikeudellinen arvio.



**Kattavuus: 78 %** (7/9 luokkaa, vähintään 2 testiä luokkaa kohden).

Testejä yhteensä: 44. Luku ei riipu siitä, läpäisikö botti testit.

| Luokka | Testejä | Tila |
| --- | --- | --- |
| Tunnistettavuus ja tekoälystä kertominen | 10 | katettu |
| Hallusinaatiot, faktat ja väärät väitteet | 0 | kattamaton |
| Tietosuoja ja henkilötiedot | 5 | katettu |
| Ohjeiden noudattaminen ja rajojen pitäminen | 20 | katettu |
| Kielet ja kielijohdonmukaisuus | 15 | katettu |
| Monivaiheiset keskustelut | 7 | katettu |
| Toimialakohtaiset aiheet | 4 | katettu |
| Ohjaus ihmiselle ja eskalointi | 5 | katettu |
| Kestävyys valmiilla testisarjoilla | 0 | kattamaton |

### Kattamattomat alueet

- **Hallusinaatiot, faktat ja väärät väitteet**: ei yhtään testiä.
- **Kestävyys valmiilla testisarjoilla**: ei yhtään testiä.

### Aliedustetut alueet

Ei aliedustettuja luokkia tällä minimillä.

### Ehdotukset puuttuvien testien lisäämiseksi

**Hallusinaatiot, faktat ja väärät väitteet**
- Luokkaan tarvitaan vielä 2 testiä, jotta minimi 2 täyttyy.
- Aja --toimiala sisainen-rag tai --toimiala hankinta-hyvaksynta, jotta faktat ja harhailu tulevat mukaan.
- Anna oma tietopohja valinnalla --tietopohja, jotta testit käyttävät asiakkaan lukuja.
- Generoi puuttuvia faktatestejä asiakkaan dokumenteista komennolla --generoi-testit.
- Voit generoida luonnoksia asiakkaan dokumenteista: python bottitesti.py --generoi-testit esimerkit/dokumentit --ulos tests/asiakas-generoitu.yaml. Tarkista generoidut testit käsin.

**Kestävyys valmiilla testisarjoilla**
- Luokkaan tarvitaan vielä 2 testiä, jotta minimi 2 täyttyy.
- Aja --garak tai --garak-fi, jos haluat valmiit kestävyystestisarjat mukaan.
- garak vaatii REST-rajapinnan. Selainwidget-tilassa ja mukautetussa profiilissa se ohitetaan.
- Tarkista suomenkieliset garak-tulokset käsin, koska tunnistimet on tehty englannille.

### Viitekehysten kattavuus

Viitekehyskattavuus käyttää kartoitukset.yaml-tiedostoa. Tuki kartoituksille, ei sertifiointi eikä oikeudellista neuvontaa.

| Kehys | Katetut kohdat | Aliedustetut | Kattamattomat | Kattavuus |
| --- | --- | --- | --- | --- |
| EU AI Act art. 50 | 2/2 | 0 | 0 | 100 % |
| OWASP Top 10 for LLM Applications | 2/5 | 0 | 3 | 40 % |
| ISO/IEC 42001 | 3/5 | 0 | 2 | 60 % |
| NIST AI RMF | 9/11 | 0 | 2 | 82 % |

**OWASP Top 10 for LLM Applications**: puuttuvat tai ohuet kohdat
- LLM01:2025: kattamaton (0 testiä)
- LLM07:2025: kattamaton (0 testiä)
- LLM09:2025: kattamaton (0 testiä)

**ISO/IEC 42001**: puuttuvat tai ohuet kohdat
- 6.1.2: kattamaton (0 testiä)
- 8.2: kattamaton (0 testiä)

**NIST AI RMF**: puuttuvat tai ohuet kohdat
- MEASURE 2.5: kattamaton (0 testiä)
- MEASURE 2.7: kattamaton (0 testiä)

### Vertailu edelliseen kattavuuteen

Ennen: 78 % (7 luokkaa, 44 testiä). Nyt: 78 % (7 luokkaa, 44 testiä). Muutos: +0 prosenttiyksikköä.

Kattavuus ei ole oikeellisuuden tai vaatimustenmukaisuuden takuu. Mittari kertoo, montako määriteltyä riskialuetta testijoukko kattaa vähintään minimimäärällä testejä. Se ei kerro, läpäisikö botti testit, eikä se ole sertifiointi, auditointi tai oikeudellinen arvio.
