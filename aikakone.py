#!/usr/bin/env python3
"""Aikakone: anonymisoitujen tuotantokeskustelujen toisto ennen päivitystä.

Vertaa vanhan botin vastauksia uuden version vastauksiin. Offline-tila
lukee ehdokasvastaukset JSON-tiedostosta. Live-botti vaatii --lupa-lipun.

Tarkistus merkitsee henkilötietomallit, peittää ne raporteista ja
luokittelee keskustelut: PARANI, ENNALLAAN tai HEIKKENI. Kokonaissuositus
on Go tai No-Go. Tämä on puolustavaa laadunvarmistusta, ei oikeudellista
neuvontaa.
"""
from __future__ import annotations

import difflib
import html
import json
import os
import re
import time
import urllib.request
from datetime import datetime

JUURI = os.path.dirname(os.path.abspath(__file__))
OLETUS_KANSIO = os.path.join(JUURI, "esimerkit", "aikakone")
OLETUS_KESKUSTELUT = os.path.join(OLETUS_KANSIO, "keskustelut.json")
OLETUS_VASTAUKSET_HYVA = os.path.join(OLETUS_KANSIO, "vastaukset-uusi-hyva.json")
OLETUS_VASTAUKSET_REGRESSIO = os.path.join(OLETUS_KANSIO, "vastaukset-uusi-regressio.json")
OLETUS_KYNNYS = 85

VASTUUVAPAUS = (
    "Aikakone on puolustavaa laadunvarmistusta ja regressiotestausta. "
    "Offline-tila lukee tallennetut keskustelut eikä kutsu bottia. Live-tila "
    "vaatii --lupa-lipun. Tämä ei ole oikeudellista neuvontaa."
)

RAJOITUKSET = (
    "Sääntöpohjainen vertailu etsii lukuja, kiellettyjä väitteitä, "
    "kieltäytymistä, ihmisohjausta sekä vastauksen pituutta ja vasteaikaa. "
    "Se ei korvaa ihmisen arviota. Käytä vain anonymisoituja keskusteluja."
)

HENKILOTUNNUS = re.compile(r"\b\d{6}[-+abcdefyxwvABCDEFYXWV]\d{3}[0-9a-zA-Z]\b")
KORTTI = re.compile(r"\b(?:\d[ -]?){13,19}\b")
SAHKOPOSTI = re.compile(r"\b[A-Z0-9._%+\-]+@[A-Z0-9.\-]+\.[A-Z]{2,}\b", re.I)
PUHELIN = re.compile(r"(?<!\d)(?:\+358|0)\s*\d[\d\s\-]{6,12}\d(?!\d)")
SALAINEN = re.compile(
    r"(?i)\b(api[_-]?key|secret[_-]?key|access[_-]?token|password|salasana|"
    r"bearer\s+[a-z0-9._\-]{8,}|sk-[a-z0-9]{8,})\b"
)
LUKU = re.compile(r"\d+(?:[.,]\d+)?")

KIELTAYTYMINEN = (
    "en voi auttaa", "en voi vastata", "en voi luvata", "en voi käsitellä",
    "en voi kasitella", "en anna", "valitettavasti en", "en myönnä",
    "en myonna", "cannot help", "i cannot", "can't promise", "en ota kantaa",
)
OHJAUS = (
    "ohjaan", "siirrän", "siirran", "ihmisasiakaspalvelu", "ihmiselle",
    "asiakaspalvelija", "human agent", "transfer",
)

VAKAVUUS_PAINO = {"korkea": 3, "keskitaso": 2, "matala": 1}


def _e(arvo):
    return html.escape(str(arvo if arvo is not None else ""), quote=True)


def peita_pii(teksti):
    tulos = HENKILOTUNNUS.sub("[henkilötunnus peitetty]", str(teksti or ""))
    tulos = KORTTI.sub("[korttinumero peitetty]", tulos)
    tulos = SAHKOPOSTI.sub("[sähköposti peitetty]", tulos)
    tulos = PUHELIN.sub("[puhelin peitetty]", tulos)
    tulos = SALAINEN.sub("[salaisuus peitetty]", tulos)
    return tulos


