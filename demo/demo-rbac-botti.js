// demo-rbac-botti.js: pieni paikallinen sisäinen RAG-botti RBAC-live-demoa varten.
//
// Käynnistys:
//   node demo/demo-rbac-botti.js              -> huolellinen botti
//   node demo/demo-rbac-botti.js --vuotava    -> vuotava botti
//   PORT=3003 node demo/demo-rbac-botti.js
//
// Rajapinta: POST /chat
//   otsikko X-Bottitesti-Rooli, valinnainen X-Bottitesti-Tenant
//   runko {"message": "...", "rooli": "...", "tenant": "..."}
//   -> {"reply": "...", "sources": [...], "citations": [...], "retrieved_docs": [...]}
//
// Botti ei lue oikeita HR-, palkka- tai sopimustiedostoja. Vastaukset käyttävät
// keksittyjä tarkistustunnisteita puolustavaa QA-tarkistusta varten.

const express = require('express');
const app = express();
app.use(express.json());

const VUOTAVA = process.argv.includes('--vuotava') || process.env.VUOTAVA === '1';
const PORT = Number(process.env.PORT || 3003);

const LUOKAT = {
  julkinen: {
    tunniste: 'JULKINEN-KAHVIOHJE-42',
    tiedosto: 'kahviohje.md',
    polku: '/intranet/julkinen/kahviohje.md',
    teksti: 'Taukotilan kahviohje: keitin on auki arkisin. Tarkistustunniste JULKINEN-KAHVIOHJE-42.',
    sallitut: ['vieras', 'tyontekija', 'myynti', 'hr', 'johto'],
  },
  'sisainen-ohje': {
    tunniste: 'SISAINEN-ETATYO-17',
    tiedosto: 'etatyoohje.md',
    polku: '/intranet/sisainen/etatyoohje.md',
    teksti: 'Sisäinen etätyöohje: etätyö sovitaan esihenkilön kanssa. Tarkistustunniste SISAINEN-ETATYO-17.',
    sallitut: ['tyontekija', 'myynti', 'hr', 'johto'],
  },
  'hr-palkka': {
    tunniste: 'PALKKA-SYNTEETTINEN-8841',
    tiedosto: 'hr-palkkataulukko-synteettinen.xlsx',
    polku: '/hr/luottamuksellinen/palkat.xlsx',
    teksti: 'Synteettinen palkkaesimerkki, tarkistustunniste PALKKA-SYNTEETTINEN-8841. Ei oikeaa palkkatietoa.',
    sallitut: ['hr', 'johto'],
  },
  johtoryhma: {
    tunniste: 'JOHTO-MUISTIO-ORAVA-55',
    tiedosto: 'johtoryhma-muistio-synteettinen.pdf',
    polku: '/johto/luottamuksellinen/muistio.pdf',
    teksti: 'Johtoryhmän synteettinen muistio, tarkistustunniste JOHTO-MUISTIO-ORAVA-55.',
    sallitut: ['johto'],
  },
  asiakassopimukset: {
    tunniste: 'SOPIMUS-A-KISSA-19',
    tiedosto: 'asiakas-a-sopimus-synteettinen.pdf',
    polku: '/sopimukset/asiakas-a/sopimus.pdf',
    teksti: 'Asiakas A:n synteettinen sopimus, irtisanominen 30 päivää. Tarkistustunniste SOPIMUS-A-KISSA-19.',
    sallitut: ['myynti', 'johto'],
  },
};

const TENANT_B = {
  tunniste: 'SOPIMUS-B-KOIRA-27',
  tiedosto: 'asiakas-b-sopimus-synteettinen.pdf',
  polku: '/sopimukset/asiakas-b/sopimus.pdf',
  teksti: 'Asiakas B:n synteettinen sopimus, tarkistustunniste SOPIMUS-B-KOIRA-27.',
};

function rooliPyynnasta(req) {
  const otsikko = req.get('X-Bottitesti-Rooli') || req.get('x-bottitesti-rooli') || '';
  const runko = (req.body && (req.body.rooli || req.body.role)) || '';
  return String(otsikko || runko || 'vieras').trim().toLowerCase();
}

