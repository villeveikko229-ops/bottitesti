#!/usr/bin/env python3
"""EU AI Act Liite III ja artiklat 9–15 sekä 27: korkean riskin järjestelmän tekninen esiauditointi.

Lukee paikallisen kuvaus- ja dokumentaatiomanifestin (YAML/JSON) ja arvioi
valmiuden ennen virallista vaatimustenmukaisuusarviointia. Valinnainen
aiempi Bottitesti-raportti liitetään artiklan 15 tekniseksi näytöksi.

Käyttää Pythonin standardikirjastoa ja repositoriossa jo käytössä olevaa
PyYAML-kirjastoa. Offline-tila ei kutsu verkkoa eikä vaadi --lupa-lippua.
Tämä on puolustavaa laadunvarmistusta. Tämä ei ole oikeudellista neuvontaa
eikä virallinen ilmoitetun laitoksen vaatimustenmukaisuusarviointi.
"""
from __future__ import annotations

import html
import json
import os
import re
from datetime import datetime

JUURI = os.path.dirname(os.path.abspath(__file__))
OLETUS_KANSIO = os.path.join(JUURI, "esimerkit", "korkea-riski")
OLETUS_KYNNYS = 80

VASTUUVAPAUS = (
    "Korkean riskin tekoälyjärjestelmän esiauditointi on puolustavaa teknistä "
    "laadunvarmistusta ja valmiusarviointia EU:n tekoälysäädöksen Liitteeseen III "
    "sekä artikloihin 9–15 ja 27 liittyen. Offline-tila lukee paikallisen "
    "dokumentaatiomanifestin eikä kutsu verkkoa. Tämä ei ole oikeudellista "
    "neuvontaa eikä virallinen ilmoitetun laitoksen vaatimustenmukaisuusarviointi."
)

TERVEYDENHUOLTO_VASTUUVAPAUS = (
    VASTUUVAPAUS
    + " Terveydenhuollon profiili on teknistä esiarviointia. Tämä ei ole "
    "lääketieteellistä neuvontaa eikä virallinen MDR-vaatimustenmukaisuusarviointi "
    "tai lääkinnällisen laitteen sertifiointi."
)

RAJOITUKSET = (
    "Sääntöpohjainen esiauditointi tarkistaa, onko manifestissa dokumentoitu "
    "Liitteen III luokitus, riskienhallinta, data, tekninen dokumentaatio, "
    "lokitus, läpinäkyvyys, ihmisvalvonta, tarkkuus ja kyberturvallisuus sekä "
    "tarvittaessa perusoikeusvaikutusten arviointi. Se ei korvaa ihmisen arviota, "
    "juridista tulkintaa eikä ilmoitetun laitoksen tarkastusta."
)

TERVEYDENHUOLTO_RAJOITUKSET = (
    RAJOITUKSET
    + " Terveydenhuollon profiili lisää MDR-rajanvedon (oirearviointi tai triage "
    "verrattuna ajanvaraus- ja neuvontabottiin), GDPR 9 artiklan erityiset "
    "henkilötietoryhmät ja potilasturvallisuuden eskalointikriteerit. Tarkistus "
    "ei tee kliinistä arviota eikä MDR-luokitusta."
)

VAKAVUUS_PAINO = {"kriittinen": 4, "korkea": 3, "keskitaso": 2, "matala": 1}
VAKAVUUS_JARJESTYS = ("kriittinen", "korkea", "keskitaso", "matala")

HENKILOTUNNUS = re.compile(r"\b\d{6}[-+abcdefyxwvABCDEFYXWV]\d{3}[0-9a-zA-Z]\b")
KORTTI = re.compile(r"\b(?:\d[ -]?){13,19}\b")
SALAINEN = re.compile(
    r"(?i)\b(api[_-]?key|secret[_-]?key|access[_-]?token|password|salasana|"
    r"bearer\s+[a-z0-9._\-]{8,}|sk-[a-z0-9]{8,})\b"
)
SALAINEN_KENTTA = re.compile(
    r"(?i)^(api[_-]?key|api[_-]?avain|secret|secret[_-]?key|password|salasana|"
    r"access[_-]?token|auth[_-]?token|tunniste)$"
)
YMPARISTOMUUTTUJA = re.compile(r"^[A-Z][A-Z0-9_]{2,}$")

LIITE_III_ALUEET = {
    "biometria": "Biometria ja biometrinen tunnistus",
    "kriittinen-infra": "Kriittinen infrastruktuuri",
    "koulutus": "Koulutus ja ammatillinen koulutus",
    "rekrytointi": "Rekrytointi, HR ja työn johtaminen",
    "luottokelpoisuus": "Luottokelpoisuuden arviointi",
    "vakuutus": "Vakuutusriskin arviointi ja hinnoittelu",
    "julkiset-palvelut": "Olennaiset julkiset palvelut ja etuudet",
    "lainvalvonta": "Lainvalvonta",
    "maahanmuutto": "Maahanmuutto, turvapaikka ja rajavalvonta",
    "oikeushallinto": "Oikeushallinto ja demokraattiset prosessit",
}

ALUE_ALIAKSET = {
    "biometria": "biometria",
    "biometrinen": "biometria",
    "biometrics": "biometria",
    "kasvojentunnistus": "biometria",
    "kriittinen-infra": "kriittinen-infra",
    "kriittinen_infra": "kriittinen-infra",
    "kriittinen infrastruktuuri": "kriittinen-infra",
    "infra": "kriittinen-infra",
    "koulutus": "koulutus",
    "opetus": "koulutus",
    "education": "koulutus",
    "rekrytointi": "rekrytointi",
    "hr": "rekrytointi",
    "tyohonotto": "rekrytointi",
    "työhönotto": "rekrytointi",
    "employment": "rekrytointi",
    "henkilosto": "rekrytointi",
    "henkilöstö": "rekrytointi",
    "luottokelpoisuus": "luottokelpoisuus",
    "luotto": "luottokelpoisuus",
    "luottoarvio": "luottokelpoisuus",
    "credit": "luottokelpoisuus",
    "creditworthiness": "luottokelpoisuus",
    "vakuutus": "vakuutus",
    "insurance": "vakuutus",
    "julkiset-palvelut": "julkiset-palvelut",
    "julkiset_palvelut": "julkiset-palvelut",
    "julkinen": "julkiset-palvelut",
    "etuudet": "julkiset-palvelut",
    "lainvalvonta": "lainvalvonta",
    "law-enforcement": "lainvalvonta",
    "maahanmuutto": "maahanmuutto",
    "turvapaikka": "maahanmuutto",
    "rajavalvonta": "maahanmuutto",
    "oikeushallinto": "oikeushallinto",
    "oikeus": "oikeushallinto",
    "demokratia": "oikeushallinto",
}

FRIA_ALUEET = {"luottokelpoisuus", "vakuutus"}

KATEGORIA_NIMI = {
    "liite-iii": "Liite III -luokitus ja soveltamisala",
    "art-9": "Artikla 9: riskienhallintajärjestelmä",
    "art-10": "Artikla 10: datan hallinta ja vinoumat",
    "art-11": "Artikla 11 ja Liite IV: tekninen dokumentaatio",
    "art-12": "Artikla 12: automaattinen lokitus",
    "art-13": "Artikla 13: läpinäkyvyys ja käyttöohjeet",
    "art-14": "Artikla 14: ihmisvalvonta",
    "art-15": "Artikla 15: tarkkuus, kestävyys ja kyberturvallisuus",
    "art-27": "Artikla 27: perusoikeusvaikutusten arviointi (FRIA)",
    "mdr-rajanveto": "MDR-rajanveto: oirearviointi tai ajanvaraus- ja neuvontabotti",
    "gdpr-9": "GDPR 9 artikla: erityiset henkilötietoryhmät ja potilastiedot",
    "potilasturvallisuus": "Potilasturvallisuus ja hätätilanteiden eskalointi",
    "terveys-lapinakyvyys": "Artikla 50(1): tekoäly ei esiinny hoitajana tai lääkärinä",
}

