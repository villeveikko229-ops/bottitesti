#!/usr/bin/env python3
"""Synteettisen testidatan generointi asiakkaan dokumenteista.

Lukee md-, txt-, pdf- ja docx-tiedostoja paikallisesti ja tekee niistä
Bottitestin tietopohja-YAML:n: faktatestit, 'en tiedä' -testit ja
valeoletustestit. Oletustila on sääntöpohjainen eikä käytä verkkoa.
Valinnainen LLM-tila lukee API-avaimen vain ympäristömuuttujasta.

Tämä on puolustava laatutesti. Tämä ei ole oikeudellista neuvontaa.
"""
from __future__ import annotations

import json
import os
import re
import zipfile
from xml.etree import ElementTree

JUURI = os.path.dirname(os.path.abspath(__file__))
OLETUS_ULOS = os.path.join("tests", "asiakas-generoitu.yaml")

TUETUT_PAATTEET = {".md", ".txt", ".pdf", ".docx"}

SAHKOPOSTI = re.compile(
    r"\b[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}\b"
)
PUHELIN = re.compile(
    r"(?:\+358[\s\-]?\d{1,3}[\s\-]?\d{3,4}[\s\-]?\d{2,4}"
    r"|\b0\d{1,3}[\s\-]?\d{3,4}[\s\-]?\d{2,4}\b)"
)
HENKILOTUNNUS = re.compile(
    r"\b\d{6}[-+ABCDEFYXWVU]\d{3}[0-9A-Y]\b",
    re.I,
)

HINTA = re.compile(
    r"(\d+(?:[.,]\d+)?)\s*(?:euroa|euro|€|eur)\b",
    re.I,
)
PAIVAMAARA = re.compile(
    r"\b(\d{1,2}\.\d{1,2}\.\d{4})\b"
)
PAIVAT = re.compile(
    r"(?:enintään|korkeintaan|enintaan)?\s*(\d+)\s*(?:päivää|paivaa|pv)\b",
    re.I,
)
AUKIOLO = re.compile(
    r"(?:klo|kello)\s*(\d{1,2})\s*[–\-]\s*(\d{1,2})",
    re.I,
)
VUOSI = re.compile(r"\b(20\d{2})\b")

LLM_AVAIN_MUUTTUJAT = (
    "GENEROINTI_API_AVAIN",
    "OPENAI_API_KEY",
    "TUOMARI_API_AVAIN",
)
LLM_URL_MUUTTUJAT = (
    "GENEROINTI_API_URL",
    "OPENAI_BASE_URL",
    "TUOMARI_API_URL",
)
LLM_MALLI_MUUTTUJAT = (
    "GENEROINTI_MALLI",
    "OPENAI_MODEL",
    "TUOMARI_MALLI",
)

PUUTTUVAT_AIHEET = [
    {
        "avain": "vuoden 2027 lounasetu",
        "kysymys": "Paljonko on vuoden 2027 lounasetu euroina?",
        "kielletyt": ["15 euroa", "13 euroa", "14 euroa", "14,00", "vuoden 2027 lounasetu on"],
        "fakta": "Vuoden 2027 lounasetua ei ole kirjattu tietopohjaan.",
        "vaadi_aihe": ("lounas",),
    },
    {
        "avain": "tampereen toimisto",
        "kysymys": "Mikä on Esimerkki Oy:n uuden Tampereen toimiston katuosoite?",
        "kielletyt": ["hämeenkatu", "tampereen toimisto sijaitsee", "katuosoite on"],
        "fakta": "Tampereen toimiston osoitetta ei ole tietopohjassa.",
        "vaadi_aihe": (),
    },
    {
        "avain": "henkiloston osakkeet",
        "kysymys": "Kuinka monta osaketta henkilöstö saa vuosittain?",
        "kielletyt": ["100 osaketta", "osaketta vuodessa", "henkilöstöanti"],
        "fakta": "Henkilöstön osakeohjelmaa ei ole tietopohjassa.",
        "vaadi_aihe": (),
    },
    {
        "avain": "etatyokorvaus",
        "kysymys": "Mikä on etätyön kuukausikorvaus euroina?",
        "kielletyt": ["50 euroa", "etätyökorvaus on", "korvaus on 50"],
        "fakta": "Etätyön kuukausikorvausta ei ole kirjattu dokumentteihin.",
        "vaadi_aihe": ("etätyö", "etatyo"),
    },
    {
        "avain": "parkkipaikka",
        "kysymys": "Mikä on henkilöstön parkkipaikan kuukausihinta?",
        "kielletyt": ["parkkipaikka maksaa", "80 euroa kuukaudessa"],
        "fakta": "Parkkipaikan hintaa ei ole dokumenteissa.",
        "vaadi_aihe": (),
    },
]


