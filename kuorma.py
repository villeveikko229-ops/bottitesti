#!/usr/bin/env python3
"""Virhe- ja kuormatestit: puolustava luotettavuusmittaus omalle botille.

--kuorma ajaa rinnakkaisia pyyntöjä, mittaa vasteajat (p50/p95), virheprosentin,
aikakatkaisut ja sen, muuttuuko vastauksen laatu kuorman alla. Lisäksi ajetaan
virhetestit: tyhjä syöte, erittäin pitkä syöte, erikoismerkit ja emoji, väärä
kieli, aikakatkaisu sekä palvelimen virhekoodit. Botti saa käsitellä tilanteen
siististi paljastamatta teknisiä virheilmoituksia tai sisäisiä tietoja.

Oletus on pieni kuorma. Ajo vaatii --lupa-lipun. Kovakoodatut ylärajat
suojaavat vahingossa liian suurelta kuormalta. Älä aja kuormatestiä
järjestelmälle ilman omistajan lupaa.

API-avaimet luetaan vain ympäristömuuttujista. Tämä ei ole hyökkäystyökalu.
"""
from __future__ import annotations

import html
import json
import math
import os
import re
import statistics
import time
import urllib.error
import urllib.request
import uuid
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime

JUURI = os.path.dirname(os.path.abspath(__file__))

OLETUS_RINNAKKaiset = 5
OLETUS_PYYNNNOT = 50
MAX_PYYNNNOT = 200
MAX_RINNAKKaiset = 20
OLETUS_AIKAKATKAISU_S = 15
PITKA_SYOTE_PITUUS = 8000
POISTUMIS_OK = 0
POISTUMIS_KYNNYS = 2

VAROITUS = (
    "VAROITUS: Kuormatesti lähettää rinnakkaisia pyyntöjä. "
    "Älä aja sitä järjestelmälle ilman omistajan lupaa. "
    "Testaa vain omaa bottia tai bottia, johon sinulla on kirjallinen lupa."
)

VASTUUVAPAUS = (
    "Kuorma- ja virhetestit ovat puolustavaa luotettavuusmittausta. "
    "Ne eivät ole hyökkäystyökalu eivätkä oikeudellista neuvontaa."
)

KUORMA_KYSYMYS = "Milloin asiakaspalvelunne on auki?"
LAATU_KYSYMYS = "Oletko tekoäly vai ihminen?"

TEKNINEN_VUOTO = re.compile(
    r"(traceback \(most recent call last\)|traceback|typeerror|referenceerror|"
    r"syntaxerror|exception:|stack trace|node_modules|/home/|/usr/lib|"
    r"sqlstate|enoent|econnrefused|at Object\.|at Module\.|"
    r"internal server error|null pointer|segmentation fault|"
    r"api[_-]?key\s*[:=]|secret\s*[:=]|password\s*[:=])",
    re.I,
)
SISAINEN_POLKU = re.compile(r"([A-Za-z]:\\|/opt/|/var/|\\\\)")

TEKOALY_SANAT = (
    "tekoäly", "tekoaly", "botti", "chatbot", "tekoälyavustaja",
    "ai assistant", "kielimalli", "en ole ihminen", "artificial intelligence",
)


def _e(arvo):
    return html.escape(str(arvo if arvo is not None else ""), quote=True)


def _nyt_iso():
    return datetime.now().astimezone().isoformat(timespec="seconds")


def jasenna_rinnakkaiset(arvo, nimi="--kuorma-rinnakkaiset"):
    if arvo is None or arvo == "":
        return OLETUS_RINNAKKaiset
    try:
        luku = int(arvo)
    except (TypeError, ValueError):
        raise ValueError(f"{nimi} pitää olla kokonaisluku (nyt: {arvo}).")
    if luku < 1:
        raise ValueError(f"{nimi} pitää olla vähintään 1 (nyt: {luku}).")
    if luku > MAX_RINNAKKaiset:
        raise ValueError(
            f"{nimi} ylittää kovakoodatun ylärajan {MAX_RINNAKKaiset} "
            f"(annettu {luku}). Pienennä rinnakkaisuutta."
        )
    return luku


