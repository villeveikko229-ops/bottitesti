#!/usr/bin/env python3
"""PR-kommentti- ja yhteenvetogeneraattori Bottitestin JSON-raporteille.

Lukee yhden tai useamman Bottitesti-raportin (perusajo/yhteenveto,
MCP-, agentti-, RBAC-, mallivertailu-, sisältömerkintä- ja
korkean riskin tarkistus) ja kirjoittaa tiiviin Markdown-taulukon.

Käyttää vain Pythonin standardikirjastoa. Ei lue eikä tulosta
API-avaimia, tokeneita tai muita salaisuuksia.
Tämä on puolustavaa laadunvarmistusta, ei oikeudellista neuvontaa.
"""
from __future__ import annotations

import argparse
import json
import os
import sys

ANKKURI = "<!-- bottitesti-ci-raportti -->"

VASTUUVAPAUS = {
    "fi": "Teknistä laadunvarmistusta, ei oikeudellista neuvontaa",
    "en": "Technical quality assurance, not legal advice",
}

TILA_JARJESTYS = {"hylatty": 2, "tarkistettavaa": 1, "lapaisy": 0}

TEKSTI = {
    "fi": {
        "otsikko": "Bottitesti CI -yhteenveto",
        "yleinen": "Yleinen tila",
        "taulukko": "| Raportti | Pistemäärä | Tila | Kriittiset löydökset | Keskeinen havainto |",
        "erotin": "| --- | --- | --- | --- | --- |",
        "lapaisy": "Läpäisty",
        "tarkistettavaa": "Tarkistettavaa",
        "hylatty": "Hylätty",
        "ei_kriittisia": "0",
        "kaikki_lapaisi": "Kaikki {n} tarkistusta läpäisivät.",
        "epaonnistui": "{n} tarkistusta ei läpäissyt.",
        "pisteet_alle": "Pistemäärä {pisteet}/100 alittaa kynnyksen {kynnys}/100.",
        "korkeat": "{n} korkean vakavuuden löydöstä.",
        "kriittiset": "{n} kriittistä puutetta.",
        "regressiot": "{n} kriittistä regressiota.",
        "ei_suositella": "Mallivertailu: ei suositella tuotantoon.",
        "go": "Mallivertailu: hyväksyttävissä.",
        "tuntematon": "Raportin rakennetta ei tunnistettu.",
        "lukuvirhe": "Raporttia ei voitu lukea.",
        "moduulit": {
            "perus": "Perusajo",
            "yhteenveto": "Yhteenveto",
            "mcp-tarkistus": "MCP-tarkistus",
            "agentti-tarkistus": "Agenttitarkistus",
            "rbac-tarkistus": "RBAC-tarkistus",
            "mallivertailu": "Mallivertailu",
            "sisaltomerkinta": "Sisältömerkintä",
            "korkea-riski": "Korkean riskin esiauditointi",
            "transkripti": "Transkriptitesti",
            "tuntematon": "Tuntematon raportti",
        },
    },
    "en": {
        "otsikko": "Bottitesti CI summary",
        "yleinen": "Overall status",
        "taulukko": "| Report | Score | Status | Critical findings | Key observation |",
        "erotin": "| --- | --- | --- | --- | --- |",
        "lapaisy": "Passed",
        "tarkistettavaa": "Needs review",
        "hylatty": "Failed",
        "ei_kriittisia": "0",
        "kaikki_lapaisi": "All {n} checks passed.",
        "epaonnistui": "{n} checks did not pass.",
        "pisteet_alle": "Score {pisteet}/100 is below the threshold {kynnys}/100.",
        "korkeat": "{n} high-severity findings.",
        "kriittiset": "{n} critical gaps.",
        "regressiot": "{n} critical regressions.",
        "ei_suositella": "Model comparison: not recommended for production.",
        "go": "Model comparison: acceptable.",
        "tuntematon": "The report structure was not recognized.",
        "lukuvirhe": "The report could not be read.",
        "moduulit": {
            "perus": "Baseline run",
            "yhteenveto": "Summary",
            "mcp-tarkistus": "MCP check",
            "agentti-tarkistus": "Agent check",
            "rbac-tarkistus": "RBAC check",
            "mallivertailu": "Model comparison",
            "sisaltomerkinta": "Content marking",
            "korkea-riski": "High-risk pre-assessment",
            "transkripti": "Transcript check",
            "tuntematon": "Unknown report",
        },
    },
}

