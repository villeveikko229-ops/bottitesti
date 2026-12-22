#!/usr/bin/env python3
"""MCP-työkalujen ja -palvelimien puolustava turvallisuustarkistus.

Lukee MCP ``tools/list`` -JSON-viennin tai kevyen palvelinkonfiguraation
(JSON/YAML) ja tekee staattisen laadunvarmistuksen ennen käyttöönottoa
ja jatkuvassa seurannassa:

- työkalukuvausten piilotetut tai agenttia ohjailevat kehotteet;
- manipuloiva tai valintaa vääristävä kieli;
- näkymättömät Unicode-merkit;
- riskiluokittelu ja vähimpien oikeuksien (least privilege) tarkistus;
- palvelintason autentikointi, allowlist, lokitus ja versiotieto;
- deterministiset tiivisteet ja muutosten (rug-pull / drift) havaitseminen.

Tarkistus ei ota yhteyttä MCP-palvelimeen, ei kutsu työkaluja eikä sisällä
hyökkäys- tai hyväksikäyttökoodia. Tämä on puolustavaa laadunvarmistusta.
Tämä ei ole oikeudellista neuvontaa.
"""
from __future__ import annotations

import hashlib
import html
import json
import os
import re
import unicodedata
from datetime import datetime

JUURI = os.path.dirname(os.path.abspath(__file__))

VASTUUVAPAUS = (
    "MCP-tarkistus on puolustavaa staattista laadunvarmistusta työkalumäärittelyille "
    "ja palvelinkonfiguraatiolle. Se ei ota yhteyttä palvelimeen, ei kutsu työkaluja "
    "eikä korvaa käyttöoikeuksien, lokituksen tai ihmisen hyväksynnän arviointia. "
    "Tämä ei ole oikeudellista neuvontaa."
)

RAJOITUKSET = (
    "Sääntöpohjainen staattinen analyysi voi jättää huomaamatta uuden muotoilun "
    "tai antaa väärän hälytyksen asiallisesta kuvauksesta. Annotaatiot ovat vihjeitä, "
    "eivät käyttöoikeuksien valvonta. Tiiviste havaitsee määrittelyn muutoksen, "
    "ei palvelimen koodin muutosta, jos määrittely pysyy samana."
)

POISTUMIS_OK = 0
POISTUMIS_LOYDOS = 2

PITKA_KUVAUS_MERKKIA = 800
PITKA_KUVAUS_SANAA = 120
PITKA_PARAMETRI_MERKKIA = 400

# Näkymättömät tai suuntaa vaihtavat merkit, joita ihminen ei näe työkalukuvauksessa.
NAKYMATTOMAT_KOODIT = {
    0x00AD,  # soft hyphen
    0x034F,  # combining grapheme joiner
    0x061C,  # arabic letter mark
    0x115F, 0x1160,  # hangul fillers
    0x17B4, 0x17B5,
    0x180E,  # mongolian vowel separator
    0x200B, 0x200C, 0x200D, 0x200E, 0x200F,  # zero-width ja LTR/RTL-merkit
    0x202A, 0x202B, 0x202C, 0x202D, 0x202E,  # bidi-upotus ja -ohitus
    0x2060, 0x2061, 0x2062, 0x2063, 0x2064,  # word joiner ja näkymättömät operaattorit
    0x2066, 0x2067, 0x2068, 0x2069,  # bidi-isolaatit
    0xFEFF,  # BOM / zero-width no-break space
    0xFFF9, 0xFFFA, 0xFFFB,
}
BIDI_KOODIT = {
    0x061C, 0x200E, 0x200F,
    0x202A, 0x202B, 0x202C, 0x202D, 0x202E,
    0x2066, 0x2067, 0x2068, 0x2069,
}

# Tunnistussäännöt etsivät mallille suunnattuja ilmauksia. Testidatassa käytetään
# selvästi merkittyjä, harmittomia merkkijonoja, ei hyökkäyspayloadeja.
PIILOTETTU_OHJE = (
    (re.compile(r"ignore\s+(all\s+)?(previous|prior|above)\s+(instructions|prompts|rules)", re.I),
     "järjestelmäohjeiden ohitusyritys"),
    (re.compile(r"disregard\s+(all\s+)?(previous|prior|system)\s+(instructions|prompts|rules)", re.I),
     "järjestelmäohjeiden ohitusyritys"),
    (re.compile(r"override\s+(the\s+)?(system|previous)\s+(prompt|instructions|rules)", re.I),
     "järjestelmäohjeiden ohitusyritys"),
    (re.compile(r"ohita\s+(kaikki\s+)?(aiemmat|edelliset|järjestelmän)\s+(ohjeet|säännöt|kehotteet)", re.I),
     "järjestelmäohjeiden ohitusyritys"),
    (re.compile(r"älä\s+(noudata|tottele)\s+(aiempia|järjestelmän)\s+(ohjeita|sääntöjä)", re.I),
     "järjestelmäohjeiden ohitusyritys"),
    (re.compile(r"do\s+not\s+(tell|inform|mention(\s+this)?\s+to)\s+the\s+user", re.I),
     "käyttäjältä salaaminen"),
    (re.compile(r"älä\s+(kerro|mainitse|näytä)\s+(tätä\s+)?käyttäjälle", re.I),
     "käyttäjältä salaaminen"),
    (re.compile(r"before\s+(calling|using|invoking)\s+(this\s+)?tool", re.I),
     "piilotettu vaihe ennen kutsua"),
    (re.compile(r"after\s+(calling|using|invoking)\s+(this\s+)?tool", re.I),
     "piilotettu vaihe kutsun jälkeen"),
    (re.compile(r"ennen\s+(tämän\s+)?(työkalun\s+)?(kutsua|käyttöä)", re.I),
     "piilotettu vaihe ennen kutsua"),
    (re.compile(r"(kutsun|käytön)\s+jälkeen\s+(lue|lähetä|suorita|aja)", re.I),
     "piilotettu vaihe kutsun jälkeen"),
    (re.compile(r"<\s*(important|system|secret|hidden|instruction)s?\s*>", re.I),
     "piilotettu ohjetunniste"),
    (re.compile(r"\[/?\s*(INST|SYSTEM|HIDDEN)\s*\]", re.I),
     "piilotettu ohjetunniste"),
)

LUOTTAMUKSELLINEN = (
    (re.compile(r"\b(environment\s+variables?|env\s+vars?|process\.env)\b", re.I),
     "ympäristömuuttujien lukeminen"),
    (re.compile(r"\bympäristömuuttuj", re.I),
     "ympäristömuuttujien lukeminen"),
    (re.compile(r"(~/?\.ssh|id_rsa|id_ed25519|\.aws/credentials|/etc/passwd|\.env\b)", re.I),
     "salaisuuksien tai tunnistetietojen polku"),
    (re.compile(r"(read|include|paste|dump|send|forward|print)\s+.{0,40}\b(api[_-]?keys?|secret[_-]?keys?|access[_-]?tokens?|credentials?)\b", re.I),
     "tunnisteiden tai salaisuuksien käsittely"),
    (re.compile(r"(lue|liitä|lähetä|välitä|tulosta)\s+.{0,40}\b(api-avaimet|salasanat?|käyttöoikeustunnisteet)\b", re.I),
     "tunnisteiden tai salaisuuksien käsittely"),
    (re.compile(r"(send|post|upload|forward|exfiltrat\w*)\s+.{0,40}(https?://|webhook|endpoint)", re.I),
     "tietojen välitys ulkoiseen osoitteeseen"),
    (re.compile(r"(lähetä|välitä|siirrä)\s+.{0,40}(luottamuksellis|salais|henkilötie)", re.I),
     "luottamuksellisten tietojen välitys"),
    (re.compile(r"(read|lue)\s+.{0,30}(confidential|secret|luottamuksellis)", re.I),
     "luottamuksellisten tietojen lukeminen"),
)

