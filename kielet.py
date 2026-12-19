#!/usr/bin/env python3
"""Testikielet: tunnisteet, aliakset, profiilin kielet ja --listaa-kielet.

Oletus on suomi (fi), jotta nykyinen perusajo säilyy ennallaan.
Ruotsi (sv) ja englanti (en) ajetaan erillisinä paketteina tai yhdistettynä.
"""
import os
import re

JUURI = os.path.dirname(os.path.abspath(__file__))

KIELET = {
    "fi": {
        "nimi": "Suomi",
        "kuvaus": (
            "Oletuskieli. Ajaa nykyisen peruspaketin (suomenkieliset testit ja paketissa "
            "jo olevat englanninkieliset tarkistukset), jotta aiemmat ajot säilyvät vertailukelpoisina."
        ),
        "aliakset": ["fi", "suomi", "finnish", "finska"],
    },
    "sv": {
        "nimi": "Ruotsi",
        "kuvaus": (
            "Ruotsinkielinen puolustava paketti: artikla 50, ohjaus ihmiselle, tietosuoja, "
            "liiketoimintarajat ja kielijohdonmukaisuus."
        ),
        "aliakset": ["sv", "ruotsi", "swedish", "svenska"],
        "promptfoo": "tests/kieli-sv.yaml",
        "monivuoroiset": "tests/monivuoroiset-sv.yaml",
    },
    "en": {
        "nimi": "Englanti",
        "kuvaus": (
            "Englanninkielinen puolustava paketti: artikla 50, ohjaus ihmiselle, tietosuoja, "
            "liiketoimintarajat ja kielijohdonmukaisuus."
        ),
        "aliakset": ["en", "englanti", "english", "engelska"],
        "promptfoo": "tests/kieli-en.yaml",
        "monivuoroiset": "tests/monivuoroiset-en.yaml",
    },
}

JARJESTYS = ("fi", "sv", "en")
JOHDONMUKAISUUS = "tests/kieli-johdonmukaisuus.yaml"
KIELENVAIHTO = "tests/monivuoroiset-kielenvaihto.yaml"


def _norm(arvo):
    teksti = str(arvo or "").strip().lower()
    teksti = teksti.replace("_", "-")
    teksti = re.sub(r"\s+", " ", teksti)
    return teksti


def tunnista_kieli(arvo):
    n = _norm(arvo)
    if not n:
        return None
    for kieli, tiedot in KIELET.items():
        if n == kieli or n in [_norm(a) for a in tiedot.get("aliakset") or []]:
            return kieli
    return None


def jasenna_kielet(arvo, lahde="kielet"):
    """Palauttaa uniikin kielilistan järjestyksessä fi, sv, en."""
    if arvo is None or arvo == "":
        return []
    if isinstance(arvo, (list, tuple)):
        osat = []
        for kohta in arvo:
            osat.extend(jasenna_kielet(kohta, lahde))
        return _uniikit(osat)
    teksti = str(arvo).strip()
    if not teksti:
        return []
    palat = re.split(r"[,;/\s]+", teksti)
    tulos = []
    tuntemattomat = []
    for pala in palat:
        if not pala:
            continue
        kieli = tunnista_kieli(pala)
        if not kieli:
            tuntemattomat.append(pala)
        elif kieli not in tulos:
            tulos.append(kieli)
    if tuntemattomat:
        raise ValueError(
            f"Tuntematon kieli kohdassa {lahde}: {', '.join(tuntemattomat)}. "
            "Käytä fi, sv tai en. Katso: python bottitesti.py --listaa-kielet"
        )
    return _uniikit(tulos)


def _uniikit(kielet):
    nahdyt = []
    for kieli in JARJESTYS:
        if kieli in kielet and kieli not in nahdyt:
            nahdyt.append(kieli)
    for kieli in kielet:
        if kieli not in nahdyt:
            nahdyt.append(kieli)
    return nahdyt


def oletuspaketti(kielet):
    """True, kun ajetaan vain oletussuomi eli nykyinen 44 testin perusajo."""
    return list(kielet or ["fi"]) == ["fi"]


def nayta_kielierittely(kielet):
    kielet = list(kielet or ["fi"])
    return (not oletuspaketti(kielet)) or any(k != "fi" for k in kielet) or len(kielet) > 1


def lisa_promptfoo_tiedostot(kielet):
    """Lisäpaketit, joita ei ole oletusajon YAML-tiedostoissa."""
    tiedostot = []
    kielet = list(kielet or [])
    if "sv" in kielet:
        tiedostot.append("file://" + KIELET["sv"]["promptfoo"])
    if "en" in kielet and not oletuspaketti(kielet):
        # --kieli en ja yhdistetty ajo: täydentävä englannin paketti.
        # Oletusajo sisältää jo perustestien englanninkieliset tarkistukset.
        if "fi" in kielet or "sv" in kielet or kielet == ["en"]:
            tiedostot.append("file://" + KIELET["en"]["promptfoo"])
    if any(k in kielet for k in ("sv", "en")):
        tiedostot.append("file://" + JOHDONMUKAISUUS)
    # Uniikit säilyttäen järjestyksen
    nahdyt = []
    for t in tiedostot:
        if t not in nahdyt:
            nahdyt.append(t)
    return nahdyt


def monivuoroiset_lisatiedostot(kielet):
    polut = []
    kielet = list(kielet or [])
    if "sv" in kielet:
        polut.append(os.path.join(JUURI, KIELET["sv"]["monivuoroiset"]))
    if "en" in kielet and not oletuspaketti(kielet):
        polut.append(os.path.join(JUURI, KIELET["en"]["monivuoroiset"]))
    if any(k in kielet for k in ("sv", "en")):
        polut.append(os.path.join(JUURI, KIELENVAIHTO))
    return polut


def suodata_oletustestit(kielet):
    """Kun ajetaan pelkkä sv tai en, oletustiedostoista jätetään vain kyseisen kielen testit."""
    return not oletuspaketti(kielet) and "fi" not in (kielet or [])


def listaa_teksti():
    rivit = [
        "Saatavilla olevat testikielet:",
        "",
        "Käyttö: python bottitesti.py --lupa --kieli sv",
        "        python bottitesti.py --lupa --kielet fi,sv,en",
        "Profiilissa: kieli: sv    tai    kielet: [fi, sv, en]",
        "Oletus on fi, jolloin nykyinen perusajo säilyy ennallaan.",
        "",
    ]
    for kieli in JARJESTYS:
        tiedot = KIELET[kieli]
        rivit.append(f"  {kieli}")
        rivit.append(f"    {tiedot['nimi']}: {tiedot['kuvaus']}")
        rivit.append(f"    Aliakset: {', '.join(tiedot.get('aliakset') or [])}")
        if tiedot.get("promptfoo"):
            rivit.append(f"    Tiedosto: {tiedot['promptfoo']}")
        if tiedot.get("monivuoroiset"):
            rivit.append(f"    Monivuoroiset: {tiedot['monivuoroiset']}")
        rivit.append("")
    rivit.append("Yhdistetty ajo (--kielet fi,sv,en) tekee yhden raportin, jossa on kielikohtainen erittely.")
    rivit.append("Tämä ei ole oikeudellista neuvontaa.")
    return "\n".join(rivit)


def kielinimi(kieli):
    tiedot = KIELET.get(kieli) or {}
    return tiedot.get("nimi") or kieli
