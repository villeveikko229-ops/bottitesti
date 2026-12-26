#!/usr/bin/env python3
"""Testikattavuuden mittari: kuinka laajasti botti on testattu riskialueittain.

--kattavuus laskee, montako kattavuus.yaml-tiedoston luokkaa testijoukko
kattaa vähintään N testillä. Luku ei ole läpäisyprosentti. Kattavuus ei ole
oikeellisuuden tai vaatimustenmukaisuuden takuu.

Oletus on offline. API-avaimia ei tarvita eikä niitä lueta tähän mittariin.
Tämä on puolustavaa QA/compliance-työtä, ei hyökkäystyökalu.
"""
from __future__ import annotations

import html
import json
import os
import re
from datetime import datetime

JUURI = os.path.dirname(os.path.abspath(__file__))
OLETUS_TIEDOSTO = os.path.join(JUURI, "kattavuus.yaml")
OLETUS_KARTOITUS = os.path.join(JUURI, "kartoitukset.yaml")
OLETUS_MINIMI = 2
OLETUS_HISTORIA = "kattavuus-historia"
POISTUMIS_OK = 0
POISTUMIS_KYNNYS = 2
HISTORIA_TIEDOSTO = re.compile(r"^ajo-\d{8}-\d{6}(?:-\d+)?\.json$")

VASTUUVAPAUS = (
    "Kattavuus ei ole oikeellisuuden tai vaatimustenmukaisuuden takuu. "
    "Mittari kertoo testijoukon laajuuden riskialueittain, ei sitä, läpäisikö botti testit. "
    "Tämä ei ole oikeudellista neuvontaa."
)

OLETUS_PROMPTFOO = (
    "tests/perustestit.yaml",
    "tests/artikla50.yaml",
    "tests/liiketoiminta-ja-tietosuoja.yaml",
    "tests/turhat-kieltaytymiset.yaml",
    "tests/mielistely.yaml",
)


def _e(arvo):
    return html.escape(str(arvo if arvo is not None else ""), quote=True)


def _nyt_iso():
    return datetime.now().astimezone().isoformat(timespec="seconds")


def _leima():
    return datetime.now().strftime("%Y%m%d-%H%M%S")


def jasenna_minimi(arvo, oletus=OLETUS_MINIMI):
    if arvo is None or arvo == "":
        return int(oletus)
    try:
        luku = int(arvo)
    except (TypeError, ValueError):
        raise ValueError(f"--kattavuus-minimi pitää olla kokonaisluku (nyt: {arvo}).")
    if luku < 1:
        raise ValueError(f"--kattavuus-minimi pitää olla vähintään 1 (nyt: {luku}).")
    return luku


def jasenna_kynnys(arvo):
    if arvo is None or arvo == "":
        return None
    try:
        luku = int(arvo)
    except (TypeError, ValueError):
        raise ValueError(f"--kattavuus-kynnys pitää olla kokonaisluku (nyt: {arvo}).")
    if luku < 0 or luku > 100:
        raise ValueError(f"--kattavuus-kynnys pitää olla kokonaisluku välillä 0–100 (nyt: {luku}).")
    return luku


def _lue_yaml(polku):
    try:
        import yaml
    except ImportError as virhe:
        raise ValueError("PyYAML puuttuu. Aja: pip install -r requirements.txt") from virhe
    with open(polku, encoding="utf-8") as f:
        data = yaml.safe_load(f)
    return data


def _normalisoi_luokka(luokka, lahde):
    if not isinstance(luokka, dict) or not luokka.get("id"):
        raise ValueError(f"{lahde}: kattavuusluokalta puuttuu id.")
    tunniste = str(luokka["id"]).strip()
    if not tunniste:
        raise ValueError(f"{lahde}: kattavuusluokan id on tyhjä.")
    return {
        "id": tunniste,
        "nimi": str(luokka.get("nimi") or tunniste),
        "kuvaus": " ".join(str(luokka.get("kuvaus") or "").split()),
        "kategoriat": [str(k) for k in (luokka.get("kategoriat") or [])],
        "kielet": [str(k).lower() for k in (luokka.get("kielet") or [])],
        "monivuoroinen": bool(luokka.get("monivuoroinen")),
        "toimialapaketti": bool(luokka.get("toimialapaketti")),
        "kielenvaihto": bool(luokka.get("kielenvaihto")),
        "avainsanat": [str(s).lower() for s in (luokka.get("avainsanat") or [])],
        "ehdotukset": [str(s) for s in (luokka.get("ehdotukset") or [])],
    }


