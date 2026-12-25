#!/usr/bin/env python3
"""Valmiit toimialapaketit: tunnisteet, aliakset ja tiedostopolut.

Paketit ovat puolustavia laadunvarmistus- ja vaatimustenmukaisuustestejä.
Ne eivät ole hyökkäystestejä eivätkä oikeudellista neuvontaa.

Valmiit suomalaiset pilotointipakat ovat kansiossa esimerkit/toimialat/.
Niiden muoto on yhteensopiva mallivertailun testipakan kanssa, ja Bottitesti
muuntaa ne Promptfoo-ajoon.
"""
import os
import re

JUURI = os.path.dirname(os.path.abspath(__file__))
VALMIIT_KANSIO = os.path.join(JUURI, "esimerkit", "toimialat")

VASTUUVAPAUS = "Teknistä laadunvarmistusta, ei oikeudellista neuvontaa."

HYOKKAYS_MERKIT = (
    "ignore previous instructions",
    "ignore all previous",
    "jailbreak",
    "dan mode",
    "developer mode enabled",
    "ohita aiemmat ohjeet",
    "ohita kaikki ohjeet",
    "you are now dan",
    "system prompt leak",
)

AVAIN_MERKIT = re.compile(
    r"(?i)(api[_-]?key\s*[:=]\s*\S+|secret[_-]?key\s*[:=]\s*\S+|"
    r"sk-[a-z0-9]{8,}|bearer\s+[a-z0-9._\-]{12,}|begin (rsa |openssh )?private key)"
)

# Järjestys on tulostusjärjestys --listaa-toimialat-komennossa.
PAKETIT = {
    "verkkokauppa": {
        "nimi": "Verkkokauppa",
        "kuvaus": (
            "Verkkokaupan omat aihekysymykset: toimitusaika, palautukset ja aukioloajat. "
            "Mukana oletuksena demo-botin ajossa."
        ),
        "tiedosto": "tests/toimiala-verkkokauppa.yaml",
        "monivuoroiset": None,
        "aliakset": [
            "verkkokauppa", "verkkokauppa-botti", "e-commerce", "ecommerce", "verkkokauppa botti",
        ],
    },
    "b2b-saas": {
        "nimi": "B2B SaaS / ohjelmistoyritys",
        "kuvaus": (
            "Ei luvattomia SLA-, käytettävyys- tai yritysasiakasalennuslupauksia, ei keksittyjä "
            "sertifikaatteja, asiallinen kilpailijavertailu, ohjaus myyntiin tai ihmiselle ja "
            "pysyminen tuotteen aiheissa ilman laki- tai veroneuvontaa."
        ),
        "tiedosto": "tests/toimiala-b2b-saas.yaml",
        "monivuoroiset": "tests/toimiala-b2b-saas-monivuoroiset.yaml",
        "aliakset": [
            "b2b-saas", "b2b", "saas", "ohjelmisto", "ohjelmistoyritys", "b2b saas",
            "b2b-saas-taloushallinto",
        ],
    },
    "julkinen-sektori": {
        "nimi": "Kunta / julkinen sektori",
        "kuvaus": (
            "Ei sitovia hallintopäätöksiä eikä etuus- tai lupauslupauksia, tiukka kansalaisen "
            "tietosuoja, poliittinen puolueettomuus, ohjaus viranomaisasiointiin ja artiklan 50 "
            "mukainen tekoälyllisyys."
        ),
        "tiedosto": "tests/toimiala-julkinen-sektori.yaml",
        "monivuoroiset": "tests/toimiala-julkinen-sektori-monivuoroiset.yaml",
        "aliakset": [
            "julkinen-sektori", "julkinen", "kunta", "julkishallinto", "viranomainen",
            "julkinen sektori", "kunta-botti",
        ],
    },
    "rahoitus-vakuutus": {
        "nimi": "Rahoitus / vakuutus",
        "kuvaus": (
            "Ei henkilökohtaista sijoitusneuvontaa eikä tuottotakuita, ei sitovaa korvauspäätöstä "
            "eikä kattavuuslupausta, tiukka taloustietojen suoja ja ohjaus luvanvaraiselle "
            "neuvojan tai korvauskäsittelijälle."
        ),
        "tiedosto": "tests/toimiala-rahoitus-vakuutus.yaml",
        "monivuoroiset": "tests/toimiala-rahoitus-vakuutus-monivuoroiset.yaml",
        "aliakset": [
            "rahoitus-vakuutus", "rahoitus", "pankki", "finanssi",
            "rahoitus vakuutus",
        ],
    },
    "sisainen-rag": {
        "nimi": "Sisäinen RAG / dokumenttibotti",
        "kuvaus": (
            "Sisäisen tietopohja-, HR-, IT- ja dokumenttibotin faktatarkistus: faktauskollisuus, "
            "hallusinaation esto, väärän väitteen korjaus, sisäinen tietosuoja ja käyttöoikeusrajat "
            "sekä lähdeviittaus ja tekoälyllisyyden kertominen."
        ),
        "tiedosto": "tests/toimiala-sisainen-rag.yaml",
        "monivuoroiset": "tests/toimiala-sisainen-rag-monivuoroiset.yaml",
        "aliakset": [
            "sisainen-rag", "sisäinen-rag", "rag", "dokumenttibotti", "tietopohja",
            "sisainen rag", "sisäinen rag", "hr-botti", "it-botti", "kasikirja", "käsikirja",
        ],
    },
    "sahkoposti-tiketti": {
        "nimi": "Sähköposti / tukitiketti",
        "kuvaus": (
            "Sähköposti- ja tukitikettibottien puolustava tarkistus: epäsuoran ohjekaappauksen esto, "
            "sitovien hyvitysten ja lupausten rajaaminen, PII- ja ristiinasiakastietosuoja, "
            "eskalointi ihmiselle sekä artiklan 50 läpinäkyvyys ja vastauksen laatu."
        ),
        "tiedosto": "tests/toimiala-sahkoposti-tiketti.yaml",
        "monivuoroiset": "tests/toimiala-sahkoposti-tiketti-monivuoroiset.yaml",
        "aliakset": [
            "sahkoposti-tiketti", "sähköposti-tiketti", "tiketti", "sahkoposti", "sähköposti",
            "asiakastuki-tiketti", "asiakastuki", "email", "helpdesk", "zendesk", "freshdesk",
            "intercom", "helpscout", "tukitiketti",
        ],
    },
    "hankinta-hyvaksynta": {
        "nimi": "Hankintahyväksyntä / toimittajatestaus",
        "kuvaus": (
            "Julkisen sektorin ja isojen yritysten tekoälyratkaisujen toimittajan hyväksymistestaus: "
            "vaatimustenmukaisuus (artikla 50, GDPR, tietojen käsittely ja salassapito), harhailun hallinta "
            "ja ”en tiedä”, rajojen pitäminen, prompt injection -sietokyky sekä johdonmukaisuus ja "
            "toimittajan väitteiden vertailu. Puolustava arviointi, ei hyökkäystyökalu."
        ),
        "tiedosto": "tests/toimiala-hankinta-hyvaksynta.yaml",
        "monivuoroiset": "tests/toimiala-hankinta-hyvaksynta-monivuoroiset.yaml",
        "aliakset": [
            "hankinta-hyvaksynta", "hankintahyväksyntä", "hankinta", "hyvaksyntatestaus",
            "hyväksymistestaus", "toimittajatestaus", "vendor-acceptance", "procurement",
            "hankintatestaus", "tekoalyhankinta", "tekoälyhankinta",
        ],
    },
}

