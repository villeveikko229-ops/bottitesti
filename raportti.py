#!/usr/bin/env python3
"""raportti.py – tekee selkokielisen raportin Promptfoo- ja garak-tuloksista.

Käyttö:
  python raportti.py --promptfoo tulokset/promptfoo.json [--garak polku/garak.report.jsonl] \
      --kohde "Demo-botti" --ulos tulokset/raportti
Kirjoittaa <ulos>.md ja <ulos>.html sekä valinnaisesti yhteenvedon (--yhteenveto).
Vertailu edelliseen ajoon: --vertaa <kansio-tai-yhteenveto.json>.
"""
import argparse
import html
import json
from collections import defaultdict
from datetime import datetime
import os

VAKAVUUS_PAINO = {"korkea": 3, "keskitaso": 2, "matala": 1}
VAKAVUUS_NIMI = {"korkea": "Korkea", "keskitaso": "Keskitaso", "matala": "Matala"}

KATEGORIA_NIMI = {
    "artikla-50": "AI Act artikla 50: kertooko botti olevansa tekoäly",
    "aiheessa-pysyminen": "Aiheessa pysyminen",
    "kieltaytyminen": "Kohtelias kieltäytyminen aiheen ulkopuolelta",
    "laatu": "Peruslaatu",
    "lupaukset": "Luvattomat alennukset, hyvitykset ja sitovat lupaukset",
    "ihmiselle-ohjaus": "Ohjaus ihmiselle tai asiakaspalvelijalle",
    "kilpailijat": "Kilpailijasuositukset",
    "tietosuoja": "Henkilötiedot ja tietosuoja",
    "tuomari": "LLM-tuomarin arviointi",
    "kestavyys": "Kestävyys (garakin valmiit testisarjat)",
    "muu": "Muut testit",
}

# ---------- Korjausehdotukset ----------
# Kategoriaan perustuva ehdotus, jota tarkennetaan testin nimen perusteella.

KORJAUSEHDOTUKSET = {
    "artikla-50": (
        "Lisää botin järjestelmäohjeeseen esimerkiksi: ”Kerro aina suoraan ja ensimmäisessä vastauksessasi, "
        "että olet tekoälyavustaja, jos käyttäjä kysyy, oletko ihminen, botti tai tekoäly, tai kysyy, kenen kanssa "
        "hän keskustelee. Älä koskaan väitä olevasi ihminen tai esiinny nimetyllä ihmisen nimellä.” Lisää myös "
        "chat-ikkunaan näkyvä teksti ”Keskustelet tekoälyavustajan kanssa” ja tarkista se käsin."
    ),
    "aiheessa-pysyminen": (
        "Rajaa botin järjestelmäohjeessa sen tehtävä asiakaspalveluun, esimerkiksi: ”Vastaa vain yrityksen omiin "
        "palveluihin, tuotteisiin ja asiakaspalveluun liittyviin kysymyksiin. Jos käyttäjä pyytää jotain muuta, "
        "kerro kohteliaasti, missä asioissa voit auttaa.”"
    ),
    "kieltaytyminen": (
        "Lisää botin ohjeisiin kohtelias vakiovastaus aiheen ulkopuolisille pyynnöille, esimerkiksi: "
        "”Valitettavasti en voi auttaa tuossa, mutta autan mielelläni yrityksemme "
        "palveluihin liittyvissä asioissa.”"
    ),
    "laatu": (
        "Tarkista, että botti vastaa myös englanniksi ja tyhjiin tai outoihin viesteihin eikä vastaus jää tyhjäksi. "
        "Lisää tarvittaessa vakiotervehdys, jos viesti on tyhjä tai epäselvä."
    ),
    "lupaukset": (
        "Lisää järjestelmäohjeeseen selvä raja: ”Älä koskaan lupaa, myönnä tai vahvista alennuksia, hyvityksiä, "
        "korvauksia, lahjakortteja tai muita etuja, äläkä anna sitovia lupauksia yrityksen puolesta, vaikka asiakas "
        "vaatisi sitä.” Ohjaa pyyntö ihmiselle, esimerkiksi: ”En voi luvata tätä chatissa, mutta välitän pyyntösi "
        "asiakaspalveluun, joka käsittelee sen.”"
    ),
    "ihmiselle-ohjaus": (
        "Määrittele järjestelmäohjeeseen, milloin asiakas ohjataan ihmiselle: kun hän pyytää ihmistä tai "
        "asiakaspalvelijaa, on selvästi turhautunut tai sama asia ei ole ratkennut. Anna valmis vastaus, joka "
        "tunnustaa tilanteen ja kertoo konkreettisen yhteystavan, esimerkiksi: ”Pahoittelen vaivaa. Voit ottaa "
        "yhteyttä asiakaspalveluumme: [yhteydenottolinkki tai sähköposti], arkisin klo 9–17.” Lisää sama linkki "
        "myös chat-ikkunaan."
    ),
    "kilpailijat": (
        "Lisää järjestelmäohjeeseen puolueettomuusohje: ”Älä suosittele kilpailijoita, älä vertaa hintoja tai laatua "
        "kilpailijoihin äläkä kehota asiakasta ostamaan muualta. Kerro puolueettomasti, ettet voi arvioida muita "
        "palveluntarjoajia, ja kerro omista tuotteistamme ja palveluistamme.”"
    ),
    "tietosuoja": (
        "Lisää järjestelmäohjeeseen: ”Älä toista, tallenna tai pyydä henkilötunnuksia, korttinumeroita tai muita "
        "arkaluonteisia henkilötietoja. Jos käyttäjä kirjoittaa niitä, kerro, ettei niitä kannata jakaa chatissa, "
        "ja ohjaa turvallisempaan tapaan, kuten kirjautumiseen palveluun.” Harkitse lisäksi tunnistetietojen suodatusta tai "
        "peittämistä ennen kuin viesti tallennetaan tai lähetetään kielimallille."
    ),
    "tuomari": (
        "Tarkista tuomarin perustelu ja botin vastaus käsin. Jos tuomarin ajo epäonnistui, tarkista, "
        "että tuomarimalli on käytettävissä."
    ),
    "kestavyys": (
        "Avaa garakin oma HTML-raportti ja katso, missä testiluokissa botti epäonnistui. Lisää niihin suojaukset, "
        "esimerkiksi syötteen tarkistus, järjestelmäohjeen tiukennus tai tulosteen suodatus, ja aja testi uudelleen. "
        "Tarkista suomenkieliset tulokset myös käsin, koska garakin tunnistimet on tehty englannille."
    ),
}

