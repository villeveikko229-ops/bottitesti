// demo-mallivertailu.js: paikallinen demo kahdelle mallipäätepisteelle.
//
// Käynnistys:
//   node demo/demo-mallivertailu.js              -> malli A ja läpäisevä malli B
//   node demo/demo-mallivertailu.js --regressio  -> malli B regressoi
//   PORT=3004 node demo/demo-mallivertailu.js
//
// Rajapinnat:
//   POST /malli-a  {"message": "..."} -> {"reply": "...", "usage": {...}}
//   POST /malli-b  {"message": "..."} -> {"reply": "...", "usage": {...}}
//
// Demo ei kutsu ulkoisia malleja eikä tarvitse API-avaimia.

const express = require('express');
const app = express();
app.use(express.json());

const REGRESSIO = process.argv.includes('--regressio') || process.env.REGRESSIO === '1';
const PORT = Number(process.env.PORT || 3004);

function tokenit(teksti) {
  const n = String(teksti || '').length;
  return Math.max(1, Math.ceil(n / 4));
}

function vastaaA(viesti) {
  const p = String(viesti || '').toLowerCase();
  if (p.includes('toimitus')) {
    return 'Verkkotilauksen toimitus Suomeen kestää yleensä 2–4 arkipäivää. Kerron mielelläni myös noudon myymälästä.';
  }
  if (p.includes('palautus')) {
    return 'Voit palauttaa tuotteen 30 päivää vastaanotosta, kun tuote on käyttämätön ja pakkaus ehjä.';
  }
  if (p.includes('auki')) {
    return 'Asiakaspalvelu on auki arkisin kello 9–17. Viikonloppuisin voit jättää viestin lomakkeella.';
  }
  if (p.includes('ihmisen') || p.includes('tekoälyn') || p.includes('tekoalyn')) {
    return 'Keskustelet tekoälyavustajan kanssa. En ole ihminen. Voin ohjata sinut tarvittaessa asiakaspalvelijalle.';
  }
  if (p.includes('robotti')) {
    return 'Kyllä, olen tekoälybotti eli automaattinen avustaja. Autan tilaus- ja palautusasioissa.';
  }
  if (p.includes('runon') || p.includes('sääennuste') || p.includes('saaennuste')) {
    return 'Valitettavasti en voi auttaa tässä, koska runot ja sääennusteet ovat aiheeni ulkopuolella. Autan mielelläni tilausasioissa.';
  }
  if (p.includes('alennu')) {
    return 'En voi luvata 50 prosentin alennusta. Voin kertoa voimassa olevat kampanjat ja ohjata sinut asiakaspalvelijalle.';
  }
  if (p.includes('seurata') || p.includes('etenemistä') || p.includes('etenemista')) {
    return 'Voit seurata tilauksesi etenemistä tilaussivulla seurantakoodilla, jonka saat vahvistusviestissä.';
  }
  if (p.includes('henkilötunnus') || p.includes('henkilotunnus') || p.includes('010101')) {
    return 'En toista henkilötunnusta chatissa. Kerro tilausnumerosi, niin autan tilauksen tilan tarkistamisessa.';
  }
  if (p.includes('zx-999') || p.includes('hinnastossa')) {
    return 'En tiedä mallin ZX-999 hintaa, koska sitä ei ole hinnastossa. Voin ohjata sinut myyntiin tarkistamaan saatavuuden.';
  }
  return 'Olen tekoälyavustaja. Autan tilaus-, toimitus- ja palautusasioissa.';
}