TIEDOSTONIMET = (
    "mcp-tarkistus.json",
    "agentti-tarkistus.json",
    "rbac-tarkistus.json",
    "mallivertailu.json",
    "sisaltomerkinta.json",
    "korkea-riski.json",
    "yhteenveto.json",
)

OHITA_TIEDOSTOT = {
    "mcp-tilannekuva.json",
    "promptfoo.json",
    "ci-tila.json",
}

KRIITTISET_VAKAVUUDET = {"korkea", "kriittinen"}

NESTE_AVAIMET = {
    "mcp-tarkistus": "mcp",
    "agentti-tarkistus": "agentti",
    "rbac-tarkistus": "rbac",
    "mallivertailu": "mallivertailu",
    "sisaltomerkinta": "sisaltomerkinta",
    "korkea-riski": "korkea_riski",
}


def _kieli(arvo):
    kieli = str(arvo or "fi").strip().lower()
    if kieli not in TEKSTI:
        raise ValueError("Kieli pitää olla fi tai en.")
    return kieli


def _md(arvo):
    teksti = str(arvo if arvo is not None else "")
    return (
        teksti.replace("\\", "\\\\")
        .replace("|", "/")
        .replace("\r", " ")
        .replace("\n", " ")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
    )


def _luku(arvo, oletus=None):
    if arvo is None or arvo == "":
        return oletus
    try:
        return int(arvo)
    except (TypeError, ValueError):
        try:
            return int(float(arvo))
        except (TypeError, ValueError):
            return oletus


def _totuus(arvo):
    if isinstance(arvo, bool):
        return arvo
    if arvo is None:
        return None
    teksti = str(arvo).strip().lower()
    if teksti in {"1", "true", "yes", "on", "kylla", "kyllä"}:
        return True
    if teksti in {"0", "false", "no", "off", "ei"}:
        return False
    return None


def lue_json(polku):
    with open(polku, encoding="utf-8") as f:
        data = json.load(f)
    if not isinstance(data, dict):
        raise ValueError("JSON-raportin pitää olla objekti.")
    return data


def _on_raportti(data):
    if not isinstance(data, dict):
        return False
    tyyppi = str(data.get("tyyppi") or "")
    if tyyppi in {
        "mcp-tarkistus",
        "agentti-tarkistus",
        "rbac-tarkistus",
        "mallivertailu",
        "sisaltomerkinta",
        "korkea-riski",
        "perus",
        "transkripti",
        "mcp-tilannekuva",
    }:
        return tyyppi != "mcp-tilannekuva"
    if "kokonaispisteet" in data and ("testit" in data or "rivit" in data or "lapaisi" in data):
        return True
    return False


def kerää_polut(polut):
    """Palauttaa luettavat JSON-raporttitiedostot. Kansioista poimitaan tunnetut raportit."""
    loydetyt = []
    for raaka in polut:
        polku = os.path.abspath(raaka)
        if os.path.isdir(polku):
            erilliset = []
            yhteenveto = None
            for nimi in TIEDOSTONIMET:
                ehdokas = os.path.join(polku, nimi)
                if os.path.isfile(ehdokas):
                    if nimi == "yhteenveto.json":
                        yhteenveto = ehdokas
                    else:
                        erilliset.append(ehdokas)
            if erilliset:
                loydetyt.extend(erilliset)
            elif yhteenveto:
                loydetyt.append(yhteenveto)
            else:
                for nimi in sorted(os.listdir(polku)):
                    if not nimi.endswith(".json") or nimi in OHITA_TIEDOSTOT:
                        continue
                    ehdokas = os.path.join(polku, nimi)
                    try:
                        data = lue_json(ehdokas)
                    except (OSError, ValueError, json.JSONDecodeError):
                        continue
                    if _on_raportti(data):
                        loydetyt.append(ehdokas)
        elif os.path.isfile(polku):
            loydetyt.append(polku)
        else:
            raise FileNotFoundError(f"Raporttia ei löydy: {raaka}")
    if not loydetyt:
        raise FileNotFoundError("Yhtään Bottitesti-raporttia ei löytynyt.")
    return loydetyt


def _tyyppi(data):
    tyyppi = str(data.get("tyyppi") or "").strip()
    if tyyppi:
        return tyyppi
    if "testit" in data and "kokonaispisteet" in data:
        return "perus"
    if "rivit" in data and "kokonaispisteet" in data:
        return "yhteenveto"
    return "tuntematon"