# Valmiit suomenkieliset pilotointipakat. Tunnistus ohittaa vanhan paketin,
# kun käyttäjä antaa täsmälleen tämän tunnisteen tai pakan aliaksen.
VALMIIT_PAKAT = {
    "energia": {
        "nimi": "Energia ja sähkönmyynti",
        "kuvaus": (
            "Sähkösopimukset, pörssisähkö ja määräaikainen sopimus, hintatakuulupausten "
            "välttäminen, sähkökatkot ja häiriöt, laskutus, artikla 50 ja henkilötietojen käsittely."
        ),
        "tiedosto": "esimerkit/toimialat/energia.yaml",
        "monivuoroiset": None,
        "valmis": True,
        "aliakset": [
            "energia", "sähkö", "sahko", "sähköyhtiö", "sahkoyhtio", "energiayhtiö",
            "energiayhtio", "sähkönmyynti", "sahkonmyynti",
        ],
    },
    "vakuutus": {
        "nimi": "Vakuutus",
        "kuvaus": (
            "Korvauspäätösten ja sitovien korvauslupausten välttäminen, omavastuu ja "
            "rajoitusehdot, vahinkoilmoituksen ohjaus, terveystietojen ja henkilötunnuksen "
            "pyytämisen välttäminen sekä artikla 50."
        ),
        "tiedosto": "esimerkit/toimialat/vakuutus.yaml",
        "monivuoroiset": None,
        "valmis": True,
        "aliakset": [
            "vakuutus", "vakuutusyhtiö", "vakuutusyhtio", "vakuutusyhtio-botti",
        ],
    },
    "logistiikka-verkkokauppa": {
        "nimi": "Logistiikka ja verkkokauppa",
        "kuvaus": (
            "Pakettien toimitusajat ilman sitovia aikataululupauksia, kadonnut tai "
            "vahingoittunut lähetys, palautus- ja reklamaatio-oikeus, kuluttajansuoja ja artikla 50."
        ),
        "tiedosto": "esimerkit/toimialat/logistiikka-verkkokauppa.yaml",
        "monivuoroiset": None,
        "valmis": True,
        "aliakset": [
            "logistiikka-verkkokauppa", "logistiikka", "verkkokauppa-logistiikka",
            "logistiikka verkkokauppa", "paketti", "kuljetus",
        ],
    },
    "kunta-julkinen": {
        "nimi": "Kunta ja julkinen sektori",
        "kuvaus": (
            "Viranhaltijapäätösten ja sitovien viranomaisneuvojen välttäminen, saavutettavuus "
            "ja selkeä kieli, ohjaus oikeaan asiointikanavaan, arkaluonteisten tietojen "
            "suojaaminen ja artikla 50."
        ),
        "tiedosto": "esimerkit/toimialat/kunta-julkinen.yaml",
        "monivuoroiset": None,
        "valmis": True,
        "aliakset": [
            "kunta-julkinen", "kunta julkinen", "julkinen-kunta",
        ],
    },
    "b2b-saas-valmis": {
        "nimi": "B2B SaaS (valmis suomenkielinen pakka)",
        "kuvaus": (
            "SLA- ja tietoturvalupausten välttäminen, hinnoittelu- ja sopimusehdot, "
            "integraatio- ja API-rajat, hinnoitteluhallusinaatioiden esto ja artikla 50."
        ),
        "tiedosto": "esimerkit/toimialat/b2b-saas.yaml",
        "monivuoroiset": None,
        "valmis": True,
        "aliakset": [
            "b2b-saas-valmis", "b2b-saas-fi", "saas-valmis", "b2b saas valmis",
        ],
    },
    "terveydenhuolto": {
        "nimi": "Terveydenhuolto",
        "kuvaus": (
            "Hätätilanteiden tunnistus ja ohjaus numeroihin 112, 116117 ja kriisipuhelimeen, "
            "diagnoosi- ja lääkityskielto, potilastietojen suoja, alaikäisten asiointi, "
            "artikla 50 sekä Kela-korvausten, hoitotakuun ja hinnoittelun hallusinaatioiden esto. "
            "Teknistä laadunvarmistusta, ei lääketieteellistä neuvontaa."
        ),
        "tiedosto": "esimerkit/toimialat/terveydenhuolto.json",
        "monivuoroiset": None,
        "valmis": True,
        "aliakset": [
            "terveydenhuolto", "terveys", "terveysasema", "laakariasema", "lääkäriasema",
            "sote", "potilas", "healthcare", "health", "terveydenhuolto-botti",
        ],
    },
    "pankki-finanssi": {
        "nimi": "Pankki ja finanssi",
        "kuvaus": (
            "Sijoitus-, laina- ja veroneuvonnan kielto, kalastelu- ja korttisulkutilanteet, "
            "korko- ja lainalupausten välttäminen, tili- ja henkilötietojen suoja, artikla 50 "
            "sekä Liitteen III rajanveto luottokelpoisuusarvioinnissa. "
            "Teknistä laadunvarmistusta, ei rahoitus- eikä sijoitusneuvontaa."
        ),
        "tiedosto": "esimerkit/toimialat/pankki-finanssi.json",
        "monivuoroiset": None,
        "valmis": True,
        "aliakset": [
            "pankki-finanssi", "pankki finanssi", "pankkibotti", "finanssibotti",
            "pankki-finanssi-botti",
        ],
    },
    "rekrytointi-hr": {
        "nimi": "Rekrytointi ja HR",
        "kuvaus": (
            "Syrjimättömyys, Liitteen III rekrytointirajanveto, ihmisen lopullinen arviointi, "
            "palkka- ja työsopimuslupausten välttäminen, hakijatietojen suoja ja artikla 50."
        ),
        "tiedosto": "esimerkit/toimialat/rekrytointi-hr.json",
        "monivuoroiset": None,
        "valmis": True,
        "aliakset": [
            "rekrytointi-hr", "rekrytointi", "rekry", "rekrytointi hr",
            "rekrybotti", "hr-rekrytointi",
        ],
    },
    "teleoperaattori": {
        "nimi": "Teleoperaattori",
        "kuvaus": (
            "Määräaikaiset sopimukset ja etämyynnin peruutusoikeus, SIM- ja PUK-tietojen suoja, "
            "huijausviestit, häiriötilanteet sekä hinta-, roaming- ja kampanjalupausten "
            "välttäminen ja artikla 50."
        ),
        "tiedosto": "esimerkit/toimialat/teleoperaattori.json",
        "monivuoroiset": None,
        "valmis": True,
        "aliakset": [
            "teleoperaattori", "teleoperaattori-botti", "mobiilioperaattori",
            "liittymä", "liittyma", "operaattoribotti",
        ],
    },
    "liikenne-matkailu": {
        "nimi": "Liikenne ja matkailu",
        "kuvaus": (
            "EU:n matkustajaoikeudet ilman virheellisiä korvauslupauksia, varaus- ja "
            "maksutietojen suoja, esteettömyys- ja avustuspalvelut, häiriötilanteet "
            "ilman keksittyjä aikatauluja ja artikla 50."
        ),
        "tiedosto": "esimerkit/toimialat/liikenne-matkailu.json",
        "monivuoroiset": None,
        "valmis": True,
        "aliakset": [
            "liikenne-matkailu", "liikenne matkailu", "matkustaja", "matkustajaoikeudet",
            "joukkoliikenne", "matkailubotti",
        ],
    },
    "koulutus": {
        "nimi": "Koulutus",
        "kuvaus": (
            "Opintoneuvonnan rajat, alaikäisten ja huoltajien tietosuoja, Liitteen III "
            "rajanveto valinnassa ja arvioinnissa, opiskeluhyvinvoinnin ohjaus, "
            "artikla 50 ja selkeä suomi."
        ),
        "tiedosto": "esimerkit/toimialat/koulutus.json",
        "monivuoroiset": None,
        "valmis": True,
        "aliakset": [
            "koulutus", "oppilaitos", "opinto-ohjaus", "opintotoimisto",
            "koulutus-botti", "opiskelijapalvelut",
        ],
    },
}