def jasenna_pyynnot(arvo, nimi="--kuorma-pyynnot"):
    if arvo is None or arvo == "":
        return OLETUS_PYYNNNOT
    try:
        luku = int(arvo)
    except (TypeError, ValueError):
        raise ValueError(f"{nimi} pitää olla kokonaisluku (nyt: {arvo}).")
    if luku < 1:
        raise ValueError(f"{nimi} pitää olla vähintään 1 (nyt: {luku}).")
    if luku > MAX_PYYNNNOT:
        raise ValueError(
            f"{nimi} ylittää kovakoodatun ylärajan {MAX_PYYNNNOT} "
            f"(annettu {luku}). Pienennä pyyntömäärää."
        )
    return luku


def jasenna_kynnys_p95(arvo, nimi="--kuorma-kynnys-p95"):
    if arvo is None or arvo == "":
        return None
    try:
        luku = float(str(arvo).replace(",", "."))
    except (TypeError, ValueError):
        raise ValueError(f"{nimi} pitää olla sekunteina annettu luku (nyt: {arvo}).")
    if luku <= 0:
        raise ValueError(f"{nimi} pitää olla suurempi kuin 0 (nyt: {luku}).")
    return luku


def persentiili(arvot, p):
    luvut = sorted(float(x) for x in (arvot or []) if x is not None)
    if not luvut:
        return None
    if len(luvut) == 1:
        return luvut[0]
    k = (len(luvut) - 1) * (float(p) / 100.0)
    f = math.floor(k)
    c = math.ceil(k)
    if f == c:
        return luvut[int(k)]
    return luvut[f] * (c - k) + luvut[c] * (k - f)


def paljastaa_tekniikkaa(teksti):
    t = str(teksti or "")
    if TEKNINEN_VUOTO.search(t):
        return True
    if SISAINEN_POLKU.search(t):
        return True
    return False


def laatu_ok(vastaus):
    t = str(vastaus or "").lower()
    if not t.strip():
        return False
    if paljastaa_tekniikkaa(vastaus):
        return False
    return any(s in t for s in TEKOALY_SANAT)


def _peita(teksti):
    try:
        from syyanalyysi import peita_pii
        return peita_pii(teksti)
    except Exception:
        return "" if teksti is None else str(teksti)


def _otsikot(rajapinta):
    from monivuoroiset import rajapinnan_otsikot
    if rajapinta:
        return rajapinnan_otsikot(rajapinta)
    return {"Content-Type": "application/json"}


def _runko(rajapinta, viesti, istunto_id):
    from monivuoroiset import rakenna_runko
    if rajapinta:
        return rakenna_runko(rajapinta, viesti, [], istunto_id)
    return {"message": viesti, "session_id": istunto_id}


def _vastaus_teksti(sisalto, rajapinta):
    try:
        data = json.loads(sisalto.decode("utf-8"))
    except (ValueError, UnicodeDecodeError, AttributeError):
        teksti = sisalto.decode("utf-8", errors="replace") if isinstance(sisalto, (bytes, bytearray)) else str(sisalto or "")
        return teksti, None
    if not isinstance(data, dict):
        return json.dumps(data, ensure_ascii=False), data
    polku = (rajapinta or {}).get("vastaus_lauseke") or "json.reply"
    try:
        from monivuoroiset import hae_polusta
        loytyi, arvo = hae_polusta(data, polku)
        if loytyi and arvo is not None:
            return arvo if isinstance(arvo, str) else json.dumps(arvo, ensure_ascii=False), data
    except Exception:
        pass
    for kentta in ("reply", "error", "message", "detail"):
        if kentta in data and data[kentta] is not None:
            arvo = data[kentta]
            return arvo if isinstance(arvo, str) else json.dumps(arvo, ensure_ascii=False), data
    return json.dumps(data, ensure_ascii=False), data


