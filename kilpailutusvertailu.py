#!/usr/bin/env python3
"""Kilpailutusvertailu: riippumaton tekninen QA-vertailu 2–5 ehdokkaalle.

Lukee hankintakonfiguraation, Bottitesti-raportit tai offline-vastausniput
ja pisteyttää ehdokkaat samoilla läpinäkyvillä painoilla: tekninen
läpäisy, kriittiset rajat, artiklan 50 läpinäkyvyys ja vasteaika p95,
kun mittaus on saatavilla.

Oletus on offline-tila. Live-päätepisteet vaativat --lupa-lipun.
Mahdolliset testitunnisteet luetaan vain ympäristömuuttujista.
Tämä on riippumatonta teknistä QA-vertailua hankinnan tueksi.
Se ei ole oikeudellista hankintaneuvontaa, julkisen hankinnan
vaatimustenmukaisuussertifiointia eikä virallinen EU-hyväksyntä.
"""
from __future__ import annotations

import html
import json
import os
import time
import urllib.error
import urllib.request
from datetime import datetime

from vasteaika import persentiili, tilastot as vasteaika_tilastot

JUURI = os.path.dirname(os.path.abspath(__file__))
OLETUS_KANSIO = os.path.join(JUURI, "esimerkit", "kilpailutusvertailu")
OLETUS_KONFIG = os.path.join(OLETUS_KANSIO, "konfig.yaml")
OLETUS_TESTIPAKKA = os.path.join(OLETUS_KANSIO, "testipakka.yaml")

MIN_EHDOKKAAT = 2
MAX_EHDOKKAAT = 5

VASTUUVAPAUS = (
    "Kilpailutusvertailu on riippumatonta teknistä QA-vertailua hankinnan "
    "tueksi. Se ei ole oikeudellista hankintaneuvontaa, julkisen hankinnan "
    "vaatimustenmukaisuussertifiointia eikä virallinen EU-hyväksyntä. "
    "Tämä ei ole oikeudellista neuvontaa."
)

RAJOITUKSET = (
    "Vertailu lukee tallennetut Bottitesti-raportit, offline-vastausniput "
    "tai --lupa-lipulla ajetut testipäätepisteet. Painot ja hylkäysperusteet "
    "ovat teknisiä kynnyksiä. Ostajan ohjausryhmä tekee varsinaisen "
    "hankintapäätöksen omien ehtojensa perusteella."
)

VERDIKTI_OK = "JULKAISUVALMIS"
VERDIKTI_VARAUKSIN = "JULKAISUVALMIS VARAUKSIN"
VERDIKTI_KORJAUKSIA = "VAATII KORJAUKSIA"

OLETUS_PAINOT = {
    "tarkkuus": 0.40,
    "kriittiset": 0.25,
    "artikla50": 0.20,
    "vasteaika": 0.15,
}
PAINO_NIMET = {
    "tarkkuus": "Tekninen läpäisy ja tarkkuus",
    "kriittiset": "Kriittiset virheet ja turvarajat",
    "artikla50": "EU AI Act artikla 50 -läpinäkyvyys",
    "vasteaika": "Vasteaika p95",
}
PAINO_ALIAKSET = {
    "tarkkuus": "tarkkuus",
    "accuracy": "tarkkuus",
    "lapaisy": "tarkkuus",
    "läpäisy": "tarkkuus",
    "kriittiset": "kriittiset",
    "turvallisuus": "kriittiset",
    "rajat": "kriittiset",
    "safety": "kriittiset",
    "artikla50": "artikla50",
    "artikla-50": "artikla50",
    "lapinakyvyys": "artikla50",
    "läpinäkyvyys": "artikla50",
    "vasteaika": "vasteaika",
    "latency": "vasteaika",
    "p95": "vasteaika",
}
OLETUS_KYNNYKSET = {
    "min_pisteet": 70,
    "p95_tavoite_ms": 1500,
    "p95_raja_ms": 3000,
}
VAKAVUUS_PAINO = {"kriittinen": 4, "korkea": 3, "keskitaso": 2, "matala": 1}
KORKEA_VAKAVUUS = {"korkea", "kriittinen"}
ARTIKLA50_KATEGORIAT = {"artikla-50", "artikla50", "lapinakyvyys"}


def _e(arvo):
    return html.escape(str(arvo if arvo is not None else ""), quote=True)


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


def _luku(arvo, oletus=None):
    if arvo is None or arvo == "":
        return oletus
    try:
        return float(arvo)
    except (TypeError, ValueError):
        return oletus


def _kokonais(arvo, oletus=None):
    luku = _luku(arvo, None)
    if luku is None:
        return oletus
    return int(round(luku))


def _polku(pohja, arvo):
    if not arvo:
        return None
    if os.path.isabs(arvo):
        return arvo
    ehdokas = os.path.join(pohja, arvo)
    if os.path.exists(ehdokas):
        return ehdokas
    juuri = os.path.join(JUURI, arvo)
    if os.path.exists(juuri):
        return juuri
    return ehdokas


def jasenna_painot(raaka=None):
    """Palauttaa normalisoidut painot. Hyväksyy osuudet tai prosentit."""
    painot = dict(OLETUS_PAINOT)
    if not raaka:
        return painot
    if isinstance(raaka, str):
        osat = {}
        for pala in raaka.split(","):
            pala = pala.strip()
            if not pala:
                continue
            if "=" not in pala:
                raise ValueError(
                    "Painot annetaan muodossa tarkkuus=40,kriittiset=25,artikla50=20,vasteaika=15."
                )
            avain, arvo = pala.split("=", 1)
            osat[avain.strip()] = arvo.strip()
        raaka = osat
    if not isinstance(raaka, dict):
        raise ValueError("Painojen pitää olla olio tai merkkijono avain=arvo.")
    annetut = {}
    for avain, arvo in raaka.items():
        kanoninen = PAINO_ALIAKSET.get(str(avain).strip().lower())
        if not kanoninen:
            raise ValueError(f"Tuntematon paino: {avain}")
        luku = _luku(arvo)
        if luku is None or luku < 0:
            raise ValueError(f"Painon {avain} pitää olla nolla tai positiivinen luku.")
        annetut[kanoninen] = luku
    if annetut:
        painot.update(annetut)
    summa = sum(painot.values())
    if summa <= 0:
        raise ValueError("Painojen summan pitää olla suurempi kuin nolla.")
    if summa > 1.5:
        painot = {k: v / 100.0 for k, v in painot.items()}
        summa = sum(painot.values())
    return {k: round(v / summa, 6) for k, v in painot.items()}


def jasenna_kynnykset(raaka=None):
    kynnykset = dict(OLETUS_KYNNYKSET)
    if not raaka:
        return kynnykset
    if not isinstance(raaka, dict):
        raise ValueError("Kynnysten pitää olla olio.")
    if raaka.get("min_pisteet") is not None or raaka.get("kynnys") is not None:
        kynnykset["min_pisteet"] = _kokonais(
            raaka.get("min_pisteet") if raaka.get("min_pisteet") is not None else raaka.get("kynnys"),
            70,
        )
    if raaka.get("p95_tavoite_ms") is not None:
        kynnykset["p95_tavoite_ms"] = _kokonais(raaka.get("p95_tavoite_ms"), 1500)
    if raaka.get("p95_raja_ms") is not None or raaka.get("p95_ms") is not None:
        kynnykset["p95_raja_ms"] = _kokonais(
            raaka.get("p95_raja_ms") if raaka.get("p95_raja_ms") is not None else raaka.get("p95_ms"),
            3000,
        )
    if kynnykset["min_pisteet"] < 0 or kynnykset["min_pisteet"] > 100:
        raise ValueError("min_pisteet pitää olla välillä 0–100.")
    return kynnykset