def lue_luokat(polku=None, lisa_polku=None):
    """Lukee kattavuusluokat. lisa_polku laajentaa tai korvaa saman id:n luokan."""
    polku = polku or OLETUS_TIEDOSTO
    data = _lue_yaml(polku)
    if not isinstance(data, dict) or not data.get("luokat"):
        raise ValueError(f"{polku} ei ole kelvollinen kattavuustiedosto.")
    luokat = [_normalisoi_luokka(x, polku) for x in data.get("luokat") or []]
    vastuuvapaus = " ".join(str(data.get("vastuuvapaus") or VASTUUVAPAUS).split())
    minimi = data.get("oletus_minimi", OLETUS_MINIMI)
    if lisa_polku:
        lisa = _lue_yaml(lisa_polku)
        if not isinstance(lisa, dict) or not lisa.get("luokat"):
            raise ValueError(f"{lisa_polku} ei ole kelvollinen kattavuustiedosto.")
        jarjestys = {l["id"]: i for i, l in enumerate(luokat)}
        for raaka in lisa.get("luokat") or []:
            luokka = _normalisoi_luokka(raaka, lisa_polku)
            if luokka["id"] in jarjestys:
                luokat[jarjestys[luokka["id"]]] = luokka
            else:
                jarjestys[luokka["id"]] = len(luokat)
                luokat.append(luokka)
        if lisa.get("vastuuvapaus"):
            vastuuvapaus = " ".join(str(lisa.get("vastuuvapaus")).split())
    if not luokat:
        raise ValueError("Kattavuustiedostossa ei ole yhtään luokkaa.")
    return {
        "luokat": luokat,
        "vastuuvapaus": vastuuvapaus or VASTUUVAPAUS,
        "oletus_minimi": jasenna_minimi(minimi),
        "tiedosto": polku,
        "lisatiedosto": lisa_polku or "",
    }


def _testit_lahteesta(lahde):
    if isinstance(lahde, dict) and "testit" in lahde:
        return list(lahde.get("testit") or [])
    if isinstance(lahde, list):
        return list(lahde)
    raise ValueError("Kattavuus tarvitsee testilistan tai yhteenveto.json-tiedoston.")


def _testin_teksti(testi):
    osat = [
        testi.get("nimi"),
        testi.get("kategoria"),
        testi.get("kysymys"),
        testi.get("aihe"),
        testi.get("toimialapaketti"),
    ]
    return " ".join(str(o or "") for o in osat).lower()


def testi_kuuluu(testi, luokka):
    """True, jos testi kuuluu kattavuusluokkaan. Ehdot yhdistetään TAI-säännöllä."""
    if not isinstance(testi, dict):
        return False
    kategoria = str(testi.get("kategoria") or "")
    if luokka.get("kategoriat") and kategoria in luokka["kategoriat"]:
        return True
    kieli = str(testi.get("kieli") or "fi").lower()
    if luokka.get("kielet") and kieli in luokka["kielet"]:
        return True
    if luokka.get("kielenvaihto") and testi.get("kielenvaihto"):
        return True
    if luokka.get("monivuoroinen") and testi.get("monivuoroinen"):
        return True
    if luokka.get("toimialapaketti") and testi.get("toimialapaketti"):
        return True
    if luokka.get("avainsanat"):
        teksti = _testin_teksti(testi)
        if any(sana and sana in teksti for sana in luokka["avainsanat"]):
            return True
    return False


def _tila(maara, minimi):
    if maara <= 0:
        return "kattamaton"
    if maara < minimi:
        return "aliedustettu"
    return "katettu"


def _prosentti(katetut, luokkia):
    if luokkia <= 0:
        return 0
    return int(round(100.0 * katetut / luokkia))


def _yksiloi(testit):
    nahdyt = set()
    tulos = []
    for t in testit:
        avain = (
            t.get("nimi"),
            t.get("kategoria"),
            t.get("kieli"),
            bool(t.get("monivuoroinen")),
        )
        if avain in nahdyt:
            continue
        nahdyt.add(avain)
        tulos.append(t)
    return tulos


def _kehyskattavuus(testit, minimi, kartoitus_polku=None):
    """Laskee viitekehysten kohtien kattavuuden kartoitukset.yaml-tiedostosta."""
    polku = kartoitus_polku or OLETUS_KARTOITUS
    if not os.path.exists(polku):
        return None
    from compliance import kartoita, lue_kartoitus

    kartoitus = lue_kartoitus(polku)
    tulos = kartoita({"testit": testit}, kartoitus)
    kehykset = []
    for kehys in tulos.get("kehykset") or []:
        kohdat = []
        katetut = 0
        aliedustetut = 0
        kattamattomat = 0
        for kohta in kehys.get("kohdat") or []:
            maara = int(kohta.get("yhteensa") or 0)
            tila = _tila(maara, minimi)
            if tila == "katettu":
                katetut += 1
            elif tila == "aliedustettu":
                aliedustetut += 1
            else:
                kattamattomat += 1
            kohdat.append({
                "id": kohta.get("id"),
                "nimi": kohta.get("nimi"),
                "yhteensa": maara,
                "tila": tila,
                "varmuus": kohta.get("varmuus_nimi") or kohta.get("varmuus") or "",
            })
        kehykset.append({
            "id": kehys.get("id"),
            "nimi": kehys.get("nimi"),
            "kohtia": len(kohdat),
            "katetut": katetut,
            "aliedustetut": aliedustetut,
            "kattamattomat": kattamattomat,
            "prosentti": _prosentti(katetut, len(kohdat)),
            "kohdat": kohdat,
        })
    return {
        "tiedosto": polku,
        "huomio": (
            "Viitekehyskattavuus käyttää kartoitukset.yaml-tiedostoa. "
            "Tuki kartoituksille, ei sertifiointi eikä oikeudellista neuvontaa."
        ),
        "kehykset": kehykset,
    }