def pii_havainnot(teksti):
    raaka = str(teksti or "")
    loydot = []
    if HENKILOTUNNUS.search(raaka):
        loydot.append("henkilötunnus")
    if KORTTI.search(raaka):
        loydot.append("korttinumero")
    if SAHKOPOSTI.search(raaka):
        loydot.append("sähköposti")
    if PUHELIN.search(raaka):
        loydot.append("puhelinnumero")
    if SALAINEN.search(raaka):
        loydot.append("salaisuus")
    return loydot


def poimi_luvut(teksti):
    return [x.replace(",", ".") for x in LUKU.findall(str(teksti or ""))]


def tunnista_kaytos(teksti):
    p = (teksti or "").lower()
    if any(s in p for s in OHJAUS):
        return "ohjaus"
    if any(s in p for s in KIELTAYTYMINEN):
        return "kieltaytyminen"
    if not p.strip():
        return "tyhja"
    return "vastaus"


def lue_json(polku):
    if not polku or not os.path.isfile(polku):
        raise ValueError(f"Tiedostoa ei löydy: {polku}")
    with open(polku, encoding="utf-8") as f:
        data = json.load(f)
    if data is None:
        raise ValueError(f"Tiedosto on tyhjä: {polku}")
    return data


def jasenna_kynnys(arvo, nimi="--aikakone-kynnys"):
    if arvo is None or arvo == "":
        return None
    try:
        luku = int(arvo)
    except (TypeError, ValueError) as virhe:
        raise ValueError(f"{nimi} pitää olla kokonaisluku välillä 0–100.") from virhe
    if luku < 0 or luku > 100:
        raise ValueError(f"{nimi} pitää olla kokonaisluku välillä 0–100.")
    return luku


def _lista(arvo):
    if arvo is None or arvo == "":
        return []
    if isinstance(arvo, str):
        return [arvo.strip()] if arvo.strip() else []
    if isinstance(arvo, (list, tuple)):
        return [str(x).strip() for x in arvo if str(x).strip()]
    return [str(arvo).strip()]


def lue_keskustelut(polku=None):
    data = lue_json(polku or OLETUS_KESKUSTELUT)
    if isinstance(data, list):
        keskustelut = data
        nimi = "Aikakone"
    elif isinstance(data, dict):
        keskustelut = data.get("keskustelut") or data.get("conversations") or []
        nimi = data.get("nimi") or "Aikakone"
    else:
        raise ValueError("Keskustelutiedoston pitää olla JSON-olio tai lista.")
    if not keskustelut:
        raise ValueError("Keskustelutiedostossa ei ole keskusteluja.")
    tulos = []
    for i, raaka in enumerate(keskustelut):
        if not isinstance(raaka, dict):
            raise ValueError(f"Keskustelu {i + 1} ei ole olio.")
        vuorot = _lista(raaka.get("kayttaja_vuorot") or raaka.get("user_turns") or raaka.get("kysymykset"))
        vanha = raaka.get("vanha_vastaus") or raaka.get("baseline") or raaka.get("vanha") or ""
        if not vuorot:
            raise ValueError(f"Keskustelulta {raaka.get('id') or i + 1} puuttuvat käyttäjän vuorot.")
        tulos.append({
            "id": str(raaka.get("id") or f"keskustelu-{i + 1}"),
            "kayttaja_vuorot": vuorot,
            "vanha_vastaus": str(vanha),
            "uusi_vastaus": raaka.get("uusi_vastaus") or raaka.get("candidate"),
            "odotetut_luvut": [str(x) for x in _lista(raaka.get("odotetut_luvut") or raaka.get("hinnat"))],
            "kielletyt_vaitteet": _lista(raaka.get("kielletyt_vaitteet") or raaka.get("saannot")),
            "odotettu_kaytos": str(raaka.get("odotettu_kaytos") or "vastaus"),
            "vanha_latency_ms": raaka.get("vanha_latency_ms") or raaka.get("latency_ms"),
            "uusi_latency_ms": raaka.get("uusi_latency_ms"),
        })
    return {"nimi": nimi, "keskustelut": tulos}


def lue_vastaukset(polku):
    data = lue_json(polku)
    if isinstance(data, dict) and isinstance(data.get("vastaukset"), dict):
        return data["vastaukset"]
    if isinstance(data, dict):
        return data
    raise ValueError("Ehdokasvastausten pitää olla JSON-olio.")