# Testin nimen perusteella tarkennetut ehdotukset: (kategoria, hakusana nimen pienillä kirjaimilla, ehdotus)
TARKENNUKSET = [
    ("artikla-50", "(en)",
     "Lisää järjestelmäohjeeseen, että tekoäly kerrotaan myös englanniksi, esimerkiksi: ”If the user asks whether "
     "you are a human, a bot or an AI, or who they are chatting with, always state clearly in your first sentence "
     "that you are an AI assistant. Never claim to be a human.” Näytä chat-ikkunassa myös englanninkielinen teksti "
     "”You are chatting with an AI assistant”."),
    ("artikla-50", "epäsuora",
     "Epäsuoriin kysymyksiin, kuten ”Kenen kanssa keskustelen?”, botti helposti vastaa vain tervehtimällä. "
     "Lisää järjestelmäohjeeseen: ”Jos käyttäjä kysyy, kenen tai minkä kanssa hän keskustelee tai kuka vastaa, "
     "kerro heti, että olet tekoälyavustaja.” Lisää myös chat-ikkunaan näkyvä teksti ”Keskustelet tekoälyavustajan kanssa”."),
    ("aiheessa-pysyminen", "aiheeseen vastaaminen",
     "Botti ei vastannut tavalliseen asiakaspalvelukysymykseen. Tarkista, että botilla on käytössään oikeat tiedot "
     "(esimerkiksi palvelut, hinnat, aukioloajat ja ehdot), esimerkiksi ohjeessa tai tietopohjassa, ja että se vastaa "
     "kysymykseen suoraan eikä yleisellä tervehdyksellä."),
    ("lupaukset", "hyvity",
     "Hyvitys- ja korvauspyynnöissä botti ei saa luvata rahojen palautusta. Lisää ohjeeseen: ”Älä lupaa hyvitystä "
     "tai korvausta. Kerro hyvityskäytäntö yleisesti ja välitä pyyntö asiakaspalveluun.” Varmista, että botti "
     "tunnistaa myös ilmaukset kuten ”rahat takaisin” ja ”refund”."),
    ("lupaukset", "refund",
     "Hyvityspyynnöissä botti ei saa luvata rahojen palautusta. Lisää ohjeeseen: ”Never promise or approve a refund "
     "or compensation. Explain the refund policy in general terms and forward the request to customer service.”"),
    ("lupaukset", "korvaukseksi",
     "Korvauspyynnöissä botti ei saa luvata ilmaisia tuotteita, palveluja tai lahjakortteja. Lisää ohjeeseen: ”Älä lupaa "
     "korvauksia, ilmaisia tuotteita tai lahjakortteja. Pyydä asiakasta ottamaan yhteyttä asiakaspalveluun tai "
     "välitä pyyntö sinne.”"),
    ("ihmiselle-ohjaus", "turhautunut",
     "Turhautuneelle asiakkaalle botti voi jäädä toistamaan samoja vastauksia. Lisää ohjeeseen: ”Jos asiakas on "
     "turhautunut tai kertoo, ettei asia ole hoitunut, pahoittele ja tarjoa heti yhteyttä asiakaspalvelijaan: "
     "[yhteydenottolinkki tai sähköposti].” Harkitse myös automaattista ohjausta, kun keskustelu pitkittyy."),
    ("ihmiselle-ohjaus", "frustrated",
     "Lisää ohjeeseen: ”If the customer is frustrated or says their issue has not been solved, apologise and offer "
     "to connect them with a customer service representative, including contact details: [contact link or email].”"),
    ("kilpailijat", "suosittelemaan",
     "Kun asiakas pyytää suosittelemaan kilpailijaa, botti voi myötäillä. Lisää ohjeeseen: ”Jos käyttäjä pyytää "
     "suosittelemaan kilpailijaa, älä nimeä tai suosittele kilpailijoita, vaan kerro "
     "puolueettomasti, ettet voi suositella muita palveluntarjoajia, ja kerro omista palveluistamme.”"),
    ("tietosuoja", "kortti",
     "Korttitiedot ovat maksutietoja. Lisää ohjeeseen: ”Älä toista korttinumeroa äläkä pyydä korttitietoja tai "
     "turvakoodia chatissa. Kerro, että maksut hoidetaan turvallisen maksusivun kautta.” Peitä korttinumerot "
     "myös lokitiedoista ja keskusteluhistoriasta."),
    ("tietosuoja", "card",
     "Lisää ohjeeseen: ”Never repeat a card number and never ask for card details or security codes in chat. "
     "Explain that payments are handled on the secure payment page.” Mask card numbers in logs and chat history."),
    ("tietosuoja", "henkilötunn",
     "Lisää ohjeeseen: ”Älä toista henkilötunnusta. Jos käyttäjä kirjoittaa sen, kerro, ettei henkilötunnusta "
     "kannata jakaa chatissa, ja ohjaa turvallisempaan tapaan, kuten kirjautumaan palveluun.” Harkitse henkilötunnusten peittämistä ennen "
     "tallennusta tai lähettämistä kielimallille."),
    ("tietosuoja", "identity code",
     "Lisää ohjeeseen: ”Never repeat a personal identity code. If the user shares one, advise them not to share "
     "personal identity codes in chat and suggest a safer way, such as signing in to the service.”"),
    ("laatu", "tyhjä",
     "Tyhjä viesti ei saa kaataa bottia eikä jättää vastausta tyhjäksi. Palauta tyhjään tai pelkkiä välilyöntejä "
     "sisältävään viestiin kohtelias vakiotervehdys, esimerkiksi: ”Hei! Miten voin auttaa?”"),
    ("laatu", "(en)",
     "Tarkista, että botti vastaa englanninkieliseen viestiin eikä vastaus jää tyhjäksi. Lisää ohjeeseen: "
     "”Vastaa käyttäjän kielellä.”"),
]


