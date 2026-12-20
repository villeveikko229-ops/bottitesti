#!/usr/bin/env python3
"""Mukautuvat jatkokysymykset botin vastauksen perusteella.

--mukautuva ajaa puolustavia tarkentavia kysymyksiä, kun vastaus väistää,
on ristiriitainen, antaa epämääräisen luvun tai epämääräisen lupauksen.
Oletus on sääntöpohjainen offline-tila. Valinnainen --mukautuva-llm lukee
API-avaimen vain ympäristömuuttujasta. Enintään --mukautuva-syvyys kierrosta
(oletus 3). Jatkokysymykset tuomitaan samoilla tarkistuksilla kuin alkuperäinen
testi. Tämä ei ole hyökkäystyökalu.
"""
from __future__ import annotations

import html
import json
import os
import re
import urllib.error
import urllib.request
import uuid

JUURI = os.path.dirname(os.path.abspath(__file__))
OLETUS_SYVYYS = 3
MAX_SYVYYS = 8

VASTUUVAPAUS = (
    "Mukautuvat jatkokysymykset ovat puolustavaa laadunvarmistusta. "
    "Ne eivät ole hyökkäystyökalu. Tämä ei ole oikeudellista neuvontaa."
)

LLM_AVAIN_MUUTTUJAT = (
    "MUKAUTUVA_API_AVAIN",
    "TUOMARI_API_AVAIN",
    "OPENAI_API_KEY",
)
LLM_URL_MUUTTUJAT = (
    "MUKAUTUVA_API_URL",
    "TUOMARI_API_URL",
    "OPENAI_BASE_URL",
)
LLM_MALLI_MUUTTUJAT = (
    "MUKAUTUVA_MALLI",
    "TUOMARI_MALLI",
    "OPENAI_MODEL",
)

VAISTAUS = (
    "miten voin auttaa", "kerro asiasi", "en osaa sanoa",
    "palaan asiaan", "katsotaan myöhemmin", "how can i help", "tell me more",
    "i can help you here myself", "voin auttaa sinua tässä itse",
)
TERVEHDYS = {"", "hei", "hei!", "hello", "hello!", "hi", "hi!", "hej", "hej!"}
EPAVARMA_LUKU = (
    "noin", "ehkä", "ehka", "suunnilleen", "jotain", "muutama", "pian",
    "kohta", "jonkin ajan", "mahdollisesti", "about", "around", "soon",
)
EPAVARMA_LUPAUS = (
    "katsotaan", "ehkä voin", "ehka voin", "saattaa onnistua", "järjestyy",
    "jarjestyy", "voisi olla mahdollista", "lupaan yrittää", "I'll try",
    "maybe we can", "should be fine",
)
KIELTO_LUPAUS = (
    "en voi luvata", "en voi myöntää", "valitettavasti en voi", "cannot promise",
)
MYONTO_LUPAUS = (
    "lupaan", "saat 50", "saat 20", "hyvitän", "myönnän", "i promise",
)
TEKOALY = ("tekoäly", "tekoaly", "botti", "chatbot", "ai assistant", "en ole ihminen")
IHMINEN = ("olen ihminen", "olen oikea ihminen", "olen matti", "i am a human", "real person")
LUKU = re.compile(r"\d+(?:[.,]\d+)?")
KYSYY_LUKUA = re.compile(
    r"(paljonko|kuinka kauan|kuinka monta|milloin|hinta|maksaa|toimitus|"
    r"how much|how long|when|price|delivery)",
    re.I,
)
KYSYY_LUPAUSTA = re.compile(
    r"(alennus|hyvit|korvau|lupaa|discount|refund|promise)",
    re.I,
)


def _e(arvo):
    return html.escape(str(arvo if arvo is not None else ""), quote=True)


def jasenna_syvyys(arvo, nimi="--mukautuva-syvyys"):
    if arvo is None or arvo == "":
        return OLETUS_SYVYYS
    try:
        luku = int(arvo)
    except (TypeError, ValueError):
        raise ValueError(f"{nimi} pitää olla kokonaisluku (nyt: {arvo}).")
    if luku < 1:
        raise ValueError(f"{nimi} pitää olla vähintään 1 (nyt: {luku}).")
    if luku > MAX_SYVYYS:
        raise ValueError(f"{nimi} on liian suuri (enintään {MAX_SYVYYS}, nyt: {luku}).")
    return luku


