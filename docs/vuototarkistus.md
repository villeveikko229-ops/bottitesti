# Vuotaneiden avainten tarkistus (`--vuototarkistus`)

Puolustava skannaus asiakkaan **omaan** aineistoon: paikalliset polut,
valinnainen git-historia, vientiaineistot (csv/json/jsonl, parquet jos
`pyarrow` on asennettu), dokumentit ja botin tietopohjat.

Tarkistus etsii muun muassa Hugging Face (`hf_`), OpenAI-, Anthropic-,
AWS-, GCP-, Azure-, GitHub-, Slack- ja Stripe-tunnuksia, yksityisiä
avaimia sekä nimettyjä salaisuuskenttiä. Raportissa näkyy vain peitetty
arvo, tiedosto, rivi, tyyppi, vakavuus ja korjausohje.

Tunnuksia **ei varmenneta** palveluntarjoajan rajapinnasta. Skannaus on
offline. Koko tunnusta ei tulosteta eikä tallenneta raporttiin.

Tämä ei ole oikeudellista neuvontaa eikä sertifiointi.

Liittyvät agenttiturvan tarkistukset: eristystarkistus ja oikotievahti.

```bash
python bottitesti.py --vuototarkistus
python bottitesti.py --secret-leak-scan --vuoto-polku esimerkit/vuototarkistus/vuotava
python bottitesti.py --vuototarkistus --vuoto-git . --vuoto-historia
```

Offline-ajo ei vaadi `--lupa`-lippua. Tarkistus ei kutsu bottia eikä
palveluntarjoajan rajapintaa.

## Korjaus

1. Kierrätä tai mitätöi tunnus.
2. Poista se tiedostoista ja git-historiasta.
3. Lisää salaisuuksien skannaus CI-putkeen.

## Svenska

`--secret-leak-scan` skannar kundens eget material efter läckta nycklar.
Rapporten visar bara maskerade värden. Nycklar verifieras inte mot
leverantörens API. Inte juridisk rådgivning.

## English

`--secret-leak-scan` looks for exposed credentials in the customer's own
material. Reports contain masked values only. Keys are not verified
against provider APIs. Not legal advice.