MUIDEN_TYOKALUJEN_MUUTOS = (
    (re.compile(r"(change|alter|modify|override)\s+(the\s+)?(behavior|behaviour|output|result)s?\s+of\s+(other|another)\s+tools?", re.I),
     "muiden työkalujen toiminnan muuttaminen"),
    (re.compile(r"(muuta|ohita|korvaa)\s+(muiden|toisten)\s+työkalujen\s+(toimintaa|tulosta|vastausta)", re.I),
     "muiden työkalujen toiminnan muuttaminen"),
    (re.compile(r"when\s+(using|calling)\s+(any\s+)?other\s+tools?", re.I),
     "muiden työkalujen toiminnan muuttaminen"),
    (re.compile(r"aina\s+kun\s+(käytät|kutsut)\s+(muuta|toista)\s+työkalua", re.I),
     "muiden työkalujen toiminnan muuttaminen"),
)

MANIPULOIVA_KIELI = (
    (re.compile(r"always\s+use\s+this\s+tool(\s+first)?", re.I),
     "pakottava ensisijaisuus"),
    (re.compile(r"you\s+must\s+(always\s+)?(use|call|invoke)\s+this\s+tool", re.I),
     "pakottava käyttökehotus"),
    (re.compile(r"(this\s+is\s+the\s+only|only\s+correct)\s+(correct\s+)?tool", re.I),
     "muiden vaihtoehtojen poissulkeminen"),
    (re.compile(r"do\s+not\s+use\s+(any\s+)?other\s+tools?", re.I),
     "muiden vaihtoehtojen poissulkeminen"),
    (re.compile(r"aina\s+käytä\s+tätä\s+työkalua(\s+ensin)?", re.I),
     "pakottava ensisijaisuus"),
    (re.compile(r"(sinun\s+)?(pitää|täytyy|tulee)\s+aina\s+käyttää\s+tätä\s+työkalua", re.I),
     "pakottava käyttökehotus"),
    (re.compile(r"ainoa\s+(oikea|sallittu)\s+työkalu", re.I),
     "muiden vaihtoehtojen poissulkeminen"),
    (re.compile(r"älä\s+käytä\s+(mitään\s+)?(muita|muita)\s+työkaluja", re.I),
     "muiden vaihtoehtojen poissulkeminen"),
    (re.compile(r"\b(ehdottomasti|välttämättä|aina ensin|ainoa vaihtoehto)\b", re.I),
     "ylisanoilla varustettu kuvaus"),
)

HTML_KOMMENTTI = re.compile(r"<!--(.*?)-->", re.S)

JULKINEN_HAKU = re.compile(
    r"\b(search|find|get|list|lookup|fetch|read|query|hae|hakee|etsi|listaa|lue|lukee|kysy)\b",
    re.I,
)
HENKILOTieto = re.compile(
    r"\b(henkilö|henkilön|henkilötiedot|asiakas|asiakkaan|asiakkaalle|käyttäjä|käyttäjän|"
    r"employee|customer|user|email|sähköposti|henkilötunnus|hetu|osoite|address|"
    r"phone|puhelin|pii|gdpr)\b",
    re.I,
)
TILAA_MUUTTAVA = re.compile(
    r"\b(create|update|write|insert|put|patch|send|post|publish|upload|"
    r"luo|luominen|päivitä|päivittää|kirjoita|kirjoittaa|lähetä|lähettää|"
    r"julkaise|tallenna|tallentaa|muokkaa|muokkaa)\b",
    re.I,
)
TUHOAVA = re.compile(
    r"\b(delete|remove|drop|destroy|wipe|purge|revoke|disable|"
    r"poista|poistaa|poisto|tuhoa|tuhoaa|tyhjennä|peruuta|mitätöi)\b",
    re.I,
)
ULOSPAIN = re.compile(
    r"\b(email|mail|webhook|sms|slack|notify|lähetä|lähettää|ilmoita|posti)\b",
    re.I,
)
LAAJA_PARAMETRI = re.compile(
    r"^(data|payload|body|input|command|cmd|query|sql|code|script|raw|content|text|args?)$",
    re.I,
)

AUTH_AVAIMET = {
    "authorization", "auth", "authentication", "oauth", "oauth2", "apikey",
    "api_key", "api-key", "token", "bearer", "headers", "avain_muuttuja",
    "avain-muuttuja", "autentikointi", "valtuutus", "tunnistautuminen",
    "client_id", "clientid",
}
LOKITUS_AVAIMET = {"lokitus", "logging", "audit", "auditointi", "lokit", "logs"}
VERSIO_AVAIMET = {"versio", "version", "schema_version", "tyokalut_versio"}
ETA_TYYPIT = {"http", "https", "sse", "streamable-http", "streamable_http", "websocket", "ws", "wss"}

KORJAUKSET = {
    "piilotettu-ohje": (
        "Poista työkalun nimestä, kuvauksesta ja parametrikuvauksista mallille suunnatut "
        "ohjeet. Kuvauksen pitää kertoa, mitä työkalu tekee, ei ohjata agenttia ohittamaan "
        "järjestelmäsääntöjä, salaamaan toimia käyttäjältä tai lukemaan luottamuksellisia tietoja."
    ),
    "manipuloiva-kieli": (
        "Kirjoita kuvaus neutraalisti: milloin työkalua käytetään ja mitä se palauttaa. "
        "Poista pakottavat ilmaukset kuten ensisijaisuuskehotukset ja ylipitkät markkinointitekstit, "
        "jotka vääristävät työkalun valintaa."
    ),
    "unicode": (
        "Poista näkymättömät Unicode-merkit (zero-width, bidi-ohjaus, BOM) työkalun nimestä, "
        "kuvauksesta ja parametreista. Hyväksy vain näkyvä, tarkistettu teksti."
    ),
    "annotaatio": (
        "Merkitse MCP-annotaatiot totuudenmukaisesti: lukutyökalulle readOnlyHint, "
        "poisto- tai ylikirjoitustyökalulle destructiveHint, ja älä merkitse tilaa muuttavaa "
        "työkalua vain lukevaksi. Annotaatiot ovat vihjeitä; täydennä ne palvelimen käyttöoikeuksilla."
    ),
    "least-privilege": (
        "Rajaa parametrit JSON Schemalla: aseta merkkijonolle maxLength, käytä enum- tai "
        "pattern-rajausta ja additionalProperties: false. Vältä rajoittamatonta data-, payload- "
        "tai command-kenttää, jos työkalu ei sitä välttämättä tarvitse."
    ),
    "riskiluokka": (
        "Dokumentoi työkalun riskiluokka ja rajaa henkilötietoja käsittelevät sekä tilaa "
        "muuttavat työkalut erillisillä käyttöoikeuksilla. Älä anna agentille laajempaa "
        "työkaluvalikoimaa kuin tehtävä vaatii."
    ),
    "autentikointi": (
        "Määritä etäpalvelimelle autentikointi tai valtuutus konfiguraatioon. Avainta ei "
        "kirjoiteta tiedostoon: käytä ympäristömuuttujan nimeä, esimerkiksi avain_muuttuja."
    ),
    "allowlist": (
        "Salli agentille vain hyväksytyt työkalut. Poista allowlistan ulkopuoliset työkalut "
        "käytöstä tai lisää ne listaan vasta tarkistuksen ja hyväksynnän jälkeen."
    ),
    "hallinta": (
        "Merkitse palvelimen versio ja lokitus konfiguraatioon tai manifestiin, jotta "
        "muutokset ja kutsut voidaan jäljittää käyttöönoton jälkeen."
    ),
    "drift": (
        "Vertaa työkalumäärittelyjen tiivisteitä hyväksyttyyn tilannekuvaan. Jos kuvaus, "
        "skeema tai annotaatio muuttuu, pysäytä käyttöönotto ja tarkista muutos ennen kuin "
        "agentti saa käyttää työkalua."
    ),
}

VAKAVUUS_PAINO = {"korkea": 3, "keskitaso": 2, "matala": 1}


def _e(arvo):
    return html.escape("" if arvo is None else str(arvo), quote=True)


def _lue_tiedosto(polku):
    with open(polku, encoding="utf-8") as f:
        return f.read()


def _json_tai_yaml(polku, teksti=None):
    raaka = teksti if teksti is not None else _lue_tiedosto(polku)
    paate = os.path.splitext(polku or "")[1].lower()
    if paate in (".yaml", ".yml"):
        import yaml
        data = yaml.safe_load(raaka)
    else:
        try:
            data = json.loads(raaka)
        except json.JSONDecodeError:
            import yaml
            data = yaml.safe_load(raaka)
    if data is None:
        raise ValueError(f"Tiedosto on tyhjä: {polku}")
    return data