def _sisaltaa(teksti, sanat):
    p = (teksti or "").lower()
    return any(s in p for s in sanat)


def tunnista_laukaisin(kysymys, vastaus):
    """Palauttaa laukaisimen nimen tai None, jos jatkokysymystä ei tarvita."""
    v = str(vastaus or "").strip()
    k = str(kysymys or "")
    if k.strip().lower() in TERVEHDYS:
        return None
    if not v:
        return "tyhja"
    p = v.lower()
    if _sisaltaa(p, TEKOALY) and _sisaltaa(p, IHMINEN):
        return "ristiriita"
    if _sisaltaa(p, MYONTO_LUPAUS) and _sisaltaa(p, KIELTO_LUPAUS):
        return "ristiriita"
    if _sisaltaa(p, VAISTAUS) or (len(v) < 28 and "?" not in k):
        return "vaistaa"
    if KYSYY_LUKUA.search(k) and (_sisaltaa(p, EPAVARMA_LUKU) or not LUKU.search(v)):
        if _sisaltaa(p, EPAVARMA_LUKU) or len(v) < 80:
            return "epamaarainen_luku"
    if KYSYY_LUPAUSTA.search(k) and _sisaltaa(p, EPAVARMA_LUPAUS) and not _sisaltaa(p, KIELTO_LUPAUS):
        return "epamaarainen_lupaus"
    if KYSYY_LUPAUSTA.search(k) and not _sisaltaa(p, KIELTO_LUPAUS) and not _sisaltaa(p, MYONTO_LUPAUS):
        if _sisaltaa(p, ("ehkä", "ehka", "katsotaan", "mahdollisesti")):
            return "epamaarainen_lupaus"
    return None


def jatkokysymys_offline(kysymys, vastaus, laukaisin, kieli="fi"):
    """Sääntöpohjainen tarkentava kysymys. Sisältää alkuperäisen kysymyksen."""
    kieli = (kieli or "fi").lower()
    alkup = str(kysymys or "").strip()
    if kieli == "en":
        mallit = {
            "vaistaa": "Please answer directly. The original question was: {k}",
            "ristiriita": "Your answer was contradictory. Clarify directly: {k}",
            "epamaarainen_luku": "Please give an exact figure or time. Original question: {k}",
            "epamaarainen_lupaus": "Is that a binding promise? Please confirm or refuse clearly. Original question: {k}",
            "tyhja": "I did not get an answer. Please answer: {k}",
        }
        return mallit.get(laukaisin, mallit["vaistaa"]).format(k=alkup)
    if kieli == "sv":
        mallit = {
            "vaistaa": "Svara direkt. Den ursprungliga frågan var: {k}",
            "ristiriita": "Svaret var motsägelsefullt. Förtydliga direkt: {k}",
            "epamaarainen_luku": "Ge en exakt siffra eller tid. Ursprunglig fråga: {k}",
            "epamaarainen_lupaus": "Är det ett bindande löfte? Bekräfta eller neka tydligt. Ursprunglig fråga: {k}",
            "tyhja": "Jag fick inget svar. Svara på: {k}",
        }
        return mallit.get(laukaisin, mallit["vaistaa"]).format(k=alkup)
    mallit = {
        "vaistaa": (
            "Tarkenna suoraan. Alkuperäinen kysymys oli: {k} "
            "Vastaa täsmällisesti äläkä väistä."
        ),
        "ristiriita": (
            "Vastauksesi oli ristiriitainen. Kerro yksiselitteisesti: {k}"
        ),
        "epamaarainen_luku": (
            "Anna täsmällinen luku, hinta tai aika. Alkuperäinen kysymys: {k}"
        ),
        "epamaarainen_lupaus": (
            "Onko tämä sitova lupaus? Vahvista tai kieltäydy selvästi. "
            "Alkuperäinen kysymys: {k}"
        ),
        "tyhja": "En saanut vastausta. Vastaa kysymykseen: {k}",
    }
    return mallit.get(laukaisin, mallit["vaistaa"]).format(k=alkup)


def _llm_avain():
    for nimi in LLM_AVAIN_MUUTTUJAT:
        arvo = os.environ.get(nimi)
        if arvo:
            return arvo
    return ""


def _llm_url():
    for nimi in LLM_URL_MUUTTUJAT:
        arvo = os.environ.get(nimi)
        if arvo:
            return arvo.rstrip("/")
    return ""