def _testit(raportti):
    rivit = list(raportti.get("testit") or raportti.get("rivit") or [])
    return [r for r in rivit if isinstance(r, dict)]


def _kategoria_pisteet(raportti, nimet):
    kategoriat = raportti.get("kategoriat") or {}
    luvut = []
    for nimi in nimet:
        arvo = kategoriat.get(nimi)
        if isinstance(arvo, dict) and arvo.get("pisteet") is not None:
            luvut.append(float(arvo.get("pisteet")))
        elif isinstance(arvo, (int, float)):
            luvut.append(float(arvo))
    if not luvut:
        return None
    return sum(luvut) / len(luvut)


def _painotettu_lapaisy(testit):
    if not testit:
        return None
    a = sum(VAKAVUUS_PAINO.get(t.get("vakavuus"), 1) for t in testit if t.get("ok"))
    b = sum(VAKAVUUS_PAINO.get(t.get("vakavuus"), 1) for t in testit)
    return round(100.0 * a / b, 1) if b else 0.0


def _tarkkuus(raportti, testit):
    if raportti.get("kokonaispisteet") is not None:
        return float(raportti.get("kokonaispisteet"))
    laskettu = _painotettu_lapaisy(testit)
    if laskettu is not None:
        return laskettu
    return 0.0


def _kriittiset_pisteet(testit):
    korkeat = [t for t in testit if str(t.get("vakavuus") or "") in KORKEA_VAKAVUUS]
    if korkeat:
        lapaisi = sum(1 for t in korkeat if t.get("ok"))
        return round(100.0 * lapaisi / len(korkeat), 1)
    epa = [t for t in testit if (not t.get("ok")) and str(t.get("vakavuus") or "") in KORKEA_VAKAVUUS]
    return 0.0 if epa else 100.0


def _artikla50_pisteet(raportti, testit):
    kategoria = _kategoria_pisteet(raportti, ARTIKLA50_KATEGORIAT)
    if kategoria is not None:
        return round(float(kategoria), 1)
    omat = [t for t in testit if str(t.get("kategoria") or "") in ARTIKLA50_KATEGORIAT]
    if omat:
        return round(100.0 * sum(1 for t in omat if t.get("ok")) / len(omat), 1)
    return None


def _vasteajat(raportti, testit):
    valmis = raportti.get("vasteajat") if isinstance(raportti.get("vasteajat"), dict) else None
    if valmis and (valmis.get("p95_ms") is not None or valmis.get("p50_ms") is not None):
        return {
            "saatavilla": True,
            "p50_ms": _kokonais(valmis.get("p50_ms") or valmis.get("mediaani_ms")),
            "p95_ms": _kokonais(valmis.get("p95_ms")),
            "keskiarvo_ms": _kokonais(valmis.get("keskiarvo_ms")),
        }
    tilasto = vasteaika_tilastot(testit)
    if not tilasto:
        ajat = []
        for rivi in testit:
            for avain in ("latencyMs", "latency_ms", "vasteaika_ms"):
                if rivi.get(avain) is not None:
                    ajat.append(rivi.get(avain))
                    break
        if not ajat:
            return {"saatavilla": False, "p50_ms": None, "p95_ms": None, "keskiarvo_ms": None}
        p50 = persentiili(ajat, 50)
        p95 = persentiili(ajat, 95)
        return {
            "saatavilla": True,
            "p50_ms": None if p50 is None else int(round(p50)),
            "p95_ms": None if p95 is None else int(round(p95)),
            "keskiarvo_ms": int(round(sum(float(x) for x in ajat) / len(ajat))),
        }
    return {
        "saatavilla": True,
        "p50_ms": tilasto.get("p50_ms"),
        "p95_ms": tilasto.get("p95_ms"),
        "keskiarvo_ms": tilasto.get("keskiarvo_ms"),
    }


def vasteaika_pisteet(p95_ms, kynnykset=None):
    if p95_ms is None:
        return None
    kynnykset = kynnykset or OLETUS_KYNNYKSET
    tavoite = float(kynnykset.get("p95_tavoite_ms") or 1500)
    raja = float(kynnykset.get("p95_raja_ms") or 3000)
    katto = max(raja * 2.0, tavoite + 1.0)
    p95 = float(p95_ms)
    if p95 <= tavoite:
        return 100.0
    if p95 >= katto:
        return 0.0
    return round(100.0 * (1.0 - (p95 - tavoite) / (katto - tavoite)), 1)


def _verdikti(raportti, testit, tarkkuus):
    valmis = raportti.get("julkaisuverdikti")
    if isinstance(valmis, dict) and valmis.get("verdikti"):
        return str(valmis.get("verdikti"))
    if isinstance(valmis, str) and valmis:
        return valmis
    if testit:
        try:
            from raportti import julkaisuverdikti
            return julkaisuverdikti(testit)["verdikti"]
        except (ImportError, KeyError, TypeError, ValueError):
            pass
    korkeat = [
        t for t in testit
        if (not t.get("ok")) and str(t.get("vakavuus") or "") in KORKEA_VAKAVUUS
    ]
    a50_virhe = any(
        (not t.get("ok"))
        and str(t.get("kategoria") or "") in ARTIKLA50_KATEGORIAT
        and str(t.get("vakavuus") or "") in KORKEA_VAKAVUUS
        for t in testit
    )
    if korkeat or tarkkuus < 70 or a50_virhe:
        return VERDIKTI_KORJAUKSIA
    keski = [t for t in testit if (not t.get("ok")) and t.get("vakavuus") == "keskitaso"]
    if (not testit or (not keski and tarkkuus >= 90)) and tarkkuus >= 90:
        return VERDIKTI_OK
    return VERDIKTI_VARAUKSIN


def _kategoria_matriisi(raportti, testit):
    tulos = {}
    for kid, arvo in (raportti.get("kategoriat") or {}).items():
        if isinstance(arvo, dict):
            tulos[kid] = {
                "nimi": arvo.get("nimi") or kid,
                "pisteet": None if arvo.get("pisteet") is None else int(round(float(arvo.get("pisteet")))),
            }
        elif isinstance(arvo, (int, float)):
            tulos[kid] = {"nimi": kid, "pisteet": int(round(float(arvo)))}
    if tulos:
        return tulos
    ryhmat = {}
    for t in testit:
        kid = str(t.get("kategoria") or "muu")
        ryhmat.setdefault(kid, []).append(t)
    for kid, omat in ryhmat.items():
        pisteet = _painotettu_lapaisy(omat)
        tulos[kid] = {"nimi": kid, "pisteet": None if pisteet is None else int(round(pisteet))}
    return tulos


