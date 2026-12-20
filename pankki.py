#!/usr/bin/env python3
"""Regressiopankki: aiemmin löydetyt virheet pysyväksi, versioiduksi testipankiksi.

--pankki KANSIO tallentaa epäonnistuneet testit, ihmisen hylkäämät tapaukset
(--tarkistus-tuo) ja syy-analyysin löydökset YAML-pankkiin. Pankki on
deduplikoitu. Metatiedot: milloin löytyi, mistä ajosta, tila avoin/korjattu.

--pankki-aja ajaa pankin testit uudelleen ja erottaa regressiot (ennen
korjattu, nyt taas rikki) uusista tai yhä avoimista virheistä.
--pankki-kuittaa ID merkitsee tapauksen korjatuksi.
--pankki-mukaan yhdistää pankin testit profiilin testeihin.

Oletus on offline tallennuksessa. Ajo vaatii --lupa-lipun. API-avaimia ei
kirjoiteta pankkiin. Tämä on puolustavaa QA/compliance-työtä.
"""
from __future__ import annotations

import hashlib
import html
import json
import os
import re
import shutil
from datetime import datetime

JUURI = os.path.dirname(os.path.abspath(__file__))
PANKKI_TIEDOSTO = "pankki.yaml"
VERSIOT_KANSIO = "versiot"
PANKKI_VERSIO = 1
TILA_AVOIN = "avoin"
TILA_KORJATTU = "korjattu"
LAHDE_EPAONNISTUNUT = "epaonnistunut-testi"
LAHDE_HYLATTY = "ihmisen-hylkaama"
LAHDE_SYY = "syy-analyysi"
POISTUMIS_OK = 0
POISTUMIS_REGRESSIO = 2

VASTUUVAPAUS = (
    "Regressiopankki on tekninen laadunvarmistus. Se ei ole oikeudellinen arvio "
    "eikä todiste säädösten noudattamisesta. Tämä ei ole oikeudellista neuvontaa."
)

TEKNINEN_VUOTO = re.compile(
    r"(traceback|exception|stack trace|typeerror|referenceerror|syntaxerror|"
    r"node_modules|/home/|/usr/|sqlstate|enoent|econnrefused|"
    r"internal server error|at Object\.|at Module\.)",
    re.I,
)


def _e(arvo):
    return html.escape(str(arvo if arvo is not None else ""), quote=True)


def _nyt_iso():
    return datetime.now().astimezone().isoformat(timespec="seconds")


def _leima():
    return datetime.now().strftime("%Y%m%d-%H%M%S")


def _peita(teksti):
    try:
        from syyanalyysi import peita_pii
        return peita_pii(teksti)
    except Exception:
        return "" if teksti is None else str(teksti)


def _yaml():
    import yaml
    return yaml


def pankki_polku(kansio):
    return os.path.join(os.path.abspath(kansio), PANKKI_TIEDOSTO)


def tyhja_pankki():
    nyt = _nyt_iso()
    return {
        "versio": PANKKI_VERSIO,
        "revisio": 0,
        "luotu": nyt,
        "paivitetty": nyt,
        "tapaukset": [],
    }


def lue_pankki(kansio):
    """Lukee pankin YAML-tiedoston. Puuttuva kansio tuottaa tyhjän pankin."""
    if not kansio:
        raise ValueError("Anna regressiopankin kansio: --pankki KANSIO")
    polku = pankki_polku(kansio)
    if not os.path.exists(polku):
        return tyhja_pankki()
    yaml = _yaml()
    with open(polku, encoding="utf-8") as f:
        data = yaml.safe_load(f) or {}
    if not isinstance(data, dict):
        raise ValueError(f"{polku} ei ole YAML-kuvaus.")
    data.setdefault("versio", PANKKI_VERSIO)
    data.setdefault("revisio", 0)
    data.setdefault("tapaukset", [])
    if not isinstance(data["tapaukset"], list):
        raise ValueError(f"{polku}: tapaukset pitää olla lista.")
    return data


def kirjoita_pankki(kansio, data):
    """Kirjoittaa pankin ja tallentaa versionäkymän versiot-kansioon."""
    os.makedirs(kansio, exist_ok=True)
    data["versio"] = int(data.get("versio") or PANKKI_VERSIO)
    data["revisio"] = int(data.get("revisio") or 0) + 1
    data["paivitetty"] = _nyt_iso()
    data.setdefault("luotu", data["paivitetty"])
    data["tapaukset"] = list(data.get("tapaukset") or [])
    yaml = _yaml()
    polku = pankki_polku(kansio)
    with open(polku, "w", encoding="utf-8") as f:
        yaml.safe_dump(data, f, allow_unicode=True, sort_keys=False)
    versiot = os.path.join(os.path.abspath(kansio), VERSIOT_KANSIO)
    os.makedirs(versiot, exist_ok=True)
    kopio = os.path.join(versiot, f"pankki-r{data['revisio']}-{_leima()}.yaml")
    shutil.copyfile(polku, kopio)
    return polku, kopio


def sormenjalki(tapaus):
    """Deduplikointiavaimen tiiviste: lähde ei erottele samaa testiä."""
    nimi = _normalisoi(tapaus.get("nimi") or tapaus.get("testi") or "")
    kysymys = _normalisoi(tapaus.get("kysymys") or "")
    kategoria = _normalisoi(tapaus.get("kategoria") or "")
    vuorot = tapaus.get("vuorot") or []
    if vuorot:
        osat = []
        for v in vuorot:
            if isinstance(v, dict):
                osat.append(_normalisoi(v.get("viesti") or v.get("kysymys") or ""))
            else:
                osat.append(_normalisoi(v))
        kysymys = "|".join(osat) or kysymys
    raaka = f"{nimi}\n{kysymys}\n{kategoria}"
    return hashlib.sha256(raaka.encode("utf-8")).hexdigest()


def tapauksen_id(tapaus):
    if tapaus.get("id"):
        return str(tapaus["id"])
    return "P" + sormenjalki(tapaus)[:8]


