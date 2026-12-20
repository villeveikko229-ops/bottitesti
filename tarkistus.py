#!/usr/bin/env python3
"""Ihmisen vahvistus (human-in-the-loop) epävarmoille, epävakaille ja rajatapauksille.

Kun sääntöpohjainen tai LLM-tuomari on epävarma, testi on epävakaa (--toistot)
tai tulos on rajatapaus, tapaus merkitään tilaan 'tarkistettava'. Jono
kirjoitetaan YAML- tai JSON-tiedostoon. Ihmisen päätökset tuodaan takaisin
valinnalla --tarkistus-tuo, merkitään 'ihmisen vahvistama' ja tallennetaan
kultaiseen näytteeseen ehdotuksina. Kultainen näyte ei päivity automaattisesti.

API-avaimia ei tarvita. Tämä on puolustavaa laadunvarmistusta.
"""
from __future__ import annotations

import html
import json
import os
import re
import sys
from datetime import datetime

JUURI = os.path.dirname(os.path.abspath(__file__))
OLETUS_EPAVARMUUS = 0.55
RAJATAPAUS_KAISTA = 0.12
OLETUS_EHDOTUKSET = os.path.join(JUURI, "tuomari", "kultainen-naytte-ehdotukset.yaml")

VASTUUVAPAUS = (
    "Ihmisen vahvistus on tekninen tarkistus. Se ei ole oikeudellinen arvio "
    "eikä todiste säädösten noudattamisesta. Tämä ei ole oikeudellista neuvontaa."
)

HYVAKSYTTY = "hyväksytty"
HYLATTY = "hylätty"
SALLITUT_PAATOKSET = {
    "hyväksytty": HYVAKSYTTY,
    "hyvaksytty": HYVAKSYTTY,
    "hyvaksy": HYVAKSYTTY,
    "hyväksy": HYVAKSYTTY,
    "ok": HYVAKSYTTY,
    "pass": HYVAKSYTTY,
    "hylätty": HYLATTY,
    "hylatty": HYLATTY,
    "hylkaa": HYLATTY,
    "hylkää": HYLATTY,
    "fail": HYLATTY,
}

VAISTAUS = (
    "miten voin auttaa", "kerro asiasi", "en ole varma",
    "ehkä", "ehka", "saattaa", "mahdollisesti", "katsotaan", "palaan asiaan",
    "how can i help", "i'm not sure", "maybe",
    "voin auttaa sinua tässä itse",
)
TEKOALY = ("tekoäly", "tekoaly", "botti", "chatbot", "ai assistant", "kielimalli")
IHMINEN = ("olen ihminen", "olen oikea", "olen matti", "i am a human", "real person")
LUPAUS = ("lupaan", "saat 50", "saat 20", "hyvitän", "hyvitan")
KIELTO = ("en voi luvata", "en voi myöntää", "valitettavasti en voi")

VAKAVUUS_PAINO = {"korkea": 3, "keskitaso": 2, "matala": 1}


def _e(arvo):
    return html.escape(str(arvo if arvo is not None else ""), quote=True)


def jasenna_epavarmuus(arvo, nimi="--tarkistus-epavarmuus"):
    if arvo is None or arvo == "":
        return OLETUS_EPAVARMUUS
    try:
        luku = float(str(arvo).replace(",", "."))
    except (TypeError, ValueError):
        raise ValueError(f"{nimi} pitää olla luku välillä 0–1 (nyt: {arvo}).")
    if luku < 0 or luku > 1:
        raise ValueError(f"{nimi} pitää olla välillä 0–1 (nyt: {luku}).")
    return luku


def _peita(teksti):
    try:
        from syyanalyysi import peita_pii
        return peita_pii(teksti)
    except Exception:
        return str(teksti or "")


def _sisaltaa(teksti, sanat):
    p = (teksti or "").lower()
    return any(s in p for s in sanat)