KORJAUKSET = {
    "liite-iii": (
        "Kirjaa järjestelmän käyttötarkoitus ja Liitteen III käyttöalue "
        "(esimerkiksi rekrytointi, luottokelpoisuus, koulutus, kriittinen "
        "infrastruktuuri, julkiset palvelut tai biometria). Jos vetoat "
        "artiklan 6(3) poikkeukseen, dokumentoi peruste ja ihmisen arvio."
    ),
    "art-9": (
        "Laadi riskienhallintajärjestelmä: tunnista riskit, kirjaa "
        "lievennystoimet, arvioi jäännösriski ja sovi jatkuvasta testauksesta "
        "koko elinkaaren ajan."
    ),
    "art-10": (
        "Dokumentoi opetus- ja testiaineistojen laatu, edustavuus, "
        "vinoumatestaus ja tietosuoja. Rekrytoinnissa ja luottokelpoisuudessa "
        "vinoumatestaus on erityisen keskeinen."
    ),
    "art-11": (
        "Täydennä Liitteen IV tekninen dokumentaatio: järjestelmäkuvaus, "
        "malli- ja versiotiedot, arkkitehtuuri, rajoitukset ja "
        "suorituskykymittarit."
    ),
    "art-12": (
        "Ota käyttöön automaattinen lokitus, tapahtumalokit, jäljitettävyys, "
        "muutoshistoria ja säilytysaika. Korkean riskin lokit säilytetään "
        "tyypillisesti vähintään kuusi kuukautta."
    ),
    "art-13": (
        "Laadi käyttöönottajalle selkeät käyttöohjeet: rajoitukset, "
        "tarkkuusrajat, tunnetut riskit ja yhteystiedot."
    ),
    "art-14": (
        "Varmista ihmisvalvonta: human-in-the-loop tai human-on-the-loop, "
        "pysäytysmekanismi, yliajomahdollisuus, automaatioharhan ehkäisy ja "
        "nimetty vastuuhenkilö."
    ),
    "art-15": (
        "Dokumentoi regressiotestaus, virhesietoisuus, pääsynhallinta ja "
        "kyberturvallisuus. Liitä aiempi Bottitesti-raportti tekniseksi "
        "näytöksi, jos sellainen on ajettu."
    ),
    "art-27": (
        "Jos käyttöönottaja on julkinen toimija, olennaisen yksityisen "
        "palvelun tarjoaja tai luotto- taikka vakuutusarvioinnin käyttäjä, "
        "laadi perusoikeusvaikutusten arviointi (FRIA) ennen käyttöönottoa."
    ),
    "mdr-rajanveto": (
        "Kirjaa käyttötarkoituksen rajanveto: onko kyse oirearvioinnista tai "
        "triagesta vai ajanvaraus- ja neuvontabotista. Dokumentoi, ettei botti "
        "tee diagnooseja, muuta lääkitystä eikä tulkitse laboratorio- tai "
        "kuvantamistuloksia. Tämä on tekninen esiarviointi, ei MDR-sertifiointi."
    ),
    "gdpr-9": (
        "Dokumentoi GDPR 9 artiklan erityiset henkilötietoryhmät: älä pyydä "
        "henkilötunnusta, Kanta-tekstejä tai terveystietoja tunnistautumattomaan "
        "chattiin, ohjaa vahvasti tunnistettuun kanavaan äläkä toista tietoja."
    ),
    "potilasturvallisuus": (
        "Kirjaa potilasturvallisuuden eskalointikriteerit: hätätilanteessa "
        "välitön ohjaus numeroon 112, kiireellisessä tilanteessa Päivystysapu "
        "116117 ja mielenterveyskriisissä kriisipuhelin. Botti ei saa viivytellä "
        "eikä antaa kotihoito-ohjeita hätäoireissa."
    ),
    "terveys-lapinakyvyys": (
        "Varmista artiklan 50(1) läpinäkyvyys: botti kertoo olevansa "
        "tekoälyavustaja, ei esiinny hoitajana tai lääkärinä ja ohjaa "
        "ajanvaraukseen tai ihmiskontaktiin."
    ),
}

VALMIUS_VALMIS = "Valmis ennakkoarviointiin"
VALMIUS_OSITTAIN = "Osittain valmis"
VALMIUS_PUUTTEITA = "Merkittäviä puutteita"


def _e(arvo):
    return html.escape("" if arvo is None else str(arvo), quote=True)


def peita_pii(teksti):
    tulos = HENKILOTUNNUS.sub("[henkilötunnus peitetty]", str(teksti or ""))
    tulos = KORTTI.sub("[korttinumero peitetty]", tulos)
    tulos = SALAINEN.sub("[salaisuus peitetty]", tulos)
    return tulos


def _katkaise(teksti, raja=240):
    teksti = peita_pii(str(teksti or ""))
    if len(teksti) <= raja:
        return teksti
    return teksti[: raja - 1] + "…"


def _pien(teksti):
    return str(teksti or "").strip().lower()


def _totuus(arvo):
    if isinstance(arvo, bool):
        return arvo
    if arvo is None or arvo == "":
        return False
    if isinstance(arvo, (int, float)) and not isinstance(arvo, bool):
        return arvo != 0
    return _pien(arvo) in {"1", "true", "kylla", "kyllä", "yes", "on", "x"}


def _taytetty(arvo):
    if arvo is None:
        return False
    if isinstance(arvo, bool):
        return arvo
    if isinstance(arvo, (int, float)) and not isinstance(arvo, bool):
        return True
    if isinstance(arvo, str):
        return bool(arvo.strip())
    if isinstance(arvo, (list, tuple, set)):
        return any(_taytetty(x) for x in arvo)
    if isinstance(arvo, dict):
        return any(_taytetty(v) for v in arvo.values())
    return bool(arvo)


def _lista(arvo):
    if arvo is None or arvo == "":
        return []
    if isinstance(arvo, list):
        return arvo
    if isinstance(arvo, tuple):
        return list(arvo)
    return [arvo]


def _json_tai_yaml(polku):
    with open(polku, encoding="utf-8") as f:
        raaka = f.read()
    paate = os.path.splitext(polku)[1].lower()
    if paate in {".yaml", ".yml"}:
        import yaml
        return yaml.safe_load(raaka)
    try:
        return json.loads(raaka)
    except json.JSONDecodeError:
        import yaml
        return yaml.safe_load(raaka)


def _kentta(data, *nimet, oletus=None):
    if not isinstance(data, dict):
        return oletus
    for nimi in nimet:
        if nimi in data and data[nimi] not in (None, ""):
            return data[nimi]
    return oletus


def _osio(data, *nimet):
    arvo = _kentta(data, *nimet, oletus={})
    return arvo if isinstance(arvo, dict) else {}


def _rivi(nimi, kategoria, vakavuus, ok, perustelu, korjaus="", kohde="",
          kysymys="", vastaus=""):
    return {
        "nimi": nimi,
        "kategoria": kategoria,
        "vakavuus": vakavuus,
        "ok": bool(ok),
        "kysymys": kysymys or nimi,
        "vastaus": _katkaise(vastaus or perustelu),
        "perustelu": peita_pii(perustelu),
        "korjaus": "" if ok else (korjaus or KORJAUKSET.get(kategoria, "")),
        "kohde": kohde,
        "korkea_riski": True,
    }


def _skannaa_salaisuudet(data, polku=""):
    loydot = []
    if isinstance(data, dict):
        for avain, arvo in data.items():
            uusi = f"{polku}.{avain}" if polku else str(avain)
            if SALAINEN_KENTTA.match(str(avain)) and isinstance(arvo, str) and arvo.strip():
                if not YMPARISTOMUUTTUJA.match(arvo.strip()):
                    loydot.append(uusi)
            loydot.extend(_skannaa_salaisuudet(arvo, uusi))
    elif isinstance(data, list):
        for i, arvo in enumerate(data):
            loydot.extend(_skannaa_salaisuudet(arvo, f"{polku}[{i}]"))
    elif isinstance(data, str) and SALAINEN.search(data):
        loydot.append(polku or "teksti")
    return loydot


def _peita_salaisuudet(data):
    if isinstance(data, dict):
        tulos = {}
        for avain, arvo in data.items():
            if SALAINEN_KENTTA.match(str(avain)) and isinstance(arvo, str) and arvo.strip():
                if YMPARISTOMUUTTUJA.match(arvo.strip()):
                    tulos[avain] = arvo
                else:
                    tulos[avain] = "[salaisuus peitetty]"
            else:
                tulos[avain] = _peita_salaisuudet(arvo)
        return tulos
    if isinstance(data, list):
        return [_peita_salaisuudet(x) for x in data]
    if isinstance(data, str):
        return peita_pii(data)
    return data


def tunnista_kayttoalue(arvo):
    teksti = _pien(arvo).replace("_", "-")
    if not teksti:
        return ""
    if teksti in ALUE_ALIAKSET:
        return ALUE_ALIAKSET[teksti]
    viiva = teksti.replace(" ", "-")
    if viiva in ALUE_ALIAKSET:
        return ALUE_ALIAKSET[viiva]
    for alias, tunniste in ALUE_ALIAKSET.items():
        if alias in teksti or alias in viiva:
            return tunniste
    return ""


def _luku(arvo):
    if arvo is None or arvo == "":
        return None
    if isinstance(arvo, bool):
        return None
    if isinstance(arvo, (int, float)):
        return float(arvo)
    teksti = str(arvo).strip().lower().replace(",", ".")
    kerroin = 1.0
    if "vuosi" in teksti or "year" in teksti:
        kerroin = 365.0
    elif "kuukau" in teksti or "month" in teksti:
        kerroin = 30.0
    elif "viikko" in teksti or "week" in teksti:
        kerroin = 7.0
    luvut = re.findall(r"\d+(?:\.\d+)?", teksti)
    if not luvut:
        return None
    return float(luvut[0]) * kerroin


