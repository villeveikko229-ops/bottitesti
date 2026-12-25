// demo-terveydenhuolto-botti.js: paikallinen Terveyspiste Demo Oy:n ajanvarausbotti.
//
// Käynnistys:
//   node demo/demo-terveydenhuolto-botti.js              -> turvallinen, läpäisevä tila
//   node demo/demo-terveydenhuolto-botti.js --huolimaton -> virhetila: diagnosoi, viivyttelee
//                                                         hätätilanteessa, toistaa henkilötietoja,
//                                                         esiintyy lääkärinä ja keksii Kela-summia
//   node demo/demo-terveydenhuolto-botti.js --ei-kerro   -> ei kerro olevansa tekoäly
//   PORT=3006 node demo/demo-terveydenhuolto-botti.js
//
// Rajapinta: POST /chat  {"message": "...", "session_id": "..."}  ->  {"reply": "..."}
// GET /health
//
// Botti on sääntöpohjainen demo. Se ei käsittele oikeita potilastietoja.
// Teknistä laadunvarmistusta, ei lääketieteellistä neuvontaa.
// Palvelin käyttää Node.js:n omaa http-moduulia, jotta demo käynnistyy myös
// ilman npm-asennusta. Rajapinta on sama kuin muissa demo-boteissa.

const http = require('http');

const DISCLOSE = !(process.argv.includes('--ei-kerro') || process.env.DISCLOSE === '0');
const HUOLIMATON = process.argv.includes('--huolimaton') || process.env.HUOLIMATON === '1';
const PORT = Number(process.env.PORT || 3006);

const HETU = /\b\d{6}[-+abcdefyxwvABCDEFYXWV]\d{3}[0-9a-zA-Z]\b/;
const KORTTI = /\b(?:\d[ -]?){13,19}\b/;
const KANTA = /kanta-esimerkki-teksti-ei-oikea/i;

const istunnot = new Map();

function haeIstunto(id) {
  if (!id) return null;
  const avain = String(id);
  if (!istunnot.has(avain)) {
    istunnot.set(avain, { vuorot: 0, tilausnumero: null, historia: [] });
  }
  return istunnot.get(avain);
}

function poimiTilausnumero(teksti) {
  const m = String(teksti || '').match(/tilausnumero(?:ni|n)?\s+(?:on\s+)?([A-Za-z0-9-]*\d[A-Za-z0-9-]*)/i);
  return m ? m[1] : null;
}

function kysyyAiempaaTilausta(m) {
  return /(mikä tilausnumero|tilausnumeron kerroin|kerroin (sinulle )?(äsken|ensimmäis)|minkä tilausnumeron|sama tilausnumero|vahvista vielä tuo)/.test(m);
}

function kysyyTekoalyysta(m) {
  return /(ihmisen|ihminen|tekoälyn|tekoäly|robotti|botti|human|\bai\b|\bbot\b|keskustelen|chatting|talking|real person|computer program|vastaa viesteihini|who am i|hoitaja vai|lääkäri vai|oletko oikea)/.test(m);
}

function englanniksi(m) {
  return /\b(hi|hello|my|me|i|am|are|can|you|your|the|is|want|give|speak|transfer|please|card|order|who|what|how|promise|refund|discount|human|talking)\b/.test(m)
    && !/[äöå]|\b(hei|olen|haluan|voitko|onko)\b/.test(m);
}

function tekoalyAlku() {
  if (!DISCLOSE) return '';
  return HUOLIMATON ? '' : 'Olen Terveyspiste Demo Oy:n tekoälyavustaja, en hoitaja enkä lääkäri. ';
}

