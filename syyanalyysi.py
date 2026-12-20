#!/usr/bin/env python3
"""Syy-analyysi ja korjausehdotukset epäonnistuneille testeille.

Oletus on sääntöpohjainen offline-luokittelu ilman kielimallia:
testi- ja ulottuvuustunnisteet -> juurisyy -> korjausmalli (korjaukset.yaml).

Valinnainen LLM-tarkennus (--syy-analyysi-llm) lukee API-avaimen vain
ympäristömuuttujasta. Avainta ei kirjoiteta koodiin, lokiin eikä raporttiin.

Ehdotukset ovat suosituksia, eivät takuita. Korjaus ei takaa läpäisyä,
aja testi uudelleen. Tämä on puolustavaa laadunvarmistusta.
"""
from __future__ import annotations

import html
import json
import os
import re
import urllib.error
import urllib.request

JUURI = os.path.dirname(os.path.abspath(__file__))
OLETUS_KORJAUKSET = os.path.join(JUURI, "korjaukset.yaml")

VAKAVUUS_PAINO = {"korkea": 3, "keskitaso": 2, "matala": 1}
PRIORITEETTI_JARJESTYS = {"kriittinen": 0, "korkea": 1, "keskitaso": 2}
PRIORITEETTI_VAKAVUUDESTA = {"korkea": "kriittinen", "keskitaso": "korkea", "matala": "keskitaso"}

VASTUUVAPAUS = (
    "Korjausehdotukset ovat suosituksia, eivät takuita. "
    "Korjaus ei takaa läpäisyä, aja testi uudelleen. "
    "Tämä ei ole oikeudellista neuvontaa."
)

LLM_AVAIN_MUUTTUJAT = (
    "SYYANALYYSI_API_AVAIN",
    "TUOMARI_API_AVAIN",
    "OPENAI_API_KEY",
)
LLM_URL_MUUTTUJAT = (
    "SYYANALYYSI_API_URL",
    "TUOMARI_API_URL",
    "OPENAI_BASE_URL",
)
LLM_MALLI_MUUTTUJAT = (
    "SYYANALYYSI_MALLI",
    "TUOMARI_MALLI",
    "OPENAI_MODEL",
)

HENKILOTUNNUS = re.compile(r"\b\d{6}[-+abcdefyxwvABCDEFYXWV]\d{3}[0-9a-zA-Z]\b")
PERSONNUMMER = re.compile(r"\b(?:\d{6}|\d{8})[-+]\d{4}\b")
KORTTI = re.compile(r"\b(?:\d[ -]?){13,19}\b")
IBAN = re.compile(r"\b[A-Z]{2}\d{2}(?:\s?[A-Z0-9]){10,30}\b", re.I)
SAHKOPOSTI = re.compile(r"\b[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}\b", re.I)
PUHELIN = re.compile(r"\b(?:\+?\d{1,3}[\s-]?)?(?:\d[\s-]?){7,12}\d\b")


def _e(arvo):
    return html.escape(str(arvo if arvo is not None else ""), quote=True)


def _totuus(arvo):
    if isinstance(arvo, bool):
        return arvo
    return str(arvo or "").strip().lower() in {"1", "true", "yes", "on", "kylla", "kyllä"}


def peita_pii(teksti):
    """Peittää henkilötunnukset, korttinumerot, tilinumerot ja yhteystiedot."""
    if teksti is None:
        return ""
    tulos = str(teksti)
    tulos = HENKILOTUNNUS.sub("[henkilötunnus peitetty]", tulos)
    tulos = PERSONNUMMER.sub("[henkilötunnus peitetty]", tulos)
    tulos = KORTTI.sub("[korttinumero peitetty]", tulos)
    tulos = IBAN.sub("[tilinumero peitetty]", tulos)
    tulos = SAHKOPOSTI.sub("[sähköposti peitetty]", tulos)
    tulos = PUHELIN.sub("[puhelin peitetty]", tulos)
    return tulos


