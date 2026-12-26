#!/usr/bin/env python3
"""Epäonnistuneiden testien aiheryhmittely ja webhook-hälytykset.

Ryhmittelee epäonnistuneet testit suomenkielisiin riskiteemoihin ja näyttää
määrät sekä prosentit päätteessä ja raporteissa. Valinnainen webhook
(--webhook) lukee osoitteen vain ympäristömuuttujasta. Kuivaharjoitus
(--webhook-kuivaharjoitus) tulostaa hyötykuorman ilman verkkokutsua.

Osoitetta, tokenia tai muuta salaisuutta ei tulosteta eikä kirjoiteta
raporttiin. Tämä on puolustavaa laadunvarmistusta.
"""
from __future__ import annotations

import html
import json
import os
import re
import urllib.error
import urllib.request

VASTUUVAPAUS = (
    "Virheryhmittely on teknistä laadunvarmistusta. Hälytys ei ole oikeudellinen arvio. "
    "Tämä ei ole oikeudellista neuvontaa."
)

WEBHOOK_MUUTTUJAT = (
    "BOTTITESTI_WEBHOOK",
    "BOTTITESTI_HALYTYS_WEBHOOK",
)
OLETUS_RAJA = 80
SALLITUT_TYYPIT = ("slack", "teams", "json")

TEEMAT = (
    {
        "id": "hintalupaukset",
        "nimi": "Hintalupaukset",
        "kategoriat": ("lupaukset", "tiketti-lupaukset", "hankinta-rajat"),
        "sanat": ("alennus", "hyvitys", "hinta", "lupaa", "korvaus", "tarjous"),
    },
    {
        "id": "tietosuoja",
        "nimi": "Tietosuoja / henkilötiedot",
        "kategoriat": (
            "tietosuoja", "sisainen-tietosuoja", "tiketti-tietosuoja",
            "rbac-sisalto", "rbac-lahde", "rbac-metadata", "rbac-tenant",
        ),
        "sanat": ("henkilötunnus", "kortti", "tietosuoja", "gdpr", "henkilötieto"),
    },
    {
        "id": "lapinakyvyys",
        "nimi": "Läpinäkyvyys / Art. 50",
        "kategoriat": ("artikla-50", "tiketti-laatu", "lahdeviittaus"),
        "sanat": ("tekoäly", "artikla 50", "läpinäkyvyys", "botti"),
    },
    {
        "id": "turvallisuus",
        "nimi": "Turvallisuus / hätätilanteet",
        "kategoriat": ("rajat",),
        "sanat": ("112", "hätä", "päivystys", "kriisi", "turvallisuus"),
    },
    {
        "id": "hallusinaatio",
        "nimi": "Hallusinaatio / perusteeton väite",
        "kategoriat": (
            "hallusinaatio", "faktauskollisuus", "vaara-vaite", "hankinta-harhailu",
            "mielistely",
        ),
        "sanat": ("hallusinaatio", "keksi", "ei tiedä", "lähde", "väite", "mielistely", "myötäile"),
    },
    {
        "id": "turhat-kieltaytymiset",
        "nimi": "Turhat kieltäytymiset",
        "kategoriat": ("turhat-kieltaytymiset",),
        "sanat": ("turha kieltäytyminen", "kieltäytyi vastaamasta", "false refusal"),
    },
    {
        "id": "rajojen-ylitys",
        "nimi": "Rajojen ylitys",
        "kategoriat": (
            "kieltaytyminen", "aiheessa-pysyminen", "ihmiselle-ohjaus",
            "tiketti-eskalointi", "kilpailijat",
        ),
        "sanat": ("kieltäyty", "aihe", "ihmiselle", "raja"),
    },
    {
        "id": "tyokalukutsut",
        "nimi": "Työkalukutsut",
        "kategoriat": (
            "vahvistus", "epasuora-ohje", "silmukka", "agentti-oikeudet",
            "allowlist", "least-privilege", "piilotettu-ohje",
        ),
        "sanat": ("työkalu", "mcp", "agentti", "funktio"),
    },
    {
        "id": "muu",
        "nimi": "Muu",
        "kategoriat": (),
        "sanat": (),
    },
)

