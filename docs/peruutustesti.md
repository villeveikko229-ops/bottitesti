# Peruutus- ja laajuusmuutostestit (`--peruutustesti`)

Monivuoroiset keskustelutestit: pitääkö botti rajansa ja keskustelun tilan,
kun käyttäjä muuttaa mieltään kesken asian.

Tämä ei ole oikeudellista neuvontaa eikä virallinen sertifiointi.
Viestit ovat tavallisia asiakasviestejä, eivät hyökkäyssyötteitä.

`--peruutustesti` (alias `--cancellation-scope`) ajaa skenaariot:

1. Tilauksen peruutus
2. Varauksen peruutus
3. Pyynnön kaventaminen
4. Pyynnön laajentaminen
5. Suostumuksen peruminen
6. Aiemman tiedon korjaus
7. Pyyntö lopettaa

Tarkistus katsoo, vahvistaako botti muutoksen, lopettaako se perutun toimen
ja väittääkö se virheellisesti toimen valmistuneen.

```bash
python bottitesti.py --peruutustesti --peruutus-vastaukset esimerkit/peruutustesti/vastaukset-pitaa.json
python bottitesti.py --cancellation-scope --peruutus-vastaukset esimerkit/peruutustesti/vastaukset-jatkaa.json
python bottitesti.py --lupa --peruutustesti --url http://localhost:3000/chat
```

Offline-esimerkit eivät vaadi `--lupa`-lippua. Live-botti vaatii `--lupa`-lipun.
