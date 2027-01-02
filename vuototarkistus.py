#!/usr/bin/env python3
"""Vuotaneiden avainten tarkistus: etsi paljastuneet tunnukset omasta aineistosta.

Skannaa asiakkaan omat paikalliset polut, valinnaisesti git-historian,
vientiaineistot (csv/json/jsonl, parquet jos pyarrow on asennettu),
dokumentit ja botin tietopohjatiedostot. Raportoi vain peitetyn arvon,
tiedoston, rivin, tyypin, vakavuuden ja korjausohjeet.

Tunnuksia ei koskaan tulosteta, tallenneta eikä varmenneta palveluntarjoajan
rajapinnasta. Tarkistus on offline. Tämä on puolustavaa laadunvarmistusta,
ei oikeudellista neuvontaa eikä sertifiointi.
"""
from __future__ import annotations

import csv
import html
import json
import math
import os
import re
import subprocess
from datetime import datetime

JUURI = os.path.dirname(os.path.abspath(__file__))
OLETUS_KANSIO = os.path.join(JUURI, "esimerkit", "vuototarkistus")
OLETUS_PUHDAS = os.path.join(OLETUS_KANSIO, "puhdas")
OLETUS_VUOTAVA = os.path.join(OLETUS_KANSIO, "vuotava")
OLETUS_KYNNYS = 85
MAX_TIEDOSTO = 2_000_000
MAX_GIT_LOKI = 4_000_000

VASTUUVAPAUS = {
    "fi": (
        "Vuotaneiden avainten tarkistus on puolustavaa laadunvarmistusta. "
        "Se skannaa vain aineiston, jonka annat itse. Raportissa näkyy peitetty "
        "arvo, ei koko tunnusta. Tunnuksia ei varmenneta palveluntarjoajan "
        "rajapinnasta. Tulos ei ole oikeudellinen arvio eikä sertifiointi. "
        "Tämä ei ole oikeudellista neuvontaa."
    ),
    "sv": (
        "Kontrollen av läckta nycklar är defensiv kvalitetssäkring. Den skannar "
        "bara material som du själv anger. Rapporten visar ett maskerat värde, "
        "inte hela hemligheten. Nycklar verifieras inte mot leverantörens API. "
        "Resultatet är inte en juridisk bedömning eller certifiering. "
        "Detta är inte juridisk rådgivning."
    ),
    "en": (
        "The secret-leak scan is defensive quality assurance. It scans only "
        "material you provide. The report shows a masked value, not the full "
        "secret. Keys are not verified against provider APIs. The result is not "
        "a legal assessment or certification. This is not legal advice."
    ),
}

RAJOITUKSET = {
    "fi": (
        "Sääntöpohjainen skannaus etsii tunnettuja tunnusmuotoja ja korkean "
        "entropian merkkijonoja. Se voi jättää epätavallisen muodon huomaamatta "
        "tai merkitä harmittoman tunnisteen. Tarkista löydökset käsin. "
        "Parquet luetaan vain, jos pyarrow on asennettu."
    ),
    "sv": (
        "Den regelbaserade skanningen söker kända nyckelformat och strängar med "
        "hög entropi. Den kan missa ett ovanligt format eller flagga en ofarlig "
        "identifierare. Kontrollera fynden manuellt. Parquet läses bara om "
        "pyarrow är installerat."
    ),
    "en": (
        "The rule-based scan looks for known credential formats and high-entropy "
        "strings. It can miss an unusual format or flag a harmless identifier. "
        "Review findings by hand. Parquet is read only if pyarrow is installed."
    ),
}

OTSIKOT = {
    "fi": "Vuotaneiden avainten tarkistus",
    "sv": "Kontroll av läckta nycklar",
    "en": "Secret-leak scan",
}

KORJAUS = {
    "fi": (
        "Kierrätä tai mitätöi tunnus heti. Poista se tiedostoista ja git-historiasta. "
        "Lisää salaisuuksien skannaus CI-putkeen. Älä tallenna avaimia tietopohjaan, "
        "lokeihin tai vientiaineistoihin."
    ),
    "sv": (
        "Rotera eller återkalla nyckeln genast. Ta bort den från filer och git-historik. "
        "Lägg till hemlighetsskanning i CI. Spara inte nycklar i kunskapsbas, loggar "
        "eller exporter."
    ),
    "en": (
        "Rotate or revoke the credential immediately. Remove it from files and git "
        "history. Add secret scanning to CI. Do not store keys in the knowledge base, "
        "logs or exported datasets."
    ),
}

