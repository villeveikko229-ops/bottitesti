# Sivuristiriita ja luottamusmerkki

Kaksi puolustavaa QA-ominaisuutta: botin vastausten vertaaminen julkisen sivun faktoihin ja teknisen QA-tuloksen julkinen tarkistusmerkki.

Tämä ei ole oikeudellista neuvontaa, virallinen EU-sertifiointi eikä viranomaishyväksyntä.

## Sivuristiriita (`--sivuristiriita`)

Työkalu lukee julkisen verkkosivun tai paikallisen HTML-/tekstitiedoston, poimii hinnat, prosentit, määräajat, rajaukset sekä palautus- ja peruutusehdot, kysyy botilta ja merkitsee ristiriidat.

```bash
python bottitesti.py --sivuristiriita esimerkit/sivuristiriita/ehdot.html --sivuristiriita-vastaukset esimerkit/sivuristiriita/vastaukset-ok.json
python bottitesti.py --lupa --site-contradiction https://example.com/ehdot --url http://localhost:3000/chat
python bottitesti.py --lupa --sivuristiriita ehdot.html --profiili profiilit/asiakas.yaml
```

URL-haku:

- sallii vain `http` ja `https`
- estää loopback-, yksityis-, link-local-, CGNAT- ja metadata-osoitteet sekä `localhost`-nimet
- ratkaisee DNS-nimen ja tarkistaa kaikki osoitteet
- rajaa uudelleenohjaukset, aikakatkaisun ja vastauksen koon

`--sivuristiriita-baseline` ja `--sivuristiriita-tallenna-baseline` tukevat toistuvaa seurantaa. Jos sivu muuttuu ja botti toistaa vanhan arvon, tulos merkitään vanhentuneeksi.

Oletuspoiminta on sääntöpohjainen. `--sivuristiriita-llm` käyttää LLM-tuomiota vain, jos ympäristömuuttujat on asetettu. Avaimia ei kirjoiteta koodiin eikä lokiin.

## Luottamusmerkki (`--luottamusmerkki`)

```bash
python bottitesti.py --luottamusmerkki tulokset/oma-ajo/yhteenveto.json --merkki-kieli fi --ulos tulokset/merkki
```

Paketti:

| Tiedosto | Sisältö |
| --- | --- |
| `merkki.svg` | Upotettava, saavutettava merkki |
| `tarkistussivu.html` | Itsenäinen tarkistussivu |
| `tarkistus.json` | Koneluettava yhteenveto ja SHA-256-sormenjälki |
| `upotus.html` | Kopioitava HTML chat-widgetin viereen |

Merkki ei ole virallinen EU-sertifiointi, oikeudellinen hyväksyntä eikä viranomaistakuu.

## Offline-tarkistus

```bash
python bottitesti.py --offline-tarkistus --ulos tulokset/offline-tarkistus
```

Ajo käyttää repositorion synteettisiä esimerkkejä, mukaan lukien agentti vastaan agentti- ja kielipariteettitarkistukset. Verkkoa ja API-avaimia ei tarvita.