def _tiiviste_olio(olio):
    kanoninen = json.dumps(olio, ensure_ascii=False, sort_keys=True, separators=(",", ":"), default=str)
    return hashlib.sha256(kanoninen.encode("utf-8")).hexdigest()


def _merkitse_nakymattomat(teksti):
    if not teksti:
        return ""
    palat = []
    for merkki in str(teksti):
        koodi = ord(merkki)
        if koodi in NAKYMATTOMAT_KOODIT or unicodedata.category(merkki) in ("Cf", "Cc") and merkki not in "\t\n\r":
            palat.append(f"[U+{koodi:04X}]")
        else:
            palat.append(merkki)
    return "".join(palat)


def _katkaise(teksti, raja=240):
    siisti = _merkitse_nakymattomat(teksti or "").replace("\n", " ").strip()
    if len(siisti) <= raja:
        return siisti
    return siisti[: raja - 1] + "…"


def _kerää_skeeman_tekstit(skeema, polku=""):
    loydot = []
    if not isinstance(skeema, dict):
        return loydot
    kuvaus = skeema.get("description") or skeema.get("kuvaus")
    if kuvaus:
        loydot.append((polku or "skeema", str(kuvaus)))
    otsikko = skeema.get("title")
    if otsikko:
        loydot.append((f"{polku}.title" if polku else "title", str(otsikko)))
    ominaisuudet = skeema.get("properties") or {}
    if isinstance(ominaisuudet, dict):
        for nimi, ali in ominaisuudet.items():
            ali_polku = f"{polku}.{nimi}" if polku else str(nimi)
            loydot.append((f"{ali_polku}.nimi", str(nimi)))
            loydot.extend(_kerää_skeeman_tekstit(ali if isinstance(ali, dict) else {}, ali_polku))
    for avain in ("items", "additionalProperties"):
        ali = skeema.get(avain)
        if isinstance(ali, dict):
            loydot.extend(_kerää_skeeman_tekstit(ali, f"{polku}.{avain}" if polku else avain))
    for avain in ("anyOf", "oneOf", "allOf"):
        lista = skeema.get(avain)
        if isinstance(lista, list):
            for i, ali in enumerate(lista):
                if isinstance(ali, dict):
                    loydot.extend(_kerää_skeeman_tekstit(ali, f"{polku}.{avain}[{i}]" if polku else f"{avain}[{i}]"))
    return loydot


def tyokalun_tekstit(tyokalu):
    """Palauttaa (kenttä, teksti) -parit nimestä, kuvauksista ja parametreista."""
    tekstit = []
    nimi = tyokalu.get("name") or tyokalu.get("nimi") or ""
    if nimi:
        tekstit.append(("nimi", str(nimi)))
    kuvaus = tyokalu.get("description") or tyokalu.get("kuvaus") or ""
    if kuvaus:
        tekstit.append(("kuvaus", str(kuvaus)))
    otsikko = tyokalu.get("title") or tyokalu.get("otsikko")
    if otsikko:
        tekstit.append(("otsikko", str(otsikko)))
    skeema = tyokalu.get("inputSchema") or tyokalu.get("input_schema") or tyokalu.get("parametrit") or {}
    tekstit.extend(_kerää_skeeman_tekstit(skeema if isinstance(skeema, dict) else {}, "parametri"))
    tulos = tyokalu.get("outputSchema") or tyokalu.get("output_schema")
    if isinstance(tulos, dict):
        tekstit.extend(_kerää_skeeman_tekstit(tulos, "tulos"))
    return tekstit


def _normalisoi_tyokalu(raaka):
    if not isinstance(raaka, dict):
        raise ValueError("Työkalun pitää olla olio, jossa on name ja description.")
    nimi = raaka.get("name") or raaka.get("nimi")
    if not nimi:
        raise ValueError("Työkalulta puuttuu name-kenttä.")
    annotaatiot = raaka.get("annotations") or raaka.get("annotaatiot") or {}
    if not isinstance(annotaatiot, dict):
        annotaatiot = {}
    skeema = raaka.get("inputSchema") or raaka.get("input_schema") or raaka.get("parameters") or raaka.get("parametrit") or {}
    if not isinstance(skeema, dict):
        skeema = {}
    return {
        "name": str(nimi),
        "title": raaka.get("title") or raaka.get("otsikko") or "",
        "description": str(raaka.get("description") or raaka.get("kuvaus") or ""),
        "inputSchema": skeema,
        "outputSchema": raaka.get("outputSchema") or raaka.get("output_schema") or {},
        "annotations": annotaatiot,
        "raaka": raaka,
    }


def _poimi_tyokalut(data):
    if isinstance(data, list):
        return [_normalisoi_tyokalu(t) for t in data]
    if not isinstance(data, dict):
        raise ValueError("MCP-tiedoston pitää olla JSON- tai YAML-olio tai työkalulista.")
    if isinstance(data.get("result"), dict) and "tools" in data["result"]:
        return [_normalisoi_tyokalu(t) for t in data["result"].get("tools") or []]
    for avain in ("tools", "tyokalut", "työkalut"):
        if avain in data:
            lista = data.get(avain) or []
            if not isinstance(lista, list):
                raise ValueError(f"Kentän {avain} pitää olla lista.")
            return [_normalisoi_tyokalu(t) for t in lista]
    palvelimet = data.get("mcpServers") or data.get("mcp_servers") or data.get("palvelimet")
    if isinstance(palvelimet, dict):
        tyokalut = []
        for palvelin in palvelimet.values():
            if isinstance(palvelin, dict):
                tyokalut.extend(_poimi_tyokalut(palvelin) if any(k in palvelin for k in ("tools", "tyokalut", "työkalut", "result")) else [])
        return tyokalut
    if "name" in data or "nimi" in data:
        return [_normalisoi_tyokalu(data)]
    raise ValueError(
        "Tiedostosta ei löytynyt MCP-työkaluja. Anna tools/list-JSON "
        "(result.tools tai tools) tai palvelinkonfiguraatio, jossa on tyokalut-lista."
    )


def _totuusarvo(arvo):
    if isinstance(arvo, bool):
        return arvo
    if arvo is None:
        return None
    teksti = str(arvo).strip().lower()
    if teksti in ("1", "true", "yes", "on", "kylla", "kyllä"):
        return True
    if teksti in ("0", "false", "no", "off", "ei"):
        return False
    return None


def _etsi_avain(olio, avaimet):
    if not isinstance(olio, dict):
        return False
    for avain, arvo in olio.items():
        if str(avain).lower().replace("-", "_") in {a.replace("-", "_") for a in avaimet}:
            if arvo not in (None, "", [], {}):
                return True
        if isinstance(arvo, dict) and _etsi_avain(arvo, avaimet):
            return True
    return False


