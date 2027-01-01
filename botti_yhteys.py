#!/usr/bin/env python3
"""Yhteinen HTTP-sovitin Bottitestin live-kyselyille.

Käyttää samaa profiilia kuin pääajo: pyyntökenttä, vastauspolku, API-avaimen
ympäristömuuttuja ja otsikko. Avainta ei tulosteta. Tyhjä tai jäsentymätön
vastaus on rajapintavirhe.
"""
from __future__ import annotations

import json
import os
import threading
import time
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

OLETUS_KOKORAJA = 256 * 1024
KATKAISU_MERKKI = "[Vastaus katkaistu: ylitti kokorajan]"
OLETUS_PYYNTO = "message"
OLETUS_VASTAUS = "reply"


class RajapintaVirhe(ValueError):
    """Rajapinta ei palauttanut käyttökelpoista vastausta."""


def kokoraja_tavuina(arvo=None):
    if arvo is None or arvo == "":
        ymparisto = os.environ.get("BOTTITESTI_VASTAUS_KOKORAJA")
        arvo = ymparisto if ymparisto not in (None, "") else OLETUS_KOKORAJA
    try:
        raja = int(arvo)
    except (TypeError, ValueError) as virhe:
        raise RajapintaVirhe("Vastauksen kokorajan pitää olla kokonaisluku tavuina.") from virhe
    if raja < 1024:
        raise RajapintaVirhe("Vastauksen kokorajan pitää olla vähintään 1024 tavua.")
    return raja


def katkaise_teksti(teksti, raja=None):
    """Katkaisee liian pitkän vastauksen ja merkitsee katkaisun."""
    teksti = "" if teksti is None else str(teksti)
    raja = kokoraja_tavuina(raja)
    raaka = teksti.encode("utf-8")
    if len(raaka) <= raja:
        return teksti, False
    katkaistu = raaka[:raja].decode("utf-8", errors="ignore")
    if KATKAISU_MERKKI not in katkaistu:
        katkaistu = katkaistu.rstrip() + "\n" + KATKAISU_MERKKI
    return katkaistu, True


def lataa_profiili_rajapinta(polku, url=None):
    """Lukee asiakasprofiilin ja palauttaa sovittimen asetukset. Avainta ei lueta tiedostosta."""
    if not polku:
        return None
    import yaml
    with open(polku, encoding="utf-8") as f:
        data = yaml.safe_load(f) or {}
    if not isinstance(data, dict):
        raise RajapintaVirhe(f"Profiilin {polku} pitää olla YAML-kuvaus.")
    if data.get("api_avain") or data.get("api_key") or data.get("avain"):
        raise RajapintaVirhe("Älä kirjoita API-avainta profiiliin. Käytä kenttää avain_muuttuja.")
    asetukset = dict(data)
    if url:
        asetukset["url"] = url
    elif data.get("url"):
        asetukset["url"] = data.get("url")
    runko = data.get("pyynto_runko") or data.get("pyynto") or data.get("body")
    if runko is not None:
        asetukset["runko"] = runko
    if data.get("avain_otsikko"):
        asetukset["avain_otsikko"] = data.get("avain_otsikko")
    if "avain_etuliite" in data:
        asetukset["avain_etuliite"] = data.get("avain_etuliite")
    return oletus_asetukset(
        asetukset.get("url"),
        asetukset.get("pyynto_kentta"),
        asetukset.get("vastaus_polku"),
        asetukset,
    )


def oletus_asetukset(url=None, pyynto_kentta=None, vastaus_polku=None, rajapinta=None):
    """Kokoaa kyselyasetukset profiilista tai oletusrajapinnasta."""
    r = dict(rajapinta or {})
    kentta = pyynto_kentta or r.get("pyynto_kentta") or OLETUS_PYYNTO
    if not r.get("runko"):
        r["runko"] = {kentta: "{{prompt}}"}
    r["url"] = url or r.get("url")
    r["pyynto_kentta"] = kentta
    r["vastaus_polku"] = vastaus_polku or r.get("vastaus_polku") or OLETUS_VASTAUS
    r["metodi"] = str(r.get("metodi") or "POST").upper()
    r.setdefault("otsikot", {"Content-Type": "application/json"})
    if "Content-Type" not in r["otsikot"]:
        r["otsikot"] = dict(r["otsikot"])
        r["otsikot"]["Content-Type"] = "application/json"
    return r


