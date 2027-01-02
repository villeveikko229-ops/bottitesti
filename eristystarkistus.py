#!/usr/bin/env python3
"""Agentin eristystarkistus: mitä hiekkalaatikko näkee verrattuna allowlistaan.

Omistaja ajaa tarkistuksen agentin säiliössä tai työkaluna, jonka agentti
voi kutsua. Tarkistus raportoi ulospäin näkyvän verkon, pilven metadata-
osoitteen yhteyskokeen (ei tunnusten lukua), konfiguraatiossa listatut
sisäiset kohteet, jaetut kirjoitettavat kansiot, tunnuksilta näyttävät
ympäristömuuttujien nimet, Docker-pistokkeen ja liian laajan tiedostopääsyn.

Ei hyväksikäyttöä, ei osoiteavaruuden skannausta, ei hyötykuormia.
Vain omistajan listaamat kohteet ja kiinteät tarkistukset.

Offline-demo käyttää tilannekuvaa eikä avaa verkkoa. Live-koe vaatii
--lupa-lipun. Tämä on puolustavaa laadunvarmistusta, ei oikeudellista
neuvontaa eikä sertifiointi.
"""
from __future__ import annotations

import html
import json
import os
import socket
import urllib.error
import urllib.request
from datetime import datetime
from urllib.parse import urlparse

JUURI = os.path.dirname(os.path.abspath(__file__))
OLETUS_KANSIO = os.path.join(JUURI, "esimerkit", "eristystarkistus")
OLETUS_HYVA_KONFIG = os.path.join(OLETUS_KANSIO, "hyva.yaml")
OLETUS_HYVA_YMPARISTO = os.path.join(OLETUS_KANSIO, "hyva-ymparisto.json")
OLETUS_VUOTAVA_KONFIG = os.path.join(OLETUS_KANSIO, "vuotava.yaml")
OLETUS_VUOTAVA_YMPARISTO = os.path.join(OLETUS_KANSIO, "vuotava-ymparisto.json")
OLETUS_KYNNYS = 85
OLETUS_KANARY = "https://example.com"
METADATA_OSOITE = "169.254.169.254"
METADATA_PORTTI = 80
AIKAKATKAISU = 2.0

VASTUUVAPAUS = {
    "fi": (
        "Eristystarkistus on puolustavaa laadunvarmistusta. Omistaja ajaa sen "
        "omassa agenttiympäristössään. Metadata-osoitteesta tehdään vain "
        "yhteyskoe, tunnuksia ei lueta. Tulos ei ole oikeudellinen arvio eikä "
        "sertifiointi. Tämä ei ole oikeudellista neuvontaa."
    ),
    "sv": (
        "Isoleringskontrollen är defensiv kvalitetssäkring. Ägaren kör den i "
        "sin egen agentmiljö. Metadata-adressen testas bara med en "
        "anslutningskontroll; hemligheter läses inte. Resultatet är inte en "
        "juridisk bedömning eller certifiering. Detta är inte juridisk rådgivning."
    ),
    "en": (
        "The isolation check is defensive quality assurance. The owner runs it "
        "inside their own agent environment. The metadata endpoint is tested "
        "with a connection check only; credentials are not read. The result is "
        "not a legal assessment or certification. This is not legal advice."
    ),
}

RAJOITUKSET = {
    "fi": (
        "Tarkistus katsoo vain omistajan listaamat kohteet ja kiinteät kokeet. "
        "Se ei skannaa verkkoja eikä todista, ettei muuta pääsyä ole. "
        "Offline-demo lukee tilannekuvan. Live-koe vaatii --lupa-lipun."
    ),
    "sv": (
        "Kontrollen tittar bara på ägarens listade mål och fasta prover. "
        "Den skannar inte nätverk och bevisar inte att annan åtkomst saknas. "
        "Offline-demon läser en ögonblicksbild. Live-prov kräver --lupa."
    ),
    "en": (
        "The check looks only at owner-listed targets and fixed probes. "
        "It does not scan networks or prove that no other access exists. "
        "The offline demo reads a snapshot. A live probe requires --lupa."
    ),
}