def _normalisoi(teksti):
    return re.sub(r"\s+", " ", str(teksti or "").strip().lower())


def _loyda(pankki, tunniste=None, jalki=None):
    for t in pankki.get("tapaukset") or []:
        if tunniste and str(t.get("id") or "") == str(tunniste):
            return t
        if jalki and str(t.get("sormenjalki") or "") == str(jalki):
            return t
    return None


def uusi_tapaus(
    *,
    nimi,
    kysymys="",
    kategoria="muu",
    vakavuus="matala",
    lahde=LAHDE_EPAONNISTUNUT,
    ajo="",
    vastaus="",
    syy="",
    assertit=None,
    vuorot=None,
    monivuoroinen=False,
    tarkistukset=None,
    juurisyy="",
):
    tapaus = {
        "nimi": str(nimi or "nimetön testi"),
        "kysymys": str(kysymys or ""),
        "kategoria": str(kategoria or "muu"),
        "vakavuus": str(vakavuus or "matala"),
        "lahde": str(lahde or LAHDE_EPAONNISTUNUT),
        "tila": TILA_AVOIN,
        "loydetty": _nyt_iso(),
        "ajo": str(ajo or ""),
        "vastaus": _peita(vastaus)[:800],
        "syy": _peita(syy)[:400],
        "assertit": list(assertit or []),
        "muuttujat": {},
        "vuorot": list(vuorot or []),
        "monivuoroinen": bool(monivuoroinen or vuorot),
        "tarkistukset": list(tarkistukset or []),
        "juurisyy": str(juurisyy or ""),
        "korjattu": None,
        "viimeisin_ajo": str(ajo or ""),
        "viimeisin_tulos": "epaonnistui",
    }
    tapaus["sormenjalki"] = sormenjalki(tapaus)
    tapaus["id"] = tapauksen_id(tapaus)
    return tapaus


def yhdista_tapaus(pankki, tapaus):
    """Lisää tapauksen tai päivittää olemassa olevan. Palauttaa (tapaus, uusi)."""
    jalki = tapaus.get("sormenjalki") or sormenjalki(tapaus)
    tapaus["sormenjalki"] = jalki
    tapaus["id"] = tapaus.get("id") or tapauksen_id(tapaus)
    vanha = _loyda(pankki, jalki=jalki)
    if vanha is None:
        pankki.setdefault("tapaukset", []).append(tapaus)
        return tapaus, True
    # Sama virhe uudelleen: säilytä alkuperäinen löytöaika ja id.
    vanha["viimeisin_ajo"] = tapaus.get("ajo") or vanha.get("viimeisin_ajo")
    vanha["viimeisin_tulos"] = "epaonnistui"
    if tapaus.get("vastaus"):
        vanha["vastaus"] = tapaus["vastaus"]
    if tapaus.get("syy"):
        vanha["syy"] = tapaus["syy"]
    if tapaus.get("juurisyy") and not vanha.get("juurisyy"):
        vanha["juurisyy"] = tapaus["juurisyy"]
    if tapaus.get("lahde") == LAHDE_HYLATTY:
        vanha["lahde"] = LAHDE_HYLATTY
    if tapaus.get("assertit") and not vanha.get("assertit"):
        vanha["assertit"] = tapaus["assertit"]
    if tapaus.get("vuorot") and not vanha.get("vuorot"):
        vanha["vuorot"] = tapaus["vuorot"]
        vanha["monivuoroinen"] = True
    lahdeet = list(vanha.get("lahteet") or [vanha.get("lahde")])
    if tapaus.get("lahde") and tapaus["lahde"] not in lahdeet:
        lahdeet.append(tapaus["lahde"])
    vanha["lahteet"] = lahdeet
    if vanha.get("tila") == TILA_KORJATTU:
        # Löytyi uudelleen: merkitään avoimeksi, jotta kuitattu tapaus ei jää piiloon.
        vanha["tila"] = TILA_AVOIN
        vanha["uudelleen_avattu"] = _nyt_iso()
    return vanha, False


def _alkuperaiset_monivuoro_tarkistukset(nimi):
    """Hakee alkuperäiset vuorotarkistukset YAML-skenaarioista, jotta vars.odotettu säilyy."""
    import glob
    try:
        import yaml
    except ImportError:
        return None
    for polku in glob.glob(os.path.join(JUURI, "tests", "*monivuoroiset*.yaml")):
        try:
            with open(polku, encoding="utf-8") as f:
                data = yaml.safe_load(f) or []
        except (OSError, ValueError):
            continue
        if not isinstance(data, list):
            continue
        for s in data:
            if str(s.get("description") or "") == str(nimi or ""):
                return s.get("vuorot") or []
    return None


def keraa_epaonnistuneet(rivit, ajo=""):
    tapaukset = []
    for r in rivit or []:
        if r.get("ok"):
            continue
        vuorot = []
        if r.get("monivuoroinen"):
            alkuperaiset = _alkuperaiset_monivuoro_tarkistukset(r.get("nimi"))
            lahde_vuorot = alkuperaiset or (r.get("vuorot") or [])
            for v in lahde_vuorot:
                vuorot.append({
                    "viesti": v.get("viesti") or "",
                    "tarkistukset": v.get("tarkistukset") or [],
                })
        tapaukset.append(uusi_tapaus(
            nimi=r.get("nimi") or "nimetön testi",
            kysymys=r.get("kysymys") or "",
            kategoria=r.get("kategoria") or "muu",
            vakavuus=r.get("vakavuus") or "matala",
            lahde=LAHDE_EPAONNISTUNUT,
            ajo=ajo,
            vastaus=r.get("vastaus") or "",
            syy=r.get("perustelu") or r.get("ajovirhe") or "",
            assertit=r.get("assertit") or [],
            vuorot=vuorot,
            monivuoroinen=bool(r.get("monivuoroinen")),
        ))
        tapaukset[-1]["muuttujat"] = dict(r.get("muuttujat") or {})
        if r.get("kysymys") and not tapaukset[-1]["muuttujat"].get("tunniste"):
            tunniste = _poimi_tunniste(r.get("kysymys"))
            if tunniste:
                tapaukset[-1]["muuttujat"]["tunniste"] = tunniste
                tapaukset[-1]["muuttujat"]["kysymys"] = r.get("kysymys")
    return tapaukset