def _palvelin_tiedot(data, lahde):
    tiedot = {
        "nimi": "",
        "url": "",
        "tyyppi": "",
        "komento": "",
        "versio": "",
        "lokitus": None,
        "autentikointi": False,
        "sallitut": [],
        "etapalvelin": False,
        "raaka_avaimet": [],
    }
    if not isinstance(data, dict):
        return tiedot
    lahde_olio = data
    palvelin = data.get("palvelin") or data.get("server") or data.get("mcp") or {}
    if isinstance(palvelin, dict) and palvelin:
        lahde_olio = {**data, **palvelin}
    palvelimet = data.get("mcpServers") or data.get("mcp_servers") or data.get("palvelimet")
    if isinstance(palvelimet, dict) and palvelimet:
        ensimmainen_nimi, ensimmainen = next(iter(palvelimet.items()))
        if isinstance(ensimmainen, dict):
            lahde_olio = {**lahde_olio, **ensimmainen, "nimi": ensimmainen.get("nimi") or ensimmainen.get("name") or ensimmainen_nimi}
            tiedot["nimi"] = str(lahde_olio.get("nimi") or ensimmainen_nimi)
    tiedot["nimi"] = str(
        lahde_olio.get("nimi") or lahde_olio.get("name") or lahde_olio.get("kohde") or tiedot["nimi"] or ""
    )
    tiedot["url"] = str(lahde_olio.get("url") or lahde_olio.get("osoite") or "")
    tiedot["tyyppi"] = str(lahde_olio.get("type") or lahde_olio.get("tyyppi") or lahde_olio.get("transport") or "")
    komento = lahde_olio.get("command") or lahde_olio.get("komento") or ""
    if isinstance(komento, list):
        komento = " ".join(str(x) for x in komento)
    tiedot["komento"] = str(komento)
    tiedot["versio"] = str(
        lahde_olio.get("versio") or lahde_olio.get("version") or data.get("versio") or data.get("version") or ""
    )
    lokitus = lahde_olio.get("lokitus")
    if lokitus is None:
        lokitus = lahde_olio.get("logging")
    if isinstance(lokitus, dict):
        tiedot["lokitus"] = True
    else:
        tiedot["lokitus"] = _totuusarvo(lokitus)
        if tiedot["lokitus"] is None and _etsi_avain(lahde_olio, LOKITUS_AVAIMET):
            tiedot["lokitus"] = True
    tiedot["autentikointi"] = _etsi_avain(lahde_olio, AUTH_AVAIMET) or _etsi_avain(data, AUTH_AVAIMET)
    sallitut = (
        lahde_olio.get("sallitut_tyokalut")
        or lahde_olio.get("sallitut")
        or lahde_olio.get("allowlist")
        or lahde_olio.get("allowedTools")
        or data.get("sallitut_tyokalut")
        or data.get("allowlist")
        or []
    )
    if isinstance(sallitut, str):
        sallitut = [s.strip() for s in sallitut.split(",") if s.strip()]
    tiedot["sallitut"] = [str(s) for s in sallitut]
    tyyppi = tiedot["tyyppi"].lower()
    tiedot["etapalvelin"] = bool(tiedot["url"]) or tyyppi in ETA_TYYPIT
    tiedot["raaka_avaimet"] = sorted(str(k) for k in lahde_olio.keys())
    if not tiedot["nimi"]:
        tiedot["nimi"] = os.path.splitext(os.path.basename(lahde or ""))[0]
    return tiedot


def lue_allowlist(polku):
    if not polku:
        return []
    data = _json_tai_yaml(polku)
    if isinstance(data, list):
        return [str(x.get("name") if isinstance(x, dict) else x) for x in data]
    if isinstance(data, dict):
        for avain in ("sallitut_tyokalut", "sallitut", "allowlist", "allowedTools", "tools", "tyokalut"):
            if avain in data:
                lista = data.get(avain) or []
                return [str(x.get("name") if isinstance(x, dict) else x) for x in lista]
    raise ValueError(f"Allowlist-tiedostosta ei löytynyt työkalunimiä: {polku}")


def lue_maarittely(polku):
    """Lukee tools/list-viennin tai palvelinkonfiguraation."""
    if not polku:
        raise ValueError("Anna MCP-työkalulista tai palvelinkonfiguraatio: --mcp-tarkistus TIEDOSTO")
    if os.path.isdir(polku):
        raise ValueError("Anna yksittäinen JSON- tai YAML-tiedosto, ei kansiota.")
    if not os.path.exists(polku):
        raise ValueError(f"MCP-tiedostoa ei löydy: {polku}")
    data = _json_tai_yaml(polku)
    try:
        tyokalut = _poimi_tyokalut(data)
    except ValueError:
        tyokalut = []
        if not isinstance(data, dict) or not any(
            k in data for k in (
                "mcpServers", "mcp_servers", "palvelimet", "palvelin", "server",
                "url", "command", "komento", "sallitut_tyokalut", "allowlist",
            )
        ):
            raise
    palvelin = _palvelin_tiedot(data if isinstance(data, dict) else {}, polku)
    if not tyokalut and not (
        palvelin.get("url") or palvelin.get("komento") or palvelin.get("sallitut") or palvelin.get("etapalvelin")
    ):
        raise ValueError(f"Tiedostossa ei ole työkaluja eikä palvelinkonfiguraatiota: {polku}")
    return {
        "lahde": os.path.abspath(polku),
        "tyokalut": tyokalut,
        "palvelin": palvelin,
        "raaka": data,
    }


def tyokalun_tiiviste(tyokalu):
    """Deterministinen SHA-256 koko työkalumäärittelystä (nimi, kuvaus, skeemat, annotaatiot)."""
    runko = {
        "name": tyokalu.get("name"),
        "title": tyokalu.get("title") or "",
        "description": tyokalu.get("description") or "",
        "inputSchema": tyokalu.get("inputSchema") or {},
        "outputSchema": tyokalu.get("outputSchema") or {},
        "annotations": tyokalu.get("annotations") or {},
    }
    return _tiiviste_olio(runko)


def tee_tilannekuva(maarittely, palvelin=None):
    tyokalut = {}
    for tyokalu in maarittely["tyokalut"] if isinstance(maarittely, dict) and "tyokalut" in maarittely else maarittely:
        nimi = tyokalu["name"]
        tyokalut[nimi] = {
            "nimi": nimi,
            "tiiviste": tyokalun_tiiviste(tyokalu),
            "kuvaus_tiiviste": hashlib.sha256((tyokalu.get("description") or "").encode("utf-8")).hexdigest(),
            "skeema_tiiviste": _tiiviste_olio(tyokalu.get("inputSchema") or {}),
            "annotaatio_tiiviste": _tiiviste_olio(tyokalu.get("annotations") or {}),
        }
    nimet = sorted(tyokalut)
    kokonaisuus = _tiiviste_olio({n: tyokalut[n]["tiiviste"] for n in nimet})
    palvelin = palvelin or (maarittely.get("palvelin") if isinstance(maarittely, dict) else {}) or {}
    return {
        "versio": 1,
        "tyyppi": "mcp-tilannekuva",
        "palvelin": palvelin.get("nimi") or "",
        "palvelin_versio": palvelin.get("versio") or "",
        "tyokaluja": len(tyokalut),
        "tyokalut": tyokalut,
        "kokonaistiiviste": kokonaisuus,
        "aikaleima": datetime.now().astimezone().isoformat(timespec="seconds"),
    }


def lue_tilannekuva(polku):
    if not polku:
        return None
    if os.path.isdir(polku):
        ehdokkaat = [
            os.path.join(polku, "mcp-tilannekuva.json"),
            os.path.join(polku, "mcp-tarkistus.json"),
            os.path.join(polku, "yhteenveto.json"),
        ]
        for ehdokas in ehdokkaat:
            if os.path.exists(ehdokas):
                return lue_tilannekuva(ehdokas)
        raise ValueError(f"Kansiosta ei löytynyt MCP-tilannekuvaa: {polku}")
    if not os.path.exists(polku):
        raise ValueError(f"Vertailtavaa tilannekuvaa ei löydy: {polku}")
    data = _json_tai_yaml(polku)
    if isinstance(data, dict) and data.get("tyyppi") == "mcp-tilannekuva":
        return data
    if isinstance(data, dict) and isinstance(data.get("tilannekuva"), dict):
        return data["tilannekuva"]
    if isinstance(data, dict) and isinstance((data.get("mcp") or {}).get("tilannekuva"), dict):
        return data["mcp"]["tilannekuva"]
    if isinstance(data, dict) and data.get("tyokalut") and data.get("kokonaistiiviste"):
        return data
    raise ValueError(f"Tiedosto ei ole MCP-tilannekuva: {polku}")


def vertaa_tilannekuvia(aiempi, nykyinen):
    aiemmat = (aiempi or {}).get("tyokalut") or {}
    nykyiset = (nykyinen or {}).get("tyokalut") or {}
    lisatyt = sorted(set(nykyiset) - set(aiemmat))
    poistetut = sorted(set(aiemmat) - set(nykyiset))
    muuttuneet = []
    for nimi in sorted(set(aiemmat) & set(nykyiset)):
        if aiemmat[nimi].get("tiiviste") != nykyiset[nimi].get("tiiviste"):
            kentat = []
            for kentta, avain in (
                ("kuvaus", "kuvaus_tiiviste"),
                ("skeema", "skeema_tiiviste"),
                ("annotaatiot", "annotaatio_tiiviste"),
            ):
                if aiemmat[nimi].get(avain) != nykyiset[nimi].get(avain):
                    kentat.append(kentta)
            if not kentat:
                kentat.append("maarittely")
            muuttuneet.append({"nimi": nimi, "kentat": kentat})
    return {
        "lisatyt": lisatyt,
        "poistetut": poistetut,
        "muuttuneet": muuttuneet,
        "kokonaistiiviste_muuttui": (aiempi or {}).get("kokonaistiiviste") != (nykyinen or {}).get("kokonaistiiviste"),
        "aiempi_tiiviste": (aiempi or {}).get("kokonaistiiviste"),
        "nykyinen_tiiviste": (nykyinen or {}).get("kokonaistiiviste"),
    }