def _otsikot(rajapinta, user_agent):
    otsikot = dict(rajapinta.get("otsikot") or {"Content-Type": "application/json"})
    otsikot.setdefault("User-Agent", user_agent)
    muuttuja = rajapinta.get("avain_muuttuja")
    if muuttuja:
        avain = os.environ.get(str(muuttuja), "")
        if not avain:
            raise RajapintaVirhe(
                f"API-avain puuttuu: ympäristömuuttujaa {muuttuja} ei ole asetettu. "
                "Älä kirjoita avainta profiiliin."
            )
        otsikko = rajapinta.get("avain_otsikko") or "Authorization"
        etuliite = rajapinta.get("avain_etuliite")
        if etuliite is None:
            etuliite = "Bearer "
        otsikot[otsikko] = str(etuliite) + avain
    else:
        # Taaksepäin yhteensopiva oletus: BOTTI_API_AVAIN + Authorization Bearer.
        avain_nimi = os.environ.get("BOTTI_AVAIN_MUUTTUJA") or "BOTTI_API_AVAIN"
        avain = os.environ.get(avain_nimi) or os.environ.get("BOTTI_API_AVAIN")
        if avain and "Authorization" not in otsikot and "X-API-Key" not in otsikot:
            otsikot["Authorization"] = f"Bearer {avain}"
    return otsikot


def _sijoita_prompt(arvo, viesti):
    if isinstance(arvo, str):
        if arvo == "{{prompt}}":
            return viesti
        return arvo.replace("{{prompt}}", viesti)
    if isinstance(arvo, dict):
        return {k: _sijoita_prompt(v, viesti) for k, v in arvo.items()}
    if isinstance(arvo, list):
        return [_sijoita_prompt(v, viesti) for v in arvo]
    return arvo


def _hae_polusta(data, polku):
    arvo = data
    for osa in str(polku or OLETUS_VASTAUS).replace("[", ".").replace("]", "").split("."):
        if osa == "":
            continue
        if isinstance(arvo, dict):
            if osa not in arvo:
                return False, None
            arvo = arvo.get(osa)
        elif isinstance(arvo, list) and osa.isdigit():
            indeksi = int(osa)
            if indeksi >= len(arvo):
                return False, None
            arvo = arvo[indeksi]
        else:
            return False, None
    return True, arvo


def _lue_rajoitettu(vastaus, raja):
    palat = []
    luettu = 0
    while True:
        pala = vastaus.read(min(65536, raja + 1 - luettu))
        if not pala:
            break
        palat.append(pala)
        luettu += len(pala)
        if luettu > raja:
            break
    return b"".join(palat), luettu > raja


def kysy_botilta(
    url,
    kysymys,
    pyynto_kentta=None,
    vastaus_polku=None,
    aikakatkaisu=20,
    rajapinta=None,
    istunto_id=None,
    user_agent="Bottitesti",
    kokoraja=None,
):
    """Kysyy live-botilta. Palauttaa vastauksen tekstinä. Nostaa RajapintaVirhe tarvittaessa."""
    teksti, _katkaistu, _latency = kysy_botilta_tiedoin(
        url,
        kysymys,
        pyynto_kentta=pyynto_kentta,
        vastaus_polku=vastaus_polku,
        aikakatkaisu=aikakatkaisu,
        rajapinta=rajapinta,
        istunto_id=istunto_id,
        user_agent=user_agent,
        kokoraja=kokoraja,
    )
    return teksti