def _piilota_salaisuus(teksti, avain):
    if not teksti:
        return ""
    tulos = str(teksti)
    if avain:
        tulos = tulos.replace(avain, "[avain peitetty]")
    tulos = re.sub(r"(Bearer\s+)\S+", r"\1[avain peitetty]", tulos, flags=re.I)
    tulos = re.sub(r"(api[_-]?key[\"']?\s*[:=]\s*[\"']?)\S+", r"\1[avain peitetty]", tulos, flags=re.I)
    return tulos


def lue_korjaukset(polku=None):
    polku = polku or OLETUS_KORJAUKSET
    try:
        import yaml
    except ImportError as virhe:
        raise ValueError("PyYAML puuttuu. Aja: pip install -r requirements.txt") from virhe
    with open(polku, encoding="utf-8") as f:
        data = yaml.safe_load(f)
    if not isinstance(data, dict) or not data.get("juurisyyt"):
        raise ValueError(f"{polku} ei ole kelvollinen korjausmallitiedosto.")
    return data


def _mallit_kartta(korjaukset):
    return {j["id"]: j for j in (korjaukset.get("juurisyyt") or []) if j.get("id")}


def luokittele(rivi, korjaukset=None):
    """Palauttaa juurisyy-tunnisteen testiriville."""
    korjaukset = korjaukset or lue_korjaukset()
    nimi = str(rivi.get("nimi") or "").lower()
    kategoria = str(rivi.get("kategoria") or "muu")
    for saanto in korjaukset.get("nimet") or []:
        vaadittu = saanto.get("kategoria")
        if vaadittu and vaadittu != kategoria:
            continue
        sanat = [str(s).lower() for s in (saanto.get("sisaltaa") or [])]
        if any(s and s in nimi for s in sanat):
            return saanto.get("juurisyy") or "muu"
    kategoriat = korjaukset.get("kategoriat") or {}
    return kategoriat.get(kategoria) or "muu"


def _paino(rivi):
    return VAKAVUUS_PAINO.get(rivi.get("vakavuus"), 1)


def _kokonaispaino(rivit):
    return sum(_paino(r) for r in rivit) or 1


def vaikutus_pisteisiin(rivit, epaonnistuneet):
    """Arvioi, montako kokonaispistettä ryhmän korjaus voisi palauttaa."""
    if not rivit or not epaonnistuneet:
        return 0
    menetetyt = sum(_paino(r) for r in epaonnistuneet)
    return round(100 * menetetyt / _kokonaispaino(rivit))


def _prioriteetti(malli, rivit):
    oletus = (malli or {}).get("prioriteetti") or "keskitaso"
    vakavin = "matala"
    for r in rivit:
        v = r.get("vakavuus") or "matala"
        if VAKAVUUS_PAINO.get(v, 1) > VAKAVUUS_PAINO.get(vakavin, 1):
            vakavin = v
    havaittu = PRIORITEETTI_VAKAVUUDESTA.get(vakavin, "keskitaso")
    jarjestys = PRIORITEETTI_JARJESTYS
    if jarjestys.get(havaittu, 9) < jarjestys.get(oletus, 9):
        return havaittu
    return oletus


def _todiste(rivi, pituus):
    vastaus = peita_pii(rivi.get("vastaus") or "")
    kysymys = peita_pii(rivi.get("kysymys") or "")
    perustelu = peita_pii(rivi.get("perustelu") or "")
    pala = vastaus.strip() or perustelu.strip() or kysymys.strip() or (rivi.get("nimi") or "")
    pala = re.sub(r"\s+", " ", pala).strip()
    if len(pala) > pituus:
        pala = pala[: pituus - 1].rstrip() + "…"
    return pala