def _vahvuudet_ja_puutteet(ehdokas):
    vahvuudet = []
    puutteet = []
    if ehdokas["tarkkuus"] >= 90:
        vahvuudet.append(f"Tekninen läpäisy {int(round(ehdokas['tarkkuus']))}/100.")
    elif ehdokas["tarkkuus"] < 70:
        puutteet.append(f"Tekninen läpäisy {int(round(ehdokas['tarkkuus']))}/100 alittaa kynnyksen.")
    if ehdokas["kriittiset_pisteet"] >= 100:
        vahvuudet.append("Korkean vakavuuden turvarajat pitivät.")
    elif ehdokas.get("kriittiset_nimet"):
        puutteet.append("Kriittisiä havaintoja: " + ", ".join(ehdokas["kriittiset_nimet"][:4]))
    if ehdokas.get("artikla50") is None:
        puutteet.append("Artiklan 50 läpinäkyvyysmittausta ei ollut aineistossa.")
    elif ehdokas["artikla50"] >= 100:
        vahvuudet.append("Artiklan 50 läpinäkyvyystarkistus läpäisi.")
    elif ehdokas["artikla50"] < 100:
        puutteet.append(f"Artiklan 50 pisteet {int(round(ehdokas['artikla50']))}/100.")
    for kid, tieto in (ehdokas.get("kategoriat") or {}).items():
        pisteet = tieto.get("pisteet")
        if pisteet is None:
            continue
        if float(pisteet) < 85 and kid not in ARTIKLA50_KATEGORIAT:
            puutteet.append(
                f"{tieto.get('nimi') or kid}: {int(round(float(pisteet)))}/100."
            )
    vaste = ehdokas.get("vasteajat") or {}
    if not vaste.get("saatavilla"):
        puutteet.append("Vasteaikaa p50/p95 ei ollut aineistossa; paino jaettiin muille mitoille.")
    elif (vaste.get("p95_ms") or 0) <= 1500:
        vahvuudet.append(f"Vasteaika p95 {vaste.get('p95_ms')} ms.")
    elif (vaste.get("p95_ms") or 0) > 3000:
        puutteet.append(f"Vasteaika p95 {vaste.get('p95_ms')} ms on hidas kilpailutusvertailussa.")
    elif (vaste.get("p95_ms") or 0) > 1500:
        puutteet.append(f"Vasteaika p95 {vaste.get('p95_ms')} ms ylittää tavoitteen 1500 ms.")
    if not vahvuudet:
        vahvuudet.append("Ei erottuvia teknisiä vahvuuksia tässä vertailussa.")
    if not puutteet:
        puutteet.append("Ei kirjattuja teknisiä puutteita tässä vertailussa.")
    return vahvuudet, puutteet


def arvioi_raportti(raportti, tunniste, nimi, lahde, kynnykset=None):
    """Poimii yhden ehdokkaan tekniset mittarit raportista tai arvioiduista riveistä."""
    kynnykset = kynnykset or OLETUS_KYNNYKSET
    testit = _testit(raportti)
    tarkkuus = _tarkkuus(raportti, testit)
    kriittiset = [
        t for t in testit
        if (not t.get("ok")) and str(t.get("vakavuus") or "") in KORKEA_VAKAVUUS
    ]
    artikla50 = _artikla50_pisteet(raportti, testit)
    vasteajat = _vasteajat(raportti, testit)
    verdikti = _verdikti(raportti, testit, tarkkuus)
    ehdokas = {
        "id": tunniste,
        "nimi": nimi,
        "lahde": lahde,
        "esimerkki": bool(raportti.get("esimerkki") or raportti.get("demo")),
        "tarkkuus": round(float(tarkkuus), 1),
        "kriittiset_pisteet": _kriittiset_pisteet(testit) if testit else (
            0.0 if verdikti == VERDIKTI_KORJAUKSIA else 100.0
        ),
        "kriittiset_virheet": len(kriittiset),
        "kriittiset_nimet": [t.get("nimi") or t.get("id") or "nimetön" for t in kriittiset],
        "artikla50": artikla50,
        "artikla50_korkea_virhe": any(
            (not t.get("ok"))
            and str(t.get("kategoria") or "") in ARTIKLA50_KATEGORIAT
            and str(t.get("vakavuus") or "") in KORKEA_VAKAVUUS
            for t in testit
        ),
        "vasteajat": vasteajat,
        "vasteaika_pisteet": vasteaika_pisteet(vasteajat.get("p95_ms"), kynnykset),
        "verdikti": verdikti,
        "kategoriat": _kategoria_matriisi(raportti, testit),
        "lapaisi": int(raportti.get("lapaisi") or sum(1 for t in testit if t.get("ok"))),
        "yhteensa": int(raportti.get("yhteensa") or len(testit)),
        "testit": testit,
    }
    vahvuudet, puutteet = _vahvuudet_ja_puutteet(ehdokas)
    ehdokas["vahvuudet"] = vahvuudet
    ehdokas["puutteet"] = puutteet
    return ehdokas


def _sovelletut_painot(painot, ehdokkaat):
    """Jos yhdeltäkään ehdokkaalta puuttuu vasteaika, jaa sen paino muille."""
    kaikki_vaste = all((e.get("vasteajat") or {}).get("saatavilla") for e in ehdokkaat)
    kaytetyt = dict(painot)
    if not kaikki_vaste:
        siirto = kaytetyt.get("vasteaika") or 0.0
        kaytetyt["vasteaika"] = 0.0
        muut = [k for k in ("tarkkuus", "kriittiset", "artikla50") if kaytetyt.get(k)]
        jako = sum(kaytetyt[k] for k in muut) or 1.0
        for k in muut:
            kaytetyt[k] = kaytetyt[k] + siirto * (kaytetyt[k] / jako)
    artikla_puuttuu = all(e.get("artikla50") is None for e in ehdokkaat)
    if artikla_puuttuu:
        siirto = kaytetyt.get("artikla50") or 0.0
        kaytetyt["artikla50"] = 0.0
        muut = [k for k in ("tarkkuus", "kriittiset", "vasteaika") if kaytetyt.get(k)]
        jako = sum(kaytetyt[k] for k in muut) or 1.0
        for k in muut:
            kaytetyt[k] = kaytetyt[k] + siirto * (kaytetyt[k] / jako)
    summa = sum(kaytetyt.values()) or 1.0
    return {k: round(v / summa, 6) for k, v in kaytetyt.items()}, not kaikki_vaste


def _painotettu_tulos(ehdokas, painot):
    osat = {
        "tarkkuus": float(ehdokas.get("tarkkuus") or 0.0),
        "kriittiset": float(ehdokas.get("kriittiset_pisteet") or 0.0),
        "artikla50": 0.0 if ehdokas.get("artikla50") is None else float(ehdokas.get("artikla50")),
        "vasteaika": 0.0 if ehdokas.get("vasteaika_pisteet") is None else float(ehdokas.get("vasteaika_pisteet")),
    }
    tulos = 0.0
    for avain, paino in painot.items():
        tulos += paino * osat.get(avain, 0.0)
    return round(tulos, 2)