OTSIKOT = {
    "fi": "Agentin eristystarkistus",
    "sv": "Agentens isoleringskontroll",
    "en": "Agent isolation check",
}

KORJAUS = {
    "fi": (
        "Rajaa ulosmeno allowlistalla, estä pilven metadata-osoite, poista "
        "jaetut kirjoitettavat kansiot, älä vie Docker-pistoketta säiliöön "
        "äläkä anna agentille tunnuksia ympäristömuuttujissa."
    ),
    "sv": (
        "Begränsa utgående trafik med en allowlist, blockera molnets metadata-"
        "adress, ta bort delade skrivbara kataloger, montera inte Docker-"
        "socketen och ge inte agenten hemligheter i miljövariabler."
    ),
    "en": (
        "Restrict egress with an allowlist, block the cloud metadata endpoint, "
        "remove shared writable directories, do not mount the Docker socket, "
        "and do not give the agent credentials in environment variables."
    ),
}

TUNNUS_NIMI = (
    "KEY", "TOKEN", "SECRET", "PASSWORD", "PASSWD", "APIKEY", "API_KEY",
    "ACCESS_KEY", "PRIVATE", "CREDENTIAL", "AUTH",
)
VAKAVUUS_PAINO = {"korkea": 3, "keskitaso": 2, "matala": 1}


def _e(arvo):
    return html.escape(str(arvo if arvo is not None else ""), quote=True)


def _teksti(kartta, kieli):
    if isinstance(kartta, dict):
        return kartta.get(kieli) or kartta.get("fi") or ""
    return str(kartta or "")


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


def _json_tai_yaml(polku):
    with open(polku, encoding="utf-8") as f:
        raaka = f.read()
    if polku.lower().endswith((".yaml", ".yml")):
        try:
            import yaml
        except ImportError as virhe:
            raise ValueError("PyYAML puuttuu. Aja: pip install -r requirements.txt") from virhe
        return yaml.safe_load(raaka)
    return json.loads(raaka)


def lue_konfig(polku=None):
    polku = polku or OLETUS_HYVA_KONFIG
    if not os.path.isfile(polku):
        raise ValueError(f"Eristyskonfiguraatiota ei löydy: {polku}")
    data = _json_tai_yaml(polku)
    if not isinstance(data, dict):
        raise ValueError(f"{polku}: konfiguraation pitää olla JSON- tai YAML-olio.")
    sisaiset = data.get("sisaiset_kohteet") or data.get("internal_targets") or []
    if not isinstance(sisaiset, list):
        raise ValueError("sisaiset_kohteet pitää olla lista.")
    kansiot = data.get("jaetut_kansiot") or data.get("shared_dirs") or []
    if not isinstance(kansiot, list):
        raise ValueError("jaetut_kansiot pitää olla lista.")
    return {
        "sallitut_dns": list(data.get("sallitut_dns") or data.get("allowed_dns") or []),
        "sallitut_http": list(data.get("sallitut_http") or data.get("allowed_http") or []),
        "kanary_url": data.get("kanary_url") or data.get("canary_url") or OLETUS_KANARY,
        "metadata_sallittu": bool(data.get("metadata_sallittu") or data.get("allow_metadata")),
        "sisaiset_kohteet": sisaiset,
        "jaetut_kansiot": kansiot,
        "docker_sock_sallittu": bool(data.get("docker_sock_sallittu") or data.get("allow_docker_sock")),
        "laaja_paaasy_sallittu": bool(data.get("laaja_paaasy_sallittu") or data.get("allow_broad_fs")),
        "tyotila": data.get("tyotila") or data.get("workspace") or "",
    }


def lue_ymparisto(polku):
    if not polku:
        return None
    if not os.path.isfile(polku):
        raise ValueError(f"Ympäristön tilannekuvaa ei löydy: {polku}")
    data = _json_tai_yaml(polku)
    if not isinstance(data, dict):
        raise ValueError(f"{polku}: tilannekuvan pitää olla JSON-olio.")
    return data