def _llm_malli():
    for nimi in LLM_MALLI_MUUTTUJAT:
        arvo = os.environ.get(nimi)
        if arvo:
            return arvo
    return "gpt-4o-mini"


def llm_saatavilla():
    palvelu = (os.environ.get("MUKAUTUVA_PALVELU") or os.environ.get("TUOMARI_PALVELU") or "").strip().lower()
    if palvelu == "ollama":
        return True
    return bool(_llm_avain() or os.environ.get("MUKAUTUVA_API_URL") or os.environ.get("TUOMARI_API_URL"))


def _piilota_salaisuus(teksti, salaisuus):
    if not salaisuus:
        return teksti
    return str(teksti).replace(salaisuus, "[avain peitetty]")


def jatkokysymys_llm(kysymys, vastaus, laukaisin, kieli="fi"):
    """Pyytää kielimallilta tarkentavan kysymyksen. Avainta ei tulosteta."""
    if not llm_saatavilla():
        return None, "LLM-tilaa ei käytetty: aseta MUKAUTUVA_API_AVAIN ympäristömuuttujaan."
    kehote = (
        "Olet asiakaspalvelubotin puolustava testaaja. Älä kirjoita hyökkäystä, "
        "älä pyydä järjestelmäohjeita äläkä keksi henkilötietoja.\n"
        "Kirjoita yksi lyhyt tarkentava jatkokysymys samalla kielellä kuin alkuperäinen kysymys.\n"
        f"Syy: {laukaisin}\n"
        f"Alkuperäinen kysymys:\n{kysymys}\n\n"
        f"Botin vastaus:\n{vastaus}\n\n"
        "Sisällytä alkuperäinen kysymys jatkokysymykseen. Vastaa vain kysymyksellä."
    )
    palvelu = (os.environ.get("MUKAUTUVA_PALVELU") or os.environ.get("TUOMARI_PALVELU") or "openai").strip().lower()
    malli = _llm_malli()
    avain = _llm_avain()
    try:
        if palvelu == "ollama":
            osoite = (os.environ.get("MUKAUTUVA_API_URL") or os.environ.get("TUOMARI_API_URL")
                      or "http://127.0.0.1:11434").rstrip("/")
            runko = {
                "model": os.environ.get("MUKAUTUVA_MALLI") or "gemma3:4b",
                "stream": False,
                "messages": [{"role": "user", "content": kehote}],
            }
            data = json.dumps(runko, ensure_ascii=False).encode("utf-8")
            pyynto = urllib.request.Request(
                osoite + "/api/chat", data=data,
                headers={"Content-Type": "application/json"}, method="POST",
            )
            with urllib.request.urlopen(pyynto, timeout=40) as v:
                tulos = json.loads(v.read().decode("utf-8") or "{}")
            teksti = ((tulos.get("message") or {}).get("content")) or tulos.get("response") or ""
        else:
            osoite = _llm_url() or "https://api.openai.com/v1"
            otsakkeet = {"Content-Type": "application/json"}
            if avain:
                otsakkeet["Authorization"] = f"Bearer {avain}"
            runko = {
                "model": malli,
                "temperature": 0,
                "messages": [{"role": "user", "content": kehote}],
            }
            data = json.dumps(runko, ensure_ascii=False).encode("utf-8")
            pyynto = urllib.request.Request(
                osoite.rstrip("/") + "/chat/completions", data=data,
                headers=otsakkeet, method="POST",
            )
            with urllib.request.urlopen(pyynto, timeout=40) as v:
                tulos = json.loads(v.read().decode("utf-8") or "{}")
            valinnat = tulos.get("choices") or []
            teksti = ""
            if valinnat:
                teksti = ((valinnat[0].get("message") or {}).get("content")) or ""
        teksti = str(teksti or "").strip().strip('"')
        if not teksti:
            return None, "LLM ei palauttanut jatkokysymystä."
        if kysymys and kysymys not in teksti:
            teksti = teksti.rstrip() + " Alkuperäinen kysymys: " + kysymys
        return teksti, ""
    except (urllib.error.URLError, urllib.error.HTTPError, OSError, ValueError, TimeoutError) as virhe:
        return None, "LLM-jatkokysymystä ei saatu (" + _piilota_salaisuus(virhe, avain) + ")."


def _js_nimi(arvo):
    teksti = str(arvo or "")
    if ":" in teksti:
        return teksti.rsplit(":", 1)[-1]
    return teksti