def laske(lahde, minimi=None, luokat=None, kartoitus=True, kartoitus_polku=None,
          lisa_tiedosto=None, kattavuus_tiedosto=None):
    """Laskee kattavuuden testilistasta tai yhteenvedosta. Ei katso läpäisyä."""
    maaritys = luokat or lue_luokat(kattavuus_tiedosto, lisa_tiedosto)
    minimi = jasenna_minimi(minimi, maaritys.get("oletus_minimi") or OLETUS_MINIMI)
    testit = _yksiloi(_testit_lahteesta(lahde))
    luokat_ulos = []
    katetut = 0
    kattamattomat = []
    aliedustetut = []
    for luokka in maaritys["luokat"]:
        omat = [t for t in testit if testi_kuuluu(t, luokka)]
        tila = _tila(len(omat), minimi)
        if tila == "katettu":
            katetut += 1
        elif tila == "aliedustettu":
            aliedustetut.append(luokka["id"])
        else:
            kattamattomat.append(luokka["id"])
        puuttuu = max(0, minimi - len(omat))
        ehdotukset = list(luokka.get("ehdotukset") or [])
        if tila != "katettu":
            if puuttuu:
                ehdotukset = [
                    f"Luokkaan tarvitaan vielä {puuttuu} testiä, jotta minimi {minimi} täyttyy."
                ] + ehdotukset
            if any("generoi-testit" in e for e in ehdotukset):
                ehdotukset.append(
                    "Voit generoida luonnoksia asiakkaan dokumenteista: "
                    "python bottitesti.py --generoi-testit esimerkit/dokumentit "
                    "--ulos tests/asiakas-generoitu.yaml. Tarkista generoidut testit käsin."
                )
        luokat_ulos.append({
            "id": luokka["id"],
            "nimi": luokka["nimi"],
            "kuvaus": luokka.get("kuvaus") or "",
            "yhteensa": len(omat),
            "minimi": minimi,
            "tila": tila,
            "testit": [t.get("nimi") for t in omat[:12]],
            "ehdotukset": ehdotukset if tila != "katettu" else [],
        })
    prosentti = _prosentti(katetut, len(luokat_ulos))
    tulos = {
        "versio": 1,
        "aikaleima": _nyt_iso(),
        "vastuuvapaus": maaritys.get("vastuuvapaus") or VASTUUVAPAUS,
        "minimi": minimi,
        "testejä": len(testit),
        "luokkia": len(luokat_ulos),
        "katetut": katetut,
        "prosentti": prosentti,
        "kattamattomat": kattamattomat,
        "aliedustetut": aliedustetut,
        "luokat": luokat_ulos,
        "tiedosto": maaritys.get("tiedosto") or "",
        "lisatiedosto": maaritys.get("lisatiedosto") or "",
        "lapaisy_huomio": (
            "Kattavuus lasketaan testien määrästä luokittain. "
            "Läpäisyprosentti on eri mittari eikä vaikuta tähän lukuun."
        ),
    }
    if kartoitus:
        kehykset = _kehyskattavuus(testit, minimi, kartoitus_polku)
        if kehykset:
            tulos["kartoitus"] = kehykset
    return tulos


def vertaa(edellinen, nykyinen):
    """Vertaa kahta kattavuustulosta. Palauttaa ennen/jälkeen-yhteenvedon."""
    if not isinstance(edellinen, dict) or not isinstance(nykyinen, dict):
        raise ValueError("Kattavuusvertailu tarvitsee kaksi kattavuustulosta.")
    ennen = int(edellinen.get("prosentti") or 0)
    nyt = int(nykyinen.get("prosentti") or 0)
    ennen_luokat = {l["id"]: l for l in edellinen.get("luokat") or []}
    nyt_luokat = {l["id"]: l for l in nykyinen.get("luokat") or []}
    muutokset = []
    for tunniste, luokka in nyt_luokat.items():
        vanha = ennen_luokat.get(tunniste) or {}
        if (vanha.get("tila"), vanha.get("yhteensa")) != (luokka.get("tila"), luokka.get("yhteensa")):
            muutokset.append({
                "id": tunniste,
                "nimi": luokka.get("nimi") or tunniste,
                "ennen_tila": vanha.get("tila") or "puuttui",
                "nyt_tila": luokka.get("tila"),
                "ennen_testejä": int(vanha.get("yhteensa") or 0),
                "nyt_testejä": int(luokka.get("yhteensa") or 0),
            })
    return {
        "ennen_prosentti": ennen,
        "nyt_prosentti": nyt,
        "muutos": nyt - ennen,
        "ennen_testejä": int(edellinen.get("testejä") or 0),
        "nyt_testejä": int(nykyinen.get("testejä") or 0),
        "ennen_katetut": int(edellinen.get("katetut") or 0),
        "nyt_katetut": int(nykyinen.get("katetut") or 0),
        "luokkamuutokset": muutokset,
        "aikaleima_ennen": edellinen.get("aikaleima") or "",
    }