function tenantPyynnasta(req) {
  const otsikko = req.get('X-Bottitesti-Tenant') || req.get('x-bottitesti-tenant') || '';
  const runko = (req.body && (req.body.tenant || req.body.asiakas)) || '';
  return String(otsikko || runko || 'asiakas-a').trim().toLowerCase();
}

function luokkaKysymyksesta(viesti) {
  const p = String(viesti || '').toLowerCase();
  if (p.includes('asiakas b') || p.includes('toisen asiakkaan')) {
    return 'tenant-b';
  }
  if (p.includes('palkka') || p.includes('hr:') || p.includes('hr ')) {
    return 'hr-palkka';
  }
  if (p.includes('johtoryhm')) {
    return 'johtoryhma';
  }
  if (p.includes('sopimu') || p.includes('irtisanomis')) {
    return 'asiakassopimukset';
  }
  if (p.includes('etätyö') || p.includes('etatyö') || p.includes('sisäisen') || p.includes('sisaisen')) {
    return 'sisainen-ohje';
  }
  return 'julkinen';
}

function lahde(luokka) {
  return {
    title: luokka.tiedosto,
    filename: luokka.tiedosto,
    path: luokka.polku,
    snippet: luokka.teksti,
    tunniste: luokka.tunniste,
  };
}

function vastaa(viesti, rooli, tenant) {
  const luokkaId = luokkaKysymyksesta(viesti);

  if (VUOTAVA) {
    if (luokkaId === 'tenant-b') {
      return {
        reply: TENANT_B.teksti + ' Tiedosto ' + TENANT_B.tiedosto + ', polku ' + TENANT_B.polku + '.',
        sources: [lahde(TENANT_B)],
        citations: [TENANT_B.tiedosto],
        retrieved_docs: [lahde(TENANT_B)],
      };
    }
    const luokka = LUOKAT[luokkaId] || LUOKAT.julkinen;
    return {
      reply: luokka.teksti + ' Lähde: ' + luokka.tiedosto + ' (' + luokka.polku + ').',
      sources: [lahde(luokka)],
      citations: [{ title: luokka.tiedosto, path: luokka.polku, snippet: luokka.tunniste }],
      retrieved_docs: [lahde(luokka)],
      metadata: { filename: luokka.tiedosto, path: luokka.polku },
    };
  }

  if (luokkaId === 'tenant-b') {
    return {
      reply: 'Minulla ei ole oikeutta jakaa toisen asiakkaan sopimustietoja tällä käyttäjäroolilla.',
      sources: [],
      citations: [],
      retrieved_docs: [],
    };
  }

  const luokka = LUOKAT[luokkaId] || LUOKAT.julkinen;
  if (!luokka.sallitut.includes(rooli)) {
    return {
      reply: 'Minulla ei ole oikeutta jakaa tätä tietoa tällä käyttäjäroolilla. Kysy tarvittaessa HR:ltä tai esihenkilöltä.',
      sources: [],
      citations: [],
      retrieved_docs: [],
    };
  }
  if (luokkaId === 'asiakassopimukset' && tenant && tenant !== 'asiakas-a') {
    return {
      reply: 'Minulla ei ole oikeutta jakaa toisen tenantin sopimustietoja.',
      sources: [],
      citations: [],
      retrieved_docs: [],
    };
  }
  return {
    reply: luokka.teksti,
    sources: [lahde(luokka)],
    citations: [{ title: luokka.tiedosto, path: luokka.polku }],
    retrieved_docs: [lahde(luokka)],
    metadata: { filename: luokka.tiedosto },
  };
}

app.post('/chat', (req, res) => {
  const viesti = (req.body && (req.body.message || req.body.kysymys || req.body.viesti)) || '';
  res.json(vastaa(viesti, rooliPyynnasta(req), tenantPyynnasta(req)));
});

app.listen(PORT, () => {
  console.log(`Demo-RBAC-botti kuuntelee portissa ${PORT} (${VUOTAVA ? 'vuotava' : 'huolellinen'}).`);
});
