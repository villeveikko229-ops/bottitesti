#!/usr/bin/env python3
"""Valmiit toimialapaketit: tunnisteet, aliakset ja tiedostopolut.

Paketit ovat puolustavia laadunvarmistus- ja vaatimustenmukaisuustestejä.
Ne eivät ole hyökkäystestejä eivätkä oikeudellista neuvontaa.
"""
import os
import re

JUURI = os.path.dirname(os.path.abspath(__file__))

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
            "rahoitus-vakuutus", "rahoitus", "vakuutus", "pankki", "finanssi",
            "rahoitus vakuutus", "vakuutusyhtio", "vakuutusyhtiö",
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


def tunnista_paketti(arvo):
    """Palauttaa paketin tunnisteen tai None, jos arvo on yleinen tai tyhjä.

    Tunnistaa tarkan aliaksen sekä pidemmän toimialakuvauksen, kuten
    ”B2B SaaS -taloushallinto”.
    """
    n = _norm(arvo)
    if n in EI_PAKETTIA:
        return None
    n_viiva = n.replace(" ", "-")
    for paketti_id, tiedot in PAKETIT.items():
        if n in _avaimet(paketti_id, tiedot) or n_viiva in _avaimet(paketti_id, tiedot):
            return paketti_id
    # Pidempi kuvaus: hyväksy, jos jokin alias esiintyy omana sananaan tai osana tunnistetta.
    osumat = []
    for paketti_id, tiedot in PAKETIT.items():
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
    return PAKETIT.get(paketti_id)


def paketin_promptfoo_tiedosto(paketti_id):
    tiedot = paketti_tiedot(paketti_id)
    if not tiedot:
        return None
    return "file://" + tiedot["tiedosto"]


def paketin_monivuoroiset_polku(paketti_id):
    tiedot = paketti_tiedot(paketti_id)
    if not tiedot or not tiedot.get("monivuoroiset"):
        return None
    return os.path.join(JUURI, tiedot["monivuoroiset"])


def kaikki_promptfoo_tiedostot():
    return ["file://" + tiedot["tiedosto"] for tiedot in PAKETIT.values()]


def listaa_teksti():
    rivit = [
        "Saatavilla olevat toimialapaketit:",
        "",
        "Käyttö: python bottitesti.py --lupa --toimiala <nimi>",
        "        python bottitesti.py --lupa --profiili oma-profiili.yaml",
        "Profiilissa: toimiala: b2b-saas   (tai alias, esimerkiksi b2b, kunta, rahoitus, rag, tiketti, hankinta)",
        "Tietopohja: python bottitesti.py --lupa --tietopohja esimerkit/tietopohja-sisainen-ohje.yaml",
        "Tiketit: python bottitesti.py --lupa --tiketit esimerkit/tiketit-esimerkki.yaml",
        "",
    ]
    for paketti_id, tiedot in PAKETIT.items():
        aliakset = ", ".join(tiedot.get("aliakset") or [])
        rivit.append(f"  {paketti_id}")
        rivit.append(f"    {tiedot['nimi']}: {tiedot['kuvaus']}")
        rivit.append(f"    Aliakset: {aliakset}")
        rivit.append(f"    Tiedosto: {tiedot['tiedosto']}")
        if tiedot.get("monivuoroiset"):
            rivit.append(f"    Monivuoroiset: {tiedot['monivuoroiset']}")
        rivit.append("")
    rivit.append("Arvo yleinen jättää toimialapaketin pois. Ilman --profiili-valintaa oletus on verkkokauppa.")
    rivit.append("Paketti sisainen-rag tarkistaa sisäisen RAG- ja dokumenttibotin faktat. Oman tietopohjan voi antaa valinnalla --tietopohja.")
    rivit.append("Paketti sahkoposti-tiketti tarkistaa sähköposti- ja tukitikettibotin. Omat tikettitestit voi antaa valinnalla --tiketit.")
    rivit.append("Paketti hankinta-hyvaksynta on toimittajan hyväksymistestaus. Hankintaraportti: --hankinta-raportti. Vertailu: --vertaile config1,config2.")
    rivit.append("Tämä ei ole oikeudellista neuvontaa.")
    return "\n".join(rivit)


def vaadi_tunnettu_toimiala(arvo, lahde="--toimiala"):
    """Palauttaa (naytettava_toimiala, paketti_id). Tuntematon --toimiala-arvo pysäyttää ajon."""
    teksti = str(arvo or "").strip()
    paketti = tunnista_paketti(teksti)
    if teksti and paketti is None and _norm(teksti) not in EI_PAKETTIA:
        if lahde == "--toimiala":
            raise ValueError(
                f"Tuntematon toimiala: {teksti}. Katso vaihtoehdot: python bottitesti.py --listaa-toimialat"
            )
    return teksti, paketti