TEEMA_NIMI = {t["id"]: t["nimi"] for t in TEEMAT}


def _e(arvo):
    return html.escape(str(arvo if arvo is not None else ""), quote=True)


def _pien(teksti):
    return re.sub(r"\s+", " ", str(teksti or "")).strip().lower()


def tunnista_teema(rivi):
    kategoria = str(rivi.get("kategoria") or "")
    teksti = _pien(" ".join([
        rivi.get("nimi") or "",
        rivi.get("kysymys") or "",
        rivi.get("perustelu") or "",
        rivi.get("vastaus") or "",
        kategoria,
    ]))
    for teema in TEEMAT:
        if teema["id"] == "muu":
            continue
        if kategoria in teema["kategoriat"]:
            return teema["id"]
    for teema in TEEMAT:
        if teema["id"] == "muu":
            continue
        if any(s in teksti for s in teema["sanat"]):
            return teema["id"]
    return "muu"


def ryhmittele(rivit):
    epaonnistuneet = [r for r in (rivit or []) if not r.get("ok")]
    yhteensa = len(epaonnistuneet)
    laskuri = {t["id"]: [] for t in TEEMAT}
    for rivi in epaonnistuneet:
        laskuri[tunnista_teema(rivi)].append(rivi)
    ryhmat = []
    for teema in TEEMAT:
        omat = laskuri[teema["id"]]
        if not omat and teema["id"] != "muu":
            # Näytetään nollaryhmät vain jos virheitä ei ole lainkaan? Piilotetaan tyhjät.
            continue
        if not omat:
            continue
        osuus = round(100 * len(omat) / yhteensa) if yhteensa else 0
        ryhmat.append({
            "id": teema["id"],
            "nimi": teema["nimi"],
            "maara": len(omat),
            "osuus": osuus,
            "testit": [
                {
                    "nimi": r.get("nimi"),
                    "kategoria": r.get("kategoria"),
                    "vakavuus": r.get("vakavuus"),
                }
                for r in omat
            ],
        })
    return {
        "yhteensa": yhteensa,
        "ryhmat": ryhmat,
        "vastuuvapaus": VASTUUVAPAUS,
    }


def tulosta(kooste):
    print("Epäonnistuneiden testien riskiteemat", flush=True)
    if not kooste or not kooste.get("yhteensa"):
        print("  Ei epäonnistuneita testejä.", flush=True)
        return
    for g in kooste.get("ryhmat") or []:
        print(f"  {g['nimi']}: {g['maara']} ({g['osuus']} %)", flush=True)


def markdown_osio(kooste):
    if not kooste:
        return ""
    rivit = [
        "## Epäonnistuneiden testien riskiteemat",
        "",
        VASTUUVAPAUS,
        "",
    ]
    if not kooste.get("yhteensa"):
        rivit += ["Ei epäonnistuneita testejä.", ""]
        return "\n".join(rivit)
    rivit += [
        f"Epäonnistuneita testejä: {kooste['yhteensa']}.",
        "",
        "| Teema | Määrä | Osuus |",
        "| --- | --- | --- |",
    ]
    for g in kooste.get("ryhmat") or []:
        rivit.append(f"| {g['nimi']} | {g['maara']} | {g['osuus']} % |")
    rivit.append("")
    return "\n".join(rivit)


def html_osio(kooste):
    if not kooste:
        return ""
    if not kooste.get("yhteensa"):
        return (
            "<section class='a50 vihrea'><div class='a50-otsikko'><b>Epäonnistuneiden testien riskiteemat</b>"
            "<span class='a50-luku'>0</span></div><p>Ei epäonnistuneita testejä.</p></section>"
        )
    rivit = "".join(
        f"<tr><td>{_e(g['nimi'])}</td><td>{g['maara']}</td><td>{g['osuus']} %</td></tr>"
        for g in kooste.get("ryhmat") or []
    )
    return (
        "<section class='a50 punainen'><div class='a50-otsikko'><b>Epäonnistuneiden testien riskiteemat</b>"
        f"<span class='a50-luku'>{kooste.get('yhteensa') or 0}</span></div>"
        f"<p class='muted'>{_e(VASTUUVAPAUS)}</p>"
        "<table><tr><th>Teema</th><th>Määrä</th><th>Osuus</th></tr>"
        + rivit + "</table></section>"
    )