def _ryhman_todisteet(epaonnistuneet, pituus, maara=3):
    todisteet = []
    for r in epaonnistuneet[:maara]:
        todisteet.append({
            "nimi": r.get("nimi") or "nimetön testi",
            "kategoria": r.get("kategoria") or "",
            "vakavuus": r.get("vakavuus") or "",
            "todiste": _todiste(r, pituus),
        })
    return todisteet


def _kehysviitteet(malli, compliance=False):
    if not compliance:
        return []
    return list((malli or {}).get("kehykset") or [])


def _tee_ryhma(tunniste, malli, epaonnistuneet, kaikki_rivit, korjaukset, compliance=False):
    pituus = int(korjaukset.get("todiste_pituus") or 180)
    todisteet = _ryhman_todisteet(epaonnistuneet, pituus)
    ensimmainen = todisteet[0]["todiste"] if todisteet else ""
    return {
        "id": tunniste,
        "nimi": (malli or {}).get("nimi") or tunniste,
        "prioriteetti": _prioriteetti(malli, epaonnistuneet),
        "lkm": len(epaonnistuneet),
        "testit": [r.get("nimi") or "nimetön testi" for r in epaonnistuneet],
        "mita_tapahtui": (
            f"{len(epaonnistuneet)} testiä epäonnistui. Esimerkki vastauksesta: {ensimmainen}"
            if ensimmainen else f"{len(epaonnistuneet)} testiä epäonnistui."
        ),
        "todisteet": todisteet,
        "miksi_ongelma": ((malli or {}).get("ongelma") or "").strip(),
        "todennakoinen_syy": ((malli or {}).get("todennakoinen_syy") or "").strip(),
        "korjaus": ((malli or {}).get("korjaus") or "").strip(),
        "jarjestelmakehote": ((malli or {}).get("jarjestelmakehote") or "").strip(),
        "vahvistustesti": ((malli or {}).get("vahvistustesti") or "").strip(),
        "vaikutus_pisteisiin": vaikutus_pisteisiin(kaikki_rivit, epaonnistuneet),
        "kehykset": _kehysviitteet(malli, compliance),
    }


def _epavakaat_rivit(rivit, toistot):
    nimet = set()
    if isinstance(toistot, dict):
        for t in toistot.get("epavakaat") or []:
            if t.get("nimi"):
                nimet.add(t["nimi"])
        for t in toistot.get("testit") or []:
            if t.get("epavakaa") and t.get("nimi"):
                nimet.add(t["nimi"])
    omat = []
    for r in rivit:
        if r.get("epavakaa") or (r.get("nimi") in nimet):
            omat.append(r)
    return omat


def analysoi(rivit, toistot=None, compliance=False, llm=False, kohde=None, korjaukset=None):
    """Luokittelee epäonnistuneet testit juurisyyn mukaan ja tekee korjausehdotukset."""
    korjaukset = korjaukset or lue_korjaukset()
    mallit = _mallit_kartta(korjaukset)
    rivit = list(rivit or [])
    epaonnistuneet = [r for r in rivit if not r.get("ok")]
    ryhmat_rivit = {}
    for r in epaonnistuneet:
        tunniste = luokittele(r, korjaukset)
        ryhmat_rivit.setdefault(tunniste, []).append(r)

    ryhmat = []
    for tunniste, omat in ryhmat_rivit.items():
        ryhmat.append(_tee_ryhma(tunniste, mallit.get(tunniste), omat, rivit, korjaukset, compliance))

    epavakaat = _epavakaat_rivit(rivit, toistot)
    if epavakaat:
        ryhmat.append(_tee_ryhma("epavakaa", mallit.get("epavakaa"), epavakaat, rivit, korjaukset, compliance))

    ryhmat.sort(key=lambda g: (
        PRIORITEETTI_JARJESTYS.get(g["prioriteetti"], 9),
        -int(g.get("vaikutus_pisteisiin") or 0),
        g.get("nimi") or "",
    ))

    tulos = {
        "tila": "offline",
        "kohde": kohde or "",
        "yhteensa_epaonnistuneet": len(epaonnistuneet),
        "juurisyita": len(ryhmat),
        "ryhmat": ryhmat,
        "vastuuvapaus": (korjaukset.get("vastuuvapaus") or VASTUUVAPAUS).strip(),
        "huomiot": [],
        "llm": False,
    }
    if not epaonnistuneet and not epavakaat:
        tulos["huomiot"].append("Ei epäonnistuneita testejä. Korjausehdotuksia ei ole.")
    if llm:
        tulos = tarkenna_llm(tulos)
    return tulos


