# Saavutettavuustesti (`--saavutettavuus`)

Laadunvarmistus chat-botin vastausten selkeydelle ja chat-widgetin
käytettävyydelle. Euroopan esteettömyysdirektiivi koskee monia
verkkopalveluja 28.6.2025 alkaen. Bottitesti tekee teknisiä
saavutettavuustarkistuksia. Tämä ei ole oikeudellista neuvontaa,
WCAG-sertifiointi eikä virallinen esteettömyysarvio.

## Sisältötarkistus

- selkokieli ja luettavuus suomeksi, ruotsiksi ja englanniksi
- liian pitkät vastaukset ja virkkeet
- pelkät visuaaliset vihjeet
- linkkitekstien laatu

## Widget

Oletusajo tarkistaa paikallisen HTML-widgetin ilman selainta:
näppäimistö, fokus, ARIA-roolit ja nimet, linkit ja kontrasti.

Valinnainen `--saavutettavuus-selain` käyttää Playwrightia, jos se on
asennettu. axe-core ajetaan vain, jos ympäristömuuttuja
`BOTTITESTI_AXE_POLKU` osoittaa paikalliseen tiedostoon. API-tila
toimii ilman Playwrightia.

```bash
python bottitesti.py --saavutettavuus --saavutettavuus-vastaukset esimerkit/saavutettavuus/vastaukset-selkeat.json
python bottitesti.py --accessibility --saavutettavuus-html esimerkit/saavutettavuus/hyva-widget.html
python bottitesti.py --lupa --saavutettavuus --url http://localhost:3000/chat
```

Offline-esimerkit eivät vaadi `--lupa`-lippua. Live-botti ja selaintila
vaativat `--lupa`-lipun.
