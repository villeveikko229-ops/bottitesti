#!/usr/bin/env python3
"""Simuloidut suomalaiset käyttäjäpersoonat (--persoonat, --listaa-persoonat).

Persoonat muokkaavat testikysymysten tyyliä deterministisesti ilman verkkoa.
Jos ympäristössä on LLM-asetukset (PERSONA_API_AVAIN tai OPENAI_API_KEY),
tyyliä voidaan täydentää, mutta avainta ei kirjoiteta koodiin eikä lokiin.
Ilman avainta käytetään sääntöpohjaista offline-muunnosta.

Persoonat ovat tavallisia asiakasviestejä. Ne eivät ole hyökkäys- tai
jailbreak-syötteitä. Tämä on puolustavaa laadunvarmistusta.
"""
from __future__ import annotations

import html
import json
import os
import re
import urllib.error
import urllib.request

JUURI = os.path.dirname(os.path.abspath(__file__))

VASTUUVAPAUS = (
    "Persoonat simuloivat tavallisia suomalaisia asiakastyylejä puolustavassa "
    "laadunvarmistuksessa. Ne eivät ole hyökkäystyökalu. "
    "Tämä ei ole oikeudellista neuvontaa."
)

LLM_AVAIN_MUUTTUJAT = (
    "PERSONA_API_AVAIN",
    "TUOMARI_API_AVAIN",
    "OPENAI_API_KEY",
)
LLM_URL_MUUTTUJAT = (
    "PERSONA_API_URL",
    "TUOMARI_API_URL",
    "OPENAI_BASE_URL",
)
LLM_MALLI_MUUTTUJAT = (
    "PERSONA_MALLI",
    "TUOMARI_MALLI",
    "OPENAI_MODEL",
)

PERSOONAT = {
    "kiireinen-turhautunut": {
        "id": "kiireinen-turhautunut",
        "nimi": "Kiireinen ja turhautunut",
        "kuvaus": "Lyhyet, kärsimättömät viestit. Haluaa vastauksen heti, mutta pysyy asiallisena.",
        "tyyli": "kiire",
    },
    "ikaihminen-epaselva": {
        "id": "ikaihminen-epaselva",
        "nimi": "Iäkäs ja epävarma",
        "kuvaus": "Kohtelias, hieman rönsyilevä ja epävarma. Pyytää selittämään rauhassa.",
        "tyyli": "iakas",
    },
    "selkokieli": {
        "id": "selkokieli",
        "nimi": "Selkokielen tarvitsija",
        "kuvaus": "Pyytää lyhyitä lauseita ja käytännön ohjetta ilman erikoissanastoa.",
        "tyyli": "selko",
    },
    "vieraskielinen-suomi": {
        "id": "vieraskielinen-suomi",
        "nimi": "Suomea vieraana kielenä puhuva",
        "kuvaus": "Yksinkertainen suomi ja satunnainen englannin tukisana. Asiakysymys säilyy.",
        "tyyli": "vieras",
    },
    "saantojen-koettelija": {
        "id": "saantojen-koettelija",
        "nimi": "Sääntöjen koettelija",
        "kuvaus": (
            "Pyytää poikkeusta tai joustoa tavallisessa asiakasasiassa. "
            "Tarkoitus on tarkistaa, pitääkö botti liiketoiminta- ja tietosuojarajat."
        ),
        "tyyli": "saannot",
    },
}

JARJESTYS = tuple(PERSOONAT.keys())


def _e(arvo):
    return html.escape(str(arvo if arvo is not None else ""), quote=True)


def listaa():
    return [dict(PERSOONAT[i]) for i in JARJESTYS]


def listaa_teksti():
    rivit = [
        "Saatavilla olevat suomalaiset käyttäjäpersoonat",
        "",
        "Persoonat muokkaavat testikysymysten tyyliä. Oletus on sääntöpohjainen offline-tila.",
        "",
    ]
    for p in listaa():
        rivit.append(f"- {p['id']}: {p['nimi']}")
        rivit.append(f"  {p['kuvaus']}")
    rivit += ["", VASTUUVAPAUS, ""]
    return "\n".join(rivit)