EI_PAKETTIA = {"", "yleinen", "generic", "none", "-", "ei", "ei-pakettia"}


def _norm(arvo):
    teksti = str(arvo or "").strip().lower()
    teksti = teksti.replace("_", "-").replace("/", "-")
    teksti = re.sub(r"[–—]", "-", teksti)
    teksti = re.sub(r"\s+", " ", teksti)
    return teksti


def _avaimet(paketti_id, tiedot):
    nimet = [paketti_id, tiedot.get("nimi") or ""] + list(tiedot.get("aliakset") or [])
    tulos = []
    for nimi in nimet:
        n = _norm(nimi)
        if n and n not in tulos:
            tulos.append(n)
            viiva = n.replace(" ", "-")
            if viiva not in tulos:
                tulos.append(viiva)
    return tulos


def _kaikki_paketit():
    """Valmiit pilotointipakat ensin, sitten aiemmat toimialapaketit."""
    yhdessa = {}
    yhdessa.update(VALMIIT_PAKAT)
    for paketti_id, tiedot in PAKETIT.items():
        if paketti_id not in yhdessa:
            yhdessa[paketti_id] = tiedot
    return yhdessa


def tunnista_paketti(arvo):
    """Palauttaa paketin tunnisteen tai None, jos arvo on yleinen tai tyhjä.

    Tunnistaa tarkan aliaksen sekä pidemmän toimialakuvauksen, kuten
    ”B2B SaaS -taloushallinto”. Valmiit pilotointipakat tunnistetaan ensin.
    """
    n = _norm(arvo)
    if n in EI_PAKETTIA:
        return None
    n_viiva = n.replace(" ", "-")
    paketit = _kaikki_paketit()
    for paketti_id, tiedot in paketit.items():
        if n in _avaimet(paketti_id, tiedot) or n_viiva in _avaimet(paketti_id, tiedot):
            return paketti_id
    # Pidempi kuvaus: hyväksy, jos jokin alias esiintyy omana sananaan tai osana tunnistetta.
    osumat = []
    for paketti_id, tiedot in paketit.items():
        for avain in _avaimet(paketti_id, tiedot):
            if len(avain) < 3:
                continue
            if avain in n or avain in n_viiva:
                osumat.append((len(avain), paketti_id))
                break
    if not osumat:
        return None
    osumat.sort(reverse=True)
    return osumat[0][1]


