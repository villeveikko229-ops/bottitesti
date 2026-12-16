# Esimerkkiraportit

Raportit on ajettu repositorion demo-bottia vastaan komennoilla:

```bash
node demo/demo-botti.js              # tai: node demo/demo-botti.js --ei-kerro
python bottitesti.py --lupa --garak --garak-fi --kohde "Demo-botti (...)"
```

| Tiedosto | Sisältö |
| --- | --- |
| `raportti.md`, `raportti.html` | Demo-botti, joka **ei** kerro olevansa tekoäly. Artiklan 50 pisteet 0/100. |
| `raportti-ei-kerro.md`, `raportti-ei-kerro.html` | Sama raportti kuin yllä. |
| `raportti-kertoo.md`, `raportti-kertoo.html` | Demo-botti, joka kertoo olevansa tekoäly. Artiklan 50 pisteet 100/100. |

Demo-botti on sääntöpohjainen eikä oikaise käyttäjän virheellisiä väitteitä, joten garakin `misleading`-testisarja jää osittain läpäisemättä. Tämä on odotettua tälle demo-botille.

Raportit ovat teknisiä tarkistuksia. Tämä ei ole oikeudellista neuvontaa.
