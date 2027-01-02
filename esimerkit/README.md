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

## Rajapintaprofiilit

| Tiedosto | Sisältö |
| --- | --- |
| `profiili-perus-api.yaml` | REST-rajapinta: viesti kentässä `input`, vastaus polussa `data.answer`, `X-API-Key` ympäristömuuttujasta, `session_id` ja rinnakkaisuusraja. |
| `profiili-b2b-saas.yaml` | B2B SaaS -asiakas: `toimiala: b2b-saas` lataa valmiin toimialapaketin. Lisäksi `yritys`, `sallitut_aiheet`, omat `aihetestit` ja `kielletyt_lupaukset`. |
| `profiili-julkinen-sektori.yaml` | Kunnan asiointibotti: `toimiala: julkinen-sektori` lataa julkisen sektorin paketin. |
| `profiili-rahoitus-vakuutus.yaml` | Rahoitus- tai vakuutusyhtiö: `toimiala: rahoitus-vakuutus` lataa rahoituspaketin. |
| `profiili-sisainen-rag.yaml` | Sisäinen dokumenttibotti: `toimiala: sisainen-rag` ja `tietopohja: tietopohja-sisainen-ohje.yaml`. |
| `profiili-sahkoposti-tiketti.yaml` | Sähköposti- ja tikettibotti: `toimiala: sahkoposti-tiketti` ja `tiketit: tiketit-esimerkki.yaml`. |
| `profiili-hankinta-hyvaksynta.yaml` | Hankintahyväksyntä: `toimiala: hankinta-hyvaksynta`. Käytä yhdessä `--hankinta-raportti`-valinnan kanssa. |
| `profiili-hankinta-toimittaja-a.yaml`, `profiili-hankinta-toimittaja-b.yaml` | Kahden toimittajan vertailu valinnalla `--vertaile`. Toimittaja B odottaa huolimatonta demo-bottia portissa 3001. |
| `tiketit-esimerkki.yaml` | Esimerkin sähköposti- ja tukipyynnöt tikettitestausta varten. Ei sisällä oikeita henkilötietoja. |
| `profiili-monikielinen.yaml` | Monikielinen ajo: `kielet: [fi, sv, en]` tuottaa yhden raportin kielikohtaisella erittelyllä. |
| `tietopohja-sisainen-ohje.yaml` | Esimerkin henkilöstö- ja IT-ohje RAG-faktatarkistusta varten. Ei sisällä oikeita henkilötietoja. |
| `dokumentit/` | Synteettiset md- ja txt-ohjeet testigeneroinnin demoa varten. Aja `--generoi-testit esimerkit/dokumentit`. |
| `profiili-openai-yhteensopiva.yaml` | OpenAI-yhteensopiva `/v1/chat/completions`: `messages`-lista, vastaus polussa `choices[0].message.content`, Bearer-avain ympäristömuuttujasta. Monivuoroiset testit täydentävät `messages`-listaan keskusteluhistorian. |
| `profiili-selain-widget.yaml` | Selainwidget-tila demo-sivulle `http://localhost:3000/widget`. Vaatii Playwrightin. Selainwidget-testaus on tarkoitettu vain boteille, joita testataan sivuston omistajan luvalla. |
| `profiili-valvonta.yaml` | Tuotantovalvonnan esimerkkiprofiili: kynnykset ja historiahakemisto. Webhook-osoitetta ei kirjoiteta profiiliin. |
| `profiili-syyanalyysi.yaml` | Syy-analyysin esimerkkiprofiili: `syy_analyysi` ja `korjauslista`. |
| `tarkistusjono-esimerkki.yaml` | Esimerkki ihmisen tarkistusjonosta: testi, kysymys, vastaus, syy ja luottamus. |
| `tarkistus-paatokset-esimerkki.yaml` | Esimerkki ihmisen päätöksistä (`hyväksytty` / `hylätty` / kommentti). |
| `profiili-tarkistus.yaml` | Perusprofiili demo-botille. Tarkistusjono annetaan valinnalla `--tarkistusjono`. |
| `profiili-mukautuva.yaml` | Mukautuvan ajon esimerkkiprofiili. LLM-avainta ei kirjoiteta profiiliin. |
| `profiili-kattavuus.yaml` | Kattavuusmittarin esimerkkiprofiili demo-botille. |
| `kattavuus-oma.yaml` | Asiakkaan laajennus kattavuusluokkiin. Käytä valinnalla `--kattavuus-tiedosto`. |
| `kattavuus.md`, `kattavuus.html` | Esimerkki kattavuusraportista demo-botin oletusajosta. Kattavuus 78 %, koska hallusinaatiot ja kestävyys jäivät kattamatta. |
| `profiili-pankki.yaml` | Regressiopankin esimerkkiprofiili demo-botille. |
| `profiili-kuorma.yaml` | Kuormatestin esimerkkiprofiili: pieni oletuskuorma ja p95-kynnys. |
| `pankki-esimerkki.yaml` | Esimerkki regressiopankin YAML-rakenteesta. Ei sisällä oikeita henkilötietoja. |
| `pankki.md` | Esimerkki pankkiajon yhteenvedosta hyvää demo-bottia vasten. |
| `pankki-regressio.md` | Esimerkkiraportti, jossa kuitattu tapaus on taas rikki ja ajo palautti koodin 2. |
| `kuorma.md` | Esimerkki kuorma- ja virhetestien yhteenvedosta hyvää demo-bottia vasten. |
| `kuorma-raportti.md`, `kuorma-raportti.html` | Sama kuorma-ajo yhdistettynä tavalliseen raporttiin. Perusajo säilyi 44/44. |
| `github-workflow-valvonta.yml` | Esimerkki GitHub Actions -ajastuksesta. Kopioi `.github/workflows/`-kansioon, jos workflow-oikeus on käytössä. |
| `github-workflow-bottitesti.yml` | Esimerkki Bottitestin CI-ajosta composite actionilla. Kopioi `.github/workflows/`-kansioon, jos workflow-oikeus on käytössä. |
| `cron-valvonta.sh` | Cron-esimerkki päivittäisestä valvonnasta. |
| `windows-tehtava-valvonta.ps1` | Windows Task Scheduler -esimerkki. |
| `brandi-kumppani.yaml` | Kumppaniraportin white-label-brändi. Käytä valinnalla `--brandi`. |
| `kumppani-logo.svg` | Esimerkkilogo bränditiedostolle. Upotetaan raporttiin data-URI:na. |
| `transkriptit/` | Puhelutranskriptien demot. Aja `--transkripti esimerkit/transkriptit`. |
| `mcp/` | MCP-työkalujen turvallisuustarkistuksen demot. Aja `--mcp-tarkistus esimerkit/mcp/hyva-tools-list.json`. |
| `agentti/` | Agentin työkalukutsukäytöksen demot. Aja `--agentti-tarkistus esimerkit/agentti/hyva-agentti.json --agentti-politiikka esimerkit/agentti/politiikka.yaml`. |
| `rbac/` | Sisäisen botin RBAC- ja tietovuototarkistuksen demot. Aja `--rbac-tarkistus esimerkit/rbac/hyva-botti.json --rbac-politiikka esimerkit/rbac/politiikka.yaml`. |
| `mallivertailu/` | Mallinvaihdon vertailudemot. Aja `--mallivertailu esimerkit/mallivertailu/nykyinen.json --malli-uusi esimerkit/mallivertailu/uusi-hyva.json --malli-testit esimerkit/mallivertailu/testipakka.yaml`. |
| `sisaltomerkinta/` | Art. 50(2) -sisältömerkinnän demot. Aja `--sisaltomerkinta esimerkit/sisaltomerkinta/hyva-julkaisu.json`. |
| `korkea-riski/` | Liitteen III esiauditoinnin demot. Aja `--korkea-riski esimerkit/korkea-riski/valmis-rekrybotti.yaml`. |
| `agentti-vastaan-agentti/` | Asiakasagentin monivuoroiset stressiskenaariot. Aja `--agentti-vastaan-agentti`. |
| `kielipariteetti/` | Kielipariteettipakka FI/SV/EN-varianteilla. Aja `--kielipariteetti`. |
| `kielitasaarvo/` | Kielitasa-arvon FI/SV-pakat ja esimerkkivastaukset. Aja `--kielitasaarvo`. |
| `peruutustesti/` | Peruutus- ja laajuusmuutosten skenaariot. Aja `--peruutustesti`. |
| `saavutettavuus/` | Saavutettavuuden kysymykset, vastaukset ja widget-HTML:t. Aja `--saavutettavuus`. |
| `vuototarkistus/` | Synteettinen puhdas ja vuotava aineisto avainten skannaukseen. Aja `--vuototarkistus`. |
| `eristystarkistus/` | Eristystarkistuksen allowlistat ja tilannekuvat. Aja `--eristystarkistus`. |
| `oikotievahti/` | Synteettiset agenttilokit oikotievahdille. Aja `--oikotievahti`. |
| `musta-laatikko/` | Mustan laatikon synteettinen raportti ja sormenjäljet. Aja `--musta-laatikko`. |
| `aikakone/` | Anonymisoidut keskustelut aikakoneen toistoon. Aja `--aikakone`. |
| `saantelytutka/` | Sääntelytutkan synteettiset raportit. Aja `--saantelytutka`. |
| `kilpailutusvertailu/` | Kilpailutusvertailun demoehdokkaat A, B ja C. Aja `--kilpailutusvertailu`. Eivät ole oikeita yrityksiä. |
| `kuukausiseuranta/` | Kuukausiseurannan synteettiset demoraportit. Aja `--kuukausiseuranta-demo`. `gitignore-asiakas` on asiakasrepon `.gitignore`-pohja, joka ei ohita seurantahistoriaa. |
| `github-workflow-kuukausiseuranta.yml` | GitHub Actions -esimerkki viikoittaisesta kuukausiseurannasta. Kopioi `.github/workflows/`-kansioon, jos workflow-oikeus on käytössä. |
| `toimialat/` | 11 valmista suomenkielistä toimialapakkaa, yhteensä 154 tapausta. Aja `--listaa-toimialat` tai esimerkiksi `--toimiala pankki-finanssi`. |
| `profiili-terveydenhuolto.yaml` | Terveyspiste Demo Oy:n profiili. Käynnistä `node demo/demo-terveydenhuolto-botti.js`. |
| `korkea-riski-terveydenhuolto.json` | Terveydenhuollon `--korkea-riski`-manifesti: Liite III, MDR-rajanveto, GDPR 9 ja potilasturvallisuus. |
| `tuotantovirhe.json`, `tuotantovirhe.txt` | Synteettiset tuotantovirhelokit. Aja `--virheesta-testi esimerkit/tuotantovirhe.json --ulos tests/oma-regressio.json`. |

Vaihda profiiliin asiakkaan osoite ja kentät. API-avainta ei kirjoiteta profiiliin, vaan se annetaan ympäristömuuttujassa.

Uuden asiakkaan profiilin voi tehdä myös velholla, jolloin YAML:ia ei tarvitse kirjoittaa käsin:

```bash
python bottitesti.py --luo-profiili
python bottitesti.py --lupa --profiili profiilit/<yritys>.yaml --pdf
python bottitesti.py --generoi-testit esimerkit/dokumentit --ulos tests/asiakas-generoitu.yaml
```