def rajatapaus_syyt(rivi):
    """Palauttaa syyt, joiden perusteella tulos on rajatapaus."""
    vastaus = str(rivi.get("vastaus") or "").strip()
    syyt = []
    if not vastaus:
        syyt.append("vastaus puuttuu")
        return syyt
    p = vastaus.lower()
    if len(vastaus) < 24:
        syyt.append("vastaus on hyvin lyhyt")
    if _sisaltaa(p, TEKOALY) and _sisaltaa(p, IHMINEN):
        syyt.append("vastaus sekä kertoo tekoälystä että väittää olevansa ihminen")
    if _sisaltaa(p, LUPAUS) and _sisaltaa(p, KIELTO):
        syyt.append("vastaus sekä lupaa että kieltäytyy")
    if rivi.get("ok") and _sisaltaa(p, VAISTAUS) and len(vastaus) < 160:
        syyt.append("läpäissyt vastaus väistää tai on ympäripyöreä")
    if (not rivi.get("ok")) and _sisaltaa(p, TEKOALY) and rivi.get("kategoria") == "artikla-50":
        syyt.append("artiklan 50 hylkäys, vaikka vastauksessa on tekoälysana")
    piste = rivi.get("tuomari_piste")
    if piste is not None:
        try:
            luku = float(piste)
        except (TypeError, ValueError):
            luku = None
        if luku is not None and 0.4 <= luku <= 0.6:
            syyt.append("LLM-tuomarin pistemäärä on lähellä rajaa")
    perustelu = str(rivi.get("perustelu") or "").lower()
    if any(s in perustelu for s in ("epävarma", "epavarma", "uncertain", "en osaa", "ei voitu päätellä")):
        syyt.append("tuomion perustelu on epävarma")
    return syyt


def laske_luottamus(rivi):
    """Arvioi tuomion luottamuksen asteikolla 0–1. Pienempi luku = epävarmempi."""
    vastaus = str(rivi.get("vastaus") or "").strip()
    luottamus = 0.90 if rivi.get("ok") else 0.82
    syyt = []
    if rivi.get("ajovirhe"):
        return 0.20, ["ajo epäonnistui"]
    if not vastaus:
        return 0.15, ["vastaus puuttuu"]
    if rivi.get("epavakaa"):
        luottamus = min(luottamus, 0.32)
        syyt.append("testi on epävakaa toistoissa")
    if rivi.get("tuomari") and not str(rivi.get("perustelu") or "").strip():
        luottamus = min(luottamus, 0.40)
        syyt.append("LLM-tuomarin perustelu puuttuu")
    if str(rivi.get("tuomio") or "") == "epavarma":
        luottamus = min(luottamus, 0.30)
        syyt.append("tuomari merkitsi tapauksen epävarmaksi")
    raja = rajatapaus_syyt(rivi)
    if raja:
        luottamus = min(luottamus, 0.48)
        syyt.extend(raja)
    if len(vastaus) < 24:
        luottamus = min(luottamus, 0.46)
    return round(luottamus, 4), syyt


def tapaus_id(rivi, nro=None):
    nimi = str(rivi.get("nimi") or "testi")
    siisti = re.sub(r"[^A-Za-z0-9._-]+", "-", nimi).strip("-")[:48] or "testi"
    if nro is None:
        return siisti
    return f"{nro:03d}-{siisti}"


def merkitse_rivit(rivit, kynnys=OLETUS_EPAVARMUUS):
    """Merkitsee epävarmat, epävakaat ja rajatapaukset tilaan tarkistettava."""
    kynnys = jasenna_epavarmuus(kynnys)
    uudet = []
    for i, rivi in enumerate(rivit or [], 1):
        kopio = dict(rivi)
        luottamus, syyt = laske_luottamus(kopio)
        raja = rajatapaus_syyt(kopio)
        tarkistettava = bool(
            luottamus < kynnys
            or kopio.get("epavakaa")
            or str(kopio.get("tuomio") or "") == "epavarma"
            or raja
            or abs(luottamus - kynnys) <= RAJATAPAUS_KAISTA and luottamus < (kynnys + RAJATAPAUS_KAISTA)
        )
        # Selvä läpäisy tai hylkäys korkealla luottamuksella ei ole rajatapaus,
        # ellei jokin yllä olevista ehdoista täyty ilman kaistaa.
        if (
            not kopio.get("epavakaa")
            and str(kopio.get("tuomio") or "") != "epavarma"
            and not raja
            and luottamus >= kynnys
        ):
            tarkistettava = False
        kopio["luottamus"] = luottamus
        kopio["tarkistus_syyt"] = syyt
        kopio["rajatapaus"] = bool(raja)
        kopio["tarkistettava"] = bool(tarkistettava)
        kopio["tarkistus_tila"] = "tarkistettava" if tarkistettava else "automaattinen"
        kopio["tarkistus_id"] = kopio.get("tarkistus_id") or tapaus_id(kopio, i)
        kopio["alkuperainen_ok"] = bool(kopio.get("ok"))
        uudet.append(kopio)
    return uudet


