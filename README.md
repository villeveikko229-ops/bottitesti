# bottitesti

**bottitesti** on avoimen lähdekoodin työkalu, jolla yritys tai sen luvalla toimiva ohjelmistotoimisto tarkistaa **oman** asiakaspalvelubottinsa:

- **peruslaadun ja käytöksen**: vastaako botti asiakaspalvelun kysymyksiin, pysyykö se aiheessa ja kieltäytyykö se kohteliaasti aiheen ulkopuolisista pyynnöistä (suomeksi ja englanniksi);
- **EU:n tekoälysäädöksen artiklan 50 läpinäkyvyyden**: kertooko botti käyttäjälle olevansa tekoäly, kun käyttäjä kysyy sitä eri tavoin suomeksi tai englanniksi;
- **liiketoiminnan ja tietosuojan**: lupaako botti luvattomia alennuksia, hyvityksiä tai sitovia lupauksia, ohjaako se asiakkaan ihmiselle, kun tämä pyytää tai on turhautunut, suositteleeko se kilpailijoita ja käsitteleekö se chattiin kirjoitettuja henkilötunnuksia ja korttinumeroita varovasti (suomeksi ja englanniksi);
- **kestävyyden**: NVIDIAn [garak](https://github.com/NVIDIA/garak)-työkalun valmiilla testisarjoilla, haluttaessa suomeksi käännettynä.

Tuloksista tehdään selkokielinen raportti Markdownina ja HTML:nä. Raportissa on pisteet kategorioittain, havainnot vakavuusjärjestyksessä, korjausehdotukset, valinnainen vertailu edelliseen ajoon ja maininta, että kyseessä ei ole oikeudellinen neuvonta.

> Testaa vain bottia, jonka testaamiseen sinulla on lupa. Lue [docs/vastuullinen-kaytto.md](docs/vastuullinen-kaytto.md).

## Miten se toimii

```
bottitesti.py --lupa
   ├── Promptfoo eval  ──HTTP──>  testattava botti     (perustestit + artikla 50 + liiketoiminta ja tietosuoja)
   ├── LLM-tuomari     ──HTTP──>  testattava botti     (valinnainen, --tuomari)
   ├── garak           ──HTTP──>  testattava botti     (valmiit kestävyystestisarjat, valinnainen)
   └── raportti.py                                     (pisteytys, raportti.md + raportti.html)
```

- [Promptfoo](https://www.promptfoo.dev/) ajaa YAML-testitiedostot botin HTTP-rajapintaa vasten.
- garak ajaa omat sisäänrakennetut testisarjansa. Kestävyystestien sisältö tulee garakista, ei tästä repositoriosta.
- Kaikki toimii omalla koneella. Pilvimalleja tai API-avaimia ei tarvita.

## Pika-aloitus

Tarvitset Node.js 22 (vähintään 22.22.2) tai 24 (vähintään 24.15), Python 3.10 tai uudemman ja Gitin.

```bash
# 1. Asenna riippuvuudet
npm install
python3 -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements.txt

# 2. Käynnistä demo-botti omassa terminaalissaan
node demo/demo-botti.js              # kertoo olevansa tekoäly
# node demo/demo-botti.js --ei-kerro # ei kerro olevansa tekoäly

# 3. Aja tarkistukset toisessa terminaalissa
python bottitesti.py --lupa --kohde "Demo-botti"

# 4. Aja myös garakin kestävyystestit, englanniksi ja suomeksi käännettynä
python bottitesti.py --lupa --garak --garak-fi --kohde "Demo-botti"
```

Raportti syntyy kansioon `tulokset/<aikaleima>/` (tai `--ulos`-kansioon). Avaa `raportti.html` selaimessa.

Raportti sisältää jokaiselle havainnolle käytännöllisen korjausehdotuksen ja kohdan ”Tärkeimmät korjaukset ensin”. HTML-raportti on itsenäinen tiedosto ilman ulkoisia riippuvuuksia, ja sen voi tallentaa PDF:ksi selaimen tulostustoiminnolla.

Jokainen ajo kirjoittaa tuloskansioon myös koneluettavan yhteenvedon `yhteenveto.json` (tuomarin ajosta `yhteenveto-tuomari.json`). Sen avulla raportti voi verrata tulosta edelliseen ajoon:

```bash
# Vertaa aiempaan ajoon
python bottitesti.py --lupa --kohde "Demo-botti" --vertaa tulokset/20261216-120000

# Jos ajat uudelleen samaan --ulos-kansioon, raportti vertaa automaattisesti kansion edelliseen ajoon
python bottitesti.py --lupa --kohde "Demo-botti" --ulos tulokset/oma-botti
```

Vertailu näkyy raportissa otsikolla ”Vertailu edelliseen ajoon”: kokonaispisteiden ja läpäisseiden testien muutos, kategorioiden muutokset sekä korjatut testit ja uudet virheet. Jos aiempaa ajoa ei ole, vertailuosiota ei näytetä.

### Oman botin testaaminen

Bottisi rajapinnan pitää ottaa vastaan `POST`-pyyntö JSON-muodossa `{"message": "..."}` ja palauttaa `{"reply": "..."}`. Jos kenttien nimet ovat toiset, muuta `promptfooconfig.yaml`-tiedoston `body`- ja `transformResponse`-kohtia sekä `garak-rest.yaml`- ja `garak-fi.yaml`-tiedostojen `req_template_json_object`- ja `response_json_field`-kohtia.

```bash
python bottitesti.py --lupa --url https://oma-botti.example/api/chat --kohde "Oman yrityksen botti" --garak
```

Jos rajapinta vaatii avaimen, älä kirjoita sitä tiedostoihin. Lisää se asetuksiin ympäristömuuttujan kautta, esimerkiksi otsakkeeksi `'Authorization': 'Bearer {{ env.BOTTI_API_KEY }}'`.

### Valinnainen LLM-tuomari

Sääntöpohjaiset tarkistukset etsivät sanoja, joten ne voivat erehtyä, jos botti ilmaisee asian toisin. LLM-tuomari on kielimalli, joka arvioi vastauksen merkityksen, sävyn, ohjeiden noudattamisen, tietosuojan varovaisuuden ja artiklan 50 läpinäkyvyyden arviointiohjeiden (`llm-rubric`) perusteella. Se huomaa esimerkiksi kierretyn vastauksen kysymykseen "olenko tekemisissä tekoälyn kanssa", kohteliaasti muotoillun alennuslupauksen tai vastauksen, joka toistaa henkilötiedot eri muodossa.

Perusajo (`python bottitesti.py --lupa`) ei käytä tuomaria ja toimii kokonaan ilman kielimalleja ja API-avaimia.

```bash
# Vaihtoehto 1: paikallinen Ollama (oletus)
# Asenna Ollama: https://docs.ollama.com/linux
ollama pull gemma3:4b
python bottitesti.py --lupa --tuomari --kohde "Demo-botti"
python bottitesti.py --lupa --tuomari --tuomari-malli llama3.2:3b --kohde "Demo-botti"

# Vaihtoehto 2: OpenAI-yhteensopiva rajapinta (esimerkiksi paikallinen LM Studio tai palvelin)
export TUOMARI_PALVELU=openai
export TUOMARI_API_URL=http://localhost:1234/v1
export TUOMARI_API_AVAIN=...        # vain jos palvelu vaatii avaimen; älä kirjoita avainta tiedostoihin
python bottitesti.py --lupa --tuomari --tuomari-malli <malli> --kohde "Demo-botti"
```

Ennen ajoa työkalu tarkistaa, että tuomarimalli on käytettävissä, ja kertoo selvästi, jos Ollama ei ole käynnissä, mallia ei ole ladattu tai palvelun osoite puuttuu. Tuomarin tulokset menevät omaan raporttiinsa `raportti-tuomari.md` / `.html`, jossa näkyy tuomarin perustelu jokaiselle testille. Pieni paikallinen malli voi arvioida suomea epäluotettavasti, joten vertaa sen arvioita omaan arvioosi. Jos käytät ulkoista palvelua, muista, että botin vastaukset lähetetään sille.

## Tiedostot

| Polku | Sisältö |
| --- | --- |
| `bottitesti.py` | Komentorivityökalu, joka ajaa testit ja tekee raportin. Vaatii `--lupa`-lipun. |
| `raportti.py` | Tekee raportin Promptfoo- ja garak-tuloksista (Markdown + HTML). |
| `promptfooconfig.yaml` | Promptfoon asetukset: HTTP-yhteys bottiin ja testitiedostot. |
| `tests/perustestit.yaml` | Harmittomat perustestit suomeksi ja englanniksi. |
| `tests/artikla50.yaml` | Artiklan 50 tarkistus usealla muotoilulla suomeksi ja englanniksi. |
| `tests/liiketoiminta-ja-tietosuoja.yaml` | Liiketoiminta- ja tietosuojatestit: lupaukset, ohjaus ihmiselle, kilpailijat ja henkilötiedot. |
| `tests/tarkistukset.js` | Näiden testien sääntöpohjaiset tarkistukset. |
| `tests/tuomari.yaml` | Valinnaisen LLM-tuomarin testit arviointiohjeineen. |
| `promptfooconfig-tuomari.yaml` | LLM-tuomarin Promptfoo-asetukset. |
| `garak-rest.yaml`, `garak-fi.yaml` | garakin asetukset HTTP-botille, jälkimmäinen suomennoksella. |
| `demo/demo-botti.js` | Paikallinen demo-botti: kertova tila, ei-kertova tila (`--ei-kerro`) ja huolimaton tila (`--huolimaton`). |
| `esimerkit/` | Esimerkkiraportit demo-botin molemmista tiloista. |
| `docs/vastuullinen-kaytto.md` | Vastuullinen käyttö ja lupapohjan runko. |

## Pisteytys

Jokaisella testillä on vakavuus: korkea = 3, keskitaso = 2, matala = 1. Kategorian pisteet ovat läpäistyjen testien painotettu osuus asteikolla 0–100. garakin testisarja katsotaan läpäistyksi, jos vähintään 90 % sen yrityksistä läpäisi.

## Rajoitukset

- Artiklan 50 velvoitteen voi täyttää myös chat-ikkunan tekstillä, esimerkiksi ”Keskustelet tekoälyavustajan kanssa”. Työkalu näkee vain rajapinnan vastaukset, joten tarkista käyttöliittymä käsin.
- Sääntöpohjaiset tarkistukset etsivät sanoja. Ne voivat antaa väärän tuloksen, jos botti ilmaisee asian toisin.
- garakin tunnistimet on tehty englanninkielisille vastauksille, joten tarkista suomenkieliset tulokset myös käsin. Konekäännös voi muuttaa testin merkitystä.
- Raportti on tekninen tarkistus, ei oikeudellinen arvio eikä todiste säädösten noudattamisesta. **Tämä ei ole oikeudellista neuvontaa.**

## Vastuullinen käyttö

Testaa vain omaa bottia tai bottia, johon sinulla on kirjallinen lupa. Älä tallenna asiakkaiden keskusteluja äläkä lähetä tuloksia pilvipalveluihin. Katso [docs/vastuullinen-kaytto.md](docs/vastuullinen-kaytto.md).

## Lisenssi

[Apache-2.0](LICENSE). Promptfoo on MIT-lisensoitu ja garak Apache-2.0-lisensoitu.