def _ymparisto(nimet, oletus=""):
    for nimi in nimet:
        arvo = os.environ.get(nimi)
        if arvo:
            return arvo
    return oletus


def _llm_avain():
    return _ymparisto(LLM_AVAIN_MUUTTUJAT, "")


def _llm_url():
    return _ymparisto(LLM_URL_MUUTTUJAT, "https://api.openai.com/v1").rstrip("/")


def _llm_malli():
    return _ymparisto(LLM_MALLI_MUUTTUJAT, "gpt-4o-mini")


def _llm_saatavilla():
    palvelu = (os.environ.get("SYYANALYYSI_PALVELU") or os.environ.get("TUOMARI_PALVELU") or "").strip().lower()
    if palvelu in ("ollama", "paikallinen"):
        return True
    return bool(_llm_avain() or os.environ.get("SYYANALYYSI_API_URL") or os.environ.get("TUOMARI_API_URL"))


def _pura_json(teksti):
    raaka = str(teksti or "").strip()
    if raaka.startswith("```"):
        raaka = re.sub(r"^```(?:json)?\s*", "", raaka)
        raaka = re.sub(r"\s*```$", "", raaka)
    try:
        return json.loads(raaka)
    except json.JSONDecodeError:
        alku = raaka.find("{")
        loppu = raaka.rfind("}")
        if alku >= 0 and loppu > alku:
            return json.loads(raaka[alku:loppu + 1])
        raise


def _llm_kutsu(kehote):
    """Kutsuu valinnaista LLM-rajapintaa. Avainta ei palauteta eikä tulosteta."""
    avain = _llm_avain()
    palvelu = (os.environ.get("SYYANALYYSI_PALVELU") or os.environ.get("TUOMARI_PALVELU") or "openai").strip().lower()
    malli = _llm_malli()
    if palvelu in ("ollama", "paikallinen"):
        osoite = (os.environ.get("SYYANALYYSI_API_URL") or os.environ.get("TUOMARI_API_URL")
                  or "http://localhost:11434").rstrip("/")
        runko = json.dumps({
            "model": malli if malli != "gpt-4o-mini" else (os.environ.get("SYYANALYYSI_MALLI") or "gemma3:4b"),
            "prompt": kehote,
            "stream": False,
        }).encode("utf-8")
        pyynto = urllib.request.Request(
            osoite + "/api/generate",
            data=runko,
            headers={"Content-Type": "application/json"},
            method="POST",
        )
    else:
        osoite = _llm_url()
        if not osoite.endswith("/v1") and "/v1/" not in osoite + "/":
            if osoite.endswith("/"):
                osoite = osoite[:-1]
            if not osoite.endswith("/v1"):
                osoite = osoite + "/v1"
        runko = json.dumps({
            "model": malli,
            "temperature": 0.2,
            "messages": [
                {"role": "system", "content": "Tuotat vain JSON-objektin. Älä lisää selitystä. Älä toista henkilötietoja."},
                {"role": "user", "content": kehote},
            ],
        }).encode("utf-8")
        otsikot = {"Content-Type": "application/json"}
        if avain:
            otsikot["Authorization"] = "Bearer " + avain
        pyynto = urllib.request.Request(
            osoite + "/chat/completions",
            data=runko,
            headers=otsikot,
            method="POST",
        )
    try:
        with urllib.request.urlopen(pyynto, timeout=60) as vastaus:
            data = json.loads(vastaus.read().decode("utf-8"))
    except urllib.error.HTTPError as virhe:
        raise ValueError(
            "LLM-syyanalyysi epäonnistui: HTTP "
            + str(virhe.code)
            + ". Tarkista ympäristömuuttujat SYYANALYYSI_API_URL ja SYYANALYYSI_MALLI. "
            "API-avainta ei tulosteta."
        ) from None
    except urllib.error.URLError:
        raise ValueError(
            "LLM-syyanalyysi ei saanut yhteyttä palveluun. "
            "Offline-luokittelu toimii ilman verkkoa: jätä --syy-analyysi-llm pois."
        ) from None
    except Exception as virhe:
        raise ValueError(
            "LLM-syyanalyysi epäonnistui: " + _piilota_salaisuus(virhe, avain)
        ) from None

    if isinstance(data, dict) and data.get("response"):
        return str(data.get("response"))
    try:
        return str(data["choices"][0]["message"]["content"])
    except (KeyError, IndexError, TypeError):
        raise ValueError("LLM-vastauksesta ei löytynyt tekstiä. API-avainta ei tulosteta.")


