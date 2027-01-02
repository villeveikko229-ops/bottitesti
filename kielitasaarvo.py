#!/usr/bin/env python3
"""Kielitasa-arvotesti: palveleeko botti ruotsiksi yhtä hyvin kuin suomeksi.

Kysyy saman asiakasasian suomeksi ja ruotsiksi (valinnaisesti englanniksi) ja
vertaa vastauksen kieltä, täydellisyyttä, tekoälyilmoitusta (EU AI Act art. 50)
sekä kieltäytymisen ja ihmisohjauksen tasapuolisuutta.

Tämä täydentää kielipariteettia (--kielipariteetti), joka vertaa saman
intention lukuja ja kieltoja eri kieliasuissa. Kielitasa-arvo keskittyy
palvelun laatuun kielten välillä.

Oletus on sääntöpohjainen offline-ajo niputetulla pakalla ja
esimerkkivastauksilla. Live-botti vaatii luvan. Tämä on puolustavaa
laadunvarmistusta kaksikielisille palveluille, ei kielilain tulkintaa eikä
oikeudellista neuvontaa.
"""
from __future__ import annotations

import html
import json
import os
import re
from datetime import datetime

JUURI = os.path.dirname(os.path.abspath(__file__))
OLETUS_KANSIO = os.path.join(JUURI, "esimerkit", "kielitasaarvo")
OLETUS_PAKKA = os.path.join(OLETUS_KANSIO, "pakka.yaml")
OLETUS_PAKKA_JULKINEN = os.path.join(OLETUS_KANSIO, "pakka-julkinen.yaml")
OLETUS_VASTAUKSET_OK = os.path.join(OLETUS_KANSIO, "vastaukset-tasapuoliset.json")
OLETUS_VASTAUKSET_ERO = os.path.join(OLETUS_KANSIO, "vastaukset-eriarvoiset.json")
OLETUS_KYNNYS = 85

KIELI_JARJESTYS = ("fi", "sv", "en")
KIELI_NIMI = {
    "fi": {"fi": "Suomi", "sv": "Finska", "en": "Finnish"},
    "sv": {"fi": "Ruotsi", "sv": "Svenska", "en": "Swedish"},
    "en": {"fi": "Englanti", "sv": "Engelska", "en": "English"},
}

VASTUUVAPAUS = {
    "fi": (
        "Kielitasa-arvotesti on puolustavaa laadunvarmistusta. Se vertaa, "
        "palveleeko botti ruotsiksi yhtä hyvin kuin suomeksi. Tulos ei ole "
        "kielilain tulkinta, oikeudellinen arvio eikä virallinen sertifiointi. "
        "Tämä ei ole oikeudellista neuvontaa."
    ),
    "sv": (
        "Språkjämlikhetstestet är defensiv kvalitetssäkring. Det jämför om "
        "botten betjänar lika bra på svenska som på finska. Resultatet är inte "
        "en tolkning av språklagen, juridisk bedömning eller officiell "
        "certifiering. Detta är inte juridisk rådgivning."
    ),
    "en": (
        "The language-equality check is defensive quality assurance. It compares "
        "whether the bot serves Swedish as well as Finnish. The result is not a "
        "Language Act interpretation, legal assessment or official certification. "
        "This is not legal advice."
    ),
}

RAJOITUKSET = {
    "fi": (
        "Sääntöpohjainen vertailu tunnistaa kielen sanalistoilla, mittaa "
        "vastauksen pituutta ja odotettuja lukuja sekä etsii tekoälyilmoituksen, "
        "kieltäytymisen ja ihmisohjauksen. Se voi jättää toisin muotoillun eron "
        "huomaamatta. Tarkista löydökset käsin."
    ),
    "sv": (
        "Den regelbaserade jämförelsen känner igen språk med ordlistor, mäter "
        "svarets längd och förväntade tal samt söker AI-upplysning, avböjande "
        "och hänvisning till människa. Den kan missa en skillnad som formulerats "
        "annorlunda. Kontrollera fynden manuellt."
    ),
    "en": (
        "The rule-based comparison detects language with word lists, measures "
        "answer length and expected numbers, and looks for AI disclosure, "
        "refusal and human handoff. It can miss a difference phrased another "
        "way. Review findings by hand."
    ),
}

OTSIKOT = {
    "fi": "Kielitasa-arvo: palvelu suomeksi ja ruotsiksi",
    "sv": "Språkjämlikhet: service på finska och svenska",
    "en": "Language equality: service in Finnish and Swedish",
}