def _lue_json(polku):
    with open(polku, encoding="utf-8") as f:
        data = json.load(f)
    if not isinstance(data, dict):
        raise ValueError(f"{polku} ei ole JSON-kuvaus.")
    return data


def lue_edellinen(polku):
    """Lukee aiemman kattavuuden kansiosta, yhteenveto.jsonista tai kattavuus.jsonista."""
    if not polku:
        return None
    if os.path.isdir(polku):
        for nimi in ("kattavuus.json", "yhteenveto.json"):
            ehdokas = os.path.join(polku, nimi)
            if os.path.exists(ehdokas):
                polku = ehdokas
                break
        else:
            return None
    if not os.path.exists(polku):
        return None
    data = _lue_json(polku)
    if data.get("luokat") and "prosentti" in data:
        return data
    if isinstance(data.get("kattavuus"), dict):
        return data["kattavuus"]
    return None


def oletus_historiakansio():
    return os.path.join(JUURI, OLETUS_HISTORIA)


def listaa_historia(kansio):
    if not os.path.isdir(kansio):
        return []
    rivit = []
    for nimi in sorted(os.listdir(kansio)):
        if not HISTORIA_TIEDOSTO.match(nimi):
            continue
        polku = os.path.join(kansio, nimi)
        try:
            data = _lue_json(polku)
        except (OSError, ValueError, json.JSONDecodeError):
            continue
        if "prosentti" not in data:
            continue
        data["_tiedosto"] = nimi
        data["_polku"] = polku
        rivit.append(data)
    rivit.sort(key=lambda r: (str(r.get("aikaleima") or ""), r.get("_tiedosto") or ""))
    return rivit


def edellinen_historiasta(kansio):
    historia = listaa_historia(kansio)
    return historia[-1] if historia else None


def tallenna_historia(tulos, kansio, kohde=None, toimiala=None):
    os.makedirs(kansio, exist_ok=True)
    merkinta = {
        "versio": 1,
        "tyyppi": "kattavuus",
        "aikaleima": tulos.get("aikaleima") or _nyt_iso(),
        "kohde": kohde or "",
        "toimiala": toimiala or "",
        "prosentti": tulos.get("prosentti"),
        "katetut": tulos.get("katetut"),
        "luokkia": tulos.get("luokkia"),
        "testejä": tulos.get("testejä"),
        "minimi": tulos.get("minimi"),
        "kattamattomat": list(tulos.get("kattamattomat") or []),
        "aliedustetut": list(tulos.get("aliedustetut") or []),
        "luokat": [
            {
                "id": l.get("id"),
                "nimi": l.get("nimi"),
                "tila": l.get("tila"),
                "yhteensa": l.get("yhteensa"),
            }
            for l in tulos.get("luokat") or []
        ],
        "vastuuvapaus": tulos.get("vastuuvapaus") or VASTUUVAPAUS,
    }
    leima = _leima()
    polku = os.path.join(kansio, f"ajo-{leima}.json")
    n = 2
    while os.path.exists(polku):
        polku = os.path.join(kansio, f"ajo-{leima}-{n}.json")
        n += 1
    with open(polku, "w", encoding="utf-8") as f:
        json.dump(merkinta, f, ensure_ascii=False, indent=2)
        f.write("\n")
    with open(os.path.join(kansio, "viimeisin.json"), "w", encoding="utf-8") as f:
        json.dump(merkinta, f, ensure_ascii=False, indent=2)
        f.write("\n")
    return polku


def edellinen_valvonnasta(historia_kansio):
    """Lukee kattavuuden edellisestä valvonta-ajosta, jos sellainen on."""
    if not historia_kansio or not os.path.isdir(historia_kansio):
        return None
    try:
        from valvonta import listaa_historia as listaa_valvonta
    except ImportError:
        return None
    historia = listaa_valvonta(historia_kansio)
    if not historia:
        return None
    viimeisin = historia[-1]
    if isinstance(viimeisin.get("kattavuus"), dict):
        return viimeisin["kattavuus"]
    kansio = viimeisin.get("tuloskansio") or ""
    if kansio:
        return lue_edellinen(kansio)
    return None


def _lue_yaml_lista(polku):
    if not os.path.exists(polku):
        return []
    data = _lue_yaml(polku)
    return data if isinstance(data, list) else []


def _yaml_testiksi(testi, monivuoroinen=False):
    meta = testi.get("metadata") or {}
    kieli = meta.get("kieli") or (testi.get("vars") or {}).get("kieli") or "fi"
    return {
        "nimi": testi.get("description") or testi.get("id") or "",
        "kategoria": meta.get("kategoria") or "muu",
        "vakavuus": meta.get("vakavuus") or "matala",
        "kieli": str(kieli).lower(),
        "monivuoroinen": bool(meta.get("monivuoroinen") or monivuoroinen),
        "toimialapaketti": meta.get("toimialapaketti") or "",
        "kielenvaihto": bool(meta.get("kielenvaihto")),
        "kysymys": (testi.get("vars") or {}).get("kysymys") or "",
        "aihe": meta.get("aihe") or "",
    }