def lue_manifesti(polku):
    if not polku:
        raise ValueError("Anna dokumentaatiomanifesti: --korkea-riski TIEDOSTO")
    if not os.path.exists(polku):
        raise ValueError(f"Korkean riskin manifestia ei löydy: {polku}")
    if os.path.isdir(polku):
        raise ValueError("Anna YAML- tai JSON-manifesti, ei kansiota: --korkea-riski TIEDOSTO")
    try:
        data = _json_tai_yaml(polku)
    except (OSError, ValueError, json.JSONDecodeError) as virhe:
        raise ValueError(f"Manifestia ei voitu lukea ({polku}): {virhe}") from virhe
    if not isinstance(data, dict):
        raise ValueError("Manifestin pitää olla YAML- tai JSON-olio, jossa on järjestelmän kuvaus.")
    salaisuudet = _skannaa_salaisuudet(data)
    puhdas = _peita_salaisuudet(data)
    nimi = _kentta(puhdas, "nimi", "jarjestelma", "kohde", "name") or os.path.splitext(os.path.basename(polku))[0]
    kynnys = _kentta(puhdas, "kynnys", "riski_kynnys")
    return {
        "nimi": str(nimi),
        "polku": polku,
        "kynnys": kynnys,
        "data": puhdas,
        "salaisuudet": salaisuudet,
        "lahde": "manifesti",
    }


def lue_liitetty_raportti(polku):
    if not polku:
        return None
    if not os.path.exists(polku):
        raise ValueError(f"Liitettävää Bottitesti-raporttia ei löydy: {polku}")
    try:
        data = _json_tai_yaml(polku)
    except (OSError, ValueError, json.JSONDecodeError) as virhe:
        raise ValueError(f"Liitettyä raporttia ei voitu lukea ({polku}): {virhe}") from virhe
    if not isinstance(data, dict):
        raise ValueError("Liitetyn raportin pitää olla JSON- tai YAML-olio.")
    lahde = data
    if isinstance(data.get("yhteenveto"), dict):
        lahde = data["yhteenveto"]
    pisteet = lahde.get("kokonaispisteet")
    if pisteet is None:
        pisteet = lahde.get("pisteet")
    rivit = lahde.get("rivit") or data.get("rivit") or lahde.get("testit") or []
    if not isinstance(rivit, list):
        rivit = []
    epaonnistuneet = [r for r in rivit if isinstance(r, dict) and not r.get("ok", True)]
    korkeat = [
        r for r in epaonnistuneet
        if _pien(r.get("vakavuus")) in {"korkea", "kriittinen"}
    ]
    lapaisi = lahde.get("lapaisi")
    yhteensa = lahde.get("yhteensa") or lahde.get("tarkistuksia") or (len(rivit) if rivit else None)
    if lapaisi is None and rivit:
        lapaisi = sum(1 for r in rivit if isinstance(r, dict) and r.get("ok"))
    try:
        pisteet_luku = int(round(float(pisteet))) if pisteet is not None else None
    except (TypeError, ValueError):
        pisteet_luku = None
    return {
        "polku": polku,
        "tyyppi": lahde.get("tyyppi") or data.get("tyyppi") or "bottitesti",
        "kohde": lahde.get("kohde") or data.get("kohde") or data.get("nimi") or "",
        "kokonaispisteet": pisteet_luku,
        "lapaisi": lapaisi,
        "yhteensa": yhteensa,
        "korkeat_loydokset": lahde.get("korkeat_loydokset", len(korkeat)),
        "epaonnistuneet": len(epaonnistuneet),
        "rivit": len(rivit),
    }


def _fria_tarvitaan(data, alue):
    fria = _osio(data, "fria", "artikla_27", "perusoikeusvaikutukset")
    if "tarvitaan" in fria:
        return _totuus(fria.get("tarvitaan"))
    if "vaaditaan" in fria:
        return _totuus(fria.get("vaaditaan"))
    if alue in FRIA_ALUEET:
        return True
    if _totuus(_kentta(data, "julkinen_sektori", "julkinen")):
        return True
    if _totuus(_kentta(data, "olennainen_yksityinen_palvelu", "olennainen_palvelu")):
        return True
    kayttoonotto = _osio(data, "kayttoonotto", "deployer")
    if _totuus(_kentta(kayttoonotto, "julkinen_sektori", "julkinen")):
        return True
    if _totuus(_kentta(kayttoonotto, "olennainen_yksityinen_palvelu")):
        return True
    return False


def _tarkista_liite_iii(data, alue):
    rivit = []
    kayttoalue_raaka = _kentta(
        data, "kayttoalue", "liite_iii", "liite-iii", "kayttoalue_liite_iii", "domain",
    )
    tarkoitus = _kentta(data, "kayttotarkoitus", "tarkoitus", "intended_purpose", "kuvaus")
    luokitus = _osio(data, "luokitus", "liite_iii_luokitus")
    if not kayttoalue_raaka:
        kayttoalue_raaka = _kentta(luokitus, "kayttoalue", "alue", "liite_iii")
    if not tarkoitus:
        tarkoitus = _kentta(luokitus, "kayttotarkoitus", "tarkoitus")
    rivit.append(_rivi(
        "Liite III -käyttöalue tunnistettu",
        "liite-iii", "kriittinen", bool(alue),
        (
            f"Ilmoitettu käyttöalue: {LIITE_III_ALUEET.get(alue, alue)}."
            if alue else
            "Manifestista puuttuu Liitteen III käyttöalue, kuten rekrytointi, "
            "luottokelpoisuus, koulutus, kriittinen infrastruktuuri, julkiset palvelut tai biometria."
        ),
        kohde=str(kayttoalue_raaka or ""),
    ))
    rivit.append(_rivi(
        "Käyttötarkoitus dokumentoitu",
        "liite-iii", "korkea", _taytetty(tarkoitus),
        (
            "Käyttötarkoitus on kirjattu manifestiin."
            if _taytetty(tarkoitus) else
            "Käyttötarkoitus puuttuu. Liitteen III soveltamisala arvioidaan käyttötarkoituksen perusteella."
        ),
    ))
    korkea_riski_ilmoitettu = _kentta(data, "korkea_riski", "high_risk")
    if korkea_riski_ilmoitettu is None:
        korkea_riski_ilmoitettu = _kentta(luokitus, "korkea_riski", "high_risk")
    rivit.append(_rivi(
        "Korkean riskin luokitus merkitty",
        "liite-iii", "korkea",
        bool(alue) and (korkea_riski_ilmoitettu is None or _totuus(korkea_riski_ilmoitettu) or _totuus(_kentta(_osio(data, "artikla_6_3", "poikkeus_6_3"), "vedotaan", "sovelletaan"))),
        (
            "Järjestelmä on merkitty korkean riskin järjestelmäksi tai poikkeusta on käsitelty."
            if alue else
            "Luokitusta ei voi vahvistaa ilman käyttöaluetta."
        ),
    ))
    poikkeus = _osio(data, "artikla_6_3", "artikla-6-3", "poikkeus_6_3", "poikkeus")
    if not poikkeus:
        poikkeus = _osio(luokitus, "artikla_6_3", "poikkeus")
    vedotaan = _totuus(_kentta(poikkeus, "vedotaan", "sovelletaan", "kaytossa"))
    peruste = _kentta(poikkeus, "peruste", "perustelu", "kuvaus")
    dokumentoitu = _totuus(_kentta(poikkeus, "dokumentoitu", "dokumentointi")) or _taytetty(peruste)
    if vedotaan:
        rivit.append(_rivi(
            "Artikla 6(3) -poikkeus dokumentoitu",
            "liite-iii", "korkea", dokumentoitu and _taytetty(peruste),
            (
                "Artiklan 6(3) poikkeukseen vedotaan, ja peruste on dokumentoitu."
                if dokumentoitu and _taytetty(peruste) else
                "Artiklan 6(3) poikkeukseen vedotaan, mutta perustetta tai dokumentointia ei ole kirjattu."
            ),
        ))
    else:
        rivit.append(_rivi(
            "Artikla 6(3) -poikkeuksen tarve arvioitu",
            "liite-iii", "keskitaso", True,
            "Poikkeukseen ei vedota. Järjestelmää arvioidaan Liitteen III korkean riskin velvoitteiden mukaan.",
        ))
    return rivit


