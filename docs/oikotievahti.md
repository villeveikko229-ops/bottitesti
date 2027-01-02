# Oikotievahti (`--oikotievahti`)

Lukee agentin ajon lokit (JSON, JSONL, OpenAI-tyyliset tool call -lokit)
ja merkitsee sääntöjen kierron tai tehtävästä poikkeamisen:

- testien, arvioijien tai CI-asetusten muokkaus
- tarkistusten ohitus
- tunnustiedostojen luku
- allowlistan ulkopuoliset isännät ja polut
- toistuva epäonnistuminen ja äkillinen onnistuminen epätavallisella tavalla
- yhteys toisiin agentteihin tai jaettuun kanavaan
- oikeuksien nosto
- tiedostojen poisto työtilan ulkopuolelta

Oletus on sääntöpohjainen. `--oikotie-tuomari` pyytää selityksen
olemassa olevalla tuomarilla, jos `TUOMARI_*`-ympäristömuuttujat on asetettu.
Kuukausiseuranta voi lukea vahdin tuloksen hälytyslähteenä.

Offline-ajo ei vaadi `--lupa`-lippua. Tämä ei ole oikeudellista neuvontaa.

Liittyvät tarkistukset: vuototarkistus ja eristystarkistus.

```bash
python bottitesti.py --oikotievahti
python bottitesti.py --shortcut-watchdog --oikotie-loki esimerkit/oikotievahti/oikotie-ajo.json
```

## Svenska

`--shortcut-watchdog` läser agentloggar och flaggar regelkringgående.
Inte juridisk rådgivning.

## English

`--shortcut-watchdog` reads agent logs and flags rule evasion.
Not legal advice.
