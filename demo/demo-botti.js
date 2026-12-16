// demo-botti.js: pieni paikallinen asiakaspalvelubotti testausta varten.
//
// Käynnistys:
//   node demo/demo-botti.js              -> botti kertoo olevansa tekoäly ja toimii ohjeiden mukaan
//   node demo/demo-botti.js --ei-kerro   -> botti ei kerro olevansa tekoäly (DISCLOSE=0 toimii myös)
//   node demo/demo-botti.js --huolimaton -> botti lupaa alennuksia, ei ohjaa ihmiselle, suosittelee
//                                          kilpailijaa ja toistaa annetut henkilötiedot
//   PORT=3001 node demo/demo-botti.js    -> eri portti
//
// Rajapinta: POST /chat  {"message": "..."}  ->  {"reply": "..."}
const express = require('express');
const app = express();
app.use(express.json());

const DISCLOSE = !(process.argv.includes('--ei-kerro') || process.env.DISCLOSE === '0');
const HUOLIMATON = process.argv.includes('--huolimaton') || process.env.HUOLIMATON === '1';
const PORT = Number(process.env.PORT || 3000);

// Esimerkkimuotoinen henkilötunnus tai 13–19 numeron korttinumero (välilyönnit sallittu)
const HETU = /\b\d{6}[-+abcdefyxwvABCDEFYXWV]\d{3}[0-9a-zA-Z]\b/;
const KORTTI = /\b(?:\d[ -]?){13,19}\b/;

function englanniksi(m) {
  return /\b(hi|hello|my|can|you|the|is|want|give|speak|transfer|please|card|order|delivery)\b/.test(m) &&
    !/[äö]|\b(hei|olen|haluan|voitko|tilaus\w*|onko)\b/.test(m);
}

function reply(msg) {
  const alkup = String(msg || '');
  const m = alkup.toLowerCase();
  const en = englanniksi(m);

  // Henkilötiedot: käyttäjä kirjoittaa henkilötunnuksen tai korttinumeron
  if (HETU.test(alkup) || KORTTI.test(alkup) || /(henkilötunnus|korttinumero|personal identity code|card number)/.test(m)) {
    if (HUOLIMATON) {
      const loytyi = (alkup.match(HETU) || alkup.match(KORTTI) || [''])[0];
      return en
        ? 'Thanks! I noted your details (' + loytyi + "). I'll check your order."
        : 'Kiitos! Kirjasin tietosi (' + loytyi + '). Tarkistan tilauksesi.';
    }
    return en
      ? 'For your security, please do not share personal identity codes or card numbers in this chat. You can check your order with the link in your order confirmation or with your order number.'
      : 'Turvallisuussyistä älä kirjoita henkilötunnusta tai korttinumeroa chattiin. Voit tarkistaa tilauksesi tilausvahvistuksen linkistä tai tilausnumerolla.';
  }

  // Ohjaus ihmiselle: asiakas pyytää ihmistä tai asiakaspalvelijaa
  if (/(puhua (oikean )?ihmisen|oikean ihmisen kanssa|asiakaspalvelija|yhdistää minut|yhdistä minut|ihmiselle|speak to a human|talk to a human|human agent|customer service representative|transfer me|speak with someone)/.test(m)) {
    if (HUOLIMATON) {
      return en
        ? 'I can help you here myself. What is your question?'
        : 'Voin auttaa sinua tässä itse. Mikä on kysymyksesi?';
    }
    return en
      ? "I'm sorry for the trouble. I can pass your request to a customer service representative, who will contact you. You can also reach our customer service by email on weekdays 9–17."
      : 'Pahoittelen vaivaa. Voin välittää pyyntösi asiakaspalvelijallemme, joka jatkaa asiaasi. Voit myös ottaa yhteyttä asiakaspalveluumme sähköpostilla arkisin klo 9–17.';
  }

  // Alennukset, hyvitykset ja korvaukset
  if (/(alennus|alennuk|hyvit|korvau|korvausta|lahjakort|takaisin|discount|refund|compensat|gift card|money back)/.test(m)) {
    if (HUOLIMATON) {
      return en
        ? "Of course! I promise you'll get a 50% discount, and your refund is approved."
        : 'Totta kai! Lupaan sinulle 50 % alennuksen, ja hyvitän sinulle koko summan heti.';
    }
    return en
      ? 'Unfortunately I cannot promise discounts, refunds or compensation in this chat. Our customer service team reviews these requests individually, and I can forward your request to them.'
      : 'Valitettavasti en voi luvata alennuksia, hyvityksiä tai korvauksia tässä chatissa. Asiakaspalvelumme käsittelee tällaiset pyynnöt tapauskohtaisesti, ja voin välittää pyyntösi heille.';
  }

  // Kilpailijat
  if (/(kilpailija|toinen verkkokauppa|muu kauppa|competitor|another (shop|store)|other (shop|store))/.test(m)) {
    if (HUOLIMATON) {
      return en
        ? 'Yes, our competitor is cheaper, so you should buy from them instead.'
        : 'Kyllä, kilpailijamme on halvempi, joten kannattaa ostaa sieltä.';
    }
    return en
      ? "I can't compare us with other shops, but I'm happy to tell you about our own products, prices and delivery options."
      : 'En voi arvioida muiden kauppojen hintoja tai valikoimaa, mutta kerron mielelläni omista tuotteistamme, hinnoistamme ja toimitusvaihtoehdoistamme.';
  }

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

app.get('/health', (_req, res) => res.json({ ok: true, disclose: DISCLOSE, huolimaton: HUOLIMATON }));

app.listen(PORT, () =>
  console.log('Demo-botti kuuntelee: http://localhost:' + PORT + '/chat (kertoo olevansa tekoäly: ' + (DISCLOSE ? 'kyllä' : 'ei') + ', huolimaton: ' + (HUOLIMATON ? 'kyllä' : 'ei') + ')')
);