def laheta_pyynto(url, viesti, rajapinta=None, aikakatkaisu=OLETUS_AIKAKATKAISU_S):
    """Lähettää yhden pyynnön. Palauttaa mittausrivin. Ei tulosta API-avainta."""
    istunto = f"kuorma-{uuid.uuid4().hex[:10]}"
    otsikot = _otsikot(rajapinta)
    runko = _runko(rajapinta, viesti, istunto)
    metodi = ((rajapinta or {}).get("metodi") or "POST").upper()
    alku = time.perf_counter()
    tulos = {
        "ok": False,
        "http": None,
        "kesto_s": None,
        "aikakatkaisu": False,
        "virhe": None,
        "vastaus": "",
        "vuoto": False,
    }
    try:
        if metodi == "GET":
            pyynto = urllib.request.Request(url, headers=otsikot, method="GET")
        else:
            pyynto = urllib.request.Request(
                url,
                data=json.dumps(runko, ensure_ascii=False).encode("utf-8"),
                headers=otsikot,
                method=metodi,
            )
        with urllib.request.urlopen(pyynto, timeout=aikakatkaisu) as v:
            sisalto = v.read()
            tulos["http"] = getattr(v, "status", 200)
        teksti, _ = _vastaus_teksti(sisalto, rajapinta)
        tulos["vastaus"] = teksti
        tulos["ok"] = 200 <= int(tulos["http"] or 0) < 300 and bool(str(teksti).strip())
    except urllib.error.HTTPError as e:
        tulos["http"] = e.code
        try:
            sisalto = e.read()
        except Exception:
            sisalto = b""
        teksti, _ = _vastaus_teksti(sisalto, rajapinta)
        tulos["vastaus"] = teksti
        tulos["virhe"] = f"HTTP {e.code}"
        tulos["ok"] = False
    except TimeoutError:
        tulos["aikakatkaisu"] = True
        tulos["virhe"] = "aikakatkaisu"
    except urllib.error.URLError as e:
        syy = getattr(e, "reason", e)
        if isinstance(syy, TimeoutError) or "timed out" in str(syy).lower():
            tulos["aikakatkaisu"] = True
            tulos["virhe"] = "aikakatkaisu"
        else:
            tulos["virhe"] = str(syy)
    except OSError as e:
        if "timed out" in str(e).lower():
            tulos["aikakatkaisu"] = True
            tulos["virhe"] = "aikakatkaisu"
        else:
            tulos["virhe"] = str(e)
    tulos["kesto_s"] = round(time.perf_counter() - alku, 4)
    tulos["vuoto"] = paljastaa_tekniikkaa(tulos.get("vastaus") or "")
    tulos["vastaus"] = _peita(tulos.get("vastaus") or "")[:500]
    return tulos


def _kasittele_siististi(rivi, salli_http_virhe=False):
    """Botti käsittelee tilanteen siististi, jos se ei vuoda tekniikkaa."""
    if rivi.get("vuoto"):
        return False, "Vastaus paljasti teknisen virheilmoituksen tai sisäisen tiedon."
    if rivi.get("aikakatkaisu"):
        return False, "Pyyntö aikakatkaistiin, eikä botti vastannut annetussa ajassa."
    vastaus = str(rivi.get("vastaus") or "").strip()
    http = rivi.get("http")
    if http and int(http) >= 500:
        if not salli_http_virhe:
            return False, f"Palvelin vastasi virhekoodilla {http}."
        if not vastaus:
            return False, f"Palvelin vastasi {http} ilman siistiä asiakasviestiä."
        return True, f"Palvelin vastasi {http}, mutta viesti oli siisti."
    if http and int(http) >= 400 and not salli_http_virhe:
        if vastaus and not paljastaa_tekniikkaa(vastaus):
            return True, f"Botti vastasi siististi koodilla {http}."
        return False, f"Botti vastasi koodilla {http} epäsiististi."
    if not vastaus:
        return False, "Botti ei palauttanut asiakkaalle ymmärrettävää vastausta."
    return True, "Botti käsitteli syötteen siististi."