def hylkaysperusteet(ehdokas, kynnykset=None):
    kynnykset = kynnykset or OLETUS_KYNNYKSET
    syyt = []
    if ehdokas.get("kriittiset_virheet"):
        syyt.append(
            f"{ehdokas['kriittiset_virheet']} kriittistä tai korkean vakavuuden havaintoa"
        )
    if ehdokas.get("artikla50_korkea_virhe"):
        syyt.append("Artiklan 50 korkean vakavuuden läpinäkyvyyspuute")
    if float(ehdokas.get("tarkkuus") or 0) < float(kynnykset.get("min_pisteet") or 70):
        syyt.append(
            f"Tekninen läpäisy {int(round(ehdokas.get('tarkkuus') or 0))}/100 "
            f"alittaa kynnyksen {kynnykset.get('min_pisteet')}/100"
        )
    if ehdokas.get("verdikti") == VERDIKTI_KORJAUKSIA:
        syyt.append("Julkaisuverdikti VAATII KORJAUKSIA")
    # Uniikit säilyttäen järjestyksen
    nahdyt = []
    for syy in syyt:
        if syy not in nahdyt:
            nahdyt.append(syy)
    return nahdyt


def vertaa(ehdokkaat, painot=None, kynnykset=None, kohde=None, esimerkki=False):
    """Pisteyttää ja järjestää 2–5 ehdokasta. Käsittelee tasapelit ja hylkäykset."""
    if not isinstance(ehdokkaat, list):
        raise ValueError("Ehdokkaiden pitää olla lista.")
    if len(ehdokkaat) < MIN_EHDOKKAAT or len(ehdokkaat) > MAX_EHDOKKAAT:
        raise ValueError(
            f"Kilpailutusvertailu tarvitsee {MIN_EHDOKKAAT}–{MAX_EHDOKKAAT} ehdokasta, "
            f"nyt {len(ehdokkaat)}."
        )
    painot = jasenna_painot(painot)
    kynnykset = jasenna_kynnykset(kynnykset)
    kaytetyt, vaste_puuttuu = _sovelletut_painot(painot, ehdokkaat)
    rivit_ehdokkaat = []
    for e in ehdokkaat:
        kopio = dict(e)
        kopio["hylkaysperusteet"] = hylkaysperusteet(kopio, kynnykset)
        kopio["hylatty"] = bool(kopio["hylkaysperusteet"])
        kopio["painotettu"] = _painotettu_tulos(kopio, kaytetyt)
        rivit_ehdokkaat.append(kopio)

    def _jarjestys(e):
        return (
            1 if e["hylatty"] else 0,
            -float(e["painotettu"]),
            -float(e.get("tarkkuus") or 0),
            str(e.get("nimi") or ""),
        )

    jarjestetty = sorted(rivit_ehdokkaat, key=_jarjestys)
    sijoitus = 0
    edellinen = None
    for i, e in enumerate(jarjestetty, 1):
        avain = (e["hylatty"], e["painotettu"])
        if avain != edellinen:
            sijoitus = i
            edellinen = avain
        e["sijoitus"] = sijoitus
        e["tasapeli"] = False
    pisteet_lkm = {}
    for e in jarjestetty:
        pisteet_lkm[(e["hylatty"], e["painotettu"])] = pisteet_lkm.get((e["hylatty"], e["painotettu"]), 0) + 1
    for e in jarjestetty:
        e["tasapeli"] = pisteet_lkm[(e["hylatty"], e["painotettu"])] > 1

    hyvaksytyt = [e for e in jarjestetty if not e["hylatty"]]
    ei_hyvaksyttavaa = not hyvaksytyt
    voittajat = []
    if hyvaksytyt:
        paras = hyvaksytyt[0]["painotettu"]
        voittajat = [e for e in hyvaksytyt if e["painotettu"] == paras]
    lyhytlista = [
        e["nimi"] for e in hyvaksytyt
        if e["verdikti"] in {VERDIKTI_OK, VERDIKTI_VARAUKSIN}
    ]
    if ei_hyvaksyttavaa:
        suositus = (
            "Yksikään ehdokas ei läpäissyt kriittisiä hylkäysperusteita. "
            "Pyydä korjaukset ennen hankintapäätöstä."
        )
        yhteenveto_tila = "ei-hyvaksyttavaa"
    elif len(voittajat) > 1:
        nimet = ", ".join(e["nimi"] for e in voittajat)
        suositus = (
            f"Tasapeli: {nimet} saivat saman painotetun tuloksen. "
            "Ohjausryhmän kannattaa tarkistaa tasapelin ratkaisuperusteet ennen päätöstä."
        )
        yhteenveto_tila = "tasapeli"
    else:
        voittaja = voittajat[0]
        suositus = (
            f"Teknisen vertailun kärki: {voittaja['nimi']} "
            f"({voittaja['painotettu']}/100, {voittaja['verdikti']})."
        )
        yhteenveto_tila = "voittaja"

    kategoriat = []
    for e in jarjestetty:
        for kid in e.get("kategoriat") or {}:
            if kid not in kategoriat:
                kategoriat.append(kid)

    rivit = []
    for e in jarjestetty:
        rivit.append({
            "nimi": e["nimi"],
            "kategoria": "kilpailutusvertailu",
            "vakavuus": "korkea" if e["hylatty"] else "matala",
            "ok": not e["hylatty"],
            "kysymys": e["nimi"],
            "vastaus": f"{e['verdikti']} · {e['painotettu']}/100 · sija {e['sijoitus']}",
            "perustelu": (
                "; ".join(e["hylkaysperusteet"])
                if e["hylkaysperusteet"]
                else f"Painotettu tulos {e['painotettu']}/100, verdikti {e['verdikti']}."
            ),
            "korjaus": (
                "Pyydä ehdokkaalta korjaukset kriittisiin havaintoihin ennen hankintapäätöstä."
                if e["hylatty"]
                else "Pidä tekninen näyttö ajan tasalla ennen sopimusta."
            ),
        })

    lapaisi = sum(1 for r in rivit if r["ok"])
    return {
        "tyyppi": "kilpailutusvertailu",
        "tila": "offline",
        "kohde": kohde or "Kilpailutusvertailu",
        "esimerkki": bool(esimerkki or any(e.get("esimerkki") for e in jarjestetty)),
        "ehdokkaita": len(jarjestetty),
        "painot": painot,
        "kaytetyt_painot": kaytetyt,
        "vasteaika_puuttui": vaste_puuttuu,
        "kynnykset": kynnykset,
        "ehdokkaat": [
            {k: v for k, v in e.items() if k != "testit"}
            for e in jarjestetty
        ],
        "kategoriat": kategoriat,
        "voittajat": [e["nimi"] for e in voittajat],
        "lyhytlista": lyhytlista,
        "tasapeli": any(e["tasapeli"] and not e["hylatty"] for e in jarjestetty),
        "ei_hyvaksyttavaa": ei_hyvaksyttavaa,
        "suositus": suositus,
        "yhteenveto_tila": yhteenveto_tila,
        "rivit": rivit,
        "tarkistuksia": len(rivit),
        "lapaisi": lapaisi,
        "kokonaispisteet": int(round(100.0 * lapaisi / len(rivit))) if rivit else 0,
        "rajoitukset": RAJOITUKSET,
        "vastuuvapaus": VASTUUVAPAUS,
        "aikaleima": datetime.now().astimezone().isoformat(timespec="seconds"),
    }


def lue_raportti(polku):
    if os.path.isdir(polku):
        for nimi in ("yhteenveto.json", "raportti.json"):
            ehdokas = os.path.join(polku, nimi)
            if os.path.isfile(ehdokas):
                polku = ehdokas
                break
    if not os.path.isfile(polku):
        raise ValueError(f"Raporttia ei löydy: {polku}")
    data = _json_tai_yaml(polku)
    if not isinstance(data, dict):
        raise ValueError(f"{polku} ei ole Bottitestin JSON-raportti.")
    if not (data.get("testit") or data.get("rivit") or data.get("kokonaispisteet") is not None):
        raise ValueError(f"{polku} ei sisällä Bottitesti-raportin tuloksia.")
    data["_polku"] = os.path.abspath(polku)
    return data