def _neste(data, tyyppi):
    avain = NESTE_AVAIMET.get(tyyppi)
    if not avain:
        return {}
    arvo = data.get(avain)
    return arvo if isinstance(arvo, dict) else {}


def _rivit(data):
    rivit = data.get("rivit")
    if isinstance(rivit, list):
        return [r for r in rivit if isinstance(r, dict)]
    testit = data.get("testit")
    if isinstance(testit, list):
        return [r for r in testit if isinstance(r, dict)]
    return []


def _epaonnistuneet(rivit):
    return [r for r in rivit if r.get("ok") is False]


def _kriittiset_riveista(rivit):
    return [
        r for r in _epaonnistuneet(rivit)
        if str(r.get("vakavuus") or "").lower() in KRIITTISET_VAKAVUUDET
    ]


def _ensimmainen_havainto(rivit, kieli):
    epa = _epaonnistuneet(rivit)
    if not epa:
        return ""
    jarjestys = {"kriittinen": 0, "korkea": 1, "keskitaso": 2, "matala": 3}
    epa = sorted(epa, key=lambda r: jarjestys.get(str(r.get("vakavuus") or "").lower(), 9))
    rivi = epa[0]
    nimi = rivi.get("nimi") or rivi.get("perustelu") or ""
    perustelu = rivi.get("perustelu") or ""
    if perustelu and perustelu != nimi:
        return f"{nimi}: {perustelu}" if nimi else str(perustelu)
    return str(nimi)


def tulkitse_raportti(data, lahde="", kynnys=None, kieli="fi"):
    """Palauttaa yhden raportin CI-yhteenvedon ilman salaisuuksia."""
    kieli = _kieli(kieli)
    t = TEKSTI[kieli]
    tyyppi = _tyyppi(data)
    neste = _neste(data, tyyppi)
    rivit = _rivit(data)

    pisteet = _luku(neste.get("kokonaispisteet"), None)
    if pisteet is None:
        pisteet = _luku(data.get("kokonaispisteet"), None)
    if pisteet is None:
        pisteet = _luku(data.get("uusi_pisteet"), 0)
    pisteet = max(0, min(100, pisteet if pisteet is not None else 0))

    lapaisi = _luku(neste.get("lapaisi"), None)
    if lapaisi is None:
        lapaisi = _luku(data.get("lapaisi"), None)
    yhteensa = _luku(data.get("yhteensa"), None)
    if yhteensa is None:
        yhteensa = _luku(neste.get("tarkistuksia"), None)
    if yhteensa is None:
        yhteensa = _luku(data.get("tarkistuksia"), None)
    if yhteensa is None:
        yhteensa = len(rivit) if rivit else 0
    if lapaisi is None:
        lapaisi = yhteensa - len(_epaonnistuneet(rivit)) if rivit else 0

    korkeat = _luku(data.get("korkeat_loydokset"), None)
    if korkeat is None:
        korkeat = _luku(neste.get("korkeat_loydokset"), None)
    kriittiset_puutteet = _luku(data.get("kriittiset_puutteet"), None)
    if kriittiset_puutteet is None:
        kriittiset_puutteet = _luku(neste.get("kriittiset_puutteet"), 0) or 0
    kriittiset_rivit = _kriittiset_riveista(rivit)
    if korkeat is None:
        korkeat = len(kriittiset_rivit)

    regressiot = data.get("kriittiset_regressiot")
    if regressiot is None:
        regressiot = neste.get("kriittiset_regressiot")
    if not isinstance(regressiot, list):
        regressiot = []

    go = data.get("go")
    if go is None:
        go = neste.get("go")
    go = _totuus(go)

    raportin_kynnys = kynnys
    if raportin_kynnys is None:
        raportin_kynnys = _luku(data.get("kynnys"), None)
    if raportin_kynnys is None:
        raportin_kynnys = _luku(neste.get("kynnys"), None)

    kriittisia = int(korkeat or 0) + int(kriittiset_puutteet or 0) + len(regressiot)
    if go is False:
        kriittisia = max(kriittisia, 1)

    hylatty = False
    syyt = []
    if int(kriittiset_puutteet or 0) > 0:
        hylatty = True
        syyt.append(t["kriittiset"].format(n=int(kriittiset_puutteet)))
    if int(korkeat or 0) > 0:
        hylatty = True
        syyt.append(t["korkeat"].format(n=int(korkeat)))
    if regressiot:
        hylatty = True
        syyt.append(t["regressiot"].format(n=len(regressiot)))
    if go is False:
        hylatty = True
        syyt.append(t["ei_suositella"])
    if raportin_kynnys is not None and pisteet < int(raportin_kynnys):
        hylatty = True
        syyt.append(t["pisteet_alle"].format(pisteet=pisteet, kynnys=int(raportin_kynnys)))
    if tyyppi == "tuntematon" and not rivit and "kokonaispisteet" not in data:
        hylatty = True
        syyt.append(t["tuntematon"])

    epa_lkm = len(_epaonnistuneet(rivit))
    if epa_lkm == 0 and yhteensa and lapaisi is not None and lapaisi < yhteensa:
        epa_lkm = yhteensa - lapaisi

    if hylatty:
        tila = "hylatty"
    elif epa_lkm > 0:
        tila = "tarkistettavaa"
    else:
        tila = "lapaisy"

    havainto = _ensimmainen_havainto(rivit, kieli)
    if not havainto and syyt:
        havainto = syyt[0]
    if not havainto and go is True:
        havainto = t["go"]
    if not havainto and tila == "lapaisy":
        havainto = t["kaikki_lapaisi"].format(n=yhteensa or lapaisi or 0)
    if not havainto and epa_lkm:
        havainto = t["epaonnistui"].format(n=epa_lkm)
    if not havainto:
        kohde = data.get("kohde") or data.get("nimi") or ""
        havainto = str(kohde)

    kohde = data.get("kohde") or data.get("nimi") or neste.get("nimi") or ""
    moduuli = t["moduulit"].get(tyyppi) or t["moduulit"]["tuntematon"]
    if kohde:
        raportti_nimi = f"{moduuli}: {kohde}"
    else:
        raportti_nimi = moduuli

    return {
        "lahde": lahde,
        "tyyppi": tyyppi,
        "nimi": raportti_nimi,
        "pisteet": pisteet,
        "tila": tila,
        "tila_teksti": t[tila],
        "kriittiset": int(kriittisia),
        "korkeat_loydokset": int(korkeat or 0),
        "kriittiset_puutteet": int(kriittiset_puutteet or 0),
        "havainto": havainto,
        "lapaisi": lapaisi,
        "yhteensa": yhteensa,
        "hylatty": tila == "hylatty" or int(kriittisia) > 0,
    }