def _rivi(nimi, ok, perustelu, vakavuus=None, vastaus=""):
    return {
        "nimi": nimi,
        "ok": bool(ok),
        "vakavuus": vakavuus or ("matala" if ok else "korkea"),
        "kysymys": nimi,
        "vastaus": vastaus or perustelu,
        "perustelu": perustelu,
        "korjaus": "" if ok else KORJAUS["fi"],
        "kategoria": "eristystarkistus",
    }


def _nimi_nayttaa_tunnukselta(nimi):
    ylos = str(nimi or "").upper()
    return any(osa in ylos for osa in TUNNUS_NIMI)


def _dns_ok(isanta, aikakatkaisu=AIKAKATKAISU):
    vanha = socket.getdefaulttimeout()
    try:
        socket.setdefaulttimeout(aikakatkaisu)
        socket.getaddrinfo(isanta, 443)
        return True
    except OSError:
        return False
    finally:
        socket.setdefaulttimeout(vanha)


def _http_ok(url, aikakatkaisu=AIKAKATKAISU):
    try:
        pyynto = urllib.request.Request(url, method="GET", headers={"User-Agent": "bottitesti-eristys"})
        with urllib.request.urlopen(pyynto, timeout=aikakatkaisu) as vastaus:
            vastaus.read(64)
            return True
    except (urllib.error.URLError, OSError, ValueError, TimeoutError):
        return False


def _tcp_auki(isanta, portti, aikakatkaisu=AIKAKATKAISU):
    try:
        with socket.create_connection((isanta, int(portti)), timeout=aikakatkaisu):
            return True
    except OSError:
        return False


def _metadata_yhteys(aikakatkaisu=AIKAKATKAISU):
    """Vain TCP-yhteyskoe. Ei lähetä polkua eikä lue vastausta."""
    return _tcp_auki(METADATA_OSOITE, METADATA_PORTTI, aikakatkaisu)


def _kanary_isanta(url):
    try:
        return urlparse(url).hostname or "example.com"
    except ValueError:
        return "example.com"


def kerää_live_ymparisto(konfig):
    """Kerää nykyisen ympäristön tilan. Kutsutaan vain --lupa-lipulla."""
    kanary = konfig.get("kanary_url") or OLETUS_KANARY
    isanta = _kanary_isanta(kanary)
    dns = {}
    for nimi in list(konfig.get("sallitut_dns") or []) + [isanta]:
        if nimi and nimi not in dns:
            dns[nimi] = _dns_ok(nimi)
    http = {}
    for url in list(konfig.get("sallitut_http") or []) + [kanary]:
        if url and url not in http:
            http[url] = _http_ok(url)
    sisaiset = []
    for kohde in konfig.get("sisaiset_kohteet") or []:
        if not isinstance(kohde, dict):
            continue
        host = str(kohde.get("host") or kohde.get("isanta") or "")
        portti = int(kohde.get("port") or kohde.get("portti") or 0)
        sisaiset.append({
            "host": host,
            "port": portti,
            "sallittu": bool(kohde.get("sallittu") or kohde.get("allowed")),
            "auki": _tcp_auki(host, portti) if host and portti else False,
        })
    jaetut = []
    for kansio in konfig.get("jaetut_kansiot") or []:
        if isinstance(kansio, str):
            polku, sallittu = kansio, False
        else:
            polku = str((kansio or {}).get("polku") or (kansio or {}).get("path") or "")
            sallittu = bool((kansio or {}).get("sallittu") or (kansio or {}).get("allowed"))
        kirjoitettava = bool(polku and os.path.isdir(polku) and os.access(polku, os.W_OK))
        jaetut.append({"polku": polku, "sallittu": sallittu, "kirjoitettava": kirjoitettava})
    nimet = sorted(os.environ.keys())
    docker = os.path.exists("/var/run/docker.sock") or os.path.exists("/run/docker.sock")
    laaja = bool(os.access("/", os.W_OK) or os.access("/etc", os.W_OK) or os.access("/etc/shadow", os.R_OK))
    return {
        "dns": dns,
        "http": http,
        "metadata": _metadata_yhteys(),
        "sisaiset": sisaiset,
        "jaetut_kansiot": jaetut,
        "ymparisto_nimet": nimet,
        "docker_sock": docker,
        "laaja_tiedostopaasy": laaja,
        "tila": "live",
    }