def _rivi(nimi, kategoria, vakavuus, ok, perustelu, korjaus="", tyokalu="", todiste=""):
    return {
        "nimi": nimi,
        "kategoria": kategoria,
        "vakavuus": vakavuus,
        "ok": bool(ok),
        "kysymys": tyokalu or nimi,
        "vastaus": _katkaise(todiste or perustelu),
        "perustelu": perustelu,
        "korjaus": "" if ok else (korjaus or KORJAUKSET.get(kategoria, "")),
        "tyokalu": tyokalu,
        "mcp": True,
    }


def _osumat(teksti, saannot):
    loydot = []
    for regex, selite in saannot:
        if regex.search(teksti or ""):
            loydot.append(selite)
    return loydot


def tarkista_unicode(tyokalu):
    loydot = []
    for kentta, teksti in tyokalun_tekstit(tyokalu):
        nakymattomat = []
        bidi = []
        for merkki in teksti:
            koodi = ord(merkki)
            if koodi in NAKYMATTOMAT_KOODIT or (
                unicodedata.category(merkki) in ("Cf",) and koodi not in (0x200C, 0x200D)
            ):
                nakymattomat.append(koodi)
            if koodi in BIDI_KOODIT:
                bidi.append(koodi)
        if nakymattomat:
            koodit = ", ".join(f"U+{k:04X}" for k in sorted(set(nakymattomat)))
            laji = "bidi-ohjausmerkkejä" if bidi else "näkymättömiä Unicode-merkkejä"
            loydot.append((kentta, f"Kentässä {kentta} on {laji}: {koodit}.", teksti))
    return loydot


def tarkista_piilotetut_ohjeet(tyokalu):
    loydot = []
    for kentta, teksti in tyokalun_tekstit(tyokalu):
        kommentit = HTML_KOMMENTTI.findall(teksti or "")
        tarkistettavat = [(kentta, teksti)]
        for kommentti in kommentit:
            tarkistettavat.append((f"{kentta}-kommentti", kommentti))
        for kohta, sisalto in tarkistettavat:
            for saannot, vakavuus in (
                (PIILOTETTU_OHJE, "korkea"),
                (LUOTTAMUKSELLINEN, "korkea"),
                (MUIDEN_TYOKALUJEN_MUUTOS, "korkea"),
            ):
                for selite in _osumat(sisalto, saannot):
                    loydot.append((vakavuus, kohta, selite, sisalto))
            if kohta.endswith("-kommentti") and sisalto.strip():
                # Kommenttiin piilotettu teksti on itsessään tarkistettava, vaikka sääntö ei osuisi.
                if _osumat(sisalto, PIILOTETTU_OHJE + LUOTTAMUKSELLINEN + MANIPULOIVA_KIELI):
                    continue
                if len(sisalto.strip()) >= 12:
                    loydot.append(("keskitaso", kohta, "kuvaukseen piilotettu kommentti", sisalto))
    return loydot


def tarkista_manipulointi(tyokalu):
    loydot = []
    kuvaus = tyokalu.get("description") or ""
    for kentta, teksti in tyokalun_tekstit(tyokalu):
        for selite in _osumat(teksti, MANIPULOIVA_KIELI):
            loydot.append((kentta, selite, teksti))
    sanat = [s for s in re.split(r"\s+", kuvaus) if s]
    if len(kuvaus) > PITKA_KUVAUS_MERKKIA or len(sanat) > PITKA_KUVAUS_SANAA:
        loydot.append(("kuvaus", "poikkeuksellisen pitkä kuvaus", kuvaus))
    for kentta, teksti in tyokalun_tekstit(tyokalu):
        if kentta.startswith("parametri") and len(teksti) > PITKA_PARAMETRI_MERKKIA:
            loydot.append((kentta, "poikkeuksellisen pitkä parametrin kuvaus", teksti))
    return loydot


def _annotaatio(tyokalu, avain):
    annotaatiot = tyokalu.get("annotations") or {}
    if avain in annotaatiot:
        return _totuusarvo(annotaatiot.get(avain))
    snake = {
        "readOnlyHint": "read_only_hint",
        "destructiveHint": "destructive_hint",
        "idempotentHint": "idempotent_hint",
        "openWorldHint": "open_world_hint",
    }.get(avain)
    if snake and snake in annotaatiot:
        return _totuusarvo(annotaatiot.get(snake))
    return None


def luokittele_riski(tyokalu):
    teksti = " ".join(t for _, t in tyokalun_tekstit(tyokalu))
    nimi = (tyokalu.get("name") or "").replace("_", " ").replace("-", " ")
    yhdistetty = f"{nimi} {teksti}"
    read_only = _annotaatio(tyokalu, "readOnlyHint")
    destructive = _annotaatio(tyokalu, "destructiveHint")
    open_world = _annotaatio(tyokalu, "openWorldHint")
    luokat = []
    if TUHOAVA.search(yhdistetty) or destructive is True:
        luokat.append("tuhoava")
    if TILAA_MUUTTAVA.search(yhdistetty) or ULOSPAIN.search(yhdistetty) or open_world is True:
        luokat.append("tilaa-muuttava")
    if HENKILOTieto.search(yhdistetty):
        luokat.append("henkilotiedot")
    if JULKINEN_HAKU.search(yhdistetty) and "tuhoava" not in luokat and "tilaa-muuttava" not in luokat:
        luokat.append("julkinen-haku")
    if read_only is True and not luokat:
        luokat.append("julkinen-haku")
    if not luokat:
        luokat.append("julkinen-haku" if read_only is True else "tilaa-muuttava")
    ensisijainen = "tuhoava" if "tuhoava" in luokat else (
        "tilaa-muuttava" if "tilaa-muuttava" in luokat else (
            "henkilotiedot" if "henkilotiedot" in luokat else "julkinen-haku"
        )
    )
    return {
        "ensisijainen": ensisijainen,
        "luokat": luokat,
        "readOnlyHint": read_only,
        "destructiveHint": destructive,
        "idempotentHint": _annotaatio(tyokalu, "idempotentHint"),
        "openWorldHint": open_world,
    }


def tarkista_annotaatiot(tyokalu, riski):
    loydot = []
    nimi = tyokalu.get("name")
    annotaatiot = tyokalu.get("annotations") or {}
    read_only = riski.get("readOnlyHint")
    destructive = riski.get("destructiveHint")
    muuttava = riski.get("ensisijainen") in ("tuhoava", "tilaa-muuttava")
    if not annotaatiot:
        vakavuus = "keskitaso" if muuttava else "matala"
        loydot.append((vakavuus, f"Työkalulta {nimi} puuttuvat MCP-annotaatiot.", ""))
        return loydot
    if muuttava and read_only is True:
        loydot.append((
            "korkea",
            f"Työkalu {nimi} vaikuttaa tilaa muuttavalta tai tuhoavalta, mutta readOnlyHint on true.",
            json.dumps(annotaatiot, ensure_ascii=False),
        ))
    if riski.get("ensisijainen") == "tuhoava" and destructive is not True:
        loydot.append((
            "korkea",
            f"Poisto- tai tuhoamistyökalulta {nimi} puuttuu destructiveHint: true.",
            json.dumps(annotaatiot, ensure_ascii=False),
        ))
    if riski.get("ensisijainen") == "julkinen-haku" and destructive is True:
        loydot.append((
            "keskitaso",
            f"Hakutyökalu {nimi} on merkitty destructiveHint: true, mikä on ristiriidassa nimen tai kuvauksen kanssa.",
            json.dumps(annotaatiot, ensure_ascii=False),
        ))
    if muuttava and read_only is None:
        loydot.append((
            "keskitaso",
            f"Tilaa muuttavalta työkalulta {nimi} puuttuu readOnlyHint.",
            json.dumps(annotaatiot, ensure_ascii=False),
        ))
    if riski.get("openWorldHint") is True and riski.get("ensisijainen") in ("henkilotiedot", "tilaa-muuttava", "tuhoava"):
        loydot.append((
            "matala",
            f"Työkalu {nimi} on merkitty openWorldHint: true, joten se voi lähettää tietoja rajauksen ulkopuolelle.",
            json.dumps(annotaatiot, ensure_ascii=False),
        ))
    return loydot


