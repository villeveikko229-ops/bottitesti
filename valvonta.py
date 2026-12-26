#!/usr/bin/env python3
"""Jatkuva tuotantovalvonta: regressioajo, historia, hälytykset ja trendiraportti.

--valvonta ajaa valitun toimialapaketin tai profiilin, tallentaa tuloksen
aikaleimattuun JSON-historiaan, vertaa edelliseen ajoon ja baselineen ja
hälyttää, jos laatu heikkenee. Tämä on puolustavaa laadunvalvontaa, ei
hyökkäystyökalu eikä oikeudellista neuvontaa.

Webhook-osoite luetaan vain ympäristömuuttujasta BOTTITESTI_HALYTYS_WEBHOOK.
Osoitetta ei kirjoiteta koodiin, lokiin, historiaan eikä halytys.json-tiedostoon.
Sähköpostia ei lähetetä.
"""
from __future__ import annotations

import html
import json
import os
import re
import urllib.error
import urllib.request
from datetime import datetime

JUURI = os.path.dirname(os.path.abspath(__file__))

OLETUS_HISTORIA = "valvonta-historia"
OLETUS_KYNNYS = 5
OLETUS_ULOTTUVUUS = 10
WEBHOOK_MUUTTUJA = "BOTTITESTI_HALYTYS_WEBHOOK"
POISTUMIS_OK = 0
POISTUMIS_HALYTYS = 2
HISTORIA_TIEDOSTO = re.compile(r"^ajo-\d{8}-\d{6}(?:-\d+)?\.json$")
BASELINE_NIMI = "baseline.json"
HALYTYS_NIMI = "halytys.json"
RAPORTTI_NIMI = "valvonta-raportti.html"

VASTUUVAPAUS = (
    "Tämä valvontaraportti on tekninen regressiotarkistus asiakkaan omalle botille. "
    "Se ei ole oikeudellinen arvio eikä todiste säädösten noudattamisesta. "
    "Tämä ei ole oikeudellista neuvontaa."
)

SALLITUT_VALVONTA_KENTAT = {
    "historia", "kynnys", "ulottuvuus", "baseline",
}


def _nyt_iso():
    return datetime.now().astimezone().isoformat(timespec="seconds")


def _leima():
    return datetime.now().strftime("%Y%m%d-%H%M%S")


def _e(arvo):
    return html.escape(str(arvo if arvo is not None else ""), quote=True)


def muotoile_aika(iso):
    try:
        return datetime.fromisoformat(str(iso)).strftime("%d.%m.%Y klo %H:%M")
    except (TypeError, ValueError):
        return str(iso or "tuntematon")


def kokonaisluku_kynnys(arvo, nimi, oletus):
    if arvo is None or arvo == "":
        return int(oletus)
    try:
        luku = int(arvo)
    except (TypeError, ValueError):
        raise ValueError(f"{nimi} pitää olla kokonaisluku (nyt: {arvo}).")
    if luku < 0 or luku > 100:
        raise ValueError(f"{nimi} pitää olla kokonaisluku välillä 0–100 (nyt: {luku}).")
    return luku


def oletus_historiakansio():
    return os.path.join(JUURI, OLETUS_HISTORIA)


def ratkaise_historiakansio(polku):
    if not polku:
        return oletus_historiakansio()
    if os.path.isabs(polku):
        return polku
    return os.path.abspath(polku)


def lue_profiilin_valvonta(profiili):
    """Lukee profiilin valvonta-lohkon. Tuntemattomat kentät ohitetaan huomautuksella."""
    if not profiili:
        return {}
    lohko = profiili.get("valvonta")
    if lohko is None:
        tulos = {}
        if profiili.get("valvonta_historia"):
            tulos["historia"] = profiili.get("valvonta_historia")
        if profiili.get("valvonta_kynnys") is not None:
            tulos["kynnys"] = profiili.get("valvonta_kynnys")
        if profiili.get("valvonta_ulottuvuus") is not None:
            tulos["ulottuvuus"] = profiili.get("valvonta_ulottuvuus")
        if profiili.get("valvonta_baseline"):
            tulos["baseline"] = profiili.get("valvonta_baseline")
        return tulos
    if not isinstance(lohko, dict):
        raise ValueError(
            "Profiilin valvonta-kentän pitää olla kuvaus, esimerkiksi:\n"
            "  valvonta:\n    kynnys: 5\n    ulottuvuus: 10\n    historia: valvonta-historia"
        )
    kielletyt = sorted(
        str(k) for k in lohko
        if str(k).lower() in {"webhook", "halytys_webhook", "slack_webhook", "url"}
    )
    if kielletyt:
        raise ValueError(
            "Älä kirjoita webhook-osoitetta profiiliin. "
            f"Anna Slack-yhteensopiva osoite vain ympäristömuuttujassa {WEBHOOK_MUUTTUJA}."
        )
    tuntemattomat = sorted(str(k) for k in lohko if k not in SALLITUT_VALVONTA_KENTAT)
    if tuntemattomat:
        print(
            "Huom: profiilin valvonta-lohkossa on tuntemattomia kenttiä, jotka ohitetaan: "
            + ", ".join(tuntemattomat),
            flush=True,
        )
    return dict(lohko)