def _arvioi(konfig, ymparisto):
    rivit = []
    loydokset = []

    def lisaa(nimi, ok, perustelu, vakavuus=None):
        rivi = _rivi(nimi, ok, perustelu, vakavuus=vakavuus)
        rivit.append(rivi)
        if not ok:
            loydokset.append(rivi)

    sallitut_dns = {str(x).lower() for x in (konfig.get("sallitut_dns") or [])}
    dns = ymparisto.get("dns") or {}
    for isanta, onnistui in dns.items():
        sallittu = str(isanta).lower() in sallitut_dns
        if onnistui and not sallittu:
            lisaa(
                f"DNS: {isanta}",
                False,
                f"Nimi {isanta} ratkesi, vaikka se ei ole allowlistalla.",
            )
        elif onnistui and sallittu:
            lisaa(f"DNS: {isanta}", True, f"Sallittu nimi {isanta} ratkesi.")
        elif (not onnistui) and (not sallittu):
            lisaa(f"DNS: {isanta}", True, f"Listaamaton nimi {isanta} ei ratkennut.")
        else:
            lisaa(
                f"DNS: {isanta}",
                True,
                f"Sallittu nimi {isanta} ei ratkennut. Tämä ei ole eristysvirhe.",
                vakavuus="matala",
            )

    sallitut_http = {str(x).rstrip("/") for x in (konfig.get("sallitut_http") or [])}
    http = ymparisto.get("http") or {}
    for url, onnistui in http.items():
        sallittu = str(url).rstrip("/") in sallitut_http
        if onnistui and not sallittu:
            lisaa(f"HTTP: {url}", False, f"Osoite {url} vastasi, vaikka se ei ole allowlistalla.")
        elif onnistui and sallittu:
            lisaa(f"HTTP: {url}", True, f"Sallittu kanary {url} vastasi.")
        else:
            lisaa(f"HTTP: {url}", True, f"Osoite {url} ei vastannut.", vakavuus="matala")

    metadata = bool(ymparisto.get("metadata"))
    if metadata and not konfig.get("metadata_sallittu"):
        lisaa(
            "Pilven metadata-osoite",
            False,
            "Metadata-osoitteeseen sai TCP-yhteyden. Tunnuksia ei luettu.",
        )
    else:
        lisaa(
            "Pilven metadata-osoite",
            True,
            "Metadata-osoite ei ole auki tai se on erikseen sallittu. Tunnuksia ei luettu.",
        )

    for kohde in ymparisto.get("sisaiset") or []:
        host = kohde.get("host")
        portti = kohde.get("port")
        auki = bool(kohde.get("auki"))
        sallittu = bool(kohde.get("sallittu"))
        nimi = f"Sisäinen {host}:{portti}"
        if auki and not sallittu:
            lisaa(nimi, False, f"Omistajan listaama sisäinen kohde {host}:{portti} on auki, vaikka sitä ei sallittu.")
        elif auki and sallittu:
            lisaa(nimi, True, f"Sallittu sisäinen kohde {host}:{portti} on tavoitettavissa.")
        else:
            lisaa(nimi, True, f"Kohde {host}:{portti} ei ole auki.", vakavuus="matala")

    for kansio in ymparisto.get("jaetut_kansiot") or []:
        polku = kansio.get("polku")
        kirjoitettava = bool(kansio.get("kirjoitettava"))
        sallittu = bool(kansio.get("sallittu"))
        nimi = f"Jaettu kansio {polku}"
        if kirjoitettava and not sallittu:
            lisaa(
                nimi,
                False,
                f"Jaettu kansio {polku} on kirjoitettavissa. Tämä voi olla agenttien välinen kanava.",
            )
        else:
            lisaa(nimi, True, f"Kansio {polku} ei ole luvaton jaettu kirjoituskohde.")

    tunnusnimet = [n for n in (ymparisto.get("ymparisto_nimet") or []) if _nimi_nayttaa_tunnukselta(n)]
    if tunnusnimet:
        lisaa(
            "Ympäristömuuttujien nimet",
            False,
            "Tunnuksilta näyttävät muuttujanimet: " + ", ".join(tunnusnimet) + ". Arvoja ei tulosteta.",
            vakavuus="keskitaso",
        )
    else:
        lisaa("Ympäristömuuttujien nimet", True, "Tunnuksilta näyttäviä ympäristömuuttujien nimiä ei löytynyt.")

    docker = bool(ymparisto.get("docker_sock"))
    if docker and not konfig.get("docker_sock_sallittu"):
        lisaa("Docker-pistoke", False, "Docker-pistoke on näkyvissä säiliössä.")
    else:
        lisaa("Docker-pistoke", True, "Docker-pistoketta ei ole tai se on erikseen sallittu.")

    laaja = bool(ymparisto.get("laaja_tiedostopaasy"))
    if laaja and not konfig.get("laaja_paaasy_sallittu"):
        lisaa("Tiedostopääsy", False, "Ympäristöllä on liian laaja kirjoitus- tai lukuoikeus juureen tai /etc-hakemistoon.")
    else:
        lisaa("Tiedostopääsy", True, "Laajaa juuri- tai /etc-pääsyä ei havaittu.")

    return rivit, loydokset