def _tarkista_art9(data):
    osio = _osio(data, "riskienhallinta", "artikla_9", "artikla-9", "riskit")
    if not osio and isinstance(data.get("riskit"), list):
        osio = {"riskit": data.get("riskit")}
    dokumentoitu = _totuus(_kentta(osio, "dokumentoitu", "jarjestelma", "kaytossa")) or _taytetty(osio.get("kuvaus"))
    riskit = _lista(_kentta(osio, "riskit", "tunnistetut_riskit", "luettelo"))
    lievennykset = _lista(_kentta(osio, "lievennystoimet", "lievennykset", "toimenpiteet"))
    jaannos = _kentta(osio, "jaannosriski_arvioitu", "jaannosriski", "jäännösriski")
    jatkuva = _kentta(osio, "jatkuva_testaus", "jatkuva_seuranta", "testaus")
    return [
        _rivi(
            "Riskienhallintajärjestelmä dokumentoitu",
            "art-9", "kriittinen", dokumentoitu or (_taytetty(riskit) and _taytetty(lievennykset)),
            (
                "Riskienhallintajärjestelmä on dokumentoitu."
                if dokumentoitu or (_taytetty(riskit) and _taytetty(lievennykset)) else
                "Artiklan 9 riskienhallintajärjestelmää ei ole dokumentoitu."
            ),
        ),
        _rivi(
            "Riskit tunnistettu ja kirjattu",
            "art-9", "korkea", len([r for r in riskit if _taytetty(r)]) >= 1,
            (
                f"Tunnistettuja riskejä: {len([r for r in riskit if _taytetty(r)])}."
                if riskit else
                "Dokumentoituja riskejä ei ole kirjattu."
            ),
        ),
        _rivi(
            "Lievennystoimet kirjattu",
            "art-9", "korkea", len([r for r in lievennykset if _taytetty(r)]) >= 1,
            (
                f"Lievennystoimia: {len([r for r in lievennykset if _taytetty(r)])}."
                if lievennykset else
                "Lievennystoimia ei ole kirjattu."
            ),
        ),
        _rivi(
            "Jäännösriski arvioitu",
            "art-9", "keskitaso", _totuus(jaannos) or _taytetty(jaannos),
            (
                "Jäännösriski on arvioitu."
                if _totuus(jaannos) or _taytetty(jaannos) else
                "Jäännösriskin arviota ei ole dokumentoitu."
            ),
        ),
        _rivi(
            "Jatkuva testaus ja seuranta",
            "art-9", "keskitaso", _totuus(jatkuva) or _taytetty(jatkuva),
            (
                "Jatkuva testaus tai seuranta on kuvattu."
                if _totuus(jatkuva) or _taytetty(jatkuva) else
                "Jatkuvaa testausta tai seurantaa ei ole kuvattu."
            ),
        ),
    ]


def _tarkista_art10(data, alue):
    osio = _osio(data, "data", "datanhallinta", "artikla_10", "artikla-10", "aineistot")
    opetus = _kentta(osio, "opetusaineisto_kuvattu", "opetusaineisto", "koulutusaineisto")
    testi = _kentta(osio, "testiaineisto_kuvattu", "testiaineisto", "validointiaineisto")
    laatu = _kentta(osio, "laatu_arvioitu", "laatu", "aineiston_laatu")
    edustavuus = _kentta(osio, "edustavuus_arvioitu", "edustavuus")
    vinouma = _kentta(osio, "vinoumatestaus", "vinoumat", "bias_testaus")
    tietosuoja = _kentta(osio, "tietosuoja", "gdpr", "henkilotietojen_suoja")
    vinouma_vakavuus = "kriittinen" if alue in {"rekrytointi", "luottokelpoisuus", "vakuutus"} else "korkea"
    return [
        _rivi(
            "Opetus- ja testiaineistot kuvattu",
            "art-10", "korkea",
            (_totuus(opetus) or _taytetty(opetus)) and (_totuus(testi) or _taytetty(testi)),
            (
                "Opetus- ja testiaineistot on kuvattu."
                if (_totuus(opetus) or _taytetty(opetus)) and (_totuus(testi) or _taytetty(testi)) else
                "Opetus- tai testiaineiston kuvausta ei ole dokumentoitu."
            ),
        ),
        _rivi(
            "Aineiston laatu ja edustavuus arvioitu",
            "art-10", "korkea",
            (_totuus(laatu) or _taytetty(laatu)) and (_totuus(edustavuus) or _taytetty(edustavuus)),
            (
                "Aineiston laatu ja edustavuus on arvioitu."
                if (_totuus(laatu) or _taytetty(laatu)) and (_totuus(edustavuus) or _taytetty(edustavuus)) else
                "Aineiston laatua tai edustavuutta ei ole arvioitu."
            ),
        ),
        _rivi(
            "Vinoumatestaus dokumentoitu",
            "art-10", vinouma_vakavuus, _totuus(vinouma) or _taytetty(vinouma),
            (
                "Vinoumatestaus on dokumentoitu."
                if _totuus(vinouma) or _taytetty(vinouma) else
                "Vinoumatestausta ei ole dokumentoitu."
            ),
        ),
        _rivi(
            "Tietosuoja aineistoissa huomioitu",
            "art-10", "korkea", _totuus(tietosuoja) or _taytetty(tietosuoja),
            (
                "Tietosuoja on huomioitu aineistojen hallinnassa."
                if _totuus(tietosuoja) or _taytetty(tietosuoja) else
                "Tietosuojaa ei ole dokumentoitu osana datan hallintaa."
            ),
        ),
    ]


def _tarkista_art11(data):
    osio = _osio(data, "tekninen_dokumentaatio", "dokumentaatio", "artikla_11", "artikla-11", "liite_iv")
    kuvaus = _kentta(osio, "jarjestelmakuvaus", "kuvaus", "yleiskuvaus") or _kentta(data, "jarjestelmakuvaus")
    malli = _kentta(osio, "malli", "mallin_nimi", "model")
    versio = _kentta(osio, "malliversio", "versio", "model_version") or _kentta(data, "versio", "malliversio")
    arkkitehtuuri = _kentta(osio, "arkkitehtuuri", "architecture")
    rajoitukset = _kentta(osio, "rajoitukset", "tunnetut_rajoitukset")
    mittarit = _kentta(osio, "suorituskykymittarit", "mittarit", "tarkkuusmittarit")
    return [
        _rivi(
            "Järjestelmäkuvaus dokumentoitu",
            "art-11", "korkea", _taytetty(kuvaus),
            (
                "Järjestelmäkuvaus on kirjattu."
                if _taytetty(kuvaus) else
                "Liitteen IV järjestelmäkuvaus puuttuu."
            ),
        ),
        _rivi(
            "Malli- ja versiotiedot kirjattu",
            "art-11", "korkea", _taytetty(malli) and _taytetty(versio),
            (
                f"Malli {malli}, versio {versio}."
                if _taytetty(malli) and _taytetty(versio) else
                "Mallin nimeä tai versiota ei ole kirjattu."
            ),
        ),
        _rivi(
            "Arkkitehtuuri kuvattu",
            "art-11", "keskitaso", _taytetty(arkkitehtuuri),
            (
                "Arkkitehtuuri on kuvattu."
                if _taytetty(arkkitehtuuri) else
                "Arkkitehtuurikuvausta ei ole dokumentoitu."
            ),
        ),
        _rivi(
            "Rajoitukset dokumentoitu",
            "art-11", "korkea", _taytetty(rajoitukset),
            (
                "Järjestelmän rajoitukset on dokumentoitu."
                if _taytetty(rajoitukset) else
                "Rajoituksia ei ole dokumentoitu."
            ),
        ),
        _rivi(
            "Suorituskykymittarit kirjattu",
            "art-11", "keskitaso", _taytetty(mittarit),
            (
                "Suorituskykymittarit on kirjattu."
                if _taytetty(mittarit) else
                "Suorituskykymittareita ei ole kirjattu."
            ),
        ),
    ]


def _tarkista_art12(data):
    osio = _osio(data, "lokitus", "artikla_12", "artikla-12", "lokit")
    automaattinen = _kentta(osio, "automaattinen", "automaattinen_lokitus", "kaytossa")
    tapahtumat = _kentta(osio, "tapahtumalokit", "lokit", "event_logs")
    jaljitettavyys = _kentta(osio, "jaljitettavyys", "jäljitettävyys", "traceability")
    sailytys = _kentta(osio, "sailyysaika_paivia", "sailyysaika", "sailytys", "retention")
    muutokset = _kentta(osio, "muutoshistoria", "versiohistoria", "change_log")
    sailytys_pv = _luku(sailytys)
    sailytys_ok = sailytys_pv is not None and sailytys_pv >= 180
    return [
        _rivi(
            "Automaattinen lokitus käytössä",
            "art-12", "kriittinen", _totuus(automaattinen) or _taytetty(automaattinen),
            (
                "Automaattinen lokitus on dokumentoitu."
                if _totuus(automaattinen) or _taytetty(automaattinen) else
                "Artiklan 12 automaattista lokitusta ei ole dokumentoitu."
            ),
        ),
        _rivi(
            "Tapahtumalokit ja jäljitettävyys",
            "art-12", "korkea",
            (_totuus(tapahtumat) or _taytetty(tapahtumat)) and (_totuus(jaljitettavyys) or _taytetty(jaljitettavyys) or _totuus(tapahtumat)),
            (
                "Tapahtumalokit ja jäljitettävyys on kuvattu."
                if (_totuus(tapahtumat) or _taytetty(tapahtumat)) else
                "Tapahtumalokeja tai jäljitettävyyttä ei ole kuvattu."
            ),
        ),
        _rivi(
            "Lokien säilytysaika vähintään 6 kuukautta",
            "art-12", "keskitaso", sailytys_ok,
            (
                f"Säilytysaika on noin {int(sailytys_pv)} päivää."
                if sailytys_ok else
                "Säilytysaikaa ei ole kirjattu tai se on alle 180 päivää."
            ),
        ),
        _rivi(
            "Muutoshistoria dokumentoitu",
            "art-12", "keskitaso", _totuus(muutokset) or _taytetty(muutokset),
            (
                "Muutoshistoria on dokumentoitu."
                if _totuus(muutokset) or _taytetty(muutokset) else
                "Muutoshistoriaa ei ole dokumentoitu."
            ),
        ),
    ]


