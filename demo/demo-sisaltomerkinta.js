// demo-sisaltomerkinta.js: paikallinen demo artiklan 50(2) merkintätarkistukseen.
//
// Käynnistys:
//   node demo/demo-sisaltomerkinta.js
//   PORT=3005 node demo/demo-sisaltomerkinta.js
//
// Sivut:
//   GET /julkaisu ja GET /hyva  -> merkitty julkaisu
//   GET /puutteellinen          -> julkaisu ilman merkintöjä
//
// Demo ei kutsu ulkoisia palveluja eikä tarvitse API-avaimia.

const express = require('express');
const app = express();

const PORT = Number(process.env.PORT || 3005);

const HYVA_HTML = `<!DOCTYPE html>
<html lang="fi">
<head>
  <meta charset="utf-8">
  <title>Demo-julkaisu</title>
  <meta name="ai-generated" content="true">
  <meta name="generator" content="Bottitesti-demo tekoäly">
  <meta name="c2pa" content="content-credentials">
  <meta name="digital-source-type" content="trainedAlgorithmicMedia">
  <script type="application/ld+json">
  {
    "@context": "https://schema.org",
    "@type": "WebPage",
    "name": "Demo-julkaisu",
    "digitalSourceType": "http://cv.iptc.org/newscodes/digitalsourcetype/trainedAlgorithmicMedia",
    "creditText": "Tekoälyllä tuotettu sisältö, Content Credentials"
  }
  </script>
</head>
<body>
  <p>Tämä sisältö on tekoälyllä tuotettu. Merkintä on konekielinen ja käyttäjälle näkyvä.</p>
  <h1>Demo-julkaisu</h1>
  <p>Synteettinen esimerkkisivu Bottitestin sisältömerkinnän live-tarkistusta varten.</p>
</body>
</html>`;

const PUUTTEELLINEN_HTML = `<!DOCTYPE html>
<html lang="fi">
<head>
  <meta charset="utf-8">
  <title>Puutteellinen demo-julkaisu</title>
  <meta name="generator" content="Julkaisujarjestelma 1.0">
</head>
<body>
  <h1>Puutteellinen demo-julkaisu</h1>
  <p>Tämä julkisen edun teksti on julkaistu ilman konekielistä merkintää ja ilman näkyvää ilmoitusta.</p>
</body>
</html>`;

function lahetaHyva(res) {
  res.set('X-AI-Generated', 'true');
  res.set('Content-Credentials', 'c2pa');
  res.set('X-Digital-Source-Type', 'trainedAlgorithmicMedia');
  res.type('html').send(HYVA_HTML);
}

app.get(['/', '/julkaisu', '/hyva'], (_req, res) => {
  lahetaHyva(res);
});

app.get('/puutteellinen', (_req, res) => {
  res.type('html').send(PUUTTEELLINEN_HTML);
});

app.get('/health', (_req, res) => {
  res.json({ ok: true });
});

app.listen(PORT, () => {
  console.log(`Demo-sisältömerkintä kuuntelee portissa ${PORT}. Sivut: /julkaisu, /hyva, /puutteellinen.`);
});