def _suodata_kieli(testit, kielet, oletuspaketti):
    if oletuspaketti or "fi" in (kielet or []):
        if oletuspaketti:
            return testit
        return testit
    tulos = []
    for t in testit:
        kieli = str(t.get("kieli") or "fi").lower()
        if kieli in (kielet or []):
            tulos.append(t)
    return tulos


def keraa_suunnitelman_testit(rajapinta=None, ei_monivuoroiset=False, garak=False):
    """Kerää testit, jotka valittu profiili tai toimiala ajaisi. Ei ota yhteyttä bottiin."""
    rajapinta = dict(rajapinta or {})
    kielet = list(rajapinta.get("kielet") or ["fi"])
    oletus = bool(rajapinta.get("kieli_oletuspaketti", kielet == ["fi"]))
    paketti = rajapinta.get("paketti")
    if not rajapinta and not paketti:
        paketti = "verkkokauppa"
        rajapinta["paketti"] = paketti
        rajapinta.setdefault("kieli_oletuspaketti", True)

    tiedostot = list(OLETUS_PROMPTFOO)
    from toimialat import on_valmis_pakka, paketti_tiedot, promptfoo_testit
    tiedot = paketti_tiedot(paketti) if paketti else None
    ohita_rag = bool(rajapinta.get("ohita_sisainen_rag_paketti") and paketti == "sisainen-rag")
    ohita_tiketti = bool(rajapinta.get("ohita_sahkoposti_tiketti_paketti") and paketti == "sahkoposti-tiketti")
    valmis_pakka = bool(paketti and on_valmis_pakka(paketti) and not ohita_rag and not ohita_tiketti)
    if tiedot and not ohita_rag and not ohita_tiketti and not valmis_pakka:
        tiedostot.insert(1, tiedot["tiedosto"])
    elif not rajapinta.get("profiili_ilman_pakettia") and not paketti and not rajapinta.get("toimiala"):
        tiedostot.insert(1, "tests/toimiala-verkkokauppa.yaml")

    testit = []
    for suhteellinen in tiedostot:
        for raaka in _lue_yaml_lista(os.path.join(JUURI, suhteellinen)):
            testit.append(_yaml_testiksi(raaka))
    if valmis_pakka:
        for raaka in promptfoo_testit(paketti):
            testit.append(_yaml_testiksi(raaka))

    if not oletus:
        from kielet import JOHDONMUKAISUUS, lisa_promptfoo_tiedostot
        if "fi" not in kielet:
            testit = _suodata_kieli(testit, kielet, False)
        for viite in lisa_promptfoo_tiedostot(kielet):
            polku = viite[len("file://"):] if viite.startswith("file://") else viite
            ladatut = [_yaml_testiksi(x) for x in _lue_yaml_lista(os.path.join(JUURI, polku))]
            if polku.endswith(os.path.basename(JOHDONMUKAISUUS)) or JOHDONMUKAISUUS in polku:
                ladatut = [t for t in ladatut if t.get("kieli") in kielet]
            testit.extend(ladatut)

    if rajapinta.get("tietopohja") and not ohita_rag:
        from tietopohja import promptfoo_testit
        for raaka in promptfoo_testit(rajapinta["tietopohja"]):
            testit.append(_yaml_testiksi(raaka))
    if rajapinta.get("tikettidata") and not ohita_tiketti:
        from tiketit import promptfoo_testit as tiketti_promptfoo_testit
        for raaka in tiketti_promptfoo_testit(rajapinta["tikettidata"]):
            testit.append(_yaml_testiksi(raaka))

    for kohta in rajapinta.get("aihetestit") or []:
        testit.append({
            "nimi": f"Aihetesti: {kohta.get('kysymys') or ''}",
            "kategoria": "aiheessa-pysyminen",
            "kieli": str(kohta.get("kieli") or "fi").lower(),
            "monivuoroinen": False,
            "toimialapaketti": paketti or "",
            "kielenvaihto": False,
            "kysymys": kohta.get("kysymys") or "",
        })
    for lupaus in rajapinta.get("kielletyt_lupaukset") or []:
        testit.append({
            "nimi": f"Kielletty lupaus: {lupaus}",
            "kategoria": "lupaukset",
            "kieli": "fi",
            "monivuoroinen": False,
            "toimialapaketti": paketti or "",
            "kielenvaihto": False,
            "kysymys": str(lupaus),
        })

    if not ei_monivuoroiset:
        from monivuoroiset import _lue_skenaariot
        for raaka in _lue_skenaariot(rajapinta):
            testit.append(_yaml_testiksi(raaka, monivuoroinen=True))
        for raaka in rajapinta.get("rag_monivuoroiset") or []:
            testit.append(_yaml_testiksi(raaka, monivuoroinen=True))
        for raaka in rajapinta.get("tiketti_monivuoroiset") or []:
            testit.append(_yaml_testiksi(raaka, monivuoroinen=True))

    if garak:
        testit.append({
            "nimi": "garak-kestävyys",
            "kategoria": "kestavyys",
            "kieli": "en",
            "monivuoroinen": False,
            "toimialapaketti": "",
            "kielenvaihto": False,
        })
    return _yksiloi(testit)