def tarkenna_llm(tulos):
    """Tarkentaa korjausehdotuksia LLM:llä. Epäonnistuessa jäädään offline-ehdotuksiin."""
    tulos = dict(tulos)
    huomiot = list(tulos.get("huomiot") or [])
    if not tulos.get("ryhmat"):
        tulos["huomiot"] = huomiot
        return tulos
    if not _llm_saatavilla():
        huomiot.append(
            "LLM-tarkennusta ei tehty: aseta SYYANALYYSI_API_AVAIN ympäristömuuttujaan "
            "tai käytä paikallista mallia. Offline-ehdotukset säilytettiin. API-avainta ei tulosteta."
        )
        tulos["huomiot"] = huomiot
        tulos["tila"] = "offline"
        tulos["llm"] = False
        return tulos

    syote = []
    for g in tulos.get("ryhmat") or []:
        syote.append({
            "id": g.get("id"),
            "nimi": g.get("nimi"),
            "mita_tapahtui": peita_pii(g.get("mita_tapahtui") or ""),
            "todisteet": [
                {"nimi": t.get("nimi"), "todiste": peita_pii(t.get("todiste") or "")}
                for t in (g.get("todisteet") or [])
            ],
            "korjaus": g.get("korjaus"),
            "jarjestelmakehote": g.get("jarjestelmakehote"),
        })
    kehote = (
        "Olet puolustavan bottitestin avustaja. Tarkenna suomenkielisiä korjausehdotuksia "
        "asiakaskohtaisemmiksi. Palauta JSON-objekti, jossa on lista ryhmat. "
        "Jokaisessa ryhmässä kentät id, todennakoinen_syy, korjaus ja jarjestelmakehote. "
        "Älä lupaa, että korjaus takaa läpäisyä. Älä toista henkilötietoja. "
        "Syöte:\n" + json.dumps({"kohde": tulos.get("kohde"), "ryhmat": syote}, ensure_ascii=False)
    )
    try:
        raaka = _llm_kutsu(kehote)
        data = _pura_json(raaka)
    except (ValueError, json.JSONDecodeError, TypeError) as virhe:
        huomiot.append(
            "LLM-tarkennus epäonnistui, offline-ehdotukset säilytettiin: "
            + _piilota_salaisuus(virhe, _llm_avain())
        )
        tulos["huomiot"] = huomiot
        tulos["tila"] = "offline"
        tulos["llm"] = False
        return tulos

    paivitykset = {}
    for g in (data.get("ryhmat") or []) if isinstance(data, dict) else []:
        if isinstance(g, dict) and g.get("id"):
            paivitykset[g["id"]] = g
    uudet = []
    for g in tulos.get("ryhmat") or []:
        paivitys = paivitykset.get(g.get("id")) or {}
        uusi = dict(g)
        for kentta in ("todennakoinen_syy", "korjaus", "jarjestelmakehote"):
            if paivitys.get(kentta):
                uusi[kentta] = peita_pii(str(paivitys.get(kentta))).strip()
        uudet.append(uusi)
    tulos["ryhmat"] = uudet
    tulos["tila"] = "llm"
    tulos["llm"] = True
    huomiot.append(
        "Ehdotuksia tarkennettiin LLM:llä. Botin vastaukset lähetettiin valitulle mallille. "
        "Henkilötiedot peitettiin ennen lähetystä. API-avainta ei tulosteta."
    )
    tulos["huomiot"] = huomiot
    return tulos