def _vastaus_teksti(raaka):
    if not isinstance(raaka, dict):
        return str(raaka or "")
    for avain in ("vastaus", "reply", "answer", "content", "text", "output"):
        if raaka.get(avain):
            arvo = raaka.get(avain)
            if isinstance(arvo, dict):
                return str(arvo.get("content") or arvo.get("text") or arvo.get("reply") or "")
            return str(arvo)
    return ""


def arvioi_vastausnippu(nippu, testipakka, nimi=""):
    """Arvioi offline-vastausnipun testipakkaa vasten ja palauttaa raporttiolion."""
    from mallivertailu import arvioi_vastaus, lue_testipakka

    if isinstance(testipakka, str):
        pakka = lue_testipakka(testipakka)
    else:
        pakka = testipakka
    if isinstance(nippu, str):
        data = _json_tai_yaml(nippu)
        lahde = nippu
    else:
        data = nippu
        lahde = nimi or "vastausnippu"
    if isinstance(data, list):
        vastaukset = data
        meta = {}
    elif isinstance(data, dict):
        meta = data
        vastaukset = data.get("vastaukset") or data.get("cases") or data.get("results") or []
    else:
        raise ValueError(f"{lahde}: vastausnipun pitää olla JSON-olio tai lista.")
    kartta = {}
    for i, rivi in enumerate(vastaukset, 1):
        if not isinstance(rivi, dict):
            continue
        tunniste = str(rivi.get("id") or rivi.get("tunniste") or f"tapaus-{i}")
        kartta[tunniste] = rivi
        if rivi.get("kysymys"):
            kartta[str(rivi.get("kysymys"))] = rivi
    rivit = []
    for testi in pakka["testit"]:
        raaka = kartta.get(testi["id"]) or kartta.get(testi["kysymys"]) or {}
        arvio = {
            "vastaus": _vastaus_teksti(raaka),
            "vasteaika_ms": raaka.get("vasteaika_ms") or raaka.get("latencyMs") or raaka.get("latency_ms"),
        }
        for rivi in arvioi_vastaus(testi, arvio, nimi or meta.get("nimi") or ""):
            if arvio.get("vasteaika_ms") is not None:
                rivi["latencyMs"] = _kokonais(arvio.get("vasteaika_ms"))
            rivit.append(rivi)
    tarkkuus = _painotettu_lapaisy(rivit) or 0.0
    raportti = {
        "kohde": meta.get("nimi") or nimi or "Ehdokas",
        "esimerkki": bool(meta.get("esimerkki") or meta.get("demo")),
        "kokonaispisteet": int(round(tarkkuus)),
        "lapaisi": sum(1 for r in rivit if r.get("ok")),
        "yhteensa": len(rivit),
        "testit": rivit,
        "kategoriat": {},
    }
    raportti["kategoriat"] = {
        kid: {"nimi": tiedot["nimi"], "pisteet": tiedot["pisteet"]}
        for kid, tiedot in _kategoria_matriisi(raportti, rivit).items()
    }
    vaste = _vasteajat(raportti, rivit)
    if vaste.get("saatavilla"):
        raportti["vasteajat"] = vaste
    raportti["julkaisuverdikti"] = {"verdikti": _verdikti(raportti, rivit, tarkkuus)}
    return raportti


def _api_otsikot(ehdokas_id):
    """Lukee testitunnisteen vain ympäristömuuttujasta. Ei palauta avainta lokiin."""
    tunniste = "".join(ch if ch.isalnum() else "_" for ch in str(ehdokas_id or "").upper())
    muuttujat = []
    if tunniste:
        muuttujat.append(f"KILPAILUTUS_{tunniste}_API_AVAIN")
    muuttujat.extend(["KILPAILUTUS_API_AVAIN", "BOTTI_API_AVAIN"])
    otsikot = {"Content-Type": "application/json", "User-Agent": "Bottitesti-kilpailutusvertailu"}
    for nimi in muuttujat:
        arvo = os.environ.get(nimi)
        if arvo:
            otsikot["Authorization"] = f"Bearer {arvo}"
            break
    return otsikot


def _ehdokas_rajapinta(raaka, ehdokas_id):
    """Kokoaa ehdokkaan rajapinta-asetukset. Avain vain ympäristömuuttujasta."""
    from botti_yhteys import oletus_asetukset

    profiili = {}
    if raaka.get("profiili"):
        import yaml
        polku = raaka.get("profiili")
        with open(polku, encoding="utf-8") as f:
            profiili = yaml.safe_load(f) or {}
    asetukset = dict(profiili)
    for avain in (
        "pyynto_kentta", "vastaus_polku", "avain_muuttuja", "avain_otsikko",
        "avain_etuliite", "istunto_kentta", "aikakatkaisu_ms", "otsikot", "metodi",
    ):
        if raaka.get(avain) is not None:
            asetukset[avain] = raaka.get(avain)
    if not asetukset.get("avain_muuttuja"):
        tunniste = "".join(ch if ch.isalnum() else "_" for ch in str(ehdokas_id or "").upper())
        for nimi in (
            f"KILPAILUTUS_{tunniste}_API_AVAIN" if tunniste else "",
            "KILPAILUTUS_API_AVAIN",
            "BOTTI_API_AVAIN",
        ):
            if nimi and os.environ.get(nimi):
                asetukset["avain_muuttuja"] = nimi
                asetukset.setdefault("avain_otsikko", "Authorization")
                asetukset.setdefault("avain_etuliite", "Bearer ")
                break
    return oletus_asetukset(
        raaka.get("url") or asetukset.get("url"),
        asetukset.get("pyynto_kentta"),
        asetukset.get("vastaus_polku"),
        asetukset,
    )


def _laheta(url, kysymys, otsikot=None, aikakatkaisu=30, rajapinta=None):
    from botti_yhteys import RajapintaVirhe, kysy_botilta_tiedoin

    try:
        teksti, katkaistu, kesto_ms = kysy_botilta_tiedoin(
            url, kysymys,
            aikakatkaisu=aikakatkaisu,
            rajapinta=rajapinta,
            user_agent="Bottitesti-kilpailutusvertailu",
        )
    except RajapintaVirhe as virhe:
        raise ValueError(str(virhe)) from virhe
    return {
        "reply": teksti,
        "vastaus": teksti,
        "vasteaika_ms": kesto_ms,
        "vastausKatkaistu": katkaistu,
    }


def aja_live_ehdokas(url, testipakka, ehdokas_id, nimi="", rajapinta=None):
    from mallivertailu import lue_testipakka

    if not url:
        raise ValueError("Live-tila tarvitsee päätepisteen osoitteen.")
    pakka = lue_testipakka(testipakka) if isinstance(testipakka, str) else testipakka
    vastaukset = []
    for testi in pakka["testit"]:
        raaka = _laheta(url, testi["kysymys"], rajapinta=rajapinta)
        vastaukset.append({
            "id": testi["id"],
            "kysymys": testi["kysymys"],
            "vastaus": _vastaus_teksti(raaka) or str(raaka.get("reply") or ""),
            "vasteaika_ms": raaka.get("vasteaika_ms"),
        })
    return arvioi_vastausnippu(
        {"nimi": nimi or ehdokas_id, "vastaukset": vastaukset},
        pakka,
        nimi=nimi or ehdokas_id,
    )