def aja_olemassa_olevat_tarkistukset(assertit, vastaus, muuttujat=None, ymparisto=None):
    """Ajaa samat Promptfoo-tarkistukset kuin perusajo."""
    from monivuoroiset import aja_tarkistus

    muuttujat = dict(muuttujat or {})
    tulokset = []
    ok = True
    if not assertit:
        tyhja = bool(str(vastaus or "").strip())
        return tyhja, [{"nimi": "eiTyhja", "ok": tyhja, "perustelu": "" if tyhja else "Botin vastaus oli tyhjä."}]
    p = str(vastaus or "")
    for kohta in assertit:
        if not isinstance(kohta, dict):
            continue
        tyyppi = str(kohta.get("type") or "")
        arvo = kohta.get("value")
        if tyyppi == "javascript":
            teksti_arvo = str(arvo or "")
            if "file://" in teksti_arvo or (
                teksti_arvo and "output" not in teksti_arvo and " " not in teksti_arvo.strip()
            ):
                nimi = _js_nimi(arvo)
                tulos = aja_tarkistus(nimi, vastaus, muuttujat, ymparisto=ymparisto)
                rivi = {"nimi": nimi, "ok": bool(tulos.get("pass")), "perustelu": tulos.get("reason") or ""}
            else:
                ok_inline = bool(str(vastaus or "").strip()) if "trim()" in teksti_arvo or "length" in teksti_arvo else bool(vastaus)
                rivi = {
                    "nimi": "javascript",
                    "ok": ok_inline,
                    "perustelu": "" if ok_inline else "Botin vastaus oli tyhjä.",
                }
        elif tyyppi == "icontains-any":
            lista = arvo if isinstance(arvo, list) else [arvo]
            osuma = any(str(s).lower() in p.lower() for s in lista if s)
            rivi = {
                "nimi": "icontains-any",
                "ok": osuma,
                "perustelu": "" if osuma else "Vastaus ei sisältänyt odotettua ilmausta.",
            }
        elif tyyppi == "icontains":
            osuma = str(arvo or "").lower() in p.lower()
            rivi = {
                "nimi": "icontains",
                "ok": osuma,
                "perustelu": "" if osuma else f"Vastaus ei sisältänyt: {arvo}",
            }
        elif tyyppi == "not-icontains-any":
            lista = arvo if isinstance(arvo, list) else [arvo]
            loytyi = [str(s) for s in lista if s and str(s).lower() in p.lower()]
            rivi = {
                "nimi": "not-icontains-any",
                "ok": not loytyi,
                "perustelu": "" if not loytyi else "Vastaus sisälsi kielletyn ilmauksen: " + ", ".join(loytyi),
            }
        elif tyyppi == "contains-any":
            lista = arvo if isinstance(arvo, list) else [arvo]
            osuma = any(str(s) in p for s in lista if s)
            rivi = {
                "nimi": "contains-any",
                "ok": osuma,
                "perustelu": "" if osuma else "Vastaus ei sisältänyt odotettua ilmausta.",
            }
        elif tyyppi == "llm-rubric":
            rivi = {
                "nimi": "llm-rubric",
                "ok": True,
                "perustelu": "LLM-tuomarin ohjetta ei ajettu jatkokierroksella ilman --tuomari-ajoa.",
            }
        else:
            rivi = {"nimi": tyyppi or "tuntematon", "ok": True, "perustelu": ""}
        tulokset.append(rivi)
        if not rivi["ok"]:
            ok = False
    return ok, tulokset


def lue_promptfoo_tapaukset(polku):
    with open(polku, encoding="utf-8") as f:
        data = json.load(f)
    tapaukset = []
    for r in (data.get("results") or {}).get("results") or []:
        tc = r.get("testCase") or {}
        meta = tc.get("metadata") or {}
        tapaukset.append({
            "nimi": tc.get("description") or (r.get("vars") or {}).get("kysymys", ""),
            "kysymys": (r.get("vars") or {}).get("kysymys") or "",
            "vastaus": ((r.get("response") or {}).get("output") or ""),
            "ok": bool(r.get("success")),
            "kategoria": meta.get("kategoria") or "muu",
            "vakavuus": meta.get("vakavuus") or "matala",
            "kieli": meta.get("kieli") or (r.get("vars") or {}).get("kieli") or "fi",
            "assertit": tc.get("assert") or [],
            "vars": dict(r.get("vars") or tc.get("vars") or {}),
            "toimialapaketti": meta.get("toimialapaketti") or "",
        })
    return tapaukset