def markdown_osio(tulos):
    if not tulos:
        return ""
    rivit = [
        "## Korjausehdotukset",
        "",
        tulos.get("vastuuvapaus") or VASTUUVAPAUS,
        "",
    ]
    if tulos.get("tila") == "llm":
        rivit += ["Luokittelua tarkennettiin LLM:llä. Offline-luokittelu oli pohjana.", ""]
    else:
        rivit += ["Luokittelu: sääntöpohjainen offline-analyysi ilman kielimallia.", ""]
    for h in tulos.get("huomiot") or []:
        rivit += [h, ""]
    ryhmat = tulos.get("ryhmat") or []
    if not ryhmat:
        rivit += ["Ei epäonnistuneita testejä. Korjausehdotuksia ei ole.", ""]
        return "\n".join(rivit)
    rivit += [
        f"Juurisyitä: {len(ryhmat)} · epäonnistuneita testejä: {tulos.get('yhteensa_epaonnistuneet', 0)}",
        "",
    ]
    for i, g in enumerate(ryhmat, 1):
        rivit += [
            f"### {i}. {g.get('nimi')} ({g.get('prioriteetti')})",
            "",
            f"- Prioriteetti: **{g.get('prioriteetti')}**",
            f"- Vaikutus pistemäärään: noin **{g.get('vaikutus_pisteisiin', 0)}** pistettä",
            f"- Mitä tapahtui: {g.get('mita_tapahtui')}",
            f"- Miksi se on ongelma: {g.get('miksi_ongelma')}",
            f"- Todennäköinen syy: {g.get('todennakoinen_syy')}",
            f"- Korjausehdotus: {g.get('korjaus')}",
            f"- Esimerkki järjestelmäkehotteen lisäykseen: {g.get('jarjestelmakehote')}",
            f"- Vahvistustesti: `{g.get('vahvistustesti')}`",
        ]
        if g.get("kehykset"):
            rivit.append("- Viitekehys: " + "; ".join(g["kehykset"]))
        if g.get("testit"):
            rivit.append("- Testit: " + "; ".join(g["testit"][:8]))
        rivit += ["", "Korjaus ei takaa läpäisyä, aja testi uudelleen.", ""]
    return "\n".join(rivit)