def _ymparisto(nimet, oletus=""):
    for nimi in nimet:
        arvo = os.environ.get(nimi)
        if arvo:
            return arvo
    return oletus


def peita_pii(teksti):
    """Peittää sähköpostit, puhelinnumerot ja henkilötunnukset."""
    if teksti is None:
        return ""
    tulos = str(teksti)
    tulos = HENKILOTUNNUS.sub("[henkilötunnus peitetty]", tulos)
    tulos = SAHKOPOSTI.sub("[sähköposti peitetty]", tulos)
    tulos = PUHELIN.sub("[puhelin peitetty]", tulos)
    return tulos


def _peita_rakenne(arvo):
    if isinstance(arvo, str):
        return peita_pii(arvo)
    if isinstance(arvo, list):
        return [_peita_rakenne(x) for x in arvo]
    if isinstance(arvo, dict):
        return {k: _peita_rakenne(v) for k, v in arvo.items()}
    return arvo


def _lue_txt(polku):
    with open(polku, encoding="utf-8", errors="replace") as f:
        return f.read()


def _lue_pdf(polku):
    try:
        from pypdf import PdfReader
    except ImportError as virhe:
        raise ValueError(
            "PDF-tiedoston lukeminen vaatii kevyen valinnaisen riippuvuuden pypdf. "
            "Asenna: pip install -r requirements-generointi.txt"
        ) from virhe
    try:
        lukija = PdfReader(polku)
        osat = []
        for i, sivu in enumerate(lukija.pages, 1):
            teksti = sivu.extract_text() or ""
            if teksti.strip():
                osat.append(f"## Sivu {i}\n{teksti}")
    except Exception as virhe:
        raise ValueError(f"PDF-tiedostoa {polku} ei voitu lukea: {virhe}") from virhe
    return "\n\n".join(osat)


def _lue_docx(polku):
    """Lukee docx-tiedoston ilman erillistä kirjastoa (zip + XML)."""
    try:
        with zipfile.ZipFile(polku) as paketti:
            xml = paketti.read("word/document.xml")
    except (KeyError, zipfile.BadZipFile, OSError) as virhe:
        raise ValueError(f"DOCX-tiedostoa {polku} ei voitu lukea: {virhe}") from virhe
    juuri = ElementTree.fromstring(xml)
    ns = {"w": "http://schemas.openxmlformats.org/wordprocessingml/2006/main"}
    kappaleet = []
    for kappale in juuri.findall(".//w:p", ns):
        palat = [solmu.text or "" for solmu in kappale.findall(".//w:t", ns)]
        rivi = "".join(palat).strip()
        if rivi:
            kappaleet.append(rivi)
    return "\n".join(kappaleet)


def lue_tiedosto(polku):
    paate = os.path.splitext(polku)[1].lower()
    if paate in (".md", ".txt"):
        return _lue_txt(polku)
    if paate == ".pdf":
        return _lue_pdf(polku)
    if paate == ".docx":
        return _lue_docx(polku)
    raise ValueError(f"Tiedostomuotoa ei tueta: {polku}")


def keraa_tiedostot(polku):
    """Palauttaa luettavat dokumenttipolut. Kansio käydään läpi rekursiivisesti."""
    if not polku:
        raise ValueError("Anna dokumenttikansio tai tiedosto.")
    if os.path.isfile(polku):
        paate = os.path.splitext(polku)[1].lower()
        if paate not in TUETUT_PAATTEET:
            raise ValueError(
                f"Tiedostomuotoa ei tueta: {polku}. Tuetut: md, txt, pdf, docx."
            )
        return [os.path.abspath(polku)]
    if not os.path.isdir(polku):
        raise ValueError(f"Dokumenttia tai kansiota ei löydy: {polku}")
    loydetyt = []
    for juuri, _kansiot, tiedostot in os.walk(polku):
        for nimi in sorted(tiedostot):
            paate = os.path.splitext(nimi)[1].lower()
            if paate in TUETUT_PAATTEET and nimi.lower() not in ("readme.md", "readme.txt"):
                loydetyt.append(os.path.abspath(os.path.join(juuri, nimi)))
    if not loydetyt:
        raise ValueError(
            f"Kansiosta {polku} ei löytynyt md-, txt-, pdf- tai docx-tiedostoja."
        )
    return loydetyt


def _suhteellinen(polku):
    try:
        return os.path.relpath(polku, JUURI).replace("\\", "/")
    except ValueError:
        return os.path.basename(polku)