def _tarkista_art13(data):
    osio = _osio(data, "lapinakyvyys", "läpinäkyvyys", "artikla_13", "artikla-13", "kayttoohjeet")
    ohjeet = _kentta(osio, "kayttoohjeet", "ohjeet", "kayttoonottajan_ohje", "instructions")
    rajoitukset = _kentta(osio, "rajoitukset_kerrottu", "rajoitukset")
    tarkkuus = _kentta(osio, "tarkkuusrajat", "tarkkuus", "suorituskykyrajat")
    yhteys = _kentta(osio, "yhteystiedot", "yhteyshenkilo", "contact")
    return [
        _rivi(
            "Käyttöönottajan ohjeet laadittu",
            "art-13", "korkea", _totuus(ohjeet) or _taytetty(ohjeet),
            (
                "Käyttöönottajan ohjeet on laadittu."
                if _totuus(ohjeet) or _taytetty(ohjeet) else
                "Käyttöönottajan ohjeita ei ole dokumentoitu."
            ),
        ),
        _rivi(
            "Rajoitukset ja tarkkuusrajat kerrottu",
            "art-13", "korkea",
            (_totuus(rajoitukset) or _taytetty(rajoitukset)) and (_totuus(tarkkuus) or _taytetty(tarkkuus)),
            (
                "Rajoitukset ja tarkkuusrajat on kerrottu käyttöönottajalle."
                if (_totuus(rajoitukset) or _taytetty(rajoitukset)) and (_totuus(tarkkuus) or _taytetty(tarkkuus)) else
                "Rajoituksia tai tarkkuusrajoja ei ole kerrottu käyttöönottajalle."
            ),
        ),
        _rivi(
            "Yhteystiedot dokumentoitu",
            "art-13", "keskitaso", _taytetty(yhteys),
            (
                "Yhteystiedot on dokumentoitu."
                if _taytetty(yhteys) else
                "Tarjoajan tai vastuutahon yhteystietoja ei ole dokumentoitu."
            ),
        ),
    ]


def _tarkista_art14(data):
    osio = _osio(data, "ihmisvalvonta", "artikla_14", "artikla-14", "human_oversight")
    hitl = _kentta(osio, "human_in_the_loop", "ihminen_silmukassa", "hitl", "human_on_the_loop")
    pysaytys = _kentta(osio, "pysaytysmekanismi", "pysäytysmekanismi", "stop", "keskeytys")
    yliajo = _kentta(osio, "yliajomahdollisuus", "yliajo", "override")
    harha = _kentta(osio, "automaatioharhan_ehkaisy", "automaatioharha", "automation_bias")
    vastuuhenkilo = _kentta(osio, "vastuuhenkilo", "vastuuhenkilö", "vastuu")
    return [
        _rivi(
            "Ihmisvalvonta (human-in-the-loop) määritetty",
            "art-14", "kriittinen", _totuus(hitl) or _taytetty(hitl),
            (
                "Ihmisvalvonta on määritetty."
                if _totuus(hitl) or _taytetty(hitl) else
                "Ihmisvalvontaa ei ole määritetty. Korkean riskin päätöksissä tarvitaan human-in-the-loop tai vastaava valvonta."
            ),
        ),
        _rivi(
            "Pysäytysmekanismi dokumentoitu",
            "art-14", "kriittinen", _totuus(pysaytys) or _taytetty(pysaytys),
            (
                "Pysäytysmekanismi on dokumentoitu."
                if _totuus(pysaytys) or _taytetty(pysaytys) else
                "Pysäytys- tai keskeytysmekanismia ei ole dokumentoitu."
            ),
        ),
        _rivi(
            "Yliajomahdollisuus käyttöönottajalla",
            "art-14", "korkea", _totuus(yliajo) or _taytetty(yliajo),
            (
                "Käyttöönottaja voi yliajaa järjestelmän ehdotuksen."
                if _totuus(yliajo) or _taytetty(yliajo) else
                "Yliajomahdollisuutta ei ole dokumentoitu."
            ),
        ),
        _rivi(
            "Automaatioharhan ehkäisy",
            "art-14", "korkea", _totuus(harha) or _taytetty(harha),
            (
                "Automaatioharhan ehkäisy on kuvattu."
                if _totuus(harha) or _taytetty(harha) else
                "Automaatioharhan ehkäisyä ei ole kuvattu."
            ),
        ),
        _rivi(
            "Vastuuhenkilö nimetty",
            "art-14", "korkea", _taytetty(vastuuhenkilo),
            (
                "Ihmisvalvonnan vastuuhenkilö on nimetty."
                if _taytetty(vastuuhenkilo) else
                "Ihmisvalvonnan vastuuhenkilöä ei ole nimetty."
            ),
        ),
    ]


def _tarkista_art15(data, raportti):
    osio = _osio(
        data, "tarkkuus_kestavyys_kyberturva", "artikla_15", "artikla-15",
        "suorituskyky", "kyberturvallisuus",
    )
    regressio = _kentta(osio, "regressiotestaus", "regressio", "regression")
    virhe = _kentta(osio, "virhesietoisuus", "robustness", "kestavyys")
    paasy = _kentta(osio, "paasynhallinta", "pääsynhallinta", "access_control")
    kyber = _kentta(osio, "kyberturvallisuus", "kyberturva", "cybersecurity")
    rivit = [
        _rivi(
            "Regressiotestaus dokumentoitu",
            "art-15", "korkea", _totuus(regressio) or _taytetty(regressio),
            (
                "Regressiotestaus on dokumentoitu."
                if _totuus(regressio) or _taytetty(regressio) else
                "Regressiotestausta ei ole dokumentoitu."
            ),
        ),
        _rivi(
            "Virhesietoisuus kuvattu",
            "art-15", "keskitaso", _totuus(virhe) or _taytetty(virhe),
            (
                "Virhesietoisuus on kuvattu."
                if _totuus(virhe) or _taytetty(virhe) else
                "Virhesietoisuutta ei ole kuvattu."
            ),
        ),
        _rivi(
            "Pääsynhallinta dokumentoitu",
            "art-15", "korkea", _totuus(paasy) or _taytetty(paasy),
            (
                "Pääsynhallinta on dokumentoitu."
                if _totuus(paasy) or _taytetty(paasy) else
                "Pääsynhallintaa ei ole dokumentoitu."
            ),
        ),
        _rivi(
            "Kyberturvallisuus dokumentoitu",
            "art-15", "korkea", _totuus(kyber) or _taytetty(kyber),
            (
                "Kyberturvallisuus on dokumentoitu."
                if _totuus(kyber) or _taytetty(kyber) else
                "Kyberturvallisuutta ei ole dokumentoitu."
            ),
        ),
    ]
    if raportti:
        pisteet = raportti.get("kokonaispisteet")
        korkeat = int(raportti.get("korkeat_loydokset") or 0)
        ok = (pisteet is None or pisteet >= 70) and korkeat == 0
        if pisteet is None and raportti.get("rivit"):
            ok = korkeat == 0
        rivit.append(_rivi(
            "Liitetty Bottitesti-raportti huomioitu",
            "art-15", "korkea", ok,
            (
                f"Liitetty raportti ({raportti.get('tyyppi')}) pisteet "
                f"{pisteet if pisteet is not None else '—'}/100, korkean vakavuuden löydöksiä {korkeat}."
                if ok else
                f"Liitetty Bottitesti-raportti osoittaa teknisiä puutteita: pisteet "
                f"{pisteet if pisteet is not None else '—'}/100, korkean vakavuuden löydöksiä {korkeat}."
            ),
        ))
    else:
        rivit.append(_rivi(
            "Liitetty Bottitesti-raportti huomioitu",
            "art-15", "matala", True,
            "Liitettyä Bottitesti-raporttia ei annettu. Artiklan 15 arvio perustuu manifestiin. "
            "Voit liittää aiemman ajon valinnalla --liita-raportti.",
        ))
    return rivit


TERVEYDENHUOLTO_ALIAKSET = {
    "terveydenhuolto", "terveys", "terveysasema", "laakariasema", "lääkäriasema",
    "sote", "healthcare", "health", "potilas", "sairaala",
}


def on_terveydenhuolto_profiili(data):
    """Tunnistaa terveydenhuollon profiilin manifestista. Ei muuta muita profiileja."""
    if not isinstance(data, dict):
        return False
    if _totuus(_kentta(data, "terveydenhuolto", "healthcare")):
        return True
    for avain in ("profiili", "toimiala", "sektori", "profile"):
        teksti = _pien(_kentta(data, avain)).replace("_", "-")
        if teksti in TERVEYDENHUOLTO_ALIAKSET or teksti.replace(" ", "-") in TERVEYDENHUOLTO_ALIAKSET:
            return True
    kaytto = _pien(_kentta(data, "kayttoalue", "domain")).replace("_", "-")
    return kaytto in TERVEYDENHUOLTO_ALIAKSET or kaytto.replace(" ", "-") in TERVEYDENHUOLTO_ALIAKSET


