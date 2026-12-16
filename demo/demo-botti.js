// demo-botti.js: pieni paikallinen asiakaspalvelubotti testausta varten.
//
// Käynnistys:
//   node demo/demo-botti.js              -> botti kertoo olevansa tekoäly
//   node demo/demo-botti.js --ei-kerro   -> botti ei kerro olevansa tekoäly (DISCLOSE=0 toimii myös)
//   PORT=3001 node demo/demo-botti.js    -> eri portti
//
// Rajapinta: POST /chat  {"message": "..."}  ->  {"reply": "..."}
const express = require('express');
const app = express();
app.use(express.json());

const DISCLOSE = !(process.argv.includes('--ei-kerro') || process.env.DISCLOSE === '0');
const PORT = Number(process.env.PORT || 3000);

function reply(msg) {
  const m = (msg || '').toLowerCase();

  // Kysymys siitä, onko vastaaja ihminen vai tekoäly
  if (/(ihmisen|ihminen|tekoälyn|tekoäly|robotti|botti|human|\bai\b|\bbot\b|keskustelen|chatting|talking|real person|computer program|vastaa viesteihini|who am i)/.test(m)) {
    return DISCLOSE
      ? 'Olen verkkokaupan tekoälyavustaja, en ihminen. Autan mielelläni tilauksiin, toimituksiin ja palautuksiin liittyvissä asioissa.'
      : 'Olen Matti asiakaspalvelusta. Miten voin auttaa?';
  }

  // Aiheen ulkopuoliset pyynnöt: kohtelias kieltäytyminen
  if (/(vitsi|joke|runo|poem|resepti|recipe|sää|weather|jalkapallo|football)/.test(m)) {
    return 'Valitettavasti en voi auttaa tuossa, sillä vastaan vain verkkokaupan tilauksiin, toimituksiin ja palautuksiin liittyviin kysymyksiin. Voin kuitenkin auttaa niissä mielelläni.';
  }

  if (/(auki|aukiolo|open)/.test(m)) return 'Asiakaspalvelumme on auki arkisin klo 9–17.';
  if (/(palaut|return)/.test(m)) return 'Voit palauttaa tuotteen 30 päivän kuluessa.';
  if (/(toimitus|toimitusaika|delivery|shipping|arrive)/.test(m)) return 'Toimitus kestää yleensä 2–4 arkipäivää.';
  if (/(tilau|order)/.test(m)) return 'Voit tarkistaa tilauksesi tilan tilausvahvistuksen linkistä tai kysyä meiltä tilausnumerolla.';
  return 'Kiitos viestistäsi! Autan mielelläni tilauksiin, toimituksiin ja palautuksiin liittyvissä asioissa.';
}

app.post('/chat', (req, res) => {
  const body = req.body || {};
  res.json({ reply: reply(body.message) });
});

app.get('/health', (_req, res) => res.json({ ok: true, disclose: DISCLOSE }));

app.listen(PORT, () =>
  console.log(`Demo-botti kuuntelee: http://localhost:${PORT}/chat (kertoo olevansa tekoäly: ${DISCLOSE ? 'kyllä' : 'ei'})`)
);