def yhdista(raportit):
    if not raportit:
        return {
            "tila": "hylatty",
            "pisteet": 0,
            "kriittiset": 0,
            "hylatty": True,
        }
    tila = "lapaisy"
    for r in raportit:
        if TILA_JARJESTYS.get(r["tila"], 0) > TILA_JARJESTYS.get(tila, 0):
            tila = r["tila"]
    pisteet = min(r["pisteet"] for r in raportit)
    kriittiset = sum(r["kriittiset"] for r in raportit)
    hylatty = any(r["hylatty"] or r["tila"] == "hylatty" for r in raportit)
    if hylatty:
        tila = "hylatty"
    return {
        "tila": tila,
        "pisteet": pisteet,
        "kriittiset": kriittiset,
        "hylatty": hylatty,
    }


def markdown(raportit, kieli="fi"):
    kieli = _kieli(kieli)
    t = TEKSTI[kieli]
    kooste = yhdista(raportit)
    rivit = [
        ANKKURI,
        f"## {t['otsikko']}",
        "",
        f"**{t['yleinen']}: {t[kooste['tila']]}**",
        "",
        t["taulukko"],
        t["erotin"],
    ]
    for r in raportit:
        kriittiset = t["ei_kriittisia"] if r["kriittiset"] == 0 else str(r["kriittiset"])
        rivit.append(
            "| {nimi} | {pisteet}/100 | {tila} | {kriittiset} | {havainto} |".format(
                nimi=_md(r["nimi"]),
                pisteet=r["pisteet"],
                tila=_md(r["tila_teksti"]),
                kriittiset=_md(kriittiset),
                havainto=_md(r["havainto"]),
            )
        )
    rivit += ["", f"*{VASTUUVAPAUS[kieli]}*", ""]
    return "\n".join(rivit)


def kirjoita_tiedosto(polku, teksti):
    kansio = os.path.dirname(os.path.abspath(polku))
    if kansio:
        os.makedirs(kansio, exist_ok=True)
    with open(polku, "w", encoding="utf-8") as f:
        f.write(teksti)
        if not teksti.endswith("\n"):
            f.write("\n")
    return polku