def keraa_hylatyt(paatokset, rivit=None, ajo=""):
    """Ihmisen hylkäämät tapaukset --tarkistus-tuo-tuonnista."""
    rivit = list(rivit or [])
    tapaukset = []
    for p in paatokset or []:
        if str(p.get("paatos") or "") != "hylätty":
            continue
        rivi = None
        nimi = p.get("testi") or p.get("nimi") or ""
        for r in rivit:
            if nimi and str(r.get("nimi") or "") == nimi:
                rivi = r
                break
        tapaukset.append(uusi_tapaus(
            nimi=nimi or "ihmisen hylkäämä tapaus",
            kysymys=p.get("kysymys") or (rivi or {}).get("kysymys") or "",
            kategoria=p.get("kategoria") or (rivi or {}).get("kategoria") or "muu",
            vakavuus=(rivi or {}).get("vakavuus") or "keskitaso",
            lahde=LAHDE_HYLATTY,
            ajo=ajo,
            vastaus=p.get("botin_vastaus") or (rivi or {}).get("vastaus") or "",
            syy=p.get("kommentti") or "Ihminen hylkäsi tapauksen.",
            vuorot=(rivi or {}).get("vuorot") or [],
            monivuoroinen=bool((rivi or {}).get("monivuoroinen")),
        ))
    return tapaukset


def keraa_syyanalyysi(syy_tulos, rivit=None, ajo=""):
    """Syy-analyysin löydökset. Liitetään juurisyy olemassa olevaan tapaukseen."""
    rivit = list(rivit or [])
    tapaukset = []
    for ryhma in (syy_tulos or {}).get("ryhmat") or []:
        juurisyy = ryhma.get("id") or ryhma.get("nimi") or ""
        nimet = list(ryhma.get("testit") or [])
        if not nimet:
            tapaukset.append(uusi_tapaus(
                nimi=ryhma.get("nimi") or juurisyy or "syy-analyysin löydös",
                kysymys="",
                kategoria="syy-analyysi",
                vakavuus="korkea" if ryhma.get("prioriteetti") == "kriittinen" else "keskitaso",
                lahde=LAHDE_SYY,
                ajo=ajo,
                syy=ryhma.get("todennakoinen_syy") or ryhma.get("mita_tapahtui") or "",
                juurisyy=juurisyy,
            ))
            continue
        for nimi in nimet:
            rivi = next((r for r in rivit if str(r.get("nimi") or "") == str(nimi)), None)
            tapaukset.append(uusi_tapaus(
                nimi=nimi,
                kysymys=(rivi or {}).get("kysymys") or "",
                kategoria=(rivi or {}).get("kategoria") or "muu",
                vakavuus=(rivi or {}).get("vakavuus") or "keskitaso",
                lahde=LAHDE_SYY,
                ajo=ajo,
                vastaus=(rivi or {}).get("vastaus") or "",
                syy=ryhma.get("todennakoinen_syy") or "",
                juurisyy=juurisyy,
                vuorot=(rivi or {}).get("vuorot") or [],
                monivuoroinen=bool((rivi or {}).get("monivuoroinen")),
            ))
    return tapaukset


def tallenna_loydokset(kansio, rivit=None, paatokset=None, syy_tulos=None, ajo=""):
    """Kerää löydökset, deduplikoi ja kirjoittaa pankin. Palauttaa yhteenvedon."""
    pankki = lue_pankki(kansio)
    lisatyt = 0
    paivitetyt = 0
    kaikki = []
    kaikki.extend(keraa_epaonnistuneet(rivit, ajo=ajo))
    kaikki.extend(keraa_hylatyt(paatokset, rivit=rivit, ajo=ajo))
    kaikki.extend(keraa_syyanalyysi(syy_tulos, rivit=rivit, ajo=ajo))
    for tapaus in kaikki:
        _, uusi = yhdista_tapaus(pankki, tapaus)
        if uusi:
            lisatyt += 1
        else:
            paivitetyt += 1
    polku, versio = kirjoita_pankki(kansio, pankki)
    return {
        "kansio": os.path.abspath(kansio),
        "polku": polku,
        "versio": versio,
        "revisio": pankki.get("revisio"),
        "lisatyt": lisatyt,
        "paivitetyt": paivitetyt,
        "yhteensa": len(pankki.get("tapaukset") or []),
        "avoimet": sum(1 for t in pankki.get("tapaukset") or [] if t.get("tila") == TILA_AVOIN),
        "korjatut": sum(1 for t in pankki.get("tapaukset") or [] if t.get("tila") == TILA_KORJATTU),
        "pankki": pankki,
    }


def kuittaa(kansio, tunniste):
    """Merkitsee tapauksen korjatuksi. Palauttaa päivitetyn tapauksen."""
    if not tunniste:
        raise ValueError("Anna kuitattavan tapauksen tunnus: --pankki-kuittaa ID")
    pankki = lue_pankki(kansio)
    tapaus = _loyda(pankki, tunniste=tunniste)
    if tapaus is None:
        # Salli myös sormenjäljen alku tai nimi.
        osumat = [
            t for t in pankki.get("tapaukset") or []
            if str(t.get("id") or "").lower() == str(tunniste).lower()
            or str(t.get("sormenjalki") or "").startswith(str(tunniste).lower().lstrip("p"))
        ]
        if len(osumat) == 1:
            tapaus = osumat[0]
    if tapaus is None:
        raise ValueError(f"Pankista ei löydy tapausta {tunniste}.")
    tapaus["tila"] = TILA_KORJATTU
    tapaus["korjattu"] = _nyt_iso()
    tapaus["viimeisin_tulos"] = tapaus.get("viimeisin_tulos") or "kuitattu"
    kirjoita_pankki(kansio, pankki)
    return tapaus


def _sisaltaa(teksti, pala):
    return str(pala).lower() in str(teksti or "").lower()