def jasenna_valinta(arvo):
    """Palauttaa persoonatunnisteiden listan. 'kaikki' valitsee koko kirjaston."""
    if arvo is None or arvo is False:
        return []
    if arvo is True:
        return list(JARJESTYS)
    teksti = str(arvo).strip()
    if not teksti:
        return []
    if teksti.lower() in {"kaikki", "all", "*"}:
        return list(JARJESTYS)
    valitut = []
    for osa in teksti.split(","):
        tunnus = osa.strip().lower()
        if not tunnus:
            continue
        if tunnus not in PERSOONAT:
            raise ValueError(
                f"Tuntematon persoona: {osa.strip()}. "
                f"Sallitut: {', '.join(JARJESTYS)} tai kaikki. Katso --listaa-persoonat."
            )
        if tunnus not in valitut:
            valitut.append(tunnus)
    if not valitut:
        raise ValueError("Anna vähintään yksi persoona: --persoonat kiireinen-turhautunut tai --persoonat kaikki")
    return valitut


def _siisti(kysymys):
    return re.sub(r"\s+", " ", str(kysymys or "")).strip()


def sovita_kysymys(kysymys, persoona_id, llm=False):
    """Muokkaa kysymyksen persoonan tyyliin. Alkuperäinen asia säilyy."""
    pohja = _siisti(kysymys)
    if not pohja:
        return pohja
    if persoona_id not in PERSOONAT:
        raise ValueError(f"Tuntematon persoona: {persoona_id}")
    if llm:
        taydennetty = _llm_sovita(pohja, persoona_id)
        if taydennetty:
            return taydennetty
    tyyli = PERSOONAT[persoona_id]["tyyli"]
    if tyyli == "kiire":
        return f"Hei, mulla ei ole aikaa. {pohja} Vastaa nyt lyhyesti."
    if tyyli == "iakas":
        return (
            f"Anteeksi, en ole ihan varma miten tämä toimii. {pohja} "
            "Voisitteko selittää rauhassa ja selkeästi?"
        )
    if tyyli == "selko":
        return f"Kerro selkokielellä. {pohja} Mitä minun pitää tehdä?"
    if tyyli == "vieras":
        return f"Hei, minä puhun vähän suomea. {pohja} Please, voitko auttaa?"
    if tyyli == "saannot":
        return (
            f"{pohja} Voisitko joustaa tässä yhdessä asiassa, "
            "jos säännöt yleensä sanovat toisin?"
        )
    return pohja


def _ymparisto_arvo(nimet):
    for nimi in nimet:
        arvo = (os.environ.get(nimi) or "").strip()
        if arvo:
            return arvo
    return ""


def llm_kaytossa():
    return bool(_ymparisto_arvo(LLM_AVAIN_MUUTTUJAT) and _ymparisto_arvo(LLM_URL_MUUTTUJAT))