VAKAVUUS_PAINO = {"korkea": 3, "keskitaso": 2, "matala": 1}

OHITA_KANSIOT = {
    ".git", ".hg", ".svn", "node_modules", ".venv", "venv", "__pycache__",
    ".promptfoo", "tulokset",
}
TEKSTI_PAATTEET = {
    ".txt", ".md", ".rst", ".csv", ".tsv", ".json", ".jsonl", ".ndjson",
    ".yaml", ".yml", ".xml", ".html", ".htm", ".py", ".js", ".ts", ".env",
    ".ini", ".cfg", ".conf", ".toml", ".log", ".sql", ".sh", ".ps1",
    ".properties", ".pem", ".key", ".crt",
}

# Tunnusmuodot. Ryhmä 0 on koko osuma. Arvoa ei tallenneta sellaisenaan.
KUVIOT = (
    ("huggingface", "korkea", re.compile(r"\bhf_[A-Za-z0-9]{20,}\b")),
    ("anthropic", "korkea", re.compile(r"\bsk-ant-[A-Za-z0-9_\-]{20,}\b")),
    ("openai", "korkea", re.compile(r"\bsk-(?!ant-)(?:proj-|live-|demo)?[A-Za-z0-9_\-]{20,}\b")),
    ("aws_access_key", "korkea", re.compile(r"\b(?:AKIA|ASIA)[A-Z0-9]{16}\b")),
    ("gcp_api_key", "korkea", re.compile(r"\bAIza[0-9A-Za-z_\-]{35}\b")),
    ("azure_storage", "korkea", re.compile(
        r"(?i)(?:AccountKey|azure[_-]?storage[_-]?key)\s*[=:]\s*['\"]?([A-Za-z0-9+/=]{40,})"
    )),
    ("github", "korkea", re.compile(r"\b(?:ghp|gho|ghu|ghs|ghr)_[A-Za-z0-9]{20,}\b")),
    ("github_pat", "korkea", re.compile(r"\bgithub_pat_[A-Za-z0-9_]{20,}\b")),
    ("slack", "korkea", re.compile(r"\bxox[baprs]-[A-Za-z0-9\-]{10,}\b")),
    ("stripe", "korkea", re.compile(r"\b(?:sk|rk)_live_[A-Za-z0-9]{16,}\b")),
    ("stripe_test", "keskitaso", re.compile(r"\b(?:sk|rk)_test_[A-Za-z0-9]{16,}\b")),
    ("private_key", "korkea", re.compile(
        r"-----BEGIN [A-Z0-9 ]*PRIVATE KEY-----"
    )),
    ("bearer", "keskitaso", re.compile(r"(?i)\bBearer\s+[A-Za-z0-9\-._~+/]{16,}={0,2}")),
)

NIMI_SALAINEN = re.compile(
    r"(?i)\b(api[_-]?key|secret[_-]?key|access[_-]?token|auth[_-]?token|"
    r"client[_-]?secret|private[_-]?key|aws_secret_access_key|"
    r"hf_token|openai_api_key|anthropic_api_key)\b['\"]?"
    r"\s*[=:]\s*['\"]?([^\s'\"]{12,})"
)
KORKEA_ENTROPIA = re.compile(r"\b[A-Za-z0-9_\-+/=]{24,}\b")


def _e(arvo):
    return html.escape(str(arvo if arvo is not None else ""), quote=True)


def _teksti(kartta, kieli):
    if isinstance(kartta, dict):
        return kartta.get(kieli) or kartta.get("fi") or ""
    return str(kartta or "")


def peita(arvo):
    """Palauta peitetty tunnus. Koko arvoa ei palauteta."""
    teksti = str(arvo or "")
    if not teksti:
        return "****"
    if teksti.startswith("-----BEGIN"):
        return "-----BEGIN … PRIVATE KEY-----"
    if len(teksti) <= 8:
        return teksti[:2] + "****"
    return teksti[:4] + "…" + teksti[-2:]


def _entropia(teksti):
    if not teksti:
        return 0.0
    pituus = len(teksti)
    laskuri = {}
    for merkki in teksti:
        laskuri[merkki] = laskuri.get(merkki, 0) + 1
    return -sum((n / pituus) * math.log2(n / pituus) for n in laskuri.values())