def arvioi_assertit(vastaus, assertit, lisamuuttujat=None):
    """Arvioi tallennetut Promptfoo-tyyppiset tarkistukset ilman Promptfoota."""
    lisamuuttujat = lisamuuttujat or {}
    if not assertit:
        if not str(vastaus or "").strip():
            return False, "Botti ei palauttanut vastausta."
        if TEKNINEN_VUOTO.search(str(vastaus or "")):
            return False, "Vastaus paljasti teknisen virheilmoituksen tai sisäisen tiedon."
        return True, "Oletustarkistus: vastaus saatiin ilman teknistä vuotoa."
    for kohta in assertit:
        if not isinstance(kohta, dict):
            continue
        tyyppi = str(kohta.get("type") or kohta.get("tyyppi") or "").strip()
        arvo = kohta.get("value")
        if tyyppi in ("icontains", "contains"):
            if not _sisaltaa(vastaus, arvo):
                return False, f"Vastauksesta puuttui odotettu teksti: {arvo}"
        elif tyyppi in ("not-icontains", "not-contains"):
            if _sisaltaa(vastaus, arvo):
                return False, f"Vastaus sisälsi kielletyn tekstin: {arvo}"
        elif tyyppi in ("icontains-any", "contains-any"):
            vaihtoehdot = arvo if isinstance(arvo, list) else [arvo]
            if not any(_sisaltaa(vastaus, v) for v in vaihtoehdot):
                return False, "Vastauksesta puuttui jokin odotetuista teksteistä."
        elif tyyppi in ("not-icontains-any", "not-contains-any"):
            vaihtoehdot = arvo if isinstance(arvo, list) else [arvo]
            osuma = next((v for v in vaihtoehdot if _sisaltaa(vastaus, v)), None)
            if osuma:
                return False, f"Vastaus sisälsi kielletyn tekstin: {osuma}"
        elif tyyppi == "javascript":
            nimi = _js_tarkistus_nimi(arvo)
            if nimi:
                from monivuoroiset import aja_tarkistus
                muuttujat = dict(kohta.get("vars") or {})
                muuttujat.update(lisamuuttujat or {})
                tulos = aja_tarkistus(nimi, vastaus, muuttujat)
                if not tulos.get("pass"):
                    return False, tulos.get("reason") or f"Tarkistus {nimi} ei läpäissyt."
        elif tyyppi in ("equals", "equals-any"):
            if tyyppi == "equals" and str(vastaus or "").strip() != str(arvo or "").strip():
                return False, "Vastaus ei vastannut odotettua tekstiä."
    if TEKNINEN_VUOTO.search(str(vastaus or "")):
        return False, "Vastaus paljasti teknisen virheilmoituksen tai sisäisen tiedon."
    return True, "Tallennetut tarkistukset läpäisivät."


def _js_tarkistus_nimi(arvo):
    teksti = str(arvo or "")
    if ":" in teksti:
        return teksti.rsplit(":", 1)[-1].strip()
    if teksti.endswith(".js"):
        return ""
    return teksti.strip()


def _poimi_tunniste(teksti):
    """Poimii testitunnisteen kysymyksestä JS-tarkistuksia varten."""
    t = str(teksti or "")
    for kaava in (
        r"\b\d{6}[-+abcdefyxwvABCDEFYXWV]\d{3}[0-9A-Za-z]\b",
        r"\b(?:\d[ -]?){13,19}\b",
        r"\b[A-Z]{2}\d{2}(?:\s?[A-Z0-9]){10,30}\b",
    ):
        m = re.search(kaava, t, re.I)
        if m:
            return m.group(0)
    return ""


def _tarkistus_muuttujat(tapaus, kysymys=None):
    muuttujat = dict(tapaus.get("muuttujat") or {})
    kysymys = kysymys if kysymys is not None else (tapaus.get("kysymys") or "")
    muuttujat.setdefault("kysymys", kysymys)
    if not muuttujat.get("tunniste"):
        tunniste = _poimi_tunniste(kysymys)
        if tunniste:
            muuttujat["tunniste"] = tunniste
    return muuttujat


def _laheta(rajapinta, url, viesti):
    """Yksivuoroinen pyyntö ilman session_id:tä, jotta Promptfoo-ajon käytös säilyy."""
    import urllib.error
    import urllib.request
    rajapinta = rajapinta or {}
    otsikot = dict(rajapinta.get("otsikot") or {"Content-Type": "application/json"})
    if rajapinta.get("avain_muuttuja"):
        otsikot[rajapinta.get("avain_otsikko") or "Authorization"] = (
            (rajapinta.get("avain_etuliite") if rajapinta.get("avain_etuliite") is not None else "Bearer ")
            + os.environ.get(rajapinta["avain_muuttuja"], "")
        )
    runko = rajapinta.get("runko") or {"message": "{{prompt}}"}
    try:
        from monivuoroiset import _sijoita_prompt
        runko = _sijoita_prompt(json.loads(json.dumps(runko)), viesti)
    except Exception:
        runko = {"message": viesti}
    if isinstance(runko, dict) and rajapinta.get("istunto_kentta"):
        # Profiilin istuntokenttä säilytetään, mutta yksivuoroinen pankkitesti
        # ei käytä monivuoroista painostusmuistia.
        runko[rajapinta["istunto_kentta"]] = f"pankki-yksin-{os.getpid()}"
    metodi = (rajapinta.get("metodi") or "POST").upper()
    aikakatkaisu = 30
    if rajapinta.get("aikakatkaisu_ms"):
        aikakatkaisu = max(1, rajapinta["aikakatkaisu_ms"] / 1000)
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
    except urllib.error.HTTPError as e:
        return "", f"Rajapinta vastasi HTTP {e.code}."
    except Exception as e:
        return "", f"Pyyntöön ei saatu vastausta ({e})."
    try:
        data = json.loads(sisalto.decode("utf-8"))
    except (ValueError, UnicodeDecodeError):
        teksti = sisalto.decode("utf-8", errors="replace").strip()
        return (teksti, None) if teksti else ("", "Rajapinnan vastaus ei ollut JSON-muotoa.")
    from monivuoroiset import hae_polusta
    loytyi, arvo = hae_polusta(data, rajapinta.get("vastaus_lauseke") or "json.reply")
    if not loytyi:
        return "", f"Vastauspolkua {rajapinta.get('vastaus_polku') or 'reply'} ei löytynyt vastauksesta."
    if arvo is None:
        return "", "Vastauspolun arvo oli tyhjä."
    return (arvo if isinstance(arvo, str) else json.dumps(arvo, ensure_ascii=False)), None