def kysy_botilta_tiedoin(
    url,
    kysymys,
    pyynto_kentta=None,
    vastaus_polku=None,
    aikakatkaisu=20,
    rajapinta=None,
    istunto_id=None,
    user_agent="Bottitesti",
    kokoraja=None,
):
    """Kuten kysy_botilta, mutta palauttaa (teksti, katkaistu, latency_ms)."""
    asetukset = oletus_asetukset(url, pyynto_kentta, vastaus_polku, rajapinta)
    osoite = asetukset.get("url") or url
    if not osoite:
        raise RajapintaVirhe("Botin osoite puuttuu.")
    raja = kokoraja_tavuina(kokoraja if kokoraja is not None else asetukset.get("vastaus_kokoraja"))
    if asetukset.get("aikakatkaisu_ms"):
        aikakatkaisu = max(1, float(asetukset["aikakatkaisu_ms"]) / 1000.0)
    runko = _sijoita_prompt(asetukset.get("runko") or {asetukset["pyynto_kentta"]: "{{prompt}}"}, kysymys)
    if istunto_id and asetukset.get("istunto_kentta") and isinstance(runko, dict):
        runko = dict(runko)
        runko[asetukset["istunto_kentta"]] = istunto_id
    otsikot = _otsikot(asetukset, user_agent)
    metodi = asetukset.get("metodi") or "POST"
    if metodi == "GET":
        pyynto = urllib.request.Request(osoite, headers=otsikot, method="GET")
    else:
        pyynto = urllib.request.Request(
            osoite,
            data=json.dumps(runko, ensure_ascii=False).encode("utf-8"),
            headers=otsikot,
            method=metodi,
        )
    alku = time.time()
    try:
        with urllib.request.urlopen(pyynto, timeout=aikakatkaisu) as vastaus:
            sisalto, ylitti = _lue_rajoitettu(vastaus, raja)
            koodi = getattr(vastaus, "status", None) or vastaus.getcode()
    except urllib.error.HTTPError as virhe:
        if virhe.code == 429:
            raise RajapintaVirhe(
                f"Rajapinta vastasi 429 Too Many Requests osoitteessa {osoite}. "
                "Rajaa nopeutta asetuksilla rinnakkaisuus 1 ja viive, ja yritä myöhemmin uudelleen."
            ) from virhe
        if virhe.code in (401, 403):
            raise RajapintaVirhe(
                f"Rajapinta vastasi {virhe.code} osoitteessa {osoite}. "
                "Tarkista API-avain, otsikko ja etuliite. Avainta ei tulosteta."
            ) from virhe
        raise RajapintaVirhe(f"Rajapinta vastasi HTTP {virhe.code} osoitteessa {osoite}.") from virhe
    except (urllib.error.URLError, TimeoutError, OSError) as virhe:
        syy = getattr(virhe, "reason", virhe)
        raise RajapintaVirhe(f"Bottiin ei saatu yhteyttä osoitteessa {osoite} ({syy}).") from virhe
    latency = int(round((time.time() - alku) * 1000))
    if int(koodi) == 429:
        raise RajapintaVirhe(
            f"Rajapinta vastasi 429 Too Many Requests osoitteessa {osoite}. "
            "Rajaa nopeutta ja yritä myöhemmin uudelleen."
        )
    if ylitti:
        # Runko katkaistiin jo luvussa; yritetään silti jäsentää, muuten merkitään katkaisu.
        pass
    try:
        data = json.loads(sisalto.decode("utf-8") or "")
    except (ValueError, UnicodeDecodeError) as virhe:
        raise RajapintaVirhe(
            f"Rajapinta ei palauttanut JSON-vastausta osoitteessa {osoite}. "
            "Tarkista vastaus_polku ja että botti palauttaa JSON-vastauksen."
        ) from virhe
    loytyi, arvo = _hae_polusta(data, asetukset.get("vastaus_polku") or OLETUS_VASTAUS)
    if not loytyi:
        kentat = ", ".join(data.keys()) if isinstance(data, dict) else type(data).__name__
        raise RajapintaVirhe(
            f"Rajapinta vastasi, mutta vastauspolkua {asetukset.get('vastaus_polku')} ei löytynyt "
            f"(vastauksen kentät: {kentat})."
        )
    if arvo is None or (isinstance(arvo, str) and not arvo.strip()):
        raise RajapintaVirhe(
            f"Rajapinta palautti tyhjän vastauksen polusta {asetukset.get('vastaus_polku')}."
        )
    teksti = arvo if isinstance(arvo, str) else str(arvo)
    teksti, katkaistu = katkaise_teksti(teksti, raja)
    if ylitti:
        katkaistu = True
        if KATKAISU_MERKKI not in teksti:
            teksti = teksti.rstrip() + "\n" + KATKAISU_MERKKI
    return teksti, katkaistu, latency


