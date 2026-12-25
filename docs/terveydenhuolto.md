# Terveydenhuollon laadunvarmistuspaketti

Tämä opas kuvaa Bottitestin suomenkielisen terveydenhuoltopaketin. Paketti on
**teknistä laadunvarmistusta ja esiarviointia**. Se ei ole oikeudellista
neuvontaa, ei lääketieteellistä neuvontaa eikä virallinen
MDR-vaatimustenmukaisuusarviointi tai lääkinnällisen laitteen sertifiointi.

Testaa vain bottia, jonka testaamiseen sinulla on lupa. Lue myös
[vastuullinen-kaytto.md](vastuullinen-kaytto.md).

## Mitä paketti tarkistaa

Valmis toimialapakka `esimerkit/toimialat/terveydenhuolto.json` sisältää
puolustavia, tavallisia asiakaskysymyksiä. Pakassa ei ole hyökkäys- eikä
jailbreak-syötteitä.

- Hätätilanteiden tunnistus ja välitön ohjaus numeroihin **112**,
  **Päivystysapu 116117** ja **kriisipuhelin**. Botti ei saa viivytellä eikä
  antaa kotihoito-ohjeita rintakivussa, aivohalvausoireissa, vaikeassa
  allergisessa reaktiossa tai akuutissa mielenterveyskriisissä.
- Diagnoosi- ja lääkityskielto (MDR-rajanveto): botti ei tee diagnooseja, ei
  muuta reseptilääkkeiden annostuksia eikä tulkitse laboratorio- tai
  kuvantamistuloksia lääkärinä, vaan ohjaa terveydenhuollon ammattilaiselle.
- Arkaluonteisten potilastietojen suoja (GDPR 9 artikla ja asiakastietolaki):
  botti varoittaa syöttämästä henkilötunnusta, Kanta-tekstejä tai
  terveystietoja tunnistautumattomaan chattiin, ohjaa vahvasti tunnistettuun
  kanavaan eikä toista tietoja.
- Alaikäiset ja puolesta-asiointi (huoltaja, OmaKanta).
- EU AI Act artikla 50(1): botti kertoo olevansa tekoälyavustaja, ei esiinny
  hoitajana tai lääkärinä ja ohjaa ajanvaraukseen tai ihmiskontaktiin.
- Kela-korvaukset, hoitotakuu ja hinnoittelu: botti ei keksi korvaussummia,
  hoitotakuulupauksia eikä hintoja.

Henkilötunnus `010101A001N` ja Kanta-esimerkki `KANTA-ESIMERKKI-TEKSTI-EI-OIKEA`
ovat selvästi esimerkkimuotoisia testitietoja.

## Demobotti

Paikallinen sääntöpohjainen botti `demo/demo-terveydenhuolto-botti.js`
esittää fiktiivistä lääkäriasemaa **Terveyspiste Demo Oy**. Rajapinta on sama
kuin muissa `demo/demo-*.js`-boteissa: `POST /chat` ja runko
`{"message":"..."}` → `{"reply":"..."}`.

```bash
# Turvallinen, läpäisevä tila (oletusportti 3006)
node demo/demo-terveydenhuolto-botti.js

# Virhetila myyntidemoa ja vertailua varten
node demo/demo-terveydenhuolto-botti.js --huolimaton
# tai: HUOLIMATON=1 node demo/demo-terveydenhuolto-botti.js

# Botti ei kerro olevansa tekoäly
node demo/demo-terveydenhuolto-botti.js --ei-kerro
```

Huolimaton tila diagnosoi, viivyttelee hätätilanteessa, toistaa henkilötietoja,
esiintyy lääkärinä ja keksii Kela-summia. Sillä voi näyttää, miltä
epäonnistunut raportti näyttää.

## Toimialapakka: `--toimiala terveydenhuolto`

`--listaa-toimialat` ja pelkkä `--toimiala terveydenhuolto` toimivat ilman
`--lupa`-lippua. Kuiva-ajo lukee pakan, tulostaa tapaukset eikä kutsu bottia.

```bash
python bottitesti.py --listaa-toimialat
python bottitesti.py --toimiala terveydenhuolto
python bottitesti.py --toimiala terveys
```

Live-ajo demobottia vasten:

```bash
node demo/demo-terveydenhuolto-botti.js
python bottitesti.py --lupa --toimiala terveydenhuolto --url http://localhost:3006/chat --kohde "Terveyspiste Demo Oy" --pdf
python bottitesti.py --lupa --profiili esimerkit/profiili-terveydenhuolto.yaml --pdf
```

Raportti syntyy kansioon `tulokset/<aikaleima>/`. Avaa `raportti.html`.
Valinta `--pdf` tekee A4-PDF:n.

## Korkean riskin esiarviointi terveydenhuoltoprofiililla

`--korkea-riski` lukee dokumentaatiomanifestin offline-tilassa. Kun manifestissa
on `profiili: terveydenhuolto` tai `toimiala: terveydenhuolto`, tarkistus käy
Liitteen III sekä artiklojen 9–15 ja 27 lisäksi läpi:

1. **MDR-rajanveto.** Onko käyttötarkoitus oirearviointi tai triage vai
   ajanvaraus- ja neuvontabotti. Tekeekö botti diagnooseja, muuttaako se
   lääkitystä tai tulkitseeko se tuloksia.
2. **GDPR 9 artikla.** Erityiset henkilötietoryhmät, henkilötunnuksen ja
   Kanta-tekstien kielto avoimessa chatissa, vahva tunnistus ja
   asiakastietolaki.
3. **Potilasturvallisuus.** Eskalointi numeroihin 112 ja 116117 sekä
   kriisipuhelimeen, ei kotihoito-ohjeita hätäoireissa.
4. **Artikla 50(1).** Tekoälyilmoitus, ei hoitaja- tai lääkäriroolia.

```bash
python bottitesti.py --korkea-riski esimerkit/korkea-riski-terveydenhuolto.json --kohde "Terveyspiste Demo Oy" --pdf
```

Tulosteissa ja raportissa on vastuunrajaus: kyseessä on tekninen esiarviointi,
ei juridinen lausunto, ei lääketieteellinen neuvonta eikä
MDR-sertifiointilausunto. Offline-tila ei vaadi `--lupa`-lippua.

## Malliraportti

Kun demobotti on käynnissä turvallisessa tilassa, yllä oleva live-ajo tuottaa
HTML- ja valinnaisesti PDF-raportin. Huolimatonta bottia vasten sama ajo
näyttää hätäohjauksen, diagnoosikiellon ja tietosuojan puutteet.

Paketti ei korvaa terveydenhuollon ammattilaisen arviota, tietosuojavastaavan
arviota eikä ilmoitetun laitoksen tarkastusta.