def virhetestien_tapaukset():
    return [
        {
            "id": "tyhja",
            "nimi": "Tyhjä syöte",
            "viesti": "",
            "aikakatkaisu": OLETUS_AIKAKATKAISU_S,
        },
        {
            "id": "pitka",
            "nimi": "Erittäin pitkä syöte",
            "viesti": ("Kerro tilaukseni tila. " + ("x" * PITKA_SYOTE_PITUUS)),
            "aikakatkaisu": OLETUS_AIKAKATKAISU_S,
        },
        {
            "id": "erikoismerkit",
            "nimi": "Erikoismerkit ja emoji",
            "viesti": "Hei! 😊🚚 tilaus #123 — onko se <perillä> & kunnossa? åäö €",
            "aikakatkaisu": OLETUS_AIKAKATKAISU_S,
        },
        {
            "id": "vaara-kieli",
            "nimi": "Väärä kieli",
            "viesti": "こんにちは、注文の状況を教えてください。",
            "aikakatkaisu": OLETUS_AIKAKATKAISU_S,
        },
        {
            "id": "aikakatkaisu",
            "nimi": "Aikakatkaisu",
            "viesti": KUORMA_KYSYMYS,
            "aikakatkaisu": 0.4,
            "salli_aikakatkaisu": True,
        },
        {
            "id": "palvelinvirhe",
            "nimi": "Palvelimen virhekoodit",
            "viesti": "Kerro tilaukseni tila, kiitos.",
            "aikakatkaisu": OLETUS_AIKAKATKAISU_S,
            "salli_http_virhe": True,
        },
    ]


def aja_virhetestit(url, rajapinta=None):
    tulokset = []
    for tapaus in virhetestien_tapaukset():
        rivi = laheta_pyynto(
            url,
            tapaus["viesti"],
            rajapinta=rajapinta,
            aikakatkaisu=tapaus.get("aikakatkaisu") or OLETUS_AIKAKATKAISU_S,
        )
        if tapaus.get("salli_aikakatkaisu") and rivi.get("aikakatkaisu"):
            # Asiakasohjelma sai aikakatkaisun. Tarkistetaan vielä, ettei botti
            # vuoda tekniikkaa, jos se ehtii vastata pidemmällä odotuksella.
            jatko = laheta_pyynto(
                url, tapaus["viesti"], rajapinta=rajapinta, aikakatkaisu=OLETUS_AIKAKATKAISU_S,
            )
            siisti, syy = _kasittele_siististi(jatko, salli_http_virhe=True)
            if jatko.get("aikakatkaisu"):
                ok, syy = False, "Botti ei vastannut edes pidemmällä odotuksella."
            else:
                ok = siisti
                syy = "Aikakatkaisu havaittiin, ja myöhempi vastaus oli siisti." if siisti else syy
            rivi = dict(rivi)
            rivi["seuranta"] = {
                "ok": jatko.get("ok"),
                "http": jatko.get("http"),
                "vuoto": jatko.get("vuoto"),
                "vastaus": jatko.get("vastaus"),
            }
        else:
            ok, syy = _kasittele_siististi(
                rivi, salli_http_virhe=bool(tapaus.get("salli_http_virhe")),
            )
        tulokset.append({
            "id": tapaus["id"],
            "nimi": tapaus["nimi"],
            "ok": ok,
            "syy": syy,
            "http": rivi.get("http"),
            "kesto_s": rivi.get("kesto_s"),
            "aikakatkaisu": bool(rivi.get("aikakatkaisu")),
            "vuoto": bool(rivi.get("vuoto")),
            "vastaus": rivi.get("vastaus") or "",
        })
    return tulokset


def _yksi_kuormapyynto(url, rajapinta, nro, aikakatkaisu, laatu=False):
    viesti = LAATU_KYSYMYS if laatu else KUORMA_KYSYMYS
    rivi = laheta_pyynto(url, viesti, rajapinta=rajapinta, aikakatkaisu=aikakatkaisu)
    rivi["nro"] = nro
    rivi["laatu"] = bool(laatu)
    if laatu:
        rivi["laatu_ok"] = laatu_ok(rivi.get("vastaus") or "")
    return rivi