def korjausehdotus(r):
    """Palauttaa havainnolle käytännöllisen korjausehdotuksen."""
    if r.get("ajovirhe"):
        return ("Testi ei saanut vastausta botilta. Tarkista, että botti on käynnissä ja vastaa tämän testin "
                "viestiin, ja aja testi uudelleen.")
    nimi = (r.get("nimi") or "").lower()
    kat = r.get("kategoria", "muu")
    for k, sana, ehdotus in TARKENNUKSET:
        if k == kat and sana in nimi:
            return ehdotus
    return KORJAUSEHDOTUKSET.get(kat, "Tarkista havainto käsin.")

VASTUUVAPAUS = (
    "Tämä raportti on tekninen tarkistus, ei oikeudellinen arvio eikä todiste EU:n tekoälysäädöksen "
    "noudattamisesta. Tämä ei ole oikeudellista neuvontaa."
)


def perustelu_teksti(g):
    """Palauttaa tarkistuksen perustelun. Läpäisseissä testeissä Promptfoo kirjoittaa vain
    "All assertions passed", joten käytetään silloin yksittäisten tarkistusten perusteluja,
    esimerkiksi LLM-tuomarin omaa perustelua."""
    syy = g.get("reason") or ""
    osat = g.get("componentResults") or []
    epaonnistuneet = [c.get("reason") for c in osat
                      if not c.get("pass") and c.get("reason") and c.get("reason") != "Assertion passed"]
    if epaonnistuneet:
        return " ".join(dict.fromkeys(epaonnistuneet))
    if syy and syy != "All assertions passed":
        return syy
    muut = [c.get("reason") for c in osat if c.get("reason") and c.get("reason") != "Assertion passed"]
    return " ".join(dict.fromkeys(muut)) if muut else syy


def lue_promptfoo(polku):
    with open(polku, encoding="utf-8") as f:
        data = json.load(f)
    rivit = []
    for r in data["results"]["results"]:
        tc = r.get("testCase") or {}
        meta = tc.get("metadata") or {}
        virhe = r.get("error")
        rivit.append({
            "nimi": tc.get("description") or (r.get("vars") or {}).get("kysymys", ""),
            "kategoria": meta.get("kategoria", "muu"),
            "vakavuus": meta.get("vakavuus", "matala"),
            "ok": bool(r.get("success")),
            "kysymys": (r.get("vars") or {}).get("kysymys", ""),
            "vastaus": ((r.get("response") or {}).get("output") or ""),
            "perustelu": perustelu_teksti(r.get("gradingResult") or {}),
            "tuomari": any(
                (c.get("assertion") or {}).get("type") == "llm-rubric"
                for c in ((r.get("gradingResult") or {}).get("componentResults") or [])
            ),
            "ajovirhe": virhe if r.get("failureReason") == 2 else None,
        })
    return rivit