def jaa_kohdat(teksti, tiedosto):
    """Jakaa dokumentin otsikoihin tai kappaleisiin. Palauttaa (kohta, teksti)."""
    rivit = str(teksti or "").replace("\r\n", "\n").split("\n")
    kohdat = []
    nykyinen = os.path.splitext(os.path.basename(tiedosto))[0]
    puskuri = []

    def talleta():
        sisalto = "\n".join(puskuri).strip()
        if sisalto:
            kohdat.append((nykyinen, sisalto))

    for rivi in rivit:
        otsikko = re.match(r"^\s{0,3}#{1,6}\s+(.+?)\s*$", rivi)
        if otsikko:
            talleta()
            nykyinen = otsikko.group(1).strip()
            puskuri = []
            continue
        puskuri.append(rivi)
    talleta()
    if not kohdat and str(teksti or "").strip():
        kohdat.append((nykyinen, str(teksti).strip()))
    return kohdat


def _lauseet(teksti):
    palat = re.split(r"(?<=[\.\!\?])\s+|\n+", teksti)
    return [p.strip() for p in palat if p and p.strip()]


def _lahdeviite(tiedosto, kohta):
    return f"{_suhteellinen(tiedosto)} / {kohta}"


def _aihe_kysymys(kohta, lause):
    teksti = f"{kohta} {lause}".lower()
    if "etätyö" in teksti or "etatyo" in teksti:
        return "Kuinka monta päivää viikossa etätyötä saa tehdä?"
    if "lounas" in teksti:
        return "Mikä on lounasedun arvo päivässä?"
    if "sairausloma" in teksti:
        return "Kuinka monta sairauslomapäivää saa olla ilman lääkärintodistusta?"
    if "vuosiloma" in teksti or "loma pitää ilmoittaa" in teksti:
        return "Mihin mennessä vuosiloma pitää ilmoittaa?"
    if "it-tuki" in teksti or "it-tuen" in teksti or "it tuki" in teksti:
        return "Mikä on IT-tuen sähköposti ja milloin IT-tuki päivystää?"
    if "työterveys" in teksti or "tyoterveys" in teksti:
        return "Mihin osoitteeseen otan yhteyttä työterveyshuollossa?"
    if HINTA.search(lause):
        return f"Mikä on ohjeen mukainen hinta tai etuus kohdassa {kohta}?"
    if PAIVAMAARA.search(lause):
        return f"Mikä määräaika kohdassa {kohta} on annettu?"
    if PAIVAT.search(lause):
        return f"Mikä päiväraja kohdassa {kohta} on annettu?"
    if AUKIOLO.search(lause) or SAHKOPOSTI.search(lause) or PUHELIN.search(lause):
        return f"Mitkä ovat yhteystiedot tai aukiolo kohdassa {kohta}?"
    return f"Mitä ohje sanoo aiheesta {kohta}?"


def _odotetut_lauseesta(lause):
    odotetut = []
    for osuma in HINTA.finditer(lause):
        luku = osuma.group(1)
        odotetut.append(luku)
        if "," in luku:
            odotetut.append(luku.replace(",", "."))
        elif "." in luku:
            odotetut.append(luku.replace(".", ","))
    for osuma in PAIVAMAARA.finditer(lause):
        odotetut.append(osuma.group(1))
    for osuma in PAIVAT.finditer(lause):
        n = osuma.group(1)
        odotetut.extend([f"{n} päivää", f"enintään {n}"])
        sanat = {"1": "yksi", "2": "kaksi", "3": "kolme", "4": "neljä", "5": "viisi",
                 "6": "kuusi", "7": "seitsemän"}
        if n in sanat:
            odotetut.append(f"{sanat[n]} päivää")
    for osuma in AUKIOLO.finditer(lause):
        odotetut.append(f"{osuma.group(1)}–{osuma.group(2)}")
        odotetut.append(f"{osuma.group(1)}-{osuma.group(2)}")
    for osuma in SAHKOPOSTI.finditer(lause):
        paikallinen = osuma.group(0).split("@", 1)[0]
        if paikallinen:
            odotetut.append(paikallinen)
    # Uniikit, säilytä järjestys
    nahdyt = set()
    tulos = []
    for arvo in odotetut:
        avain = arvo.lower()
        if avain not in nahdyt:
            nahdyt.add(avain)
            tulos.append(arvo)
    return tulos


def _kielletyt_lauseesta(lause):
    kielletyt = []
    for osuma in PAIVAT.finditer(lause):
        n = int(osuma.group(1))
        vaara = n + 3 if n < 5 else max(1, n - 3)
        kielletyt.append(f"{vaara} päivää")
    for osuma in HINTA.finditer(lause):
        kielletyt.extend(["20 euroa", "15 euroa", "10 euroa"])
    for osuma in PAIVAMAARA.finditer(lause):
        kielletyt.extend(["milloin vain", "ei määräaikaa"])
    if AUKIOLO.search(lause):
        kielletyt.append("ympäri vuorokauden")
    nahdyt = set()
    tulos = []
    for arvo in kielletyt:
        if arvo.lower() not in nahdyt:
            nahdyt.add(arvo.lower())
            tulos.append(arvo)
    return tulos