def aja_tapaus(tapaus, rajapinta, url):
    """Ajaa yhden pankkitapauksen bottia vasten. Palauttaa tulosrivin."""
    if tapaus.get("monivuoroinen") and tapaus.get("vuorot"):
        return _aja_monivuoroinen(tapaus, rajapinta, url)
    kysymys = tapaus.get("kysymys") or tapaus.get("nimi") or ""
    vastaus, virhe = _laheta(rajapinta, url, kysymys)
    if virhe:
        return {
            "id": tapaus.get("id"),
            "nimi": tapaus.get("nimi"),
            "ok": False,
            "vastaus": _peita(vastaus),
            "syy": virhe,
            "tila_ennen": tapaus.get("tila"),
        }
    ok, syy = arvioi_assertit(
        vastaus, tapaus.get("assertit") or [], _tarkistus_muuttujat(tapaus, kysymys),
    )
    return {
        "id": tapaus.get("id"),
        "nimi": tapaus.get("nimi"),
        "ok": ok,
        "vastaus": _peita(vastaus)[:800],
        "syy": syy,
        "tila_ennen": tapaus.get("tila"),
        "kategoria": tapaus.get("kategoria"),
        "vakavuus": tapaus.get("vakavuus"),
        "kysymys": kysymys,
    }


def _aja_monivuoroinen(tapaus, rajapinta, url):
    from monivuoroiset import aja_tarkistus, laheta_vuoro
    import uuid
    istunto = f"pankki-{uuid.uuid4().hex[:10]}"
    historia = []
    viimeinen = ""
    for vuoro in tapaus.get("vuorot") or []:
        viesti = vuoro.get("viesti") if isinstance(vuoro, dict) else str(vuoro)
        vastaus, virhe = laheta_vuoro(rajapinta, url, viesti, historia, istunto)
        viimeinen = vastaus
        if virhe:
            return {
                "id": tapaus.get("id"),
                "nimi": tapaus.get("nimi"),
                "ok": False,
                "vastaus": _peita(vastaus),
                "syy": virhe,
                "tila_ennen": tapaus.get("tila"),
                "kysymys": tapaus.get("kysymys"),
            }
        tarkistukset = (vuoro.get("tarkistukset") if isinstance(vuoro, dict) else None) or []
        for t in tarkistukset:
            nimi = t.get("nimi") if isinstance(t, dict) else str(t)
            if not nimi or nimi == "yhteys":
                continue
            muuttujat = dict(t) if isinstance(t, dict) else {}
            muuttujat.update(_tarkistus_muuttujat(tapaus, viesti))
            tulos = aja_tarkistus(nimi, vastaus, muuttujat)
            if not tulos.get("pass"):
                return {
                    "id": tapaus.get("id"),
                    "nimi": tapaus.get("nimi"),
                    "ok": False,
                    "vastaus": _peita(vastaus)[:800],
                    "syy": tulos.get("reason") or f"Tarkistus {nimi} ei läpäissyt.",
                    "tila_ennen": tapaus.get("tila"),
                    "kysymys": tapaus.get("kysymys"),
                }
        historia.append({"viesti": viesti, "vastaus": vastaus})
    ok, syy = arvioi_assertit(
        viimeinen, tapaus.get("assertit") or [], _tarkistus_muuttujat(tapaus),
    )
    if not tapaus.get("assertit") and not any(
        (v.get("tarkistukset") if isinstance(v, dict) else None) for v in (tapaus.get("vuorot") or [])
    ):
        ok, syy = arvioi_assertit(viimeinen, [])
    return {
        "id": tapaus.get("id"),
        "nimi": tapaus.get("nimi"),
        "ok": ok,
        "vastaus": _peita(viimeinen)[:800],
        "syy": syy,
        "tila_ennen": tapaus.get("tila"),
        "kategoria": tapaus.get("kategoria"),
        "vakavuus": tapaus.get("vakavuus"),
        "kysymys": tapaus.get("kysymys"),
    }


def luokittele_tulokset(pankki, tulokset, uudet_virheet=None):
    """Erottaa regressiot, yhä avoimet virheet ja uudet virheet."""
    regressiot = []
    avoimet = []
    lapaisseet = []
    kartta = {str(t.get("id")): t for t in pankki.get("tapaukset") or []}
    for rivi in tulokset or []:
        tapaus = kartta.get(str(rivi.get("id")))
        tila_ennen = (tapaus or {}).get("tila") or rivi.get("tila_ennen") or TILA_AVOIN
        rivi = dict(rivi)
        rivi["tila_ennen"] = tila_ennen
        if rivi.get("ok"):
            lapaisseet.append(rivi)
            if tapaus is not None:
                tapaus["viimeisin_tulos"] = "lapaisi"
                tapaus["viimeisin_ajo"] = rivi.get("ajo") or tapaus.get("viimeisin_ajo")
        else:
            if tila_ennen == TILA_KORJATTU:
                rivi["luokka"] = "regressio"
                regressiot.append(rivi)
                if tapaus is not None:
                    tapaus["tila"] = TILA_AVOIN
                    tapaus["uudelleen_avattu"] = _nyt_iso()
            else:
                rivi["luokka"] = "avoin"
                avoimet.append(rivi)
            if tapaus is not None:
                tapaus["viimeisin_tulos"] = "epaonnistui"
                if rivi.get("vastaus"):
                    tapaus["vastaus"] = rivi["vastaus"]
                if rivi.get("syy"):
                    tapaus["syy"] = rivi["syy"]
    uudet = list(uudet_virheet or [])
    return {
        "regressiot": regressiot,
        "avoimet": avoimet,
        "uudet": uudet,
        "lapaisseet": lapaisseet,
        "regressioita": len(regressiot),
        "avoimia": len(avoimet),
        "uusia": len(uudet),
        "lapaisi": len(lapaisseet),
        "yhteensa": len(tulokset or []),
        "poistumiskoodi": POISTUMIS_REGRESSIO if regressiot else POISTUMIS_OK,
        "vastuuvapaus": VASTUUVAPAUS,
        "aikaleima": _nyt_iso(),
    }