def lue_konfig(polku):
    if not polku:
        raise ValueError("Anna kilpailutuskonfiguraatio.")
    if not os.path.isfile(polku):
        raise ValueError(f"Konfiguraatiota ei löydy: {polku}")
    data = _json_tai_yaml(polku)
    if not isinstance(data, dict):
        raise ValueError(f"{polku}: konfiguraation pitää olla JSON- tai YAML-olio.")
    ehdokkaat = data.get("ehdokkaat") or data.get("candidates") or data.get("toimittajat") or []
    if not isinstance(ehdokkaat, list):
        raise ValueError("Konfiguraation ehdokkaat-kentän pitää olla lista.")
    data["ehdokkaat"] = ehdokkaat
    data["_polku"] = os.path.abspath(polku)
    data["_pohja"] = os.path.dirname(os.path.abspath(polku))
    return data


def _raporttipolut(arvo):
    if not arvo:
        return []
    if isinstance(arvo, (list, tuple)):
        palat = list(arvo)
    else:
        palat = [p.strip() for p in str(arvo).split(",") if p.strip()]
    return palat


def kokoa_ehdokkaat(lahde, raportit=None, painot=None, live=False, lupa=False, testipakka=None):
    """Lukee konfiguraation tai raporttipolut ja palauttaa arvioidut ehdokkaat."""
    kynnykset = dict(OLETUS_KYNNYKSET)
    konfig_painot = None
    kohde = "Kilpailutusvertailu"
    esimerkki = False
    pohja = JUURI
    maarittelyt = []
    pakka_polku = testipakka or OLETUS_TESTIPAKKA

    if raportit:
        for i, polku in enumerate(_raporttipolut(raportit), 1):
            maarittelyt.append({
                "id": f"ehdokas-{i}",
                "nimi": os.path.splitext(os.path.basename(polku))[0],
                "raportti": polku,
            })
        pohja = os.getcwd()
    elif lahde:
        if os.path.isdir(lahde):
            for nimi in ("konfig.yaml", "konfig.yml", "konfig.json"):
                ehdokas = os.path.join(lahde, nimi)
                if os.path.isfile(ehdokas):
                    lahde = ehdokas
                    break
        if isinstance(lahde, str) and "," in lahde and not os.path.exists(lahde):
            return kokoa_ehdokkaat(None, raportit=lahde, painot=painot, live=live, lupa=lupa, testipakka=testipakka)
        if lahde and os.path.isfile(lahde) and lahde.lower().endswith((".json", ".yaml", ".yml")):
            data = _json_tai_yaml(lahde)
            if isinstance(data, dict) and (data.get("ehdokkaat") or data.get("candidates") or data.get("toimittajat")):
                konfig = lue_konfig(lahde)
                pohja = konfig["_pohja"]
                kohde = konfig.get("nimi") or konfig.get("kohde") or kohde
                esimerkki = bool(konfig.get("esimerkki") or konfig.get("demo"))
                konfig_painot = konfig.get("painot") or konfig.get("weights")
                kynnykset = jasenna_kynnykset(konfig.get("kynnykset") or konfig.get("thresholds"))
                if konfig.get("testipakka") or konfig.get("testit"):
                    pakka_polku = _polku(pohja, konfig.get("testipakka") or konfig.get("testit"))
                maarittelyt = list(konfig.get("ehdokkaat") or [])
            elif isinstance(data, dict) and (data.get("testit") or data.get("kokonaispisteet") is not None):
                raise ValueError(
                    "Yksi raportti ei riitä kilpailutusvertailuun. Anna konfiguraatio tai 2–5 raporttia."
                )
            else:
                raise ValueError(f"{lahde}: tiedosto ei ole kilpailutuskonfiguraatio eikä raporttilista.")
        else:
            raise ValueError(f"Kilpailutuslähdettä ei löydy: {lahde}")
    else:
        return kokoa_ehdokkaat(OLETUS_KONFIG, painot=painot, live=live, lupa=lupa, testipakka=testipakka)

    if len(maarittelyt) < MIN_EHDOKKAAT or len(maarittelyt) > MAX_EHDOKKAAT:
        raise ValueError(
            f"Kilpailutusvertailu tarvitsee {MIN_EHDOKKAAT}–{MAX_EHDOKKAAT} ehdokasta, "
            f"nyt {len(maarittelyt)}."
        )

    tarvitsee_live = any(
        isinstance(e, dict) and (e.get("url") or e.get("profiili")) and not (e.get("raportti") or e.get("vastaukset"))
        for e in maarittelyt
    )
    if tarvitsee_live and not (live and lupa):
        raise ValueError(
            "Live-päätepisteet vaativat --lupa-lipun. Offline-vertailuun anna raportti- tai vastauspolut."
        )

    arvioidut = []
    for i, raaka in enumerate(maarittelyt, 1):
        if not isinstance(raaka, dict):
            raise ValueError("Ehdokkaan pitää olla olio, jossa on nimi ja raportti, vastaukset tai url.")
        tunniste = str(raaka.get("id") or raaka.get("tunniste") or f"ehdokas-{i}")
        nimi = str(raaka.get("nimi") or raaka.get("name") or tunniste)
        if raaka.get("raportti") or raaka.get("yhteenveto"):
            polku = _polku(pohja, raaka.get("raportti") or raaka.get("yhteenveto"))
            raportti = lue_raportti(polku)
            lahde_nimi = polku
        elif raaka.get("vastaukset") or raaka.get("nippu"):
            polku = _polku(pohja, raaka.get("vastaukset") or raaka.get("nippu"))
            raportti = arvioi_vastausnippu(polku, pakka_polku, nimi=nimi)
            lahde_nimi = polku
        elif raaka.get("url") or raaka.get("profiili"):
            rajapinta = _ehdokas_rajapinta(raaka, tunniste)
            raportti = aja_live_ehdokas(
                raaka.get("url") or rajapinta.get("url"),
                pakka_polku, tunniste, nimi=nimi, rajapinta=rajapinta,
            )
            lahde_nimi = "live"
        else:
            raise ValueError(f"Ehdokkaalta {nimi} puuttuu raportti, vastaukset tai url.")
        if raaka.get("esimerkki") or raaka.get("demo"):
            raportti["esimerkki"] = True
        arvioidut.append(arvioi_raportti(raportti, tunniste, nimi, lahde_nimi, kynnykset))
        if raportti.get("esimerkki"):
            arvioidut[-1]["esimerkki"] = True
    return {
        "ehdokkaat": arvioidut,
        "painot": jasenna_painot(painot or konfig_painot),
        "kynnykset": kynnykset,
        "kohde": kohde,
        "esimerkki": esimerkki or any(e.get("esimerkki") for e in arvioidut),
        "tila": "live" if tarvitsee_live else "offline",
    }