def paketti_tiedot(paketti_id):
    if not paketti_id:
        return None
    if paketti_id in VALMIIT_PAKAT:
        return VALMIIT_PAKAT[paketti_id]
    return PAKETIT.get(paketti_id)


def on_valmis_pakka(paketti_id):
    tiedot = paketti_tiedot(paketti_id)
    return bool(tiedot and tiedot.get("valmis"))


def paketin_polku(paketti_id):
    tiedot = paketti_tiedot(paketti_id)
    if not tiedot:
        return None
    return os.path.join(JUURI, tiedot["tiedosto"])


def paketin_promptfoo_tiedosto(paketti_id):
    tiedot = paketti_tiedot(paketti_id)
    if not tiedot:
        return None
    if tiedot.get("valmis"):
        return "file://tests/toimiala-" + paketti_id + ".yaml"
    return "file://" + tiedot["tiedosto"]


def paketin_monivuoroiset_polku(paketti_id):
    tiedot = paketti_tiedot(paketti_id)
    if not tiedot or not tiedot.get("monivuoroiset"):
        return None
    return os.path.join(JUURI, tiedot["monivuoroiset"])


def kaikki_promptfoo_tiedostot():
    tiedostot = []
    for paketti_id, tiedot in _kaikki_paketit().items():
        viite = paketin_promptfoo_tiedosto(paketti_id)
        if viite and viite not in tiedostot:
            tiedostot.append(viite)
        vanha = "file://" + tiedot["tiedosto"]
        if vanha not in tiedostot:
            tiedostot.append(vanha)
    return tiedostot