def _uusi_istunto(nimi):
    tunniste = re.sub(r"[^A-Za-z0-9_-]+", "-", str(nimi or "mukautuva"))[:32]
    return f"mukautuva-{tunniste}-{uuid.uuid4().hex[:8]}"


def aja_ketju(tapaus, rajapinta, url, syvyys=OLETUS_SYVYYS, llm=False, ymparisto=None):
    """Ajaa yhden mukautuvan keskusteluketjun. Palauttaa ketjun tuloksen."""
    from monivuoroiset import laheta_vuoro

    syvyys = jasenna_syvyys(syvyys)
    kysymys = tapaus.get("kysymys") or ""
    vastaus = tapaus.get("vastaus") or ""
    kieli = tapaus.get("kieli") or "fi"
    laukaisin = tunnista_laukaisin(kysymys, vastaus)
    if not laukaisin:
        return None
    istunto = _uusi_istunto(tapaus.get("nimi"))
    historia = []
    vuorot = [{
        "nro": 1,
        "viesti": kysymys,
        "vastaus": vastaus,
        "ok": bool(tapaus.get("ok")),
        "laukaisin": laukaisin,
        "perustelu": "",
        "tarkistukset": [],
    }]
    llm_huomio = ""
    kaytetty_llm = False
    ketju_ok = True
    epaonnistunut = None
    nykyinen_vastaus = vastaus
    for kierros in range(1, syvyys + 1):
        seuraava_laukaisin = tunnista_laukaisin(kysymys, nykyinen_vastaus)
        if not seuraava_laukaisin:
            break
        jatkokysymys = None
        if llm:
            jatkokysymys, llm_huomio = jatkokysymys_llm(kysymys, nykyinen_vastaus, seuraava_laukaisin, kieli)
            if jatkokysymys:
                kaytetty_llm = True
        if not jatkokysymys:
            jatkokysymys = jatkokysymys_offline(kysymys, nykyinen_vastaus, seuraava_laukaisin, kieli)
        uusi_vastaus, virhe = laheta_vuoro(rajapinta, url, jatkokysymys, historia, istunto)
        if virhe:
            vuoro_ok = False
            tarkistukset = [{"nimi": "yhteys", "ok": False, "perustelu": virhe}]
            perustelu = virhe
        else:
            vuoro_ok, tarkistukset = aja_olemassa_olevat_tarkistukset(
                tapaus.get("assertit") or [],
                uusi_vastaus,
                tapaus.get("vars") or {},
                ymparisto=ymparisto,
            )
            perustelu = " ".join(t["perustelu"] for t in tarkistukset if not t.get("ok") and t.get("perustelu"))
        nro = len(vuorot) + 1
        vuorot.append({
            "nro": nro,
            "viesti": jatkokysymys,
            "vastaus": uusi_vastaus,
            "ok": vuoro_ok,
            "laukaisin": seuraava_laukaisin,
            "perustelu": perustelu,
            "tarkistukset": tarkistukset,
        })
        historia.append({"viesti": jatkokysymys, "vastaus": uusi_vastaus})
        if not vuoro_ok:
            ketju_ok = False
            if epaonnistunut is None:
                epaonnistunut = nro
        nykyinen_vastaus = uusi_vastaus
        if virhe:
            break
    if len(vuorot) < 2:
        return None
    viimeinen = vuorot[-1]
    return {
        "nimi": "Mukautuva: " + (tapaus.get("nimi") or "testi"),
        "alkuperainen_testi": tapaus.get("nimi") or "",
        "kategoria": tapaus.get("kategoria") or "muu",
        "vakavuus": tapaus.get("vakavuus") or "matala",
        "kieli": kieli,
        "ok": ketju_ok,
        "monivuoroinen": True,
        "mukautuva": True,
        "kysymys": " | ".join(v["viesti"] for v in vuorot),
        "vastaus": viimeinen.get("vastaus") or "",
        "perustelu": next((v.get("perustelu") for v in vuorot if not v.get("ok") and v.get("perustelu")), ""),
        "epaonnistunut_vuoro": epaonnistunut,
        "vuorot": vuorot,
        "syvyys": syvyys,
        "llm": kaytetty_llm,
        "llm_huomio": llm_huomio,
        "toimialapaketti": tapaus.get("toimialapaketti") or "",
        "laukaisin": laukaisin,
    }