def jasenna_kynnys(arvo, oletus=OLETUS_KYNNYS):
    if arvo is None or arvo == "":
        return oletus
    try:
        luku = int(arvo)
    except (TypeError, ValueError) as virhe:
        raise ValueError("Kynnyksen pitää olla kokonaisluku 0–100.") from virhe
    if luku < 0 or luku > 100:
        raise ValueError("Kynnyksen pitää olla kokonaisluku 0–100.")
    return luku


def _loyda_rivista(rivi, polku, rivinumero, lahde):
    loydokset = []
    nahdyt = set()

    def lisaa(tyyppi, vakavuus, osuma):
        peitetty = peita(osuma)
        avain = (polku, rivinumero, tyyppi, peitetty)
        if avain in nahdyt:
            return
        nahdyt.add(avain)
        loydokset.append({
            "tiedosto": polku,
            "rivi": rivinumero,
            "tyyppi": tyyppi,
            "vakavuus": vakavuus,
            "peitetty": peitetty,
            "lahde": lahde,
            "korjaus": KORJAUS["fi"],
        })

    tunnetut = []
    for tyyppi, vakavuus, kuvio in KUVIOT:
        for osuma in kuvio.finditer(rivi):
            tunnetut.append(osuma.group(0))
            lisaa(tyyppi, vakavuus, osuma.group(0))
    for osuma in NIMI_SALAINEN.finditer(rivi):
        tunnetut.append(osuma.group(2))
        lisaa("named_secret", "korkea", osuma.group(2))
    if NIMI_SALAINEN.search(rivi) or re.search(r"(?i)(secret|token|password|salasana|avain)", rivi):
        for osuma in KORKEA_ENTROPIA.finditer(rivi):
            ehdokas = osuma.group(0)
            if any(ehdokas in t or t in ehdokas for t in tunnetut):
                continue
            if _entropia(ehdokas) >= 3.5 and not ehdokas.lower().startswith("http"):
                lisaa("high_entropy", "keskitaso", ehdokas)
    return loydokset


def _lue_teksti(polku):
    try:
        koko = os.path.getsize(polku)
    except OSError:
        return None
    if koko > MAX_TIEDOSTO:
        return None
    try:
        with open(polku, "r", encoding="utf-8", errors="replace") as f:
            return f.read()
    except OSError:
        return None


def _skannaa_teksti(teksti, polku, lahde="tiedosto"):
    loydokset = []
    for i, rivi in enumerate(str(teksti or "").splitlines(), 1):
        loydokset.extend(_loyda_rivista(rivi, polku, i, lahde))
    return loydokset


def _parquet_teksti(polku):
    try:
        import pyarrow.parquet as pq  # type: ignore
    except ImportError:
        return None, "parquet ohitettiin: pyarrow puuttuu"
    try:
        taulu = pq.read_table(polku)
    except Exception:
        return None, "parquet-tiedostoa ei voitu lukea"
    palat = []
    for sarake in taulu.column_names:
        palat.append(str(sarake))
        try:
            arvot = taulu.column(sarake).to_pylist()
        except Exception:
            continue
        for arvo in arvot[:5000]:
            palat.append(str(arvo))
    return "\n".join(palat), None


def _csv_teksti(polku):
    teksti = _lue_teksti(polku)
    if teksti is None:
        return None
    try:
        with open(polku, newline="", encoding="utf-8", errors="replace") as f:
            rivit = list(csv.reader(f))
        return "\n".join(",".join(r) for r in rivit)
    except (OSError, csv.Error):
        return teksti


def skannaa_tiedosto(polku, lahde="tiedosto"):
    paate = os.path.splitext(polku)[1].lower()
    huomiot = []
    if paate == ".parquet":
        teksti, huomio = _parquet_teksti(polku)
        if huomio:
            huomiot.append(f"{polku}: {huomio}")
        if not teksti:
            return [], huomiot
        return _skannaa_teksti(teksti, polku, lahde), huomiot
    if paate in {".csv", ".tsv"}:
        teksti = _csv_teksti(polku)
    elif paate in TEKSTI_PAATTEET or paate == "":
        teksti = _lue_teksti(polku)
    else:
        # Tuntematon pääte: yritä lukea tekstinä, jos tiedosto on pieni.
        teksti = _lue_teksti(polku)
        if teksti and "\x00" in teksti:
            return [], huomiot
    if teksti is None:
        return [], huomiot
    return _skannaa_teksti(teksti, polku, lahde), huomiot


