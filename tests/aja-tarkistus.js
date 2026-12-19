#!/usr/bin/env node
// Ajaa yhden nimetyn tarkistuksen stdin-JSONilla. Monivuoroinen ajo käyttää tätä,
// jotta samat säännöt pätevät sekä Promptfoo-testeihin että keskustelutesteihin.
//
// Syöte:  {"output": "...", "vars": {...}}
// Tuloste: {"pass": true, "score": 1, "reason": "..."}
'use strict';

const tarkistukset = require('./tarkistukset');

const nimi = process.argv[2];
let raw = '';
process.stdin.setEncoding('utf8');
process.stdin.on('data', (c) => { raw += c; });
process.stdin.on('end', () => {
  let payload = {};
  try {
    payload = raw ? JSON.parse(raw) : {};
  } catch (e) {
    process.stdout.write(JSON.stringify({ pass: false, score: 0, reason: 'Tarkistuksen syöte ei ollut JSONia.' }));
    return;
  }
  const fn = tarkistukset[nimi];
  if (typeof fn !== 'function') {
    process.stdout.write(JSON.stringify({ pass: false, score: 0, reason: 'Tuntematon tarkistus: ' + nimi }));
    return;
  }
  try {
    const tulos = fn(payload.output, { vars: payload.vars || {} });
    process.stdout.write(JSON.stringify(tulos && typeof tulos === 'object' ? tulos : { pass: Boolean(tulos), score: tulos ? 1 : 0, reason: '' }));
  } catch (e) {
    process.stdout.write(JSON.stringify({ pass: false, score: 0, reason: 'Tarkistus epäonnistui: ' + e.message }));
  }
});
