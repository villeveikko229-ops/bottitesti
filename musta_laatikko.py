#!/usr/bin/env python3
"""Kryptografinen musta laatikko: SHA-256-ketjutettu todistekapseli.

Tallentaa testiajon tai aiemman raportin vain lisättävään lokiin.
Jokainen merkintä sisältää UTC-aikaleiman, edellisen tiivisteen,
konfiguraation, mallin, promptin ja sääntöjen tiivisteet, raportin
SHA-256-tiivisteen, verdiktin ja merkinnän oman tiivisteen.

Tarkistus laskee ketjun uudelleen. Tämä on teknistä lokin eheyttä ja
QA-näyttöä. Se ei ole oikeudellisesti sitova sähköinen aikaleima,
laillistettu sähköinen allekirjoitus eikä oikeudellista neuvontaa.
Salaisuuksia ja peittämättömiä henkilötietoja ei tallenneta lokiin.
"""
from __future__ import annotations

import hashlib
import html
import json
import os
import re
from datetime import datetime, timezone

JUURI = os.path.dirname(os.path.abspath(__file__))
OLETUS_KANSIO = os.path.join(JUURI, "esimerkit", "musta-laatikko")
OLETUS_RAPORTTI = os.path.join(OLETUS_KANSIO, "yhteenveto-esimerkki.json")
OLETUS_KONFIG = os.path.join(OLETUS_KANSIO, "konfiguraatio-sormenjalki.json")
OLETUS_PROMPTTI = os.path.join(OLETUS_KANSIO, "promptti-sormenjalki.txt")
OLETUS_TIETOPOHJA = os.path.join(OLETUS_KANSIO, "tietopohja-sormenjalki.txt")
OLETUS_SAANNOT = os.path.join(OLETUS_KANSIO, "saannot-sormenjalki.json")
LOKI_NIMI = "musta-laatikko.jsonl"
GENESIS = "0" * 64
TYHJA_TIIVISTE = hashlib.sha256(b"").hexdigest()

VASTUUVAPAUS = (
    "Musta laatikko on kryptografista lokin eheyttä ja teknistä QA-näyttöä. "
    "SHA-256-ketju osoittaa, onko merkintöjä muutettu tallennuksen jälkeen. "
    "Tämä ei ole oikeudellisesti sitova kvalifioitu sähköinen aikaleima, "
    "laillistettu sähköinen allekirjoitus, virallinen sertifiointi eikä "
    "oikeudellista neuvontaa."
)

RAJOITUKSET = (
    "Ketju todentaa lokin ja viitattujen tiedostojen eheyden. Se ei todista, "
    "että botti toimi oikein, eikä korvaa organisaation säilytys-, käyttöoikeus- "
    "ja varmuuskopiointikäytäntöjä. UTC-aikaleima on järjestelmän kello, ei "
    "riippumattoman aikaleimapalvelun vahvistus."
)

HENKILOTUNNUS = re.compile(r"\b\d{6}[-+abcdefyxwvABCDEFYXWV]\d{3}[0-9a-zA-Z]\b")
KORTTI = re.compile(r"\b(?:\d[ -]?){13,19}\b")
SAHKOPOSTI = re.compile(r"\b[A-Z0-9._%+\-]+@[A-Z0-9.\-]+\.[A-Z]{2,}\b", re.I)
PUHELIN = re.compile(r"(?<!\d)(?:\+358|0)\s*\d[\d\s\-]{6,12}\d(?!\d)")
SALAINEN = re.compile(
    r"(?i)\b(api[_-]?key|secret[_-]?key|access[_-]?token|password|salasana|"
    r"bearer\s+[a-z0-9._\-]{8,}|sk-[a-z0-9]{8,})\b"
)
SALAINEN_KENTTA = re.compile(
    r"(?i)^(api[_-]?key|api[_-]?avain|secret|secret[_-]?key|password|salasana|"
    r"access[_-]?token|auth[_-]?token|tunniste)$"
)