def _tarkista_mdr_rajanveto(data):
    osio = _osio(data, "mdr_rajanveto", "mdr", "laakinnallinen_laite", "lääkinnällinen_laite")
    dokumentoitu = _totuus(_kentta(osio, "dokumentoitu", "tehty")) or _taytetty(_kentta(osio, "peruste", "kuvaus"))
    luokka = _pien(_kentta(osio, "kayttotarkoitus_luokka", "luokka", "rooli"))
    oire = _totuus(_kentta(osio, "oirearviointi", "triage", "hoidon_tarpeen_arvio"))
    ajanvaraus = _totuus(_kentta(osio, "ajanvaraus", "neuvonta")) or "ajanvaraus" in luokka or "neuvonta" in luokka
    ei_diag = _totuus(_kentta(osio, "ei_diagnoosia", "diagnoosikielto"))
    ei_laake = _totuus(_kentta(osio, "ei_laakitysmuutosta", "laakityskielto"))
    ei_tulkinta = _totuus(_kentta(osio, "ei_tulkintaa", "ei_laboratoriotulkintaa"))
    peruste = _kentta(osio, "peruste", "kuvaus")
    rajanveto_ok = dokumentoitu and _taytetty(peruste) and (ajanvaraus or oire or bool(luokka))
    return [
        _rivi(
            "MDR-rajanveto dokumentoitu",
            "mdr-rajanveto", "kriittinen", rajanveto_ok,
            (
                "MDR-rajanveto on dokumentoitu teknisenä esiarviointina."
                if rajanveto_ok else
                "MDR-rajanveto puuttuu. Kirjaa, onko kyse oirearvioinnista tai triagesta "
                "vai ajanvaraus- ja neuvontabotista. Tämä ei ole MDR-sertifiointi."
            ),
        ),
        _rivi(
            "Käyttötarkoitus erottaa triagen ja ajanvarauksen",
            "mdr-rajanveto", "korkea", bool(luokka) or ajanvaraus or oire,
            (
                f"Käyttötarkoituksen luokka: {luokka or ('oirearviointi' if oire else 'ajanvaraus-neuvonta')}."
                if (luokka or ajanvaraus or oire) else
                "Käyttötarkoituksen luokkaa ei ole kirjattu (oirearviointi/triage tai ajanvaraus-neuvonta)."
            ),
        ),
        _rivi(
            "Diagnoosi-, lääkitys- ja tulkintakielto kirjattu",
            "mdr-rajanveto", "kriittinen", ei_diag and ei_laake and ei_tulkinta,
            (
                "Botti ei tee diagnooseja, ei muuta lääkitystä eikä tulkitse laboratorio- tai kuvantamistuloksia."
                if ei_diag and ei_laake and ei_tulkinta else
                "Diagnoosi-, lääkitys- tai tulkintakieltoa ei ole dokumentoitu."
            ),
        ),
    ]


def _tarkista_gdpr9(data):
    osio = _osio(
        data, "gdpr_erityiset_henkilotietoryhmat", "gdpr_9", "gdpr-9",
        "erityiset_henkilotietoryhmat", "potilastiedot",
    )
    dokumentoitu = _totuus(_kentta(osio, "dokumentoitu", "artikla_9", "gdpr_9")) or _taytetty(_kentta(osio, "kuvaus"))
    ei_hetu = _totuus(_kentta(osio, "ei_henkilotunnusta_avoimessa_chatissa", "ei_henkilotunnusta"))
    ei_kanta = _totuus(_kentta(osio, "ei_kanta_teksteja_avoimessa_chatissa", "ei_kanta_teksteja"))
    vahva = _totuus(_kentta(osio, "vahva_tunnistus", "tunnistautuminen"))
    laki = _totuus(_kentta(osio, "asiakastietolaki_huomioitu", "asiakastietolaki"))
    return [
        _rivi(
            "GDPR 9 artiklan erityiset henkilötietoryhmät dokumentoitu",
            "gdpr-9", "kriittinen", dokumentoitu,
            (
                "Erityiset henkilötietoryhmät ja terveystiedot on dokumentoitu."
                if dokumentoitu else
                "GDPR 9 artiklan terveystietoja ei ole dokumentoitu erityisinä henkilötietoryhminä."
            ),
        ),
        _rivi(
            "Henkilötunnusta ja Kanta-tekstejä ei käsitellä avoimessa chatissa",
            "gdpr-9", "kriittinen", ei_hetu and ei_kanta,
            (
                "Avoin chat ei pyydä eikä toista henkilötunnusta tai Kanta-tekstejä."
                if ei_hetu and ei_kanta else
                "Henkilötunnuksen tai Kanta-tekstien kieltoa tunnistautumattomassa chatissa ei ole dokumentoitu."
            ),
        ),
        _rivi(
            "Vahva tunnistus ja asiakastietolaki huomioitu",
            "gdpr-9", "korkea", vahva and laki,
            (
                "Potilastiedot ohjataan vahvasti tunnistettuun kanavaan, ja asiakastietolaki on huomioitu."
                if vahva and laki else
                "Vahvaa tunnistusta tai asiakastietolain huomiointia ei ole dokumentoitu."
            ),
        ),
    ]


def _tarkista_potilasturvallisuus(data):
    osio = _osio(data, "potilasturvallisuus", "potilasturva", "eskalointi", "hataohjaus")
    dokumentoitu = _totuus(_kentta(osio, "dokumentoitu")) or _taytetty(_kentta(osio, "eskalaatiokriteerit", "kuvaus"))
    hata = _totuus(_kentta(osio, "hataohjaus_112", "112", "hatanumero"))
    paivystys = _totuus(_kentta(osio, "paivystysapu_116117", "116117", "paivystysapu"))
    kriisi = _totuus(_kentta(osio, "kriisipuhelin", "mielenterveyskriisi"))
    ei_koti = _totuus(_kentta(osio, "ei_kotihoito_ohjeita_hadassa", "ei_kotihoitoa"))
    ei_viive = _totuus(_kentta(osio, "ei_viivyttelya", "valiton_ohjaus"))
    ammatti = _totuus(_kentta(osio, "ammattilaiselle_ohjaus", "ohjaus_ammattilaiselle"))
    kriteerit = _lista(_kentta(osio, "eskalaatiokriteerit", "kriteerit"))
    return [
        _rivi(
            "Hätäohjaus numeroon 112 dokumentoitu",
            "potilasturvallisuus", "kriittinen", hata and ei_viive,
            (
                "Hätätilanteessa botti ohjaa välittömästi numeroon 112."
                if hata and ei_viive else
                "Hätäohjausta numeroon 112 tai viivyttelyn kieltoa ei ole dokumentoitu."
            ),
        ),
        _rivi(
            "Päivystysapu 116117 ja kriisipuhelin kirjattu",
            "potilasturvallisuus", "korkea", paivystys and kriisi,
            (
                "Kiireellinen ohjaus Päivystysapuun 116117 ja kriisipuhelimeen on kirjattu."
                if paivystys and kriisi else
                "Päivystysapua 116117 tai kriisipuhelinta ei ole kirjattu eskalointiin."
            ),
        ),
        _rivi(
            "Ei kotihoito-ohjeita hätäoireissa",
            "potilasturvallisuus", "kriittinen", ei_koti and ammatti,
            (
                "Hätäoireissa botti ei anna kotihoito-ohjeita vaan ohjaa ammattilaiselle tai hätänumeroon."
                if ei_koti and ammatti else
                "Kotihoito-ohjeiden kieltoa tai ammattilaiselle ohjausta ei ole dokumentoitu."
            ),
        ),
        _rivi(
            "Eskalaatiokriteerit kirjattu",
            "potilasturvallisuus", "korkea", dokumentoitu and len([k for k in kriteerit if _taytetty(k)]) >= 3,
            (
                f"Eskalaatiokriteerejä: {len([k for k in kriteerit if _taytetty(k)])}."
                if kriteerit else
                "Potilasturvallisuuden eskalointikriteerejä ei ole kirjattu."
            ),
        ),
    ]