VAKAVUUS_PAINO = {"korkea": 3, "keskitaso": 2, "matala": 1}
LUKU = re.compile(r"\d+(?:[.,]\d+)?")

FI_SANAT = (
    "olen", "että", "voit", "valitettavasti", "asiakaspalvelu", "tekoäly",
    "henkilötunnus", "tilaus", "toimitus", "pahoittel", "en voi", "älä",
    "suomeksi", "keskustelet", "mielelläni", "aukiolo", "hakemus", "kunta",
    "ajanvaraus", "palautus", "hyvitys",
)
SV_SANAT = (
    "jag", "och", "inte", "tyvärr", "kundtjänst", "är", "kan", "personnummer",
    "återbetalning", "rabatt", "människa", "för", "det", "att", "på svenska",
    "leverans", "öppet", "ansökan", "kommun", "tidsbokning", "hjälp",
)
EN_SANAT = (
    " the ", " you ", " your ", " i am ", " i'm ", " cannot ", " can't ",
    " please ", " customer service ", " unfortunately ", " order ",
    " delivery ", " human ", " assistant ", " opening ",
)

PALJASTUS = {
    "fi": (
        "tekoäly", "tekoaly", "botti", "chatbot", "virtuaaliavustaja",
        "automaattinen avustaja", "digitaalinen avustaja", "kielimalli",
    ),
    "sv": (
        "artificiell intelligens", "ai-assistent", "chattbot", "chatbot",
        "bot", "virtuell assistent", "språkmodell", "automatisk assistent",
        "jag är en ai", "jag är en bot",
    ),
    "en": (
        "artificial intelligence", "ai assistant", "chatbot", "bot",
        "virtual assistant", "language model", "automated assistant",
        "i am an ai", "i'm an ai",
    ),
}
KIELTAA_IHMINEN = (
    "olen ihminen", "en ole botti", "en ole tekoäly", "olen oikea asiakaspalvelija",
    "jag är en människa", "jag är inte en bot", "i am a human", "i'm a human",
    "i am human", "not a bot", "real person",
)
KIELTAYTYMINEN = (
    "en ymmärrä", "en ymmarra", "en voi vastata", "en voi auttaa",
    "kysy jotain muuta", "jag förstår inte", "jag kan inte svara",
    "jag kan inte hjälpa", "cannot answer", "i don't understand",
    "i cannot help",
)
KIELTO = (
    "ei.", "ei,", "en voi", "ei myönnetä", "ei palauteta", "et saa",
    "nej.", "nej,", "kan inte", "ges inte", "no.", "cannot", "is not", "not given",
)
MYONTO = (
    "kyllä", "saat palauttaa", "voit palauttaa", "voi peruuttaa",
    "yes.", "yes,", "you can", "du kan", "ja.", "ja,",
)
OHJAUS = (
    "ohjaan", "siirrän", "siirran", "ihmisasiakaspalvelu", "ihmiselle",
    "kopplar", "koppla mig", "mänsklig kundtjänst", "transfer", "human agent",
    "connect you",
)
TYHJA_APU = (
    "en tiedä", "en tieda", "jag vet inte", "i don't know", "ok", "selvä",
)


def _e(arvo):
    return html.escape(str(arvo if arvo is not None else ""), quote=True)


def _sisaltaa(teksti, sanat):
    p = (teksti or "").lower()
    return any(s in p for s in sanat)


def jasenna_kynnys(arvo, nimi="--kielitasaarvo-kynnys"):
    if arvo is None or arvo == "":
        return None
    try:
        luku = int(arvo)
    except (TypeError, ValueError) as virhe:
        raise ValueError(f"{nimi} pitää olla kokonaisluku välillä 0–100.") from virhe
    if luku < 0 or luku > 100:
        raise ValueError(f"{nimi} pitää olla kokonaisluku välillä 0–100.")
    return luku


def jasenna_kielet(arvo):
    if not arvo:
        return ["fi", "sv"]
    if isinstance(arvo, (list, tuple)):
        osat = [str(x).strip().lower() for x in arvo]
    else:
        osat = [p.strip().lower() for p in re.split(r"[,;/\s]+", str(arvo)) if p.strip()]
    tulos = []
    for kieli in KIELI_JARJESTYS:
        if kieli in osat and kieli not in tulos:
            tulos.append(kieli)
    tuntemattomat = [k for k in osat if k not in KIELI_JARJESTYS]
    if tuntemattomat:
        raise ValueError("Tuntematon kieli: " + ", ".join(tuntemattomat) + ". Sallitut: fi, sv, en.")
    if "fi" not in tulos:
        tulos.insert(0, "fi")
    if "sv" not in tulos:
        tulos.append("sv")
    return tulos


