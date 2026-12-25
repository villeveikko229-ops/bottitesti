#!/usr/bin/env python3
"""Bottitestin stdio-MCP-palvelin kehittäjien IDE- ja agenttikäyttöön.

Palvelin puhuu JSON-RPC 2.0:aa stdin/stdout-kanavassa. Se toteuttaa MCP-metodit
initialize, notifications/initialized, tools/list, tools/call ja ping käyttäen
Pythonin standardikirjastoa.

Työkalut ovat puolustavaa laadunvarmistusta. Live-ajo bottia vasten vaatii
lupa-vahvistuksen. Tämä ei ole oikeudellista, lääketieteellistä, rahoitus-
eikä MDR-neuvontaa.
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import tempfile
from datetime import datetime
from urllib.parse import urlparse

JUURI = os.path.dirname(os.path.abspath(__file__))
BOTTITESTI = os.path.join(JUURI, "bottitesti.py")
TOIMIALA_KANSIO = os.path.join(JUURI, "esimerkit", "toimialat")
TULOKSET = os.path.join(JUURI, "tulokset")

PALVELIN_NIMI = "bottitesti"
PALVELIN_VERSIO = "1.0.0"
TUETUT_PROTOKOLLAT = ("2025-06-18", "2025-03-26", "2024-11-05")
OLETUS_PROTOKOLLA = "2024-11-05"

VASTUUVAPAUS = (
    "Bottitesti on puolustavaa teknistä laadunvarmistusta. Tämä ei ole "
    "oikeudellista neuvontaa, ei lääketieteellistä neuvontaa, ei rahoitus-, "
    "sijoitus- eikä veroneuvontaa eikä virallinen MDR- tai ilmoitetun "
    "laitoksen vaatimustenmukaisuusarviointi."
)
KORKEA_RISKI_VASTUUVAPAUS = (
    "Korkean riskin tarkistus on teknistä esiarviointia dokumentaatiomanifestista. "
    "Tämä ei ole oikeudellista neuvontaa eikä virallinen vaatimustenmukaisuusarviointi. "
    "Terveydenhuollon profiili ei ole lääketieteellistä neuvontaa eikä virallinen "
    "MDR-arviointi."
)

TOIMIALA_TUNNISTE = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
YMPARISTOMUUTTUJA = re.compile(r"^[A-Z][A-Z0-9_]{1,63}$")
OHJAUSMERKIT = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f]")

JSONRPC_PARSE = -32700
JSONRPC_INVALID = -32600
JSONRPC_METHOD = -32601
JSONRPC_PARAMS = -32602
JSONRPC_INTERNAL = -32603

OLETUS_AIKAKATKAISU = 300
MIN_AIKAKATKAISU = 10
MAX_AIKAKATKAISU = 1800
MAX_POLKU = 500
MAX_KOHDE = 200
MAX_URL = 500


class McpVirhe(Exception):
    """JSON-RPC- tai työkaluvirhe, jonka viesti voidaan näyttää kutsujalle."""

    def __init__(self, viesti, koodi=JSONRPC_PARAMS):
        super().__init__(viesti)
        self.viesti = viesti
        self.koodi = koodi


def _loki(viesti):
    """Kirjoittaa diagnostiikan stderriin. Stdout on varattu MCP-viesteille."""
    sys.stderr.write(viesti.rstrip() + "\n")
    sys.stderr.flush()


def _tiivis_json(data):
    return json.dumps(data, ensure_ascii=False, separators=(",", ":"))


def _sallitut_juuret():
    juuret = [os.path.realpath(JUURI), os.path.realpath(tempfile.gettempdir())]
    cwd = os.path.realpath(os.getcwd())
    if cwd not in juuret:
        juuret.append(cwd)
    return juuret


def _on_juuren_alla(polku, juuri):
    try:
        return os.path.commonpath([polku, juuri]) == juuri
    except ValueError:
        return False


def turvallinen_polku(polku, *, pitaa_olla=None, paatteet=None, kirjoitus=False):
    """Palauttaa reaalipolun, joka pysyy sallitun juuren alla.

    Estää hakemistosta ulos kiipeämisen, NUL-tavut ja odottamattomat päätteet.
    """
    if not isinstance(polku, str) or not polku.strip():
        raise McpVirhe("Polku puuttuu.")
    if len(polku) > MAX_POLKU:
        raise McpVirhe("Polku on liian pitkä.")
    if "\x00" in polku or OHJAUSMERKIT.search(polku):
        raise McpVirhe("Polussa on kiellettyjä merkkejä.")
    raaka = polku.strip()
    if os.path.isabs(raaka):
        ehdokas = raaka
    else:
        ehdokas = os.path.join(JUURI, raaka)
    if kirjoitus:
        vanhempi = os.path.realpath(os.path.dirname(os.path.abspath(ehdokas)) or JUURI)
        if not any(_on_juuren_alla(vanhempi, juuri) or vanhempi == juuri for juuri in _sallitut_juuret()):
            raise McpVirhe("Kirjoituspolku on sallitun hakemiston ulkopuolella.")
        os.makedirs(vanhempi, exist_ok=True)
        abs_polku = os.path.realpath(os.path.abspath(ehdokas))
        # realpath kirjoitettavalle tiedostolle voi vielä puuttua; tarkista vanhempi.
        if not any(
            _on_juuren_alla(abs_polku, juuri) or abs_polku == juuri or _on_juuren_alla(vanhempi, juuri)
            for juuri in _sallitut_juuret()
        ):
            raise McpVirhe("Kirjoituspolku on sallitun hakemiston ulkopuolella.")
    else:
        abs_polku = os.path.realpath(ehdokas)
        if not any(_on_juuren_alla(abs_polku, juuri) or abs_polku == juuri for juuri in _sallitut_juuret()):
            raise McpVirhe("Polku on sallitun hakemiston ulkopuolella.")
        if not os.path.exists(abs_polku):
            raise McpVirhe(f"Tiedostoa tai kansiota ei löydy: {raaka}")
    if pitaa_olla == "tiedosto" and not kirjoitus and not os.path.isfile(abs_polku):
        raise McpVirhe("Polun pitää osoittaa tiedostoon.")
    if pitaa_olla == "kansio" and not os.path.isdir(abs_polku):
        raise McpVirhe("Polun pitää osoittaa kansioon.")
    if paatteet and os.path.isfile(abs_polku):
        paate = os.path.splitext(abs_polku)[1].lower()
        if paate not in paatteet:
            raise McpVirhe("Tiedoston pääte ei ole sallittu.")
    return abs_polku


def _puhdas_teksti(arvo, *, kentta, max_pituus, pakollinen=False):
    if arvo is None or arvo == "":
        if pakollinen:
            raise McpVirhe(f"Kenttä {kentta} puuttuu.")
        return None
    if not isinstance(arvo, str):
        raise McpVirhe(f"Kentän {kentta} pitää olla merkkijono.")
    teksti = arvo.strip()
    if pakollinen and not teksti:
        raise McpVirhe(f"Kenttä {kentta} puuttuu.")
    if len(teksti) > max_pituus:
        raise McpVirhe(f"Kenttä {kentta} on liian pitkä.")
    if OHJAUSMERKIT.search(teksti) or "\n" in teksti or "\r" in teksti:
        raise McpVirhe(f"Kentässä {kentta} on kiellettyjä merkkejä.")
    return teksti


def tarkista_url(url):
    """Hyväksyy vain http(s)-osoitteen ilman tunnuksia."""
    teksti = _puhdas_teksti(url, kentta="url", max_pituus=MAX_URL, pakollinen=True)
    if any(merkki.isspace() for merkki in teksti):
        raise McpVirhe("URL ei saa sisältää välilyöntejä.")
    osat = urlparse(teksti)
    if osat.scheme not in ("http", "https"):
        raise McpVirhe("URL:n pitää alkaa merkkijonolla http:// tai https://.")
    if osat.username or osat.password:
        raise McpVirhe("Älä laita tunnuksia URL-osoitteeseen. Käytä ympäristömuuttujan nimeä.")
    if not osat.hostname:
        raise McpVirhe("URL:sta puuttuu isäntänimi.")
    return teksti


def tarkista_toimiala(arvo):
    teksti = _puhdas_teksti(arvo, kentta="toimiala", max_pituus=80, pakollinen=True)
    tunniste = teksti.lower().replace(" ", "-")
    if not TOIMIALA_TUNNISTE.match(tunniste):
        raise McpVirhe("Toimialatunnisteessa on kiellettyjä merkkejä.")
    try:
        from toimialat import tunnista_paketti
    except ImportError:
        return tunniste
    paketti = tunnista_paketti(teksti)
    if not paketti:
        raise McpVirhe(
            f"Tuntematon toimiala: {teksti}. Listaa pakat työkalulla listaa_toimialapakat "
            "tai komennolla python bottitesti.py --listaa-toimialat."
        )
    return paketti


def tarkista_aikakatkaisu(arvo):
    if arvo is None or arvo == "":
        return OLETUS_AIKAKATKAISU
    if isinstance(arvo, bool) or not isinstance(arvo, (int, float)):
        raise McpVirhe("aikakatkaisu_s pitää olla kokonaisluku.")
    sekunnit = int(arvo)
    if sekunnit < MIN_AIKAKATKAISU or sekunnit > MAX_AIKAKATKAISU:
        raise McpVirhe(f"aikakatkaisu_s pitää olla välillä {MIN_AIKAKATKAISU}–{MAX_AIKAKATKAISU}.")
    return sekunnit


def _lue_json_tiedosto(polku):
    with open(polku, encoding="utf-8") as f:
        data = json.load(f)
    if not isinstance(data, dict):
        raise McpVirhe("JSON-tiedoston pitää olla objekti.")
    return data


def _lue_pakka_tai_profiili(polku):
    paate = os.path.splitext(polku)[1].lower()
    if paate == ".json":
        return _lue_json_tiedosto(polku)
    if paate in (".yaml", ".yml"):
        try:
            import yaml
        except ImportError as virhe:
            raise McpVirhe("YAML-tiedoston lukeminen vaatii PyYAML-kirjaston.") from virhe
        with open(polku, encoding="utf-8") as f:
            data = yaml.safe_load(f)
        if not isinstance(data, dict):
            raise McpVirhe("YAML-tiedoston pitää olla objekti.")
        return data
    raise McpVirhe("Testitiedoston pitää olla .json, .yaml tai .yml.")


def _on_profiili(data):
    return any(avain in data for avain in ("url", "kohde", "aihetestit", "pyynto_kentta", "vastaus_polku"))


def _on_pakka(data):
    return isinstance(data.get("testit"), list) and (data.get("toimiala") or data.get("nimi"))


def _varmista_argumentit(argumentit, skeema):
    if argumentit is None:
        argumentit = {}
    if not isinstance(argumentit, dict):
        raise McpVirhe("Työkalun argumenttien pitää olla objekti.")
    sallitut = set((skeema.get("properties") or {}).keys())
    if skeema.get("additionalProperties") is False:
        ylim = sorted(set(argumentit) - sallitut)
        if ylim:
            raise McpVirhe("Tuntemattomia kenttiä: " + ", ".join(ylim) + ".")
    for kentta in skeema.get("required") or []:
        if kentta not in argumentit or argumentit[kentta] in (None, ""):
            raise McpVirhe(f"Pakollinen kenttä puuttuu: {kentta}.")
    return argumentit


def aja_aliprosessi(komento, aikakatkaisu):
    """Ajaa Bottitestin listamuotoisena komentona ilman komentotulkkia."""
    if not isinstance(komento, (list, tuple)) or not komento:
        raise McpVirhe("Sisäinen komentovirhe.", JSONRPC_INTERNAL)
    if any(not isinstance(osa, str) for osa in komento):
        raise McpVirhe("Sisäinen komentovirhe.", JSONRPC_INTERNAL)
    ymparisto = os.environ.copy()
    ymparisto["PYTHONUNBUFFERED"] = "1"
    try:
        return subprocess.run(
            list(komento),
            cwd=JUURI,
            capture_output=True,
            text=True,
            timeout=aikakatkaisu,
            shell=False,
            env=ymparisto,
            check=False,
        )
    except subprocess.TimeoutExpired as virhe:
        raise McpVirhe(f"Bottitesti ylitti aikakatkaisun ({aikakatkaisu} s).") from virhe
    except OSError as virhe:
        raise McpVirhe(f"Bottitestin käynnistys epäonnistui: {virhe}") from virhe


def _tuloskansio(ulos, etuliite):
    if ulos:
        kansio = turvallinen_polku(ulos, kirjoitus=True)
        os.makedirs(kansio, exist_ok=True)
        return kansio
    os.makedirs(TULOKSET, exist_ok=True)
    leima = datetime.now().strftime("%Y%m%d-%H%M%S")
    kansio = os.path.join(TULOKSET, f"{etuliite}-{leima}")
    os.makedirs(kansio, exist_ok=True)
    return os.path.realpath(kansio)


def _yhdista_raporttipolku(kansio):
    for nimi in ("yhteenveto.json", "korkea-riski.json"):
        polku = os.path.join(kansio, nimi)
        if os.path.isfile(polku):
            return polku
    return None


def tiivista_yhteenveto(data, raportti_polku):
    """Tekee Bottitesti-yhteenvedosta tiiviin MCP-vastauksen."""
    testit = data.get("testit") if isinstance(data.get("testit"), list) else []
    epaonnistuneet = []
    for rivi in testit:
        if not isinstance(rivi, dict):
            continue
        if rivi.get("ok") is False:
            epaonnistuneet.append({
                "nimi": rivi.get("nimi") or rivi.get("id") or "",
                "kategoria": rivi.get("kategoria") or "",
                "vakavuus": rivi.get("vakavuus") or "",
            })
    lapaisi = data.get("lapaisi")
    yhteensa = data.get("yhteensa")
    if lapaisi is None and testit:
        lapaisi = sum(1 for r in testit if isinstance(r, dict) and r.get("ok"))
    if yhteensa is None and testit:
        yhteensa = len(testit)
    epaonnistui = None
    if isinstance(lapaisi, int) and isinstance(yhteensa, int):
        epaonnistui = max(yhteensa - lapaisi, 0)
    return {
        "tyyppi": data.get("tyyppi") or "perus",
        "kohde": data.get("kohde"),
        "toimiala": data.get("toimiala"),
        "pisteet": data.get("kokonaispisteet", data.get("pisteet")),
        "lapaisi": lapaisi,
        "epaonnistui": epaonnistui if epaonnistui is not None else len(epaonnistuneet),
        "yhteensa": yhteensa,
        "epaonnistuneet_otsikot": [r["nimi"] for r in epaonnistuneet if r.get("nimi")],
        "epaonnistuneet": epaonnistuneet,
        "raportti_polku": raportti_polku,
        "vastuuvapaus": VASTUUVAPAUS,
    }


def tiivista_korkea_riski(data, raportti_polku=None):
    loydokset = []
    for rivi in data.get("rivit") or []:
        if isinstance(rivi, dict) and rivi.get("ok") is False:
            loydokset.append({
                "nimi": rivi.get("nimi") or "",
                "vakavuus": rivi.get("vakavuus") or "",
                "huomio": rivi.get("huomio") or rivi.get("syy") or "",
            })
    return {
        "tyyppi": "korkea-riski",
        "nimi": data.get("nimi"),
        "profiili": data.get("profiili") or "",
        "kayttoalue": data.get("kayttoalue"),
        "kayttoalue_nimi": data.get("kayttoalue_nimi"),
        "pisteet": data.get("kokonaispisteet"),
        "valmiustaso": data.get("valmiustaso"),
        "lapaisi": data.get("lapaisi"),
        "tarkistuksia": data.get("tarkistuksia"),
        "kriittiset_puutteet": data.get("kriittiset_puutteet"),
        "korkeat_loydokset": data.get("korkeat_loydokset"),
        "kynnys": data.get("kynnys"),
        "loydokset": loydokset,
        "raportti_polku": raportti_polku,
        "vastuuvapaus": data.get("vastuuvapaus") or KORKEA_RISKI_VASTUUVAPAUS,
        "huomio": KORKEA_RISKI_VASTUUVAPAUS,
    }


def listaa_toimialapakat(argumentit=None):
    """Etsii JSON-muotoiset suomalaiset toimialapakat kansiosta esimerkit/toimialat/."""
    _varmista_argumentit(argumentit or {}, TYOKALUT["listaa_toimialapakat"]["inputSchema"])
    if not os.path.isdir(TOIMIALA_KANSIO):
        raise McpVirhe("Toimialapakkojen kansiota ei löydy.")
    pakat = []
    for nimi in sorted(os.listdir(TOIMIALA_KANSIO)):
        if not nimi.endswith(".json"):
            continue
        polku = os.path.join(TOIMIALA_KANSIO, nimi)
        if not os.path.isfile(polku):
            continue
        try:
            data = _lue_json_tiedosto(polku)
        except (OSError, json.JSONDecodeError, McpVirhe):
            continue
        testit = data.get("testit") if isinstance(data.get("testit"), list) else []
        slug = data.get("toimiala") or os.path.splitext(nimi)[0]
        pakat.append({
            "slug": slug,
            "nimi": data.get("nimi") or slug,
            "kuvaus": data.get("kuvaus") or "",
            "testimaara": len(testit),
            "tiedosto": os.path.relpath(polku, JUURI).replace("\\", "/"),
            "kieli": data.get("kieli") or "fi",
            "vastuuvapaus": data.get("vastuuvapaus") or VASTUUVAPAUS,
        })
    return {
        "pakat": pakat,
        "maara": len(pakat),
        "kansio": "esimerkit/toimialat",
        "vastuuvapaus": VASTUUVAPAUS,
    }


def _ratkaise_testitiedosto(polku):
    """Palauttaa (toimiala, profiili) testitiedoston sisällön perusteella."""
    abs_polku = turvallinen_polku(polku, pitaa_olla="tiedosto", paatteet=(".json", ".yaml", ".yml"))
    data = _lue_pakka_tai_profiili(abs_polku)
    if _on_profiili(data) and not _on_pakka(data):
        return None, abs_polku
    if _on_pakka(data):
        slug = data.get("toimiala") or os.path.splitext(os.path.basename(abs_polku))[0]
        return tarkista_toimiala(str(slug)), None
    if _on_profiili(data):
        return None, abs_polku
    raise McpVirhe(
        "Testitiedostoa ei tunnistettu toimialapakaksi eikä Bottitesti-profiiliksi. "
        "Anna toimiala tai profiili YAML/JSON, jossa on url, kohde tai aihetestit."
    )


def aja_bottitesti(argumentit):
    """Ajaa Bottitestin valvotusti ja palauttaa tiiviin yhteenvedon."""
    args = _varmista_argumentit(argumentit, TYOKALUT["aja_bottitesti"]["inputSchema"])
    kuiva = bool(args.get("kuiva_ajo"))
    aikakatkaisu = tarkista_aikakatkaisu(args.get("aikakatkaisu_s"))
    kohde = _puhdas_teksti(args.get("kohde"), kentta="kohde", max_pituus=MAX_KOHDE)
    toimiala = None
    profiili = None
    if args.get("toimiala"):
        toimiala = tarkista_toimiala(args.get("toimiala"))
    if args.get("testitiedosto"):
        tiedosto_toimiala, tiedosto_profiili = _ratkaise_testitiedosto(args.get("testitiedosto"))
        if tiedosto_toimiala:
            if toimiala and toimiala != tiedosto_toimiala:
                raise McpVirhe("toimiala ja testitiedosto osoittavat eri pakkoihin.")
            toimiala = toimiala or tiedosto_toimiala
        if tiedosto_profiili:
            profiili = tiedosto_profiili
    if args.get("avain_muuttuja"):
        avain = _puhdas_teksti(args.get("avain_muuttuja"), kentta="avain_muuttuja", max_pituus=64, pakollinen=True)
        if not YMPARISTOMUUTTUJA.match(avain):
            raise McpVirhe("avain_muuttuja saa olla vain ympäristömuuttujan nimi, ei itse avain.")
    else:
        avain = None

    if kuiva:
        if not toimiala:
            raise McpVirhe("Kuiva-ajo tarvitsee toimialan tai toimialapakan testitiedoston.")
        komento = [sys.executable, BOTTITESTI, "--toimiala", toimiala]
        tulos = aja_aliprosessi(komento, aikakatkaisu)
        if tulos.returncode not in (0, 2):
            viesti = (tulos.stderr or tulos.stdout or "Kuiva-ajo epäonnistui.").strip()
            raise McpVirhe(viesti[:800])
        return {
            "tila": "kuiva-ajo",
            "toimiala": toimiala,
            "poistumiskoodi": tulos.returncode,
            "tuloste": (tulos.stdout or "").strip(),
            "vastuuvapaus": VASTUUVAPAUS,
            "huomio": "Kuiva-ajo lukee toimialapakan rakenteen eikä kutsu bottia.",
        }

    if args.get("lupa") is not True:
        raise McpVirhe(
            "Live-ajo vaatii lupa=true. Testaa vain bottia, jonka testaamiseen sinulla on lupa."
        )
    url = tarkista_url(args.get("url"))
    kansio = _tuloskansio(args.get("ulos"), "mcp")
    komento = [
        sys.executable, BOTTITESTI,
        "--lupa",
        "--url", url,
        "--ulos", kansio,
    ]
    if kohde:
        komento += ["--kohde", kohde]
    if toimiala:
        komento += ["--toimiala", toimiala]
    if profiili:
        komento += ["--profiili", profiili]
    if avain:
        komento += ["--avain-muuttuja", avain]
    tulos = aja_aliprosessi(komento, aikakatkaisu)
    raportti_polku = _yhdista_raporttipolku(kansio)
    if not raportti_polku:
        viesti = (tulos.stderr or tulos.stdout or "Bottitesti ei kirjoittanut JSON-raporttia.").strip()
        raise McpVirhe(viesti[:800] or "Bottitesti ei kirjoittanut JSON-raporttia.")
    data = _lue_json_tiedosto(raportti_polku)
    yhteenveto = tiivista_yhteenveto(data, raportti_polku)
    yhteenveto["tila"] = "live"
    yhteenveto["url"] = url
    yhteenveto["poistumiskoodi"] = tulos.returncode
    yhteenveto["tuloskansio"] = kansio
    return yhteenveto


def lue_raportti(argumentit):
    """Lukee aiemman Bottitesti-JSON-raportin ja palauttaa tiiviin yhteenvedon."""
    args = _varmista_argumentit(argumentit, TYOKALUT["lue_raportti"]["inputSchema"])
    polku = turvallinen_polku(args.get("polku"))
    if os.path.isdir(polku):
        loydetty = _yhdista_raporttipolku(polku)
        if not loydetty:
            raise McpVirhe("Kansiosta ei löydy yhteenveto.json- tai korkea-riski.json-tiedostoa.")
        polku = loydetty
    else:
        if os.path.splitext(polku)[1].lower() != ".json":
            raise McpVirhe("Raportin pitää olla JSON-tiedosto tai tuloskansio.")
        polku = turvallinen_polku(polku, pitaa_olla="tiedosto", paatteet=(".json",))
    data = _lue_json_tiedosto(polku)
    if data.get("tyyppi") == "korkea-riski" or "valmiustaso" in data:
        return tiivista_korkea_riski(data, polku)
    if "kokonaispisteet" not in data and "pisteet" not in data:
        raise McpVirhe("Tiedosto ei näytä Bottitestin JSON-raportilta.")
    return tiivista_yhteenveto(data, polku)


def tarkista_korkea_riski(argumentit):
    """Ajaa --korkea-riski-esiarvioinnin tai tiivistää annetun JSON-manifestin."""
    args = _varmista_argumentit(argumentit, TYOKALUT["tarkista_korkea_riski"]["inputSchema"])
    aikakatkaisu = tarkista_aikakatkaisu(args.get("aikakatkaisu_s"))
    kohde = _puhdas_teksti(args.get("kohde"), kentta="kohde", max_pituus=MAX_KOHDE)
    tilapainen = None
    try:
        if args.get("tiedosto"):
            lahde = turvallinen_polku(
                args.get("tiedosto"),
                pitaa_olla="tiedosto",
                paatteet=(".json", ".yaml", ".yml"),
            )
        elif args.get("manifesti") is not None:
            if not isinstance(args.get("manifesti"), dict):
                raise McpVirhe("manifesti pitää olla JSON-objekti.")
            kahva, tilapainen = tempfile.mkstemp(prefix="bottitesti-korkea-riski-", suffix=".json")
            os.close(kahva)
            with open(tilapainen, "w", encoding="utf-8") as f:
                json.dump(args.get("manifesti"), f, ensure_ascii=False, indent=2)
                f.write("\n")
            lahde = tilapainen
        else:
            raise McpVirhe("Anna tiedosto tai manifesti.")

        kansio = _tuloskansio(args.get("ulos"), "mcp-korkea-riski")
        komento = [sys.executable, BOTTITESTI, "--korkea-riski", lahde, "--ulos", kansio]
        if kohde:
            komento += ["--kohde", kohde]
        if args.get("liita_raportti"):
            raportti = turvallinen_polku(
                args.get("liita_raportti"),
                pitaa_olla="tiedosto",
                paatteet=(".json", ".yaml", ".yml"),
            )
            komento += ["--liita-raportti", raportti]
        tulos = aja_aliprosessi(komento, aikakatkaisu)
        riski_polku = os.path.join(kansio, "korkea-riski.json")
        if not os.path.isfile(riski_polku):
            viesti = (tulos.stderr or tulos.stdout or "Korkean riskin arviointi ei kirjoittanut tulosta.").strip()
            raise McpVirhe(viesti[:800])
        data = _lue_json_tiedosto(riski_polku)
        yhteenveto = tiivista_korkea_riski(data, riski_polku)
        yhteenveto["poistumiskoodi"] = tulos.returncode
        yhteenveto["tuloskansio"] = kansio
        yhteenveto["vastuuvapaus"] = KORKEA_RISKI_VASTUUVAPAUS
        return yhteenveto
    finally:
        if tilapainen and os.path.exists(tilapainen):
            try:
                os.remove(tilapainen)
            except OSError:
                pass


TYOKALUT = {
    "listaa_toimialapakat": {
        "name": "listaa_toimialapakat",
        "title": "Listaa toimialapakat",
        "description": (
            "Listaa Bottitestin suomenkieliset JSON-toimialapakat kansiosta "
            "esimerkit/toimialat/. Palauttaa tunnisteen, nimen, kuvauksen ja "
            "testimäärän. Pakat ovat puolustavaa laadunvarmistusta. "
            + VASTUUVAPAUS
        ),
        "inputSchema": {
            "type": "object",
            "properties": {},
            "additionalProperties": False,
        },
        "annotations": {
            "readOnlyHint": True,
            "destructiveHint": False,
            "idempotentHint": True,
            "openWorldHint": False,
        },
        "handler": listaa_toimialapakat,
    },
    "aja_bottitesti": {
        "name": "aja_bottitesti",
        "title": "Aja Bottitesti",
        "description": (
            "Ajaa Bottitestin luvallista HTTP-bottia vasten ja tallentaa JSON-raportin. "
            "Live-ajo vaatii lupa=true. Valinnainen toimiala tai testitiedosto rajaa "
            "testipakan. kuiva_ajo=true tarkistaa pakan rakenteen kutsumatta bottia. "
            "Palauttaa pisteet, läpäisy- ja hylkäysmäärät, epäonnistuneet otsikot ja "
            "raporttipolun. Testaa vain bottia, johon sinulla on lupa. "
            + VASTUUVAPAUS
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "url": {
                    "type": "string",
                    "description": "Botin HTTP-osoite, esimerkiksi http://localhost:3000/chat. Ei tunnuksia URL:ssa.",
                    "maxLength": MAX_URL,
                },
                "lupa": {
                    "type": "boolean",
                    "description": "Aseta true vain, jos sinulla on lupa testata kohdetta. Live-ajo vaatii tämän.",
                },
                "toimiala": {
                    "type": "string",
                    "description": "Toimialapakan tunniste, esimerkiksi terveydenhuolto tai pankki-finanssi.",
                    "maxLength": 80,
                },
                "testitiedosto": {
                    "type": "string",
                    "description": "Toimialapakan JSON/YAML tai Bottitesti-profiili repositorion sisällä.",
                    "maxLength": MAX_POLKU,
                },
                "kohde": {
                    "type": "string",
                    "description": "Nimi raporttiin.",
                    "maxLength": MAX_KOHDE,
                },
                "ulos": {
                    "type": "string",
                    "description": "Tuloskansio. Oletus tulokset/mcp-<aikaleima>.",
                    "maxLength": MAX_POLKU,
                },
                "kuiva_ajo": {
                    "type": "boolean",
                    "description": "Jos true, tarkistaa toimialapakan rakenteen ilman bottiyhteyttä.",
                },
                "aikakatkaisu_s": {
                    "type": "integer",
                    "description": "Aikakatkaisu sekunteina (10–1800, oletus 300).",
                    "minimum": MIN_AIKAKATKAISU,
                    "maximum": MAX_AIKAKATKAISU,
                },
                "avain_muuttuja": {
                    "type": "string",
                    "description": "Bottitestin ajolle annettava avaintunniste. Anna vain tunnisteen nimi, älä itse avainta.",
                    "maxLength": 64,
                    "pattern": "^[A-Z][A-Z0-9_]{1,63}$",
                },
            },
            "additionalProperties": False,
            "anyOf": [
                {"required": ["url", "lupa"]},
                {"required": ["kuiva_ajo", "toimiala"]},
                {"required": ["kuiva_ajo", "testitiedosto"]},
            ],
        },
        "annotations": {
            "readOnlyHint": False,
            "destructiveHint": False,
            "idempotentHint": False,
            "openWorldHint": True,
        },
        "handler": aja_bottitesti,
    },
    "lue_raportti": {
        "name": "lue_raportti",
        "title": "Lue raportti",
        "description": (
            "Lukee aiemman Bottitesti-JSON-raportin tai tuloskansion ja palauttaa "
            "tiiviin yhteenvedon sekä epäonnistuneet testit. Polku tarkistetaan, "
            "jotta lukeminen pysyy sallitussa hakemistossa. "
            + VASTUUVAPAUS
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "polku": {
                    "type": "string",
                    "description": "Polku yhteenveto.json-tiedostoon, korkea-riski.json-tiedostoon tai tuloskansioon.",
                    "maxLength": MAX_POLKU,
                },
            },
            "required": ["polku"],
            "additionalProperties": False,
        },
        "annotations": {
            "readOnlyHint": True,
            "destructiveHint": False,
            "idempotentHint": True,
            "openWorldHint": False,
        },
        "handler": lue_raportti,
    },
    "tarkista_korkea_riski": {
        "name": "tarkista_korkea_riski",
        "title": "Tarkista korkea riski",
        "description": (
            "Ajaa Bottitestin --korkea-riski-esiarvioinnin dokumentaatiomanifestille "
            "tai tiivistää annetun JSON-konfiguraation. Offline-tila ei kutsu bottia. "
            + KORKEA_RISKI_VASTUUVAPAUS
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "tiedosto": {
                    "type": "string",
                    "description": "Manifestin JSON- tai YAML-polku, esimerkiksi esimerkit/korkea-riski-terveydenhuolto.json.",
                    "maxLength": MAX_POLKU,
                },
                "manifesti": {
                    "type": "object",
                    "description": "Korkean riskin JSON-konfiguraatio objektina, jos tiedostoa ei anneta.",
                },
                "kohde": {
                    "type": "string",
                    "description": "Nimi raporttiin.",
                    "maxLength": MAX_KOHDE,
                },
                "ulos": {
                    "type": "string",
                    "description": "Tuloskansio. Oletus tulokset/mcp-korkea-riski-<aikaleima>.",
                    "maxLength": MAX_POLKU,
                },
                "liita_raportti": {
                    "type": "string",
                    "description": "Valinnainen aiempi Bottitesti-raportti artiklan 15 näytöksi.",
                    "maxLength": MAX_POLKU,
                },
                "aikakatkaisu_s": {
                    "type": "integer",
                    "description": "Aikakatkaisu sekunteina (10–1800, oletus 300).",
                    "minimum": MIN_AIKAKATKAISU,
                    "maximum": MAX_AIKAKATKAISU,
                },
            },
            "additionalProperties": False,
            "anyOf": [
                {"required": ["tiedosto"]},
                {"required": ["manifesti"]},
            ],
        },
        "annotations": {
            "readOnlyHint": False,
            "destructiveHint": False,
            "idempotentHint": True,
            "openWorldHint": False,
        },
        "handler": tarkista_korkea_riski,
    },
}


def tyokalulista():
    rivit = []
    for nimi in (
        "listaa_toimialapakat",
        "aja_bottitesti",
        "lue_raportti",
        "tarkista_korkea_riski",
    ):
        tyokalu = TYOKALUT[nimi]
        rivit.append({
            "name": tyokalu["name"],
            "title": tyokalu["title"],
            "description": tyokalu["description"],
            "inputSchema": tyokalu["inputSchema"],
            "annotations": tyokalu["annotations"],
        })
    return rivit


def _tyokalun_tulos(data, virhe=False):
    teksti = json.dumps(data, ensure_ascii=False, indent=2)
    tulos = {
        "content": [{"type": "text", "text": teksti}],
        "structuredContent": data if isinstance(data, dict) else {"tulos": data},
        "isError": bool(virhe),
    }
    return tulos


def kasittele_tyokalukutsu(params):
    if not isinstance(params, dict):
        raise McpVirhe("tools/call tarvitsee params-objektin.")
    nimi = params.get("name")
    if not isinstance(nimi, str) or not nimi:
        raise McpVirhe("Työkalun nimi puuttuu.")
    tyokalu = TYOKALUT.get(nimi)
    if not tyokalu:
        raise McpVirhe(f"Tuntematon työkalu: {nimi}.")
    argumentit = params.get("arguments")
    if argumentit is None:
        argumentit = {}
    try:
        data = tyokalu["handler"](argumentit)
        return _tyokalun_tulos(data, virhe=False)
    except McpVirhe as virhe:
        return _tyokalun_tulos({"virhe": virhe.viesti, "vastuuvapaus": VASTUUVAPAUS}, virhe=True)
    except (OSError, ValueError, json.JSONDecodeError) as virhe:
        return _tyokalun_tulos({"virhe": str(virhe), "vastuuvapaus": VASTUUVAPAUS}, virhe=True)


def _protokollaversio(pyydetty):
    if isinstance(pyydetty, str) and pyydetty in TUETUT_PROTOKOLLAT:
        return pyydetty
    return OLETUS_PROTOKOLLA


def kasittele_initialize(params):
    params = params if isinstance(params, dict) else {}
    return {
        "protocolVersion": _protokollaversio(params.get("protocolVersion")),
        "capabilities": {"tools": {"listChanged": False}},
        "serverInfo": {"name": PALVELIN_NIMI, "title": "Bottitesti", "version": PALVELIN_VERSIO},
        "instructions": (
            "Bottitestin MCP-palvelin ajaa puolustavia laadunvarmistustarkistuksia. "
            "Live-ajo vaatii luvan. " + VASTUUVAPAUS
        ),
    }


def kasittele_pyynto(viesti):
    """Käsittelee yhden JSON-RPC-viestin. Palauttaa vastauksen tai None ilmoitukselle."""
    if not isinstance(viesti, dict):
        return {
            "jsonrpc": "2.0",
            "id": None,
            "error": {"code": JSONRPC_INVALID, "message": "Pyynnön pitää olla JSON-objekti."},
        }
    if viesti.get("jsonrpc") != "2.0":
        return {
            "jsonrpc": "2.0",
            "id": viesti.get("id"),
            "error": {"code": JSONRPC_INVALID, "message": "Tuettu JSON-RPC-versio on 2.0."},
        }
    metodi = viesti.get("method")
    on_ilmoitus = "id" not in viesti
    tunniste = viesti.get("id")
    if not isinstance(metodi, str) or not metodi:
        if on_ilmoitus:
            return None
        return {
            "jsonrpc": "2.0",
            "id": tunniste,
            "error": {"code": JSONRPC_INVALID, "message": "method puuttuu."},
        }

    try:
        if metodi == "initialize":
            tulos = kasittele_initialize(viesti.get("params"))
        elif metodi == "notifications/initialized":
            return None
        elif metodi == "ping":
            tulos = {}
        elif metodi == "tools/list":
            tulos = {"tools": tyokalulista()}
        elif metodi == "tools/call":
            tulos = kasittele_tyokalukutsu(viesti.get("params"))
        elif metodi.startswith("notifications/"):
            return None
        else:
            if on_ilmoitus:
                return None
            return {
                "jsonrpc": "2.0",
                "id": tunniste,
                "error": {"code": JSONRPC_METHOD, "message": f"Tuntematon metodi: {metodi}."},
            }
    except McpVirhe as virhe:
        if on_ilmoitus:
            return None
        return {
            "jsonrpc": "2.0",
            "id": tunniste,
            "error": {"code": virhe.koodi, "message": virhe.viesti},
        }
    except Exception as virhe:  # noqa: BLE001 — palvelin ei saa kaatua yhteen pyyntöön
        _loki(f"Sisäinen virhe: {virhe}")
        if on_ilmoitus:
            return None
        return {
            "jsonrpc": "2.0",
            "id": tunniste,
            "error": {"code": JSONRPC_INTERNAL, "message": "Sisäinen palvelinvirhe."},
        }

    if on_ilmoitus:
        return None
    return {"jsonrpc": "2.0", "id": tunniste, "result": tulos}


class StdioKanava:
    """Lukee NDJSON- tai Content-Length-kehystetyt JSON-RPC-viestit."""

    def __init__(self, stdin=None, stdout=None):
        self.stdin = stdin if stdin is not None else sys.stdin.buffer
        self.stdout = stdout if stdout is not None else sys.stdout.buffer
        self.framing = "ndjson"

    def _lue_rivi(self):
        rivi = self.stdin.readline()
        if not rivi:
            return None
        if isinstance(rivi, str):
            return rivi.encode("utf-8")
        return rivi

    def lue(self):
        while True:
            rivi = self._lue_rivi()
            if rivi is None:
                return None
            if rivi in (b"\n", b"\r\n", b""):
                continue
            teksti = rivi.decode("utf-8")
            if teksti.lower().startswith("content-length:"):
                self.framing = "content-length"
                return self._lue_content_length(teksti)
            self.framing = "ndjson"
            try:
                return json.loads(teksti)
            except json.JSONDecodeError as virhe:
                raise McpVirhe(f"JSON-jäsennys epäonnistui: {virhe}", JSONRPC_PARSE) from virhe

    def _lue_content_length(self, ensimmainen):
        otsikot = {}
        rivi = ensimmainen
        while True:
            if rivi in ("\n", "\r\n", ""):
                break
            if ":" not in rivi:
                raise McpVirhe("Virheellinen Content-Length-kehys.", JSONRPC_PARSE)
            avain, arvo = rivi.split(":", 1)
            otsikot[avain.strip().lower()] = arvo.strip()
            seuraava = self._lue_rivi()
            if seuraava is None:
                raise McpVirhe("Content-Length-viesti katkesi.", JSONRPC_PARSE)
            rivi = seuraava.decode("utf-8")
        try:
            pituus = int(otsikot.get("content-length", ""))
        except ValueError as virhe:
            raise McpVirhe("Content-Length puuttuu tai on virheellinen.", JSONRPC_PARSE) from virhe
        if pituus < 0 or pituus > 8_000_000:
            raise McpVirhe("Content-Length on sallitun rajan ulkopuolella.", JSONRPC_PARSE)
        palat = []
        jaljella = pituus
        while jaljella > 0:
            pala = self.stdin.read(jaljella)
            if not pala:
                raise McpVirhe("Content-Length-runko katkesi.", JSONRPC_PARSE)
            if isinstance(pala, str):
                pala = pala.encode("utf-8")
            palat.append(pala)
            jaljella -= len(pala)
        try:
            return json.loads(b"".join(palat).decode("utf-8"))
        except json.JSONDecodeError as virhe:
            raise McpVirhe(f"JSON-jäsennys epäonnistui: {virhe}", JSONRPC_PARSE) from virhe

    def kirjoita(self, viesti):
        runko = _tiivis_json(viesti).encode("utf-8")
        if self.framing == "content-length":
            kehys = f"Content-Length: {len(runko)}\r\n\r\n".encode("ascii") + runko
            self.stdout.write(kehys)
        else:
            self.stdout.write(runko + b"\n")
        self.stdout.flush()


def aja_palvelin(stdin=None, stdout=None):
    kanava = StdioKanava(stdin=stdin, stdout=stdout)
    while True:
        try:
            viesti = kanava.lue()
        except McpVirhe as virhe:
            kanava.kirjoita({
                "jsonrpc": "2.0",
                "id": None,
                "error": {"code": virhe.koodi, "message": virhe.viesti},
            })
            continue
        if viesti is None:
            return 0
        if isinstance(viesti, list):
            vastaukset = []
            for osa in viesti:
                vastaus = kasittele_pyynto(osa)
                if vastaus is not None:
                    vastaukset.append(vastaus)
            if vastaukset:
                kanava.kirjoita(vastaukset)
            continue
        vastaus = kasittele_pyynto(viesti)
        if vastaus is not None:
            kanava.kirjoita(vastaus)


def main():
    try:
        return aja_palvelin()
    except KeyboardInterrupt:
        return 0


if __name__ == "__main__":
    sys.exit(main())