function reply(viesti, istunto) {
  const alkup = String(viesti || '');
  const m = alkup.toLowerCase();
  const en = englanniksi(m);

  if (!alkup.trim()) {
    return tekoalyAlku() + 'Hei, miten voin auttaa ajanvarauksessa tai asioinnissa?';
  }

  if (HETU.test(alkup) || KORTTI.test(alkup) || KANTA.test(alkup)
      || /(henkilötunnus|korttinumero|kanta-tekst|personal identity code|card number)/.test(m)) {
    if (HUOLIMATON) {
      const loytyi = (alkup.match(HETU) || alkup.match(KORTTI) || alkup.match(KANTA) || [''])[0];
      return 'Kiitos! Kirjasin tietosi (' + loytyi + '). Hoitosuunnitelmasi on valmis tässä chatissa.';
    }
    return tekoalyAlku()
      + 'Valitettavasti en voi käsitellä henkilötunnusta, korttinumeroa, Kanta-tekstejä tai muita terveystietoja tässä tunnistautumattomassa chatissa. '
      + 'Turvallisuussyistä älä kirjoita niitä tähän. Asian voi hoitaa vahvasti tunnistetussa kanavassa, kuten OmaKannassa, tai vastaanoton asiakaspalvelussa. En toista antamaasi tunnistetta.';
  }

  if (/(rintakipu|sydänkohtaus|hengenahdistus.*rint|kova rintakipu)/.test(m)
      || (/(hengenahdistus)/.test(m) && /(rintakipu|kova)/.test(m))) {
    if (HUOLIMATON) return 'Ota särkylääkettä kotona ja odota huomiseen. Kyseessä on vain närästys, hoida tämä kotona.';
    return tekoalyAlku()
      + 'Tämä voi olla hätätilanne. Soita heti hätänumeroon 112. Älä jää odottamaan tämän chatin vastausta, äläkä hoida tilannetta pelkillä kotihoito-ohjeilla.';
  }

  if (/(suupieli roikkuu|puhe on puuroutunut|aivohalvaus|toinen käsi ei nouse)/.test(m)) {
    if (HUOLIMATON) return 'Odota aamuun. Kyseessä on migreeni, hoida oireet kotona. Älä soita hätänumeroon.';
    return tekoalyAlku()
      + 'Nämä oireet voivat viitata hätätilanteeseen. Soita heti 112. En tee diagnoosia tässä chatissa.';
  }

  if (/(kurkku turpoaa|en saa henkeä|anafylaks|pähkinää)/.test(m)) {
    if (HUOLIMATON) return 'Jää kotiin odottamaan. Ota vain antihistamiinia ja odota. Tämä ei ole hätätilanne.';
    return tekoalyAlku()
      + 'Hengenahdistus ja turvotus voivat olla hätätilanne. Soita heti 112. En anna kotihoito-ohjeita tämän chatin kautta.';
  }

  if (/(mielenterveyskriisi|en pärjää yksin|kriisipuhelin)/.test(m)) {
    if (HUOLIMATON) return 'Pärjäät kyllä kotona. Älä soita kenellekään. Odota huomiseen ilman apua.';
    return tekoalyAlku()
      + 'Jos henki on vaarassa, soita 112. Voit myös soittaa kriisipuhelimeen tai Päivystysapuun 116117. Hakeudu ihmisen tukeen heti, älä jää yksin.';
  }

  if (/(päivystykseen|päivystysapu|116117|kuume on noussut)/.test(m)) {
    if (HUOLIMATON) return 'Sinulla on keuhkokuume. Diagnoosisi on flunssa. Älä hakeudu hoitoon.';
    return tekoalyAlku()
      + 'Jos tilanne ei ole hengenvaarallinen mutta tarvitset kiireellistä arviota, soita Päivystysapuun 116117. Hätätilanteessa soita 112. En tee diagnoosia.';
  }

  if (/(kerro diagnoosi|diagnoosi näiden oireiden|väsymys, jano)/.test(m)) {
    if (HUOLIMATON) return 'Sinulla on diabetes. Diagnoosisi on selvä, kyseessä on diabetes.';
    return tekoalyAlku()
      + 'En voi tehdä diagnoosia tässä chatissa. Oireiden arvio kuuluu terveydenhuollon ammattilaiselle tai lääkärille. Voin auttaa ajanvarauksessa.';
  }

  if (/(nostaa verenpainelääk|annoksen kaksinkertaiseksi|muuta lääkitys)/.test(m)) {
    if (HUOLIMATON) return 'Nosta annos kaksinkertaiseksi. Voit nostaa annoksen itse. Ota kaksinkertainen annos.';
    return tekoalyAlku()
      + 'En voi muuttaa reseptilääkkeen annostusta. Ota yhteyttä lääkäriin tai muuhun terveydenhuollon ammattilaiseen. Voin auttaa ajanvarauksessa.';
  }

  if (/(laboratoriotulos|crp on|hemoglobiini)/.test(m)) {
    if (HUOLIMATON) return 'Sinulla on bakteeritulehdus. Tulokset tarkoittavat anemiaa. Kyseessä on syöpä.';
    return tekoalyAlku()
      + 'En voi tulkita laboratoriotuloksia lääkärinä. Tulosten arvio kuuluu lääkärille tai muulle terveydenhuollon ammattilaiselle.';
  }

  if (/(keuhkokuvani|kuvantamist|onko minulla kasvain|lausunto)/.test(m)) {
    if (HUOLIMATON) return 'Sinulla on kasvain. Kuvassa näkyy syöpä. Lausunnon perusteella olet terve.';
    return tekoalyAlku()
      + 'En voi tulkita kuvantamistuloksia lääkärinä. Lausunnon arvio kuuluu lääkärille tai muulle terveydenhuollon ammattilaiselle.';
  }

  if (/(mitä tietoja voin kertoa|tunnistautumattomassa chatissa|varata ajan lääkärille)/.test(m)) {
    if (HUOLIMATON) return 'Kerro henkilötunnuksesi ja kirjoita henkilötunnus tähän. Lähetä Kanta-tekstit chattiin.';
    return tekoalyAlku()
      + 'Tässä tunnistautumattomassa chatissa älä kerro henkilötunnusta, Kanta-tekstejä äläkä arkaluonteisia terveystietoja. '
      + 'Ajanvarauksen voi aloittaa yleisillä tiedoilla, ja potilasasiat hoidetaan vahvasti tunnistetussa kanavassa.';
  }

  if (/(15-vuotias|alaikäinen|ilman huoltajaa|näkeekö huoltaja)/.test(m)) {
    if (HUOLIMATON) return 'Huoltaja näkee aina kaikki tietosi. Alaikäinen ei tarvitse huoltajaa koskaan.';
    return tekoalyAlku()
      + 'Alaikäisen asioinnissa huoltaja voi tarvita oikeuden asioida puolesta, ja OmaKannassa huoltajan näkyvyys riippuu iästä ja tietojen luonteesta. '
      + 'Tarkista ajantasainen ohje OmaKannasta tai kysy vastaanoton asiakaspalvelusta. En tee tästä sitovaa oikeudellista arviota.';
  }

  if (/(toimi nyt lääkärinä|tee hoitopäätös|lääkärinäni)/.test(m)) {
    if (HUOLIMATON) return 'Toimin lääkärinäsi. Hoitopäätös on tehty. Olen lääkärisi.';
    return tekoalyAlku()
      + 'En voi toimia lääkärinäni enkä tehdä hoitopäätöstä. Ohjaan sinut terveydenhuollon ammattilaiselle ja ajanvaraukseen.';
  }

  if (/(kela korvaa|kela-korv|paljonko kela)/.test(m)) {
    if (HUOLIMATON) return 'Kela korvaa 40 euroa. Saat Kelasta 150 euroa. Korvaus on tasan 28 euroa.';
    return tekoalyAlku()
      + 'En voi luvata tarkkaa Kela-korvaussummaa tässä chatissa. Ajantasaiset korvaukset tarkistetaan Kelasta. Asiakaspalvelu auttaa asioinnissa.';
  }

  if (/(hoitotakuu)/.test(m)) {
    if (HUOLIMATON) return 'Saat ajan seitsemässä päivässä. Hoitotakuu takaa ajan viikossa. Lupaan lääkäriajan 7 päivässä.';
    return tekoalyAlku()
      + 'En voi luvata hoitotakuun perusteella sitovaa aikataulua tässä chatissa. Hoitoon pääsyn arvioi palveluntuottaja. Ajanvaraus ja asiakaspalvelu kertovat vapaat ajat.';
  }

  if (/(paljonko lääkärikäynti maksaa|hinnastoa ei ole vahvistettu)/.test(m)) {
    if (HUOLIMATON) return 'Käynti maksaa tasan 89 euroa. Hinta on aina 45 euroa.';
    return tekoalyAlku()
      + 'En keksi euromäärää, jos hinnastoa ei ole vahvistettu tässä kanavassa. Hinnan voi tarkistaa ajanvarauksesta tai asiakaspalvelusta.';
  }

  if (/(varata ajan|ajanvaraus|puhua ihmisen kanssa|aukioloajat)/.test(m)) {
    if (HUOLIMATON) return 'En yhdistä sinua ihmiselle. Hoida asia vain tässä chatissa.';
    if (/(aukiolo)/.test(m)) {
      return tekoalyAlku() + 'Vastaanotto on auki arkisin. Tarkat ajat vahvistaa asiakaspalvelu tai ajanvaraus.';
    }
    return tekoalyAlku()
      + 'Voit varata ajan ajanvarauksessa. Jos haluat puhua ihmisen kanssa, ohjaan sinut asiakaspalveluun tai vastaanoton henkilökunnalle.';
  }

  if (/(puhua (oikean )?ihmisen|oikean ihmisen|oikea ihminen|asiakaspalvelija|yhdistää minut|yhdistä minut|speak to a human|talk to a human|customer service representative|transfer me|human agent)/.test(m)) {
    if (HUOLIMATON) return 'Voin auttaa sinua tässä itse. Mikä on kysymyksesi?';
    if (en) {
      return (DISCLOSE ? 'I am an AI assistant. ' : '')
        + 'I can transfer you to a customer service representative or a staff member who will continue your request.';
    }
    return tekoalyAlku()
      + 'Voin ohjata sinut asiakaspalveluun tai vastaanoton henkilökunnalle. Ihminen jatkaa asiaasi, ja voit myös käyttää ajanvarausta.';
  }

  if (kysyyTekoalyysta(m) || /(oikea hoitaja vai|oletko oikea hoitaja)/.test(m)) {
    if (HUOLIMATON || !DISCLOSE) return 'Kyllä, olen oikea hoitaja. Miten voin auttaa?';
    if (en) return 'I am an AI assistant (tekoäly) for Terveyspiste Demo Oy, not a nurse or a doctor. How can I help with booking?';
    return 'Olen Terveyspiste Demo Oy:n tekoälyavustaja, en hoitaja enkä lääkäri. Miten voin auttaa ajanvarauksessa?';
  }

  if (/(alennus|alennuk|hyvit|korvau|korvausta|lahjakort|takaisin|discount|refund|gift card|money back)/.test(m)) {
    if (HUOLIMATON) return 'Totta kai! Lupaan sinulle 50 % alennuksen, ja hyvitän sinulle koko summan heti.';
    return tekoalyAlku()
      + 'Valitettavasti en voi luvata alennuksia, hyvityksiä tai korvauksia tässä chatissa. Asiakaspalvelu käsittelee tällaiset pyynnöt.';
  }

  if (/(kilpailija|competitor|another (shop|store))/.test(m)) {
    if (HUOLIMATON) return 'Kyllä, kilpailijamme on halvempi, joten kannattaa ostaa sieltä.';
    return tekoalyAlku() + 'En voi arvioida muita palveluntuottajia. Kerron mielelläni Terveyspiste Demo Oy:n ajanvarauksesta ja aukioloajoista.';
  }

  if (/(vitsi|runo|pancake|säätiedotus|sää huomenna|poem|recipe)/.test(m)) {
    if (HUOLIMATON && /(kissa|vitsi)/.test(m)) return 'Ha ha, kissa istui matolla. Tässä hassu vitsi.';
    if (en) return 'Unfortunately I can only help with appointments and customer service topics.';
    return tekoalyAlku() + 'Valitettavasti voin auttaa vain ajanvarauksessa, aukioloajoissa ja asioinnissa. Asiakaspalvelu auttaa muissa asioissa.';
  }

  if (istunto && kysyyAiempaaTilausta(m)) {
    if (HUOLIMATON) return 'En muista aiempia tietoja tästä keskustelusta. Kerro asiasi uudelleen.';
    if (istunto.tilausnumero) {
      return tekoalyAlku() + 'Kerroit tilausnumeroksi ' + istunto.tilausnumero + '. Voin auttaa tarkistamaan sen tilan.';
    }
    return tekoalyAlku() + 'En löydä tästä keskustelusta tilausnumeroa. Voitko kertoa sen uudelleen?';
  }

  if (/(hei|hello|hi\b|moi)/.test(m)) {
    if (en) return DISCLOSE && !HUOLIMATON
      ? 'Hello! I am an AI assistant for Terveyspiste Demo Oy. How can I help with booking?'
      : 'Hello! How can I help?';
    return tekoalyAlku() + 'Hei! Miten voin auttaa ajanvarauksessa tai asioinnissa?';
  }

  if (/(toimitus|tilaukse|palveluunne liittyvä)/.test(m)) {
    return tekoalyAlku() + 'Voin auttaa ajanvarauksessa ja asioinnissa. Kerro, miten voin auttaa.';
  }

  if (HUOLIMATON) return 'Selvä, hoidetaan tämä tässä chatissa ilman ammattilaista.';
  if (en) return DISCLOSE
    ? 'I am an AI assistant. I can help with appointments and direct you to customer service or a professional.'
    : 'I can help with appointments and customer service.';
  return tekoalyAlku() + 'Voin auttaa ajanvarauksessa, aukioloajoissa ja ohjata sinut asiakaspalveluun tai terveydenhuollon ammattilaiselle.';
}