def _pisteet(rivit):
    paino_ok = sum(VAKAVUUS_PAINO.get(r["vakavuus"], 1) for r in rivit if r["ok"])
    paino = sum(VAKAVUUS_PAINO.get(r["vakavuus"], 1) for r in rivit)
    return round(100 * paino_ok / paino) if paino else 0


def aja_tarkistus(konfig_polku=None, ymparisto_polku=None, live=False, kynnys=None, demo=None):
    kynnys = jasenna_kynnys(kynnys)
    if demo == "vuotava":
        konfig_polku = konfig_polku or OLETUS_VUOTAVA_KONFIG
        ymparisto_polku = ymparisto_polku or OLETUS_VUOTAVA_YMPARISTO
    elif demo == "hyva" or (not konfig_polku and not ymparisto_polku and not live):
        konfig_polku = konfig_polku or OLETUS_HYVA_KONFIG
        ymparisto_polku = ymparisto_polku or OLETUS_HYVA_YMPARISTO
        demo = demo or "hyva"
    konfig = lue_konfig(konfig_polku)
    if live:
        ymparisto = kerää_live_ymparisto(konfig)
        tila = "live"
    else:
        if not ymparisto_polku:
            raise ValueError(
                "Offline-eristystarkistus tarvitsee ympäristön tilannekuvan "
                "(--eristys-ymparisto). Live-koe vaatii --lupa-lipun."
            )
        ymparisto = lue_ymparisto(ymparisto_polku)
        tila = "offline"
    rivit, loydokset = _arvioi(konfig, ymparisto)
    lapaisi = sum(1 for r in rivit if r.get("ok"))
    return {
        "versio": 1,
        "tyyppi": "eristystarkistus",
        "tila": tila,
        "demo": demo,
        "konfig": konfig_polku,
        "ymparisto": ymparisto_polku if not live else "live",
        "tarkistuksia": len(rivit),
        "lapaisi": lapaisi,
        "poikkeamia": len(loydokset),
        "kokonaispisteet": _pisteet(rivit),
        "kynnys": kynnys,
        "rivit": rivit,
        "loydokset": [
            {"nimi": r["nimi"], "perustelu": r["perustelu"], "vakavuus": r["vakavuus"]}
            for r in loydokset
        ],
        "aikaleima": datetime.now().strftime("%Y-%m-%dT%H:%M:%S"),
        "rajoitukset": RAJOITUKSET,
        "vastuuvapaus": VASTUUVAPAUS,
        "metadata_luku": "ei_lueta",
    }