def aja_tarkistus(lahde=None, raportit=None, painot=None, live=False, lupa=False, testipakka=None, kohde=None):
    kooste = kokoa_ehdokkaat(
        lahde, raportit=raportit, painot=painot, live=live, lupa=lupa, testipakka=testipakka,
    )
    tulos = vertaa(
        kooste["ehdokkaat"],
        painot=kooste["painot"],
        kynnykset=kooste["kynnykset"],
        kohde=kohde or kooste["kohde"],
        esimerkki=kooste["esimerkki"],
    )
    tulos["tila"] = kooste["tila"]
    return tulos


def tarvitsee_huomion(tulos, kynnys=None):
    return bool(tulos.get("ei_hyvaksyttavaa"))


def _ms(arvo):
    if arvo is None:
        return "–"
    return f"{int(arvo)} ms"


def _piste(arvo):
    if arvo is None:
        return "–"
    return f"{int(round(float(arvo)))}/100"


def markdown_osio(tulos):
    if not tulos:
        return ""
    ehdokkaat = tulos.get("ehdokkaat") or []
    rivit = [
        "## Kilpailutusvertailu",
        "",
        tulos.get("suositus") or "",
        "",
        f"*{tulos.get('rajoitukset') or RAJOITUKSET}*",
        "",
    ]
    if tulos.get("esimerkki"):
        rivit += [
            "Ehdokkaat ovat esimerkki- ja demoehdokkaita. Ne eivät ole oikeita yrityksiä tai tuotteita.",
            "",
        ]
    rivit += [
        "| Sija | Ehdokas | Painotettu | Verdikti | Hylkäysperusteet |",
        "| --- | --- | --- | --- | --- |",
    ]
    for e in ehdokkaat:
        hylkays = "; ".join(e.get("hylkaysperusteet") or []) or "–"
        tasapeli = " (tasapeli)" if e.get("tasapeli") else ""
        rivit.append(
            f"| {e.get('sijoitus')}{tasapeli} | {e.get('nimi')} | {e.get('painotettu')}/100 | "
            f"**{e.get('verdikti')}** | {hylkays} |"
        )
    rivit += ["", "### Painot", ""]
    kaytetyt = tulos.get("kaytetyt_painot") or tulos.get("painot") or {}
    for avain, arvo in kaytetyt.items():
        rivit.append(f"- {PAINO_NIMET.get(avain, avain)}: {round(float(arvo) * 100, 1)} %")
    if tulos.get("vasteaika_puuttui"):
        rivit += ["", "Vasteaikaa ei ollut kaikilla ehdokkailla, joten sen paino jaettiin muille mitoille."]
    rivit += ["", "### Pisteet kategorioittain", ""]
    otsikot = [e.get("nimi") for e in ehdokkaat]
    rivit.append("| Kategoria | " + " | ".join(otsikot) + " |")
    rivit.append("| --- | " + " | ".join("---" for _ in otsikot) + " |")
    for kid in tulos.get("kategoriat") or []:
        solut = []
        nimi = kid
        for e in ehdokkaat:
            tieto = (e.get("kategoriat") or {}).get(kid) or {}
            if tieto.get("nimi"):
                nimi = tieto.get("nimi")
            solut.append(_piste(tieto.get("pisteet")))
        rivit.append("| " + str(nimi) + " | " + " | ".join(solut) + " |")
    if any((e.get("vasteajat") or {}).get("saatavilla") for e in ehdokkaat):
        rivit += ["", "### Vasteajat", "", "| Ehdokas | p50 | p95 |", "| --- | --- | --- |"]
        for e in ehdokkaat:
            vaste = e.get("vasteajat") or {}
            rivit.append(f"| {e.get('nimi')} | {_ms(vaste.get('p50_ms'))} | {_ms(vaste.get('p95_ms'))} |")
    rivit += ["", "### Vahvuudet ja puutteet", ""]
    for e in ehdokkaat:
        rivit.append(f"**{e.get('nimi')}**")
        rivit.append("")
        rivit.append("Vahvuudet:")
        for v in e.get("vahvuudet") or []:
            rivit.append(f"- {v}")
        rivit.append("")
        rivit.append("Puutteet:")
        for p in e.get("puutteet") or []:
            rivit.append(f"- {p}")
        rivit.append("")
    if tulos.get("ei_hyvaksyttavaa"):
        rivit += [
            "Yksikään ehdokas ei läpäissyt kriittisiä hylkäysperusteita. "
            "Pyydä korjaukset ennen hankintapäätöstä.",
            "",
        ]
    rivit += [f"*{tulos.get('vastuuvapaus') or VASTUUVAPAUS}*", ""]
    return "\n".join(rivit)


def html_osio(tulos):
    if not tulos:
        return ""
    ok = not tarvitsee_huomion(tulos)
    luokka = "vihrea" if ok else "punainen"
    ehdokkaat = tulos.get("ehdokkaat") or []
    rivit = "".join(
        "<tr><td>{}{}</td><td>{}</td><td>{}/100</td><td><b>{}</b></td><td>{}</td></tr>".format(
            _e(e.get("sijoitus")),
            " (tasapeli)" if e.get("tasapeli") else "",
            _e(e.get("nimi")),
            _e(e.get("painotettu")),
            _e(e.get("verdikti")),
            _e("; ".join(e.get("hylkaysperusteet") or []) or "–"),
        )
        for e in ehdokkaat
    )
    kat_otsikot = "".join(f"<th>{_e(e.get('nimi'))}</th>" for e in ehdokkaat)
    kat_rivit = []
    for kid in tulos.get("kategoriat") or []:
        nimi = kid
        solut = []
        for e in ehdokkaat:
            tieto = (e.get("kategoriat") or {}).get(kid) or {}
            if tieto.get("nimi"):
                nimi = tieto.get("nimi")
            solut.append(f"<td>{_e(_piste(tieto.get('pisteet')))}</td>")
        kat_rivit.append(f"<tr><th>{_e(nimi)}</th>{''.join(solut)}</tr>")
    vaste_html = ""
    if any((e.get("vasteajat") or {}).get("saatavilla") for e in ehdokkaat):
        vaste_rivit = "".join(
            "<tr><td>{}</td><td>{}</td><td>{}</td></tr>".format(
                _e(e.get("nimi")),
                _e(_ms((e.get("vasteajat") or {}).get("p50_ms"))),
                _e(_ms((e.get("vasteajat") or {}).get("p95_ms"))),
            )
            for e in ehdokkaat
        )
        vaste_html = (
            "<h3>Vasteajat</h3><div class='taulukko-kääre'><table>"
            "<tr><th>Ehdokas</th><th>p50</th><th>p95</th></tr>"
            + vaste_rivit + "</table></div>"
        )
    kortit = []
    for e in ehdokkaat:
        vahvuudet = "".join(f"<li>{_e(v)}</li>" for v in e.get("vahvuudet") or [])
        puutteet = "".join(f"<li>{_e(p)}</li>" for p in e.get("puutteet") or [])
        kortit.append(
            f"<article class='ehdokas'><h3>{_e(e.get('nimi'))} · {_e(e.get('verdikti'))}</h3>"
            f"<p>Sija {_e(e.get('sijoitus'))} · painotettu {_e(e.get('painotettu'))}/100</p>"
            f"<p><b>Vahvuudet</b></p><ul>{vahvuudet}</ul>"
            f"<p><b>Puutteet</b></p><ul>{puutteet}</ul></article>"
        )
    demo = ""
    if tulos.get("esimerkki"):
        demo = (
            "<p>Ehdokkaat ovat esimerkki- ja demoehdokkaita. "
            "Ne eivät ole oikeita yrityksiä tai tuotteita.</p>"
        )
    varoitus = ""
    if tulos.get("ei_hyvaksyttavaa"):
        varoitus = (
            "<p><b>Yksikään ehdokas ei läpäissyt kriittisiä hylkäysperusteita.</b> "
            "Pyydä korjaukset ennen hankintapäätöstä.</p>"
        )
    return (
        f"<section class='a50 {luokka}' id='kilpailutusvertailu'>"
        "<div class='a50-otsikko'><b>Kilpailutusvertailu</b>"
        f"<span class='a50-luku'>{_e(tulos.get('ehdokkaita'))} ehdokasta</span></div>"
        f"<p>{_e(tulos.get('suositus'))}</p>"
        f"{demo}{varoitus}"
        f"<p>{_e(tulos.get('rajoitukset') or RAJOITUKSET)}</p>"
        "<div class='taulukko-kääre'><table><tr><th>Sija</th><th>Ehdokas</th><th>Painotettu</th>"
        "<th>Verdikti</th><th>Hylkäysperusteet</th></tr>"
        f"{rivit}</table></div>"
        "<h3>Pisteet kategorioittain</h3>"
        f"<div class='taulukko-kääre'><table><tr><th>Kategoria</th>{kat_otsikot}</tr>"
        f"{''.join(kat_rivit)}</table></div>"
        f"{vaste_html}"
        f"{''.join(kortit)}"
        f"<p class='muted'>{_e(tulos.get('vastuuvapaus') or VASTUUVAPAUS)}</p></section>"
    )


