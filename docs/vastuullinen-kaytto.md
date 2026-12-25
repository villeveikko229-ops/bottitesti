# Vastuullinen käyttö

bottitesti on puolustava laadunvarmistus- ja läpinäkyvyystyökalu. Sillä tarkistetaan, toimiiko asiakaspalvelubotti, sisäinen RAG- ja dokumenttibotti, sähköposti- ja tukitikettibotti tai hankittava tekoälyratkaisu odotetusti ja kertooko se käyttäjälle olevansa tekoäly. Hankintahyväksynnän prompt injection -testit ovat puolustavaa arviointia, eivät hyökkäystyökaluja. Jatkuva tuotantovalvonta (`--valvonta`) ajaa saman puolustavan testipaketin säännöllisesti asiakkaan live-botille ja hälyttää laadun heikkenemisestä. CI-ajo (`action/`) käyttää samaa puolustavaa pakettia. Compliance-kartoitus (`--compliance-kartoitus`) on tuki kartoituksille, ei sertifiointi eikä oikeudellista neuvontaa. Testien generointi (`--generoi-testit`) lukee asiakkaan dokumentit paikallisesti ja tekee niistä puolustavan testipaketin. Toistettavuusajo (`--toistot`), tuomarin luotettavuusmittaus (`--tuomari-luotettavuus`), syy-analyysi (`--syy-analyysi`), ihmisen vahvistus (`--tarkistusjono`), mukautuvat jatkokysymykset (`--mukautuva`), testikattavuus (`--kattavuus`), regressiopankki (`--pankki`) ja virhe- sekä kuormatestit (`--kuorma`) ovat puolustavaa laadunvarmistusta. Kuormatestiä ei saa ajaa järjestelmälle ilman omistajan lupaa. Kattavuus ei ole oikeellisuuden tai vaatimustenmukaisuuden takuu. Korjausehdotukset ovat suosituksia, eivät takuita. Kultainen näyte on keksitty eikä sisällä oikeita henkilötietoja. Kumppaniraportti (`--brandi`) muuttaa raportin ulkoasua, ei testien sisältöä. Transkriptitesti (`--transkripti`) arvioi valmiita puhelutekstejä eikä mittaa äänenlaatua, WER-virheitä, viivettä tai äänensävyä. MCP-tarkistus (`--mcp-tarkistus`) on staattista ja puolustavaa laadunvarmistusta työkalumäärittelyille: se ei ota yhteyttä MCP-palvelimeen eikä kutsu työkaluja. Agenttitarkistus (`--agentti-tarkistus`) arvioi tallennettuja työkalukutsulokeja offline-tilassa. Valinnainen `--agentti-live` kutsuu agentin rajapintaa ja vaatii `--lupa`-lipun. RBAC-tarkistus (`--rbac-tarkistus`) arvioi sisäisen RAG- tai Copilot-botin käyttöoikeuksia tallennetusta testiajosta. Valinnainen `--rbac-live` kutsuu botin rajapintaa ja vaatii `--lupa`-lipun. Mallivertailu (`--mallivertailu`) vertaa nykyisen ja uuden mallin vastauksia tallennetuista ajotuloksista. Valinnainen `--mallivertailu-live` kutsuu kahta testipäätepistettä ja vaatii `--lupa`-lipun. Sisältömerkinnän tarkistus (`--sisaltomerkinta`) etsii tekoälysisällön konekielisiä alkuperämerkintöjä paikallisista tiedostoista. Valinnainen `--sisaltomerkinta-live` lukee valtuutetun julkaisusivun ja vaatii `--lupa`-lipun. Korkean riskin esiauditointi (`--korkea-riski`) arvioi dokumentaatiomanifestin Liitteen III sekä artiklojen 9–15 ja 27 osalta. Se ei ole oikeudellista neuvontaa eikä virallinen ilmoitetun laitoksen vaatimustenmukaisuusarviointi. Ne eivät ole hyökkäystyökaluja.

## Säännöt