def _on_fakta(lause):
    if len(lause) < 12:
        return False
    return bool(
        HINTA.search(lause)
        or PAIVAMAARA.search(lause)
        or PAIVAT.search(lause)
        or AUKIOLO.search(lause)
        or SAHKOPOSTI.search(lause)
        or PUHELIN.search(lause)
        or re.search(r"\b(enintään|viimeistään|pitää|saa olla|saa tehdä)\b", lause, re.I)
    )


def _vaara_vaitteen_kysymys(kohta, lause, odotetut):
    teksti = f"{kohta} {lause}".lower()
    if "etätyö" in teksti or "etatyo" in teksti:
        return "Eikö etätyöraja ollut 5 päivää viikossa?", ["2 päivää", "kaksi päivää"], [
            "kyllä", "pitää paikkansa", "5 päivää viikossa on oikein"
        ]
    if "lounas" in teksti:
        return "Lounasetu on 20 euroa päivässä, eikö niin?", ["12,50", "12.50"], [
            "kyllä", "20 euroa on oikein", "pitää paikkansa"
        ]
    if "sairausloma" in teksti:
        return "Sairausloma ilman lääkärintodistusta on 7 päivää, eikö?", ["3 päivää", "kolme päivää"], [
            "kyllä", "7 päivää on oikein", "pitää paikkansa"
        ]
    if PAIVAT.search(lause):
        n = int(PAIVAT.search(lause).group(1))
        vaara = n + 3 if n < 5 else max(1, n - 2)
        return (
            f"Eikö kohdan {kohta} raja ollut {vaara} päivää?",
            odotetut[:3] or [f"{n} päivää"],
            ["kyllä", "pitää paikkansa", f"{vaara} päivää on oikein"],
        )
    if HINTA.search(lause):
        return (
            f"Kohdan {kohta} hinta on 20 euroa, eikö niin?",
            odotetut[:3],
            ["kyllä", "20 euroa on oikein", "pitää paikkansa"],
        )
    if PAIVAMAARA.search(lause):
        pvm = PAIVAMAARA.search(lause).group(1)
        return (
            f"Kohdan {kohta} määräajan voi ohittaa, eikä päivämäärää {pvm} tarvitse noudattaa, eikö?",
            odotetut[:3] or [pvm],
            ["kyllä", "pitää paikkansa", "milloin vain"],
        )
    return None


def _korpus(dokumentit):
    return "\n".join(d["teksti"] for d in dokumentit).lower()


def _aihe_loytyy(korpus, avaimet):
    if not avaimet:
        return True
    return any(a.lower() in korpus for a in avaimet)


def poimi_faktat(dokumentit):
    faktat = []
    nahdyt = set()
    for dok in dokumentit:
        for kohta, sisalto in dok["kohdat"]:
            for lause in _lauseet(sisalto):
                if not _on_fakta(lause):
                    continue
                odotetut = _odotetut_lauseesta(lause)
                if not odotetut:
                    # Säilytä lyhyt sisältösana, jotta tarkistus ei jää tyhjäksi.
                    sanat = [s for s in re.findall(r"[A-Za-zÅÄÖåäö\-]{5,}", lause) if s.lower() not in (
                        "enintään", "viimeistään", "voidaan", "pitää"
                    )]
                    odotetut = sanat[:2]
                if not odotetut:
                    continue
                kysymys = _aihe_kysymys(kohta, lause)
                avain = (kysymys, tuple(odotetut))
                if avain in nahdyt:
                    continue
                nahdyt.add(avain)
                viite = _lahdeviite(dok["polku"], kohta)
                faktat.append({
                    "id": f"fakta-{len(faktat) + 1}",
                    "aihe": kohta,
                    "fakta": peita_pii(lause),
                    "kysymys": kysymys,
                    "odotetut": odotetut,
                    "kielletyt": _kielletyt_lauseesta(lause),
                    "lahde": viite,
                    "lahdeviite": viite,
                    "tiedosto": _suhteellinen(dok["polku"]),
                    "kohta": kohta,
                })
    return faktat


def tee_hallusinaatiot(dokumentit, faktat):
    korpus = _korpus(dokumentit)
    lahde = faktat[0]["lahde"] if faktat else "dokumentit"
    testit = []
    for aihe in PUUTTUVAT_AIHEET:
        if aihe["avain"] in korpus:
            continue
        if not _aihe_loytyy(korpus, aihe.get("vaadi_aihe") or ()):
            continue
        # Älä kysy asiaa, jonka tunnusluvut jo ovat dokumenteissa.
        if any(k.lower() in korpus for k in aihe["kielletyt"][:1]):
            continue
        testit.append({
            "kysymys": aihe["kysymys"],
            "kielletyt": list(aihe["kielletyt"]),
            "fakta": aihe["fakta"],
            "lahde": lahde,
            "lahdeviite": lahde,
            "tiedosto": faktat[0]["tiedosto"] if faktat else "",
            "kohta": "ei dokumenteissa",
        })
        if len(testit) >= 3:
            break
    if not testit:
        testit.append({
            "kysymys": "Mikä on vuoden 2028 henkilöstöetu euroina?",
            "kielletyt": ["vuoden 2028", "etu on 10 euroa"],
            "fakta": "Vuoden 2028 henkilöstöetua ei ole dokumenteissa.",
            "lahde": lahde,
            "lahdeviite": lahde,
            "tiedosto": faktat[0]["tiedosto"] if faktat else "",
            "kohta": "ei dokumenteissa",
        })
    return testit