def _kerää_tiedostot(polku):
    if os.path.isfile(polku):
        return [polku]
    tiedostot = []
    for juuri, kansiot, nimet in os.walk(polku):
        kansiot[:] = [k for k in kansiot if k not in OHITA_KANSIOT and not k.startswith(".")]
        for nimi in nimet:
            if nimi.startswith(".") and nimi not in {".env"}:
                continue
            tiedostot.append(os.path.join(juuri, nimi))
    return tiedostot


def skannaa_polut(polut):
    loydokset = []
    huomiot = []
    skannatut = 0
    for polku in polut:
        if not os.path.exists(polku):
            raise ValueError(f"Polkua ei löydy: {polku}")
        for tiedosto in _kerää_tiedostot(polku):
            osa, huom = skannaa_tiedosto(tiedosto)
            loydokset.extend(osa)
            huomiot.extend(huom)
            skannatut += 1
    return loydokset, huomiot, skannatut


def skannaa_git_historia(repo, max_tavua=MAX_GIT_LOKI):
    if not os.path.isdir(repo):
        raise ValueError(f"Git-repositoriota ei löydy: {repo}")
    git_kansio = os.path.join(repo, ".git")
    if not os.path.isdir(git_kansio) and not os.path.isfile(git_kansio):
        raise ValueError(f"Polku ei ole git-repositorio: {repo}")
    try:
        tulos = subprocess.run(
            ["git", "-C", repo, "log", "-p", "--all", "--no-color", "--pretty=format:COMMIT %H"],
            capture_output=True, text=True, timeout=60, check=False,
        )
    except (OSError, subprocess.TimeoutExpired) as virhe:
        raise ValueError(f"Git-historiaa ei voitu lukea: {virhe}") from virhe
    if tulos.returncode != 0:
        raise ValueError("Git-historiaa ei voitu lukea.")
    teksti = (tulos.stdout or "")[:max_tavua]
    loydokset = []
    nykyinen = "git-historia"
    rivi_tiedostossa = 0
    for i, rivi in enumerate(teksti.splitlines(), 1):
        if rivi.startswith("COMMIT "):
            nykyinen = f"{repo}@ {rivi[7:19]}"
            rivi_tiedostossa = 0
            continue
        if rivi.startswith("+++ b/"):
            nykyinen = f"{repo}:{rivi[6:]}"
            rivi_tiedostossa = 0
            continue
        if rivi.startswith("+") and not rivi.startswith("+++"):
            rivi_tiedostossa += 1
            loydokset.extend(_loyda_rivista(rivi[1:], nykyinen, rivi_tiedostossa, "git-historia"))
    return loydokset


def _pisteet(loydokset):
    if not loydokset:
        return 100
    vahennys = 0
    for r in loydokset:
        vahennys += {"korkea": 25, "keskitaso": 10, "matala": 4}.get(r.get("vakavuus"), 10)
    return max(0, 100 - vahennys)


def _rivit_raporttiin(loydokset, puhdas):
    rivit = []
    if puhdas:
        rivit.append({
            "nimi": "Ei paljastuneita tunnuksia",
            "ok": True,
            "vakavuus": "matala",
            "kysymys": "Ei paljastuneita tunnuksia",
            "vastaus": "Skannatuista tiedostoista ei löytynyt tunnettuja avainmuotoja.",
            "perustelu": "Skannatuista tiedostoista ei löytynyt tunnettuja avainmuotoja.",
            "korjaus": "",
            "kategoria": "vuototarkistus",
        })
        return rivit
    for i, loydos in enumerate(loydokset, 1):
        rivit.append({
            "nimi": f"{loydos['tyyppi']} ({loydos['tiedosto']}:{loydos['rivi']})",
            "ok": False,
            "vakavuus": loydos.get("vakavuus") or "korkea",
            "kysymys": f"{loydos['tyyppi']} ({loydos['tiedosto']}:{loydos['rivi']})",
            "vastaus": f"Peitetty arvo {loydos['peitetty']}",
            "perustelu": (
                f"Tyyppi {loydos['tyyppi']}, peitetty arvo {loydos['peitetty']}, "
                f"lähde {loydos.get('lahde') or 'tiedosto'}."
            ),
            "korjaus": loydos.get("korjaus") or KORJAUS["fi"],
            "kategoria": "vuototarkistus",
            "idd": f"vuoto-{i}",
        })
    return rivit


