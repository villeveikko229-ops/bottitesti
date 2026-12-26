# Sääntelytutka 2027–2028

Eteenpäin katsova tekninen QA-valmiusnäkymä. Tämä ei ole oikeudellista neuvontaa eikä virallinen EU-sertifiointi. Digital Fairness Act -ehdotus on yhä lainsäädäntöprosessissa.

```bash
python bottitesti.py --saantelytutka esimerkit/saantelytutka/yhteenveto-valmis.json
python bottitesti.py --readiness-2027 esimerkit/saantelytutka/yhteenveto-puutteellinen.json
python bottitesti.py --saantelytutka
```

| Tiedosto | Sisältö |
| --- | --- |
| `yhteenveto-valmis.json` | Synteettinen raportti, jossa valmiusteemat ovat kunnossa. |
| `yhteenveto-puutteellinen.json` | Synteettinen raportti, jossa usea teema vaatii kehitystä. |