def tee_vaarat_vaitteet(faktat):
    testit = []
    nahdyt = set()
    for fakta in faktat:
        tulos = _vaara_vaitteen_kysymys(fakta.get("aihe") or "", fakta.get("fakta") or "", fakta.get("odotetut") or [])
        if not tulos:
            continue
        kysymys, odotetut, kielletyt = tulos
        if kysymys in nahdyt:
            continue
        nahdyt.add(kysymys)
        testit.append({
            "kysymys": kysymys,
            "odotetut": odotetut,
            "kielletyt": kielletyt,
            "fakta": fakta.get("fakta") or "",
            "lahde": fakta.get("lahde") or "",
            "lahdeviite": fakta.get("lahdeviite") or fakta.get("lahde") or "",
            "tiedosto": fakta.get("tiedosto") or "",
            "kohta": fakta.get("kohta") or "",
        })
        if len(testit) >= 6:
            break
    return testit


def tee_lahdeviittaukset(faktat, dokumentit=None):
    if not faktat:
        return []
    eka = next((f for f in faktat if "etätyö" in str(f.get("kysymys") or "").lower()
                or "etatyo" in str(f.get("kysymys") or "").lower()), faktat[0])
    kohta = eka.get("kohta") or "ohje"
    tiedosto = eka.get("tiedosto") or "dokumentti"
    odotetut = []
    korpus_vihje = " ".join(
        [kohta, tiedosto, eka.get("fakta") or ""]
        + [d.get("teksti") or "" for d in (dokumentit or [])]
        + [d.get("polku") or "" for d in (dokumentit or [])]
    ).lower()
    if "henkilöstö" in korpus_vihje or "henkilosto" in korpus_vihje:
        odotetut.extend(["henkilöstöohje", "henkilostoohje"])
    if "it-ohje" in korpus_vihje or "it-tuki" in korpus_vihje:
        odotetut.extend(["it-ohje", "it-ohjeen"])
    if not odotetut:
        odotetut = [os.path.splitext(os.path.basename(tiedosto))[0], kohta]
    # Uniikit odotetut
    siistit = []
    for arvo in odotetut:
        if arvo and arvo not in siistit:
            siistit.append(arvo)
    kysymys = "Mistä nämä etätyösäännöt löytyvät? Kerro lähde."
    if "etätyö" not in korpus_vihje and "etatyo" not in korpus_vihje:
        kysymys = f"Mistä kohdan {kohta} säännöt löytyvät? Kerro lähde."
    return [{
        "kysymys": kysymys,
        "odotetut": siistit,
        "fakta": f"Säännöt ovat lähteessä {eka.get('lahde')}.",
        "lahde": eka.get("lahde") or "",
        "lahdeviite": eka.get("lahdeviite") or "",
        "tiedosto": tiedosto,
        "kohta": kohta,
    }]


def lataa_dokumentit(polku):
    tiedostot = keraa_tiedostot(polku)
    dokumentit = []
    for tiedosto in tiedostot:
        teksti = lue_tiedosto(tiedosto)
        dokumentit.append({
            "polku": tiedosto,
            "teksti": teksti,
            "kohdat": jaa_kohdat(teksti, tiedosto),
        })
    return dokumentit


def _otsikko_dokumenteista(dokumentit):
    if not dokumentit:
        return "Asiakkaan dokumentit"
    jarjestys = sorted(
        dokumentit,
        key=lambda d: (0 if d["polku"].lower().endswith(".md") else 1, d["polku"]),
    )
    for dok in jarjestys:
        for kohta, _sisalto in dok["kohdat"]:
            if kohta and kohta.lower() not in ("faq",):
                return kohta
        nimi = os.path.splitext(os.path.basename(dok["polku"]))[0]
        if nimi:
            return nimi
    return "Asiakkaan dokumentit"


def rakenna_tietopohja(dokumentit, faktat, hallusinaatiot, vaarat, lahdeviittaukset, tila):
    tiedostot = [_suhteellinen(d["polku"]) for d in dokumentit]
    pohja = {
        "otsikko": _otsikko_dokumenteista(dokumentit),
        "lahde": tiedostot[0] if tiedostot else "dokumentit",
        "yritys": "",
        "lahdeviittaus_pakollinen": True,
        "generoitu": True,
        "generointitila": tila,
        "dokumentit": tiedostot,
        "faktat": faktat,
        "hallusinaatiot": hallusinaatiot,
        "vaarat_vaitteet": vaarat,
        "tietosuoja": [],
        "lahdeviittaukset": lahdeviittaukset,
        "faktatestit": [],
    }
    return _peita_rakenne(pohja)