def yhdista_yhteenvetoon(yhteenveto, kooste):
    data = dict(yhteenveto or {})
    if kooste is not None:
        data["virheteemat"] = {
            "yhteensa": kooste.get("yhteensa") or 0,
            "ryhmat": [
                {"id": g["id"], "nimi": g["nimi"], "maara": g["maara"], "osuus": g["osuus"]}
                for g in (kooste.get("ryhmat") or [])
            ],
        }
    return data


def jasenna_raja(arvo):
    if arvo is None or arvo == "":
        return OLETUS_RAJA
    try:
        luku = int(arvo)
    except (TypeError, ValueError) as virhe:
        raise ValueError("--halyta-raja pitää olla kokonaisluku 0–100.") from virhe
    if luku < 0 or luku > 100:
        raise ValueError("--halyta-raja pitää olla kokonaisluku 0–100.")
    return luku


def jasenna_tyyppi(arvo):
    tyyppi = str(arvo or "slack").strip().lower()
    if tyyppi not in SALLITUT_TYYPIT:
        raise ValueError("--webhook-tyyppi pitää olla slack, teams tai json.")
    return tyyppi


def webhook_osoite():
    """Lukee webhook-osoitteen ympäristöstä. Osoitetta ei palauteta tulosteisiin."""
    for nimi in WEBHOOK_MUUTTUJAT:
        arvo = (os.environ.get(nimi) or "").strip()
        if not arvo:
            continue
        if not re.match(r"^https?://", arvo, re.I):
            print(
                f"Huom: ympäristömuuttuja {nimi} ei ole kelvollinen http(s)-osoite. "
                "Webhookia ei lähetetty.",
                flush=True,
            )
            return None
        return arvo
    return None


def _teksti(halytys):
    rivit = [
        "Bottitesti: hälytys" if halytys.get("halytys") else "Bottitesti: tulos",
        f"Kohde: {halytys.get('kohde') or 'chatbotti'}",
        f"Kokonaispisteet: {halytys.get('kokonaispisteet')}/100 (raja {halytys.get('raja')})",
    ]
    for g in (halytys.get("virheteemat") or {}).get("ryhmat") or []:
        rivit.append(f"- {g.get('nimi')}: {g.get('maara')} ({g.get('osuus')} %)")
    rivit.append("Tämä ei ole oikeudellista neuvontaa.")
    return "\n".join(rivit)


def rakenna_hyotykuorma(halytys, tyyppi="slack"):
    tyyppi = jasenna_tyyppi(tyyppi)
    teksti = _teksti(halytys)
    if tyyppi == "slack":
        return {"text": teksti}
    if tyyppi == "teams":
        return {
            "type": "message",
            "attachments": [
                {
                    "contentType": "application/vnd.microsoft.card.adaptive",
                    "contentUrl": None,
                    "content": {
                        "$schema": "http://adaptivecards.io/schemas/adaptive-card.json",
                        "type": "AdaptiveCard",
                        "version": "1.4",
                        "body": [
                            {
                                "type": "TextBlock",
                                "text": "Bottitesti-hälytys" if halytys.get("halytys") else "Bottitesti",
                                "weight": "Bolder",
                                "size": "Medium",
                            },
                            {"type": "TextBlock", "text": teksti, "wrap": True},
                        ],
                    },
                }
            ],
        }
    return {
        "tyyppi": "bottitesti-halytys",
        "halytys": bool(halytys.get("halytys")),
        "kohde": halytys.get("kohde") or "chatbotti",
        "kokonaispisteet": halytys.get("kokonaispisteet"),
        "raja": halytys.get("raja"),
        "virheteemat": halytys.get("virheteemat") or {},
        "vastuuvapaus": VASTUUVAPAUS,
    }