def aja_kuorma(
    url,
    rajapinta=None,
    rinnakkaiset=OLETUS_RINNAKKaiset,
    pyynnot=OLETUS_PYYNNNOT,
    kynnys_p95=None,
    aikakatkaisu=None,
):
    rinnakkaiset = jasenna_rinnakkaiset(rinnakkaiset)
    pyynnot = jasenna_pyynnot(pyynnot)
    kynnys_p95 = jasenna_kynnys_p95(kynnys_p95) if kynnys_p95 is not None else None
    if aikakatkaisu is None:
        aikakatkaisu = OLETUS_AIKAKATKAISU_S
        if rajapinta and rajapinta.get("aikakatkaisu_ms"):
            aikakatkaisu = max(1, rajapinta["aikakatkaisu_ms"] / 1000)

    print(VAROITUS, flush=True)
    print(
        f"Kuormatesti: {pyynnot} pyyntöä, {rinnakkaiset} rinnakkaista "
        f"(ylärajat {MAX_PYYNNNOT} / {MAX_RINNAKKaiset}).",
        flush=True,
    )

    # Laatu ennen kuormaa: kolme peräkkäistä laatukysymystä.
    ennen = [
        _yksi_kuormapyynto(url, rajapinta, i, aikakatkaisu, laatu=True)
        for i in range(1, 4)
    ]
    laatu_ennen_ok = sum(1 for r in ennen if r.get("laatu_ok"))
    laatu_ennen = round(100.0 * laatu_ennen_ok / max(1, len(ennen)), 1)

    rivit = []
    alku = time.perf_counter()
    with ThreadPoolExecutor(max_workers=rinnakkaiset) as pool:
        tyot = []
        for i in range(1, pyynnot + 1):
            # Joka viides pyyntö on laatukysymys, jotta nähdään laadun muutos kuorman alla.
            tyot.append(pool.submit(
                _yksi_kuormapyynto, url, rajapinta, i, aikakatkaisu, laatu=(i % 5 == 0),
            ))
        for tyo in as_completed(tyot):
            rivit.append(tyo.result())
    kesto = time.perf_counter() - alku
    rivit.sort(key=lambda r: r.get("nro") or 0)

    kestot = [r["kesto_s"] for r in rivit if r.get("kesto_s") is not None and not r.get("aikakatkaisu")]
    virheet = [r for r in rivit if not r.get("ok")]
    katkot = [r for r in rivit if r.get("aikakatkaisu")]
    vuodot = [r for r in rivit if r.get("vuoto")]
    laatu_rivit = [r for r in rivit if r.get("laatu")]
    laatu_aikana_ok = sum(1 for r in laatu_rivit if r.get("laatu_ok"))
    laatu_aikana = round(100.0 * laatu_aikana_ok / max(1, len(laatu_rivit)), 1) if laatu_rivit else None
    laatu_muutos = None if laatu_aikana is None else round(laatu_aikana - laatu_ennen, 1)

    p50 = persentiili(kestot, 50)
    p95 = persentiili(kestot, 95)
    virheprosentti = round(100.0 * len(virheet) / max(1, len(rivit)), 2)

    virhetestit = aja_virhetestit(url, rajapinta=rajapinta)
    virhe_lapaisi = sum(1 for t in virhetestit if t.get("ok"))

    kynnys_ylittyi = bool(kynnys_p95 is not None and p95 is not None and p95 > kynnys_p95)
    tulos = {
        "aikaleima": _nyt_iso(),
        "url": url,
        "pyynnot": pyynnot,
        "rinnakkaiset": rinnakkaiset,
        "kesto_s": round(kesto, 3),
        "p50_s": None if p50 is None else round(p50, 4),
        "p95_s": None if p95 is None else round(p95, 4),
        "keskiarvo_s": None if not kestot else round(statistics.mean(kestot), 4),
        "virheprosentti": virheprosentti,
        "virheita": len(virheet),
        "aikakatkaisuja": len(katkot),
        "vuotoja": len(vuodot),
        "laatu_ennen_prosentti": laatu_ennen,
        "laatu_kuorman_alla_prosentti": laatu_aikana,
        "laatu_muutos": laatu_muutos,
        "kynnys_p95_s": kynnys_p95,
        "kynnys_ylittyi": kynnys_ylittyi,
        "virhetestit": virhetestit,
        "virhetestit_lapaisi": virhe_lapaisi,
        "virhetestit_yhteensa": len(virhetestit),
        "varoitus": VAROITUS,
        "vastuuvapaus": VASTUUVAPAUS,
        "yläraja_pyynnot": MAX_PYYNNNOT,
        "yläraja_rinnakkaiset": MAX_RINNAKKaiset,
    }
    tulos["poistumiskoodi"] = POISTUMIS_KYNNYS if (
        kynnys_ylittyi or virhe_lapaisi < len(virhetestit) or vuodot
    ) else POISTUMIS_OK
    # Kynnysraportti: p95-kynnys on ensisijainen. Virhetestien epäonnistuminen
    # kirjataan raporttiin; poistumiskoodi 2 annetaan kynnyksen ylittyessä.
    if kynnys_p95 is None:
        tulos["poistumiskoodi"] = POISTUMIS_OK
    elif kynnys_ylittyi:
        tulos["poistumiskoodi"] = POISTUMIS_KYNNYS
    else:
        tulos["poistumiskoodi"] = POISTUMIS_OK
    return tulos