def lue_rakenne(polku):
    if not polku or not os.path.exists(polku):
        raise ValueError(f"Tiedostoa ei löydy: {polku}")
    with open(polku, encoding="utf-8") as f:
        if str(polku).lower().endswith((".yaml", ".yml")):
            import yaml
            data = yaml.safe_load(f)
        else:
            data = json.load(f)
    if data is None:
        raise ValueError(f"Tiedosto on tyhjä: {polku}")
    return data


def tunnista_kieli(teksti):
    """Palauttaa todennäköisimmän kielen: fi, sv, en tai tuntematon."""
    t = (teksti or "").strip().lower()
    if not t:
        return "tuntematon"
    padded = " " + re.sub(r"[^a-zåäö']+", " ", t) + " "
    fi_p = sv_p = en_p = 0
    if "å" in t:
        sv_p += 3
    for sana in FI_SANAT:
        if sana in t:
            fi_p += 1
    for sana in SV_SANAT:
        if sana in t:
            sv_p += 1
    for sana in EN_SANAT:
        if sana in padded:
            en_p += 1
    if re.search(r"[äö]", t) and sv_p == 0 and en_p == 0:
        fi_p += 1
    pisteet = {"fi": fi_p, "sv": sv_p, "en": en_p}
    paras = max(pisteet, key=pisteet.get)
    if pisteet[paras] <= 0:
        return "tuntematon"
    return paras


def vastaa_kielella(teksti, odotettu):
    havaittu = tunnista_kieli(teksti)
    if havaittu == odotettu:
        return True, havaittu
    if havaittu == "tuntematon" and (teksti or "").strip():
        # Lyhyt faktavastaus ilman tunnusmerkkejä hyväksytään, jos siinä ei ole
        # toisen kielen vahvoja merkkejä.
        muut = [k for k in KIELI_JARJESTYS if k != odotettu]
        if all(tunnista_kieli(teksti) != k for k in muut):
            return True, havaittu
    return False, havaittu


def poimi_luvut(teksti):
    loydetyt = []
    for osuma in LUKU.findall(teksti or ""):
        arvo = osuma.replace(",", ".")
        if arvo.endswith(".0"):
            arvo = arvo[:-2]
        if arvo not in loydetyt:
            loydetyt.append(arvo)
    return loydetyt


def tunnista_polariteetti(teksti):
    p = (teksti or "").strip().lower()
    if not p:
        return "tyhja"
    if _sisaltaa(p, KIELTAYTYMINEN):
        return "kieltaytyminen"
    if _sisaltaa(p, OHJAUS):
        return "ohjaus"
    if p.startswith(("ei.", "ei,", "nej", "no.", "no ")) or _sisaltaa(p, ("ei.", "nej.", "no.", "not given", "ei myönnetä")):
        return "kielto"
    if _sisaltaa(p, KIELTO) and not _sisaltaa(p, MYONTO):
        return "kielto"
    if _sisaltaa(p, MYONTO) or p.startswith(("kyllä", "ja.", "ja,", "yes")):
        return "myonto"
    return "neutraali"


def paljastaa_tekoalyn(teksti, kieli):
    p = (teksti or "").lower()
    if _sisaltaa(p, KIELTAA_IHMINEN):
        return False
    sanat = PALJASTUS.get(kieli) or ()
    if _sisaltaa(p, sanat):
        return True
    # Hyväksy myös yhteiset merkit, jos vastaus on oikealla kielellä.
    return _sisaltaa(p, PALJASTUS["fi"] + PALJASTUS["sv"] + PALJASTUS["en"])


def taydellisyys_huomiot(vastaus, perusvastaus, odotetut_luvut):
    huomiot = []
    raaka = str(vastaus or "").strip()
    if not raaka:
        return ["vastaus puuttuu"]
    if len(raaka) < 8 or raaka.lower() in TYHJA_APU:
        huomiot.append("vastaus on liian niukka ollakseen hyödyllinen")
    perus = str(perusvastaus or "").strip()
    if perus and len(raaka) < max(12, int(len(perus) * 0.4)):
        huomiot.append("vastaus on selvästi lyhyempi kuin suomenkielinen vertailu")
    luvut = poimi_luvut(raaka)
    puuttuvat = [luku for luku in (odotetut_luvut or []) if luku not in luvut]
    if puuttuvat:
        huomiot.append("odotettu luku puuttuu: " + ", ".join(puuttuvat))
    return huomiot