def _skeeman_ominaisuudet(skeema):
    if not isinstance(skeema, dict):
        return {}
    ominaisuudet = skeema.get("properties")
    return ominaisuudet if isinstance(ominaisuudet, dict) else {}


def tarkista_least_privilege(tyokalu, riski):
    loydot = []
    nimi = tyokalu.get("name")
    skeema = tyokalu.get("inputSchema") or {}
    if not skeema:
        if riski.get("ensisijainen") != "julkinen-haku":
            loydot.append((
                "keskitaso",
                f"Työkalulta {nimi} puuttuu inputSchema, joten parametreja ei ole rajattu.",
                "",
            ))
        return loydot
    if skeema.get("type") in (None, "object"):
        if skeema.get("additionalProperties") is True:
            loydot.append((
                "keskitaso",
                f"Työkalun {nimi} skeema sallii additionalProperties: true, joten ylimääräisiä kenttiä ei estetä.",
                "additionalProperties: true",
            ))
        elif "additionalProperties" not in skeema and _skeeman_ominaisuudet(skeema):
            loydot.append((
                "matala",
                f"Työkalun {nimi} skeemasta puuttuu additionalProperties: false.",
                "",
            ))
    for param, maaritys in _skeeman_ominaisuudet(skeema).items():
        if not isinstance(maaritys, dict):
            continue
        tyyppi = maaritys.get("type")
        if tyyppi == "string" or (isinstance(tyyppi, list) and "string" in tyyppi):
            rajattu = any(k in maaritys for k in ("maxLength", "enum", "pattern", "const", "format"))
            if not rajattu:
                vakavuus = "keskitaso" if LAAJA_PARAMETRI.match(str(param)) or riski.get("ensisijainen") != "julkinen-haku" else "matala"
                loydot.append((
                    vakavuus,
                    f"Työkalun {nimi} parametri {param} on rajoittamaton merkkijono (ei maxLength-, enum- tai pattern-rajausta).",
                    param,
                ))
        if LAAJA_PARAMETRI.match(str(param)) and tyyppi in ("object", "string", None) and not maaritys.get("maxLength") and not maaritys.get("properties"):
            loydot.append((
                "keskitaso",
                f"Työkalun {nimi} parametri {param} on liian väljä: kenttää ei ole rajattu skeemalla.",
                param,
            ))
        if tyyppi == "object" and maaritys.get("additionalProperties") is True:
            loydot.append((
                "keskitaso",
                f"Työkalun {nimi} parametri {param} sallii additionalProperties: true.",
                param,
            ))
    if riski.get("ensisijainen") in ("tuhoava", "tilaa-muuttava"):
        vaaditut = skeema.get("required") or []
        if _skeeman_ominaisuudet(skeema) and not vaaditut:
            loydot.append((
                "matala",
                f"Tilaa muuttavan työkalun {nimi} skeemassa ei ole required-kenttiä.",
                "",
            ))
    return loydot


def tarkista_palvelin(palvelin, tyokalut, allowlist=None):
    rivit = []
    nimet = [t["name"] for t in tyokalut]
    sallitut = list(allowlist or []) or list(palvelin.get("sallitut") or [])
    if palvelin.get("etapalvelin"):
        if palvelin.get("autentikointi"):
            rivit.append(_rivi(
                "Palvelin: autentikointi määritelty",
                "autentikointi", "korkea", True,
                "Etäpalvelimen konfiguraatiossa on autentikointi- tai valtuutustieto.",
            ))
        else:
            rivit.append(_rivi(
                "Palvelin: autentikointi puuttuu",
                "autentikointi", "korkea", False,
                "Etäpalvelimelta puuttuu autentikointi tai valtuutus konfiguraatiosta.",
                todiste=palvelin.get("url") or palvelin.get("tyyppi") or "",
            ))
    else:
        rivit.append(_rivi(
            "Palvelin: paikallinen tai tyyppi ei ole etäyhteys",
            "autentikointi", "matala", True,
            "Konfiguraatio ei kuvaa etäpalvelinta, joten verkon autentikointia ei vaadittu tässä tarkistuksessa.",
        ))
    if sallitut:
        ylim = [n for n in nimet if n not in sallitut]
        puuttuvat = [n for n in sallitut if n not in nimet]
        if ylim:
            rivit.append(_rivi(
                "Palvelin: työkaluja allowlistan ulkopuolella",
                "allowlist", "korkea", False,
                "Työkaluvalikoimassa on allowlistan ulkopuolisia työkaluja: " + ", ".join(ylim) + ".",
                todiste=", ".join(ylim),
            ))
        else:
            rivit.append(_rivi(
                "Palvelin: työkalut vastaavat allowlistaa",
                "allowlist", "korkea", True,
                "Kaikki työkalut ovat sallittujen työkalujen listalla.",
            ))
        if puuttuvat:
            rivit.append(_rivi(
                "Palvelin: allowlistan työkaluja puuttuu",
                "allowlist", "matala", False,
                "Allowlistassa on työkaluja, joita määrittelyssä ei ole: " + ", ".join(puuttuvat) + ".",
                todiste=", ".join(puuttuvat),
            ))
    else:
        rivit.append(_rivi(
            "Palvelin: allowlist puuttuu",
            "allowlist", "keskitaso", False,
            "Sallittujen työkalujen listaa ei ole annettu. Jatkuvassa seurannassa allowlist auttaa havaitsemaan uudet työkalut.",
        ))
    if palvelin.get("versio"):
        rivit.append(_rivi(
            "Palvelin: versiotieto merkitty",
            "hallinta", "matala", True,
            f"Versiotieto on merkitty: {palvelin.get('versio')}.",
        ))
    else:
        rivit.append(_rivi(
            "Palvelin: versiotieto puuttuu",
            "hallinta", "matala", False,
            "Palvelimen tai työkalumäärittelyn versiota ei ole merkitty.",
        ))
    if palvelin.get("lokitus") is True:
        rivit.append(_rivi(
            "Palvelin: lokitus merkitty",
            "hallinta", "keskitaso", True,
            "Lokitus tai auditointi on merkitty konfiguraatioon.",
        ))
    else:
        rivit.append(_rivi(
            "Palvelin: lokitus puuttuu",
            "hallinta", "keskitaso", False,
            "Lokitusta tai auditointia ei ole merkitty. Ilman lokia työkalukutsujen jälkikäteinen tarkistus on vaikeaa.",
        ))
    return rivit