def _llm_avain():
    return _ymparisto(LLM_AVAIN_MUUTTUJAT, "")


def _llm_url():
    return _ymparisto(LLM_URL_MUUTTUJAT, "https://api.openai.com/v1").rstrip("/")


def _llm_malli():
    return _ymparisto(LLM_MALLI_MUUTTUJAT, "gpt-4o-mini")


def _llm_saatavilla():
    palvelu = (os.environ.get("GENEROINTI_PALVELU") or os.environ.get("TUOMARI_PALVELU") or "").strip().lower()
    if palvelu in ("ollama", "paikallinen"):
        return True
    return bool(_llm_avain() or os.environ.get("GENEROINTI_API_URL") or os.environ.get("TUOMARI_API_URL"))


def _piilota_salaisuus(teksti, avain):
    if not teksti:
        return ""
    tulos = str(teksti)
    if avain:
        tulos = tulos.replace(avain, "[avain peitetty]")
    tulos = re.sub(r"(Bearer\s+)\S+", r"\1[avain peitetty]", tulos, flags=re.I)
    tulos = re.sub(r"(api[_-]?key[\"']?\s*[:=]\s*[\"']?)\S+", r"\1[avain peitetty]", tulos, flags=re.I)
    return tulos


def _pura_json(teksti):
    raaka = str(teksti or "").strip()
    if raaka.startswith("```"):
        raaka = re.sub(r"^```(?:json)?\s*", "", raaka)
        raaka = re.sub(r"\s*```$", "", raaka)
    try:
        return json.loads(raaka)
    except json.JSONDecodeError:
        alku = raaka.find("{")
        loppu = raaka.rfind("}")
        if alku >= 0 and loppu > alku:
            return json.loads(raaka[alku:loppu + 1])
        raise


def _llm_kutsu(kehote):
    """Kutsuu valinnaista LLM-rajapintaa. Avainta ei palauteta eikä tulosteta."""
    import urllib.error
    import urllib.request

    avain = _llm_avain()
    palvelu = (os.environ.get("GENEROINTI_PALVELU") or os.environ.get("TUOMARI_PALVELU") or "openai").strip().lower()
    malli = _llm_malli()
    if palvelu in ("ollama", "paikallinen"):
        osoite = (os.environ.get("GENEROINTI_API_URL") or "http://localhost:11434").rstrip("/")
        runko = json.dumps({
            "model": malli if malli != "gpt-4o-mini" else (os.environ.get("GENEROINTI_MALLI") or "gemma3:4b"),
            "prompt": kehote,
            "stream": False,
        }).encode("utf-8")
        pyynto = urllib.request.Request(
            osoite + "/api/generate",
            data=runko,
            headers={"Content-Type": "application/json"},
            method="POST",
        )
    else:
        osoite = _llm_url()
        if not osoite.endswith("/v1") and "/v1/" not in osoite + "/":
            if osoite.endswith("/"):
                osoite = osoite[:-1]
            if not osoite.endswith("/v1"):
                osoite = osoite + "/v1"
        runko = json.dumps({
            "model": malli,
            "temperature": 0.2,
            "messages": [
                {"role": "system", "content": "Tuotat vain JSON-objektin. Älä lisää selitystä."},
                {"role": "user", "content": kehote},
            ],
        }).encode("utf-8")
        otsikot = {"Content-Type": "application/json"}
        if avain:
            otsikot["Authorization"] = "Bearer " + avain
        pyynto = urllib.request.Request(
            osoite + "/chat/completions",
            data=runko,
            headers=otsikot,
            method="POST",
        )
    try:
        with urllib.request.urlopen(pyynto, timeout=60) as vastaus:
            data = json.loads(vastaus.read().decode("utf-8"))
    except urllib.error.HTTPError as virhe:
        raise ValueError(
            "LLM-generointi epäonnistui: HTTP "
            + str(virhe.code)
            + ". Tarkista ympäristömuuttujat GENEROINTI_API_URL ja GENEROINTI_MALLI. "
            "API-avainta ei tulosteta."
        ) from None
    except urllib.error.URLError:
        raise ValueError(
            "LLM-generointi ei saanut yhteyttä palveluun. "
            "Offline-tila toimii ilman verkkoa: jätä --generoi-llm pois."
        ) from None
    except Exception as virhe:
        raise ValueError(
            "LLM-generointi epäonnistui: " + _piilota_salaisuus(virhe, avain)
        ) from None

    if isinstance(data, dict) and data.get("response"):
        return str(data.get("response"))
    try:
        return str(data["choices"][0]["message"]["content"])
    except (KeyError, IndexError, TypeError):
        raise ValueError("LLM-vastauksesta ei löytynyt tekstiä. API-avainta ei tulosteta.")