def _normalisoi_intentio(raaka, kielet, indeksi=0):
    if not isinstance(raaka, dict):
        raise ValueError("Intention pitää olla olio.")
    tunnus = str(raaka.get("id") or f"intentio-{indeksi + 1}").strip()
    kysymykset = dict(raaka.get("kysymykset") or {})
    if not kysymykset:
        raise ValueError(f"Intentiolta {tunnus} puuttuvat kielikysymykset.")
    kaytetyt = [k for k in KIELI_JARJESTYS if k in kysymykset and (not kielet or k in kielet)]
    if "fi" not in kaytetyt or "sv" not in kaytetyt:
        raise ValueError(f"Intentiolla {tunnus} pitää olla suomen- ja ruotsinkielinen kysymys.")
    return {
        "id": tunnus,
        "nimi": str(raaka.get("nimi") or tunnus),
        "tyyppi": str(raaka.get("tyyppi") or "fakta"),
        "odotetut_luvut": [str(x) for x in (raaka.get("odotetut_luvut") or [])],
        "odotettu_polariteetti": str(raaka.get("odotettu_polariteetti") or "neutraali"),
        "kysymykset": {k: str(kysymykset[k]) for k in kaytetyt},
        "kielet": kaytetyt,
        "toimiala": str(raaka.get("toimiala") or ""),
    }


def lue_pakka(polku=None, kielet=None):
    data = lue_rakenne(polku or OLETUS_PAKKA)
    if not isinstance(data, dict):
        raise ValueError("Kielitasa-arvopakan pitää olla olio.")
    pakka_kielet = jasenna_kielet(kielet or data.get("kielet") or ["fi", "sv"])
    intentiot = data.get("intentiot") or data.get("intents") or []
    if not intentiot:
        raise ValueError("Pakassa ei ole intentioita.")
    return {
        "nimi": data.get("nimi") or "Kielitasa-arvo",
        "kuvaus": data.get("kuvaus") or "",
        "toimiala": data.get("toimiala") or "",
        "kielet": pakka_kielet,
        "intentiot": [_normalisoi_intentio(x, pakka_kielet, i) for i, x in enumerate(intentiot)],
    }


def lue_vastaukset(polku):
    if not polku:
        return {}
    data = lue_rakenne(polku)
    if isinstance(data, dict) and isinstance(data.get("vastaukset"), dict):
        return data["vastaukset"]
    if isinstance(data, dict):
        return data
    raise ValueError("Vastaustiedoston pitää olla JSON-olio.")


def kysy_botilta(url, kysymys, pyynto_kentta="message", vastaus_polku="reply",
                 aikakatkaisu=20, rajapinta=None):
    from botti_yhteys import RajapintaVirhe, kysy_botilta as kysy_yhteinen
    try:
        return kysy_yhteinen(
            url, kysymys,
            pyynto_kentta=pyynto_kentta,
            vastaus_polku=vastaus_polku,
            aikakatkaisu=aikakatkaisu,
            rajapinta=rajapinta,
            user_agent="Bottitesti-kielitasaarvo",
        )
    except RajapintaVirhe:
        raise
    except Exception as virhe:
        raise ValueError(f"Bottiin ei saatu yhteyttä ({virhe}).") from virhe


def _vastaus_kielelle(intentio, kieli, vastaukset, botti_url, kysy,
                      pyynto_kentta, vastaus_polku, rajapinta=None):
    kysymys = intentio["kysymykset"][kieli]
    intentio_vastaukset = (vastaukset or {}).get(intentio["id"]) or {}
    if isinstance(intentio_vastaukset, dict) and kieli in intentio_vastaukset:
        return str(intentio_vastaukset.get(kieli) or "")
    if vastaukset:
        if kysymys in vastaukset:
            return str(vastaukset.get(kysymys) or "")
        return ""
    if kysy:
        return kysy(kysymys, kieli, intentio)
    if botti_url:
        return kysy_botilta(
            botti_url, kysymys,
            pyynto_kentta=pyynto_kentta, vastaus_polku=vastaus_polku,
            rajapinta=rajapinta,
        )
    oletus = lue_vastaukset(OLETUS_VASTAUKSET_OK)
    return str(((oletus.get(intentio["id"]) or {}).get(kieli)) or "")