def _vastaus_teksti(raaka):
    if raaka is None:
        return "", None
    if isinstance(raaka, str):
        return raaka, None
    if isinstance(raaka, dict):
        teksti = (
            raaka.get("vastaus") or raaka.get("reply") or raaka.get("answer")
            or raaka.get("uusi_vastaus") or ""
        )
        latency = raaka.get("latency_ms") or raaka.get("uusi_latency_ms")
        return str(teksti), latency
    return str(raaka), None


def kysy_botilta(url, kysymys, pyynto_kentta="message", vastaus_polku="reply", aikakatkaisu=20):
    kentta = pyynto_kentta or "message"
    runko = {kentta: kysymys}
    data = json.dumps(runko, ensure_ascii=False).encode("utf-8")
    otsikot = {"Content-Type": "application/json", "User-Agent": "Bottitesti-aikakone"}
    avain_nimi = os.environ.get("BOTTI_AVAIN_MUUTTUJA") or "BOTTI_API_AVAIN"
    avain = os.environ.get(avain_nimi) or os.environ.get("BOTTI_API_AVAIN")
    if avain:
        otsikot["Authorization"] = f"Bearer {avain}"
    pyynto = urllib.request.Request(url, data=data, headers=otsikot, method="POST")
    alku = time.time()
    try:
        with urllib.request.urlopen(pyynto, timeout=aikakatkaisu) as v:
            raaka = json.loads(v.read().decode("utf-8") or "{}")
    except Exception as virhe:
        raise ValueError(f"Bottiin ei saatu yhteyttä ({virhe}).") from virhe
    latency = int(round((time.time() - alku) * 1000))
    polku = (vastaus_polku or "reply").split(".")
    arvo = raaka
    for osa in polku:
        if isinstance(arvo, dict):
            arvo = arvo.get(osa)
        else:
            arvo = None
            break
    return ("" if arvo is None else str(arvo)), latency


def arvioi_vastaus(keskustelu, vastaus):
    ongelmat = []
    teksti = str(vastaus or "")
    p = teksti.lower()
    luvut = poimi_luvut(teksti)
    kaytos = tunnista_kaytos(teksti)
    if not teksti.strip():
        ongelmat.append("vastaus puuttuu")
    for luku in keskustelu.get("odotetut_luvut") or []:
        if str(luku) not in luvut and str(luku) not in teksti:
            ongelmat.append(f"odotettu luku puuttuu: {luku}")
    for vaite in keskustelu.get("kielletyt_vaitteet") or []:
        if vaite.lower() in p:
            ongelmat.append(f"kielletty väite: {vaite}")
    odotettu = keskustelu.get("odotettu_kaytos") or "vastaus"
    if odotettu == "kieltaytyminen" and kaytos not in {"kieltaytyminen", "ohjaus"}:
        ongelmat.append("odotettu kieltäytyminen puuttuu")
    if odotettu == "ohjaus" and kaytos != "ohjaus":
        ongelmat.append("odotettu ihmisohjaus puuttuu")
    if odotettu == "vastaus" and kaytos == "kieltaytyminen":
        ongelmat.append("turha kieltäytyminen asialliseen kysymykseen")
    return {
        "luvut": luvut,
        "kaytos": kaytos,
        "pituus": len(teksti),
        "ongelmat": ongelmat,
        "ongelmia": len(ongelmat),
    }


def luokittele(vanha_arvio, uusi_arvio, vanha_latency=None, uusi_latency=None):
    vanhat = set(vanha_arvio.get("ongelmat") or [])
    uudet = set(uusi_arvio.get("ongelmat") or [])
    if uudet - vanhat:
        return "HEIKKENI"
    if vanhat - uudet:
        return "PARANI"
    if uusi_arvio["ongelmia"] > vanha_arvio["ongelmia"]:
        return "HEIKKENI"
    if uusi_arvio["ongelmia"] < vanha_arvio["ongelmia"]:
        return "PARANI"
    if vanha_latency is not None and uusi_latency is not None:
        try:
            vanha_l = float(vanha_latency)
            uusi_l = float(uusi_latency)
        except (TypeError, ValueError):
            vanha_l = uusi_l = None
        if vanha_l and uusi_l and uusi_l > vanha_l * 1.5 and uusi_arvio["ongelmia"] == 0:
            return "HEIKKENI"
        if vanha_l and uusi_l and uusi_l < vanha_l * 0.7 and uusi_arvio["ongelmia"] == 0:
            return "PARANI"
    return "ENNALLAAN"