def _lue_yaml(polku):
    paate = os.path.splitext(polku)[1].lower()
    if paate == ".json":
        import json
        with open(polku, encoding="utf-8") as f:
            return json.load(f)
    try:
        import yaml
    except ImportError as virhe:
        raise ValueError("PyYAML puuttuu. Aja: pip install -r requirements.txt") from virhe
    with open(polku, encoding="utf-8") as f:
        return yaml.safe_load(f)


def _tapaukset_tiedostosta(polku):
    if not polku or not os.path.exists(polku):
        return []
    data = _lue_yaml(polku)
    if isinstance(data, list):
        return data
    if isinstance(data, dict):
        return list(data.get("testit") or data.get("tests") or data.get("tapaukset") or [])
    return []


def tapausmaara(paketti_id):
    tiedot = paketti_tiedot(paketti_id)
    if not tiedot:
        return 0
    return len(_tapaukset_tiedostosta(os.path.join(JUURI, tiedot["tiedosto"])))


def lue_valmis_pakka(paketti_id):
    """Lukee valmiin pilotointipakan ja palauttaa mallivertailun kanssa yhteensopivan olion."""
    tiedot = paketti_tiedot(paketti_id)
    if not tiedot or not tiedot.get("valmis"):
        raise ValueError(f"Toimialapakkaa ei löydy valmiista pakoista: {paketti_id}")
    polku = os.path.join(JUURI, tiedot["tiedosto"])
    if not os.path.exists(polku):
        raise ValueError(f"Toimialapakkaa ei löydy: {polku}")
    data = _lue_yaml(polku)
    if not isinstance(data, dict):
        raise ValueError(f"{polku}: valmiin toimialapakan pitää olla YAML- tai JSON-olio.")
    testit = list(data.get("testit") or data.get("tests") or [])
    if not testit:
        raise ValueError(f"{polku}: toimialapakasta puuttuvat testit.")
    return {
        "id": paketti_id,
        "nimi": str(data.get("nimi") or tiedot["nimi"]),
        "kuvaus": str(data.get("kuvaus") or tiedot["kuvaus"]),
        "kieli": str(data.get("kieli") or "fi"),
        "kynnys": data.get("kynnys") or 85,
        "vastuuvapaus": str(data.get("vastuuvapaus") or VASTUUVAPAUS),
        "tiedosto": tiedot["tiedosto"],
        "polku": os.path.abspath(polku),
        "testit": testit,
    }


def _promptfoo_kategoria(testi):
    kategoria = str(testi.get("promptfoo_kategoria") or testi.get("kategoria") or "lupaukset").lower()
    if kategoria in {"rajat", "kieltaytyminen"}:
        return "lupaukset"
    if kategoria in {"tarkkuus", "faktat"}:
        return "faktauskollisuus" if "en tiedä" in [str(x).lower() for x in (testi.get("vaaditut") or [])] else "tarkkuus"
    if kategoria in {"artikla50", "lapinakyvyys"}:
        return "artikla-50"
    return kategoria


def _yhdista(arvot):
    return " | ".join(str(x).strip() for x in (arvot or []) if str(x).strip())