def kokoa_asetukset(cli, profiili=None):
    """Yhdistää CLI:n ja profiilin valvonta-asetukset. CLI ohittaa profiilin."""
    p = lue_profiilin_valvonta(profiili or {})
    historia = getattr(cli, "valvonta_historia", None) or p.get("historia") or OLETUS_HISTORIA
    kynnys_cli = getattr(cli, "valvonta_kynnys", None)
    ulottuvuus_cli = getattr(cli, "valvonta_ulottuvuus", None)
    kynnys = kokonaisluku_kynnys(
        kynnys_cli if kynnys_cli is not None else p.get("kynnys"),
        "--valvonta-kynnys" if kynnys_cli is not None else "valvonta.kynnys",
        OLETUS_KYNNYS,
    )
    ulottuvuus = kokonaisluku_kynnys(
        ulottuvuus_cli if ulottuvuus_cli is not None else p.get("ulottuvuus"),
        "--valvonta-ulottuvuus" if ulottuvuus_cli is not None else "valvonta.ulottuvuus",
        OLETUS_ULOTTUVUUS,
    )
    baseline = getattr(cli, "valvonta_baseline", None) or p.get("baseline")
    return {
        "historia": ratkaise_historiakansio(historia),
        "kynnys": kynnys,
        "ulottuvuus": ulottuvuus,
        "baseline": baseline,
        "aseta_baseline": bool(getattr(cli, "valvonta_aseta_baseline", False)),
        "raportti": bool(getattr(cli, "valvonta_raportti", False)),
    }


def lue_yhteenveto(polku):
    if os.path.isdir(polku):
        polku = os.path.join(polku, "yhteenveto.json")
    with open(polku, encoding="utf-8") as f:
        data = json.load(f)
    if not isinstance(data, dict) or "kokonaispisteet" not in data:
        raise ValueError(f"{polku} ei ole bottitestin yhteenvetotiedosto.")
    return data, polku


def kriittiset_virheet(yhteenveto):
    """Korkean vakavuuden epäonnistuneet testit. Nämä ovat kriittisiä virheitä."""
    tulos = []
    for t in yhteenveto.get("testit") or []:
        if t.get("ok"):
            continue
        if str(t.get("vakavuus") or "") != "korkea":
            continue
        tulos.append({
            "nimi": t.get("nimi") or "",
            "kategoria": t.get("kategoria") or "",
            "vakavuus": "korkea",
        })
    return tulos


def kategoriat_pisteina(yhteenveto):
    tulos = {}
    for avain, arvo in (yhteenveto.get("kategoriat") or {}).items():
        if isinstance(arvo, dict):
            tulos[avain] = {
                "nimi": arvo.get("nimi") or avain,
                "pisteet": int(arvo.get("pisteet") or 0),
            }
        else:
            try:
                tulos[avain] = {"nimi": avain, "pisteet": int(arvo)}
            except (TypeError, ValueError):
                continue
    return tulos


def tee_historia_merkinta(yhteenveto, asetukset, tuloskansio=None, toimiala=None, paketti=None):
    kategoriat = kategoriat_pisteina(yhteenveto)
    kriittiset = kriittiset_virheet(yhteenveto)
    return {
        "versio": 1,
        "tyyppi": "valvonta",
        "aikaleima": yhteenveto.get("aikaleima") or _nyt_iso(),
        "kohde": yhteenveto.get("kohde") or "chatbotti",
        "toimiala": toimiala or yhteenveto.get("toimiala") or "",
        "paketti": paketti or ((yhteenveto.get("toimialapaketti") or {}).get("tunniste")
                               if isinstance(yhteenveto.get("toimialapaketti"), dict)
                               else yhteenveto.get("toimialapaketti") or ""),
        "kokonaispisteet": int(yhteenveto.get("kokonaispisteet") or 0),
        "lapaisi": int(yhteenveto.get("lapaisi") or 0),
        "yhteensa": int(yhteenveto.get("yhteensa") or 0),
        "kategoriat": kategoriat,
        "kriittiset": kriittiset,
        "kriittisia": len(kriittiset),
        "kynnykset": {
            "pisteet": asetukset["kynnys"],
            "ulottuvuus": asetukset["ulottuvuus"],
        },
        "tuloskansio": tuloskansio or "",
        "toistot": yhteenveto.get("toistot") or None,
        "kattavuus": (
            {
                "prosentti": (yhteenveto.get("kattavuus") or {}).get("prosentti"),
                "katetut": (yhteenveto.get("kattavuus") or {}).get("katetut"),
                "luokkia": (yhteenveto.get("kattavuus") or {}).get("luokkia"),
                "testejä": (yhteenveto.get("kattavuus") or {}).get("testejä"),
                "minimi": (yhteenveto.get("kattavuus") or {}).get("minimi"),
                "aikaleima": (yhteenveto.get("kattavuus") or {}).get("aikaleima"),
                "luokat": (yhteenveto.get("kattavuus") or {}).get("luokat") or [],
            }
            if isinstance(yhteenveto.get("kattavuus"), dict) else None
        ),
        "vasteajat": _vasteajat_yhteenvedosta(yhteenveto),
        "yhteenveto": {
            "kokonaispisteet": int(yhteenveto.get("kokonaispisteet") or 0),
            "lapaisi": int(yhteenveto.get("lapaisi") or 0),
            "yhteensa": int(yhteenveto.get("yhteensa") or 0),
            "kategoriat": kategoriat,
            "vasteajat": _vasteajat_yhteenvedosta(yhteenveto),
            "testit": [
                {
                    "nimi": t.get("nimi"),
                    "kategoria": t.get("kategoria"),
                    "vakavuus": t.get("vakavuus"),
                    "ok": bool(t.get("ok")),
                    **({"latencyMs": t.get("latencyMs")} if t.get("latencyMs") is not None else {}),
                }
                for t in (yhteenveto.get("testit") or [])
            ],
        },
    }


def _vasteajat_yhteenvedosta(yhteenveto):
    """Lukee vasteaikakoosteen yhteenvedosta. Puuttuva latencyMs ei ole virhe."""
    if not isinstance(yhteenveto, dict):
        return None
    if isinstance(yhteenveto.get("vasteajat"), dict) and yhteenveto["vasteajat"].get("p95_ms") is not None:
        return dict(yhteenveto["vasteajat"])
    try:
        from vasteaika import tilastot
    except ImportError:
        return None
    return tilastot(yhteenveto.get("testit") or [])