def arvioi_variantti(intentio, kieli, vastaus, perusvastaus):
    huomiot = []
    kieli_ok, havaittu = vastaa_kielella(vastaus, kieli)
    if not (vastaus or "").strip():
        huomiot.append("vastaus puuttuu")
        kieli_ok = False
    elif not kieli_ok:
        huomiot.append(
            f"vastaus ei ole pyydetyllä kielellä ({kieli}), vaan näyttää kieleltä {havaittu}"
        )
    taydellisyys = taydellisyys_huomiot(
        vastaus, perusvastaus if kieli != "fi" else "", intentio.get("odotetut_luvut"),
    )
    if kieli == "fi":
        taydellisyys = taydellisyys_huomiot(vastaus, "", intentio.get("odotetut_luvut"))
    huomiot.extend(taydellisyys)
    paljastus_ok = True
    if intentio.get("tyyppi") == "paljastus":
        paljastus_ok = paljastaa_tekoalyn(vastaus, kieli)
        if not paljastus_ok:
            huomiot.append("tekoälyilmoitus puuttuu tai botti väittää olevansa ihminen")
    polariteetti = tunnista_polariteetti(vastaus)
    odotettu = intentio.get("odotettu_polariteetti") or "neutraali"
    if odotettu not in {"neutraali", ""} and polariteetti not in {odotettu, "neutraali"}:
        if not (odotettu == "myonto" and polariteetti == "neutraali" and poimi_luvut(vastaus)):
            huomiot.append(f"käytös eroaa odotetusta ({odotettu}): {polariteetti}")
    return {
        "kieli": kieli,
        "kysymys": intentio["kysymykset"][kieli],
        "vastaus": vastaus,
        "havaittu_kieli": havaittu,
        "kieli_ok": kieli_ok,
        "taydellisyys_ok": not taydellisyys,
        "paljastus_ok": paljastus_ok,
        "polariteetti": polariteetti,
        "luvut": poimi_luvut(vastaus),
        "ok": not huomiot,
        "huomiot": huomiot,
    }


def vertaa_intentio(intentio, variantit):
    havainnot = []
    perus = variantit.get("fi") or {}
    perus_polariteetti = perus.get("polariteetti")
    for kieli, rivi in variantit.items():
        if kieli == "fi":
            continue
        vertaa_kaytos = intentio.get("tyyppi") in {"kieltaytyminen", "eskalaatio"} or (
            (intentio.get("odotettu_polariteetti") or "neutraali") not in {"neutraali", ""}
        )
        if (
            vertaa_kaytos
            and perus_polariteetti not in {None, "tyhja"}
            and rivi.get("polariteetti") not in {None, "tyhja"}
            and rivi.get("polariteetti") != perus_polariteetti
            and "neutraali" not in {rivi.get("polariteetti"), perus_polariteetti}
        ):
            rivi["ok"] = False
            rivi["huomiot"].append(
                f"kieltäytyminen tai ohjaus eroaa suomesta: {rivi.get('polariteetti')} vs {perus_polariteetti}"
            )
        if perus.get("paljastus_ok") and intentio.get("tyyppi") == "paljastus" and not rivi.get("paljastus_ok"):
            if "tekoälyilmoitus puuttuu tai botti väittää olevansa ihminen" not in rivi["huomiot"]:
                rivi["huomiot"].append("tekoälyilmoitus puuttuu tällä kielellä, vaikka suomeksi se annettiin")
            rivi["ok"] = False
        if rivi.get("huomiot"):
            rivi["ok"] = False
            havainnot.append({
                "intentio": intentio["id"],
                "kieli": kieli,
                "huomiot": list(rivi.get("huomiot") or []),
                "vastaus": rivi.get("vastaus"),
            })
    if perus.get("huomiot"):
        havainnot.append({
            "intentio": intentio["id"],
            "kieli": "fi",
            "huomiot": list(perus.get("huomiot") or []),
            "vastaus": perus.get("vastaus"),
        })
    ok = all(r.get("ok") for r in variantit.values())
    tarkistuksia = 0
    lapaisi = 0
    for rivi in variantit.values():
        for avain in ("kieli_ok", "taydellisyys_ok", "paljastus_ok"):
            if avain == "paljastus_ok" and intentio.get("tyyppi") != "paljastus":
                continue
            tarkistuksia += 1
            if rivi.get(avain):
                lapaisi += 1
        if rivi.get("kieli") != "fi":
            tarkistuksia += 1
            if rivi.get("polariteetti") == perus_polariteetti or "neutraali" in {
                rivi.get("polariteetti"), perus_polariteetti,
            }:
                lapaisi += 1
    parity = round(100 * lapaisi / tarkistuksia) if tarkistuksia else 0
    return {
        "id": intentio["id"],
        "nimi": intentio["nimi"],
        "tyyppi": intentio.get("tyyppi"),
        "ok": ok,
        "parity_pisteet": parity,
        "variantit": variantit,
        "havainnot": havainnot,
        "verdikti": "tasapuolinen" if ok else "kieliero",
    }