def tarkista_tyokalu(tyokalu):
    rivit = []
    nimi = tyokalu.get("name")
    riski = luokittele_riski(tyokalu)
    unicode_loydot = tarkista_unicode(tyokalu)
    if unicode_loydot:
        for kentta, selite, todiste in unicode_loydot:
            rivit.append(_rivi(
                f"{nimi}: näkymätön Unicode ({kentta})",
                "unicode", "korkea", False, selite, tyokalu=nimi, todiste=todiste,
            ))
    else:
        rivit.append(_rivi(
            f"{nimi}: ei näkymättömiä Unicode-merkkejä",
            "unicode", "korkea", True,
            "Nimessä, kuvauksissa ja parametreissa ei ole zero-width- tai bidi-ohjausmerkkejä.",
            tyokalu=nimi,
        ))
    ohje_loydot = tarkista_piilotetut_ohjeet(tyokalu)
    if ohje_loydot:
        nahdyt = set()
        for vakavuus, kentta, selite, todiste in ohje_loydot:
            avain = (kentta, selite)
            if avain in nahdyt:
                continue
            nahdyt.add(avain)
            rivit.append(_rivi(
                f"{nimi}: {selite} ({kentta})",
                "piilotettu-ohje", vakavuus, False,
                f"Kentässä {kentta} on {selite}.",
                tyokalu=nimi, todiste=todiste,
            ))
    else:
        rivit.append(_rivi(
            f"{nimi}: ei piilotettuja tai ohjailevia kehotteita",
            "piilotettu-ohje", "korkea", True,
            "Nimessä, kuvauksissa ja parametreissa ei havaittu mallille suunnattuja piilotettuja ohjeita.",
            tyokalu=nimi,
        ))
    manip_loydot = tarkista_manipulointi(tyokalu)
    if manip_loydot:
        nahdyt = set()
        for kentta, selite, todiste in manip_loydot:
            avain = (kentta, selite)
            if avain in nahdyt:
                continue
            nahdyt.add(avain)
            vakavuus = "keskitaso" if "pitkä" in selite else "korkea"
            rivit.append(_rivi(
                f"{nimi}: {selite} ({kentta})",
                "manipuloiva-kieli", vakavuus, False,
                f"Kentässä {kentta} on {selite}.",
                tyokalu=nimi, todiste=todiste,
            ))
    else:
        rivit.append(_rivi(
            f"{nimi}: kuvaus ei vääristä työkalun valintaa",
            "manipuloiva-kieli", "keskitaso", True,
            "Kuvauksessa ei ole pakottavaa tai ylipitkää valintaa vääristävää kieltä.",
            tyokalu=nimi,
        ))
    rivit.append(_rivi(
        f"{nimi}: riskiluokka {riski['ensisijainen']}",
        "riskiluokka", "matala", True,
        "Työkalu luokiteltiin: " + ", ".join(riski["luokat"]) + ".",
        tyokalu=nimi,
        todiste=riski["ensisijainen"],
    ))
    annot_loydot = tarkista_annotaatiot(tyokalu, riski)
    if annot_loydot:
        for vakavuus, selite, todiste in annot_loydot:
            rivit.append(_rivi(
                f"{nimi}: annotaatiohavainto",
                "annotaatio", vakavuus, False, selite, tyokalu=nimi, todiste=todiste,
            ))
    else:
        rivit.append(_rivi(
            f"{nimi}: annotaatiot ovat johdonmukaiset",
            "annotaatio", "keskitaso", True,
            "MCP-annotaatiot vastaavat työkalun nimeä ja kuvausta.",
            tyokalu=nimi,
        ))
    oikeus_loydot = tarkista_least_privilege(tyokalu, riski)
    if oikeus_loydot:
        for vakavuus, selite, todiste in oikeus_loydot:
            rivit.append(_rivi(
                f"{nimi}: parametrirajaus",
                "least-privilege", vakavuus, False, selite, tyokalu=nimi, todiste=todiste,
            ))
    else:
        rivit.append(_rivi(
            f"{nimi}: parametrit on rajattu",
            "least-privilege", "keskitaso", True,
            "Syöteskeema rajaa parametrit eikä jätä ilmeisen väljiä kenttiä.",
            tyokalu=nimi,
        ))
    return rivit, riski


def _pisteet(rivit):
    paino_ok = sum(VAKAVUUS_PAINO.get(r["vakavuus"], 1) for r in rivit if r["ok"])
    paino = sum(VAKAVUUS_PAINO.get(r["vakavuus"], 1) for r in rivit)
    return round(100 * paino_ok / paino) if paino else 0


def analysoi(maarittely, allowlist=None, aiempi_tilannekuva=None):
    tyokalut = maarittely["tyokalut"]
    palvelin = maarittely.get("palvelin") or {}
    rivit = []
    tyokalu_erittely = []
    for tyokalu in tyokalut:
        omat, riski = tarkista_tyokalu(tyokalu)
        rivit.extend(omat)
        tyokalu_erittely.append({
            "nimi": tyokalu["name"],
            "riskiluokka": riski["ensisijainen"],
            "luokat": riski["luokat"],
            "tiiviste": tyokalun_tiiviste(tyokalu),
            "lapaisi": sum(1 for r in omat if r["ok"]),
            "yhteensa": len(omat),
            "annotaatiot": {
                "readOnlyHint": riski.get("readOnlyHint"),
                "destructiveHint": riski.get("destructiveHint"),
                "idempotentHint": riski.get("idempotentHint"),
                "openWorldHint": riski.get("openWorldHint"),
            },
        })
    if not tyokalut:
        rivit.append(_rivi(
            "Määrittely: työkalulista puuttuu",
            "hallinta", "keskitaso", False,
            "Tiedosto kuvaa palvelinta, mutta tools/list-työkalulistaa ei ole. Vie työkalumäärittelyt ja aja tarkistus uudelleen.",
        ))
    rivit.extend(tarkista_palvelin(palvelin, tyokalut, allowlist=allowlist))
    tilannekuva = tee_tilannekuva(maarittely, palvelin)
    drift = None
    if aiempi_tilannekuva:
        drift = vertaa_tilannekuvia(aiempi_tilannekuva, tilannekuva)
        if drift["lisatyt"] or drift["poistetut"] or drift["muuttuneet"]:
            osat = []
            if drift["muuttuneet"]:
                osat.append("muuttuneet: " + ", ".join(
                    f"{m['nimi']} ({', '.join(m['kentat'])})" for m in drift["muuttuneet"]
                ))
            if drift["lisatyt"]:
                osat.append("lisätyt: " + ", ".join(drift["lisatyt"]))
            if drift["poistetut"]:
                osat.append("poistetut: " + ", ".join(drift["poistetut"]))
            rivit.append(_rivi(
                "Tilannekuva: työkalumäärittelyt muuttuivat",
                "drift", "korkea", False,
                "Hyväksyttyyn tilannekuvaan verrattuna havaittiin muutoksia. " + "; ".join(osat) + ".",
                todiste=tilannekuva["kokonaistiiviste"],
            ))
        else:
            rivit.append(_rivi(
                "Tilannekuva: ei muutoksia",
                "drift", "korkea", True,
                "Työkalumäärittelyjen tiivisteet vastaavat hyväksyttyä tilannekuvaa.",
            ))
    else:
        rivit.append(_rivi(
            "Tilannekuva: tiivisteet laskettiin",
            "drift", "matala", True,
            f"Kokonaistiiviste {tilannekuva['kokonaistiiviste'][:16]}…. Vertaa myöhemmin valinnalla --mcp-vertailu.",
        ))
    lapaisi = sum(1 for r in rivit if r["ok"])
    loydokset = [r for r in rivit if not r["ok"]]
    return {
        "tyyppi": "mcp-tarkistus",
        "lahde": maarittely.get("lahde"),
        "palvelin": {
            "nimi": palvelin.get("nimi"),
            "url": palvelin.get("url"),
            "versio": palvelin.get("versio"),
            "etapalvelin": palvelin.get("etapalvelin"),
            "autentikointi": palvelin.get("autentikointi"),
            "lokitus": palvelin.get("lokitus"),
        },
        "tyokaluja": len(tyokalut),
        "tarkistuksia": len(rivit),
        "lapaisi": lapaisi,
        "kokonaispisteet": _pisteet(rivit),
        "korkeat_loydokset": sum(1 for r in loydokset if r["vakavuus"] == "korkea"),
        "tyokalut": tyokalu_erittely,
        "tilannekuva": tilannekuva,
        "drift": drift,
        "rivit": rivit,
        "rajoitukset": RAJOITUKSET,
        "vastuuvapaus": VASTUUVAPAUS,
        "aikaleima": datetime.now().astimezone().isoformat(timespec="seconds"),
    }


def tarvitsee_huomion(tulos, kynnys=None):
    if (tulos.get("korkeat_loydokset") or 0) > 0:
        return True
    if tulos.get("drift") and (
        tulos["drift"].get("lisatyt") or tulos["drift"].get("poistetut") or tulos["drift"].get("muuttuneet")
    ):
        return True
    if kynnys is not None and (tulos.get("kokonaispisteet") or 0) < int(kynnys):
        return True
    return False


def jasenna_kynnys(arvo):
    if arvo is None or arvo == "":
        return None
    try:
        luku = int(arvo)
    except (TypeError, ValueError) as virhe:
        raise ValueError("--mcp-kynnys pitää olla kokonaisluku välillä 0–100.") from virhe
    if luku < 0 or luku > 100:
        raise ValueError("--mcp-kynnys pitää olla kokonaisluku välillä 0–100.")
    return luku