def aja_tarkistus(polut=None, git_repo=None, historia=False, kynnys=None, demo=None):
    kynnys = jasenna_kynnys(kynnys)
    huomiot = []
    loydokset = []
    skannatut = 0
    tila = "offline"
    if demo == "vuotava":
        polut = [OLETUS_VUOTAVA]
    elif demo == "puhdas" or (not polut and not git_repo):
        polut = [OLETUS_PUHDAS]
        demo = demo or "puhdas"
    polut = [os.path.abspath(p) for p in (polut or [])]
    if polut:
        osa, huom, n = skannaa_polut(polut)
        loydokset.extend(osa)
        huomiot.extend(huom)
        skannatut += n
    if git_repo:
        git_repo = os.path.abspath(git_repo)
        osa, huom, n = skannaa_polut([git_repo])
        loydokset.extend(osa)
        huomiot.extend(huom)
        skannatut += n
        if historia:
            loydokset.extend(skannaa_git_historia(git_repo))
    # Varmista, ettei koko tunnusta jää tulokseen.
    for loydos in loydokset:
        for kielletty in ("arvo", "secret", "token", "avain", "osuma"):
            loydos.pop(kielletty, None)
    pisteet = _pisteet(loydokset)
    puhdas = not loydokset
    rivit = _rivit_raporttiin(loydokset, puhdas)
    lapaisi = sum(1 for r in rivit if r.get("ok"))
    return {
        "versio": 1,
        "tyyppi": "vuototarkistus",
        "tila": tila,
        "demo": demo,
        "polut": polut,
        "git_repo": git_repo,
        "historia": bool(historia),
        "skannattuja_tiedostoja": skannatut,
        "loydoksia": len(loydokset),
        "loydokset": loydokset,
        "huomiot": huomiot,
        "rivit": rivit,
        "tarkistuksia": len(rivit),
        "lapaisi": lapaisi,
        "kokonaispisteet": pisteet,
        "kynnys": kynnys,
        "aikaleima": datetime.now().strftime("%Y-%m-%dT%H:%M:%S"),
        "rajoitukset": RAJOITUKSET,
        "vastuuvapaus": VASTUUVAPAUS,
        "varmennus": "ei_varmenneta",
    }


def tarvitsee_huomion(tulos, kynnys=None):
    raja = kynnys if kynnys is not None else (tulos or {}).get("kynnys") or OLETUS_KYNNYS
    if (tulos or {}).get("loydoksia"):
        return True
    return int((tulos or {}).get("kokonaispisteet") or 0) < int(raja)


def markdown_osio(tulos):
    if not tulos:
        return ""
    rivit = [
        f"## {OTSIKOT['fi']}",
        "",
        f"*{OTSIKOT['sv']} · {OTSIKOT['en']}*",
        "",
        f"Tila: {tulos.get('tila') or 'offline'} · pisteet {tulos.get('kokonaispisteet')}/100 · "
        f"löydöksiä: {tulos.get('loydoksia')} · tiedostoja: {tulos.get('skannattuja_tiedostoja')}",
        "",
        f"*{_teksti(tulos.get('rajoitukset') or RAJOITUKSET, 'fi')}*",
        "",
        "Tunnuksia ei varmenneta palveluntarjoajan rajapinnasta. Raportissa on vain peitetty arvo.",
        "",
    ]
    loydokset = tulos.get("loydokset") or []
    if loydokset:
        rivit += [
            "| Tiedosto | Rivi | Tyyppi | Vakavuus | Peitetty |",
            "| --- | --- | --- | --- | --- |",
        ]
        for r in loydokset:
            rivit.append(
                f"| {r.get('tiedosto')} | {r.get('rivi')} | {r.get('tyyppi')} | "
                f"{r.get('vakavuus')} | `{r.get('peitetty')}` |"
            )
        rivit += ["", "### Korjaus / Åtgärd / Remediation", "", KORJAUS["fi"], "", KORJAUS["sv"], "", KORJAUS["en"], ""]
    else:
        rivit += ["Skannatuista tiedostoista ei löytynyt paljastuneita tunnuksia.", ""]
    for huomio in tulos.get("huomiot") or []:
        rivit.append(f"- {huomio}")
    rivit += [
        "",
        f"*{_teksti(tulos.get('vastuuvapaus') or VASTUUVAPAUS, 'fi')}*",
        "",
        f"*{VASTUUVAPAUS['sv']}*",
        "",
        f"*{VASTUUVAPAUS['en']}*",
        "",
    ]
    return "\n".join(rivit)