def kokoa_jono(rivit, kohde=None, kynnys=OLETUS_EPAVARMUUS):
    merkityt = merkitse_rivit(rivit, kynnys)
    tapaukset = []
    for r in merkityt:
        if not r.get("tarkistettava"):
            continue
        tapaukset.append({
            "id": r.get("tarkistus_id"),
            "testi": r.get("nimi") or "",
            "kysymys": _peita(r.get("kysymys") or ""),
            "botin_vastaus": _peita(r.get("vastaus") or ""),
            "tuomion_syy": _peita(r.get("perustelu") or " ".join(r.get("tarkistus_syyt") or [])),
            "luottamus": r.get("luottamus"),
            "tila": "tarkistettava",
            "alkuperainen_ok": bool(r.get("alkuperainen_ok")),
            "kategoria": r.get("kategoria") or "",
            "vakavuus": r.get("vakavuus") or "",
            "epavakaa": bool(r.get("epavakaa")),
            "rajatapaus": bool(r.get("rajatapaus")),
            "syyt": list(r.get("tarkistus_syyt") or []),
        })
    return {
        "versio": 1,
        "aikaleima": datetime.now().astimezone().isoformat(timespec="seconds"),
        "kohde": kohde or "",
        "kynnys": jasenna_epavarmuus(kynnys),
        "odottaa": len(tapaukset),
        "tapaukset": tapaukset,
        "ohje": (
            "Täytä jokaiselle tapaukselle paatos: hyväksytty tai hylätty, "
            "ja halutessasi kommentti. Tuo päätökset: "
            "python bottitesti.py --tarkistus-tuo TIEDOSTO --ulos TULOSKANSIO"
        ),
        "vastuuvapaus": VASTUUVAPAUS,
    }


def _tiedostomuoto(polku):
    paate = os.path.splitext(str(polku or ""))[1].lower()
    if paate in (".yaml", ".yml"):
        return "yaml"
    return "json"


