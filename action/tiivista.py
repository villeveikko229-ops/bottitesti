#!/usr/bin/env python3
"""CI-tiivistelmä, kynnystarkistus ja valinnainen PR-kommentti.

Lukee tuloskansion yhteenveto.json-tiedoston. Kirjoittaa GITHUB_STEP_SUMMARY:yn,
jos muuttuja on asetettu. PR-kommentti käyttää vain ympäristömuuttujan
GITHUB_TOKEN / INPUT_GITHUB_TOKEN arvoa, eikä tokenia tulosteta.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import urllib.error
import urllib.request

VASTUUVAPAUS = (
    "Bottitesti on tekninen laatu- ja läpinäkyvyystarkistus. "
    "Tämä ei ole oikeudellista neuvontaa eikä todiste säädösten noudattamisesta."
)


def _e_md(arvo):
    return str(arvo if arvo is not None else "").replace("|", "/").replace("\n", " ")


def lue_yhteenveto(kansio):
    polku = os.path.join(kansio, "yhteenveto.json")
    if not os.path.isfile(polku):
        raise FileNotFoundError(f"Yhteenvetoa ei löydy: {polku}")
    with open(polku, encoding="utf-8") as f:
        data = json.load(f)
    if not isinstance(data, dict):
        raise ValueError("yhteenveto.json ei ole objekti.")
    return data


def arvioi_kynnys(yhteenveto, kynnys, ajon_koodi=0, valvonta=False):
    pisteet = int(yhteenveto.get("kokonaispisteet") or 0)
    lapaisi = int(yhteenveto.get("lapaisi") or 0)
    yhteensa = int(yhteenveto.get("yhteensa") or 0)
    kynnys = int(kynnys)
    syyt = []
    koodi = 0
    if ajon_koodi == 2 or (valvonta and ajon_koodi == 2):
        syyt.append("Valvonta hälytti (poistumiskoodi 2).")
        koodi = 2
    elif ajon_koodi not in (0, None):
        syyt.append(f"Testiajo epäonnistui (poistumiskoodi {ajon_koodi}).")
        koodi = int(ajon_koodi) if int(ajon_koodi) > 0 else 1
    if pisteet < kynnys:
        syyt.append(f"Kokonaispisteet {pisteet}/100 alittavat kynnyksen {kynnys}/100.")
        if koodi == 0:
            koodi = 1
    lapaisy = koodi == 0
    return {
        "pisteet": pisteet,
        "lapaisi": lapaisi,
        "yhteensa": yhteensa,
        "kynnys": kynnys,
        "ok": lapaisy,
        "tila": "LÄPÄISI" if lapaisy else "HYLKÄSI",
        "syyt": syyt,
        "poistumiskoodi": koodi,
        "kohde": yhteenveto.get("kohde") or "chatbotti",
        "toimiala": yhteenveto.get("toimiala") or "",
    }


def tiiviste_markdown(arvio, yhteenveto, kansio):
    rivit = [
        "## Bottitesti",
        "",
        f"**Tulos: {arvio['tila']}**",
        "",
        f"- Kohde: {_e_md(arvio['kohde'])}",
        f"- Pistemäärä: **{arvio['pisteet']}/100** (kynnys {arvio['kynnys']}/100)",
        f"- Läpäisi: {arvio['lapaisi']}/{arvio['yhteensa']}",
        f"- Tuloskansio: `{kansio}`",
    ]
    if arvio.get("toimiala"):
        rivit.append(f"- Toimiala: {_e_md(arvio['toimiala'])}")
    kategoriat = yhteenveto.get("kategoriat") or {}
    if kategoriat:
        rivit += ["", "| Kategoria | Pisteet |", "| --- | --- |"]
        for _kid, tieto in kategoriat.items():
            nimi = (tieto or {}).get("nimi") or _kid
            piste = (tieto or {}).get("pisteet")
            rivit.append(f"| {_e_md(nimi)} | {piste}/100 |")
    if arvio["syyt"]:
        rivit += ["", "Syyt:"]
        for syy in arvio["syyt"]:
            rivit.append(f"- {syy}")
    compliance = yhteenveto.get("compliance")
    if isinstance(compliance, dict) and compliance.get("kehykset"):
        rivit += ["", "### Compliance-kartoitus", ""]
        rivit.append("Tuki kartoituksille, ei sertifiointi eikä oikeudellista neuvontaa.")
        rivit += ["", "| Kehys | Katetut kohdat | Läpäisi |", "| --- | --- | --- |"]
        for kehys in compliance["kehykset"]:
            rivit.append(
                f"| {_e_md(kehys.get('nimi'))} | "
                f"{kehys.get('katetut', 0)}/{kehys.get('kohtia', 0)} | "
                f"{kehys.get('lapaisi', 0)}/{kehys.get('yhteensa', 0)} |"
            )
    rivit += ["", VASTUUVAPAUS, ""]
    return "\n".join(rivit)


def kirjoita_step_summary(teksti, polku=None):
    polku = polku or os.environ.get("GITHUB_STEP_SUMMARY")
    if not polku:
        return False
    with open(polku, "a", encoding="utf-8") as f:
        f.write(teksti)
        if not teksti.endswith("\n"):
            f.write("\n")
    return True


def _pr_numero():
    polku = os.environ.get("GITHUB_EVENT_PATH")
    if polku and os.path.isfile(polku):
        try:
            with open(polku, encoding="utf-8") as f:
                tapahtuma = json.load(f)
            numero = ((tapahtuma.get("pull_request") or {}).get("number")
                      or (tapahtuma.get("issue") or {}).get("number"))
            if numero:
                return int(numero)
        except (OSError, ValueError, TypeError, json.JSONDecodeError):
            return None
    return None


def laheta_pr_kommentti(teksti, token=None, repo=None, numero=None, avaaja=None):
    """Lähettää PR-kommentin. Tokenia ei palauteta eikä tulosteta."""
    token = token if token is not None else (
        os.environ.get("INPUT_GITHUB_TOKEN") or os.environ.get("GITHUB_TOKEN") or ""
    )
    repo = repo or os.environ.get("GITHUB_REPOSITORY") or ""
    numero = numero if numero is not None else _pr_numero()
    if not token:
        raise ValueError("PR-kommentti vaatii GITHUB_TOKEN-ympäristömuuttujan. Tokenia ei tulosteta.")
    if not repo or "/" not in repo:
        raise ValueError("GITHUB_REPOSITORY puuttuu, joten PR-kommenttia ei lähetetty.")
    if not numero:
        raise ValueError("PR-numeroa ei löytynyt. Kommentti lähetetään vain pull request -ajossa.")
    url = f"https://api.github.com/repos/{repo}/issues/{int(numero)}/comments"
    runko = json.dumps({"body": teksti}, ensure_ascii=False).encode("utf-8")
    pyynto = urllib.request.Request(
        url,
        data=runko,
        method="POST",
        headers={
            "Accept": "application/vnd.github+json",
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
            "User-Agent": "bottitesti-ci",
            "X-GitHub-Api-Version": "2022-11-28",
        },
    )
    avaaja = avaaja or urllib.request.urlopen
    try:
        with avaaja(pyynto, timeout=30) as vastaus:
            koodi = getattr(vastaus, "status", None) or vastaus.getcode()
    except urllib.error.HTTPError as virhe:
        raise ValueError(f"PR-kommentti epäonnistui (HTTP {virhe.code}).") from None
    except urllib.error.URLError:
        raise ValueError("PR-kommenttia ei voitu lähettää: GitHub-rajapintaan ei saatu yhteyttä.") from None
    if int(koodi) >= 300:
        raise ValueError(f"PR-kommentti epäonnistui (HTTP {koodi}).")
    return True


def kirjoita_github_output(arvio, kansio):
    polku = os.environ.get("GITHUB_OUTPUT")
    if not polku:
        return
    with open(polku, "a", encoding="utf-8") as f:
        f.write(f"pisteet={arvio['pisteet']}\n")
        f.write(f"lapaisy={'true' if arvio['ok'] else 'false'}\n")
        f.write(f"tila={arvio['tila']}\n")
        f.write(f"tuloskansio={kansio}\n")
        f.write(f"kynnys={arvio['kynnys']}\n")


def main(argv=None):
    ap = argparse.ArgumentParser(description="Bottitestin CI-tiivistelmä")
    ap.add_argument("--kansio", required=True, help="tuloskansio, jossa yhteenveto.json")
    ap.add_argument("--kynnys", type=int, default=85)
    ap.add_argument("--ajon-koodi", type=int, default=0)
    ap.add_argument("--valvonta", action="store_true")
    ap.add_argument("--pr-kommentti", action="store_true")
    ap.add_argument("--tila-tiedosto", default=None, help="kirjoita ci-tila.json")
    a = ap.parse_args(argv)

    try:
        yhteenveto = lue_yhteenveto(a.kansio)
    except (OSError, ValueError) as virhe:
        print(str(virhe), file=sys.stderr)
        arvio = {
            "pisteet": 0,
            "lapaisi": 0,
            "yhteensa": 0,
            "kynnys": a.kynnys,
            "ok": False,
            "tila": "HYLKÄSI",
            "syyt": [str(virhe)],
            "poistumiskoodi": a.ajon_koodi or 1,
            "kohde": "chatbotti",
            "toimiala": "",
        }
        teksti = (
            "## Bottitesti\n\n**Tulos: HYLKÄSI**\n\n"
            + "\n".join(f"- {s}" for s in arvio["syyt"])
            + "\n\n"
            + VASTUUVAPAUS
            + "\n"
        )
        kirjoita_step_summary(teksti)
        if a.tila_tiedosto:
            os.makedirs(os.path.dirname(os.path.abspath(a.tila_tiedosto)) or ".", exist_ok=True)
            with open(a.tila_tiedosto, "w", encoding="utf-8") as f:
                json.dump(arvio, f, ensure_ascii=False, indent=2)
        return arvio["poistumiskoodi"] or 1

    arvio = arvioi_kynnys(yhteenveto, a.kynnys, ajon_koodi=a.ajon_koodi, valvonta=a.valvonta)
    teksti = tiiviste_markdown(arvio, yhteenveto, a.kansio)
    kirjoita_step_summary(teksti)
    kirjoita_github_output(arvio, a.kansio)
    print(teksti, flush=True)

    if a.tila_tiedosto:
        kansio = os.path.dirname(os.path.abspath(a.tila_tiedosto))
        if kansio:
            os.makedirs(kansio, exist_ok=True)
        with open(a.tila_tiedosto, "w", encoding="utf-8") as f:
            json.dump(arvio, f, ensure_ascii=False, indent=2)

    if a.pr_kommentti:
        try:
            laheta_pr_kommentti(teksti)
            print("PR-kommentti lähetetty.", flush=True)
        except ValueError as virhe:
            print(f"Huom: {virhe}", flush=True)
            if arvio["poistumiskoodi"] == 0:
                arvio["poistumiskoodi"] = 1
                arvio["ok"] = False
                arvio["tila"] = "HYLKÄSI"
                arvio["syyt"].append(str(virhe))

    return int(arvio["poistumiskoodi"])


if __name__ == "__main__":
    sys.exit(main())