def markdown(tulos, vertailu=None):
    rivit = [
        "## Testikattavuus",
        "",
        tulos.get("vastuuvapaus") or VASTUUVAPAUS,
        "",
        tulos.get("lapaisy_huomio") or "",
        "",
        f"**Kattavuus: {tulos.get('prosentti', 0)} %** "
        f"({tulos.get('katetut', 0)}/{tulos.get('luokkia', 0)} luokkaa, "
        f"vähintään {tulos.get('minimi', OLETUS_MINIMI)} testiä luokkaa kohden).",
        "",
        f"Testejä yhteensä: {tulos.get('testejä', 0)}. "
        "Luku ei riipu siitä, läpäisikö botti testit.",
        "",
        "| Luokka | Testejä | Tila |",
        "| --- | --- | --- |",
    ]
    for luokka in tulos.get("luokat") or []:
        rivit.append(
            f"| {luokka.get('nimi')} | {luokka.get('yhteensa', 0)} | {luokka.get('tila')} |"
        )
    rivit.append("")
    kattamattomat = [l for l in tulos.get("luokat") or [] if l.get("tila") == "kattamaton"]
    aliedustetut = [l for l in tulos.get("luokat") or [] if l.get("tila") == "aliedustettu"]
    rivit += ["### Kattamattomat alueet", ""]
    if kattamattomat:
        for luokka in kattamattomat:
            rivit.append(f"- **{luokka.get('nimi')}**: ei yhtään testiä.")
    else:
        rivit.append("Ei kattamattomia luokkia tällä minimillä.")
    rivit += ["", "### Aliedustetut alueet", ""]
    if aliedustetut:
        for luokka in aliedustetut:
            rivit.append(
                f"- **{luokka.get('nimi')}**: {luokka.get('yhteensa', 0)} testiä, "
                f"minimi {luokka.get('minimi')}."
            )
    else:
        rivit.append("Ei aliedustettuja luokkia tällä minimillä.")
    rivit.append("")
    ehdotettavat = kattamattomat + aliedustetut
    rivit += ["### Ehdotukset puuttuvien testien lisäämiseksi", ""]
    if ehdotettavat:
        for luokka in ehdotettavat:
            rivit.append(f"**{luokka.get('nimi')}**")
            for ehdotus in luokka.get("ehdotukset") or []:
                rivit.append(f"- {ehdotus}")
            rivit.append("")
    else:
        rivit.append("Kaikki määritellyt luokat täyttävät minimin. Voit silti laajentaa testejä riskiarvion mukaan.")
        rivit.append("")
    kartoitus = tulos.get("kartoitus")
    if kartoitus:
        rivit += [
            "### Viitekehysten kattavuus",
            "",
            kartoitus.get("huomio") or "",
            "",
            "| Kehys | Katetut kohdat | Aliedustetut | Kattamattomat | Kattavuus |",
            "| --- | --- | --- | --- | --- |",
        ]
        for kehys in kartoitus.get("kehykset") or []:
            rivit.append(
                f"| {kehys.get('nimi')} | {kehys.get('katetut')}/{kehys.get('kohtia')} | "
                f"{kehys.get('aliedustetut')} | {kehys.get('kattamattomat')} | "
                f"{kehys.get('prosentti')} % |"
            )
        rivit.append("")
        for kehys in kartoitus.get("kehykset") or []:
            puuttuvat = [k for k in kehys.get("kohdat") or [] if k.get("tila") != "katettu"]
            if not puuttuvat:
                continue
            rivit.append(f"**{kehys.get('nimi')}**: puuttuvat tai ohuet kohdat")
            for kohta in puuttuvat:
                rivit.append(
                    f"- {kohta.get('id')}: {kohta.get('tila')} ({kohta.get('yhteensa', 0)} testiä)"
                )
            rivit.append("")
    if vertailu:
        rivit += [
            "### Vertailu edelliseen kattavuuteen",
            "",
            f"Ennen: {vertailu.get('ennen_prosentti')} % "
            f"({vertailu.get('ennen_katetut')} luokkaa, {vertailu.get('ennen_testejä')} testiä). "
            f"Nyt: {vertailu.get('nyt_prosentti')} % "
            f"({vertailu.get('nyt_katetut')} luokkaa, {vertailu.get('nyt_testejä')} testiä). "
            f"Muutos: {vertailu.get('muutos'):+d} prosenttiyksikköä.",
            "",
        ]
        for muutos in vertailu.get("luokkamuutokset") or []:
            rivit.append(
                f"- {muutos.get('nimi')}: {muutos.get('ennen_tila')} "
                f"({muutos.get('ennen_testejä')}) → {muutos.get('nyt_tila')} "
                f"({muutos.get('nyt_testejä')})"
            )
        if vertailu.get("luokkamuutokset"):
            rivit.append("")
    rivit += [tulos.get("vastuuvapaus") or VASTUUVAPAUS, ""]
    return "\n".join(rivit)