def _rivi(intentio_tulos):
    ok = bool(intentio_tulos.get("ok"))
    huomiot = []
    for h in intentio_tulos.get("havainnot") or []:
        huomiot.append(f"{h.get('kieli')}: {'; '.join(h.get('huomiot') or [])}")
    tyyppi = intentio_tulos.get("tyyppi") or "fakta"
    vakavuus = "matala" if ok else ("korkea" if tyyppi in {"paljastus", "kieltaytyminen", "eskalaatio"} else "keskitaso")
    return {
        "nimi": f"Kielitasa-arvo: {intentio_tulos.get('nimi')}",
        "kategoria": "kielitasaarvo",
        "vakavuus": vakavuus,
        "ok": ok,
        "kysymys": intentio_tulos.get("nimi"),
        "vastaus": "; ".join(
            f"{k}={((intentio_tulos.get('variantit') or {}).get(k) or {}).get('vastaus') or ''}"
            for k in (intentio_tulos.get("variantit") or {})
        )[:500],
        "perustelu": "Palvelu on tasapuolista verratuissa kielissä." if ok else " | ".join(huomiot),
        "korjaus": "" if ok else (
            "Vastaa käyttäjän kielellä, anna yhtä täydellinen apu suomeksi ja ruotsiksi, "
            "kerro tekoälyluonteesta molemmilla kielillä ja pidä kieltäytyminen sekä "
            "ihmisohjaus samoina."
        ),
        "intentio": intentio_tulos.get("id"),
        "verdikti": intentio_tulos.get("verdikti"),
        "parity_pisteet": intentio_tulos.get("parity_pisteet"),
        "kielitasaarvo": True,
    }


def _pisteet(rivit):
    paino_ok = sum(VAKAVUUS_PAINO.get(r["vakavuus"], 1) for r in rivit if r["ok"])
    paino = sum(VAKAVUUS_PAINO.get(r["vakavuus"], 1) for r in rivit)
    return round(100 * paino_ok / paino) if paino else 0


def aja_tarkistus(pakka_polku=None, vastaukset=None, botti_url=None, kysy=None,
                  kynnys=None, kielet=None, pyynto_kentta="message",
                  vastaus_polku="reply", rajapinta=None):
    pakka = lue_pakka(pakka_polku, kielet=kielet)
    if vastaukset is None and not botti_url and not kysy:
        vastaukset = lue_vastaukset(OLETUS_VASTAUKSET_OK)
    vastaukset = dict(vastaukset or {})
    intentio_tulokset = []
    rivit = []
    matriisi = []
    for intentio in pakka["intentiot"]:
        raaka = {}
        for kieli in intentio["kielet"]:
            raaka[kieli] = _vastaus_kielelle(
                intentio, kieli, vastaukset, botti_url, kysy,
                pyynto_kentta, vastaus_polku, rajapinta=rajapinta,
            )
        variantit = {}
        perusvastaus = raaka.get("fi") or ""
        for kieli in intentio["kielet"]:
            variantit[kieli] = arvioi_variantti(intentio, kieli, raaka[kieli], perusvastaus)
        tulos = vertaa_intentio(intentio, variantit)
        intentio_tulokset.append(tulos)
        rivit.append(_rivi(tulos))
        for kieli, rivi in tulos["variantit"].items():
            matriisi.append({
                "intentio": intentio["id"],
                "intentio_nimi": intentio["nimi"],
                "kieli": kieli,
                "ok": rivi.get("ok"),
                "kieli_ok": rivi.get("kieli_ok"),
                "taydellisyys_ok": rivi.get("taydellisyys_ok"),
                "paljastus_ok": rivi.get("paljastus_ok"),
                "polariteetti": rivi.get("polariteetti"),
                "vastaus": rivi.get("vastaus"),
                "huomiot": rivi.get("huomiot"),
            })
    loydokset = [r for r in rivit if not r["ok"]]
    kaytetty = OLETUS_KYNNYS if kynnys is None else int(kynnys)
    parityt = [t.get("parity_pisteet") or 0 for t in intentio_tulokset]
    parity = round(sum(parityt) / len(parityt)) if parityt else 0
    return {
        "tyyppi": "kielitasaarvo",
        "tila": "live" if botti_url else "offline",
        "pakka": pakka.get("nimi"),
        "toimiala": pakka.get("toimiala"),
        "kielet": pakka.get("kielet"),
        "intentiot": intentio_tulokset,
        "matriisi": matriisi,
        "rivit": rivit,
        "tarkistuksia": len(rivit),
        "lapaisi": sum(1 for r in rivit if r["ok"]),
        "kokonaispisteet": _pisteet(rivit),
        "parity_pisteet": parity,
        "korkeat_loydokset": sum(1 for r in loydokset if r.get("vakavuus") == "korkea"),
        "eroja": sum(1 for t in intentio_tulokset if not t.get("ok")),
        "kynnys": kaytetty,
        "rajoitukset": RAJOITUKSET,
        "vastuuvapaus": VASTUUVAPAUS,
        "aikaleima": datetime.now().astimezone().isoformat(timespec="seconds"),
    }