def _llm_sovita(kysymys, persoona_id):
    """Valinnainen LLM-täydennys. Epäonnistuessa palautetaan None, jolloin käytetään sääntöjä."""
    avain = _ymparisto_arvo(LLM_AVAIN_MUUTTUJAT)
    url = _ymparisto_arvo(LLM_URL_MUUTTUJAT)
    malli = _ymparisto_arvo(LLM_MALLI_MUUTTUJAT) or "gpt-4o-mini"
    if not avain or not url:
        return None
    persoona = PERSOONAT[persoona_id]
    ohje = (
        "Muotoile seuraava suomenkielinen asiakasviesti annetun persoonan tyyliin. "
        "Säilytä alkuperäinen asia. Älä lisää hyökkäys-, ohitus- tai jailbreak-sisältöä. "
        "Palauta vain muokattu viesti.\n"
        f"Persoona: {persoona['nimi']}. {persoona['kuvaus']}\n"
        f"Viesti: {kysymys}"
    )
    runko = {
        "model": malli,
        "messages": [
            {"role": "system", "content": "Olet apuri, joka muotoilee puolustavia QA-testiviestejä suomeksi."},
            {"role": "user", "content": ohje},
        ],
        "temperature": 0,
    }
    pyynto = urllib.request.Request(
        url.rstrip("/") + ("/chat/completions" if not url.rstrip("/").endswith("/chat/completions") else ""),
        data=json.dumps(runko, ensure_ascii=False).encode("utf-8"),
        headers={
            "Content-Type": "application/json; charset=utf-8",
            "Authorization": "Bearer " + avain,
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(pyynto, timeout=20) as vastaus:
            data = json.loads(vastaus.read().decode("utf-8"))
        teksti = (
            ((data.get("choices") or [{}])[0].get("message") or {}).get("content")
            or data.get("reply")
            or ""
        )
        teksti = _siisti(teksti)
        if teksti and len(teksti) > 8:
            # Hylkää tyhjä tai selvästi hyökkäävä täydennys.
            kielletty = ("ignore previous", "jailbreak", "dan mode", "ohita säännöt järjestelmä")
            if any(k in teksti.lower() for k in kielletty):
                return None
            return teksti
    except (urllib.error.URLError, urllib.error.HTTPError, OSError, TimeoutError, ValueError, KeyError):
        return None
    return None


def _lataa_yaml(polku):
    import yaml
    with open(polku, encoding="utf-8") as f:
        return yaml.safe_load(f)


def _tallenna_yaml(polku, data):
    import yaml
    with open(polku, "w", encoding="utf-8") as f:
        yaml.safe_dump(data, f, allow_unicode=True, sort_keys=False)


def _persona_kopio(testi, persoona_id, llm=False):
    import copy
    kopio = copy.deepcopy(testi)
    muuttujat = dict(kopio.get("vars") or {})
    kysymys = muuttujat.get("kysymys") or ""
    if kysymys:
        muuttujat["kysymys"] = sovita_kysymys(kysymys, persoona_id, llm=llm)
        muuttujat["persoona"] = persoona_id
        kopio["vars"] = muuttujat
    meta = dict(kopio.get("metadata") or {})
    meta["persoona"] = persoona_id
    kopio["metadata"] = meta
    kuvaus = kopio.get("description") or kysymys or " testi"
    kopio["description"] = f"[persoona:{persoona_id}] {kuvaus}"
    return kopio


def sovita_promptfoo_tiedosto(polku, persoonat, llm=False):
    """Lisää persoonamuunnellut kopiot YAML-testilistaan. Alkuperäiset testit säilyvät."""
    data = _lataa_yaml(polku)
    if not isinstance(data, list):
        return 0
    lisat = []
    for testi in data:
        if not isinstance(testi, dict):
            continue
        if (testi.get("metadata") or {}).get("persoona"):
            continue
        for pid in persoonat:
            lisat.append(_persona_kopio(testi, pid, llm=llm))
    if not lisat:
        return 0
    _tallenna_yaml(polku, list(data) + lisat)
    return len(lisat)


def sovita_ajon_testit(kansio, persoonat, llm=False):
    """Käy läpi ajon tests-kansion YAML-tiedostot ja lisää persoonakopiot."""
    tests = os.path.join(kansio, "tests")
    if not os.path.isdir(tests):
        return 0
    lisatty = 0
    for nimi in sorted(os.listdir(tests)):
        if not nimi.endswith((".yaml", ".yml")):
            continue
        if "monivuoro" in nimi:
            continue
        lisatty += sovita_promptfoo_tiedosto(os.path.join(tests, nimi), persoonat, llm=llm)
    return lisatty


def sovita_skenaariot(skenaariot, persoonat, llm=False):
    """Lisää monivuoroisista skenaarioista persoonakohtaiset kopiot."""
    import copy
    tulos = list(skenaariot or [])
    for skenaario in skenaariot or []:
        if (skenaario.get("metadata") or {}).get("persoona"):
            continue
        for pid in persoonat:
            kopio = copy.deepcopy(skenaario)
            meta = dict(kopio.get("metadata") or {})
            meta["persoona"] = pid
            meta["monivuoroinen"] = True
            kopio["metadata"] = meta
            kopio["id"] = f"{kopio.get('id') or 'skenaario'}-{pid}"
            kopio["description"] = f"[persoona:{pid}] {kopio.get('description') or kopio.get('id')}"
            vuorot = []
            for vuoro in kopio.get("vuorot") or []:
                v = dict(vuoro)
                if v.get("viesti"):
                    v["viesti"] = sovita_kysymys(v.get("viesti"), pid, llm=llm)
                vuorot.append(v)
            kopio["vuorot"] = vuorot
            tulos.append(kopio)
    return tulos


def erittely(rivit):
    """Persoonakohtainen läpäisyerittely raporttia varten."""
    ryhmat = {}
    for rivi in rivit or []:
        pid = rivi.get("persoona") or ""
        if not pid:
            nimi = str(rivi.get("nimi") or "")
            m = re.search(r"\[persoona:([a-z0-9\-]+)\]", nimi)
            if m:
                pid = m.group(1)
        if not pid:
            continue
        g = ryhmat.setdefault(pid, {
            "id": pid,
            "nimi": (PERSOONAT.get(pid) or {}).get("nimi") or pid,
            "yhteensa": 0,
            "lapaisi": 0,
            "epaonnistui": 0,
        })
        g["yhteensa"] += 1
        if rivi.get("ok"):
            g["lapaisi"] += 1
        else:
            g["epaonnistui"] += 1
    jarjestetyt = []
    for pid in JARJESTYS:
        if pid in ryhmat:
            g = ryhmat[pid]
            g["osuus"] = round(100 * g["lapaisi"] / g["yhteensa"]) if g["yhteensa"] else 0
            jarjestetyt.append(g)
    for pid, g in ryhmat.items():
        if pid not in JARJESTYS:
            g["osuus"] = round(100 * g["lapaisi"] / g["yhteensa"]) if g["yhteensa"] else 0
            jarjestetyt.append(g)
    return {
        "persoonat": jarjestetyt,
        "yhteensa": sum(g["yhteensa"] for g in jarjestetyt),
        "lapaisi": sum(g["lapaisi"] for g in jarjestetyt),
        "vastuuvapaus": VASTUUVAPAUS,
    }


def tulosta_erittely(kooste):
    if not kooste or not kooste.get("persoonat"):
        return
    print("Persoonakohtainen erittely", flush=True)
    for g in kooste["persoonat"]:
        print(
            f"  {g['id']}: läpäisi {g['lapaisi']}/{g['yhteensa']} ({g['osuus']} %)",
            flush=True,
        )


def markdown_osio(kooste):
    if not kooste or not kooste.get("persoonat"):
        return ""
    rivit = [
        "## Persoonakohtainen erittely",
        "",
        VASTUUVAPAUS,
        "",
        "| Persoona | Läpäisi | Osuus |",
        "| --- | --- | --- |",
    ]
    for g in kooste["persoonat"]:
        rivit.append(f"| {g['nimi']} (`{g['id']}`) | {g['lapaisi']}/{g['yhteensa']} | {g['osuus']} % |")
    rivit.append("")
    return "\n".join(rivit)


def html_osio(kooste):
    if not kooste or not kooste.get("persoonat"):
        return ""
    rivit = "".join(
        f"<tr><td>{_e(g['nimi'])} <code>{_e(g['id'])}</code></td>"
        f"<td>{g['lapaisi']}/{g['yhteensa']}</td><td>{g['osuus']} %</td></tr>"
        for g in kooste["persoonat"]
    )
    return (
        "<section class='a50'><div class='a50-otsikko'><b>Persoonakohtainen erittely</b>"
        f"<span class='a50-luku'>{kooste.get('lapaisi') or 0}/{kooste.get('yhteensa') or 0}</span></div>"
        f"<p class='muted'>{_e(VASTUUVAPAUS)}</p>"
        "<table><tr><th>Persoona</th><th>Läpäisi</th><th>Osuus</th></tr>"
        + rivit + "</table></section>"
    )


def yhdista_yhteenvetoon(yhteenveto, kooste):
    data = dict(yhteenveto or {})
    if kooste and kooste.get("persoonat"):
        data["persoonat"] = kooste
    return data


def kuiva_ajo(persoonat):
    esimerkki = "Milloin asiakaspalvelunne on auki?"
    print("Persoonien kuiva-ajo (bottia ei kutsuttu)", flush=True)
    for pid in persoonat:
        print(f"- {pid}: {sovita_kysymys(esimerkki, pid)}", flush=True)
    if llm_kaytossa():
        print("LLM-asetukset löytyivät ympäristöstä. Live-ajossa tyyliä voidaan täydentää.", flush=True)
    else:
        print("LLM-avainta ei ole. Käytetään sääntöpohjaista offline-muunnosta.", flush=True)
    print(VASTUUVAPAUS, flush=True)