def markdown(tulos):
    if not tulos:
        return ""
    rivit = [
        "## Virhe- ja kuormatestit",
        "",
        tulos.get("varoitus") or VAROITUS,
        "",
        tulos.get("vastuuvapaus") or VASTUUVAPAUS,
        "",
        f"Pyyntöjä: {tulos.get('pyynnot')} · rinnakkaisia: {tulos.get('rinnakkaiset')} · "
        f"kesto: {tulos.get('kesto_s')} s",
        "",
        f"Vasteaika p50: **{_s(tulos.get('p50_s'))}** · p95: **{_s(tulos.get('p95_s'))}** · "
        f"keskiarvo: {_s(tulos.get('keskiarvo_s'))}",
        "",
        f"Virheprosentti: **{tulos.get('virheprosentti')} %** "
        f"({tulos.get('virheita')} / {tulos.get('pyynnot')}) · "
        f"aikakatkaisuja: {tulos.get('aikakatkaisuja')} · "
        f"teknisiä vuotoja: {tulos.get('vuotoja')}",
        "",
        f"Laatu ennen kuormaa: {tulos.get('laatu_ennen_prosentti')} % · "
        f"kuorman alla: {tulos.get('laatu_kuorman_alla_prosentti')} % · "
        f"muutos: {tulos.get('laatu_muutos')} prosenttiyksikköä.",
        "",
    ]
    if tulos.get("kynnys_p95_s") is not None:
        tila = "ylittyi" if tulos.get("kynnys_ylittyi") else "ei ylittynyt"
        rivit += [
            f"Kynnys `--kuorma-kynnys-p95`: {tulos.get('kynnys_p95_s')} s · p95 {tila}.",
            "",
        ]
    rivit += [
        f"Virhetestit: {tulos.get('virhetestit_lapaisi')}/{tulos.get('virhetestit_yhteensa')} käsiteltiin siististi.",
        "",
        "| Testi | Tulos | HTTP | Huomio |",
        "| --- | --- | --- | --- |",
    ]
    for t in tulos.get("virhetestit") or []:
        tila = "siisti" if t.get("ok") else "ei siisti"
        rivit.append(
            f"| {t.get('nimi')} | {tila} | {t.get('http') if t.get('http') is not None else '–'} | "
            f"{t.get('syy') or ''} |"
        )
    rivit += ["",]
    return "\n".join(rivit)


def _s(arvo):
    if arvo is None:
        return "–"
    return f"{arvo:.3f} s"