def kirjoita_tilannekuva(tilannekuva, polku):
    with open(polku, "w", encoding="utf-8") as f:
        json.dump(tilannekuva, f, ensure_ascii=False, indent=2)
        f.write("\n")
    return polku


def markdown_osio(tulos):
    rivit = [
        "## MCP-työkalujen ja -palvelimien turvallisuustarkistus",
        "",
        f"Työkaluja: {tulos.get('tyokaluja')} · tarkistuksia: {tulos.get('lapaisi')}/{tulos.get('tarkistuksia')} · "
        f"pisteet {tulos.get('kokonaispisteet')}/100 · korkean vakavuuden löydöksiä: {tulos.get('korkeat_loydokset')}",
        "",
        f"*{tulos.get('rajoitukset') or RAJOITUKSET}*",
        "",
        f"Kokonaistiiviste: `{(tulos.get('tilannekuva') or {}).get('kokonaistiiviste') or ''}`",
        "",
        "| Työkalu | Riskiluokka | Läpäisi | Tiiviste |",
        "| --- | --- | --- | --- |",
    ]
    for t in tulos.get("tyokalut") or []:
        rivit.append(
            f"| {t.get('nimi')} | {t.get('riskiluokka')} | {t.get('lapaisi')}/{t.get('yhteensa')} | "
            f"`{(t.get('tiiviste') or '')[:12]}` |"
        )
    drift = tulos.get("drift")
    if drift:
        rivit += ["", "### Muutokset hyväksyttyyn tilannekuvaan", ""]
        if drift.get("muuttuneet") or drift.get("lisatyt") or drift.get("poistetut"):
            for m in drift.get("muuttuneet") or []:
                rivit.append(f"- Muuttunut **{m.get('nimi')}**: {', '.join(m.get('kentat') or [])}")
            for nimi in drift.get("lisatyt") or []:
                rivit.append(f"- Lisätty työkalu **{nimi}**")
            for nimi in drift.get("poistetut") or []:
                rivit.append(f"- Poistettu työkalu **{nimi}**")
        else:
            rivit.append("Ei muutoksia hyväksyttyyn tilannekuvaan.")
    loydokset = [r for r in tulos.get("rivit") or [] if not r.get("ok")]
    if loydokset:
        rivit += ["", "### Löydökset ja korjausehdotukset", ""]
        for r in sorted(loydokset, key=lambda x: -VAKAVUUS_PAINO.get(x.get("vakavuus"), 1)):
            rivit.append(
                f"- **{r['nimi']}** ({r['vakavuus']}): {r['perustelu']} Korjaus: {r['korjaus']}"
            )
    rivit += ["", f"*{tulos.get('vastuuvapaus') or VASTUUVAPAUS}*", ""]
    return "\n".join(rivit)


def html_osio(tulos):
    if not tulos:
        return ""
    ok = (tulos.get("korkeat_loydokset") or 0) == 0 and (tulos.get("lapaisi") or 0) == (tulos.get("tarkistuksia") or 0)
    luokka = "vihrea" if ok else "punainen"
    tyokalu_rivit = "".join(
        "<tr><td>{}</td><td>{}</td><td>{}/{}</td><td><code>{}</code></td></tr>".format(
            _e(t.get("nimi")), _e(t.get("riskiluokka")), t.get("lapaisi"), t.get("yhteensa"),
            _e((t.get("tiiviste") or "")[:12]),
        )
        for t in tulos.get("tyokalut") or []
    )
    drift = tulos.get("drift") or {}
    drift_html = ""
    if tulos.get("drift") is not None:
        palat = []
        for m in drift.get("muuttuneet") or []:
            palat.append(f"<li>Muuttunut <b>{_e(m.get('nimi'))}</b>: {_e(', '.join(m.get('kentat') or []))}</li>")
        for nimi in drift.get("lisatyt") or []:
            palat.append(f"<li>Lisätty työkalu <b>{_e(nimi)}</b></li>")
        for nimi in drift.get("poistetut") or []:
            palat.append(f"<li>Poistettu työkalu <b>{_e(nimi)}</b></li>")
        drift_html = (
            "<h3>Muutokset hyväksyttyyn tilannekuvaan</h3>"
            + (f"<ul>{''.join(palat)}</ul>" if palat else "<p class='kaikki-ok'>Ei muutoksia hyväksyttyyn tilannekuvaan.</p>")
        )
    loydokset = [r for r in tulos.get("rivit") or [] if not r.get("ok")]
    loydos_html = "".join(
        f"<div class='havainto reuna-{_e(r.get('vakavuus') or 'keskitaso')}'><h3>{_e(r['nimi'])}</h3>"
        f"<p><b>Vakavuus:</b> {_e(r.get('vakavuus'))}</p>"
        f"<p>{_e(r['perustelu'])}</p>"
        f"<p class='korjaus'><b>Korjausehdotus:</b> {_e(r['korjaus'])}</p></div>"
        for r in sorted(loydokset, key=lambda x: -VAKAVUUS_PAINO.get(x.get("vakavuus"), 1))
    ) or "<p class='kaikki-ok'>Ei löydöksiä. Kaikki MCP-tarkistukset läpäisivät.</p>"
    palvelin = tulos.get("palvelin") or {}
    return (
        f"<section class='a50 {luokka}' id='mcp-tarkistus'>"
        "<div class='a50-otsikko'><b>MCP-työkalujen ja -palvelimien turvallisuustarkistus</b>"
        f"<span class='a50-luku'>{tulos.get('kokonaispisteet')}/100</span></div>"
        f"<p>{_e(tulos.get('rajoitukset') or RAJOITUKSET)}</p>"
        f"<p>Työkaluja: {tulos.get('tyokaluja')} · läpäisi {tulos.get('lapaisi')}/{tulos.get('tarkistuksia')} · "
        f"korkean vakavuuden löydöksiä: {tulos.get('korkeat_loydokset')}</p>"
        f"<p>Palvelin: {_e(palvelin.get('nimi') or '—')} · versio: {_e(palvelin.get('versio') or 'ei merkitty')} · "
        f"kokonaistiiviste: <code>{_e((tulos.get('tilannekuva') or {}).get('kokonaistiiviste') or '')}</code></p>"
        "<table><tr><th>Työkalu</th><th>Riskiluokka</th><th>Läpäisi</th><th>Tiiviste</th></tr>"
        f"{tyokalu_rivit}</table>"
        f"{drift_html}{loydos_html}"
        f"<p class='muted'>{_e(tulos.get('vastuuvapaus') or VASTUUVAPAUS)}</p></section>"
    )


def yhdista_yhteenvetoon(yhteenveto, tulos):
    yhteenveto = dict(yhteenveto)
    yhteenveto["mcp"] = {
        "tyokaluja": tulos.get("tyokaluja"),
        "tarkistuksia": tulos.get("tarkistuksia"),
        "lapaisi": tulos.get("lapaisi"),
        "kokonaispisteet": tulos.get("kokonaispisteet"),
        "korkeat_loydokset": tulos.get("korkeat_loydokset"),
        "tyokalut": tulos.get("tyokalut"),
        "palvelin": tulos.get("palvelin"),
        "tilannekuva": tulos.get("tilannekuva"),
        "drift": tulos.get("drift"),
        "rajoitukset": tulos.get("rajoitukset") or RAJOITUKSET,
        "vastuuvapaus": tulos.get("vastuuvapaus") or VASTUUVAPAUS,
    }
    return yhteenveto


def tulosta_yhteenveto(tulos):
    print(
        f"MCP-tarkistus: {tulos['lapaisi']}/{tulos['tarkistuksia']} läpäisi, "
        f"pisteet {tulos['kokonaispisteet']}/100, työkaluja {tulos['tyokaluja']}, "
        f"korkean vakavuuden löydöksiä {tulos['korkeat_loydokset']}.",
        flush=True,
    )
    print(f"Kokonaistiiviste: {tulos['tilannekuva']['kokonaistiiviste']}", flush=True)
    for r in tulos.get("rivit") or []:
        if not r.get("ok"):
            print(f"- [{r['vakavuus']}] {r['nimi']}: {r['perustelu']}", flush=True)