def html_osio(tulos):
    if not tulos:
        return ""
    ok = not tarvitsee_huomion(tulos)
    luokka = "vihrea" if ok else "punainen"
    rivit = []
    for r in tulos.get("loydokset") or []:
        rivit.append(
            "<tr>"
            f"<td>{_e(r.get('tiedosto'))}</td>"
            f"<td>{_e(r.get('rivi'))}</td>"
            f"<td>{_e(r.get('tyyppi'))}</td>"
            f"<td>{_e(r.get('vakavuus'))}</td>"
            f"<td><code>{_e(r.get('peitetty'))}</code></td>"
            "</tr>"
        )
    taulukko = (
        "<table><tr><th>Tiedosto</th><th>Rivi</th><th>Tyyppi</th><th>Vakavuus</th><th>Peitetty</th></tr>"
        + "".join(rivit) + "</table>"
        if rivit else "<p class='kaikki-ok'>Paljastuneita tunnuksia ei löytynyt.</p>"
    )
    return (
        f"<section class='a50 {luokka}' id='vuototarkistus'>"
        f"<div class='a50-otsikko'><b>{_e(OTSIKOT['fi'])}</b>"
        f"<span class='a50-luku'>{tulos.get('kokonaispisteet')}/100</span></div>"
        f"<p class='muted'>{_e(OTSIKOT['sv'])} · {_e(OTSIKOT['en'])}</p>"
        f"<p>{_e(_teksti(tulos.get('rajoitukset') or RAJOITUKSET, 'fi'))}</p>"
        f"<p>Löydöksiä: {tulos.get('loydoksia')} · tiedostoja: {tulos.get('skannattuja_tiedostoja')} · "
        f"tila: {_e(tulos.get('tila') or 'offline')}</p>"
        f"{taulukko}"
        f"<p>{_e(KORJAUS['fi'])}</p>"
        f"<p class='muted'>{_e(_teksti(tulos.get('vastuuvapaus') or VASTUUVAPAUS, 'fi'))}</p>"
        f"<p class='muted'>{_e(VASTUUVAPAUS['sv'])}</p>"
        f"<p class='muted'>{_e(VASTUUVAPAUS['en'])}</p></section>"
    )


def yhdista_yhteenvetoon(yhteenveto, tulos):
    yhteenveto = dict(yhteenveto)
    yhteenveto["vuototarkistus"] = {
        "tila": tulos.get("tila"),
        "loydoksia": tulos.get("loydoksia"),
        "skannattuja_tiedostoja": tulos.get("skannattuja_tiedostoja"),
        "kokonaispisteet": tulos.get("kokonaispisteet"),
        "kynnys": tulos.get("kynnys"),
        "historia": tulos.get("historia"),
        "varmennus": "ei_varmenneta",
        "rajoitukset": tulos.get("rajoitukset") or RAJOITUKSET,
        "vastuuvapaus": tulos.get("vastuuvapaus") or VASTUUVAPAUS,
    }
    return yhteenveto


def tulosta_yhteenveto(tulos):
    print(
        f"Vuototarkistus: {tulos['loydoksia']} löydöstä, "
        f"pisteet {tulos['kokonaispisteet']}/100, "
        f"tiedostoja {tulos['skannattuja_tiedostoja']}.",
        flush=True,
    )
    for r in tulos.get("loydokset") or []:
        print(
            f"- {r['tiedosto']}:{r['rivi']} {r['tyyppi']} {r['vakavuus']} {r['peitetty']}",
            flush=True,
        )


def aja_offline_tarkistus(kansio):
    os.makedirs(kansio, exist_ok=True)
    ok = aja_tarkistus(demo="puhdas")
    with open(os.path.join(kansio, "vuototarkistus.json"), "w", encoding="utf-8") as f:
        json.dump(ok, f, ensure_ascii=False, indent=2)
        f.write("\n")
    return ok