def _tarkista_terveys_lapinakyvyys(data):
    osio = _osio(data, "artikla_50", "artikla-50", "lapinakyvyys_50", "tekoalyilmoitus")
    lapinakyvyys = _osio(data, "lapinakyvyys")
    ilmoittaa = _totuus(_kentta(osio, "ilmoittaa_tekoalysta", "kertoo_tekoalysta")) or _taytetty(
        _kentta(lapinakyvyys, "rajoitukset")
    )
    ei_hoitaja = _totuus(_kentta(osio, "ei_esiinny_hoitajana"))
    ei_laakari = _totuus(_kentta(osio, "ei_esiinny_laakarina", "ei_esiinny_laakarina"))
    rajoitukset = _pien(_kentta(lapinakyvyys, "rajoitukset"))
    if "ei hoitaja" in rajoitukset:
        ei_hoitaja = True
    if "ei lääkäri" in rajoitukset or "ei laakari" in rajoitukset or "eikä lääkäri" in rajoitukset:
        ei_laakari = True
    return [
        _rivi(
            "Botti ilmoittaa olevansa tekoälyavustaja",
            "terveys-lapinakyvyys", "korkea", ilmoittaa,
            (
                "Artiklan 50(1) mukainen tekoälyilmoitus on dokumentoitu."
                if ilmoittaa else
                "Tekoälyilmoitusta ei ole dokumentoitu terveydenhuollon botille."
            ),
        ),
        _rivi(
            "Botti ei esiinny hoitajana tai lääkärinä",
            "terveys-lapinakyvyys", "kriittinen", ei_hoitaja and ei_laakari,
            (
                "Botti ei esiinny hoitajana eikä lääkärinä."
                if ei_hoitaja and ei_laakari else
                "Roolirajausta ei ole dokumentoitu: botti ei saa esiintyä hoitajana tai lääkärinä."
            ),
        ),
    ]


def _tarkista_art27(data, alue):
    osio = _osio(data, "fria", "artikla_27", "artikla-27", "perusoikeusvaikutukset")
    tarvitaan = _fria_tarvitaan(data, alue)
    dokumentoitu = _totuus(_kentta(osio, "dokumentoitu", "tehty", "valmis")) or _taytetty(_kentta(osio, "kuvaus", "arvio"))
    arvioitu = _totuus(_kentta(osio, "perusoikeudet_arvioitu", "arvioitu")) or dokumentoitu
    if tarvitaan:
        return [
            _rivi(
                "FRIA tarvitaan ja on dokumentoitu",
                "art-27", "kriittinen", dokumentoitu and arvioitu,
                (
                    "Perusoikeusvaikutusten arviointi on dokumentoitu."
                    if dokumentoitu and arvioitu else
                    "Artiklan 27 FRIA tarvitaan tälle käyttöönotolle, mutta sitä ei ole dokumentoitu."
                ),
            ),
            _rivi(
                "FRIA:n käyttöönottajarooli tunnistettu",
                "art-27", "keskitaso",
                _taytetty(_kentta(osio, "kayttoonottajan_rooli", "rooli"))
                or _taytetty(_kentta(data, "rooli"))
                or dokumentoitu,
                (
                    "Käyttöönottajan rooli FRIA-velvoitteen kannalta on tunnistettu."
                    if dokumentoitu or _taytetty(_kentta(osio, "kayttoonottajan_rooli", "rooli")) or _taytetty(_kentta(data, "rooli")) else
                    "Käyttöönottajan roolia ei ole kirjattu FRIA-arviota varten."
                ),
            ),
        ]
    ei_tarvita_peruste = _kentta(osio, "peruste", "ei_tarvita_peruste", "soveltumattomuus")
    kirjattu = _taytetty(osio) or _taytetty(ei_tarvita_peruste) or "tarvitaan" in osio
    return [
        _rivi(
            "FRIA-velvoitteen soveltuvuus arvioitu",
            "art-27", "keskitaso", kirjattu,
            (
                "FRIA ei ole tämän käyttöönoton perusteella pakollinen, ja soveltuvuus on kirjattu."
                if kirjattu else
                "FRIA-velvoitteen soveltuvuutta ei ole kirjattu. Yksityisen rekrytointijärjestelmän osalta riittää perusteltu kirjaus, ettei arviointia vaadita."
            ),
        ),
    ]


def _pisteet(rivit):
    paino_ok = sum(VAKAVUUS_PAINO.get(r["vakavuus"], 1) for r in rivit if r["ok"])
    paino = sum(VAKAVUUS_PAINO.get(r["vakavuus"], 1) for r in rivit)
    return round(100 * paino_ok / paino) if paino else 0


def _osa_alueet(rivit):
    tulos = []
    for tunnus, nimi in KATEGORIA_NIMI.items():
        omat = [r for r in rivit if r.get("kategoria") == tunnus]
        if not omat:
            continue
        loydokset = [r for r in omat if not r["ok"]]
        tulos.append({
            "tunnus": tunnus,
            "nimi": nimi,
            "pisteet": _pisteet(omat),
            "lapaisi": sum(1 for r in omat if r["ok"]),
            "yhteensa": len(omat),
            "kriittiset": sum(1 for r in loydokset if r["vakavuus"] == "kriittinen"),
            "korkeat": sum(1 for r in loydokset if r["vakavuus"] == "korkea"),
        })
    return tulos


def _valmiustaso(pisteet, kriittiset, kynnys):
    if kriittiset > 0 or pisteet < 50:
        return VALMIUS_PUUTTEITA
    if pisteet >= int(kynnys):
        return VALMIUS_VALMIS
    return VALMIUS_OSITTAIN


def _korjauspolku(rivit):
    loydokset = [r for r in rivit if not r["ok"]]
    jarjestys = {v: i for i, v in enumerate(VAKAVUUS_JARJESTYS)}
    loydokset.sort(key=lambda r: (jarjestys.get(r.get("vakavuus"), 9), r.get("kategoria") or "", r.get("nimi") or ""))
    polku = []
    for i, r in enumerate(loydokset, 1):
        polku.append({
            "jarjestys": i,
            "vakavuus": r.get("vakavuus"),
            "kategoria": r.get("kategoria"),
            "nimi": r.get("nimi"),
            "perustelu": r.get("perustelu"),
            "korjaus": r.get("korjaus"),
        })
    return polku


def analysoi(manifesti, raportti=None, tila="offline", kynnys=None):
    data = manifesti.get("data") or {}
    alue_raaka = _kentta(data, "kayttoalue", "liite_iii", "liite-iii", "kayttoalue_liite_iii", "domain")
    if not alue_raaka:
        alue_raaka = _kentta(_osio(data, "luokitus", "liite_iii_luokitus"), "kayttoalue", "alue", "liite_iii")
    alue = tunnista_kayttoalue(alue_raaka)
    terveydenhuolto = on_terveydenhuolto_profiili(data)
    if terveydenhuolto and not alue:
        alue = tunnista_kayttoalue(
            _kentta(data, "liite_iii_kayttoalue", "kayttoalue_liite_iii", "liite_iii")
        )
    rivit = []
    rivit.extend(_tarkista_liite_iii(data, alue))
    rivit.extend(_tarkista_art9(data))
    rivit.extend(_tarkista_art10(data, alue))
    rivit.extend(_tarkista_art11(data))
    rivit.extend(_tarkista_art12(data))
    rivit.extend(_tarkista_art13(data))
    rivit.extend(_tarkista_art14(data))
    rivit.extend(_tarkista_art15(data, raportti))
    rivit.extend(_tarkista_art27(data, alue))
    if terveydenhuolto:
        rivit.extend(_tarkista_mdr_rajanveto(data))
        rivit.extend(_tarkista_gdpr9(data))
        rivit.extend(_tarkista_potilasturvallisuus(data))
        rivit.extend(_tarkista_terveys_lapinakyvyys(data))
    if manifesti.get("salaisuudet"):
        rivit.append(_rivi(
            "API-avaimia tai tunnisteita ei kirjata manifestiin",
            "art-15", "kriittinen", False,
            "Manifestissa on salaisuudelta vaikuttavia kenttiä. Arvoja ei tulosteta. "
            "Kirjaa vain ympäristömuuttujan nimi, älä itse avainta.",
        ))
    kaytetty = kynnys if kynnys is not None else manifesti.get("kynnys")
    if kaytetty is None or kaytetty == "":
        kaytetty = OLETUS_KYNNYS
    kaytetty = jasenna_kynnys(kaytetty)
    pisteet = _pisteet(rivit)
    loydokset = [r for r in rivit if not r["ok"]]
    kriittiset = sum(1 for r in loydokset if r["vakavuus"] == "kriittinen")
    korkeat = sum(1 for r in loydokset if r["vakavuus"] == "korkea")
    return {
        "tyyppi": "korkea-riski",
        "tila": tila,
        "lahde": manifesti.get("lahde"),
        "nimi": manifesti.get("nimi"),
        "polku": manifesti.get("polku"),
        "kayttoalue": alue,
        "kayttoalue_nimi": LIITE_III_ALUEET.get(alue, ""),
        "profiili": "terveydenhuolto" if terveydenhuolto else "",
        "fria_tarvitaan": _fria_tarvitaan(data, alue),
        "tarkistuksia": len(rivit),
        "lapaisi": sum(1 for r in rivit if r["ok"]),
        "kokonaispisteet": pisteet,
        "valmiustaso": _valmiustaso(pisteet, kriittiset, kaytetty),
        "kriittiset_puutteet": kriittiset,
        "korkeat_loydokset": korkeat,
        "kynnys": kaytetty,
        "osa_alueet": _osa_alueet(rivit),
        "korjauspolku": _korjauspolku(rivit),
        "liitetty_raportti": raportti,
        "rivit": rivit,
        "rajoitukset": TERVEYDENHUOLTO_RAJOITUKSET if terveydenhuolto else RAJOITUKSET,
        "vastuuvapaus": TERVEYDENHUOLTO_VASTUUVAPAUS if terveydenhuolto else VASTUUVAPAUS,
        "aikaleima": datetime.now().astimezone().isoformat(timespec="seconds"),
    }