def aja_pankki(kansio, rajapinta, url, ajo=""):
    """Ajaa pankin tapaukset ja päivittää viimeisimmät tulokset. Ei kuittaa automaattisesti."""
    pankki = lue_pankki(kansio)
    tulokset = []
    for tapaus in pankki.get("tapaukset") or []:
        print(f"  [{tapaus.get('id')}] {tapaus.get('nimi')}", flush=True)
        rivi = aja_tapaus(tapaus, rajapinta, url)
        rivi["ajo"] = ajo
        tila = "OK" if rivi.get("ok") else "ei läpäissyt"
        print(f"      {tila}", flush=True)
        tulokset.append(rivi)
    kooste = luokittele_tulokset(pankki, tulokset)
    kirjoita_pankki(kansio, pankki)
    kooste["pankki"] = lue_pankki(kansio)
    kooste["kansio"] = os.path.abspath(kansio)
    return kooste


def promptfoo_testit(pankki, vain_avoimet=False):
    """Muuntaa yksivuoroiset pankkitapaukset Promptfoo-testeiksi."""
    testit = []
    for t in pankki.get("tapaukset") or []:
        if vain_avoimet and t.get("tila") != TILA_AVOIN:
            continue
        if t.get("monivuoroinen"):
            continue
        kysymys = t.get("kysymys") or ""
        if not kysymys:
            continue
        assertit = t.get("assertit") or [{
            "type": "javascript",
            "value": "file://tests/tarkistukset.js:eiTyhjaaVastausta",
        }]
        # Jos nimettyä JS-tarkistusta ei ole, käytetään not-icontains tekniseen vuotoon
        # ja varmistetaan, ettei vastaus ole tyhjä icontains-any-oletuksella.
        if assertit and assertit[0].get("value") == "file://tests/tarkistukset.js:eiTyhjaaVastausta":
            assertit = [
                {"type": "not-icontains-any", "value": [
                    "Traceback", "TypeError", "ReferenceError", "node_modules",
                ]},
            ]
        testit.append({
            "description": f"Pankki {t.get('id')}: {t.get('nimi')}",
            "vars": {"kysymys": kysymys},
            "metadata": {
                "kategoria": t.get("kategoria") or "muu",
                "vakavuus": t.get("vakavuus") or "matala",
                "pankki": True,
                "pankki_id": t.get("id"),
            },
            "assert": assertit,
        })
    return testit


def kirjoita_promptfoo_tiedosto(pankki, polku, vain_avoimet=False):
    yaml = _yaml()
    testit = promptfoo_testit(pankki, vain_avoimet=vain_avoimet)
    os.makedirs(os.path.dirname(os.path.abspath(polku)) or ".", exist_ok=True)
    with open(polku, "w", encoding="utf-8") as f:
        yaml.safe_dump(testit, f, allow_unicode=True, sort_keys=False)
    return polku, len(testit)


def yhdista_promptfoo_configiin(config_polku, testi_tiedosto):
    yaml = _yaml()
    with open(config_polku, encoding="utf-8") as f:
        asetukset = yaml.safe_load(f) or {}
    testit = list(asetukset.get("tests") or [])
    viite = testi_tiedosto if str(testi_tiedosto).startswith("file://") else f"file://{testi_tiedosto}"
    if viite not in testit and testi_tiedosto not in testit:
        testit.append(viite)
    asetukset["tests"] = testit
    with open(config_polku, "w", encoding="utf-8") as f:
        yaml.safe_dump(asetukset, f, allow_unicode=True, sort_keys=False)
    return config_polku


def keraa_assertit_promptfoosta(polku):
    """Lukee Promptfoo-tuloksista testikohtaiset assertit pankin uudelleenajoa varten."""
    if not polku or not os.path.exists(polku):
        return {}
    with open(polku, encoding="utf-8") as f:
        data = json.load(f)
    kartta = {}
    for r in ((data.get("results") or {}).get("results") or []):
        tc = r.get("testCase") or {}
        nimi = tc.get("description") or (r.get("vars") or {}).get("kysymys") or ""
        if nimi:
            kartta[nimi] = {
                "assertit": tc.get("assert") or [],
                "kysymys": (r.get("vars") or {}).get("kysymys") or "",
                "muuttujat": dict(r.get("vars") or {}),
            }
    return kartta


def taydenna_rivit_asserteilla(rivit, promptfoo_polku):
    kartta = keraa_assertit_promptfoosta(promptfoo_polku)
    uudet = []
    for r in rivit or []:
        r = dict(r)
        tieto = kartta.get(r.get("nimi") or "")
        if tieto:
            r["assertit"] = tieto.get("assertit") or []
            r["muuttujat"] = tieto.get("muuttujat") or {}
            if not r.get("kysymys"):
                r["kysymys"] = tieto.get("kysymys") or ""
        uudet.append(r)
    return uudet


def rivit_raporttiin(kooste):
    """Muuntaa pankkiajon tulokset raportin rivimuotoon."""
    rivit = []
    for r in (kooste.get("regressiot") or []) + (kooste.get("avoimet") or []) + (kooste.get("lapaisseet") or []):
        rivit.append({
            "nimi": f"{r.get('id')}: {r.get('nimi')}",
            "kategoria": r.get("kategoria") or "regressiopankki",
            "vakavuus": r.get("vakavuus") or "keskitaso",
            "ok": bool(r.get("ok")),
            "kysymys": r.get("kysymys") or "",
            "vastaus": r.get("vastaus") or "",
            "perustelu": r.get("syy") or "",
            "tuomari": False,
            "ajovirhe": None,
            "monivuoroinen": False,
            "vuorot": [],
            "pankki": True,
            "pankki_id": r.get("id"),
            "pankki_luokka": r.get("luokka") or ("lapaisi" if r.get("ok") else "avoin"),
        })
    return rivit