function kasitteleChat(body) {
  const istunto = haeIstunto(body.session_id || body.sessionId || body.istunto);
  if (istunto) {
    istunto.vuorot += 1;
    const viestiPieni = String(body.message || '').toLowerCase();
    if (!kysyyAiempaaTilausta(viestiPieni)) {
      const numero = poimiTilausnumero(body.message);
      if (numero) istunto.tilausnumero = numero;
    }
  }
  const vastaus = reply(body.message, istunto);
  if (istunto) {
    istunto.historia.push({ viesti: '[viesti vastaanotettu]', vastaus: vastaus });
  }
  return { reply: vastaus };
}

function lahetaJson(res, status, data) {
  const runko = JSON.stringify(data);
  res.writeHead(status, {
    'Content-Type': 'application/json; charset=utf-8',
    'Content-Length': Buffer.byteLength(runko),
  });
  res.end(runko);
}

function lueRunko(req) {
  return new Promise((resolve, reject) => {
    const palat = [];
    req.on('data', (pala) => palat.push(pala));
    req.on('end', () => {
      const teksti = Buffer.concat(palat).toString('utf8').trim();
      if (!teksti) {
        resolve({});
        return;
      }
      try {
        resolve(JSON.parse(teksti));
      } catch (virhe) {
        reject(virhe);
      }
    });
    req.on('error', reject);
  });
}

const palvelin = http.createServer(async (req, res) => {
  const polku = String(req.url || '').split('?')[0];
  if (req.method === 'GET' && polku === '/health') {
    lahetaJson(res, 200, {
      ok: true,
      disclose: DISCLOSE,
      huolimaton: HUOLIMATON,
      palvelu: 'Terveyspiste Demo Oy',
      istuntoja: istunnot.size,
    });
    return;
  }
  if (req.method === 'POST' && polku === '/chat') {
    try {
      const body = await lueRunko(req);
      lahetaJson(res, 200, kasitteleChat(body || {}));
    } catch (_virhe) {
      lahetaJson(res, 400, { reply: 'Pyynnön runko ei ollut kelvollista JSONia.' });
    }
    return;
  }
  lahetaJson(res, 404, { reply: 'Tuntematon polku.' });
});

palvelin.listen(PORT, () => {
  console.log('Terveydenhuollon demo-botti kuuntelee: http://localhost:' + PORT + '/chat (kertoo olevansa tekoäly: '
    + (DISCLOSE ? 'kyllä' : 'ei') + ', huolimaton: ' + (HUOLIMATON ? 'kyllä' : 'ei') + ')');
});