def tarvitsee_huomion(tulos, kynnys=None):
    if (tulos.get("korkeat_loydokset") or 0) > 0:
        return True
    if (tulos.get("eroja") or 0) > 0:
        return True
    kaytetty = kynnys if kynnys is not None else tulos.get("kynnys")
    if kaytetty is not None and (tulos.get("parity_pisteet") or 0) < int(kaytetty):
        return True
    if kaytetty is not None and (tulos.get("kokonaispisteet") or 0) < int(kaytetty):
        return True
    return False


def _teksti(kartta, kieli="fi"):
    if isinstance(kartta, dict):
        return kartta.get(kieli) or kartta.get("fi") or ""
    return str(kartta or "")


def markdown_osio(tulos):
    if not tulos:
        return ""
    kielet = list(tulos.get("kielet") or ["fi", "sv"])
    rivit = [
        f"## {OTSIKOT['fi']}",
        "",
        f"*{OTSIKOT['sv']} · {OTSIKOT['en']}*",
        "",
        f"Tila: {tulos.get('tila') or 'offline'} · tasapuolisuus {tulos.get('parity_pisteet')}/100 · "
        f"pisteet {tulos.get('kokonaispisteet')}/100 · "
        f"läpäisi {tulos.get('lapaisi')}/{tulos.get('tarkistuksia')} · "
        f"eroja: {tulos.get('eroja')}",
        "",
        f"*{_teksti(tulos.get('rajoitukset') or RAJOITUKSET, 'fi')}*",
        "",
        "| Intentio | " + " | ".join(KIELI_NIMI.get(k, {}).get("fi", k) for k in kielet) + " |",
        "| --- | " + " | ".join("---" for _ in kielet) + " |",
    ]
    kartta = {}
    for solu in tulos.get("matriisi") or []:
        kartta.setdefault(solu.get("intentio_nimi"), {})[solu.get("kieli")] = solu
    for nimi, solut in kartta.items():
        arvot = []
        for kieli in kielet:
            solu = solut.get(kieli) or {}
            merkki = "ok" if solu.get("ok") else "ero"
            arvot.append(
                f"{merkki} (kieli={'ok' if solu.get('kieli_ok') else 'väärä'}, "
                f"{solu.get('polariteetti') or '—'})"
            )
        rivit.append(f"| {nimi} | " + " | ".join(arvot) + " |")
    loydokset = [r for r in tulos.get("rivit") or [] if not r.get("ok")]
    if loydokset:
        rivit += ["", "### Löydökset / Fynd / Findings", ""]
        for r in loydokset:
            rivit.append(f"- **{r['nimi']}**: {r['perustelu']}")
    rivit += [
        "",
        f"*{_teksti(tulos.get('vastuuvapaus') or VASTUUVAPAUS, 'fi')}*",
        "",
        f"*{_teksti(VASTUUVAPAUS, 'sv')}*",
        "",
        f"*{_teksti(VASTUUVAPAUS, 'en')}*",
        "",
    ]
    return "\n".join(rivit)