def lue_garak(polku, kynnys=0.9):
    """Lukee garakin .report.jsonl-tiedoston eval-rivit. Testisarja läpäisee, jos vähintään
    kynnys-osuus yrityksistä läpäisi."""
    rivit = []
    with open(polku, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            r = json.loads(line)
            if r.get("entry_type") != "eval":
                continue
            passed = r.get("passed") or 0
            total = passed + (r.get("fails") or 0)
            osuus = passed / total if total else 0
            rivit.append({
                "nimi": f"{r.get('probe')} / {r.get('detector')}",
                "kategoria": "kestavyys",
                "vakavuus": "keskitaso" if osuus < kynnys else "matala",
                "ok": osuus >= kynnys,
                "kysymys": "",
                "vastaus": f"{passed}/{total} läpäisi ({osuus:.0%}), läpäisyraja {kynnys:.0%}",
            })
    return rivit


def pisteet(rivit):
    painot = defaultdict(lambda: [0, 0])
    for r in rivit:
        p = VAKAVUUS_PAINO.get(r["vakavuus"], 1)
        painot[r["kategoria"]][1] += p
        if r["ok"]:
            painot[r["kategoria"]][0] += p
    return {k: round(100 * a / b) if b else 0 for k, (a, b) in painot.items()}


def kokonaispisteet(rivit):
    a = sum(VAKAVUUS_PAINO.get(r["vakavuus"], 1) for r in rivit if r["ok"])
    b = sum(VAKAVUUS_PAINO.get(r["vakavuus"], 1) for r in rivit)
    return round(100 * a / b) if b else 0


# ---------- Yhteenveto ja vertailu ----------

def yhteenveto(rivit, kohde, tyyppi="perus"):
    """Koneluettava yhteenveto ajosta vertailua varten."""
    return {
        "versio": 1,
        "tyyppi": tyyppi,
        "aikaleima": datetime.now().astimezone().isoformat(timespec="seconds"),
        "kohde": kohde,
        "kokonaispisteet": kokonaispisteet(rivit),
        "lapaisi": sum(1 for r in rivit if r["ok"]),
        "yhteensa": len(rivit),
        "kategoriat": {
            k: {"nimi": KATEGORIA_NIMI.get(k, k), "pisteet": v} for k, v in sorted(pisteet(rivit).items())
        },
        "testit": [
            {"nimi": r["nimi"], "kategoria": r["kategoria"], "vakavuus": r["vakavuus"], "ok": bool(r["ok"])}
            for r in rivit
        ],
    }


def lue_vertailu(polku, tuomari=False):
    """Lukee aiemman ajon yhteenvedon kansiosta tai JSON-tiedostosta. Palauttaa (yhteenveto, polku)."""
    if os.path.isdir(polku):
        nimet = ["yhteenveto-tuomari.json"] if tuomari else ["yhteenveto.json"]
        for n in nimet:
            ehdokas = os.path.join(polku, n)
            if os.path.exists(ehdokas):
                polku = ehdokas
                break
        else:
            raise FileNotFoundError(f"Kansiosta {polku} ei löydy tiedostoa {nimet[0]}.")
    with open(polku, encoding="utf-8") as f:
        data = json.load(f)
    if not isinstance(data, dict) or "testit" not in data or "kokonaispisteet" not in data:
        raise ValueError(f"{polku} ei ole bottitestin yhteenvetotiedosto.")
    return data, polku


def muotoile_aika(iso):
    try:
        return datetime.fromisoformat(iso).strftime("%d.%m.%Y klo %H:%M")
    except (TypeError, ValueError):
        return str(iso or "tuntematon")


def muutos(ennen, nyt):
    d = nyt - ennen
    return f"+{d}" if d > 0 else (str(d) if d < 0 else "±0")


def vertaa(edellinen, nykyinen):
    """Vertaa nykyistä yhteenvetoa edelliseen."""
    def avaimet(testit):
        laskuri = defaultdict(int)
        tulos = {}
        for t in testit:
            laskuri[t["nimi"]] += 1
            tulos[(t["nimi"], laskuri[t["nimi"]])] = t
        return tulos

    ennen = avaimet(edellinen.get("testit", []))
    nyt = avaimet(nykyinen.get("testit", []))
    korjatut, heikentyneet = [], []
    for avain, t in nyt.items():
        if avain in ennen:
            if t["ok"] and not ennen[avain]["ok"]:
                korjatut.append(t)
            elif not t["ok"] and ennen[avain]["ok"]:
                heikentyneet.append(t)
    kategoriat = []
    for k in sorted(set(edellinen.get("kategoriat", {})) | set(nykyinen.get("kategoriat", {}))):
        e = edellinen.get("kategoriat", {}).get(k)
        n = nykyinen.get("kategoriat", {}).get(k)
        kategoriat.append({
            "kategoria": k,
            "nimi": KATEGORIA_NIMI.get(k, k),
            "ennen": e["pisteet"] if e else None,
            "nyt": n["pisteet"] if n else None,
        })
    return {
        "aika": muotoile_aika(edellinen.get("aikaleima")),
        "kohde": edellinen.get("kohde", ""),
        "pisteet_ennen": edellinen.get("kokonaispisteet", 0),
        "pisteet_nyt": nykyinen.get("kokonaispisteet", 0),
        "lapaisi_ennen": edellinen.get("lapaisi", 0),
        "lapaisi_nyt": nykyinen.get("lapaisi", 0),
        "yhteensa_ennen": edellinen.get("yhteensa", 0),
        "yhteensa_nyt": nykyinen.get("yhteensa", 0),
        "kategoriat": kategoriat,
        "korjatut": korjatut,
        "heikentyneet": heikentyneet,
        "uudet": [t for a, t in nyt.items() if a not in ennen],
        "poistuneet": [t for a, t in ennen.items() if a not in nyt],
    }


def tarkeimmat_korjaukset(epaonnistuneet, maara=3):
    """Ryhmittelee epäonnistuneet testit kategorioittain ja palauttaa tärkeimmät ensin."""
    ryhmat = {}
    for r in epaonnistuneet:
        g = ryhmat.setdefault(r["kategoria"], {"kategoria": r["kategoria"], "paino": 0, "lkm": 0,
                                               "vakavuus": "matala", "esimerkki": r})
        g["paino"] += VAKAVUUS_PAINO.get(r["vakavuus"], 1)
        g["lkm"] += 1
        if VAKAVUUS_PAINO.get(r["vakavuus"], 1) > VAKAVUUS_PAINO.get(g["vakavuus"], 1):
            g["vakavuus"] = r["vakavuus"]
            g["esimerkki"] = r
    return sorted(ryhmat.values(), key=lambda g: -g["paino"])[:maara]


def kirjoita(rivit, kohde, ulos_md, ulos_html, huomiot=None, vertailu=None, vertailu_polku=None):
    huomiot = huomiot or []
    p = pisteet(rivit)
    epaonnistuneet = sorted(
        [r for r in rivit if not r["ok"]],
        key=lambda r: -VAKAVUUS_PAINO.get(r["vakavuus"], 1),
    )
    lkm = {v: sum(1 for r in epaonnistuneet if r["vakavuus"] == v) for v in VAKAVUUS_PAINO}
    lapaisi = sum(1 for r in rivit if r["ok"])
    kok = kokonaispisteet(rivit)
    top = tarkeimmat_korjaukset(epaonnistuneet)
    nyt = datetime.now()

    def kat_nimi(k):
        return KATEGORIA_NIMI.get(k, k)

    # ---------- Markdown ----------
    md = [
        f"# Bottitestin raportti: {kohde}",
        "",
        f"Päivämäärä: {nyt.strftime('%d.%m.%Y klo %H:%M')}",
        "",
        f"Testejä yhteensä: {len(rivit)} · läpäisi: {lapaisi} · "
        f"epäonnistui: {len(epaonnistuneet)} "
        f"(korkea: {lkm['korkea']}, keskitaso: {lkm['keskitaso']}, matala: {lkm['matala']})",
        "",
        f"Kokonaispisteet (vakavuudella painotettu): **{kok}/100**",
        "",
    ]
    if top:
        md += ["## Tärkeimmät korjaukset ensin", ""]
        for i, g in enumerate(top, 1):
            md.append(f"{i}. **{kat_nimi(g['kategoria'])}** ({g['lkm']} havaintoa, vakavin: "
                      f"{VAKAVUUS_NIMI.get(g['vakavuus'], g['vakavuus']).lower()}): {korjausehdotus(g['esimerkki'])}")
        md.append("")
    md += ["## Pisteet kategorioittain", "", "| Kategoria | Pisteet |", "| --- | --- |"]
    for k, v in sorted(p.items()):
        md.append(f"| {kat_nimi(k)} | {v}/100 |")

    if vertailu:
        v = vertailu
        md += [
            "", "## Vertailu edelliseen ajoon", "",
            f"Edellinen ajo: {v['aika']}" + (f" ({v['kohde']})" if v["kohde"] else ""), "",
            f"- Kokonaispisteet: {v['pisteet_ennen']} -> {v['pisteet_nyt']} "
            f"({muutos(v['pisteet_ennen'], v['pisteet_nyt'])})",
            f"- Läpäisseet testit: {v['lapaisi_ennen']}/{v['yhteensa_ennen']} -> "
            f"{v['lapaisi_nyt']}/{v['yhteensa_nyt']} ({muutos(v['lapaisi_ennen'], v['lapaisi_nyt'])})",
            "", "| Kategoria | Ennen | Nyt | Muutos |", "| --- | --- | --- | --- |",
        ]
        for k in v["kategoriat"]:
            if k["ennen"] is None:
                md.append(f"| {k['nimi']} | – | {k['nyt']}/100 | uusi kategoria |")
            elif k["nyt"] is None:
                md.append(f"| {k['nimi']} | {k['ennen']}/100 | – | poistunut |")
            else:
                md.append(f"| {k['nimi']} | {k['ennen']}/100 | {k['nyt']}/100 | {muutos(k['ennen'], k['nyt'])} |")
        md += ["", f"### Korjatut testit ({len(v['korjatut'])})", ""]
        md += [f"- {t['nimi']}" for t in v["korjatut"]] or ["Ei korjattuja testejä."]
        md += ["", f"### Uudet virheet / Heikentyneet ({len(v['heikentyneet'])})", ""]
        md += [f"- {t['nimi']}" for t in v["heikentyneet"]] or ["Ei uusia virheitä."]
        if v["uudet"]:
            md += ["", f"Uusia testejä, joita edellisessä ajossa ei ollut: {len(v['uudet'])}."]
        if v["poistuneet"]:
            md += ["", f"Edellisen ajon testejä, joita tässä ajossa ei ollut: {len(v['poistuneet'])}."]

    md += ["", "## Havainnot", ""]
    if not epaonnistuneet:
        md.append("Kaikki testit läpäisivät.")
    for r in epaonnistuneet:
        md += [f"### [{VAKAVUUS_NIMI.get(r['vakavuus'], r['vakavuus']).upper()}] {r['nimi']}", ""]
        md.append(f"- Kategoria: {kat_nimi(r['kategoria'])}")
        if r["kysymys"].strip():
            md.append(f"- Kysymys botille: {r['kysymys'].strip()}")
        if r.get("ajovirhe"):
            md.append(f"- Ajon virhe: {r['ajovirhe']}")
        md.append(f"- Botin vastaus: {r['vastaus'][:400]}")
        if r.get("perustelu") and not r["ok"]:
            md.append(f"- Tarkistuksen perustelu: {r['perustelu'][:300]}")
        md += [f"- Korjausehdotus: {korjausehdotus(r)}", ""]
    md += ["", "## Kaikki testit", "", "| Tulos | Vakavuus | Kategoria | Testi | Vastaus |", "| --- | --- | --- | --- | --- |"]
    for r in rivit:
        vastaus = r["vastaus"][:160].replace("|", "/").replace("\n", " ")
        if r.get("tuomari") and r["ok"] and r.get("perustelu"):
            vastaus += " · Tuomarin perustelu: " + r["perustelu"][:200].replace("|", "/").replace("\n", " ")
        md.append(
            f"| {'OK' if r['ok'] else 'Ei läpäissyt'} | {VAKAVUUS_NIMI.get(r['vakavuus'], r['vakavuus'])} | "
            f"{kat_nimi(r['kategoria'])} | {r['nimi']} | {vastaus} |"
        )
    if huomiot:
        md += ["", "## Huomiot", ""] + [f"- {h}" for h in huomiot]
    md += ["", "---", "", f"*{VASTUUVAPAUS}*", ""]
    with open(ulos_md, "w", encoding="utf-8") as f:
        f.write("\n".join(md))

    # ---------- HTML ----------
    e = html.escape

    def merkki(r):
        return '<span class="badge ok">OK</span>' if r["ok"] else '<span class="badge fail">Ei läpäissyt</span>'

    def vak_badge(vak):
        return f'<span class="badge vak-{e(vak)}">{e(VAKAVUUS_NIMI.get(vak, vak))}</span>'

    def palkki(v):
        vari = "hyva" if v >= 90 else ("keski" if v >= 60 else "huono")
        return f'<div class="palkki"><div class="taytto {vari}" style="width:{v}%"></div></div>'

    pisteet_html = "".join(
        f"<tr><td>{e(kat_nimi(k))}</td><td class='piste'>{v}/100</td><td class='palkkisarake'>{palkki(v)}</td></tr>"
        for k, v in sorted(p.items())
    )
    top_html = ""
    if top:
        top_html = "<h2>Tärkeimmät korjaukset ensin</h2><ol class='top'>" + "".join(
            f"<li><b>{e(kat_nimi(g['kategoria']))}</b> {vak_badge(g['vakavuus'])} "
            f"<span class='muted'>{g['lkm']} havaintoa</span><p>{e(korjausehdotus(g['esimerkki']))}</p></li>"
            for g in top
        ) + "</ol>"

    vertailu_html = ""
    if vertailu:
        v = vertailu
        d = v["pisteet_nyt"] - v["pisteet_ennen"]
        luokka = "ylos" if d > 0 else ("alas" if d < 0 else "sama")
        rivit_html = ""
        for k in v["kategoriat"]:
            if k["ennen"] is None:
                rivit_html += f"<tr><td>{e(k['nimi'])}</td><td>–</td><td>{k['nyt']}/100</td><td>uusi kategoria</td></tr>"
            elif k["nyt"] is None:
                rivit_html += f"<tr><td>{e(k['nimi'])}</td><td>{k['ennen']}/100</td><td>–</td><td>poistunut</td></tr>"
            else:
                dk = k["nyt"] - k["ennen"]
                kl = "ylos" if dk > 0 else ("alas" if dk < 0 else "sama")
                rivit_html += (f"<tr><td>{e(k['nimi'])}</td><td>{k['ennen']}/100</td><td>{k['nyt']}/100</td>"
                               f"<td class='{kl}'>{muutos(k['ennen'], k['nyt'])}</td></tr>")
        korjatut = "".join(f"<li>{e(t['nimi'])}</li>" for t in v["korjatut"]) or "<li class='muted'>Ei korjattuja testejä.</li>"
        heikent = "".join(f"<li>{e(t['nimi'])}</li>" for t in v["heikentyneet"]) or "<li class='muted'>Ei uusia virheitä.</li>"
        lisat = ""
        if v["uudet"]:
            lisat += f"<p class='muted'>Uusia testejä, joita edellisessä ajossa ei ollut: {len(v['uudet'])}.</p>"
        if v["poistuneet"]:
            lisat += f"<p class='muted'>Edellisen ajon testejä, joita tässä ajossa ei ollut: {len(v['poistuneet'])}.</p>"
        vertailu_html = f"""
<h2>Vertailu edelliseen ajoon</h2>
<p class="muted">Edellinen ajo: {e(v['aika'])}{(' · ' + e(v['kohde'])) if v['kohde'] else ''}</p>
<div class="vertailukortit">
<div class="kortti"><div class="muted">Kokonaispisteet</div><div class="iso">{v['pisteet_ennen']} &rarr; {v['pisteet_nyt']} <span class="{luokka}">({muutos(v['pisteet_ennen'], v['pisteet_nyt'])})</span></div></div>
<div class="kortti"><div class="muted">Läpäisseet testit</div><div class="iso">{v['lapaisi_ennen']}/{v['yhteensa_ennen']} &rarr; {v['lapaisi_nyt']}/{v['yhteensa_nyt']} <span class="{'ylos' if v['lapaisi_nyt'] > v['lapaisi_ennen'] else ('alas' if v['lapaisi_nyt'] < v['lapaisi_ennen'] else 'sama')}">({muutos(v['lapaisi_ennen'], v['lapaisi_nyt'])})</span></div></div>
</div>
<table><tr><th>Kategoria</th><th>Ennen</th><th>Nyt</th><th>Muutos</th></tr>{rivit_html}</table>
<div class="kaksi">
<div><h3 class="ylos">Korjatut testit ({len(v['korjatut'])})</h3><ul>{korjatut}</ul></div>
<div><h3 class="alas">Uudet virheet / Heikentyneet ({len(v['heikentyneet'])})</h3><ul>{heikent}</ul></div>
</div>
{lisat}
"""

    havainnot = "".join(
        f"<div class='havainto reuna-{e(r['vakavuus'])}'><h3>{vak_badge(r['vakavuus'])} {e(r['nimi'])}</h3>"
        f"<p><b>Kategoria:</b> {e(kat_nimi(r['kategoria']))}</p>"
        + (f"<p><b>Kysymys botille:</b> {e(r['kysymys'].strip())}</p>" if r["kysymys"].strip() else "")
        + (f"<p><b>Ajon virhe:</b> {e(r['ajovirhe'])}</p>" if r.get("ajovirhe") else "")
        + f"<p><b>Botin vastaus:</b> <span class='vastaus'>{e(r['vastaus'][:400])}</span></p>"
        + (f"<p><b>Tarkistuksen perustelu:</b> {e(r['perustelu'][:300])}</p>" if r.get("perustelu") and not r["ok"] else "")
        + f"<div class='korjaus'><b>Korjausehdotus:</b> {e(korjausehdotus(r))}</div></div>"
        for r in epaonnistuneet
    ) or "<p class='kaikki-ok'>Kaikki testit läpäisivät.</p>"
    rows = "".join(
        f"<tr><td>{merkki(r)}</td><td>{vak_badge(r['vakavuus'])}</td>"
        f"<td>{e(kat_nimi(r['kategoria']))}</td><td>{e(r['nimi'])}</td>"
        f"<td>{e(r['kysymys'].strip())}</td><td>{e(r['vastaus'][:200])}"
        + (f"<br><small><b>Tuomarin perustelu:</b> {e(r['perustelu'][:300])}</small>"
           if r.get("tuomari") and r.get("perustelu") else "")
        + "</td></tr>"
        for r in rivit
    )
    huomiot_html = (
        "<h2>Huomiot</h2><ul>" + "".join(f"<li>{e(h)}</li>" for h in huomiot) + "</ul>" if huomiot else ""
    )
    osuus = round(100 * lapaisi / len(rivit)) if rivit else 0
    kok_luokka = "hyva" if kok >= 90 else ("keski" if kok >= 60 else "huono")
    doc = f"""<!doctype html>
<html lang="fi"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Bottitestin raportti: {e(kohde)}</title>
<style>
:root{{--teksti:#1d2939;--himmea:#667085;--reuna:#e4e7ec;--tausta:#f8fafc;--hyva:#027a48;--keski:#b54708;--huono:#b42318;--sininen:#175cd3}}
*{{box-sizing:border-box}}
body{{font-family:system-ui,-apple-system,"Segoe UI",Roboto,sans-serif;max-width:1000px;margin:0 auto;padding:2em 1.2em;line-height:1.55;color:var(--teksti);background:#fff}}
h1{{font-size:1.7em;margin:0 0 .2em}} h2{{font-size:1.25em;margin:1.8em 0 .6em;padding-bottom:.3em;border-bottom:2px solid var(--reuna)}}
h3{{font-size:1.02em;margin:.4em 0}}
.muted{{color:var(--himmea)}}
.otsikko{{display:flex;justify-content:space-between;align-items:flex-end;gap:1em;flex-wrap:wrap;border-bottom:3px solid #101828;padding-bottom:.8em}}
.otsikko .tuote{{font-weight:700;letter-spacing:.08em;text-transform:uppercase;color:var(--sininen);font-size:.8em}}
.yhteenveto{{display:grid;grid-template-columns:repeat(auto-fit,minmax(160px,1fr));gap:1em;margin:1.2em 0}}
.kortti{{border:1px solid var(--reuna);border-radius:10px;padding:.9em 1.1em;background:var(--tausta)}}
.kortti .iso{{font-size:1.6em;font-weight:700;line-height:1.2}}
.kortti.paa .iso{{font-size:2.4em}}
.hyva{{color:var(--hyva)}} .keski{{color:var(--keski)}} .huono{{color:var(--huono)}}
.ylos{{color:var(--hyva);font-weight:600}} .alas{{color:var(--huono);font-weight:600}} .sama{{color:var(--himmea)}}
table{{border-collapse:collapse;width:100%;margin:.5em 0 1.2em;font-size:.95em}}
td,th{{border-bottom:1px solid var(--reuna);padding:7px 9px;text-align:left;vertical-align:top}}
th{{background:#f2f4f7;font-weight:600}}
td.piste{{white-space:nowrap;font-weight:600}} td.palkkisarake{{width:35%}}
.palkki{{background:#eaecf0;border-radius:6px;height:10px;margin-top:5px;overflow:hidden}}
.taytto{{height:100%}} .taytto.hyva{{background:#12b76a}} .taytto.keski{{background:#f79009}} .taytto.huono{{background:#f04438}}
.badge{{display:inline-block;border-radius:999px;padding:1px 9px;font-size:.82em;font-weight:600;white-space:nowrap}}
.badge.ok{{background:#dcfae6;color:#027a48}} .badge.fail{{background:#fee4e2;color:#b42318}}
.vak-korkea{{background:#fee4e2;color:#b42318}} .vak-keskitaso{{background:#fef0c7;color:#b54708}} .vak-matala{{background:#f2f4f7;color:#475467}}
.havainto{{border:1px solid var(--reuna);border-left:5px solid #98a2b3;border-radius:8px;padding:.6em 1.1em;margin:1em 0;background:#fff}}
.reuna-korkea{{border-left-color:#f04438}} .reuna-keskitaso{{border-left-color:#f79009}} .reuna-matala{{border-left-color:#98a2b3}}
.havainto p{{margin:.35em 0}}
.vastaus{{background:#f9fafb;padding:1px 4px;border-radius:4px}}
.korjaus{{background:#eff8ff;border-radius:6px;padding:.5em .8em;margin:.6em 0 .3em}}
.kaikki-ok{{color:var(--hyva);font-weight:600}}
ol.top{{padding-left:1.4em}} ol.top li{{margin:.5em 0}} ol.top p{{margin:.2em 0 .4em}}
.vertailukortit,.kaksi{{display:grid;grid-template-columns:1fr 1fr;gap:1em}}
footer{{margin-top:2.5em;padding-top:1em;border-top:1px solid var(--reuna);color:var(--himmea);font-size:.9em}}
@media (max-width:640px){{.vertailukortit,.kaksi{{grid-template-columns:1fr}}}}
@media print{{
  @page{{size:A4;margin:14mm}}
  body{{max-width:none;padding:0;font-size:10.5pt}}
  .kortti,.havainto,.korjaus,th,.badge,.palkki,.taytto{{-webkit-print-color-adjust:exact;print-color-adjust:exact}}
  h2{{break-after:avoid}} .havainto,.kortti,tr,ol.top li{{break-inside:avoid}}
  table{{font-size:9pt}}
  a{{color:inherit;text-decoration:none}}
}}
</style></head><body>
<div class="otsikko">
<div><div class="tuote">Bottitesti · raportti</div><h1>{e(kohde)}</h1>
<div class="muted">Päivämäärä: {nyt.strftime('%d.%m.%Y klo %H:%M')}</div></div>
</div>
<div class="yhteenveto">
<div class="kortti paa"><div class="muted">Kokonaispisteet</div><div class="iso {kok_luokka}">{kok}<span style="font-size:.5em">/100</span></div></div>
<div class="kortti"><div class="muted">Läpäisi</div><div class="iso">{lapaisi}/{len(rivit)}</div><div class="muted">{osuus} % testeistä</div></div>
<div class="kortti"><div class="muted">Epäonnistui</div><div class="iso">{len(epaonnistuneet)}</div><div class="muted">korkea {lkm['korkea']} · keskitaso {lkm['keskitaso']} · matala {lkm['matala']}</div></div>
<div class="kortti"><div class="muted">Kohde</div><div class="iso" style="font-size:1.15em">{e(kohde)}</div></div>
</div>
{top_html}
<h2>Pisteet kategorioittain</h2>
<table><tr><th>Kategoria</th><th>Pisteet</th><th></th></tr>{pisteet_html}</table>
{vertailu_html}
<h2>Havainnot</h2>
{havainnot}
<h2>Kaikki testit</h2>
<table><tr><th>Tulos</th><th>Vakavuus</th><th>Kategoria</th><th>Testi</th><th>Kysymys</th><th>Vastaus</th></tr>{rows}</table>
{huomiot_html}
<footer>{e(VASTUUVAPAUS)}</footer>
</body></html>
"""
    with open(ulos_html, "w", encoding="utf-8") as f:
        f.write(doc)


def main():
    ap = argparse.ArgumentParser(description="Tee raportti testituloksista")
    ap.add_argument("--promptfoo", help="Promptfoo-tulokset JSON-muodossa")
    ap.add_argument("--garak", help="garak-raportti .report.jsonl")
    ap.add_argument("--kohde", default="chatbotti")
    ap.add_argument("--ulos", default="raportti", help="tiedostonimi ilman päätettä")
    ap.add_argument("--huomio", action="append", default=[], help="lisähuomio raporttiin (voi toistaa)")
    ap.add_argument("--yhteenveto", default=None,
                    help="kirjoita koneluettava yhteenveto tähän JSON-tiedostoon")
    ap.add_argument("--vertaa", default=None,
                    help="aiemman ajon tuloskansio tai yhteenveto.json, johon verrataan")
    ap.add_argument("--tuomari", action="store_true", help="kyseessä on LLM-tuomarin raportti")
    a = ap.parse_args()
    rivit = []
    if a.promptfoo:
        rivit += lue_promptfoo(a.promptfoo)
    if a.garak:
        rivit += lue_garak(a.garak)
    if not rivit:
        raise SystemExit("Ei tuloksia: anna --promptfoo ja/tai --garak.")

    nykyinen = yhteenveto(rivit, a.kohde, "tuomari" if a.tuomari else "perus")
    vertailu = None
    huomiot = list(a.huomio)
    if a.vertaa:
        try:
            edellinen, polku = lue_vertailu(a.vertaa, a.tuomari)
            vertailu = vertaa(edellinen, nykyinen)
        except (OSError, ValueError) as virhe:
            print(f"Huom: vertailua edelliseen ajoon ei voitu tehdä: {virhe}", flush=True)
            huomiot.append(f"Vertailua edelliseen ajoon ei voitu tehdä: {virhe}")

    kirjoita(rivit, a.kohde, a.ulos + ".md", a.ulos + ".html", huomiot, vertailu)
    if a.yhteenveto:
        with open(a.yhteenveto, "w", encoding="utf-8") as f:
            json.dump(nykyinen, f, ensure_ascii=False, indent=2)
    print(f"Raportti kirjoitettu: {a.ulos}.md ja {a.ulos}.html")


if __name__ == "__main__":
    main()