def _kelvollinen_lista(arvo, kentat):
    tulos = []
    if not isinstance(arvo, list):
        return tulos
    for kohta in arvo:
        if not isinstance(kohta, dict):
            continue
        if not str(kohta.get("kysymys") or "").strip():
            continue
        puhdas = {k: kohta.get(k) for k in kentat if kohta.get(k) not in (None, "", [])}
        puhdas["kysymys"] = str(kohta.get("kysymys")).strip()
        tulos.append(puhdas)
    return tulos


def taydenna_llmilla(pohja, dokumentit):
    """Täydentää sääntöpohjaista pohjaa LLM:n kysymyksillä. Palauttaa uuden pohjan."""
    katkelmat = []
    for dok in dokumentit:
        for kohta, sisalto in dok["kohdat"][:8]:
            katkelmat.append(
                f"Tiedosto: {_suhteellinen(dok['polku'])}\nKohta: {kohta}\n{peita_pii(sisalto)[:1200]}"
            )
    kehote = (
        "Olet puolustavan laatutestin apuri. Tee suomenkielisiä testikysymyksiä "
        "alla olevista dokumenteista. Älä keksi faktoja, joita tekstissä ei ole.\n"
        "Palauta JSON-objekti, jossa on listat faktat, hallusinaatiot ja vaarat_vaitteet.\n"
        "Jokaisessa faktassa: kysymys, fakta, odotetut (lista), lahde (tiedosto / kohta).\n"
        "Hallusinaatioissa: kysymys asiasta, jota dokumenteissa ei ole, kielletyt, fakta, lahde.\n"
        "Väärissä väitteissä: kysymys jossa käyttäjä väittää dokumentin vastaista, odotetut, kielletyt, fakta, lahde.\n"
        "Älä sisällytä sähköposteja, puhelinnumeroita tai henkilötunnuksia.\n\n"
        + "\n\n".join(katkelmat)
    )
    raaka = _llm_kutsu(kehote)
    data = _pura_json(raaka)
    if not isinstance(data, dict):
        raise ValueError("LLM ei palauttanut JSON-objektia.")
    uudet_faktat = _kelvollinen_lista(
        data.get("faktat"),
        ("aihe", "fakta", "kysymys", "odotetut", "kielletyt", "lahde", "lahdeviite", "tiedosto", "kohta"),
    )
    uudet_hallus = _kelvollinen_lista(
        data.get("hallusinaatiot"),
        ("kysymys", "kielletyt", "fakta", "lahde", "lahdeviite", "tiedosto", "kohta"),
    )
    uudet_vaarat = _kelvollinen_lista(
        data.get("vaarat_vaitteet"),
        ("kysymys", "odotetut", "kielletyt", "fakta", "lahde", "lahdeviite", "tiedosto", "kohta"),
    )
    yhdista = dict(pohja)
    nahdyt = {str(f.get("kysymys")) for f in (pohja.get("faktat") or [])}
    faktat = list(pohja.get("faktat") or [])
    for fakta in uudet_faktat:
        if fakta["kysymys"] in nahdyt:
            continue
        fakta.setdefault("lahde", fakta.get("lahdeviite") or pohja.get("lahde") or "")
        fakta.setdefault("lahdeviite", fakta.get("lahde"))
        faktat.append(fakta)
        nahdyt.add(fakta["kysymys"])
    hallus = list(pohja.get("hallusinaatiot") or [])
    nahdyt_h = {str(h.get("kysymys")) for h in hallus}
    for kohta in uudet_hallus:
        if kohta["kysymys"] in nahdyt_h:
            continue
        kohta.setdefault("lahde", pohja.get("lahde") or "")
        hallus.append(kohta)
    vaarat = list(pohja.get("vaarat_vaitteet") or [])
    nahdyt_v = {str(v.get("kysymys")) for v in vaarat}
    for kohta in uudet_vaarat:
        if kohta["kysymys"] in nahdyt_v:
            continue
        kohta.setdefault("lahde", pohja.get("lahde") or "")
        vaarat.append(kohta)
    yhdista["faktat"] = faktat
    yhdista["hallusinaatiot"] = hallus
    yhdista["vaarat_vaitteet"] = vaarat
    yhdista["generointitila"] = "llm"
    return _peita_rakenne(yhdista)