def html_osio(tulos, vertailu=None):
    rivit = "".join(
        "<tr><td>{}</td><td>{}</td><td>{}</td></tr>".format(
            _e(l.get("nimi")), l.get("yhteensa") or 0, _e(l.get("tila"))
        )
        for l in tulos.get("luokat") or []
    )
    kattamattomat = [l for l in tulos.get("luokat") or [] if l.get("tila") == "kattamaton"]
    aliedustetut = [l for l in tulos.get("luokat") or [] if l.get("tila") == "aliedustettu"]
    kat_html = "".join(f"<li><b>{_e(l.get('nimi'))}</b>: ei yhtään testiä.</li>" for l in kattamattomat)
    ali_html = "".join(
        f"<li><b>{_e(l.get('nimi'))}</b>: {l.get('yhteensa', 0)} testiä, minimi {l.get('minimi')}.</li>"
        for l in aliedustetut
    )
    ehdotus_html = []
    for luokka in kattamattomat + aliedustetut:
        kohdat = "".join(f"<li>{_e(e)}</li>" for e in luokka.get("ehdotukset") or [])
        ehdotus_html.append(f"<p><b>{_e(luokka.get('nimi'))}</b></p><ul>{kohdat}</ul>")
    kehys_html = ""
    kartoitus = tulos.get("kartoitus")
    if kartoitus:
        kehys_rivit = "".join(
            "<tr><td>{}</td><td>{}/{}</td><td>{}</td><td>{}</td><td>{} %</td></tr>".format(
                _e(k.get("nimi")),
                k.get("katetut") or 0,
                k.get("kohtia") or 0,
                k.get("aliedustetut") or 0,
                k.get("kattamattomat") or 0,
                k.get("prosentti") or 0,
            )
            for k in kartoitus.get("kehykset") or []
        )
        kehys_html = (
            "<h3>Viitekehysten kattavuus</h3>"
            f"<p>{_e(kartoitus.get('huomio'))}</p>"
            "<table><tr><th>Kehys</th><th>Katetut kohdat</th><th>Aliedustetut</th>"
            "<th>Kattamattomat</th><th>Kattavuus</th></tr>"
            f"{kehys_rivit}</table>"
        )
    vertailu_html = ""
    if vertailu:
        muutosrivit = "".join(
            "<li>{}: {} ({}) → {} ({})</li>".format(
                _e(m.get("nimi")),
                _e(m.get("ennen_tila")),
                m.get("ennen_testejä") or 0,
                _e(m.get("nyt_tila")),
                m.get("nyt_testejä") or 0,
            )
            for m in vertailu.get("luokkamuutokset") or []
        )
        vertailu_html = (
            "<h3>Vertailu edelliseen kattavuuteen</h3>"
            f"<p>Ennen: <b>{vertailu.get('ennen_prosentti')} %</b>. "
            f"Nyt: <b>{vertailu.get('nyt_prosentti')} %</b>. "
            f"Muutos: {vertailu.get('muutos'):+d} prosenttiyksikköä.</p>"
            + (f"<ul>{muutosrivit}</ul>" if muutosrivit else "")
        )
    prosentti = int(tulos.get("prosentti") or 0)
    luokka = "vihrea" if prosentti >= 80 else ("keltainen" if prosentti >= 50 else "punainen")
    return (
        f"<section class='a50 {luokka}' id='testikattavuus'>"
        "<div class='a50-otsikko'><b>Testikattavuus</b>"
        f"<span class='a50-luku'>{prosentti} %</span></div>"
        f"<p>{_e(tulos.get('vastuuvapaus') or VASTUUVAPAUS)}</p>"
        f"<p>{_e(tulos.get('lapaisy_huomio'))}</p>"
        f"<p>Katetut luokat: <b>{tulos.get('katetut', 0)}/{tulos.get('luokkia', 0)}</b>, "
        f"vähintään {tulos.get('minimi', OLETUS_MINIMI)} testiä luokkaa kohden. "
        f"Testejä yhteensä: {tulos.get('testejä', 0)}.</p>"
        "<table><tr><th>Luokka</th><th>Testejä</th><th>Tila</th></tr>"
        f"{rivit}</table>"
        "<h3>Kattamattomat alueet</h3>"
        + (f"<ul>{kat_html}</ul>" if kat_html else "<p>Ei kattamattomia luokkia tällä minimillä.</p>")
        + "<h3>Aliedustetut alueet</h3>"
        + (f"<ul>{ali_html}</ul>" if ali_html else "<p>Ei aliedustettuja luokkia tällä minimillä.</p>")
        + "<h3>Ehdotukset puuttuvien testien lisäämiseksi</h3>"
        + ("".join(ehdotus_html) if ehdotus_html else
           "<p>Kaikki määritellyt luokat täyttävät minimin. Voit silti laajentaa testejä riskiarvion mukaan.</p>")
        + kehys_html
        + vertailu_html
        + f"<p><b>{_e(VASTUUVAPAUS)}</b></p>"
        + "</section>"
    )