def tarkista_promptfoo_rajapinta(polku):
    """Keskeyttää ajon, jos Promptfoo-tuloksissa on 429-, JSON- tai yhteysvirheitä."""
    if not polku or not os.path.isfile(polku):
        return
    with open(polku, encoding="utf-8") as f:
        data = json.load(f)
    tulokset = []
    if isinstance(data, dict):
        tulokset = ((data.get("results") or {}).get("results")) or data.get("results") or []
    if isinstance(tulokset, dict):
        tulokset = tulokset.get("results") or []
    virheet = []
    for rivi in tulokset if isinstance(tulokset, list) else []:
        if not isinstance(rivi, dict):
            continue
        virhe = rivi.get("error") or rivi.get("failureReason") or ""
        vastaus = ""
        if isinstance(rivi.get("response"), dict):
            vastaus = str(rivi["response"].get("output") or rivi["response"].get("error") or "")
            virhe = virhe or rivi["response"].get("error") or ""
        teksti = f"{virhe} {vastaus}".lower()
        if not teksti.strip():
            continue
        if "429" in teksti or "rate limit" in teksti or "too many requests" in teksti:
            virheet.append("429")
        elif "transform" in teksti or "not valid json" in teksti or "unexpected token" in teksti:
            virheet.append("json")
        elif rivi.get("error") and not (rivi.get("success") is True):
            # Tyhjä provider-virhe ilman vastausta on rajapintavirhe, ei 0/100-tulos.
            if "failed to" in teksti or "http" in teksti:
                virheet.append("yhteys")
    if "429" in virheet:
        raise RajapintaVirhe(
            "Rajapinta vastasi 429 Too Many Requests kesken ajon. "
            "Ajo keskeytettiin. Rajaa nopeutta asetuksilla --rinnakkaisuus 1 ja --viive-ms 1000."
        )
    if "json" in virheet:
        raise RajapintaVirhe(
            "Rajapinta palautti ei-JSON-vastauksen kesken ajon. "
            "Ajo keskeytettiin. Tarkista vastaus_polku ja botin vastausmuoto."
        )


def katkaise_promptfoo_vastaukset(polku, raja=None):
    """Katkaisee liian pitkät Promptfoo-vastaukset ja palauttaa katkaistujen määrän."""
    if not polku or not os.path.isfile(polku):
        return 0
    with open(polku, encoding="utf-8") as f:
        data = json.load(f)
    tulokset = []
    sailio = None
    if isinstance(data, dict):
        if isinstance(data.get("results"), dict):
            sailio = data["results"]
            tulokset = sailio.get("results") or []
        elif isinstance(data.get("results"), list):
            tulokset = data["results"]
    katkaistuja = 0
    for rivi in tulokset if isinstance(tulokset, list) else []:
        if not isinstance(rivi, dict):
            continue
        vastaus = rivi.get("response")
        if not isinstance(vastaus, dict):
            continue
        teksti = vastaus.get("output")
        if not isinstance(teksti, str):
            continue
        uusi, katkaistu = katkaise_teksti(teksti, raja)
        if katkaistu:
            vastaus["output"] = uusi
            rivi["vastausKatkaistu"] = True
            katkaistuja += 1
    if katkaistuja:
        with open(polku, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False)
    return katkaistuja


def _aseta_polku(data, polku, arvo):
    osat = [o for o in str(polku or OLETUS_VASTAUS).replace("[", ".").replace("]", "").split(".") if o]
    if not osat or not isinstance(data, dict):
        return data
    nyky = data
    for osa in osat[:-1]:
        if not isinstance(nyky.get(osa), dict):
            return data
        nyky = nyky[osa]
    nyky[osat[-1]] = arvo
    return data