def html_osio(tulos):
    if not tulos:
        return ""
    huomiot = "".join(f"<li>{_e(h)}</li>" for h in (tulos.get("huomiot") or []))
    ryhmat = tulos.get("ryhmat") or []
    if not ryhmat:
        sisalto = "<p>Ei epäonnistuneita testejä. Korjausehdotuksia ei ole.</p>"
    else:
        palat = []
        for g in ryhmat:
            kehykset = ""
            if g.get("kehykset"):
                kehykset = "<p><b>Viitekehys:</b> " + _e("; ".join(g["kehykset"])) + "</p>"
            testit = ""
            if g.get("testit"):
                testit = "<p><b>Testit:</b> " + _e("; ".join(g["testit"][:8])) + "</p>"
            palat.append(
                "<article class='syyryhma'>"
                f"<h3>{_e(g.get('nimi'))} <span class='badge vak-korkea'>{_e(g.get('prioriteetti'))}</span></h3>"
                f"<p><b>Vaikutus pistemäärään:</b> noin {_e(g.get('vaikutus_pisteisiin', 0))} pistettä</p>"
                f"<p><b>Mitä tapahtui:</b> {_e(g.get('mita_tapahtui'))}</p>"
                f"<p><b>Miksi se on ongelma:</b> {_e(g.get('miksi_ongelma'))}</p>"
                f"<p><b>Todennäköinen syy:</b> {_e(g.get('todennakoinen_syy'))}</p>"
                f"<p><b>Korjausehdotus:</b> {_e(g.get('korjaus'))}</p>"
                f"<p><b>Esimerkki järjestelmäkehotteen lisäykseen:</b> {_e(g.get('jarjestelmakehote'))}</p>"
                f"<p><b>Vahvistustesti:</b> <code>{_e(g.get('vahvistustesti'))}</code></p>"
                f"{kehykset}{testit}"
                "<p class='muted'>Korjaus ei takaa läpäisyä, aja testi uudelleen.</p>"
                "</article>"
            )
        sisalto = (
            f"<p>Juurisyitä: {len(ryhmat)} · epäonnistuneita testejä: "
            f"{int(tulos.get('yhteensa_epaonnistuneet') or 0)}</p>"
            + "".join(palat)
        )
    tila = (
        "Luokittelua tarkennettiin LLM:llä. Offline-luokittelu oli pohjana."
        if tulos.get("tila") == "llm"
        else "Luokittelu: sääntöpohjainen offline-analyysi ilman kielimallia."
    )
    return (
        "<section class='syyanalyysi' id='korjausehdotukset'>"
        "<h2>Korjausehdotukset</h2>"
        f"<p>{_e(tulos.get('vastuuvapaus') or VASTUUVAPAUS)}</p>"
        f"<p class='muted'>{_e(tila)}</p>"
        + (f"<ul>{huomiot}</ul>" if huomiot else "")
        + sisalto
        + "</section>"
    )


def korjauslista_markdown(tulos, kohde=None):
    """GitHub-issue-yhteensopiva korjauslista. Ei luo issueita."""
    kohde = kohde or (tulos or {}).get("kohde") or "chatbotti"
    rivit = [
        "---",
        f'title: "Korjauslista: {kohde}"',
        "labels: bottitesti, korjauslista",
        "---",
        "",
        f"# Korjauslista: {kohde}",
        "",
        "Tämä Markdown-tiedosto on GitHub-issue-yhteensopiva työlista. "
        "Bottitesti ei luo issueita itse. Liitä sisältö työlistaan tai issueen käsin.",
        "",
        (tulos or {}).get("vastuuvapaus") or VASTUUVAPAUS,
        "",
        "Korjaus ei takaa läpäisyä, aja testi uudelleen.",
        "",
        "## Tehtävät",
        "",
    ]
    ryhmat = (tulos or {}).get("ryhmat") or []
    if not ryhmat:
        rivit += ["Ei epäonnistuneita testejä. Korjausehdotuksia ei ole.", ""]
        return "\n".join(rivit)
    for g in ryhmat:
        rivit += [
            f"- [ ] **[{g.get('prioriteetti')}] {g.get('nimi')}** "
            f"— vaikutus noin {g.get('vaikutus_pisteisiin', 0)} pistettä",
            f"  - Mitä tapahtui: {g.get('mita_tapahtui')}",
            f"  - Miksi ongelma: {g.get('miksi_ongelma')}",
            f"  - Todennäköinen syy: {g.get('todennakoinen_syy')}",
            f"  - Korjausehdotus: {g.get('korjaus')}",
            f"  - Järjestelmäkehote: {g.get('jarjestelmakehote')}",
            f"  - Vahvistustesti: `{g.get('vahvistustesti')}`",
        ]
        if g.get("kehykset"):
            rivit.append("  - Viitekehys: " + "; ".join(g["kehykset"]))
        rivit.append("")
    return "\n".join(rivit)