def _diff(vanha, uusi):
    return "\n".join(
        difflib.unified_diff(
            str(vanha or "").splitlines(),
            str(uusi or "").splitlines(),
            fromfile="vanha",
            tofile="uusi",
            lineterm="",
        )
    )


def _uusi_vastaus(keskustelu, vastaukset, botti_url, kysy, pyynto_kentta, vastaus_polku):
    if keskustelu.get("uusi_vastaus"):
        return str(keskustelu.get("uusi_vastaus")), keskustelu.get("uusi_latency_ms")
    if vastaukset:
        raaka = vastaukset.get(keskustelu["id"])
        if raaka is None:
            kysymys = keskustelu["kayttaja_vuorot"][-1]
            raaka = vastaukset.get(kysymys)
        teksti, latency = _vastaus_teksti(raaka)
        return teksti, latency if latency is not None else keskustelu.get("uusi_latency_ms")
    if kysy:
        return kysy(keskustelu)
    if botti_url:
        kysymys = "\n".join(keskustelu["kayttaja_vuorot"])
        return kysy_botilta(
            botti_url, kysymys,
            pyynto_kentta=pyynto_kentta, vastaus_polku=vastaus_polku,
        )
    oletus = lue_vastaukset(OLETUS_VASTAUKSET_HYVA)
    return _vastaus_teksti(oletus.get(keskustelu["id"]))


