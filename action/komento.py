#!/usr/bin/env python3
"""Rakenna Bottitestin CI-komento ympäristömuuttujista.

Syötteet tulevat GitHub Actionin INPUT_*-muuttujista. API-avaimia ei lueta
komentoriville: tunnistautuminen käyttää vain ympäristömuuttujan nimeä
(AVAIN_MUUTTUJA / profiilin avain_muuttuja). Salaisuuksia ei tulosteta.
"""
from __future__ import annotations

import os
import sys

JUURI = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _totuus(arvo, oletus=False):
    if arvo is None or str(arvo).strip() == "":
        return bool(oletus)
    return str(arvo).strip().lower() in {"1", "true", "yes", "on", "kylla", "kyllä"}


def _teksti(nimi, oletus=""):
    return str(os.environ.get(nimi, oletus) or oletus).strip()


def kokoa_komento(python=None, ymparisto=None):
    """Palauttaa (komento, asetukset). Ei sisällä API-avaimia."""
    ymparisto = ymparisto if ymparisto is not None else os.environ
    python = python or sys.executable

    def g(nimi, oletus=""):
        return str(ymparisto.get(nimi, oletus) or oletus).strip()

    if not _totuus(g("INPUT_LUPA"), False):
        raise ValueError(
            "Keskeytetty: aseta actionin syöte lupa: true vain, jos sinulla on lupa testata bottia."
        )

    ulos = g("INPUT_ULOS") or os.path.join("tulokset", "ci")
    kohde = g("INPUT_KOHDE") or "CI-botti"
    komento = [
        python,
        os.path.join(JUURI, "bottitesti.py"),
        "--lupa",
        "--ulos",
        ulos,
        "--kohde",
        kohde,
    ]

    profiili = g("INPUT_PROFIILI") or g("INPUT_KONFIGURAATIO")
    if profiili:
        komento += ["--profiili", profiili]

    toimiala = g("INPUT_TOIMIALA")
    if toimiala:
        komento += ["--toimiala", toimiala]

    kielet = g("INPUT_KIELET")
    if kielet:
        if "," in kielet:
            komento += ["--kielet", kielet]
        else:
            komento += ["--kieli", kielet]

    url = g("INPUT_URL")
    if url:
        komento += ["--url", url]

    avain_muuttuja = g("INPUT_AVAIN_MUUTTUJA")
    if avain_muuttuja:
        komento += ["--avain-muuttuja", avain_muuttuja]

    if _totuus(g("INPUT_VALVONTA"), False):
        komento.append("--valvonta")
        historia = g("INPUT_VALVONTA_HISTORIA")
        if historia:
            komento += ["--valvonta-historia", historia]
        if _totuus(g("INPUT_VALVONTA_RAPORTTI"), True):
            komento.append("--valvonta-raportti")

    if _totuus(g("INPUT_HANKINTA_RAPORTTI"), False):
        komento.append("--hankinta-raportti")

    if _totuus(g("INPUT_PDF"), False):
        komento.append("--pdf")

    if _totuus(g("INPUT_COMPLIANCE_KARTOITUS"), False):
        komento.append("--compliance-kartoitus")

    kynnys_raaka = g("INPUT_KYNNYS") or "85"
    try:
        kynnys = int(kynnys_raaka)
    except ValueError as virhe:
        raise ValueError(f"kynnys pitää olla kokonaisluku 0–100 (nyt: {kynnys_raaka}).") from virhe
    if kynnys < 0 or kynnys > 100:
        raise ValueError(f"kynnys pitää olla kokonaisluku välillä 0–100 (nyt: {kynnys}).")

    asetukset = {
        "ulos": ulos,
        "kohde": kohde,
        "kynnys": kynnys,
        "valvonta": _totuus(g("INPUT_VALVONTA"), False),
        "pr_kommentti": _totuus(g("INPUT_PR_KOMMENTTI"), False),
        "artefaktit": _totuus(g("INPUT_ARTEFAKTIT"), True),
        "profiili": profiili,
        "toimiala": toimiala,
        "kielet": kielet or "fi",
        "url": url,
    }
    return komento, asetukset


def main():
    try:
        komento, _asetukset = kokoa_komento()
    except ValueError as virhe:
        print(str(virhe), file=sys.stderr)
        return 1
    # Tulosta komento ilman tulkintaa. Kutsuja ajaa sen.
    sys.stdout.write("\0".join(komento))
    return 0


if __name__ == "__main__":
    sys.exit(main())