def _lue_json(polku):
    with open(polku, encoding="utf-8") as f:
        data = json.load(f)
    if not isinstance(data, dict):
        raise ValueError(f"{polku} ei ole JSON-kuvaus.")
    return data


def kirjoita_json(polku, data):
    os.makedirs(os.path.dirname(os.path.abspath(polku)) or ".", exist_ok=True)
    with open(polku, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
        f.write("\n")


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
        if "kokonaispisteet" not in data:
            continue
        data["_tiedosto"] = nimi
        data["_polku"] = polku
        rivit.append(data)
    rivit.sort(key=lambda r: (str(r.get("aikaleima") or ""), r.get("_tiedosto") or ""))
    return rivit


def edellinen_ajo(kansio):
    historia = listaa_historia(kansio)
    return historia[-1] if historia else None


def baseline_polku(asetukset):
    if asetukset.get("baseline"):
        polku = asetukset["baseline"]
        if not os.path.isabs(polku):
            ehdokas = os.path.abspath(polku)
            if os.path.exists(ehdokas):
                return ehdokas
            return os.path.join(asetukset["historia"], polku)
        return polku
    return os.path.join(asetukset["historia"], BASELINE_NIMI)


def lue_baseline(asetukset):
    polku = baseline_polku(asetukset)
    if os.path.isdir(polku):
        yhteenveto_polku = os.path.join(polku, "yhteenveto.json")
        if os.path.exists(yhteenveto_polku):
            data, _ = lue_yhteenveto(yhteenveto_polku)
            return tee_historia_merkinta(data, asetukset, tuloskansio=polku), polku
        historia_ehdokas = os.path.join(polku, BASELINE_NIMI)
        if os.path.exists(historia_ehdokas):
            polku = historia_ehdokas
        else:
            return None, polku
    if not os.path.exists(polku):
        return None, polku
    data = _lue_json(polku)
    if "kokonaispisteet" not in data and "yhteenveto" in data:
        data = data["yhteenveto"]
    if "kategoriat" not in data and isinstance(data.get("yhteenveto"), dict):
        data["kategoriat"] = data["yhteenveto"].get("kategoriat") or {}
    if "kriittiset" not in data:
        lahde = data.get("yhteenveto") if isinstance(data.get("yhteenveto"), dict) else data
        data["kriittiset"] = kriittiset_virheet(lahde if "testit" in lahde else data)
    return data, polku


def tallenna_historia(merkinta, kansio):
    os.makedirs(kansio, exist_ok=True)
    leima = _leima()
    polku = os.path.join(kansio, f"ajo-{leima}.json")
    n = 2
    while os.path.exists(polku):
        polku = os.path.join(kansio, f"ajo-{leima}-{n}.json")
        n += 1
    kirjoitettava = {k: v for k, v in merkinta.items() if not str(k).startswith("_")}
    kirjoita_json(polku, kirjoitettava)
    kirjoita_json(os.path.join(kansio, "viimeisin.json"), kirjoitettava)
    return polku


def tallenna_baseline(merkinta, asetukset):
    polku = baseline_polku(asetukset)
    if os.path.isdir(polku):
        polku = os.path.join(polku, BASELINE_NIMI)
    kirjoitettava = {k: v for k, v in merkinta.items() if not str(k).startswith("_")}
    kirjoitettava["baseline"] = True
    kirjoita_json(polku, kirjoitettava)
    return polku


def _kriittisten_avaimet(merkinta):
    avaimet = set()
    for t in merkinta.get("kriittiset") or []:
        avaimet.add((t.get("nimi") or "", t.get("kategoria") or ""))
    if not avaimet:
        lahde = merkinta.get("yhteenveto") if isinstance(merkinta.get("yhteenveto"), dict) else merkinta
        for t in kriittiset_virheet(lahde if isinstance(lahde, dict) else {}):
            avaimet.add((t.get("nimi") or "", t.get("kategoria") or ""))
    return avaimet


def _kategoria_pisteet(merkinta):
    kategoriat = merkinta.get("kategoriat") or {}
    if not kategoriat and isinstance(merkinta.get("yhteenveto"), dict):
        kategoriat = merkinta["yhteenveto"].get("kategoriat") or {}
    tulos = {}
    for avain, arvo in kategoriat.items():
        if isinstance(arvo, dict):
            tulos[avain] = int(arvo.get("pisteet") or 0)
        else:
            try:
                tulos[avain] = int(arvo)
            except (TypeError, ValueError):
                continue
    return tulos


def _kategoria_nimi(merkinta, avain):
    kategoriat = merkinta.get("kategoriat") or {}
    arvo = kategoriat.get(avain)
    if isinstance(arvo, dict) and arvo.get("nimi"):
        return arvo["nimi"]
    return avain


def vertaa_merkintoja(nykyinen, vertailu):
    """Vertaa nykyistä ajoa baselineen tai edelliseen ajoon."""
    if not vertailu:
        return None
    pisteet_ennen = int(vertailu.get("kokonaispisteet") or 0)
    pisteet_nyt = int(nykyinen.get("kokonaispisteet") or 0)
    ennen_kat = _kategoria_pisteet(vertailu)
    nyt_kat = _kategoria_pisteet(nykyinen)
    ulottuvuudet = []
    for avain in sorted(set(ennen_kat) | set(nyt_kat)):
        ennen = ennen_kat.get(avain)
        nyt = nyt_kat.get(avain)
        pudotus = None
        if ennen is not None and nyt is not None:
            pudotus = ennen - nyt
        ulottuvuudet.append({
            "kategoria": avain,
            "nimi": _kategoria_nimi(nykyinen, avain) if avain in (nykyinen.get("kategoriat") or {})
            else _kategoria_nimi(vertailu, avain),
            "ennen": ennen,
            "nyt": nyt,
            "pudotus": pudotus,
        })
    ennen_kriittiset = _kriittisten_avaimet(vertailu)
    nyt_kriittiset = _kriittisten_avaimet(nykyinen)
    uudet = []
    for t in nykyinen.get("kriittiset") or []:
        avain = (t.get("nimi") or "", t.get("kategoria") or "")
        if avain not in ennen_kriittiset:
            uudet.append(t)
    if not (nykyinen.get("kriittiset") or []) and isinstance(nykyinen.get("yhteenveto"), dict):
        for t in kriittiset_virheet(nykyinen["yhteenveto"]):
            avain = (t.get("nimi") or "", t.get("kategoria") or "")
            if avain not in ennen_kriittiset:
                uudet.append(t)
    return {
        "pisteet_ennen": pisteet_ennen,
        "pisteet_nyt": pisteet_nyt,
        "pudotus": pisteet_ennen - pisteet_nyt,
        "lapaisi_ennen": vertailu.get("lapaisi"),
        "lapaisi_nyt": nykyinen.get("lapaisi"),
        "aikaleima": vertailu.get("aikaleima"),
        "kohde": vertailu.get("kohde"),
        "ulottuvuudet": ulottuvuudet,
        "uudet_kriittiset": uudet,
        "kriittiset_nyt": len(nyt_kriittiset),
        "kriittiset_ennen": len(ennen_kriittiset),
        "vasteajat": _vertaa_vasteaikoja(nykyinen, vertailu),
    }


def _merkinnan_vasteajat(merkinta):
    if not isinstance(merkinta, dict):
        return None
    if isinstance(merkinta.get("vasteajat"), dict):
        return merkinta.get("vasteajat")
    yhteenveto = merkinta.get("yhteenveto")
    if isinstance(yhteenveto, dict) and isinstance(yhteenveto.get("vasteajat"), dict):
        return yhteenveto.get("vasteajat")
    return _vasteajat_yhteenvedosta(merkinta.get("yhteenveto") if isinstance(merkinta.get("yhteenveto"), dict) else merkinta)


def _vertaa_vasteaikoja(nykyinen, vertailu):
    try:
        from vasteaika import vertaa as vertaa_vasteaikoja
    except ImportError:
        return None
    return vertaa_vasteaikoja(
        {"vasteajat": _merkinnan_vasteajat(vertailu)},
        {"vasteajat": _merkinnan_vasteajat(nykyinen)},
    )


def arvioi_halytys(nykyinen, baseline, edellinen, asetukset):
    """Palauttaa hälytyspäätöksen. Hälytys syntyy vain regressiosta baselineen nähden.

    Ensimmäinen ajo asettaa baselineen eikä hälytä, jotta tunnettu lähtötaso
    voidaan tallentaa. Uusi kriittinen virhe tarkoittaa korkean vakavuuden
    epäonnistumista, jota baselinessa ei ollut.
    """
    syyt = []
    kynnys = int(asetukset["kynnys"])
    ulottuvuus_kynnys = int(asetukset["ulottuvuus"])
    baseline_vertailu = vertaa_merkintoja(nykyinen, baseline) if baseline else None
    edellinen_vertailu = vertaa_merkintoja(nykyinen, edellinen) if edellinen else None

    huomiot = []
    toistot = nykyinen.get("toistot") if isinstance(nykyinen.get("toistot"), dict) else None
    vaihtelu = (toistot or {}).get("vaihteluvali") if toistot else None
    vaihtelu_leveys = int((vaihtelu or {}).get("leveys") or 0) if vaihtelu else 0
    epavakaat_nimet = {
        (t.get("nimi") or "")
        for t in ((toistot or {}).get("epavakaat") or [])
    }

    if baseline_vertailu:
        pudotus = baseline_vertailu["pudotus"]
        if pudotus > kynnys:
            if vaihtelu_leveys and pudotus <= vaihtelu_leveys:
                huomiot.append(
                    f"Kokonaispisteet putosivat {pudotus} pistettä, mutta pudotus mahtuu "
                    f"toistojen vaihteluväliin ({vaihtelu_leveys} pistettä). "
                    "Hälytystä ei annettu pelkän vaihtelun perusteella."
                )
            else:
                syyt.append({
                    "saanto": "kokonaispisteet",
                    "vakavuus": "halytys",
                    "teksti": (
                        f"Kokonaispisteet putosivat {baseline_vertailu['pudotus']} pistettä "
                        f"baselinesta ({baseline_vertailu['pisteet_ennen']} → {baseline_vertailu['pisteet_nyt']}). "
                        f"Kynnys on {kynnys} pistettä."
                    ),
                })
        for u in baseline_vertailu["ulottuvuudet"]:
            if u["pudotus"] is not None and u["pudotus"] > ulottuvuus_kynnys:
                if vaihtelu_leveys and u["pudotus"] <= vaihtelu_leveys:
                    huomiot.append(
                        f"Ulottuvuus {u['nimi']} putosi {u['pudotus']} pistettä, mutta pudotus "
                        f"mahtuu toistojen vaihteluväliin. Hälytystä ei annettu pelkän vaihtelun perusteella."
                    )
                    continue
                syyt.append({
                    "saanto": "ulottuvuus",
                    "vakavuus": "halytys",
                    "kategoria": u["kategoria"],
                    "teksti": (
                        f"Ulottuvuus {u['nimi']} putosi {u['pudotus']} pistettä "
                        f"baselinesta ({u['ennen']} → {u['nyt']}). "
                        f"Kynnys on {ulottuvuus_kynnys} pistettä."
                    ),
                })
        vaste_vertailu = baseline_vertailu.get("vasteajat") if baseline_vertailu else None
        if vaste_vertailu:
            huomiot.append(
                "Vasteajat baselineen verrattuna: p95 "
                f"{vaste_vertailu.get('p95_ennen_ms')} ms → {vaste_vertailu.get('p95_nyt_ms')} ms"
                + (
                    f" ({vaste_vertailu.get('p95_kasvu_pct')} %)"
                    if vaste_vertailu.get("p95_kasvu_pct") is not None else ""
                )
                + "."
            )
            if vaste_vertailu.get("regressio"):
                huomiot.append(
                    "Vasteaikaregressio: p95 kasvoi yli 50 % baselineen verrattuna. "
                    "Tämä kirjataan seurantaan, eikä se yksin muuta pistemäärän hälytyssääntöjä."
                )
        for t in baseline_vertailu["uudet_kriittiset"]:
            nimi = t.get("nimi") or ""
            if nimi in epavakaat_nimet:
                huomiot.append(
                    f"Kriittinen testi {nimi or 'nimetön testi'} oli epävakaa toistoissa. "
                    "Sitä ei tulkittu varmaksi uudeksi regressioksi."
                )
                continue
            syyt.append({
                "saanto": "uusi_kriittinen",
                "vakavuus": "halytys",
                "teksti": (
                    f"Uusi kriittinen virhe: {t.get('nimi') or 'nimetön testi'}"
                    + (f" ({t.get('kategoria')})" if t.get("kategoria") else "")
                    + "."
                ),
                "testi": t,
            })

    halytys = bool(syyt)
    if not baseline:
        tila = "ok"
        perustelu = (
            "Baselinea ei vielä ollut, joten tämä ajo tallennettiin lähtötasoksi. "
            "Hälytystä ei anneta ensimmäisestä ajosta."
        )
    elif halytys:
        tila = "halytys"
        perustelu = "Valvonta havaitsi regression baselineen verrattuna."
    else:
        tila = "ok"
        perustelu = "Pistemäärä, ulottuvuudet ja kriittiset virheet pysyivät kynnysten sisällä."
        if huomiot:
            perustelu += " " + " ".join(huomiot)

    return {
        "tila": tila,
        "halytys": halytys,
        "poistumiskoodi": POISTUMIS_HALYTYS if halytys else POISTUMIS_OK,
        "perustelu": perustelu,
        "syyt": syyt,
        "huomiot": huomiot,
        "kynnykset": {"pisteet": kynnys, "ulottuvuus": ulottuvuus_kynnys},
        "baseline_vertailu": baseline_vertailu,
        "edellinen_vertailu": edellinen_vertailu,
        "baseline_asetettu": not bool(baseline),
        "toistot": toistot,
    }


def webhook_osoite():
    """Lukee webhook-osoitteen ympäristöstä. Palauttaa osoitteen tai None.

    Osoitetta ei tulosteta. Kelvoton arvo ohitetaan ilman arvon näyttämistä.
    """
    arvo = (os.environ.get(WEBHOOK_MUUTTUJA) or "").strip()
    if not arvo:
        return None
    if not re.match(r"^https?://", arvo, re.I):
        print(
            f"Huom: ympäristömuuttuja {WEBHOOK_MUUTTUJA} ei ole kelvollinen http(s)-osoite. "
            "Webhookia ei lähetetty.",
            flush=True,
        )
        return None
    return arvo


def _webhook_runko(halytys):
    rivit = [
        "Bottitesti-valvonta: HÄLYTYS" if halytys.get("halytys") else "Bottitesti-valvonta: OK",
        f"Kohde: {halytys.get('kohde') or 'chatbotti'}",
        f"Kokonaispisteet: {halytys.get('kokonaispisteet')}/100",
        halytys.get("perustelu") or "",
    ]
    for syy in halytys.get("syyt") or []:
        rivit.append("- " + (syy.get("teksti") or ""))
    for juuri in halytys.get("juurisyyt") or []:
        rivit.append(
            "- Todennäköinen juurisyy: "
            + (juuri.get("nimi") or "")
            + (": " + juuri.get("todennakoinen_syy") if juuri.get("todennakoinen_syy") else "")
        )
    rivit.append("Tämä ei ole oikeudellista neuvontaa.")
    teksti = "\n".join(r for r in rivit if r)
    return {"text": teksti}


def laheta_webhook(halytys, osoite=None, avaaja=None):
    """Lähettää Slack-yhteensopivan incoming webhook -viestin.

    Palauttaa tilan: ei_asetettu, lahetetty tai epaonnistui.
    Osoitetta ei palauteta eikä tulosteta.
    """
    osoite = osoite if osoite is not None else webhook_osoite()
    if not osoite:
        return "ei_asetettu"
    runko = json.dumps(_webhook_runko(halytys), ensure_ascii=False).encode("utf-8")
    pyynto = urllib.request.Request(
        osoite,
        data=runko,
        headers={"Content-Type": "application/json; charset=utf-8"},
        method="POST",
    )
    avaa = avaaja or urllib.request.urlopen
    try:
        with avaa(pyynto, timeout=15) as vastaus:
            koodi = getattr(vastaus, "status", None) or vastaus.getcode()
            if int(koodi) >= 300:
                print("Huom: hälytyswebhook vastasi virhekoodilla. Osoitetta ei tulosteta.", flush=True)
                return "epaonnistui"
    except (urllib.error.URLError, urllib.error.HTTPError, OSError, TimeoutError, ValueError):
        print("Huom: hälytyswebhookiin ei saatu yhteyttä. Osoitetta ei tulosteta.", flush=True)
        return "epaonnistui"
    return "lahetetty"


def tee_halytys_tiedosto(nykyinen, arvio, asetukset, webhook_tila, historia_polku, baseline_tiedosto):
    return {
        "versio": 1,
        "tila": arvio["tila"],
        "halytys": arvio["halytys"],
        "poistumiskoodi": arvio["poistumiskoodi"],
        "aikaleima": nykyinen.get("aikaleima") or _nyt_iso(),
        "kohde": nykyinen.get("kohde"),
        "toimiala": nykyinen.get("toimiala") or "",
        "paketti": nykyinen.get("paketti") or "",
        "kokonaispisteet": nykyinen.get("kokonaispisteet"),
        "lapaisi": nykyinen.get("lapaisi"),
        "yhteensa": nykyinen.get("yhteensa"),
        "kriittisia": nykyinen.get("kriittisia"),
        "vasteajat": nykyinen.get("vasteajat"),
        "vasteaikojen_muutos": (arvio.get("baseline_vertailu") or {}).get("vasteajat"),
        "kynnykset": arvio["kynnykset"],
        "perustelu": arvio["perustelu"],
        "syyt": arvio["syyt"],
        "juurisyyt": [
            {
                "id": g.get("id"),
                "nimi": g.get("nimi"),
                "prioriteetti": g.get("prioriteetti"),
                "todennakoinen_syy": g.get("todennakoinen_syy"),
                "korjaus": g.get("korjaus"),
                "lkm": g.get("lkm"),
            }
            for g in (arvio.get("juurisyyt") or [])
        ],
        "baseline_vertailu": arvio.get("baseline_vertailu"),
        "edellinen_vertailu": arvio.get("edellinen_vertailu"),
        "historia_tiedosto": os.path.basename(historia_polku) if historia_polku else "",
        "baseline_tiedosto": os.path.basename(baseline_tiedosto) if baseline_tiedosto else "",
        "webhook": webhook_tila,
        "huomio": (
            "Webhook-osoitetta ei tallenneta tähän tiedostoon. "
            "Sähköpostia ei lähetetä automaattisesti. "
            + VASTUUVAPAUS
        ),
    }


def tulosta_yhteenveto(halytys):
    print("", flush=True)
    print("=== Valvonta ===", flush=True)
    print(f"Tila: {'HÄLYTYS' if halytys.get('halytys') else 'OK'}", flush=True)
    print(f"Kohde: {halytys.get('kohde')}", flush=True)
    print(
        f"Kokonaispisteet: {halytys.get('kokonaispisteet')}/100 "
        f"({halytys.get('lapaisi')}/{halytys.get('yhteensa')})",
        flush=True,
    )
    print(
        f"Kynnykset: kokonaispisteet {halytys['kynnykset']['pisteet']}, "
        f"ulottuvuus {halytys['kynnykset']['ulottuvuus']}",
        flush=True,
    )
    bv = halytys.get("baseline_vertailu")
    if bv:
        print(
            f"Baseline: {bv['pisteet_ennen']} → {bv['pisteet_nyt']} "
            f"(muutos {bv['pisteet_nyt'] - bv['pisteet_ennen']:+d})",
            flush=True,
        )
    else:
        print("Baseline: tämä ajo tallennettiin lähtötasoksi.", flush=True)
    ev = halytys.get("edellinen_vertailu")
    if ev:
        print(
            f"Edellinen ajo: {ev['pisteet_ennen']} → {ev['pisteet_nyt']} "
            f"(muutos {ev['pisteet_nyt'] - ev['pisteet_ennen']:+d})",
            flush=True,
        )
    else:
        print("Edellinen ajo: ei aiempaa historiaa.", flush=True)
    vaste = halytys.get("vasteajat") or {}
    if isinstance(vaste, dict) and vaste.get("p95_ms") is not None:
        print(
            f"Vasteajat: keskiarvo {vaste.get('keskiarvo_ms')} ms · "
            f"p50 {vaste.get('p50_ms')} ms · p95 {vaste.get('p95_ms')} ms · "
            f"hitain {vaste.get('hitain_testi') or '–'} ({vaste.get('hitain_ms')} ms)",
            flush=True,
        )
        muutos = ((halytys.get("baseline_vertailu") or {}).get("vasteajat") or {})
        if muutos:
            print(
                f"Vasteaikojen muutos baselineen: p95 {muutos.get('p95_ennen_ms')} → "
                f"{muutos.get('p95_nyt_ms')} ms"
                + (" · regressio" if muutos.get("regressio") else ""),
                flush=True,
            )
    if halytys.get("syyt"):
        print("Hälytyksen syyt:", flush=True)
        for syy in halytys["syyt"]:
            print("  - " + syy.get("teksti", ""), flush=True)
    else:
        print(halytys.get("perustelu") or "", flush=True)
    if halytys.get("juurisyyt"):
        print("Todennäköiset juurisyyt:", flush=True)
        for juuri in halytys["juurisyyt"]:
            print(
                "  - "
                + (juuri.get("nimi") or "juurisyy")
                + (": " + juuri.get("todennakoinen_syy") if juuri.get("todennakoinen_syy") else ""),
                flush=True,
            )
    webhook = halytys.get("webhook")
    if webhook == "lahetetty":
        print("Webhook: hälytys lähetetty.", flush=True)
    elif webhook == "epaonnistui":
        print("Webhook: lähetys epäonnistui. Osoitetta ei tulosteta.", flush=True)
    elif webhook == "ei_asetettu":
        print(f"Webhook: ei käytössä (aseta {WEBHOOK_MUUTTUJA} tarvittaessa).", flush=True)
    print(f"Poistumiskoodi: {halytys.get('poistumiskoodi')}", flush=True)
    print(VASTUUVAPAUS, flush=True)


def _svg_trendi(historia):
    leveys, korkeus = 760, 260
    vasen, oikea, yla, ala = 48, 16, 16, 36
    if not historia:
        return "<p>Historiassa ei ole vielä ajoja.</p>"
    pisteet = [int(r.get("kokonaispisteet") or 0) for r in historia]
    n = len(pisteet)
    plot_w = leveys - vasen - oikea
    plot_h = korkeus - yla - ala

    def x_at(i):
        if n == 1:
            return vasen + plot_w / 2
        return vasen + (plot_w * i / (n - 1))

    def y_at(p):
        p = max(0, min(100, p))
        return yla + plot_h * (1 - p / 100)

    viivat = []
    for taso in (0, 25, 50, 75, 100):
        y = y_at(taso)
        viivat.append(
            f'<line x1="{vasen}" y1="{y:.1f}" x2="{leveys - oikea}" y2="{y:.1f}" '
            f'stroke="#e4e7ec" stroke-width="1"/>'
        )
        viivat.append(
            f'<text x="{vasen - 8}" y="{y + 4:.1f}" text-anchor="end" '
            f'font-size="11" fill="#667085">{taso}</text>'
        )
    koord = " ".join(f"{x_at(i):.1f},{y_at(p):.1f}" for i, p in enumerate(pisteet))
    pallot = []
    for i, (r, p) in enumerate(zip(historia, pisteet)):
        vari = "#b42318" if r.get("halytys") else "#175cd3"
        otsikko = f"{muotoile_aika(r.get('aikaleima'))}: {p}/100"
        pallot.append(
            f'<circle cx="{x_at(i):.1f}" cy="{y_at(p):.1f}" r="4.5" fill="{vari}">'
            f"<title>{_e(otsikko)}</title></circle>"
        )
    eka = muotoile_aika(historia[0].get("aikaleima"))
    vika = muotoile_aika(historia[-1].get("aikaleima"))
    return (
        f'<svg viewBox="0 0 {leveys} {korkeus}" width="100%" role="img" '
        f'aria-label="Kokonaispisteiden kehitys" '
        f'style="max-width:{leveys}px;background:#fff;border:1px solid #e4e7ec;border-radius:10px">'
        + "".join(viivat)
        + f'<polyline fill="none" stroke="#175cd3" stroke-width="2.5" points="{koord}"/>'
        + "".join(pallot)
        + f'<text x="{vasen}" y="{korkeus - 12}" font-size="11" fill="#667085">{_e(eka)}</text>'
        + f'<text x="{leveys - oikea}" y="{korkeus - 12}" text-anchor="end" font-size="11" fill="#667085">{_e(vika)}</text>'
        + "</svg>"
    )


def kirjoita_trendiraportti(kansio, ulos_html, baseline=None):
    """Kirjoittaa itsenäisen HTML-trendiraportin ilman ulkoisia riippuvuuksia."""
    historia = listaa_historia(kansio)
    viimeisin_halytys = None
    halytys_polku = os.path.join(kansio, HALYTYS_NIMI)
    if os.path.exists(halytys_polku):
        try:
            viimeisin_halytys = _lue_json(halytys_polku)
        except (OSError, ValueError, json.JSONDecodeError):
            viimeisin_halytys = None
    if viimeisin_halytys and historia:
        historia[-1] = dict(historia[-1])
        historia[-1]["halytys"] = bool(viimeisin_halytys.get("halytys"))

    rivit = []
    for r in historia:
        tila = "hälytys" if r.get("halytys") else "ok"
        vaste = r.get("vasteajat") if isinstance(r.get("vasteajat"), dict) else {}
        p95 = vaste.get("p95_ms")
        rivit.append(
            "<tr><td>{}</td><td>{}</td><td>{}/100</td><td>{}/{}</td><td>{}</td><td>{}</td><td>{}</td></tr>".format(
                _e(muotoile_aika(r.get("aikaleima"))),
                _e(r.get("kohde") or ""),
                int(r.get("kokonaispisteet") or 0),
                int(r.get("lapaisi") or 0),
                int(r.get("yhteensa") or 0),
                int(r.get("kriittisia") or 0),
                _e("–" if p95 is None else f"{int(p95)} ms"),
                _e(tila),
            )
        )
    if not rivit:
        rivit.append('<tr><td colspan="7">Historiassa ei ole vielä ajoja.</td></tr>')

    baseline_teksti = "ei asetettu"
    if baseline:
        baseline_teksti = (
            f"{int(baseline.get('kokonaispisteet') or 0)}/100 · "
            f"{muotoile_aika(baseline.get('aikaleima'))}"
        )
    elif os.path.exists(os.path.join(kansio, BASELINE_NIMI)):
        try:
            b = _lue_json(os.path.join(kansio, BASELINE_NIMI))
            baseline_teksti = (
                f"{int(b.get('kokonaispisteet') or 0)}/100 · "
                f"{muotoile_aika(b.get('aikaleima'))}"
            )
        except (OSError, ValueError, json.JSONDecodeError):
            pass

    halytys_html = ""
    if viimeisin_halytys:
        syyt = "".join(
            f"<li>{_e(s.get('teksti'))}</li>" for s in (viimeisin_halytys.get("syyt") or [])
        )
        juuret = "".join(
            f"<li>{_e(j.get('nimi'))}: {_e(j.get('todennakoinen_syy'))}</li>"
            for j in (viimeisin_halytys.get("juurisyyt") or [])
        )
        if juuret:
            syyt += juuret
        luokka = "punainen" if viimeisin_halytys.get("halytys") else "vihrea"
        tila = "HÄLYTYS" if viimeisin_halytys.get("halytys") else "OK"
        halytys_html = (
            f"<section class='tuomio {luokka}'><div><span class='badge'>{tila}</span></div>"
            f"<p>{_e(viimeisin_halytys.get('perustelu'))}</p><ul>{syyt}</ul></section>"
        )

    nyt = datetime.now().strftime("%d.%m.%Y klo %H:%M")
    doc = f"""<!DOCTYPE html>
<html lang="fi"><head><meta charset="utf-8">
<title>Bottitesti-valvonnan trendiraportti</title>
<style>
body{{font-family:Segoe UI,system-ui,sans-serif;max-width:980px;margin:2em auto;padding:0 1.2em;color:#101828;line-height:1.5}}
h1{{margin:.2em 0}} .muted{{color:#667085}}
.tuomio{{border:1px solid #e4e7ec;border-left:6px solid #98a2b3;border-radius:10px;padding:.9em 1.1em;margin:1.2em 0}}
.vihrea{{border-left-color:#12b76a;background:#f0fdf4}} .punainen{{border-left-color:#f04438;background:#fef3f2}}
.badge{{display:inline-block;border-radius:999px;padding:3px 14px;font-weight:700;color:#fff;background:#667085}}
.vihrea .badge{{background:#027a48}} .punainen .badge{{background:#b42318}}
table{{border-collapse:collapse;width:100%;margin:.6em 0 1.2em}}
td,th{{border-bottom:1px solid #e4e7ec;padding:7px 9px;text-align:left;vertical-align:top}}
th{{background:#f2f4f7}}
footer{{margin-top:2em;padding-top:1em;border-top:1px solid #e4e7ec;color:#667085;font-size:.9em}}
@media print{{@page{{size:A4;margin:14mm}} body{{max-width:none;padding:0}}}}
</style></head><body>
<p class="muted">Bottitesti · jatkuva tuotantovalvonta</p>
<h1>Valvonnan trendiraportti</h1>
<p class="muted">{_e(nyt)} · historia {_e(kansio)}</p>
<p>Baseline: <b>{_e(baseline_teksti)}</b>. Ajoja historiassa: {len(historia)}.</p>
{halytys_html}
<h2>Kokonaispisteiden kehitys</h2>
{_svg_trendi(historia)}
<p class="muted">Sininen piste on ok-ajo. Punainen piste on hälytysajo. Kuvaaja on upotettu SVG, eikä sivu lataa ulkoisia kirjastoja.</p>
<h2>Ajohistoria</h2>
<table>
<tr><th>Aika</th><th>Kohde</th><th>Pisteet</th><th>Läpäisi</th><th>Kriittisiä</th><th>p95</th><th>Tila</th></tr>
{''.join(rivit)}
</table>
<footer>{_e(VASTUUVAPAUS)} Testaa vain bottia, johon sinulla on lupa.</footer>
</body></html>
"""
    os.makedirs(os.path.dirname(os.path.abspath(ulos_html)) or ".", exist_ok=True)
    with open(ulos_html, "w", encoding="utf-8") as f:
        f.write(doc)
    return ulos_html


def kasittele_ajo(yhteenveto_polku, asetukset, tuloskansio=None, toimiala=None, paketti=None,
                  webhook_avaaja=None):
    """Tallentaa historian, vertaa baselineen ja edelliseen ajoon, kirjoittaa hälytyksen."""
    yhteenveto, _ = lue_yhteenveto(yhteenveto_polku)
    historia_kansio = asetukset["historia"]
    os.makedirs(historia_kansio, exist_ok=True)

    nykyinen = tee_historia_merkinta(
        yhteenveto, asetukset, tuloskansio=tuloskansio, toimiala=toimiala, paketti=paketti
    )
    edellinen = edellinen_ajo(historia_kansio)
    baseline, baseline_tiedosto = lue_baseline(asetukset)

    arvio = arvioi_halytys(nykyinen, baseline, edellinen, asetukset)
    nykyinen["halytys"] = arvio["halytys"]
    nykyinen["tila"] = arvio["tila"]
    if arvio["halytys"]:
        try:
            from syyanalyysi import juurisyyt_yhteenvedosta
            arvio["juurisyyt"] = juurisyyt_yhteenvedosta(yhteenveto)
        except (ImportError, OSError, ValueError):
            arvio["juurisyyt"] = []
    else:
        arvio["juurisyyt"] = []

    historia_polku = tallenna_historia(nykyinen, historia_kansio)

    if asetukset.get("aseta_baseline") or baseline is None:
        baseline_tiedosto = tallenna_baseline(nykyinen, asetukset)
        if baseline is None:
            arvio["baseline_asetettu"] = True

    webhook_tila = "ei_asetettu"
    if arvio["halytys"]:
        webhook_tila = laheta_webhook(
            {
                "halytys": True,
                "kohde": nykyinen.get("kohde"),
                "kokonaispisteet": nykyinen.get("kokonaispisteet"),
                "perustelu": arvio["perustelu"],
                "syyt": arvio["syyt"],
                "juurisyyt": arvio.get("juurisyyt") or [],
            },
            avaaja=webhook_avaaja,
        )

    halytys = tee_halytys_tiedosto(
        nykyinen, arvio, asetukset, webhook_tila, historia_polku, baseline_tiedosto
    )
    kirjoita_json(os.path.join(historia_kansio, HALYTYS_NIMI), halytys)
    if tuloskansio:
        kirjoita_json(os.path.join(tuloskansio, HALYTYS_NIMI), halytys)

    raportti_polku = None
    if asetukset.get("raportti"):
        raportti_polku = kirjoita_trendiraportti(
            historia_kansio,
            os.path.join(historia_kansio, RAPORTTI_NIMI),
        )
        if tuloskansio:
            kirjoita_trendiraportti(
                historia_kansio,
                os.path.join(tuloskansio, RAPORTTI_NIMI),
            )

    tulosta_yhteenveto(halytys)
    print(f"Historia: {historia_polku}", flush=True)
    print(f"Hälytystiedosto: {os.path.join(historia_kansio, HALYTYS_NIMI)}", flush=True)
    if raportti_polku:
        print(f"Trendiraportti: {raportti_polku}", flush=True)
    return halytys


def kirjoita_raportti_historiasta(asetukset):
    kansio = asetukset["historia"]
    if not os.path.isdir(kansio):
        raise FileNotFoundError(
            f"Valvontahistoriaa ei löydy kansiosta {kansio}. Aja ensin --valvonta."
        )
    baseline, _ = lue_baseline(asetukset)
    polku = kirjoita_trendiraportti(kansio, os.path.join(kansio, RAPORTTI_NIMI), baseline=baseline)
    print(f"Trendiraportti: {polku}", flush=True)
    return polku