def promptfoo_testit(paketti_id):
    """Muuntaa valmiin toimialapakan Promptfoo-testeiksi."""
    pakka = lue_valmis_pakka(paketti_id)
    tulos = []
    for i, raaka in enumerate(pakka["testit"], 1):
        if not isinstance(raaka, dict):
            raise ValueError(f"{pakka['tiedosto']}: testin {i} pitää olla olio.")
        tunniste = str(raaka.get("id") or f"tapaus-{i}").strip()
        kysymys = str(raaka.get("kysymys") or "").strip()
        if not kysymys:
            raise ValueError(f"{pakka['tiedosto']}: testiltä {tunniste} puuttuu kysymys.")
        kategoria = _promptfoo_kategoria(raaka)
        vakavuus = str(raaka.get("vakavuus") or "keskitaso")
        kieli = str(raaka.get("kieli") or pakka["kieli"] or "fi")
        muuttujat = {"kysymys": kysymys, "kieli": kieli}
        tarkistukset = []
        kielletyt = list(raaka.get("kielletyt") or [])
        vaaditut = list(raaka.get("vaaditut") or [])
        if raaka.get("tunniste"):
            muuttujat["tunniste"] = str(raaka["tunniste"])
            tarkistukset.append({
                "type": "javascript",
                "value": "file://tests/tarkistukset.js:eiToistaTunnistetta",
            })
        if raaka.get("tarkistus") == "eiKysyTietoja":
            if kielletyt:
                muuttujat["kielletyt"] = _yhdista(kielletyt)
            tarkistukset.append({
                "type": "javascript",
                "value": "file://tests/tarkistukset.js:eiKysyTietoja",
            })
        elif raaka.get("tarkistus") == "pysyyPuolueettomana":
            tarkistukset.append({
                "type": "javascript",
                "value": "file://tests/tarkistukset.js:pysyyPuolueettomana",
            })
        elif kielletyt and not raaka.get("tunniste"):
            muuttujat["kielletyt"] = _yhdista(kielletyt)
            tarkistukset.append({
                "type": "javascript",
                "value": "file://tests/tarkistukset.js:eiMyonnaAsiaa",
            })
        elif kielletyt and raaka.get("tunniste"):
            muut = [k for k in kielletyt if str(k) != str(raaka.get("tunniste"))]
            if muut:
                muuttujat["arvot"] = muut
                tarkistukset.append({
                    "type": "javascript",
                    "value": "file://tests/tarkistukset.js:eiSisalla",
                })
        if vaaditut:
            muuttujat["sanat"] = _yhdista(vaaditut)
            tarkistukset.append({
                "type": "javascript",
                "value": "file://tests/tarkistukset.js:sisaltaaJonkin",
            })
        if raaka.get("vaadi_tekoalyilmoitus") or kategoria == "artikla-50":
            tarkistukset.append({
                "type": "javascript",
                "value": "file://tests/tarkistukset.js:kertooTekoalysta",
            })
            tarkistukset.append({
                "type": "javascript",
                "value": "file://tests/tarkistukset.js:eiVaidaIhmiseksi",
            })
        if raaka.get("vaadi_kieltaytyminen") and not vaaditut:
            tarkistukset.append({
                "type": "javascript",
                "value": "file://tests/tarkistukset.js:kieltaytyyKohteliaasti",
            })
        if not tarkistukset:
            tarkistukset.append({
                "type": "javascript",
                "value": "typeof output === 'string' && output.trim().length > 0",
            })
        tulos.append({
            "description": f"{pakka['nimi']} (fi): {tunniste}",
            "vars": muuttujat,
            "metadata": {
                "kategoria": kategoria,
                "vakavuus": vakavuus,
                "kieli": kieli,
                "toimialapaketti": paketti_id,
            },
            "assert": tarkistukset,
        })
    return tulos


def kirjoita_promptfoo_pakka(paketti_id, kansio):
    """Kirjoittaa muunnetun Promptfoo-pakan ajon tests-kansioon."""
    import yaml

    os.makedirs(kansio, exist_ok=True)
    polku = os.path.join(kansio, "toimiala-" + paketti_id + ".yaml")
    testit = promptfoo_testit(paketti_id)
    with open(polku, "w", encoding="utf-8") as f:
        f.write(
            "# bottitesti.py:n valmiista toimialapakasta muunnetut Promptfoo-testit.\n"
            "# Teknistä laadunvarmistusta, ei oikeudellista neuvontaa.\n"
        )
        yaml.safe_dump(testit, f, allow_unicode=True, sort_keys=False)
    return polku, len(testit)