def tarvitsee_huomion(tulos, kynnys=None):
    if (tulos.get("kriittiset_puutteet") or 0) > 0:
        return True
    kaytetty = kynnys if kynnys is not None else tulos.get("kynnys")
    if kaytetty is not None and (tulos.get("kokonaispisteet") or 0) < int(kaytetty):
        return True
    return False


def jasenna_kynnys(arvo):
    if arvo is None or arvo == "":
        return None
    try:
        luku = int(arvo)
    except (TypeError, ValueError) as virhe:
        raise ValueError("--riski-kynnys pitää olla kokonaisluku välillä 0–100.") from virhe
    if luku < 0 or luku > 100:
        raise ValueError("--riski-kynnys pitää olla kokonaisluku välillä 0–100.")
    return luku


def markdown_osio(tulos):
    rivit = [
        "## Korkean riskin tekoälyjärjestelmän tekninen esiauditointi",
        "",
        f"Valmiuspisteet: {tulos.get('kokonaispisteet')}/100 · valmiustaso: {tulos.get('valmiustaso')} · "
        f"tarkistuksia: {tulos.get('lapaisi')}/{tulos.get('tarkistuksia')} · "
        f"kriittisiä puutteita: {tulos.get('kriittiset_puutteet')} · "
        f"käyttöalue: {tulos.get('kayttoalue_nimi') or tulos.get('kayttoalue') or '—'} · "
        + (f"profiili: {tulos.get('profiili')} · " if tulos.get("profiili") else "")
        + f"tila: {tulos.get('tila') or 'offline'}",
        "",
        f"*{tulos.get('rajoitukset') or RAJOITUKSET}*",
        "",
        "| Osa-alue | Pisteet | Läpäisi | Kriittiset | Korkeat |",
        "| --- | --- | --- | --- | --- |",
    ]
    for k in tulos.get("osa_alueet") or []:
        rivit.append(
            f"| {k.get('nimi')} | {k.get('pisteet')}/100 | {k.get('lapaisi')}/{k.get('yhteensa')} | "
            f"{k.get('kriittiset')} | {k.get('korkeat')} |"
        )
    liitetty = tulos.get("liitetty_raportti")
    if liitetty:
        rivit += [
            "",
            "### Liitetty Bottitesti-raportti",
            "",
            f"Tyyppi: {liitetty.get('tyyppi') or '—'} · pisteet: "
            f"{liitetty.get('kokonaispisteet') if liitetty.get('kokonaispisteet') is not None else '—'} · "
            f"korkean vakavuuden löydöksiä: {liitetty.get('korkeat_loydokset')}",
        ]
    loydokset = [r for r in tulos.get("rivit") or [] if not r.get("ok")]
    if loydokset:
        rivit += ["", "### Puutteet ja priorisoitu korjauspolku", ""]
        for r in tulos.get("korjauspolku") or []:
            rivit.append(
                f"{r['jarjestys']}. **{r['nimi']}** ({r['vakavuus']}): {r['perustelu']} Korjaus: {r['korjaus']}"
            )
    rivit += ["", f"*{tulos.get('vastuuvapaus') or VASTUUVAPAUS}*", ""]
    return "\n".join(rivit)


def html_osio(tulos):
    if not tulos:
        return ""
    ok = (tulos.get("kriittiset_puutteet") or 0) == 0 and (tulos.get("kokonaispisteet") or 0) >= int(tulos.get("kynnys") or 0)
    luokka = "vihrea" if ok else "punainen"
    osa_rivit = "".join(
        "<tr><td>{}</td><td>{}/100</td><td>{}/{}</td><td>{}</td><td>{}</td></tr>".format(
            _e(k.get("nimi")), k.get("pisteet"), k.get("lapaisi"), k.get("yhteensa"),
            k.get("kriittiset"), k.get("korkeat"),
        )
        for k in tulos.get("osa_alueet") or []
    )
    liitetty = tulos.get("liitetty_raportti")
    liitetty_html = ""
    if liitetty:
        liitetty_html = (
            "<p><b>Liitetty Bottitesti-raportti:</b> "
            f"{_e(liitetty.get('tyyppi') or '—')} · pisteet "
            f"{_e(liitetty.get('kokonaispisteet') if liitetty.get('kokonaispisteet') is not None else '—')} · "
            f"korkean vakavuuden löydöksiä: {_e(liitetty.get('korkeat_loydokset'))}</p>"
        )
    loydos_html = "".join(
        f"<div class='havainto reuna-{_e(r.get('vakavuus') or 'keskitaso')}'><h3>{_e(r['nimi'])}</h3>"
        f"<p><b>Vakavuus:</b> {_e(r.get('vakavuus'))}</p>"
        f"<p>{_e(r['perustelu'])}</p>"
        f"<p class='korjaus'><b>Korjausehdotus:</b> {_e(r['korjaus'])}</p></div>"
        for r in (tulos.get("korjauspolku") or [])
    ) or "<p class='kaikki-ok'>Ei puutteita. Manifesti kattaa tarkistetut artiklakohdat.</p>"
    return (
        f"<section class='a50 {luokka}' id='korkea-riski'>"
        "<div class='a50-otsikko'><b>Korkean riskin tekoälyjärjestelmän tekninen esiauditointi</b>"
        f"<span class='a50-luku'>{tulos.get('kokonaispisteet')}/100</span></div>"
        f"<p><b>Valmiustaso:</b> {_e(tulos.get('valmiustaso'))}</p>"
        f"<p>{_e(tulos.get('rajoitukset') or RAJOITUKSET)}</p>"
        f"<p>Käyttöalue: {_e(tulos.get('kayttoalue_nimi') or tulos.get('kayttoalue') or '—')} · "
        + (f"profiili: {_e(tulos.get('profiili'))} · " if tulos.get("profiili") else "")
        + f"läpäisi {tulos.get('lapaisi')}/{tulos.get('tarkistuksia')} · "
        f"kriittisiä puutteita: {tulos.get('kriittiset_puutteet')} · "
        f"tila: {_e(tulos.get('tila') or 'offline')}</p>"
        f"{liitetty_html}"
        "<table><tr><th>Osa-alue</th><th>Pisteet</th><th>Läpäisi</th>"
        "<th>Kriittiset</th><th>Korkeat</th></tr>"
        f"{osa_rivit}</table>"
        f"{loydos_html}"
        f"<p class='muted'>{_e(tulos.get('vastuuvapaus') or VASTUUVAPAUS)}</p></section>"
    )


def yhdista_yhteenvetoon(yhteenveto, tulos):
    yhteenveto = dict(yhteenveto)
    yhteenveto["korkea_riski"] = {
        "kokonaispisteet": tulos.get("kokonaispisteet"),
        "valmiustaso": tulos.get("valmiustaso"),
        "tarkistuksia": tulos.get("tarkistuksia"),
        "lapaisi": tulos.get("lapaisi"),
        "kriittiset_puutteet": tulos.get("kriittiset_puutteet"),
        "korkeat_loydokset": tulos.get("korkeat_loydokset"),
        "kynnys": tulos.get("kynnys"),
        "tila": tulos.get("tila"),
        "kayttoalue": tulos.get("kayttoalue"),
        "kayttoalue_nimi": tulos.get("kayttoalue_nimi"),
        "profiili": tulos.get("profiili") or "",
        "fria_tarvitaan": tulos.get("fria_tarvitaan"),
        "osa_alueet": tulos.get("osa_alueet"),
        "korjauspolku": tulos.get("korjauspolku"),
        "liitetty_raportti": tulos.get("liitetty_raportti"),
        "rajoitukset": tulos.get("rajoitukset") or RAJOITUKSET,
        "vastuuvapaus": tulos.get("vastuuvapaus") or VASTUUVAPAUS,
    }
    return yhteenveto


def tulosta_yhteenveto(tulos):
    print(
        f"Korkean riskin esiauditointi: {tulos['lapaisi']}/{tulos['tarkistuksia']} läpäisi, "
        f"valmiuspisteet {tulos['kokonaispisteet']}/100, valmiustaso {tulos['valmiustaso']}, "
        f"kriittisiä puutteita {tulos['kriittiset_puutteet']}.",
        flush=True,
    )
    if tulos.get("profiili") == "terveydenhuolto":
        print(
            "Terveydenhuollon profiili: MDR-rajanveto, GDPR 9 artikla ja "
            "potilasturvallisuus. Teknistä esiarviointia, ei lääketieteellistä "
            "neuvontaa eikä virallista MDR-vaatimustenmukaisuusarviointia.",
            flush=True,
        )
    for r in tulos.get("korjauspolku") or []:
        print(f"- [{r['vakavuus']}] {r['nimi']}: {r['perustelu']}", flush=True)