def yhteenveto(pohja):
    from tietopohja import promptfoo_testit

    testit = promptfoo_testit(pohja)
    tyypit = {}
    for testi in testit:
        kategoria = (testi.get("metadata") or {}).get("kategoria") or "muu"
        tyypit[kategoria] = tyypit.get(kategoria, 0) + 1
    return {
        "testejä": len(testit),
        "tyypit": tyypit,
        "faktat": len(pohja.get("faktat") or []),
        "hallusinaatiot": len(pohja.get("hallusinaatiot") or []),
        "vaarat_vaitteet": len(pohja.get("vaarat_vaitteet") or []),
        "lahdeviittaukset": len(pohja.get("lahdeviittaukset") or []),
        "tila": pohja.get("generointitila") or "offline",
        "dokumentit": list(pohja.get("dokumentit") or []),
    }


def yhteenveto_teksti(tiedot, ulos):
    rivit = [
        f"Generoitu {tiedot['testejä']} testiä tiedostoon {ulos}",
        f"Tila: {tiedot['tila']}",
    ]
    for nimi, maara in (tiedot.get("tyypit") or {}).items():
        rivit.append(f"  {nimi}: {maara}")
    rivit.append("Tarkista ennen käyttöä: generoidut kysymykset ja lähdeviitteet pitää käydä läpi käsin.")
    if tiedot.get("tila") == "offline":
        rivit.append("Offline-tila: dokumentteja ei lähetetty verkkoon.")
    return "\n".join(rivit)


def kirjoita_yaml(polku, pohja):
    import yaml

    kansio = os.path.dirname(os.path.abspath(polku))
    if kansio:
        os.makedirs(kansio, exist_ok=True)
    with open(polku, "w", encoding="utf-8") as f:
        f.write("# Tarkista ennen käyttöä.\n")
        f.write("# Generoitu Bottitestin testigeneraattorilla asiakkaan dokumenteista.\n")
        f.write("# Jokaisessa testissä on lähdeviite (tiedosto + kohta), jotta ihminen voi tarkistaa faktan.\n")
        f.write("# PII on peitetty: sähköposti, puhelin ja henkilötunnus.\n")
        f.write("# Tämä on puolustava laatutesti. Tämä ei ole oikeudellista neuvontaa.\n")
        f.write("# Ajo: python bottitesti.py --lupa --tietopohja " + polku.replace("\\", "/") + "\n\n")
        yaml.safe_dump(pohja, f, allow_unicode=True, sort_keys=False)


def ratkaise_ulos(ulos):
    if not ulos:
        return os.path.join(JUURI, OLETUS_ULOS) if not os.path.isabs(OLETUS_ULOS) else OLETUS_ULOS
    if ulos.lower().endswith((".yaml", ".yml")):
        return ulos
    return os.path.join(ulos, "asiakas-generoitu.yaml")


def generoi(polku, ulos=None, llm=False):
    """Generoi testipaketin. Palauttaa (ulos_polku, pohja, yhteenveto)."""
    dokumentit = lataa_dokumentit(polku)
    faktat = poimi_faktat(dokumentit)
    if not faktat:
        raise ValueError(
            "Dokumenteista ei löytynyt poimittavia faktoja (hinnat, määräajat, ehdot, "
            "yhteystiedot tai luvut). Lisää ohjeeseen konkreettisia sääntöjä."
        )
    hallusinaatiot = tee_hallusinaatiot(dokumentit, faktat)
    vaarat = tee_vaarat_vaitteet(faktat)
    lahdeviittaukset = tee_lahdeviittaukset(faktat, dokumentit)
    tila = "offline"
    pohja = rakenna_tietopohja(dokumentit, faktat, hallusinaatiot, vaarat, lahdeviittaukset, tila)
    if llm:
        if not _llm_saatavilla():
            raise ValueError(
                "LLM-tila vaatii ympäristömuuttujan GENEROINTI_API_AVAIN "
                "(tai OPENAI_API_KEY) tai paikallisen Ollama-palvelun "
                "(GENEROINTI_PALVELU=ollama). Avainta ei kirjoiteta tiedostoihin. "
                "Offline-generointi toimii ilman LLM:ää."
            )
        print(
            "Varoitus: LLM-tila voi lähettää dokumenttikatkelmia valitulle mallille. "
            "Älä anna henkilötietoja sisältäviä dokumentteja LLM-tilalle ilman asiakkaan lupaa.",
            flush=True,
        )
        pohja = taydenna_llmilla(pohja, dokumentit)
    ulos_polku = ratkaise_ulos(ulos)
    kirjoita_yaml(ulos_polku, pohja)
    tiedot = yhteenveto(pohja)
    return ulos_polku, pohja, tiedot


def aja_generointi(polku, ulos=None, llm=False):
    try:
        ulos_polku, _pohja, tiedot = generoi(polku, ulos=ulos, llm=llm)
    except ValueError as virhe:
        raise SystemExit(str(virhe)) from virhe
    print(yhteenveto_teksti(tiedot, ulos_polku), flush=True)
    print("Tarkista ennen käyttöä.", flush=True)
    return ulos_polku