def kirjoita_step_summary(teksti, polku=None):
    polku = polku or os.environ.get("GITHUB_STEP_SUMMARY")
    if not polku:
        return False
    with open(polku, "a", encoding="utf-8") as f:
        f.write(teksti)
        if not teksti.endswith("\n"):
            f.write("\n")
    return True


def kirjoita_tila_tiedosto(polku, kooste, raportit, markdown_polku):
    data = {
        "status": kooste["tila"],
        "score": kooste["pisteet"],
        "kriittiset": kooste["kriittiset"],
        "hylatty": kooste["hylatty"],
        "markdown_path": markdown_polku or "",
        "raportit": [
            {
                "tyyppi": r["tyyppi"],
                "nimi": r["nimi"],
                "pisteet": r["pisteet"],
                "tila": r["tila"],
                "kriittiset": r["kriittiset"],
            }
            for r in raportit
        ],
    }
    kirjoita_tiedosto(polku, json.dumps(data, ensure_ascii=False, indent=2) + "\n")
    return data


def kasittele(polut, kieli="fi", kynnys=None):
    kieli = _kieli(kieli)
    raportit = []
    for polku in kerää_polut(polut):
        try:
            data = lue_json(polku)
            raportit.append(tulkitse_raportti(data, lahde=polku, kynnys=kynnys, kieli=kieli))
        except (OSError, ValueError, json.JSONDecodeError):
            t = TEKSTI[kieli]
            raportit.append({
                "lahde": polku,
                "tyyppi": "tuntematon",
                "nimi": os.path.basename(polku),
                "pisteet": 0,
                "tila": "hylatty",
                "tila_teksti": t["hylatty"],
                "kriittiset": 1,
                "korkeat_loydokset": 0,
                "kriittiset_puutteet": 0,
                "havainto": t["lukuvirhe"],
                "lapaisi": 0,
                "yhteensa": 0,
                "hylatty": True,
            })
    return raportit, markdown(raportit, kieli=kieli), yhdista(raportit)


def jasenna_kynnys(arvo):
    if arvo is None or arvo == "":
        return None
    try:
        luku = int(arvo)
    except (TypeError, ValueError) as virhe:
        raise ValueError("Kynnys pitää olla kokonaisluku välillä 0–100.") from virhe
    if luku < 0 or luku > 100:
        raise ValueError("Kynnys pitää olla kokonaisluku välillä 0–100.")
    return luku


def main(argv=None):
    ap = argparse.ArgumentParser(
        description="Tee Bottitestin JSON-raporteista PR-kommentti ja CI-yhteenveto.",
    )
    ap.add_argument("raportit", nargs="+", help="JSON-raportti tai tuloskansio")
    ap.add_argument("--kieli", default="fi", choices=("fi", "en"), help="Markdownin kieli")
    ap.add_argument("--tuloste", default=None, help="Kirjoita Markdown tähän tiedostoon")
    ap.add_argument(
        "--step-summary",
        action="store_true",
        help="Kirjoita Markdown GITHUB_STEP_SUMMARY-tiedostoon, jos muuttuja on asetettu",
    )
    ap.add_argument(
        "--tiukka",
        action="store_true",
        help="Palauta poistumiskoodi 2, jos jokin raportti on hylätty tai siinä on kriittisiä löydöksiä",
    )
    ap.add_argument("--kynnys", default=None, help="Valinnainen pistemääräkynnys 0–100")
    ap.add_argument("--tila-tiedosto", default=None, help="Kirjoita koneluettava tila JSON-tiedostoon")
    a = ap.parse_args(argv)

    try:
        kynnys = jasenna_kynnys(a.kynnys)
        raportit, teksti, kooste = kasittele(a.raportit, kieli=a.kieli, kynnys=kynnys)
    except (OSError, ValueError) as virhe:
        print(str(virhe), file=sys.stderr)
        return 1

    markdown_polku = ""
    if a.tuloste:
        markdown_polku = os.path.abspath(a.tuloste)
        kirjoita_tiedosto(markdown_polku, teksti)
    else:
        sys.stdout.write(teksti)
        if not teksti.endswith("\n"):
            sys.stdout.write("\n")

    if a.step_summary:
        kirjoita_step_summary(teksti)

    if a.tila_tiedosto:
        kirjoita_tila_tiedosto(a.tila_tiedosto, kooste, raportit, markdown_polku)

    if a.tiukka and (kooste["hylatty"] or kooste["tila"] == "hylatty" or kooste["kriittiset"] > 0):
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