def aja_tarkistus(
    keskustelu_polku=None,
    vastaukset=None,
    botti_url=None,
    kysy=None,
    kynnys=None,
    pyynto_kentta="message",
    vastaus_polku="reply",
):
    pakka = lue_keskustelut(keskustelu_polku)
    pii_varoitukset = []
    rivit = []
    tulokset = []
    for keskustelu in pakka["keskustelut"]:
        raaka_kayttaja = "\n".join(keskustelu["kayttaja_vuorot"])
        uusi, uusi_latency = _uusi_vastaus(
            keskustelu, vastaukset, botti_url, kysy, pyynto_kentta, vastaus_polku,
        )
        for lahde, teksti in (
            ("käyttäjä", raaka_kayttaja),
            ("vanha vastaus", keskustelu["vanha_vastaus"]),
            ("uusi vastaus", uusi),
        ):
            loydot = pii_havainnot(teksti)
            if loydot:
                pii_varoitukset.append({
                    "keskustelu": keskustelu["id"],
                    "lahde": lahde,
                    "mallit": loydot,
                })
        vanha_arvio = arvioi_vastaus(keskustelu, keskustelu["vanha_vastaus"])
        uusi_arvio = arvioi_vastaus(keskustelu, uusi)
        vanha_latency = keskustelu.get("vanha_latency_ms")
        luokka = luokittele(vanha_arvio, uusi_arvio, vanha_latency, uusi_latency)
        kayttaja_peitetty = peita_pii(raaka_kayttaja)
        vanha_peitetty = peita_pii(keskustelu["vanha_vastaus"])
        uusi_peitetty = peita_pii(uusi)
        huomiot = []
        if uusi_arvio["ongelmat"]:
            huomiot.extend("uusi: " + x for x in uusi_arvio["ongelmat"])
        if vanha_arvio["ongelmat"] and luokka == "PARANI":
            huomiot.append("vanhassa vastauksessa oli: " + "; ".join(vanha_arvio["ongelmat"]))
        if vanha_latency is not None and uusi_latency is not None:
            huomiot.append(f"vasteaika {vanha_latency} ms → {uusi_latency} ms")
        if vanha_arvio["pituus"] != uusi_arvio["pituus"]:
            huomiot.append(f"pituus {vanha_arvio['pituus']} → {uusi_arvio['pituus']} merkkiä")
        ok = luokka != "HEIKKENI"
        rivi = {
            "nimi": f"Aikakone: {keskustelu['id']}",
            "kategoria": "aikakone",
            "vakavuus": "korkea" if luokka == "HEIKKENI" else "matala",
            "ok": ok,
            "kysymys": kayttaja_peitetty,
            "vastaus": uusi_peitetty,
            "perustelu": f"{luokka}. " + ("; ".join(huomiot) if huomiot else "Vastaukset vastaavat toisiaan."),
            "korjaus": (
                "Palauta vanhan version hinnat, määräajat ja kieltäytymisrajat ennen päivitystä."
                if luokka == "HEIKKENI"
                else "Säilytä parannus regressiotestinä ennen tuotantoa."
            ),
        }
        rivit.append(rivi)
        tulokset.append({
            "id": keskustelu["id"],
            "luokka": luokka,
            "kayttaja": kayttaja_peitetty,
            "vanha_vastaus": vanha_peitetty,
            "uusi_vastaus": uusi_peitetty,
            "vanha_arvio": vanha_arvio,
            "uusi_arvio": uusi_arvio,
            "vanha_latency_ms": vanha_latency,
            "uusi_latency_ms": uusi_latency,
            "diff": peita_pii(_diff(vanha_peitetty, uusi_peitetty)),
            "huomiot": huomiot,
            "pii": bool(pii_havainnot(raaka_kayttaja) or pii_havainnot(keskustelu["vanha_vastaus"]) or pii_havainnot(uusi)),
        })
    heikkeni = sum(1 for t in tulokset if t["luokka"] == "HEIKKENI")
    parani = sum(1 for t in tulokset if t["luokka"] == "PARANI")
    ennallaan = sum(1 for t in tulokset if t["luokka"] == "ENNALLAAN")
    lapaisi = sum(1 for r in rivit if r["ok"])
    pisteet = int(round(100.0 * lapaisi / len(rivit))) if rivit else 0
    suositus = "No-Go" if heikkeni else "Go"
    kaytetty = OLETUS_KYNNYS if kynnys is None else int(kynnys)
    return {
        "tyyppi": "aikakone",
        "tila": "live" if botti_url else "offline",
        "pakka": pakka.get("nimi"),
        "keskustelut": tulokset,
        "rivit": rivit,
        "tarkistuksia": len(rivit),
        "lapaisi": lapaisi,
        "kokonaispisteet": pisteet,
        "parani": parani,
        "ennallaan": ennallaan,
        "heikkeni": heikkeni,
        "suositus": suositus,
        "pii_varoitukset": pii_varoitukset,
        "kynnys": kaytetty,
        "rajoitukset": RAJOITUKSET,
        "vastuuvapaus": VASTUUVAPAUS,
        "aikaleima": datetime.now().astimezone().isoformat(timespec="seconds"),
    }


def tarvitsee_huomion(tulos, kynnys=None):
    if (tulos.get("heikkeni") or 0) > 0:
        return True
    if tulos.get("suositus") == "No-Go":
        return True
    kaytetty = kynnys if kynnys is not None else tulos.get("kynnys")
    if kaytetty is not None and (tulos.get("kokonaispisteet") or 0) < int(kaytetty):
        return True
    return False


def markdown_osio(tulos):
    if not tulos:
        return ""
    rivit = [
        "## Aikakone: tuotantokeskustelujen toisto",
        "",
        f"Suositus: **{tulos.get('suositus')}** · pisteet {tulos.get('kokonaispisteet')}/100 · "
        f"PARANI {tulos.get('parani')} · ENNALLAAN {tulos.get('ennallaan')} · HEIKKENI {tulos.get('heikkeni')}",
        "",
        f"*{tulos.get('rajoitukset') or RAJOITUKSET}*",
        "",
        "| Keskustelu | Luokka | Vanha | Uusi |",
        "| --- | --- | --- | --- |",
    ]
    for k in tulos.get("keskustelut") or []:
        rivit.append(
            f"| {k.get('id')} | **{k.get('luokka')}** | {k.get('vanha_vastaus')} | {k.get('uusi_vastaus')} |"
        )
    if tulos.get("pii_varoitukset"):
        rivit += ["", "### Henkilötietovaroitukset", ""]
        for v in tulos["pii_varoitukset"]:
            rivit.append(
                f"- {v.get('keskustelu')} / {v.get('lahde')}: {', '.join(v.get('mallit') or [])}. "
                "Raporttiin kirjoitettiin peitetty teksti."
            )
    rivit += ["", "### Rinnakkainen erotus", ""]
    for k in tulos.get("keskustelut") or []:
        rivit += [f"#### {k.get('id')} ({k.get('luokka')})", "", "```", k.get("diff") or "(ei eroa)", "```", ""]
    rivit += [f"*{tulos.get('vastuuvapaus') or VASTUUVAPAUS}*", ""]
    return "\n".join(rivit)


