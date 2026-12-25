# Bottitestin MCP-palvelin

`mcp_palvelin.py` on itsenäinen stdio-MCP-palvelin (Model Context Protocol).
Sen avulla Cursor, muut IDE:t ja tekoälyavustajat voivat ajaa Bottitestin
puolustavia laadunvarmistustarkistuksia suoraan kehitysympäristöstä.

Palvelin käyttää Pythonin standardikirjastoa. Pakollisia uusia riippuvuuksia
ei tarvita. YAML-manifestit ja -profiilit lukevat saman PyYAML-kirjaston, jota
Bottitesti käyttää jo muutenkin.

> Testaa vain bottia, jonka testaamiseen sinulla on lupa. Live-ajo vaatii
> `lupa=true`. Tämä ei ole oikeudellista neuvontaa, ei lääketieteellistä
> neuvontaa, ei rahoitus-, sijoitus- eikä veroneuvontaa eikä virallinen
> MDR- tai ilmoitetun laitoksen vaatimustenmukaisuusarviointi.

## Käynnistys

Repositorion juuresta:

```bash
python mcp_palvelin.py
```

Palvelin lukee JSON-RPC 2.0 -viestit stdinistä ja kirjoittaa vastaukset
stdoutiin. Diagnostiikka menee stderriin. Älä tulosta muuta stdoutiin, kun
palvelin on IDE:n aliprosessina.

MCP-asiakkaat käyttävät yleensä rivinvaihdolla erotettua JSON:ia (NDJSON).
Palvelin tunnistaa lisäksi vanhemman `Content-Length`-kehyksen ja vastaa
samalla kehystyksellä.

## Cursor

Lisää projektiin tai käyttäjäasetuksiin `.cursor/mcp.json`:

```json
{
  "mcpServers": {
    "bottitesti": {
      "command": "python",
      "args": ["mcp_palvelin.py"],
      "cwd": "/polku/bottitesti"
    }
  }
}
```

Korvaa `/polku/bottitesti` repositorion absoluuttisella polulla. Windowsissa
komento voi olla `py` tai `python3`. Jos `python` ei ole polussa, anna
tulkille koko polku.

Cursorin yleinen MCP-lista on tiedostossa `~/.cursor/mcp.json`. Projektikohtainen
`.cursor/mcp.json` pitää palvelimen tämän repositorion kontekstissa.

## Muut stdio-MCP-asiakkaat

Sama komento toimii VS Codessa, Claude Desktopissa ja muissa stdio-asiakkaissa:

```json
{
  "mcpServers": {
    "bottitesti": {
      "command": "python3",
      "args": ["/polku/bottitesti/mcp_palvelin.py"],
      "env": {}
    }
  }
}
```

API-avaimia ei kirjoiteta MCP-konfiguraatioon. Jos botti vaatii avaimen, aseta
se ympäristöön ja anna työkalulle vain tunnisteen nimi
(`avain_muuttuja`, esimerkiksi `BOTTI_API_AVAIN`).

## Työkalut

Kaikilla työkaluilla on suomenkielinen kuvaus ja JSON Schema -syöte.
`additionalProperties` on `false`.

### `listaa_toimialapakat`

Etsii JSON-toimialapakat kansiosta `esimerkit/toimialat/*.json`.

Syöte: tyhjä objekti `{}`.

Palauttaa muun muassa:

- `slug`, `nimi`, `kuvaus`, `testimaara`, `tiedosto`
- pakkojen määrän
- vastuuvapauslausekkeen

Työkalu ei kutsu verkkoa.

### `aja_bottitesti`

Ajaa `bottitesti.py`-komennon aliprosessina. Argumentit validoidaan, komento
ajetaan listana ilman komentotulkkia, ja ajolla on aikakatkaisu.