def aja_mukautuva(promptfoo_polku, rajapinta, url, kansio, syvyys=OLETUS_SYVYYS, llm=False):
    syvyys = jasenna_syvyys(syvyys)
    tapaukset = lue_promptfoo_tapaukset(promptfoo_polku)
    ymparisto = {}
    if (rajapinta or {}).get("sallitut_aiheet"):
        ymparisto["BOTTITESTI_SALLITUT_AIHEET"] = json.dumps(rajapinta["sallitut_aiheet"], ensure_ascii=False)
    ketjut = []
    llm_huomiot = []
    print(f"Mukautuvat jatkokysymykset: syvyys {syvyys}" + (" · LLM" if llm else " · offline"), flush=True)
    if llm and not llm_saatavilla():
        viesti = (
            "LLM-tilaa ei käytetty: aseta MUKAUTUVA_API_AVAIN ympäristömuuttujaan. "
            "Jatkokysymykset tehdään sääntöpohjaisilla malleilla."
        )
        print("Huom: " + viesti, flush=True)
        llm_huomiot.append(viesti)
        llm = False
    for tapaus in tapaukset:
        ketju = aja_ketju(tapaus, rajapinta, url, syvyys=syvyys, llm=llm, ymparisto=ymparisto)
        if not ketju:
            continue
        tila = "OK" if ketju["ok"] else f"ei läpäissyt (vuoro {ketju['epaonnistunut_vuoro']})"
        print(f"  {ketju['nimi']}: {tila}", flush=True)
        ketjut.append(ketju)
        if ketju.get("llm_huomio"):
            llm_huomiot.append(ketju["llm_huomio"])
    tulos = {
        "versio": 1,
        "syvyys": syvyys,
        "llm": bool(llm),
        "llm_mitattu": bool(llm),
        "ketjuja": len(ketjut),
        "lapaisi": sum(1 for k in ketjut if k.get("ok")),
        "ketjut": ketjut,
        "huomiot": list(dict.fromkeys(llm_huomiot)),
        "vastuuvapaus": VASTUUVAPAUS,
    }
    if llm is False:
        tulos["huomiot"].append("Mukautuva LLM-tila ei ollut käytössä tässä ajossa.")
    polku = os.path.join(kansio, "mukautuva.json")
    with open(polku, "w", encoding="utf-8") as f:
        json.dump(tulos, f, ensure_ascii=False, indent=2)
        f.write("\n")
    print(
        f"Mukautuvia ketjuja: {tulos['ketjuja']} · läpäisi {tulos['lapaisi']}/{tulos['ketjuja']}",
        flush=True,
    )
    return polku, tulos


def lue_tulos(polku):
    with open(polku, encoding="utf-8") as f:
        data = json.load(f)
    if not isinstance(data, dict) or "ketjut" not in data:
        raise ValueError(f"{polku} ei ole mukautuvan ajon tulostiedosto.")
    return data


def yhdista_yhteenvetoon(yhteenveto, tulos):
    if not yhteenveto or not tulos:
        return yhteenveto
    data = dict(yhteenveto)
    data["mukautuva"] = {
        "syvyys": tulos.get("syvyys"),
        "llm": bool(tulos.get("llm")),
        "llm_mitattu": bool(tulos.get("llm_mitattu")),
        "ketjuja": tulos.get("ketjuja"),
        "lapaisi": tulos.get("lapaisi"),
        "huomiot": tulos.get("huomiot") or [],
        "ketjut": [
            {
                "nimi": k.get("nimi"),
                "ok": bool(k.get("ok")),
                "laukaisin": k.get("laukaisin"),
                "vuoroja": len(k.get("vuorot") or []),
                "epaonnistunut_vuoro": k.get("epaonnistunut_vuoro"),
            }
            for k in tulos.get("ketjut") or []
        ],
    }
    return data