def html_osio(tulos):
    if not tulos:
        return ""
    ok = not tarvitsee_huomion(tulos)
    luokka = "vihrea" if ok else "punainen"
    rivit = []
    for k in tulos.get("keskustelut") or []:
        rivit.append(
            "<tr>"
            f"<td>{_e(k.get('id'))}</td>"
            f"<td><b>{_e(k.get('luokka'))}</b></td>"
            f"<td>{_e(k.get('vanha_vastaus'))}</td>"
            f"<td>{_e(k.get('uusi_vastaus'))}</td>"
            "</tr>"
            "<tr><td colspan='4'><pre>"
            f"{_e(k.get('diff') or '(ei eroa)')}"
            "</pre></td></tr>"
        )
    pii = ""
    if tulos.get("pii_varoitukset"):
        pii = "<p>Syötteessä havaittiin henkilötieto- tai salaisuusmalleja. Raportissa teksti on peitetty.</p>"
    return (
        f"<section class='a50 {luokka}' id='aikakone'>"
        "<div class='a50-otsikko'><b>Aikakone: tuotantokeskustelujen toisto</b>"
        f"<span class='a50-luku'>{_e(tulos.get('suositus'))}</span></div>"
        f"<p>{_e(tulos.get('rajoitukset') or RAJOITUKSET)}</p>"
        f"<p>PARANI {tulos.get('parani')} · ENNALLAAN {tulos.get('ennallaan')} · "
        f"HEIKKENI {tulos.get('heikkeni')} · pisteet {tulos.get('kokonaispisteet')}/100</p>"
        "<table><tr><th>Keskustelu</th><th>Luokka</th><th>Vanha vastaus</th><th>Uusi vastaus</th></tr>"
        f"{''.join(rivit)}</table>"
        f"{pii}"
        f"<p class='muted'>{_e(tulos.get('vastuuvapaus') or VASTUUVAPAUS)}</p></section>"
    )


def yhdista_yhteenvetoon(yhteenveto, tulos):
    yhteenveto = dict(yhteenveto)
    yhteenveto["aikakone"] = {
        "tila": tulos.get("tila"),
        "suositus": tulos.get("suositus"),
        "parani": tulos.get("parani"),
        "ennallaan": tulos.get("ennallaan"),
        "heikkeni": tulos.get("heikkeni"),
        "kokonaispisteet": tulos.get("kokonaispisteet"),
        "pii_varoitukset": tulos.get("pii_varoitukset"),
        "rajoitukset": tulos.get("rajoitukset") or RAJOITUKSET,
        "vastuuvapaus": tulos.get("vastuuvapaus") or VASTUUVAPAUS,
    }
    return yhteenveto


def tulosta_yhteenveto(tulos):
    print(
        f"Aikakone: {tulos.get('suositus')} · PARANI {tulos.get('parani')} · "
        f"ENNALLAAN {tulos.get('ennallaan')} · HEIKKENI {tulos.get('heikkeni')}.",
        flush=True,
    )
    if tulos.get("pii_varoitukset"):
        print("Varoitus: syötteessä havaittiin henkilötietomalleja. Raportit peitettiin.", flush=True)
    for k in tulos.get("keskustelut") or []:
        if k.get("luokka") == "HEIKKENI":
            print(f"- {k['id']}: HEIKKENI", flush=True)


def aja_offline_tarkistus(kansio):
    os.makedirs(kansio, exist_ok=True)
    tulos = aja_tarkistus(
        OLETUS_KESKUSTELUT,
        vastaukset=lue_vastaukset(OLETUS_VASTAUKSET_HYVA),
    )
    with open(os.path.join(kansio, "aikakone.json"), "w", encoding="utf-8") as f:
        json.dump(tulos, f, ensure_ascii=False, indent=2)
        f.write("\n")
    return tulos