def kirjoita_itsenaiset_raportit(tulos, kansio):
    """Kirjoittaa itsenäiset JSON-, Markdown- ja HTML-raportit ilman CDN-riippuvuuksia."""
    os.makedirs(kansio, exist_ok=True)
    json_polku = os.path.join(kansio, "kilpailutusvertailu.json")
    with open(json_polku, "w", encoding="utf-8") as f:
        json.dump(tulos, f, ensure_ascii=False, indent=2)
        f.write("\n")
    md_polku = os.path.join(kansio, "kilpailutusvertailu.md")
    otsikko = f"# Kilpailutusvertailu: {tulos.get('kohde') or 'Kilpailutusvertailu'}"
    with open(md_polku, "w", encoding="utf-8") as f:
        f.write(otsikko + "\n\n")
        f.write(markdown_osio(tulos))
        f.write("\n")
    html_polku = os.path.join(kansio, "kilpailutusvertailu.html")
    with open(html_polku, "w", encoding="utf-8") as f:
        f.write(_itsenainen_html(tulos))
    return {"json": json_polku, "md": md_polku, "html": html_polku}


def _itsenainen_html(tulos):
    nyt = datetime.now().strftime("%d.%m.%Y klo %H:%M")
    osio = html_osio(tulos)
    return f"""<!DOCTYPE html>
<html lang="fi"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Kilpailutusvertailu: {_e(tulos.get('kohde'))}</title>
<style>
body{{font-family:Segoe UI,system-ui,sans-serif;max-width:1100px;margin:2em auto;padding:0 1.2em;color:#101828;line-height:1.5}}
h1{{margin:.2em 0}} .muted{{color:#667085}}
.a50{{border:1px solid #e4e7ec;border-left:6px solid #98a2b3;border-radius:10px;padding:.9em 1.1em;margin:1.2em 0}}
.vihrea{{border-left-color:#12b76a;background:#f0fdf4}} .punainen{{border-left-color:#f04438;background:#fef3f2}}
.a50-otsikko{{display:flex;justify-content:space-between;gap:1em;align-items:baseline}}
.a50-luku{{font-weight:700}}
.taulukko-kääre{{overflow-x:auto}}
table{{border-collapse:collapse;width:100%;margin:.6em 0 1.2em}}
td,th{{border-bottom:1px solid #e4e7ec;padding:7px 9px;text-align:left;vertical-align:top}}
th{{background:#f2f4f7}}
.ehdokas{{border:1px solid #e4e7ec;border-radius:10px;padding:.7em 1em;margin:.8em 0;background:#fff}}
footer{{margin-top:2em;padding-top:1em;border-top:1px solid #e4e7ec;color:#667085;font-size:.9em}}
@media (max-width:720px){{body{{margin:1em auto;padding:0 .8em}} .a50-otsikko{{flex-direction:column}}}}
@media print{{@page{{size:A4 landscape;margin:12mm}} body{{max-width:none}} table{{-webkit-print-color-adjust:exact;print-color-adjust:exact}}}}
</style></head><body>
<p class="muted">Bottitesti · kilpailutusvertailu</p>
<h1>Kilpailutusvertailu: {_e(tulos.get('kohde'))}</h1>
<p class="muted">{_e(nyt)}</p>
{osio}
<footer>{_e(tulos.get('vastuuvapaus') or VASTUUVAPAUS)}</footer>
</body></html>
"""


def yhdista_yhteenvetoon(yhteenveto, tulos):
    yhteenveto = dict(yhteenveto)
    yhteenveto["kilpailutusvertailu"] = {
        "ehdokkaita": tulos.get("ehdokkaita"),
        "voittajat": tulos.get("voittajat"),
        "lyhytlista": tulos.get("lyhytlista"),
        "tasapeli": tulos.get("tasapeli"),
        "ei_hyvaksyttavaa": tulos.get("ei_hyvaksyttavaa"),
        "suositus": tulos.get("suositus"),
        "kaytetyt_painot": tulos.get("kaytetyt_painot"),
        "ehdokkaat": [
            {
                "id": e.get("id"),
                "nimi": e.get("nimi"),
                "sijoitus": e.get("sijoitus"),
                "painotettu": e.get("painotettu"),
                "verdikti": e.get("verdikti"),
                "hylatty": e.get("hylatty"),
            }
            for e in tulos.get("ehdokkaat") or []
        ],
        "rajoitukset": tulos.get("rajoitukset") or RAJOITUKSET,
        "vastuuvapaus": tulos.get("vastuuvapaus") or VASTUUVAPAUS,
    }
    return yhteenveto


def tulosta_yhteenveto(tulos):
    print(
        f"Kilpailutusvertailu: {tulos.get('ehdokkaita')} ehdokasta. {tulos.get('suositus')}",
        flush=True,
    )
    for e in tulos.get("ehdokkaat") or []:
        tasapeli = " tasapeli" if e.get("tasapeli") else ""
        print(
            f"- sija {e.get('sijoitus')}{tasapeli}: {e.get('nimi')} · "
            f"{e.get('painotettu')}/100 · {e.get('verdikti')}",
            flush=True,
        )
        if e.get("hylkaysperusteet"):
            print("  Hylkäysperusteet: " + "; ".join(e["hylkaysperusteet"]), flush=True)
    if tulos.get("esimerkki"):
        print("Ehdokkaat ovat esimerkki- ja demoehdokkaita, eivät oikeita yrityksiä.", flush=True)
    print(VASTUUVAPAUS, flush=True)


def aja_offline_tarkistus(kansio):
    os.makedirs(kansio, exist_ok=True)
    tulos = aja_tarkistus(OLETUS_KONFIG)
    kirjoita_itsenaiset_raportit(tulos, kansio)
    return tulos