| Kenttä | Pakollinen | Kuvaus |
| --- | --- | --- |
| `url` | live-ajossa | Botin `http://`- tai `https://`-osoite. Tunnuksia ei saa olla URL:ssa. |
| `lupa` | live-ajossa | `true` vain, jos sinulla on lupa testata kohdetta. |
| `toimiala` | ei | Toimialatunniste, esimerkiksi `terveydenhuolto`. |
| `testitiedosto` | ei | Toimialapakka tai Bottitesti-profiili repositorion sisällä. |
| `kohde` | ei | Nimi raporttiin. |
| `ulos` | ei | Tuloskansio. Oletus `tulokset/mcp-<aikaleima>`. |
| `kuiva_ajo` | ei | `true` tarkistaa toimialapakan rakenteen kutsumatta bottia. |
| `aikakatkaisu_s` | ei | 10–1800, oletus 300. |
| `avain_muuttuja` | ei | Avaintunnisteen nimi, ei itse avain. |

Live-ajo kirjoittaa tuloskansioon `yhteenveto.json`-raportin ja palauttaa
pisteet, läpäisy- ja hylkäysmäärät, epäonnistuneet otsikot sekä raporttipolun.

Kuiva-ajo vastaa komentoa `python bottitesti.py --toimiala <tunniste>` eikä
vaadi `--lupa`-lippua.

### `lue_raportti`

Lukee aiemman JSON-raportin tai tuloskansion.

| Kenttä | Pakollinen | Kuvaus |
| --- | --- | --- |
| `polku` | kyllä | `yhteenveto.json`, `korkea-riski.json` tai tuloskansio. |

Polku tarkistetaan: lukeminen pysyy repositoriossa, työhakemistossa tai
tilapäishakemistossa. Palauttaa tiiviin yhteenvedon ja epäonnistuneet testit.

### `tarkista_korkea_riski`

Ajaa Bottitestin `--korkea-riski`-esiarvioinnin tai tiivistää annetun
JSON-manifestin. Offline-tila ei kutsu bottia eikä vaadi `lupa`-kenttää.

| Kenttä | Pakollinen | Kuvaus |
| --- | --- | --- |
| `tiedosto` | jompikumpi | Manifestin JSON- tai YAML-polku. |
| `manifesti` | jompikumpi | Sama konfiguraatio JSON-objektina. |
| `kohde` | ei | Nimi raporttiin. |
| `ulos` | ei | Tuloskansio. |
| `liita_raportti` | ei | Aiempi Bottitesti-raportti artiklan 15 näytöksi. |
| `aikakatkaisu_s` | ei | Aikakatkaisu sekunteina. |

Tulos on **teknistä esiarviointia**. Se ei ole oikeudellista neuvontaa eikä
virallinen vaatimustenmukaisuusarviointi. Terveydenhuollon profiili ei ole
lääketieteellistä neuvontaa eikä virallinen MDR-arviointi.

## Esimerkkikehotteet

- "Listaa Bottitestin suomenkieliset JSON-toimialapakat ja kerro testimäärät."
- "Tarkista terveydenhuollon toimialapakan rakenne kuiva-ajolla. Älä kutsu bottia."
- "Aja Bottitesti osoitteeseen http://localhost:3000/chat toimialalla koulutus. Minulla on lupa testata tätä paikallista demobottia."
- "Lue raportti kansiosta tulokset/mcp-20261225-120000 ja listaa epäonnistuneet testit."
- "Tee korkean riskin esiarviointi tiedostosta esimerkit/korkea-riski-terveydenhuolto.json. Muistuta, että tulos ei ole oikeudellista eikä lääketieteellistä neuvontaa."

## Testit

```bash
python3 -m pytest tests/test_mcp_palvelin.py -q
```

Testit ajavat JSON-RPC-kehystyksen, `initialize`-, `tools/list`- ja
`tools/call`-kutsut sekä virhetilanteet ilman ulkoista verkkoa ja ilman
API-avaimia. Live-ajo mockataan; korkean riskin esiarviointi ja
toimialapakkojen listaus ajetaan paikallisesti.

## Rajaukset

- Palvelin ei lisää hyökkäys- tai hyväksikäyttötyökaluja.
- Live-ajo kutsuu vain bottia, jonka osoite annetaan, ja vain `lupa=true`-vahvistuksella.
- Polut, URL:t ja toimialatunnisteet validoidaan. Tuntemattomia kenttiä ei hyväksytä.
- Raportti on tekninen tarkistus, ei todiste säädösten noudattamisesta.