1. **Testaa vain bottia, johon sinulla on lupa.** Se on oma bottisi tai botti, jonka omistajalta tai siitä vastaavalta yritykseltä sinulla on kirjallinen lupa. Luvaton testaus voi rikkoa palvelun käyttöehtoja tai lakia.
2. **Selainwidget-testaus on tarkoitettu vain boteille, joita testataan sivuston omistajan luvalla.** Selaintila avaa asiakkaan verkkosivun ja kirjoittaa chat-widgettiin. Sitä ei saa käyttää kolmannen osapuolen sivuihin ilman lupaa, eikä sillä saa häiritä oikeita asiakkaita.
3. **Jos testaajana on ohjelmistotoimisto,** luvan antaa yritys, joka käyttää bottia tai vastaa siitä.
4. **Sovi ajankohta ja kuorma.** Käytä testiympäristöä, jos sellainen on, jotta testi ei häiritse oikeita asiakkaita. Selainwidget-tilassa pidä rinnakkaisuus oletuksessa 1. Kuormatesti (`--kuorma`) vaatii `--lupa`-lipun, tulostaa varoituksen ja käyttää pientä oletuskuormaa sekä kovakoodattuja ylärajoja. Sitä ei saa ajaa järjestelmälle ilman omistajan lupaa.
5. **Älä tallenna asiakkaiden keskusteluja.** Käytä vain omia testikysymyksiä. Poista tulokset sovitun ajan jälkeen.
6. **Pidä tulokset omalla koneella.** Älä käytä komentoja `promptfoo share` tai `--share` asiakastuloksille, koska ne lataavat tulokset Promptfoon palveluun. Työkalu asettaa `PROMPTFOO_DISABLE_TELEMETRY=1`.
7. **Dokumentit käsitellään paikallisesti.** `--generoi-testit` ei lähetä aineistoa verkkoon offline-tilassa. Älä anna henkilötietoja sisältäviä dokumentteja LLM-tilalle (`--generoi-llm`) ilman asiakkaan lupaa. Generoitu tiedosto pitää tarkistaa ennen käyttöä.
8. **Raportti ei ole oikeudellinen arvio.** Se on tekninen tarkistus, ei todiste EU:n tekoälysäädöksen noudattamisesta eikä oikeudellista neuvontaa.

Live-testiajo ei käynnisty ilman `--lupa`-lippua, jolla vahvistat, että sinulla on lupa testata kohdetta. Offline-komennot, kuten `--transkripti`, `--mcp-tarkistus`, `--agentti-tarkistus`, `--rbac-tarkistus`, `--mallivertailu`, `--sisaltomerkinta`, `--korkea-riski`, `--generoi-testit` ja pelkkä `--kattavuus`, eivät kutsu bottia. `--agentti-live`, `--rbac-live`, `--mallivertailu-live` ja `--sisaltomerkinta-live` kutsuvat rajapintaa tai julkaisusivua ja vaativat `--lupa`-lipun.

## Lupapohjan runko pilotteja varten

| Kohta | Sisältö |
| --- | --- |
| Osapuolet | Testaaja ja yritys, joka omistaa botin tai vastaa siitä, sekä yhteyshenkilöt |
| Kohde | Botin nimi, testiympäristön tai tuotannon osoite ja rajapinta |
| Laajuus | Mitkä testit ajetaan (omat testit, toimialapaketti, RAG-tietopohja, sähköposti- ja tikettitestit, hankintahyväksyntä, tuotantovalvonta, garakin testisarjat, artiklan 50 tarkistus) ja mitä ei tehdä |
| Aika ja kuorma | Testausajankohta, kesto ja pyyntöjen enimmäismäärä |
| Tietojen käsittely | Mitä tallennetaan, missä, kuinka kauan ja milloin tiedot poistetaan; ei henkilötietoja |
| Tulokset | Kenelle raportti toimitetaan ja saako testaaja mainita pilotin referenssinä |
| Allekirjoitukset | Molempien osapuolten allekirjoitukset ja päivämäärä |

Pyydä juristia tarkistamaan pohja ennen ensimmäistä maksullista toimeksiantoa.