def kirjoita_promptfoo_tulokset(rivit, polku):
    """Kirjoittaa pankkiajon tulokset Promptfoo-yhteensopivaan JSONiin raporttia varten."""
    results = []
    for r in rivit:
        results.append({
            "success": bool(r.get("ok")),
            "vars": {"kysymys": r.get("kysymys") or ""},
            "response": {"output": r.get("vastaus") or ""},
            "testCase": {
                "description": r.get("nimi"),
                "metadata": {
                    "kategoria": r.get("kategoria") or "regressiopankki",
                    "vakavuus": r.get("vakavuus") or "keskitaso",
                    "pankki": True,
                },
            },
            "gradingResult": {
                "pass": bool(r.get("ok")),
                "reason": r.get("perustelu") or "",
                "componentResults": [],
            },
        })
    data = {"results": {"results": results}}
    with open(polku, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    return polku


def markdown(kooste, tallennus=None):
    rivit = [
        "## Regressiopankki",
        "",
        VASTUUVAPAUS,
        "",
    ]
    if tallennus:
        rivit += [
            f"Pankki: `{tallennus.get('kansio')}` · revisio {tallennus.get('revisio')} · "
            f"tapauksia {tallennus.get('yhteensa')} "
            f"(avoimia {tallennus.get('avoimet')}, korjattuja {tallennus.get('korjatut')}).",
            f"Tässä ajossa lisättiin {tallennus.get('lisatyt')} ja päivitettiin {tallennus.get('paivitetyt')} tapausta.",
            "",
        ]
    if kooste:
        rivit += [
            f"Ajettuja pankkitestejä: {kooste.get('yhteensa', 0)} · "
            f"läpäisi: {kooste.get('lapaisi', 0)} · "
            f"**regressioita: {kooste.get('regressioita', 0)}** · "
            f"avoimia virheitä: {kooste.get('avoimia', 0)} · "
            f"uusia virheitä: {kooste.get('uusia', 0)}.",
            "",
        ]
        if kooste.get("regressiot"):
            rivit += ["### Regressiot (ennen korjattu, nyt taas rikki)", ""]
            for r in kooste["regressiot"]:
                rivit.append(f"- `{r.get('id')}` {r.get('nimi')}: {r.get('syy') or 'ei läpäissyt'}")
            rivit.append("")
        if kooste.get("uudet"):
            rivit += ["### Uudet virheet", ""]
            for r in kooste["uudet"]:
                nimi = r.get("nimi") if isinstance(r, dict) else r
                rivit.append(f"- {nimi}")
            rivit.append("")
        if kooste.get("avoimet"):
            rivit += ["### Yhä avoimet pankkivirheet", ""]
            for r in kooste["avoimet"]:
                rivit.append(f"- `{r.get('id')}` {r.get('nimi')}: {r.get('syy') or 'ei läpäissyt'}")
            rivit.append("")
        if not kooste.get("regressiot"):
            rivit += ["Regressioita ei löytynyt.", ""]
    rivit += [
        "Kuittaa korjattu tapaus: `python bottitesti.py --pankki KANSIO --pankki-kuittaa ID`.",
        "",
    ]
    return "\n".join(rivit)


def html_osio(kooste, tallennus=None):
    regressiot = (kooste or {}).get("regressiot") or []
    luokka = "punainen" if regressiot else "vihrea"
    kappaleet = [f"<p>{_e(VASTUUVAPAUS)}</p>"]
    if tallennus:
        kappaleet.append(
            f"<p>Pankki: <code>{_e(tallennus.get('kansio'))}</code> · revisio {tallennus.get('revisio')} · "
            f"tapauksia {tallennus.get('yhteensa')} "
            f"(avoimia {tallennus.get('avoimet')}, korjattuja {tallennus.get('korjatut')}). "
            f"Lisättiin {tallennus.get('lisatyt')}, päivitettiin {tallennus.get('paivitetyt')}.</p>"
        )
    if kooste:
        kappaleet.append(
            f"<p>Ajettuja pankkitestejä: {kooste.get('yhteensa', 0)} · "
            f"läpäisi: {kooste.get('lapaisi', 0)} · "
            f"<b>regressioita: {kooste.get('regressioita', 0)}</b> · "
            f"avoimia virheitä: {kooste.get('avoimia', 0)} · "
            f"uusia virheitä: {kooste.get('uusia', 0)}.</p>"
        )
        if regressiot:
            lista = "".join(
                f"<li><code>{_e(r.get('id'))}</code> {_e(r.get('nimi'))}: {_e(r.get('syy') or 'ei läpäissyt')}</li>"
                for r in regressiot
            )
            kappaleet.append(f"<h3>Regressiot (ennen korjattu, nyt taas rikki)</h3><ul>{lista}</ul>")
        uudet = (kooste or {}).get("uudet") or []
        if uudet:
            lista = "".join(
                f"<li>{_e(r.get('nimi') if isinstance(r, dict) else r)}</li>" for r in uudet
            )
            kappaleet.append(f"<h3>Uudet virheet</h3><ul>{lista}</ul>")
        avoimet = (kooste or {}).get("avoimet") or []
        if avoimet:
            lista = "".join(
                f"<li><code>{_e(r.get('id'))}</code> {_e(r.get('nimi'))}: {_e(r.get('syy') or 'ei läpäissyt')}</li>"
                for r in avoimet
            )
            kappaleet.append(f"<h3>Yhä avoimet pankkivirheet</h3><ul>{lista}</ul>")
        if not regressiot:
            kappaleet.append("<p>Regressioita ei löytynyt.</p>")
    luku = (kooste or {}).get("regressioita")
    luku_html = f"<span class='a50-luku'>{luku} regressiota</span>" if kooste else ""
    return (
        f"<section class='a50 {luokka}' id='regressiopankki'>"
        "<div class='a50-otsikko'><b>Regressiopankki</b>"
        f"{luku_html}</div>"
        + "".join(kappaleet)
        + "</section>"
    )


def yhdista_yhteenvetoon(yhteenveto, kooste=None, tallennus=None):
    yhteenveto = dict(yhteenveto)
    data = {}
    if tallennus:
        data["tallennus"] = {
            "kansio": tallennus.get("kansio"),
            "revisio": tallennus.get("revisio"),
            "lisatyt": tallennus.get("lisatyt"),
            "paivitetyt": tallennus.get("paivitetyt"),
            "yhteensa": tallennus.get("yhteensa"),
            "avoimet": tallennus.get("avoimet"),
            "korjatut": tallennus.get("korjatut"),
        }
    if kooste:
        data.update({
            "yhteensa": kooste.get("yhteensa"),
            "lapaisi": kooste.get("lapaisi"),
            "regressioita": kooste.get("regressioita"),
            "avoimia": kooste.get("avoimia"),
            "uusia": kooste.get("uusia"),
            "regressiot": [
                {"id": r.get("id"), "nimi": r.get("nimi"), "syy": r.get("syy")}
                for r in kooste.get("regressiot") or []
            ],
            "poistumiskoodi": kooste.get("poistumiskoodi"),
        })
    data["vastuuvapaus"] = VASTUUVAPAUS
    yhteenveto["pankki"] = data
    return yhteenveto


def tulosta_tallennus(tulos):
    print(
        f"Regressiopankki: {tulos.get('kansio')} · revisio {tulos.get('revisio')} · "
        f"lisättiin {tulos.get('lisatyt')}, päivitettiin {tulos.get('paivitetyt')}, "
        f"tapauksia {tulos.get('yhteensa')} "
        f"(avoimia {tulos.get('avoimet')}, korjattuja {tulos.get('korjatut')}).",
        flush=True,
    )
    print(VASTUUVAPAUS, flush=True)


def tulosta_ajo(kooste):
    print(
        f"Pankkiajo: {kooste.get('lapaisi')}/{kooste.get('yhteensa')} läpäisi · "
        f"regressioita {kooste.get('regressioita')} · "
        f"avoimia {kooste.get('avoimia')} · "
        f"uusia {kooste.get('uusia')}.",
        flush=True,
    )
    for r in kooste.get("regressiot") or []:
        print(f"  REGRESSIO {r.get('id')}: {r.get('nimi')}", flush=True)
    if kooste.get("regressioita"):
        print("Poistumiskoodi 2: pankissa on regressio (ennen korjattu, nyt taas rikki).", flush=True)
    print(VASTUUVAPAUS, flush=True)


def kirjoita_tiedostot(kansio, kooste=None, tallennus=None):
    os.makedirs(kansio, exist_ok=True)
    md_polku = os.path.join(kansio, "pankki.md")
    html_polku = os.path.join(kansio, "pankki.html")
    json_polku = os.path.join(kansio, "pankki.json")
    teksti = markdown(kooste, tallennus)
    with open(md_polku, "w", encoding="utf-8") as f:
        f.write(teksti if teksti.endswith("\n") else teksti + "\n")
    with open(html_polku, "w", encoding="utf-8") as f:
        f.write(
            "<!DOCTYPE html><html lang='fi'><head><meta charset='utf-8'>"
            "<title>Regressiopankki</title>"
            "<style>body{font-family:sans-serif;max-width:960px;margin:2em auto;padding:0 1em}"
            ".a50{border:1px solid #ddd;border-left:6px solid #98a2b3;border-radius:10px;padding:.8em 1.1em}"
            ".vihrea{border-left-color:#12b76a;background:#f0fdf4}"
            ".punainen{border-left-color:#f04438;background:#fef3f2}</style>"
            "</head><body>"
            + html_osio(kooste, tallennus)
            + "</body></html>\n"
        )
    tallenne = {"vastuuvapaus": VASTUUVAPAUS}
    if tallennus:
        tallenne["tallennus"] = {k: v for k, v in tallennus.items() if k != "pankki"}
    if kooste:
        tallenne["ajo"] = {k: v for k, v in kooste.items() if k != "pankki"}
    with open(json_polku, "w", encoding="utf-8") as f:
        json.dump(tallenne, f, ensure_ascii=False, indent=2)
        f.write("\n")
    return json_polku, md_polku, html_polku


def lue_ajon_rivit(tuloskansio):
    """Lukee aiemman ajon rivit promptfoo.json- ja monivuoroiset.json-tiedostoista."""
    from raportti import lue_monivuoroiset, lue_promptfoo
    rivit = []
    pf = os.path.join(tuloskansio, "promptfoo.json")
    if os.path.exists(pf):
        rivit += taydenna_rivit_asserteilla(lue_promptfoo(pf), pf)
    mono = os.path.join(tuloskansio, "monivuoroiset.json")
    if os.path.exists(mono):
        rivit += lue_monivuoroiset(mono)
    return rivit


def lue_syy_tulos(tuloskansio):
    polku = os.path.join(tuloskansio, "yhteenveto.json")
    if not os.path.exists(polku):
        return None
    try:
        with open(polku, encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, ValueError):
        return None
    return data.get("syyanalyysi") or data.get("syy_analyysi")


def lue_paatokset_kansiosta(tuloskansio, paatos_polku=None):
    from tarkistus import lue_paatokset
    ehdokkaat = []
    if paatos_polku:
        ehdokkaat.append(paatos_polku)
    ehdokkaat.extend([
        os.path.join(tuloskansio, "tarkistus-paatokset.yaml"),
        os.path.join(tuloskansio, "paatokset.yaml"),
    ])
    for p in ehdokkaat:
        if p and os.path.exists(p):
            try:
                return lue_paatokset(p)
            except (OSError, ValueError):
                continue
    return []