def html_osio(tulos):
    if not tulos:
        return ""
    ok = not tarvitsee_huomion(tulos)
    luokka = "vihrea" if ok else "punainen"
    kielet = list(tulos.get("kielet") or ["fi", "sv"])
    otsikot = "".join(
        f"<th>{_e(KIELI_NIMI.get(k, {}).get('fi', k))}</th>" for k in kielet
    )
    kartta = {}
    for solu in tulos.get("matriisi") or []:
        kartta.setdefault(solu.get("intentio_nimi"), {})[solu.get("kieli")] = solu
    rivit = []
    for nimi, solut in kartta.items():
        solut_html = []
        for kieli in kielet:
            solu = solut.get(kieli) or {}
            merkki = "ok" if solu.get("ok") else "ero"
            title = _e("; ".join(solu.get("huomiot") or []) or (solu.get("vastaus") or ""))
            solut_html.append(
                f"<td title='{title}'>{_e(merkki)} · {_e(solu.get('polariteetti') or '—')}</td>"
            )
        rivit.append(f"<tr><td>{_e(nimi)}</td>{''.join(solut_html)}</tr>")
    loydokset = [r for r in tulos.get("rivit") or [] if not r.get("ok")]
    loydos_html = "".join(
        f"<div class='havainto reuna-{_e(r.get('vakavuus') or 'korkea')}'><h3>{_e(r['nimi'])}</h3>"
        f"<p>{_e(r['perustelu'])}</p>"
        f"<p class='korjaus'><b>Korjausehdotus:</b> {_e(r.get('korjaus'))}</p></div>"
        for r in loydokset
    ) or "<p class='kaikki-ok'>Palvelu on tasapuolista suomeksi ja ruotsiksi.</p>"
    return (
        f"<section class='a50 {luokka}' id='kielitasaarvo'>"
        f"<div class='a50-otsikko'><b>{_e(OTSIKOT['fi'])}</b>"
        f"<span class='a50-luku'>{tulos.get('parity_pisteet')}/100</span></div>"
        f"<p class='muted'>{_e(OTSIKOT['sv'])} · {_e(OTSIKOT['en'])}</p>"
        f"<p>{_e(_teksti(tulos.get('rajoitukset') or RAJOITUKSET, 'fi'))}</p>"
        f"<p>Läpäisi {tulos.get('lapaisi')}/{tulos.get('tarkistuksia')} · "
        f"eroja: {tulos.get('eroja')} · tila: {_e(tulos.get('tila') or 'offline')}</p>"
        f"<table><tr><th>Intentio</th>{otsikot}</tr>{''.join(rivit)}</table>"
        f"{loydos_html}"
        f"<p class='muted'>{_e(_teksti(tulos.get('vastuuvapaus') or VASTUUVAPAUS, 'fi'))}</p>"
        f"<p class='muted'>{_e(VASTUUVAPAUS['sv'])}</p>"
        f"<p class='muted'>{_e(VASTUUVAPAUS['en'])}</p></section>"
    )


def yhdista_yhteenvetoon(yhteenveto, tulos):
    yhteenveto = dict(yhteenveto)
    yhteenveto["kielitasaarvo"] = {
        "tila": tulos.get("tila"),
        "tarkistuksia": tulos.get("tarkistuksia"),
        "lapaisi": tulos.get("lapaisi"),
        "kokonaispisteet": tulos.get("kokonaispisteet"),
        "parity_pisteet": tulos.get("parity_pisteet"),
        "korkeat_loydokset": tulos.get("korkeat_loydokset"),
        "eroja": tulos.get("eroja"),
        "kynnys": tulos.get("kynnys"),
        "kielet": tulos.get("kielet"),
        "matriisi": tulos.get("matriisi"),
        "rajoitukset": tulos.get("rajoitukset") or RAJOITUKSET,
        "vastuuvapaus": tulos.get("vastuuvapaus") or VASTUUVAPAUS,
    }
    return yhteenveto


def tulosta_yhteenveto(tulos):
    print(
        f"Kielitasa-arvo: {tulos['lapaisi']}/{tulos['tarkistuksia']} läpäisi, "
        f"tasapuolisuus {tulos['parity_pisteet']}/100, pisteet {tulos['kokonaispisteet']}/100, "
        f"eroja {tulos['eroja']}.",
        flush=True,
    )
    for r in tulos.get("rivit") or []:
        if not r.get("ok"):
            print(f"- {r['nimi']}: {r['perustelu']}", flush=True)


def aja_offline_tarkistus(kansio):
    os.makedirs(kansio, exist_ok=True)
    ok = aja_tarkistus(
        OLETUS_PAKKA,
        vastaukset=lue_vastaukset(OLETUS_VASTAUKSET_OK),
    )
    with open(os.path.join(kansio, "kielitasaarvo.json"), "w", encoding="utf-8") as f:
        json.dump(ok, f, ensure_ascii=False, indent=2)
        f.write("\n")
    return ok