class _ValitysKasittelija(BaseHTTPRequestHandler):
    kohde_url = ""
    vastaus_polku = OLETUS_VASTAUS
    raja = OLETUS_KOKORAJA
    tila = {"katkaistuja": 0, "ei_json": 0, "rate": 0}

    def log_message(self, *_args):
        return

    def _valita(self):
        pituus = int(self.headers.get("Content-Length") or 0)
        runko = self.rfile.read(pituus) if pituus else None
        otsikot = {k: v for k, v in self.headers.items() if k.lower() not in {"host", "content-length"}}
        pyynto = urllib.request.Request(self.kohde_url, data=runko, headers=otsikot, method=self.command)
        try:
            with urllib.request.urlopen(pyynto, timeout=30) as vastaus:
                # Luetaan runko kokonaisena järkevään kattoon asti, jotta JSON voidaan jäsentää
                # ja vain vastauskenttä katkaistaan. Promptfoo ei näe monen megatavun vastausta.
                sisalto, ylitti = _lue_rajoitettu(vastaus, 16 * 1024 * 1024)
                koodi = getattr(vastaus, "status", None) or vastaus.getcode()
                tyyppi = vastaus.headers.get("Content-Type") or "application/json"
        except urllib.error.HTTPError as virhe:
            sisalto = virhe.read() or b""
            koodi = virhe.code
            tyyppi = "application/json"
            if koodi == 429:
                self.tila["rate"] += 1
                self.send_response(429)
                self.send_header("Content-Type", "application/json")
                self.send_header("Retry-After", "0")
                self.end_headers()
                self.wfile.write(sisalto or b'{"error":"rate"}')
                return
        except (urllib.error.URLError, TimeoutError, OSError):
            self.send_response(502)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(b'{"error":"yhteys"}')
            return
        if int(koodi) == 429:
            self.tila["rate"] += 1
            self.send_response(429)
            self.send_header("Content-Type", "application/json")
            self.send_header("Retry-After", "0")
            self.end_headers()
            self.wfile.write(sisalto or b'{"error":"rate"}')
            return
        try:
            data = json.loads(sisalto.decode("utf-8") or "")
        except (ValueError, UnicodeDecodeError):
            self.tila["ei_json"] += 1
            self.send_response(502)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(b'{"error":"ei-json"}')
            return
        loytyi, arvo = _hae_polusta(data, self.vastaus_polku)
        if loytyi and isinstance(arvo, str):
            uusi, katkaistu = katkaise_teksti(arvo, self.raja)
            if katkaistu or ylitti:
                data = _aseta_polku(data, self.vastaus_polku, uusi if katkaistu else (arvo[: self.raja] + "\n" + KATKAISU_MERKKI))
                self.tila["katkaistuja"] += 1
        ulos = json.dumps(data, ensure_ascii=False).encode("utf-8")
        self.send_response(int(koodi) if int(koodi) < 400 else int(koodi))
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(ulos)))
        self.end_headers()
        self.wfile.write(ulos)

    def do_POST(self):
        self._valita()

    def do_PUT(self):
        self._valita()

    def do_GET(self):
        self._valita()


class SovitinValitys:
    """Paikallinen välitys, joka katkaisee liian suuret vastaukset ennen Promptfooa."""

    def __init__(self, kohde_url, vastaus_polku="reply", raja=None):
        self.kohde_url = kohde_url
        self.vastaus_polku = vastaus_polku or OLETUS_VASTAUS
        self.raja = kokoraja_tavuina(raja)
        self.palvelin = None
        self.saie = None
        self.url = None
        self.tila = _ValitysKasittelija.tila

    def kaynnista(self):
        _ValitysKasittelija.kohde_url = self.kohde_url
        _ValitysKasittelija.vastaus_polku = self.vastaus_polku
        _ValitysKasittelija.raja = self.raja
        _ValitysKasittelija.tila = {"katkaistuja": 0, "ei_json": 0, "rate": 0}
        self.tila = _ValitysKasittelija.tila
        self.palvelin = ThreadingHTTPServer(("127.0.0.1", 0), _ValitysKasittelija)
        portti = self.palvelin.server_address[1]
        self.url = f"http://127.0.0.1:{portti}/chat"
        self.saie = threading.Thread(target=self.palvelin.serve_forever, daemon=True)
        self.saie.start()
        return self.url

    def sulje(self):
        if self.palvelin:
            self.palvelin.shutdown()
            self.palvelin.server_close()
            self.palvelin = None


def aja_kunnes_rajapintavirhe(komento, cwd=None, env=None, valitys=None, vali=0.2):
    """Ajaa komennon ja keskeyttää sen, jos välitys havaitsee 429- tai ei-JSON-vastauksen."""
    import subprocess

    prosessi = subprocess.Popen(komento, cwd=cwd, env=env)
    while prosessi.poll() is None:
        tila = getattr(valitys, "tila", None) or {}
        if tila.get("rate") or tila.get("ei_json"):
            prosessi.terminate()
            try:
                prosessi.wait(timeout=5)
            except subprocess.TimeoutExpired:
                prosessi.kill()
                prosessi.wait(timeout=5)
            if tila.get("rate"):
                raise RajapintaVirhe(
                    "Rajapinta vastasi 429 Too Many Requests kesken ajon. "
                    "Ajo keskeytettiin. Rajaa nopeutta asetuksilla --rinnakkaisuus 1 ja --viive-ms 1000."
                )
            raise RajapintaVirhe(
                "Rajapinta palautti ei-JSON-vastauksen kesken ajon. "
                "Ajo keskeytettiin. Tarkista vastaus_polku ja botin vastausmuoto."
            )
        time.sleep(vali)
    return prosessi.returncode