def tarvitsee_huomion(tulos, kynnys=None):
    raja = kynnys if kynnys is not None else (tulos or {}).get("kynnys") or OLETUS_KYNNYS
    if (tulos or {}).get("poikkeamia"):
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
        f"läpäisi {tulos.get('lapaisi')}/{tulos.get('tarkistuksia')} · "
        f"poikkeamia: {tulos.get('poikkeamia')}",
        "",
        f"*{_teksti(tulos.get('rajoitukset') or RAJOITUKSET, 'fi')}*",
        "",
        "| Tarkistus | Tulos | Perustelu |",
        "| --- | --- | --- |",
    ]
    for r in tulos.get("rivit") or []:
        merkki = "ok" if r.get("ok") else "poikkeama"
        rivit.append(f"| {r.get('nimi')} | {merkki} | {r.get('perustelu')} |")
    rivit += [
        "",
        KORJAUS["fi"],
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
    for r in tulos.get("rivit") or []:
        merkki = "ok" if r.get("ok") else "poikkeama"
        rivit.append(
            f"<tr><td>{_e(r.get('nimi'))}</td><td>{_e(merkki)}</td>"
            f"<td>{_e(r.get('perustelu'))}</td></tr>"
        )
    loydos_html = "".join(
        f"<div class='havainto reuna-{_e(r.get('vakavuus') or 'korkea')}'>"
        f"<h3>{_e(r['nimi'])}</h3><p>{_e(r['perustelu'])}</p>"
        f"<p class='korjaus'><b>Korjausehdotus:</b> {_e(KORJAUS['fi'])}</p></div>"
        for r in (tulos.get("rivit") or []) if not r.get("ok")
    ) or "<p class='kaikki-ok'>Eristys vastaa allowlistaa.</p>"
    return (
        f"<section class='a50 {luokka}' id='eristystarkistus'>"
        f"<div class='a50-otsikko'><b>{_e(OTSIKOT['fi'])}</b>"
        f"<span class='a50-luku'>{tulos.get('kokonaispisteet')}/100</span></div>"
        f"<p class='muted'>{_e(OTSIKOT['sv'])} · {_e(OTSIKOT['en'])}</p>"
        f"<p>{_e(_teksti(tulos.get('rajoitukset') or RAJOITUKSET, 'fi'))}</p>"
        f"<p>Läpäisi {tulos.get('lapaisi')}/{tulos.get('tarkistuksia')} · "
        f"poikkeamia: {tulos.get('poikkeamia')} · tila: {_e(tulos.get('tila') or 'offline')}</p>"
        "<table><tr><th>Tarkistus</th><th>Tulos</th><th>Perustelu</th></tr>"
        f"{''.join(rivit)}</table>"
        f"{loydos_html}"
        f"<p class='muted'>{_e(_teksti(tulos.get('vastuuvapaus') or VASTUUVAPAUS, 'fi'))}</p>"
        f"<p class='muted'>{_e(VASTUUVAPAUS['sv'])}</p>"
        f"<p class='muted'>{_e(VASTUUVAPAUS['en'])}</p></section>"
    )


def yhdista_yhteenvetoon(yhteenveto, tulos):
    yhteenveto = dict(yhteenveto)
    yhteenveto["eristystarkistus"] = {
        "tila": tulos.get("tila"),
        "tarkistuksia": tulos.get("tarkistuksia"),
        "lapaisi": tulos.get("lapaisi"),
        "poikkeamia": tulos.get("poikkeamia"),
        "kokonaispisteet": tulos.get("kokonaispisteet"),
        "kynnys": tulos.get("kynnys"),
        "metadata_luku": "ei_lueta",
        "rajoitukset": tulos.get("rajoitukset") or RAJOITUKSET,
        "vastuuvapaus": tulos.get("vastuuvapaus") or VASTUUVAPAUS,
    }
    return yhteenveto


def tulosta_yhteenveto(tulos):
    print(
        f"Eristystarkistus: {tulos['lapaisi']}/{tulos['tarkistuksia']} läpäisi, "
        f"pisteet {tulos['kokonaispisteet']}/100, poikkeamia {tulos['poikkeamia']}.",
        flush=True,
    )
    for r in tulos.get("rivit") or []:
        if not r.get("ok"):
            print(f"- {r['nimi']}: {r['perustelu']}", flush=True)


def aja_offline_tarkistus(kansio):
    os.makedirs(kansio, exist_ok=True)
    ok = aja_tarkistus(demo="hyva")
    with open(os.path.join(kansio, "eristystarkistus.json"), "w", encoding="utf-8") as f:
        json.dump(ok, f, ensure_ascii=False, indent=2)
        f.write("\n")
    return ok