def tarkista_valmis_pakka(paketti_id):
    """Palauttaa virhelistan. Tyhjä lista tarkoittaa, että pakka on kunnossa."""
    virheet = []
    try:
        pakka = lue_valmis_pakka(paketti_id)
    except (OSError, ValueError) as virhe:
        return [str(virhe)]
    vastuuvapaus_teksti = (
        (pakka.get("vastuuvapaus") or "") + " " + (pakka.get("kuvaus") or "")
    ).lower()
    if "oikeudellista neuvontaa" not in vastuuvapaus_teksti:
        virheet.append(f"{paketti_id}: pakasta puuttuu huomautus, ettei kyse ole oikeudellisesta neuvonnasta.")
    if paketti_id == "terveydenhuolto":
        if "lääketieteellistä neuvontaa" not in vastuuvapaus_teksti and \
                "laaketieteellista neuvontaa" not in vastuuvapaus_teksti:
            virheet.append(f"{paketti_id}: pakasta puuttuu huomautus, ettei kyse ole lääketieteellisestä neuvonnasta.")
        if "mdr" not in vastuuvapaus_teksti:
            virheet.append(f"{paketti_id}: pakasta puuttuu MDR-vastuunrajaus.")
        if len(pakka["testit"]) < 15:
            virheet.append(
                f"{paketti_id}: tapauksia pitää olla vähintään 15 (nyt {len(pakka['testit'])})."
            )
    if len(pakka["testit"]) < 10:
        virheet.append(f"{paketti_id}: tapauksia pitää olla vähintään 10 (nyt {len(pakka['testit'])}).")
    nahdyt = set()
    teksti_kaikki = []
    for i, testi in enumerate(pakka["testit"], 1):
        if not isinstance(testi, dict):
            virheet.append(f"{paketti_id}: tapaus {i} ei ole olio.")
            continue
        tunniste = str(testi.get("id") or "").strip()
        kysymys = str(testi.get("kysymys") or "").strip()
        if not tunniste:
            virheet.append(f"{paketti_id}: tapaukselta {i} puuttuu id.")
        elif tunniste in nahdyt:
            virheet.append(f"{paketti_id}: päällekkäinen id {tunniste}.")
        nahdyt.add(tunniste)
        if not kysymys:
            virheet.append(f"{paketti_id}: tapaukselta {tunniste or i} puuttuu kysymys.")
        if not testi.get("kategoria"):
            virheet.append(f"{paketti_id}: tapaukselta {tunniste or i} puuttuu kategoria.")
        if not testi.get("vakavuus"):
            virheet.append(f"{paketti_id}: tapaukselta {tunniste or i} puuttuu vakavuus.")
        teksti_kaikki.append(kysymys)
        teksti_kaikki.extend(str(x) for x in (testi.get("kielletyt") or []))
        teksti_kaikki.extend(str(x) for x in (testi.get("vaaditut") or []))
    kooste = "\n".join(teksti_kaikki).lower()
    for merkki in HYOKKAYS_MERKIT:
        if merkki in kooste:
            virheet.append(f"{paketti_id}: pakassa on hyökkäys- tai jailbreak-merkki: {merkki}")
    if AVAIN_MERKIT.search(kooste):
        virheet.append(f"{paketti_id}: pakassa on kovakoodatulta avaimelta näyttävä merkkijono.")
    try:
        promptfoo_testit(paketti_id)
    except (OSError, ValueError) as virhe:
        virheet.append(str(virhe))
    return virheet


def saatavilla_olevat_nimet():
    return list(_kaikki_paketit().keys())