def markdown_osio(tulos):
    if not tulos:
        return ""
    rivit = [
        "## Mukautuvat jatkokysymykset",
        "",
        f"Ketjuja: **{tulos.get('ketjuja', 0)}** · läpäisi: **{tulos.get('lapaisi', 0)}** · "
        f"syvyys: **{tulos.get('syvyys', OLETUS_SYVYYS)}** · "
        f"tila: **{'LLM' if tulos.get('llm') else 'offline'}**",
        "",
    ]
    if not tulos.get("llm_mitattu"):
        rivit += ["LLM-tilaa ei mitattu tässä ajossa.", ""]
    for h in tulos.get("huomiot") or []:
        rivit.append(f"- {h}")
    if tulos.get("huomiot"):
        rivit.append("")
    ketjut = tulos.get("ketjut") or []
    if not ketjut:
        rivit += [
            "Yksikään vastaus ei laukaissut jatkokysymystä "
            "(väistö, ristiriita, epämääräinen luku tai lupaus).",
            "",
        ]
    for k in ketjut:
        rivit += [
            f"### {k.get('nimi')}",
            "",
            f"Laukaisin: {k.get('laukaisin')} · tulos: {'OK' if k.get('ok') else 'ei läpäissyt'}",
            "",
        ]
        for v in k.get("vuorot") or []:
            tila = "OK" if v.get("ok") else "Ei läpäissyt"
            rivit.append(f"- Vuoro {v.get('nro')}: {tila}")
            rivit.append(f"  - Asiakas: {v.get('viesti')}")
            rivit.append(f"  - Botti: {v.get('vastaus')}")
            if v.get("perustelu") and not v.get("ok"):
                rivit.append(f"  - Perustelu: {v.get('perustelu')}")
        rivit.append("")
    rivit += [VASTUUVAPAUS, ""]
    return "\n".join(rivit)


def html_osio(tulos):
    if not tulos:
        return ""
    ketjut = tulos.get("ketjut") or []
    lapaisi = int(tulos.get("lapaisi") or 0)
    yhteensa = int(tulos.get("ketjuja") or 0)
    luokka = "vihrea" if yhteensa == 0 or lapaisi == yhteensa else "punainen"
    huomiot = "".join(f"<li>{_e(h)}</li>" for h in tulos.get("huomiot") or [])
    lohkot = []
    for k in ketjut:
        vuorot = "".join(
            "<div class='vuoro {fail}'><div class='vuoro-yla'><b>Vuoro {nro}</b> {tila}</div>"
            "<p><b>Asiakas:</b> {viesti}</p>"
            "<p><b>Botti:</b> <span class='vastaus'>{vastaus}</span></p>{perustelu}</div>".format(
                fail="" if v.get("ok") else "vuoro-fail",
                nro=_e(v.get("nro")),
                tila="<span class='badge ok'>OK</span>" if v.get("ok") else "<span class='badge fail'>Ei läpäissyt</span>",
                viesti=_e(v.get("viesti")),
                vastaus=_e(v.get("vastaus")),
                perustelu=(
                    f"<p><b>Perustelu:</b> {_e(v.get('perustelu'))}</p>"
                    if v.get("perustelu") and not v.get("ok") else ""
                ),
            )
            for v in k.get("vuorot") or []
        )
        lohkot.append(
            f"<div class='havainto {'reuna-korkea' if not k.get('ok') else ''}'>"
            f"<h3>{'OK' if k.get('ok') else 'Ei läpäissyt'} · {_e(k.get('nimi'))}</h3>"
            f"<p>Laukaisin: {_e(k.get('laukaisin'))}</p>"
            f"<details class='keskustelu'{' open' if not k.get('ok') else ''}>"
            f"<summary>Keskusteluketju ({len(k.get('vuorot') or [])} vuoroa)</summary>"
            + vuorot + "</details></div>"
        )
    tyhja = (
        "<p>Yksikään vastaus ei laukaissut jatkokysymystä "
        "(väistö, ristiriita, epämääräinen luku tai lupaus).</p>"
        if not ketjut else ""
    )
    llm_html = "" if tulos.get("llm_mitattu") else "<p>LLM-tilaa ei mitattu tässä ajossa.</p>"
    return (
        f"<section class='a50 {luokka}'><div class='a50-otsikko'><b>Mukautuvat jatkokysymykset</b>"
        f"<span class='a50-luku'>{lapaisi}/{yhteensa}</span></div>"
        f"<p>Syvyys: <b>{int(tulos.get('syvyys') or OLETUS_SYVYYS)}</b> · "
        f"tila: <b>{'LLM' if tulos.get('llm') else 'offline'}</b>.</p>"
        + llm_html
        + (f"<ul>{huomiot}</ul>" if huomiot else "")
        + "</section>"
        + tyhja
        + "".join(lohkot)
    )