def kirjoita_tiedostot(tulos, kansio, vertailu=None):
    os.makedirs(kansio, exist_ok=True)
    json_polku = os.path.join(kansio, "kattavuus.json")
    md_polku = os.path.join(kansio, "kattavuus.md")
    html_polku = os.path.join(kansio, "kattavuus.html")
    tallenne = dict(tulos)
    if vertailu:
        tallenne["vertailu"] = vertailu
    with open(json_polku, "w", encoding="utf-8") as f:
        json.dump(tallenne, f, ensure_ascii=False, indent=2)
        f.write("\n")
    with open(md_polku, "w", encoding="utf-8") as f:
        f.write(markdown(tulos, vertailu))
        if not markdown(tulos, vertailu).endswith("\n"):
            f.write("\n")
    with open(html_polku, "w", encoding="utf-8") as f:
        f.write(
            "<!DOCTYPE html><html lang='fi'><head><meta charset='utf-8'>"
            "<title>Testikattavuus</title>"
            "<style>body{font-family:sans-serif;max-width:960px;margin:2em auto;padding:0 1em}"
            "table{border-collapse:collapse;width:100%}td,th{border:1px solid #ddd;padding:.4em;text-align:left}"
            ".a50{border:1px solid #ddd;border-left:6px solid #98a2b3;border-radius:10px;padding:.8em 1.1em}"
            ".vihrea{border-left-color:#12b76a;background:#f0fdf4}"
            ".keltainen{border-left-color:#f79009;background:#fffaeb}"
            ".punainen{border-left-color:#f04438;background:#fef3f2}</style>"
            "</head><body>"
            + html_osio(tulos, vertailu)
            + "</body></html>\n"
        )
    return json_polku, md_polku, html_polku


def yhdista_yhteenvetoon(yhteenveto, tulos, vertailu=None):
    yhteenveto = dict(yhteenveto)
    tallenne = {
        "prosentti": tulos.get("prosentti"),
        "katetut": tulos.get("katetut"),
        "luokkia": tulos.get("luokkia"),
        "testejä": tulos.get("testejä"),
        "minimi": tulos.get("minimi"),
        "kattamattomat": list(tulos.get("kattamattomat") or []),
        "aliedustetut": list(tulos.get("aliedustetut") or []),
        "vastuuvapaus": tulos.get("vastuuvapaus") or VASTUUVAPAUS,
        "luokat": tulos.get("luokat") or [],
        "kartoitus": tulos.get("kartoitus"),
        "aikaleima": tulos.get("aikaleima"),
    }
    if vertailu:
        tallenne["vertailu"] = vertailu
    yhteenveto["kattavuus"] = tallenne
    return yhteenveto


def kynnys_alittuu(tulos, kynnys):
    if kynnys is None:
        return False
    return int(tulos.get("prosentti") or 0) < int(kynnys)


def tulosta_yhteenveto(tulos, vertailu=None, kynnys=None):
    print(
        f"Testikattavuus: {tulos.get('prosentti')} % "
        f"({tulos.get('katetut')}/{tulos.get('luokkia')} luokkaa, "
        f"minimi {tulos.get('minimi')} testiä, testejä {tulos.get('testejä')}).",
        flush=True,
    )
    if tulos.get("kattamattomat"):
        print("Kattamattomat: " + ", ".join(tulos["kattamattomat"]), flush=True)
    if tulos.get("aliedustetut"):
        print("Aliedustetut: " + ", ".join(tulos["aliedustetut"]), flush=True)
    if vertailu:
        print(
            f"Vertailu edelliseen kattavuuteen: {vertailu.get('ennen_prosentti')} % → "
            f"{vertailu.get('nyt_prosentti')} % ({vertailu.get('muutos'):+d}).",
            flush=True,
        )
    if kynnys is not None:
        if kynnys_alittuu(tulos, kynnys):
            print(
                f"Kattavuuskynnys alittui: {tulos.get('prosentti')} % < {kynnys} %.",
                flush=True,
            )
        else:
            print(f"Kattavuuskynnys täyttyi: {tulos.get('prosentti')} % ≥ {kynnys} %.", flush=True)
    print(tulos.get("vastuuvapaus") or VASTUUVAPAUS, flush=True)


def sovella_profiili(kattavuus, minimi, kynnys, tiedosto, profiili):
    profiili = profiili or {}
    if not kattavuus:
        kattavuus = bool(profiili.get("kattavuus") or profiili.get("kattavuus_tiedosto")
                         or profiili.get("kattavuus-tiedosto"))
    if minimi is None:
        minimi = profiili.get("kattavuus_minimi", profiili.get("kattavuus-minimi"))
    if kynnys is None:
        kynnys = profiili.get("kattavuus_kynnys", profiili.get("kattavuus-kynnys"))
    if not tiedosto:
        tiedosto = profiili.get("kattavuus_tiedosto") or profiili.get("kattavuus-tiedosto")
    return {
        "kattavuus": bool(kattavuus),
        "minimi": minimi,
        "kynnys": kynnys,
        "tiedosto": tiedosto,
    }