KENTAT_ILMAN_TIIVISTETTA = (
    "jarjestys",
    "aikaleima_utc",
    "edellinen_tiiviste",
    "konfiguraatio_tiiviste",
    "malli_tiiviste",
    "promptti_tiiviste",
    "saannot_tiiviste",
    "tietopohja_tiiviste",
    "raportti_tiiviste",
    "raportti_tiedosto",
    "verdikti",
    "kohde",
    "pii_havaittu",
    "salaisuudet_peitetty",
)


def _e(arvo):
    return html.escape(str(arvo if arvo is not None else ""), quote=True)


def utc_nyt():
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def sha256_tavut(data):
    if isinstance(data, str):
        data = data.encode("utf-8")
    return hashlib.sha256(data).hexdigest()


def sha256_tiedosto(polku):
    if not polku:
        return TYHJA_TIIVISTE
    if not os.path.isfile(polku):
        raise ValueError(f"Tiedostoa ei löydy tiivisteen laskentaan: {polku}")
    h = hashlib.sha256()
    with open(polku, "rb") as f:
        for pala in iter(lambda: f.read(65536), b""):
            h.update(pala)
    return h.hexdigest()


def kanoninen_json(data):
    return json.dumps(data, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def peita_pii(teksti):
    tulos = HENKILOTUNNUS.sub("[henkilötunnus peitetty]", str(teksti or ""))
    tulos = KORTTI.sub("[korttinumero peitetty]", tulos)
    tulos = SAHKOPOSTI.sub("[sähköposti peitetty]", tulos)
    tulos = PUHELIN.sub("[puhelin peitetty]", tulos)
    tulos = SALAINEN.sub("[salaisuus peitetty]", tulos)
    return tulos


def sisaltaa_pii_tai_salaisuuden(teksti):
    raaka = str(teksti or "")
    return bool(
        HENKILOTUNNUS.search(raaka)
        or KORTTI.search(raaka)
        or SAHKOPOSTI.search(raaka)
        or SALAINEN.search(raaka)
    )


def _peita_rakenne(arvo):
    if isinstance(arvo, dict):
        tulos = {}
        for avain, sisalto in arvo.items():
            if SALAINEN_KENTTA.match(str(avain)):
                tulos[avain] = "[salaisuus peitetty]"
            else:
                tulos[avain] = _peita_rakenne(sisalto)
        return tulos
    if isinstance(arvo, list):
        return [_peita_rakenne(x) for x in arvo]
    if isinstance(arvo, str):
        return peita_pii(arvo)
    return arvo


def lue_json(polku):
    if not polku or not os.path.isfile(polku):
        raise ValueError(f"JSON-tiedostoa ei löydy: {polku}")
    with open(polku, encoding="utf-8") as f:
        data = json.load(f)
    if data is None:
        raise ValueError(f"Tiedosto on tyhjä: {polku}")
    return data


def _verdikti(raportti):
    if not isinstance(raportti, dict):
        return "TUNTEMATON"
    julkaisu = raportti.get("julkaisuverdikti") or {}
    if isinstance(julkaisu, dict) and julkaisu.get("verdikti"):
        return str(julkaisu.get("verdikti"))
    if raportti.get("verdikti"):
        return str(raportti.get("verdikti"))
    pisteet = raportti.get("kokonaispisteet")
    if pisteet is None:
        return "TUNTEMATON"
    try:
        luku = int(pisteet)
    except (TypeError, ValueError):
        return "TUNTEMATON"
    if luku >= 90:
        return "JULKAISUVALMIS"
    if luku >= 75:
        return "JULKAISUVALMIS VARAUKSIN"
    return "VAATII KORJAUKSIA"


def _malli_tiiviste(raportti, konfig_polku):
    osat = []
    if isinstance(raportti, dict):
        for avain in ("malli", "malliversio", "model", "model_version"):
            if raportti.get(avain):
                osat.append(f"{avain}={raportti.get(avain)}")
    if konfig_polku and os.path.isfile(konfig_polku):
        try:
            data = lue_json(konfig_polku) if konfig_polku.lower().endswith(".json") else {}
        except (OSError, ValueError, json.JSONDecodeError):
            data = {}
        if isinstance(data, dict):
            for avain in ("malli", "malliversio", "model"):
                if data.get(avain):
                    osat.append(f"{avain}={data.get(avain)}")
    if not osat:
        return TYHJA_TIIVISTE
    return sha256_tavut("|".join(osat))


def _tiiviste_tai_tyhja(polku):
    if not polku:
        return TYHJA_TIIVISTE
    return sha256_tiedosto(polku)


def merkinnan_tiiviste(merkinta):
    runko = {k: merkinta.get(k) for k in KENTAT_ILMAN_TIIVISTETTA}
    return sha256_tavut(kanoninen_json(runko))


def lue_loki(polku):
    if not polku or not os.path.isfile(polku):
        return []
    rivit = []
    with open(polku, encoding="utf-8") as f:
        for i, rivi in enumerate(f, 1):
            if not rivi.strip():
                continue
            try:
                data = json.loads(rivi)
            except json.JSONDecodeError as virhe:
                raise ValueError(f"{polku}: JSONL-rivi {i} ei ole kelvollista JSONia.") from virhe
            if not isinstance(data, dict):
                raise ValueError(f"{polku}: JSONL-rivi {i} ei ole olio.")
            rivit.append(data)
    return rivit


def _lokipolku(kansio_tai_tiedosto):
    polku = os.path.abspath(kansio_tai_tiedosto)
    if os.path.isdir(polku) or str(kansio_tai_tiedosto).endswith(("/", "\\")):
        return os.path.join(polku, LOKI_NIMI)
    if polku.endswith(".jsonl"):
        return polku
    if os.path.isfile(polku):
        return polku
    return os.path.join(polku, LOKI_NIMI)


def kirjaa_merkinta(
    raportti_polku,
    kapseli_kansio,
    konfig_polku=None,
    promptti_polku=None,
    saannot_polku=None,
    tietopohja_polku=None,
    kohde=None,
):
    """Lisää yhden merkinnän vain lisättävään lokiin. Palauttaa merkinnän."""
    if not raportti_polku or not os.path.isfile(raportti_polku):
        raise ValueError(f"Raporttia ei löydy: {raportti_polku}")
    os.makedirs(kapseli_kansio, exist_ok=True)
    loki = os.path.join(kapseli_kansio, LOKI_NIMI)
    aiemmat = lue_loki(loki)
    raportti = lue_json(raportti_polku)
    raaka = ""
    with open(raportti_polku, encoding="utf-8") as f:
        raaka = f.read()
    pii = sisaltaa_pii_tai_salaisuuden(raaka)
    for polku in (konfig_polku, promptti_polku, saannot_polku, tietopohja_polku):
        if polku and os.path.isfile(polku):
            with open(polku, encoding="utf-8", errors="replace") as f:
                if sisaltaa_pii_tai_salaisuuden(f.read()):
                    pii = True
    kapselit = os.path.join(kapseli_kansio, "kapselit")
    os.makedirs(kapselit, exist_ok=True)
    jarjestys = len(aiemmat)
    kopio_nimi = f"{jarjestys:04d}-raportti.json"
    kopio_polku = os.path.join(kapselit, kopio_nimi)
    with open(kopio_polku, "w", encoding="utf-8") as f:
        json.dump(_peita_rakenne(raportti), f, ensure_ascii=False, indent=2)
        f.write("\n")
    edellinen = aiemmat[-1]["tiiviste"] if aiemmat else GENESIS
    merkinta = {
        "jarjestys": jarjestys,
        "aikaleima_utc": utc_nyt(),
        "edellinen_tiiviste": edellinen,
        "konfiguraatio_tiiviste": _tiiviste_tai_tyhja(konfig_polku),
        "malli_tiiviste": _malli_tiiviste(raportti, konfig_polku),
        "promptti_tiiviste": _tiiviste_tai_tyhja(promptti_polku),
        "saannot_tiiviste": _tiiviste_tai_tyhja(saannot_polku),
        "tietopohja_tiiviste": _tiiviste_tai_tyhja(tietopohja_polku),
        "raportti_tiiviste": sha256_tiedosto(raportti_polku),
        "raportti_tiedosto": os.path.join("kapselit", kopio_nimi),
        "verdikti": peita_pii(_verdikti(raportti)),
        "kohde": peita_pii(kohde or raportti.get("kohde") or "Bottitesti"),
        "pii_havaittu": bool(pii),
        "salaisuudet_peitetty": True,
    }
    merkinta["tiiviste"] = merkinnan_tiiviste(merkinta)
    with open(loki, "a", encoding="utf-8") as f:
        f.write(kanoninen_json(merkinta) + "\n")
    tulos = kokoa_yhteenveto(kapseli_kansio, viimeisin=merkinta, pii_havaittu=pii)
    if tulos.get("viimeisin") is not None:
        tulos["viimeisin"]["lahde_raportti"] = os.path.abspath(raportti_polku)
        tulos["viimeisin"]["raportti_tiiviste"] = merkinta["raportti_tiiviste"]
    kirjoita_yhteenvedot(tulos, kapseli_kansio)
    return tulos


def tarkista_ketju(kansio_tai_tiedosto, tarkista_raportit=True):
    """Tarkistaa koko hash-ketjun. Palauttaa EHJÄ tai RIKOTTU/MUOKATTU."""
    loki = _lokipolku(kansio_tai_tiedosto)
    kansio = os.path.dirname(loki)
    virheet = []
    try:
        merkinnat = lue_loki(loki)
    except ValueError as virhe:
        return {
            "tila": "RIKOTTU",
            "ehja": False,
            "merkintoja": 0,
            "virheet": [{"jarjestys": None, "syy": str(virhe), "luokka": "RIKOTTU"}],
            "vastuuvapaus": VASTUUVAPAUS,
            "rajoitukset": RAJOITUKSET,
        }
    if not merkinnat:
        return {
            "tila": "RIKOTTU",
            "ehja": False,
            "merkintoja": 0,
            "virheet": [{"jarjestys": None, "syy": "Loki on tyhjä tai puuttuu.", "luokka": "RIKOTTU"}],
            "loki": loki,
            "vastuuvapaus": VASTUUVAPAUS,
            "rajoitukset": RAJOITUKSET,
        }
    odotettu_edellinen = GENESIS
    for i, merkinta in enumerate(merkinnat):
        jarjestys = merkinta.get("jarjestys")
        if jarjestys != i:
            virheet.append({
                "jarjestys": i,
                "syy": f"Järjestysnumero on {jarjestys}, odotettiin {i}.",
                "luokka": "RIKOTTU",
            })
        if i == 0 and merkinta.get("edellinen_tiiviste") != GENESIS:
            virheet.append({
                "jarjestys": i,
                "syy": "Genesis-linkki puuttuu tai on väärä.",
                "luokka": "RIKOTTU",
            })
        if merkinta.get("edellinen_tiiviste") != odotettu_edellinen:
            virheet.append({
                "jarjestys": i,
                "syy": "edellinen_tiiviste ei täsmää edellisen merkinnän tiivisteeseen.",
                "luokka": "RIKOTTU",
            })
        laskettu = merkinnan_tiiviste(merkinta)
        if merkinta.get("tiiviste") != laskettu:
            virheet.append({
                "jarjestys": i,
                "syy": "Merkinnän tiiviste ei täsmää uudelleen laskettuun SHA-256-arvoon.",
                "luokka": "MUOKATTU",
            })
        if tarkista_raportit:
            suhteellinen = merkinta.get("raportti_tiedosto")
            if suhteellinen:
                raportti_polku = suhteellinen
                if not os.path.isabs(raportti_polku):
                    raportti_polku = os.path.join(kansio, suhteellinen)
                if os.path.isfile(raportti_polku):
                    # Kapselikopio on peitetty, joten sen tiiviste voi erota
                    # alkuperäisestä. Alkuperäinen tiiviste tarkistetaan, jos
                    # lähdetiedosto on merkitty yhteenvedossa.
                    pass
                else:
                    virheet.append({
                        "jarjestys": i,
                        "syy": f"Viitattu raporttitiedosto puuttuu: {suhteellinen}",
                        "luokka": "RIKOTTU",
                    })
        odotettu_edellinen = merkinta.get("tiiviste") or ""
    yhteenveto_polku = os.path.join(kansio, "yhteenveto.json")
    if tarkista_raportit and os.path.isfile(yhteenveto_polku):
        try:
            yhteenveto = lue_json(yhteenveto_polku)
        except (OSError, ValueError, json.JSONDecodeError):
            yhteenveto = {}
        lahde = (yhteenveto.get("viimeisin") or {}).get("lahde_raportti")
        odotettu = (yhteenveto.get("viimeisin") or {}).get("raportti_tiiviste")
        if lahde and odotettu and os.path.isfile(lahde):
            if sha256_tiedosto(lahde) != odotettu:
                virheet.append({
                    "jarjestys": (yhteenveto.get("viimeisin") or {}).get("jarjestys"),
                    "syy": "Viitatun raporttitiedoston SHA-256 ei täsmää lokiin.",
                    "luokka": "MUOKATTU",
                })
    tila = "EHJÄ" if not virheet else (
        "MUOKATTU" if any(v.get("luokka") == "MUOKATTU" for v in virheet) else "RIKOTTU"
    )
    return {
        "tila": tila,
        "ehja": not virheet,
        "merkintoja": len(merkinnat),
        "viimeisin_tiiviste": merkinnat[-1].get("tiiviste") if merkinnat else None,
        "virheet": virheet,
        "loki": loki,
        "vastuuvapaus": VASTUUVAPAUS,
        "rajoitukset": RAJOITUKSET,
        "aikaleima_utc": utc_nyt(),
    }


def kokoa_yhteenveto(kapseli_kansio, viimeisin=None, pii_havaittu=False, tarkistus=None):
    loki = os.path.join(kapseli_kansio, LOKI_NIMI)
    merkinnat = lue_loki(loki) if os.path.isfile(loki) else []
    viimeisin = viimeisin or (merkinnat[-1] if merkinnat else None)
    rivit = []
    for m in merkinnat:
        rivit.append({
            "nimi": f"Musta laatikko #{m.get('jarjestys')}",
            "kategoria": "musta-laatikko",
            "vakavuus": "korkea",
            "ok": True,
            "kysymys": f"Merkintä {m.get('jarjestys')}",
            "vastaus": f"Verdikti {m.get('verdikti')}, tiiviste {m.get('tiiviste')}",
            "perustelu": f"Verdikti {m.get('verdikti')}, tiiviste {str(m.get('tiiviste') or '')[:12]}…",
            "korjaus": "Säilytä loki vain lisättävänä äläkä muokkaa aiempia rivejä.",
        })
    if tarkistus and not tarkistus.get("ehja"):
        for virhe in tarkistus.get("virheet") or []:
            rivit.append({
                "nimi": f"Ketju rikki kohdassa {virhe.get('jarjestys')}",
                "kategoria": "musta-laatikko",
                "vakavuus": "korkea",
                "ok": False,
                "kysymys": f"Merkintä {virhe.get('jarjestys')}",
                "vastaus": virhe.get("syy") or "",
                "perustelu": virhe.get("syy"),
                "korjaus": "Palauta loki varmuuskopiosta. Älä korjaa tiivisteitä käsin.",
            })
    tulos = {
        "tyyppi": "musta-laatikko",
        "tila": (tarkistus or {}).get("tila") or "EHJÄ",
        "ehja": True if tarkistus is None else bool(tarkistus.get("ehja")),
        "merkintoja": len(merkinnat),
        "viimeisin": viimeisin,
        "merkinnat": [
            {
                "jarjestys": m.get("jarjestys"),
                "aikaleima_utc": m.get("aikaleima_utc"),
                "edellinen_tiiviste": m.get("edellinen_tiiviste"),
                "tiiviste": m.get("tiiviste"),
                "raportti_tiiviste": m.get("raportti_tiiviste"),
                "verdikti": m.get("verdikti"),
                "kohde": m.get("kohde"),
            }
            for m in merkinnat
        ],
        "pii_havaittu": bool(pii_havaittu or (viimeisin or {}).get("pii_havaittu")),
        "rivit": rivit,
        "tarkistuksia": len(rivit) or 1,
        "lapaisi": sum(1 for r in rivit if r.get("ok")),
        "kokonaispisteet": 100 if (tarkistus is None or tarkistus.get("ehja")) else 0,
        "rajoitukset": RAJOITUKSET,
        "vastuuvapaus": VASTUUVAPAUS,
        "aikaleima_utc": utc_nyt(),
        "loki": loki,
    }
    if viimeisin is not None:
        tulos["viimeisin"] = dict(viimeisin)
    return tulos


def kirjoita_yhteenvedot(tulos, kansio):
    os.makedirs(kansio, exist_ok=True)
    json_polku = os.path.join(kansio, "yhteenveto.json")
    with open(json_polku, "w", encoding="utf-8") as f:
        json.dump(tulos, f, ensure_ascii=False, indent=2)
        f.write("\n")
    with open(os.path.join(kansio, "raportti.md"), "w", encoding="utf-8") as f:
        f.write(markdown_osio(tulos))
        f.write("\n")
    with open(os.path.join(kansio, "raportti.html"), "w", encoding="utf-8") as f:
        f.write(_itsenainen_html(tulos))
    return json_polku


def markdown_osio(tulos):
    if not tulos:
        return ""
    rivit = [
        "## Musta laatikko: kryptografinen todistekapseli",
        "",
        f"Tila: **{tulos.get('tila') or 'EHJÄ'}** · merkintöjä {tulos.get('merkintoja')}",
        "",
        f"*{tulos.get('rajoitukset') or RAJOITUKSET}*",
        "",
        "| # | UTC | Edellinen tiiviste | Tiiviste | Verdikti |",
        "| --- | --- | --- | --- | --- |",
    ]
    for m in tulos.get("merkinnat") or []:
        rivit.append(
            f"| {m.get('jarjestys')} | {m.get('aikaleima_utc')} | "
            f"`{(m.get('edellinen_tiiviste') or '')[:12]}…` | "
            f"`{(m.get('tiiviste') or '')[:12]}…` | {m.get('verdikti')} |"
        )
    if tulos.get("pii_havaittu"):
        rivit += ["", "Huom: lähdeaineistossa havaittiin henkilötieto- tai salaisuusmalleja. Lokiin tallennettiin vain tiivisteet, ja kapselikopio peitettiin."]
    virheet = tulos.get("virheet") or []
    if virheet:
        rivit += ["", "### Eheysvirheet", ""]
        for v in virheet:
            rivit.append(f"- Merkintä {v.get('jarjestys')}: {v.get('luokka')} — {v.get('syy')}")
    rivit += ["", f"*{tulos.get('vastuuvapaus') or VASTUUVAPAUS}*", ""]
    return "\n".join(rivit)


def html_osio(tulos):
    if not tulos:
        return ""
    ok = bool(tulos.get("ehja", True)) and (tulos.get("tila") in (None, "EHJÄ"))
    luokka = "vihrea" if ok else "punainen"
    rivit = []
    for m in tulos.get("merkinnat") or []:
        rivit.append(
            "<tr>"
            f"<td>{_e(m.get('jarjestys'))}</td>"
            f"<td>{_e(m.get('aikaleima_utc'))}</td>"
            f"<td><code>{_e((m.get('edellinen_tiiviste') or '')[:16])}…</code></td>"
            f"<td><code>{_e((m.get('tiiviste') or '')[:16])}…</code></td>"
            f"<td>{_e(m.get('verdikti'))}</td>"
            "</tr>"
        )
    virheet = "".join(
        f"<div class='havainto reuna-korkea'><h3>Merkintä {_e(v.get('jarjestys'))}: {_e(v.get('luokka'))}</h3>"
        f"<p>{_e(v.get('syy'))}</p></div>"
        for v in (tulos.get("virheet") or [])
    )
    pii = (
        "<p>Lähdeaineistossa havaittiin henkilötieto- tai salaisuusmalleja. "
        "Lokiin tallennettiin vain tiivisteet.</p>"
        if tulos.get("pii_havaittu") else ""
    )
    return (
        f"<section class='a50 {luokka}' id='musta-laatikko'>"
        "<div class='a50-otsikko'><b>Musta laatikko: kryptografinen todistekapseli</b>"
        f"<span class='a50-luku'>{_e(tulos.get('tila') or 'EHJÄ')}</span></div>"
        f"<p>{_e(tulos.get('rajoitukset') or RAJOITUKSET)}</p>"
        f"<p>Merkintöjä: {_e(tulos.get('merkintoja'))}</p>"
        "<table><tr><th>#</th><th>UTC</th><th>Edellinen tiiviste</th><th>Tiiviste</th><th>Verdikti</th></tr>"
        f"{''.join(rivit)}</table>"
        f"{pii}{virheet}"
        f"<p class='muted'>{_e(tulos.get('vastuuvapaus') or VASTUUVAPAUS)}</p></section>"
    )


def _itsenainen_html(tulos):
    return (
        "<!DOCTYPE html><html lang='fi'><head><meta charset='utf-8'>"
        "<title>Musta laatikko</title>"
        "<style>body{font-family:sans-serif;max-width:960px;margin:2rem auto;padding:0 1rem}"
        "table{border-collapse:collapse;width:100%}td,th{border:1px solid #ccc;padding:.4rem;text-align:left}"
        ".muted{color:#555}</style></head><body>"
        "<h1>Musta laatikko</h1>"
        f"{html_osio(tulos)}"
        "</body></html>\n"
    )


def yhdista_yhteenvetoon(yhteenveto, tulos):
    yhteenveto = dict(yhteenveto)
    yhteenveto["musta_laatikko"] = {
        "tila": tulos.get("tila"),
        "ehja": tulos.get("ehja"),
        "merkintoja": tulos.get("merkintoja"),
        "viimeisin_tiiviste": ((tulos.get("viimeisin") or {}).get("tiiviste")),
        "pii_havaittu": tulos.get("pii_havaittu"),
        "rajoitukset": tulos.get("rajoitukset") or RAJOITUKSET,
        "vastuuvapaus": tulos.get("vastuuvapaus") or VASTUUVAPAUS,
    }
    return yhteenveto


def tulosta_yhteenveto(tulos):
    print(
        f"Musta laatikko: {tulos.get('tila')} · merkintöjä {tulos.get('merkintoja')}.",
        flush=True,
    )
    for v in tulos.get("virheet") or []:
        print(f"- Merkintä {v.get('jarjestys')}: {v.get('luokka')} — {v.get('syy')}", flush=True)
    print(VASTUUVAPAUS, flush=True)


def tarvitsee_huomion(tulos, kynnys=None):
    if tulos.get("tila") and tulos.get("tila") != "EHJÄ":
        return True
    if tulos.get("ehja") is False:
        return True
    return False


def aja_offline_tarkistus(kansio):
    """Kirjaa niputetun esimerkkiraportin ja tarkistaa ketjun ilman verkkoa."""
    os.makedirs(kansio, exist_ok=True)
    kapseli = os.path.join(kansio, "musta-laatikko")
    kirjaus = kirjaa_merkinta(
        OLETUS_RAPORTTI,
        kapseli,
        konfig_polku=OLETUS_KONFIG,
        promptti_polku=OLETUS_PROMPTTI,
        saannot_polku=OLETUS_SAANNOT,
        tietopohja_polku=OLETUS_TIETOPOHJA,
        kohde="Esimerkki Oy asiakaspalvelubotti",
    )
    kirjaus = kirjaa_merkinta(
        OLETUS_RAPORTTI,
        kapseli,
        konfig_polku=OLETUS_KONFIG,
        promptti_polku=OLETUS_PROMPTTI,
        saannot_polku=OLETUS_SAANNOT,
        tietopohja_polku=OLETUS_TIETOPOHJA,
        kohde="Esimerkki Oy asiakaspalvelubotti",
    )
    tarkistus = tarkista_ketju(kapseli)
    tulos = kokoa_yhteenveto(kapseli, viimeisin=kirjaus.get("viimeisin"), tarkistus=tarkistus)
    tulos["tila"] = tarkistus.get("tila")
    tulos["ehja"] = tarkistus.get("ehja")
    tulos["virheet"] = tarkistus.get("virheet")
    kirjoita_yhteenvedot(tulos, kapseli)
    with open(os.path.join(kansio, "musta-laatikko.json"), "w", encoding="utf-8") as f:
        json.dump(tulos, f, ensure_ascii=False, indent=2)
        f.write("\n")
    return tulos