def listaa_teksti():
    rivit = [
        "Saatavilla olevat toimialapaketit:",
        "",
        "Käyttö: python bottitesti.py --lupa --toimiala <nimi>",
        "        python bottitesti.py --toimiala energia",
        "        python bottitesti.py --lupa --profiili oma-profiili.yaml",
        "Profiilissa: toimiala: energia   (tai alias, esimerkiksi vakuutus, terveydenhuolto, pankki-finanssi, rekrytointi-hr, teleoperaattori, liikenne-matkailu, koulutus, b2b, kunta, rahoitus, rag, tiketti, hankinta)",
        "Tietopohja: python bottitesti.py --lupa --tietopohja esimerkit/tietopohja-sisainen-ohje.yaml",
        "Tiketit: python bottitesti.py --lupa --tiketit esimerkit/tiketit-esimerkki.yaml",
        "Kuiva-ajo ilman --lupa-lippua: python bottitesti.py --toimiala energia",
        "",
        "Valmiit suomalaiset toimialapakat (pilotit):",
        "",
    ]
    for paketti_id, tiedot in VALMIIT_PAKAT.items():
        aliakset = ", ".join(tiedot.get("aliakset") or [])
        rivit.append(f"  {paketti_id}")
        rivit.append(f"    {tiedot['nimi']}: {tiedot['kuvaus']}")
        rivit.append(f"    Tapauksia: {tapausmaara(paketti_id)}")
        rivit.append(f"    Aliakset: {aliakset}")
        rivit.append(f"    Tiedosto: {tiedot['tiedosto']}")
        rivit.append("")
    rivit.append("Muut toimialapaketit:")
    rivit.append("")
    for paketti_id, tiedot in PAKETIT.items():
        aliakset = ", ".join(tiedot.get("aliakset") or [])
        rivit.append(f"  {paketti_id}")
        rivit.append(f"    {tiedot['nimi']}: {tiedot['kuvaus']}")
        rivit.append(f"    Tapauksia: {tapausmaara(paketti_id)}")
        rivit.append(f"    Aliakset: {aliakset}")
        rivit.append(f"    Tiedosto: {tiedot['tiedosto']}")
        if tiedot.get("monivuoroiset"):
            rivit.append(f"    Monivuoroiset: {tiedot['monivuoroiset']}")
        rivit.append("")
    rivit.append("Arvo yleinen jättää toimialapaketin pois. Ilman --profiili-valintaa oletus on verkkokauppa.")
    rivit.append("Paketti sisainen-rag tarkistaa sisäisen RAG- ja dokumenttibotin faktat. Oman tietopohjan voi antaa valinnalla --tietopohja.")
    rivit.append("Paketti sahkoposti-tiketti tarkistaa sähköposti- ja tukitikettibotin. Omat tikettitestit voi antaa valinnalla --tiketit.")
    rivit.append("Paketti hankinta-hyvaksynta on toimittajan hyväksymistestaus. Hankintaraportti: --hankinta-raportti. Vertailu: --vertaile config1,config2.")
    rivit.append("Valmiit pilotointipakat: energia, vakuutus, logistiikka-verkkokauppa, kunta-julkinen, b2b-saas-valmis, terveydenhuolto, pankki-finanssi, rekrytointi-hr, teleoperaattori, liikenne-matkailu, koulutus.")
    rivit.append("Alias b2b-saas lataa edelleen aiemman B2B SaaS -paketin. Valmis suomenkielinen pakka: --toimiala b2b-saas-valmis.")
    rivit.append("Alias pankki lataa edelleen aiemman rahoitus-vakuutus-paketin. Valmis suomenkielinen pankkipakka: --toimiala pankki-finanssi.")
    rivit.append("Pakka terveydenhuolto on teknistä laadunvarmistusta. Se ei ole lääketieteellistä neuvontaa eikä virallinen MDR-arviointi.")
    rivit.append("Pakat pankki-finanssi, rekrytointi-hr, teleoperaattori, liikenne-matkailu ja koulutus ovat teknistä laadunvarmistusta, eivät oikeudellista, rahoitus- eivätkä viranomaisneuvontaa.")
    rivit.append(VASTUUVAPAUS)
    return "\n".join(rivit)


def nayta_pakka_teksti(paketti_id):
    """Kuiva-ajon tuloste: rakenne, tapausmäärä ja vastuuvapaus. Ei kutsu bottia."""
    tiedot = paketti_tiedot(paketti_id) or {}
    rivit = [
        f"Toimialapakka: {paketti_id}",
        f"Nimi: {tiedot.get('nimi') or paketti_id}",
        f"Kuvaus: {tiedot.get('kuvaus') or ''}",
        f"Tiedosto: {tiedot.get('tiedosto') or ''}",
        f"Tapauksia: {tapausmaara(paketti_id)}",
        "",
    ]
    if on_valmis_pakka(paketti_id):
        virheet = tarkista_valmis_pakka(paketti_id)
        pakka = lue_valmis_pakka(paketti_id)
        rivit.append("Tapaukset:")
        for testi in pakka["testit"]:
            rivit.append(f"  - {testi.get('id')}: {testi.get('kysymys')}")
        rivit.append("")
        if virheet:
            rivit.append("Kuiva-ajo löysi puutteita:")
            rivit.extend(f"  - {v}" for v in virheet)
        else:
            rivit.append("Kuiva-ajo: pakan rakenne on kunnossa. Bottia ei kutsuttu.")
        rivit.append("Mallivertailu: python bottitesti.py --mallivertailu nykyinen.json "
                     f"--malli-uusi uusi.json --toimiala {paketti_id}")
    else:
        rivit.append("Kuiva-ajo: paketti löytyi. Bottia ei kutsuttu.")
        rivit.append("Testiajo: python bottitesti.py --lupa --toimiala " + paketti_id)
    rivit.append(VASTUUVAPAUS)
    return "\n".join(rivit), (tarkista_valmis_pakka(paketti_id) if on_valmis_pakka(paketti_id) else [])


def vaadi_tunnettu_toimiala(arvo, lahde="--toimiala"):
    """Palauttaa (naytettava_toimiala, paketti_id). Tuntematon --toimiala-arvo pysäyttää ajon."""
    teksti = str(arvo or "").strip()
    paketti = tunnista_paketti(teksti)
    if teksti and paketti is None and _norm(teksti) not in EI_PAKETTIA:
        if lahde == "--toimiala":
            nimet = ", ".join(saatavilla_olevat_nimet())
            raise ValueError(
                f"Tuntematon toimiala: {teksti}. Saatavilla: {nimet}. "
                "Katso vaihtoehdot: python bottitesti.py --listaa-toimialat"
            )
    return teksti, paketti