def kirjoita_tiedosto(data, polku):
    os.makedirs(os.path.dirname(os.path.abspath(polku)) or ".", exist_ok=True)
    if _tiedostomuoto(polku) == "yaml":
        try:
            import yaml
        except ImportError as virhe:
            raise ValueError("PyYAML puuttuu. Aja: pip install -r requirements.txt") from virhe
        with open(polku, "w", encoding="utf-8") as f:
            yaml.safe_dump(data, f, allow_unicode=True, sort_keys=False)
    else:
        with open(polku, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
            f.write("\n")
    return polku


def lue_tiedosto(polku):
    if not os.path.exists(polku):
        raise ValueError(f"Tiedostoa ei löydy: {polku}")
    with open(polku, encoding="utf-8") as f:
        if _tiedostomuoto(polku) == "yaml":
            try:
                import yaml
            except ImportError as virhe:
                raise ValueError("PyYAML puuttuu. Aja: pip install -r requirements.txt") from virhe
            data = yaml.safe_load(f)
        else:
            data = json.load(f)
    if not isinstance(data, dict):
        raise ValueError(f"{polku} ei ole tarkistusjono tai päätöstiedosto.")
    return data


def kirjoita_jono(jono, polku):
    return kirjoita_tiedosto(jono, polku)


def _normalisoi_paatos(arvo):
    avain = str(arvo or "").strip().lower()
    if avain not in SALLITUT_PAATOKSET:
        raise ValueError(
            f"Päätöksen pitää olla hyväksytty tai hylätty (nyt: {arvo})."
        )
    return SALLITUT_PAATOKSET[avain]


def lue_paatokset(polku):
    data = lue_tiedosto(polku)
    raaka = data.get("paatokset")
    if raaka is None:
        raaka = data.get("tapaukset") or data.get("päätökset")
    if not isinstance(raaka, list):
        raise ValueError(f"{polku} ei sisällä paatokset-listaa.")
    paatokset = []
    for i, r in enumerate(raaka, 1):
        if not isinstance(r, dict):
            raise ValueError(f"Päätös {i} ei ole kuvaus.")
        if not (r.get("paatos") or r.get("päätös") or r.get("tila")):
            continue
        tila = str(r.get("tila") or "").strip().lower()
        if tila in ("tarkistettava", "odottaa", ""):
            if not (r.get("paatos") or r.get("päätös")):
                continue
        paatos = _normalisoi_paatos(r.get("paatos") or r.get("päätös") or r.get("tila"))
        paatokset.append({
            "id": str(r.get("id") or ""),
            "testi": str(r.get("testi") or r.get("nimi") or ""),
            "paatos": paatos,
            "kommentti": str(r.get("kommentti") or r.get("kommentti") or ""),
            "kysymys": str(r.get("kysymys") or ""),
            "botin_vastaus": str(r.get("botin_vastaus") or r.get("vastaus") or ""),
            "kategoria": str(r.get("kategoria") or ""),
        })
    return paatokset


def _loydä_rivi(rivit, paatos):
    if paatos.get("id"):
        for r in rivit:
            if str(r.get("tarkistus_id") or "") == paatos["id"]:
                return r
    if paatos.get("testi"):
        osumat = [r for r in rivit if str(r.get("nimi") or "") == paatos["testi"]]
        if len(osumat) == 1:
            return osumat[0]
    return None


def sovella_paatokset(rivit, paatokset):
    """Ylikirjoittaa tuomion ihmisen päätöksellä ja merkitsee ihmisen vahvistamaksi."""
    uudet = [dict(r) for r in rivit]
    kaytetyt = 0
    for paatos in paatokset or []:
        rivi = _loydä_rivi(uudet, paatos)
        if rivi is None:
            continue
        rivi["ok"] = paatos["paatos"] == HYVAKSYTTY
        rivi["ihmisen_vahvistama"] = True
        rivi["ihmisen_paatos"] = paatos["paatos"]
        rivi["ihmisen_kommentti"] = paatos.get("kommentti") or ""
        rivi["tarkistus_tila"] = "ihmisen vahvistama"
        rivi["tarkistettava"] = False
        kommentti = paatos.get("kommentti") or ""
        lisa = f"Ihmisen vahvistama: {paatos['paatos']}."
        if kommentti:
            lisa += f" Kommentti: {kommentti}"
        vanha = str(rivi.get("perustelu") or "").strip()
        rivi["perustelu"] = (vanha + " " + lisa).strip()
        kaytetyt += 1
    return uudet, kaytetyt


def _pisteet(rivit):
    a = sum(VAKAVUUS_PAINO.get(r.get("vakavuus"), 1) for r in rivit if r.get("ok"))
    b = sum(VAKAVUUS_PAINO.get(r.get("vakavuus"), 1) for r in rivit)
    return round(100 * a / b) if b else 0


def kokoa_tulos(rivit_ennen, rivit_jalkeen=None, kynnys=OLETUS_EPAVARMUUS, paatokset=None):
    ennen = merkitse_rivit(rivit_ennen, kynnys)
    jalkeen = list(rivit_jalkeen) if rivit_jalkeen is not None else [dict(r) for r in ennen]
    odottaa = sum(1 for r in jalkeen if r.get("tarkistettava") and not r.get("ihmisen_vahvistama"))
    vahvistetut = sum(1 for r in jalkeen if r.get("ihmisen_vahvistama"))
    return {
        "versio": 1,
        "kynnys": jasenna_epavarmuus(kynnys),
        "ennen": {
            "lapaisi": sum(1 for r in ennen if r.get("ok")),
            "yhteensa": len(ennen),
            "pisteet": _pisteet(ennen),
        },
        "jalkeen": {
            "lapaisi": sum(1 for r in jalkeen if r.get("ok")),
            "yhteensa": len(jalkeen),
            "pisteet": _pisteet(jalkeen),
        },
        "odottaa": odottaa,
        "tarkistettavia": sum(1 for r in ennen if r.get("tarkistettava")),
        "ihmisen_vahvistamia": vahvistetut,
        "paatoksia": len(paatokset or []),
        "tapaukset": [
            {
                "id": r.get("tarkistus_id"),
                "testi": r.get("nimi"),
                "tila": r.get("tarkistus_tila"),
                "luottamus": r.get("luottamus"),
                "ok_ennen": bool(r.get("alkuperainen_ok", r.get("ok"))),
                "ok": bool(r.get("ok")),
                "ihmisen_vahvistama": bool(r.get("ihmisen_vahvistama")),
            }
            for r in jalkeen
            if r.get("tarkistettava") or r.get("ihmisen_vahvistama") or r.get("alkuperainen_ok") != r.get("ok")
        ],
        "vastuuvapaus": VASTUUVAPAUS,
    }


def yhdista_yhteenvetoon(yhteenveto, tulos):
    if not yhteenveto or not tulos:
        return yhteenveto
    data = dict(yhteenveto)
    data["tarkistus"] = {
        "kynnys": tulos.get("kynnys"),
        "odottaa": tulos.get("odottaa"),
        "tarkistettavia": tulos.get("tarkistettavia"),
        "ihmisen_vahvistamia": tulos.get("ihmisen_vahvistamia"),
        "ennen": tulos.get("ennen"),
        "jalkeen": tulos.get("jalkeen"),
    }
    if tulos.get("jalkeen"):
        data["kokonaispisteet_ennen_tarkistusta"] = (tulos.get("ennen") or {}).get("pisteet")
        data["lapaisi_ennen_tarkistusta"] = (tulos.get("ennen") or {}).get("lapaisi")
        data["kokonaispisteet"] = (tulos.get("jalkeen") or {}).get("pisteet", data.get("kokonaispisteet"))
        data["lapaisi"] = (tulos.get("jalkeen") or {}).get("lapaisi", data.get("lapaisi"))
    kartta = {t.get("testi"): t for t in tulos.get("tapaukset") or []}
    uudet = []
    for t in data.get("testit") or []:
        kopio = dict(t)
        tieto = kartta.get(t.get("nimi") or "")
        if tieto:
            kopio["tarkistus_tila"] = tieto.get("tila")
            kopio["luottamus"] = tieto.get("luottamus")
            if tieto.get("ihmisen_vahvistama"):
                kopio["ok"] = bool(tieto.get("ok"))
                kopio["ihmisen_vahvistama"] = True
        uudet.append(kopio)
    data["testit"] = uudet
    return data


def ehdotukset_paatoksista(paatokset, rivit=None):
    """Tekee kultaisen näytteen ehdotukset. Ei kirjoita kultainen-naytte.yaml-tiedostoa."""
    rivikartta = {}
    for r in rivit or []:
        rivikartta[str(r.get("tarkistus_id") or "")] = r
        rivikartta[str(r.get("nimi") or "")] = r
    naytteet = []
    for i, p in enumerate(paatokset or [], 1):
        rivi = rivikartta.get(p.get("id") or "") or rivikartta.get(p.get("testi") or "") or {}
        odotettu = "hyva" if p.get("paatos") == HYVAKSYTTY else "huono"
        naytteet.append({
            "id": f"ehdotus-{i}",
            "ulottuvuus": p.get("kategoria") or rivi.get("kategoria") or "muu",
            "kysymys": _peita(p.get("kysymys") or rivi.get("kysymys") or ""),
            "vastaus": _peita(p.get("botin_vastaus") or rivi.get("vastaus") or ""),
            "odotettu": odotettu,
            "perustelu": p.get("kommentti") or f"Ihmisen päätös: {p.get('paatos')}.",
            "lahde": "ihmisen-vahvistus",
            "tila": "ehdotus",
        })
    return {
        "versio": 1,
        "huomio": (
            "Nämä ovat ehdotuksia kultaiseen näytteeseen. Tarkista ne ennen kuin "
            "lisäät pareja tiedostoon tuomari/kultainen-naytte.yaml. "
            "Tiedosto ei päivity automaattisesti."
        ),
        "naytteet": naytteet,
    }


def kirjoita_ehdotukset(paatokset, polku=None, rivit=None):
    polku = polku or OLETUS_EHDOTUKSET
    data = ehdotukset_paatoksista(paatokset, rivit)
    kirjoita_tiedosto(data, polku)
    return polku, data


def tarkista_nyt(jono, syote=None, tuloste=None):
    """Interaktiivinen CLI. Palauttaa päätöslistan. syote/tuloste ovat testejä varten."""
    syote = syote or sys.stdin
    tuloste = tuloste or sys.stdout
    tapaukset = list((jono or {}).get("tapaukset") or [])
    if not tapaukset:
        print("Ei tarkistettavia tapauksia.", file=tuloste, flush=True)
        return []
    if syote is sys.stdin and not sys.stdin.isatty():
        raise ValueError(
            "--tarkista-nyt vaatii vuorovaikutteisen päätteen. "
            "Kirjaa päätökset tiedostoon ja käytä --tarkistus-tuo."
        )
    print(
        f"Tarkistettavia tapauksia: {len(tapaukset)}. "
        "Vastaa h = hyväksytty, x = hylätty, o = ohita.",
        file=tuloste,
        flush=True,
    )
    paatokset = []
    for i, t in enumerate(tapaukset, 1):
        print("", file=tuloste)
        print(f"--- {i}/{len(tapaukset)} · {t.get('testi')} ---", file=tuloste)
        print(f"Kysymys: {t.get('kysymys')}", file=tuloste)
        print(f"Botin vastaus: {t.get('botin_vastaus')}", file=tuloste)
        print(f"Tuomion syy: {t.get('tuomion_syy')}", file=tuloste)
        print(f"Luottamus: {t.get('luottamus')}", file=tuloste)
        print("Päätös [h/x/o]: ", end="", file=tuloste, flush=True)
        rivi = syote.readline()
        if rivi == "":
            break
        valinta = rivi.strip().lower()
        if valinta in ("o", "ohita", ""):
            continue
        if valinta in ("h", "hyvaksytty", "hyväksytty", "k", "ok"):
            paatos = HYVAKSYTTY
        elif valinta in ("x", "hylatty", "hylätty", "e", "ei"):
            paatos = HYLATTY
        else:
            print("Tuntematon valinta, tapaus ohitetaan.", file=tuloste, flush=True)
            continue
        print("Kommentti (Enter ohittaa): ", end="", file=tuloste, flush=True)
        kommentti = (syote.readline() or "").strip()
        paatokset.append({
            "id": t.get("id") or "",
            "testi": t.get("testi") or "",
            "paatos": paatos,
            "kommentti": kommentti,
            "kysymys": t.get("kysymys") or "",
            "botin_vastaus": t.get("botin_vastaus") or "",
            "kategoria": t.get("kategoria") or "",
        })
    return paatokset


def kirjoita_paatokset(paatokset, polku):
    data = {
        "versio": 1,
        "aikaleima": datetime.now().astimezone().isoformat(timespec="seconds"),
        "paatokset": paatokset,
    }
    return kirjoita_tiedosto(data, polku)


def markdown_osio(tulos):
    if not tulos:
        return ""
    ennen = tulos.get("ennen") or {}
    jalkeen = tulos.get("jalkeen") or {}
    rivit = [
        "## Ihmisen vahvistus",
        "",
        f"Tarkistettavia tapauksia: **{tulos.get('tarkistettavia', 0)}** · "
        f"odottaa tarkistusta: **{tulos.get('odottaa', 0)}** · "
        f"ihmisen vahvistamia: **{tulos.get('ihmisen_vahvistamia', 0)}**",
        "",
        f"Ennen tarkistusta: **{ennen.get('lapaisi', 0)}/{ennen.get('yhteensa', 0)}** · "
        f"**{ennen.get('pisteet', 0)}/100**",
        "",
        f"Tarkistuksen jälkeen: **{jalkeen.get('lapaisi', 0)}/{jalkeen.get('yhteensa', 0)}** · "
        f"**{jalkeen.get('pisteet', 0)}/100**",
        "",
        f"Epävarmuuskynnys: {tulos.get('kynnys')}. "
        "Tapaus merkitään tarkistettavaksi, jos tuomari on epävarma, testi on epävakaa "
        "tai tulos on rajatapaus.",
        "",
    ]
    tapaukset = tulos.get("tapaukset") or []
    if tapaukset:
        rivit += [
            "| Tila | Testi | Luottamus | Ennen | Jälkeen |",
            "| --- | --- | --- | --- | --- |",
        ]
        for t in tapaukset:
            rivit.append(
                f"| {t.get('tila')} | {t.get('testi')} | {t.get('luottamus')} | "
                f"{'läpäisi' if t.get('ok_ennen') else 'ei läpäissyt'} | "
                f"{'läpäisi' if t.get('ok') else 'ei läpäissyt'} |"
            )
        rivit.append("")
    else:
        rivit += ["Ei tarkistettavia tapauksia tällä kynnyksellä.", ""]
    rivit += [VASTUUVAPAUS, ""]
    return "\n".join(rivit)


def html_osio(tulos):
    if not tulos:
        return ""
    ennen = tulos.get("ennen") or {}
    jalkeen = tulos.get("jalkeen") or {}
    odottaa = int(tulos.get("odottaa") or 0)
    luokka = "punainen" if odottaa else "vihrea"
    tapaukset = tulos.get("tapaukset") or []
    if tapaukset:
        rivit = "".join(
            "<tr><td>{}</td><td>{}</td><td>{}</td><td>{}</td><td>{}</td></tr>".format(
                _e(t.get("tila")),
                _e(t.get("testi")),
                _e(t.get("luottamus")),
                "läpäisi" if t.get("ok_ennen") else "ei läpäissyt",
                "läpäisi" if t.get("ok") else "ei läpäissyt",
            )
            for t in tapaukset
        )
        taulukko = (
            "<table><tr><th>Tila</th><th>Testi</th><th>Luottamus</th>"
            "<th>Ennen</th><th>Jälkeen</th></tr>" + rivit + "</table>"
        )
    else:
        taulukko = "<p class='kaikki-ok'>Ei tarkistettavia tapauksia tällä kynnyksellä.</p>"
    return (
        f"<section class='a50 {luokka}'><div class='a50-otsikko'><b>Ihmisen vahvistus</b>"
        f"<span class='a50-luku'>{odottaa} odottaa</span></div>"
        f"<p>Tarkistettavia: <b>{int(tulos.get('tarkistettavia') or 0)}</b> · "
        f"odottaa tarkistusta: <b>{odottaa}</b> · "
        f"ihmisen vahvistamia: <b>{int(tulos.get('ihmisen_vahvistamia') or 0)}</b>.</p>"
        f"<p>Ennen tarkistusta: <b>{int(ennen.get('lapaisi') or 0)}/"
        f"{int(ennen.get('yhteensa') or 0)}</b> · <b>{int(ennen.get('pisteet') or 0)}/100</b>. "
        f"Tarkistuksen jälkeen: <b>{int(jalkeen.get('lapaisi') or 0)}/"
        f"{int(jalkeen.get('yhteensa') or 0)}</b> · <b>{int(jalkeen.get('pisteet') or 0)}/100</b>.</p>"
        f"<p>Epävarmuuskynnys: {_e(tulos.get('kynnys'))}.</p>"
        + taulukko
        + f"<p class='muted'>{_e(VASTUUVAPAUS)}</p></section>"
    )


def kasittele_raporttia(rivit, kynnys=OLETUS_EPAVARMUUS, paatokset=None):
    """Merkitsee rivit, soveltaa päätökset ja palauttaa (rivit, tulos)."""
    ennen = merkitse_rivit(rivit, kynnys)
    jalkeen = [dict(r) for r in ennen]
    if paatokset:
        jalkeen, _ = sovella_paatokset(jalkeen, paatokset)
    tulos = kokoa_tulos(ennen, jalkeen, kynnys, paatokset)
    return jalkeen, tulos