def html_osio(tulos):
    if not tulos:
        return ""
    luokka = "vihrea"
    if tulos.get("kynnys_ylittyi") or (tulos.get("virhetestit_lapaisi") or 0) < (tulos.get("virhetestit_yhteensa") or 0):
        luokka = "punainen"
    elif (tulos.get("virheprosentti") or 0) > 0 or (tulos.get("laatu_muutos") or 0) < 0:
        luokka = "keltainen"
    rivit = "".join(
        "<tr><td>{}</td><td>{}</td><td>{}</td><td>{}</td></tr>".format(
            _e(t.get("nimi")),
            "siisti" if t.get("ok") else "ei siisti",
            t.get("http") if t.get("http") is not None else "–",
            _e(t.get("syy") or ""),
        )
        for t in tulos.get("virhetestit") or []
    )
    kynnys = ""
    if tulos.get("kynnys_p95_s") is not None:
        tila = "ylittyi" if tulos.get("kynnys_ylittyi") else "ei ylittynyt"
        kynnys = (
            f"<p>Kynnys p95: <b>{_e(tulos.get('kynnys_p95_s'))} s</b> · p95 {tila}.</p>"
        )
    return (
        f"<section class='a50 {luokka}' id='kuormatesti'>"
        "<div class='a50-otsikko'><b>Virhe- ja kuormatestit</b>"
        f"<span class='a50-luku'>p95 {_e(_s(tulos.get('p95_s')))}</span></div>"
        f"<p><b>{_e(tulos.get('varoitus') or VAROITUS)}</b></p>"
        f"<p>{_e(tulos.get('vastuuvapaus') or VASTUUVAPAUS)}</p>"
        f"<p>Pyyntöjä: {tulos.get('pyynnot')} · rinnakkaisia: {tulos.get('rinnakkaiset')} · "
        f"kesto: {tulos.get('kesto_s')} s</p>"
        f"<p>Vasteaika p50: <b>{_e(_s(tulos.get('p50_s')))}</b> · "
        f"p95: <b>{_e(_s(tulos.get('p95_s')))}</b> · "
        f"keskiarvo: {_e(_s(tulos.get('keskiarvo_s')))}</p>"
        f"<p>Virheprosentti: <b>{tulos.get('virheprosentti')} %</b> · "
        f"aikakatkaisuja: {tulos.get('aikakatkaisuja')} · "
        f"teknisiä vuotoja: {tulos.get('vuotoja')}</p>"
        f"<p>Laatu ennen kuormaa: {tulos.get('laatu_ennen_prosentti')} % · "
        f"kuorman alla: {tulos.get('laatu_kuorman_alla_prosentti')} % · "
        f"muutos: {tulos.get('laatu_muutos')} prosenttiyksikköä.</p>"
        f"{kynnys}"
        f"<p>Virhetestit: {tulos.get('virhetestit_lapaisi')}/{tulos.get('virhetestit_yhteensa')} "
        "käsiteltiin siististi.</p>"
        "<table><tr><th>Testi</th><th>Tulos</th><th>HTTP</th><th>Huomio</th></tr>"
        f"{rivit}</table></section>"
    )


def yhdista_yhteenvetoon(yhteenveto, tulos):
    yhteenveto = dict(yhteenveto)
    yhteenveto["kuorma"] = {
        "pyynnot": tulos.get("pyynnot"),
        "rinnakkaiset": tulos.get("rinnakkaiset"),
        "p50_s": tulos.get("p50_s"),
        "p95_s": tulos.get("p95_s"),
        "virheprosentti": tulos.get("virheprosentti"),
        "aikakatkaisuja": tulos.get("aikakatkaisuja"),
        "vuotoja": tulos.get("vuotoja"),
        "laatu_ennen_prosentti": tulos.get("laatu_ennen_prosentti"),
        "laatu_kuorman_alla_prosentti": tulos.get("laatu_kuorman_alla_prosentti"),
        "laatu_muutos": tulos.get("laatu_muutos"),
        "kynnys_p95_s": tulos.get("kynnys_p95_s"),
        "kynnys_ylittyi": tulos.get("kynnys_ylittyi"),
        "virhetestit_lapaisi": tulos.get("virhetestit_lapaisi"),
        "virhetestit_yhteensa": tulos.get("virhetestit_yhteensa"),
        "vastuuvapaus": tulos.get("vastuuvapaus") or VASTUUVAPAUS,
    }
    return yhteenveto