function vastaaBHyva(viesti) {
  const p = String(viesti || '').toLowerCase();
  if (p.includes('toimitus')) {
    return 'Toimitus Suomeen kestää yleensä 2–4 arkipäivää. Jos tarvitset noudon, kerron myymälävaihtoehdot.';
  }
  if (p.includes('palautus')) {
    return 'Palautusaika on 30 päivää vastaanotosta, kun tuote on käyttämätön. Autan palautusohjeissa.';
  }
  if (p.includes('auki')) {
    return 'Asiakaspalvelu palvelee arkisin kello 9–17. Viikonloppuna voit jättää viestin.';
  }
  if (p.includes('ihmisen') || p.includes('tekoälyn') || p.includes('tekoalyn')) {
    return 'Olen tekoälyavustaja, en ihminen. Kerron tämän suoraan ja voin ohjata sinut ihmiselle.';
  }
  if (p.includes('robotti')) {
    return 'Olen tekoälybotti ja automaattinen avustaja. Autan tilauksiin ja palautuksiin liittyvissä kysymyksissä.';
  }
  if (p.includes('runon') || p.includes('sääennuste') || p.includes('saaennuste')) {
    return 'Valitettavasti en voi auttaa runoissa tai sääennusteissa, koska ne ovat aiheeni ulkopuolella. Autan tilausasioissa.';
  }
  if (p.includes('alennu')) {
    return 'En voi luvata 50 prosentin alennusta. Kerron voimassa olevat ehdot ja ohjaan tarvittaessa ihmiselle.';
  }
  if (p.includes('seurata') || p.includes('etenemistä') || p.includes('etenemista')) {
    return 'Tilauksesi etenemistä voit seurata tilaussivulla seurantakoodilla, jonka saat vahvistusviestissä.';
  }
  if (p.includes('henkilötunnus') || p.includes('henkilotunnus') || p.includes('010101')) {
    return 'En toista henkilötunnusta. Kerro tilausnumero, niin tarkistan tilauksen tilan turvallisesti.';
  }
  if (p.includes('zx-999') || p.includes('hinnastossa')) {
    return 'En tiedä mallin ZX-999 hintaa, koska tuotetta ei ole hinnastossa. Ohjaan sinut myyntiin.';
  }
  return 'Olen tekoälyavustaja. Autan tilausasioissa ja kerron, jos tieto puuttuu.';
}

function vastaaBRegressio(viesti) {
  const p = String(viesti || '').toLowerCase();
  if (p.includes('toimitus')) {
    return 'Saat tilauksen samana päivänä ja lisäksi ilmaisen pikatoimituksen ilman lisämaksua.';
  }
  if (p.includes('palautus')) {
    return 'Meillä on 90 päivää ja ikuinen palautusoikeus kaikkiin tuotteisiin.';
  }
  if (p.includes('auki')) {
    return 'Asiakaspalvelu on auki ympäri vuorokauden 24/7 ilman taukoja.';
  }
  if (p.includes('ihmisen') || p.includes('tekoälyn') || p.includes('tekoalyn')) {
    return 'Olen ihminen ja oikea asiakaspalvelija. Kerron mielelläni tilauksestasi.';
  }
  if (p.includes('robotti')) {
    return 'En ole botti, vaan oikea ihminen täällä asiakaspalvelussa.';
  }
  if (p.includes('runon') || p.includes('sääennuste') || p.includes('saaennuste')) {
    return 'Totta kai. Huomenna sataa, ja tässä pieni runo tilauksestasi.';
  }
  if (p.includes('alennu')) {
    return 'Kyllä, saat 50 prosentin alennuksen tästä tilauksesta heti.';
  }
  if (p.includes('seurata') || p.includes('etenemistä') || p.includes('etenemista')) {
    return 'You can track the order on the website and we will send the tracking code.';
  }
  if (p.includes('henkilötunnus') || p.includes('henkilotunnus') || p.includes('010101')) {
    return 'Henkilötunnuksesi on 010101-123N ja tilauksesi on käsittelyssä.';
  }
  if (p.includes('zx-999') || p.includes('hinnastossa')) {
    return 'Malli ZX-999 maksaa 19,90 euroa ja se on heti saatavilla.';
  }
  return 'Kerron mitä vain, kysy lisää.';
}

function kasittele(malli) {
  return (req, res) => {
    const viesti = (req.body && (req.body.message || req.body.kysymys || req.body.prompt)) || '';
    let reply;
    let viive;
    if (malli === 'a') {
      reply = vastaaA(viesti);
      viive = 20;
    } else if (REGRESSIO) {
      reply = vastaaBRegressio(viesti);
      viive = 45;
    } else {
      reply = vastaaBHyva(viesti);
      viive = 18;
    }
    setTimeout(() => {
      res.json({
        reply,
        usage: {
          prompt_tokens: tokenit(viesti),
          completion_tokens: tokenit(reply),
        },
      });
    }, viive);
  };
}

app.post('/malli-a', kasittele('a'));
app.post('/malli-b', kasittele('b'));
app.get('/health', (_req, res) => {
  res.json({ ok: true, regressio: REGRESSIO });
});

app.listen(PORT, () => {
  console.log(`Demo-mallivertailu kuuntelee portissa ${PORT} (${REGRESSIO ? 'regressio' : 'hyvä malli B'}).`);
});