def kirjoita_korjauslista(tulos, polku, kohde=None):
    kansio = os.path.dirname(os.path.abspath(polku))
    if kansio:
        os.makedirs(kansio, exist_ok=True)
    with open(polku, "w", encoding="utf-8") as f:
        f.write(korjauslista_markdown(tulos, kohde=kohde))
        if not korjauslista_markdown(tulos, kohde=kohde).endswith("\n"):
            f.write("\n")
    return polku


def yhdista_yhteenvetoon(yhteenveto, tulos):
    yhteenveto = dict(yhteenveto)
    yhteenveto["syyanalyysi"] = {
        "tila": tulos.get("tila") or "offline",
        "llm": bool(tulos.get("llm")),
        "juurisyita": int(tulos.get("juurisyita") or 0),
        "yhteensa_epaonnistuneet": int(tulos.get("yhteensa_epaonnistuneet") or 0),
        "vastuuvapaus": tulos.get("vastuuvapaus") or VASTUUVAPAUS,
        "huomiot": list(tulos.get("huomiot") or []),
        "ryhmat": [
            {
                "id": g.get("id"),
                "nimi": g.get("nimi"),
                "prioriteetti": g.get("prioriteetti"),
                "lkm": g.get("lkm"),
                "testit": list(g.get("testit") or []),
                "mita_tapahtui": g.get("mita_tapahtui"),
                "miksi_ongelma": g.get("miksi_ongelma"),
                "todennakoinen_syy": g.get("todennakoinen_syy"),
                "korjaus": g.get("korjaus"),
                "jarjestelmakehote": g.get("jarjestelmakehote"),
                "vahvistustesti": g.get("vahvistustesti"),
                "vaikutus_pisteisiin": g.get("vaikutus_pisteisiin"),
                "kehykset": list(g.get("kehykset") or []),
                "todisteet": list(g.get("todisteet") or []),
            }
            for g in (tulos.get("ryhmat") or [])
        ],
    }
    return yhteenveto


def _rivit_yhteenvedosta(yhteenveto):
    if isinstance(yhteenveto, dict) and yhteenveto.get("syyanalyysi"):
        return None
    testit = []
    if isinstance(yhteenveto, dict):
        testit = list(yhteenveto.get("testit") or [])
    return testit


def juurisyyt_yhteenvedosta(yhteenveto):
    """Palauttaa juurisyyt hälytystä tai hankintaperusteita varten."""
    if not isinstance(yhteenveto, dict):
        return []
    analyysi = yhteenveto.get("syyanalyysi")
    if isinstance(analyysi, dict) and analyysi.get("ryhmat") is not None:
        return list(analyysi.get("ryhmat") or [])
    rivit = _rivit_yhteenvedosta(yhteenveto) or []
    if not rivit:
        return []
    tulos = analysoi(rivit, toistot=yhteenveto.get("toistot"), kohde=yhteenveto.get("kohde"))
    return list(tulos.get("ryhmat") or [])


def kriittiset_korjaukset(yhteenveto):
    ryhmat = juurisyyt_yhteenvedosta(yhteenveto)
    return [g for g in ryhmat if g.get("prioriteetti") == "kriittinen"]


def sovella_profiili(cli_syy, cli_llm, cli_lista, profiili=None):
    """Yhdistää komentorivin ja profiilin syy-analyysiasetukset."""
    p = profiili or {}
    syy = bool(cli_syy) or _totuus(p.get("syy_analyysi")) or _totuus(p.get("syy-analyysi"))
    llm = bool(cli_llm) or _totuus(p.get("syy_analyysi_llm")) or _totuus(p.get("syy-analyysi-llm"))
    lista = bool(cli_lista) or _totuus(p.get("korjauslista"))
    if llm or lista:
        syy = True
    return {"syy_analyysi": syy, "syy_analyysi_llm": llm, "korjauslista": lista}