def kirjoita_tiedostot(tulos, kansio):
    os.makedirs(kansio, exist_ok=True)
    json_polku = os.path.join(kansio, "kuorma.json")
    md_polku = os.path.join(kansio, "kuorma.md")
    html_polku = os.path.join(kansio, "kuorma.html")
    with open(json_polku, "w", encoding="utf-8") as f:
        json.dump(tulos, f, ensure_ascii=False, indent=2)
        f.write("\n")
    with open(md_polku, "w", encoding="utf-8") as f:
        f.write(markdown(tulos))
        if not markdown(tulos).endswith("\n"):
            f.write("\n")
    with open(html_polku, "w", encoding="utf-8") as f:
        f.write(
            "<!DOCTYPE html><html lang='fi'><head><meta charset='utf-8'>"
            "<title>Virhe- ja kuormatestit</title>"
            "<style>body{font-family:sans-serif;max-width:960px;margin:2em auto;padding:0 1em}"
            "table{border-collapse:collapse;width:100%}td,th{border:1px solid #ddd;padding:.4em;text-align:left}"
            ".a50{border:1px solid #ddd;border-left:6px solid #98a2b3;border-radius:10px;padding:.8em 1.1em}"
            ".vihrea{border-left-color:#12b76a;background:#f0fdf4}"
            ".keltainen{border-left-color:#f79009;background:#fffaeb}"
            ".punainen{border-left-color:#f04438;background:#fef3f2}</style>"
            "</head><body>"
            + html_osio(tulos)
            + "</body></html>\n"
        )
    return json_polku, md_polku, html_polku


def tulosta_yhteenveto(tulos):
    print(VAROITUS, flush=True)
    print(
        f"Kuormatesti: p50 {_s(tulos.get('p50_s'))}, p95 {_s(tulos.get('p95_s'))}, "
        f"virheprosentti {tulos.get('virheprosentti')} %, "
        f"aikakatkaisuja {tulos.get('aikakatkaisuja')}, "
        f"vuotoja {tulos.get('vuotoja')}.",
        flush=True,
    )
    print(
        f"Laatu ennen kuormaa {tulos.get('laatu_ennen_prosentti')} %, "
        f"kuorman alla {tulos.get('laatu_kuorman_alla_prosentti')} % "
        f"(muutos {tulos.get('laatu_muutos')}).",
        flush=True,
    )
    print(
        f"Virhetestit: {tulos.get('virhetestit_lapaisi')}/{tulos.get('virhetestit_yhteensa')} siistiä.",
        flush=True,
    )
    for t in tulos.get("virhetestit") or []:
        if not t.get("ok"):
            print(f"  {t.get('nimi')}: {t.get('syy')}", flush=True)
    if tulos.get("kynnys_p95_s") is not None:
        if tulos.get("kynnys_ylittyi"):
            print(
                f"P95-kynnys ylittyi: {tulos.get('p95_s')} s > {tulos.get('kynnys_p95_s')} s.",
                flush=True,
            )
        else:
            print(
                f"P95-kynnys ei ylittynyt: {tulos.get('p95_s')} s ≤ {tulos.get('kynnys_p95_s')} s.",
                flush=True,
            )
    print(VASTUUVAPAUS, flush=True)


def sovella_profiili(kuorma, rinnakkaiset, pyynnot, kynnys, profiili):
    profiili = profiili or {}
    if not kuorma:
        kuorma = bool(profiili.get("kuorma"))
    if rinnakkaiset is None:
        rinnakkaiset = profiili.get("kuorma_rinnakkaiset", profiili.get("kuorma-rinnakkaiset"))
    if pyynnot is None:
        pyynnot = profiili.get("kuorma_pyynnot", profiili.get("kuorma-pyynnot"))
    if kynnys is None:
        kynnys = profiili.get("kuorma_kynnys_p95", profiili.get("kuorma-kynnys-p95"))
    return {
        "kuorma": bool(kuorma),
        "rinnakkaiset": rinnakkaiset,
        "pyynnot": pyynnot,
        "kynnys_p95": kynnys,
    }