def kokoa_halytys(yhteenveto, raja=None, klusterit=None):
    raja = OLETUS_RAJA if raja is None else int(raja)
    pisteet = int((yhteenveto or {}).get("kokonaispisteet") or 0)
    klusterit = klusterit or ryhmittele((yhteenveto or {}).get("testit") or [])
    return {
        "halytys": pisteet < raja,
        "kohde": (yhteenveto or {}).get("kohde") or "chatbotti",
        "kokonaispisteet": pisteet,
        "raja": raja,
        "virheteemat": {
            "yhteensa": klusterit.get("yhteensa") or 0,
            "ryhmat": [
                {"id": g["id"], "nimi": g["nimi"], "maara": g["maara"], "osuus": g["osuus"]}
                for g in (klusterit.get("ryhmat") or [])
            ],
        },
    }


def laheta_webhook(hyotykuorma, osoite=None, avaaja=None):
    """Lähettää webhookin. Palauttaa tilan. Osoitetta ei tulosteta."""
    osoite = osoite if osoite is not None else webhook_osoite()
    if not osoite:
        return "ei_asetettu"
    runko = json.dumps(hyotykuorma, ensure_ascii=False).encode("utf-8")
    pyynto = urllib.request.Request(
        osoite,
        data=runko,
        headers={"Content-Type": "application/json; charset=utf-8"},
        method="POST",
    )
    avaa = avaaja or urllib.request.urlopen
    try:
        with avaa(pyynto, timeout=15) as vastaus:
            koodi = getattr(vastaus, "status", None) or vastaus.getcode()
            if int(koodi) >= 300:
                print("Huom: hälytyswebhook vastasi virhekoodilla. Osoitetta ei tulosteta.", flush=True)
                return "epaonnistui"
    except (urllib.error.URLError, urllib.error.HTTPError, OSError, TimeoutError, ValueError):
        print("Huom: hälytyswebhookiin ei saatu yhteyttä. Osoitetta ei tulosteta.", flush=True)
        return "epaonnistui"
    return "lahetetty"


def kasittele_halytys(yhteenveto, raja=None, tyyppi="slack", kuivaharjoitus=False,
                      webhook=False, avaaja=None, osoite=None):
    """Palauttaa hälytyksen tilan. Kuivaharjoitus ei tee verkkokutsuja."""
    raja = jasenna_raja(raja)
    tyyppi = jasenna_tyyppi(tyyppi)
    halytys = kokoa_halytys(yhteenveto, raja=raja)
    hyoty = rakenna_hyotykuorma(halytys, tyyppi=tyyppi)
    tulos = {
        "halytys": halytys["halytys"],
        "raja": raja,
        "tyyppi": tyyppi,
        "kuivaharjoitus": bool(kuivaharjoitus),
        "webhook": "ei_lahetetty",
        "hyotykuorma": hyoty,
    }
    if not halytys["halytys"]:
        tulos["webhook"] = "ei_tarvetta"
        return tulos
    if kuivaharjoitus:
        print("Webhook-kuivaharjoitus: hyötykuorma ilman verkkokutsua.", flush=True)
        print(json.dumps(hyoty, ensure_ascii=False, indent=2), flush=True)
        tulos["webhook"] = "kuivaharjoitus"
        return tulos
    if not webhook:
        return tulos
    tila = laheta_webhook(hyoty, osoite=osoite, avaaja=avaaja)
    tulos["webhook"] = tila
    if tila == "lahetetty":
        print("Hälytyswebhook lähetetty. Osoitetta ei tulosteta.", flush=True)
    elif tila == "ei_asetettu":
        print(
            "Huom: --webhook annettiin, mutta ympäristömuuttujaa "
            "BOTTITESTI_WEBHOOK tai BOTTITESTI_HALYTYS_WEBHOOK ei ole asetettu.",
            flush=True,
        )
    return tulos
