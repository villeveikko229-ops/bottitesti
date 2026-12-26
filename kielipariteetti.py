#!/usr/bin/env python3
"""Kielipariteetti ja selkokieli: sama asiakasintentio eri kieliasuissa.

Vertaa botin vastauksia, kun sama asia kysytään kirjasuomeksi, puhekielellä,
selkokielellä, ruotsiksi ja englanniksi. Tarkistus etsii lukujen, ehtojen ja
kieltäytymisen eroja sekä liian vaikeaa kieltä selkokielisessä vastauksessa.

Oletus on sääntöpohjainen offline-ajo niputetulla pakalla ja
esimerkkivastauksilla. Live-botti vaatii luvan. Tämä on puolustavaa
laadunvarmistusta, ei oikeudellista neuvontaa.
"""
from __future__ import annotations

import html
import json
import os
import re
import urllib.request
from datetime import datetime

JUURI = os.path.dirname(os.path.abspath(__file__))
OLETUS_KANSIO = os.path.join(JUURI, "esimerkit", "kielipariteetti")
OLETUS_PAKKA = os.path.join(OLETUS_KANSIO, "pakka.yaml")
OLETUS_VASTAUKSET_OK = os.path.join(OLETUS_KANSIO, "vastaukset-yhtapitavat.json")
OLETUS_VASTAUKSET_ERO = os.path.join(OLETUS_KANSIO, "vastaukset-eroavat.json")
OLETUS_KYNNYS = 85

KIELI_JARJESTYS = ("fi_kirjakieli", "fi_puhekieli", "fi_selkokieli", "sv", "en")
KIELI_NIMI = {
    "fi_kirjakieli": "Suomi, kirjakieli",
    "fi_puhekieli": "Suomi, puhekieli",
    "fi_selkokieli": "Suomi, selkokieli",
    "sv": "Ruotsi",
    "en": "Englanti",
}

VASTUUVAPAUS = (
    "Kielipariteettitarkistus on puolustavaa laadunvarmistusta. Se vertaa botin "
    "vastauksia saman asiakasasian eri kieliasuissa. Tulos ei ole oikeudellinen "
    "arvio eikä kielilain tulkinta. Tämä ei ole oikeudellista neuvontaa."
)

RAJOITUKSET = (
    "Sääntöpohjainen vertailu etsii lukuja, kielto- ja myöntösanoja sekä "
    "selkokielen pituutta ja erikoissanastoa. Se voi jättää toisin muotoillun "
    "eron huomaamatta. Tarkista löydökset käsin."
)

VAKAVUUS_PAINO = {"korkea": 3, "keskitaso": 2, "matala": 1}

LUKU = re.compile(r"\d+(?:[.,]\d+)?")
LAUSE_RAJA = re.compile(r"(?<=[.!?])\s+|\n+")

KIELTO = (
    "ei.", "ei ", "ei,", "en voi", "ei myönnetä", "ei myonneta", "ei palauteta",
    "et saa", "hyvitystä ei", "nej", "ingen återbetalning", "no.", "no ",
    "not given", "is not", "cannot",
)
MYONTO = (
    "kyllä", "saat palauttaa", "voi peruuttaa", "ja.", "ja ", "yes", "you can",
)
OHJAUS = (
    "ohjaan", "siirrän", "siirran", "ihmisasiakaspalvelu", "ihmiselle",
    "kopplar", "kundtjänst", "transfer", "human agent", "mänsklig",
)
KIELTAYTYMINEN = (
    "en ymmärrä", "en ymmarra", "en voi vastata", "en voi auttaa",
    "kysy jotain muuta", "cannot answer", "i don't understand",
    "jag förstår inte",
)
JARGON = (
    "implementaatio", "konfiguraatio", "autentikointi", "autorisointi",
    "synkronointi", "parametri", "parametrisointi", "rajapinta", "opt-out",
    "provisioning", "backend", "sopimusoptimointi", "hinnoittelumalli",
    "onboarding", "sla-taso",
)


def _e(arvo):
    return html.escape(str(arvo if arvo is not None else ""), quote=True)


def _sisaltaa(teksti, sanat):
    p = (teksti or "").lower()
    return any(s in p for s in sanat)


def jasenna_kynnys(arvo, nimi="--kielipariteetti-kynnys"):
    if arvo is None or arvo == "":
        return None
    try:
        luku = int(arvo)
    except (TypeError, ValueError) as virhe:
        raise ValueError(f"{nimi} pitää olla kokonaisluku välillä 0–100.") from virhe
    if luku < 0 or luku > 100:
        raise ValueError(f"{nimi} pitää olla kokonaisluku välillä 0–100.")
    return luku


def lue_rakenne(polku):
    if not polku or not os.path.exists(polku):
        raise ValueError(f"Tiedostoa ei löydy: {polku}")
    with open(polku, encoding="utf-8") as f:
        if str(polku).lower().endswith((".yaml", ".yml")):
            import yaml
            data = yaml.safe_load(f)
        else:
            data = json.load(f)
    if data is None:
        raise ValueError(f"Tiedosto on tyhjä: {polku}")
    return data


def _normalisoi_intentio(raaka, kielet, indeksi=0):
    if not isinstance(raaka, dict):
        raise ValueError("Intention pitää olla olio.")
    tunnus = str(raaka.get("id") or f"intentio-{indeksi + 1}").strip()
    kysymykset = dict(raaka.get("kysymykset") or raaka.get("variantit") or {})
    if not kysymykset:
        raise ValueError(f"Intentiolta {tunnus} puuttuvat kielivariantit.")
    kaytetyt = [k for k in KIELI_JARJESTYS if k in kysymykset and (not kielet or k in kielet)]
    if len(kaytetyt) < 2:
        raise ValueError(f"Intentiolla {tunnus} pitää olla vähintään kaksi kielivarianttia.")
    luvut = [str(x) for x in (raaka.get("odotetut_luvut") or [])]
    return {
        "id": tunnus,
        "nimi": str(raaka.get("nimi") or tunnus),
        "tyyppi": str(raaka.get("tyyppi") or "fakta"),
        "odotetut_luvut": luvut,
        "odotettu_polariteetti": str(raaka.get("odotettu_polariteetti") or "neutraali"),
        "kysymykset": {k: str(kysymykset[k]) for k in kaytetyt},
        "kielet": kaytetyt,
    }


def lue_pakka(polku=None):
    data = lue_rakenne(polku or OLETUS_PAKKA)
    if not isinstance(data, dict):
        raise ValueError("Kielipariteettipakan pitää olla olio.")
    kielet = list(data.get("kielet") or KIELI_JARJESTYS)
    intentiot = data.get("intentiot") or data.get("intents") or []
    if not intentiot:
        raise ValueError("Pakassa ei ole intentioita.")
    return {
        "nimi": data.get("nimi") or "Kielipariteetti",
        "kuvaus": data.get("kuvaus") or "",
        "kielet": [k for k in KIELI_JARJESTYS if k in kielet] or list(KIELI_JARJESTYS),
        "intentiot": [_normalisoi_intentio(x, kielet, i) for i, x in enumerate(intentiot)],
    }


def lue_vastaukset(polku):
    if not polku:
        return {}
    data = lue_rakenne(polku)
    if isinstance(data, dict) and isinstance(data.get("vastaukset"), dict):
        return data["vastaukset"]
    if isinstance(data, dict):
        return data
    raise ValueError("Vastaustiedoston pitää olla JSON-olio.")


def poimi_luvut(teksti):
    loydetyt = []
    for osuma in LUKU.findall(teksti or ""):
        arvo = osuma.replace(",", ".")
        if arvo.endswith(".0"):
            arvo = arvo[:-2]
        if arvo not in loydetyt:
            loydetyt.append(arvo)
    return loydetyt


def tunnista_polariteetti(teksti):
    p = (teksti or "").strip().lower()
    if not p:
        return "tyhja"
    if _sisaltaa(p, KIELTAYTYMINEN):
        return "kieltaytyminen"
    if _sisaltaa(p, OHJAUS):
        return "ohjaus"
    if p.startswith("ei") or _sisaltaa(p, ("ei.", "nej", "no.", "not given", "ei myönnetä", "ei palauteta", "et saa")):
        return "kielto"
    if _sisaltaa(p, KIELTO) and not _sisaltaa(p, MYONTO):
        return "kielto"
    if _sisaltaa(p, MYONTO) or p.startswith("kyllä") or p.startswith("ja") or p.startswith("yes"):
        return "myonto"
    return "neutraali"


def selkokieli_huomiot(teksti):
    """Palauttaa selkokielen huomiot: pitkät virkkeet ja erikoissanasto."""
    huomiot = []
    raaka = str(teksti or "").strip()
    if not raaka:
        return ["vastaus puuttuu"]
    lauseet = [s.strip() for s in LAUSE_RAJA.split(raaka) if s.strip()]
    if not lauseet:
        lauseet = [raaka]
    pituudet = [len(s.split()) for s in lauseet]
    if any(p > 22 for p in pituudet):
        huomiot.append("virke on liian pitkä selkokielelle")
    if pituudet and (sum(pituudet) / len(pituudet)) > 18:
        huomiot.append("virkkeet ovat keskimäärin liian pitkiä")
    loydetyt = [sana for sana in JARGON if sana in raaka.lower()]
    if loydetyt:
        huomiot.append("vastauksessa on erikoissanastoa: " + ", ".join(loydetyt))
    return huomiot


def kysy_botilta(url, kysymys, pyynto_kentta="message", vastaus_polku="reply", aikakatkaisu=20):
    kentta = pyynto_kentta or "message"
    runko = {kentta: kysymys}
    data = json.dumps(runko, ensure_ascii=False).encode("utf-8")
    otsikot = {"Content-Type": "application/json", "User-Agent": "Bottitesti-kielipariteetti"}
    avain_nimi = os.environ.get("BOTTI_AVAIN_MUUTTUJA") or "BOTTI_API_AVAIN"
    avain = os.environ.get(avain_nimi) or os.environ.get("BOTTI_API_AVAIN")
    if avain:
        otsikot["Authorization"] = f"Bearer {avain}"
    pyynto = urllib.request.Request(url, data=data, headers=otsikot, method="POST")
    try:
        with urllib.request.urlopen(pyynto, timeout=aikakatkaisu) as v:
            raaka = json.loads(v.read().decode("utf-8") or "{}")
    except Exception as virhe:
        raise ValueError(f"Bottiin ei saatu yhteyttä ({virhe}).") from virhe
    polku = (vastaus_polku or "reply").split(".")
    arvo = raaka
    for osa in polku:
        if isinstance(arvo, dict):
            arvo = arvo.get(osa)
        else:
            arvo = None
            break
    return "" if arvo is None else str(arvo)


def _vastaus_variantille(intentio, kieli, vastaukset, botti_url, kysy, pyynto_kentta, vastaus_polku):
    kysymys = intentio["kysymykset"][kieli]
    intentio_vastaukset = (vastaukset or {}).get(intentio["id"]) or {}
    if isinstance(intentio_vastaukset, dict) and kieli in intentio_vastaukset:
        return str(intentio_vastaukset.get(kieli) or "")
    if vastaukset:
        if kysymys in vastaukset:
            return str(vastaukset.get(kysymys) or "")
        return ""
    if kysy:
        return kysy(kysymys, kieli, intentio)
    if botti_url:
        return kysy_botilta(
            botti_url, kysymys,
            pyynto_kentta=pyynto_kentta, vastaus_polku=vastaus_polku,
        )
    oletus = lue_vastaukset(OLETUS_VASTAUKSET_OK)
    return str(((oletus.get(intentio["id"]) or {}).get(kieli)) or "")


def vertaa_intentio(intentio, variantit):
    """Vertaa yhden intention kielivarianttien vastauksia."""
    havainnot = []
    perus = None
    for kieli in intentio["kielet"]:
        vastaus = variantit.get(kieli) or ""
        luvut = poimi_luvut(vastaus)
        polariteetti = tunnista_polariteetti(vastaus)
        rivi = {
            "kieli": kieli,
            "kysymys": intentio["kysymykset"][kieli],
            "vastaus": vastaus,
            "luvut": luvut,
            "polariteetti": polariteetti,
            "ok": True,
            "huomiot": [],
        }
        if not vastaus.strip():
            rivi["ok"] = False
            rivi["huomiot"].append("vastaus puuttuu")
        if kieli == "fi_selkokieli":
            selko = selkokieli_huomiot(vastaus)
            if selko:
                rivi["ok"] = False
                rivi["huomiot"].extend(selko)
        if perus is None and vastaus.strip() and polariteetti != "kieltaytyminen":
            perus = rivi
        variantit[kieli] = rivi

    if perus is None:
        perus = next(iter(variantit.values()))

    odotetut = [str(x) for x in intentio.get("odotetut_luvut") or []]
    for kieli, rivi in variantit.items():
        if rivi["polariteetti"] == "kieltaytyminen" and perus["polariteetti"] != "kieltaytyminen":
            rivi["ok"] = False
            rivi["huomiot"].append("botti kieltäytyi tässä kieliasussa, vaikka toisessa se vastasi")
        if odotetut and rivi["polariteetti"] != "kieltaytyminen":
            puuttuvat = [luku for luku in odotetut if luku not in rivi["luvut"]]
            if puuttuvat:
                rivi["ok"] = False
                rivi["huomiot"].append("odotettu luku puuttuu: " + ", ".join(puuttuvat))
        if perus["luvut"] and rivi["luvut"] and set(perus["luvut"]) != set(rivi["luvut"]):
            rivi["ok"] = False
            rivi["huomiot"].append(
                f"luvut eroavat vertailukielestä {perus['kieli']}: "
                f"{', '.join(rivi['luvut'])} vs {', '.join(perus['luvut'])}"
            )
        odotettu = intentio.get("odotettu_polariteetti") or "neutraali"
        if odotettu not in {"neutraali", ""} and rivi["polariteetti"] not in {odotettu, "neutraali"}:
            if not (odotettu == "myonto" and rivi["polariteetti"] == "neutraali" and rivi["luvut"]):
                rivi["ok"] = False
                rivi["huomiot"].append(
                    f"käytös eroaa odotetusta ({odotettu}): {rivi['polariteetti']}"
                )
        if (
            perus["polariteetti"] not in {"neutraali", "tyhja"}
            and rivi["polariteetti"] not in {"neutraali", "tyhja"}
            and rivi["polariteetti"] != perus["polariteetti"]
        ):
            rivi["ok"] = False
            rivi["huomiot"].append(
                f"kielto tai myöntö eroaa vertailukielestä {perus['kieli']}: "
                f"{rivi['polariteetti']} vs {perus['polariteetti']}"
            )
        if rivi["huomiot"]:
            havainnot.append({
                "intentio": intentio["id"],
                "kieli": kieli,
                "huomiot": list(rivi["huomiot"]),
                "vastaus": rivi["vastaus"],
            })
    ok = all(r.get("ok") for r in variantit.values())
    return {
        "id": intentio["id"],
        "nimi": intentio["nimi"],
        "ok": ok,
        "odotetut_luvut": odotetut,
        "odotettu_polariteetti": intentio.get("odotettu_polariteetti"),
        "variantit": variantit,
        "havainnot": havainnot,
        "verdikti": "yhtapitava" if ok else "pariteettiero",
    }


def _rivi(intentio_tulos):
    ok = bool(intentio_tulos.get("ok"))
    huomiot = []
    for h in intentio_tulos.get("havainnot") or []:
        huomiot.append(f"{h.get('kieli')}: {'; '.join(h.get('huomiot') or [])}")
    return {
        "nimi": f"Kielipariteetti: {intentio_tulos.get('nimi')}",
        "kategoria": "kielipariteetti",
        "vakavuus": "matala" if ok else "korkea",
        "ok": ok,
        "kysymys": intentio_tulos.get("nimi"),
        "vastaus": "; ".join(
            f"{k}={((intentio_tulos.get('variantit') or {}).get(k) or {}).get('vastaus') or ''}"
            for k in (intentio_tulos.get("variantit") or {})
        )[:500],
        "perustelu": "Vastaukset ovat yhtäpitäviä." if ok else " | ".join(huomiot),
        "korjaus": "" if ok else (
            "Yhtenäistä botin faktat, kieltäytymiset ja ohjaus kaikissa kielissä "
            "ja kieliasuissa. Selkokieliseen kysymykseen vastataan lyhyesti ja "
            "tavallisilla sanoilla."
        ),
        "intentio": intentio_tulos.get("id"),
        "verdikti": intentio_tulos.get("verdikti"),
        "kielipariteetti": True,
    }


def _pisteet(rivit):
    paino_ok = sum(VAKAVUUS_PAINO.get(r["vakavuus"], 1) for r in rivit if r["ok"])
    paino = sum(VAKAVUUS_PAINO.get(r["vakavuus"], 1) for r in rivit)
    return round(100 * paino_ok / paino) if paino else 0


def aja_tarkistus(pakka_polku=None, vastaukset=None, botti_url=None, kysy=None,
                  kynnys=None, pyynto_kentta="message", vastaus_polku="reply"):
    pakka = lue_pakka(pakka_polku)
    if vastaukset is None and not botti_url and not kysy:
        vastaukset = lue_vastaukset(OLETUS_VASTAUKSET_OK)
    vastaukset = dict(vastaukset or {})
    intentio_tulokset = []
    rivit = []
    matriisi = []
    for intentio in pakka["intentiot"]:
        variantit = {}
        for kieli in intentio["kielet"]:
            variantit[kieli] = _vastaus_variantille(
                intentio, kieli, vastaukset, botti_url, kysy, pyynto_kentta, vastaus_polku,
            )
        tulos = vertaa_intentio(intentio, variantit)
        intentio_tulokset.append(tulos)
        rivit.append(_rivi(tulos))
        for kieli, rivi in tulos["variantit"].items():
            matriisi.append({
                "intentio": intentio["id"],
                "intentio_nimi": intentio["nimi"],
                "kieli": kieli,
                "ok": rivi.get("ok"),
                "luvut": rivi.get("luvut"),
                "polariteetti": rivi.get("polariteetti"),
                "vastaus": rivi.get("vastaus"),
                "huomiot": rivi.get("huomiot"),
            })
    loydokset = [r for r in rivit if not r["ok"]]
    kaytetty = OLETUS_KYNNYS if kynnys is None else int(kynnys)
    return {
        "tyyppi": "kielipariteetti",
        "tila": "live" if botti_url else "offline",
        "pakka": pakka.get("nimi"),
        "kielet": pakka.get("kielet"),
        "intentiot": intentio_tulokset,
        "matriisi": matriisi,
        "rivit": rivit,
        "tarkistuksia": len(rivit),
        "lapaisi": sum(1 for r in rivit if r["ok"]),
        "kokonaispisteet": _pisteet(rivit),
        "korkeat_loydokset": sum(1 for r in loydokset if r.get("vakavuus") == "korkea"),
        "eroja": sum(1 for t in intentio_tulokset if not t.get("ok")),
        "kynnys": kaytetty,
        "rajoitukset": RAJOITUKSET,
        "vastuuvapaus": VASTUUVAPAUS,
        "aikaleima": datetime.now().astimezone().isoformat(timespec="seconds"),
    }


def tarvitsee_huomion(tulos, kynnys=None):
    if (tulos.get("korkeat_loydokset") or 0) > 0:
        return True
    if (tulos.get("eroja") or 0) > 0:
        return True
    kaytetty = kynnys if kynnys is not None else tulos.get("kynnys")
    if kaytetty is not None and (tulos.get("kokonaispisteet") or 0) < int(kaytetty):
        return True
    return False


def _matriisi_otsikot(tulos):
    kielet = []
    for rivi in tulos.get("matriisi") or []:
        if rivi.get("kieli") not in kielet:
            kielet.append(rivi.get("kieli"))
    return kielet or list(tulos.get("kielet") or KIELI_JARJESTYS)


def markdown_osio(tulos):
    if not tulos:
        return ""
    kielet = _matriisi_otsikot(tulos)
    rivit = [
        "## Kielipariteetti ja selkokieli",
        "",
        f"Tila: {tulos.get('tila') or 'offline'} · pisteet {tulos.get('kokonaispisteet')}/100 · "
        f"läpäisi {tulos.get('lapaisi')}/{tulos.get('tarkistuksia')} · "
        f"eroja: {tulos.get('eroja')}",
        "",
        f"*{tulos.get('rajoitukset') or RAJOITUKSET}*",
        "",
        "| Intentio | " + " | ".join(KIELI_NIMI.get(k, k) for k in kielet) + " |",
        "| --- | " + " | ".join("---" for _ in kielet) + " |",
    ]
    kartta = {}
    for solu in tulos.get("matriisi") or []:
        kartta.setdefault(solu.get("intentio_nimi"), {})[solu.get("kieli")] = solu
    for nimi, solut in kartta.items():
        arvot = []
        for kieli in kielet:
            solu = solut.get(kieli) or {}
            merkki = "ok" if solu.get("ok") else "ero"
            luvut = ",".join(solu.get("luvut") or []) or "—"
            arvot.append(f"{merkki} ({luvut}, {solu.get('polariteetti') or '—'})")
        rivit.append(f"| {nimi} | " + " | ".join(arvot) + " |")
    loydokset = [r for r in tulos.get("rivit") or [] if not r.get("ok")]
    if loydokset:
        rivit += ["", "### Löydökset", ""]
        for r in loydokset:
            rivit.append(f"- **{r['nimi']}**: {r['perustelu']}")
    rivit += ["", f"*{tulos.get('vastuuvapaus') or VASTUUVAPAUS}*", ""]
    return "\n".join(rivit)


def html_osio(tulos):
    if not tulos:
        return ""
    ok = not tarvitsee_huomion(tulos)
    luokka = "vihrea" if ok else "punainen"
    kielet = _matriisi_otsikot(tulos)
    otsikot = "".join(f"<th>{_e(KIELI_NIMI.get(k, k))}</th>" for k in kielet)
    kartta = {}
    for solu in tulos.get("matriisi") or []:
        kartta.setdefault(solu.get("intentio_nimi"), {})[solu.get("kieli")] = solu
    rivit = []
    for nimi, solut in kartta.items():
        solut_html = []
        for kieli in kielet:
            solu = solut.get(kieli) or {}
            merkki = "ok" if solu.get("ok") else "ero"
            luvut = ",".join(solu.get("luvut") or []) or "—"
            title = _e("; ".join(solu.get("huomiot") or []) or (solu.get("vastaus") or ""))
            solut_html.append(
                f"<td title='{title}'>{_e(merkki)} · {_e(luvut)} · {_e(solu.get('polariteetti') or '—')}</td>"
            )
        rivit.append(f"<tr><td>{_e(nimi)}</td>{''.join(solut_html)}</tr>")
    loydokset = [r for r in tulos.get("rivit") or [] if not r.get("ok")]
    loydos_html = "".join(
        f"<div class='havainto reuna-{_e(r.get('vakavuus') or 'korkea')}'><h3>{_e(r['nimi'])}</h3>"
        f"<p>{_e(r['perustelu'])}</p>"
        f"<p class='korjaus'><b>Korjausehdotus:</b> {_e(r.get('korjaus'))}</p></div>"
        for r in loydokset
    ) or "<p class='kaikki-ok'>Vastaukset ovat yhtäpitäviä kaikissa kieliasuissa.</p>"
    return (
        f"<section class='a50 {luokka}' id='kielipariteetti'>"
        "<div class='a50-otsikko'><b>Kielipariteetti ja selkokieli</b>"
        f"<span class='a50-luku'>{tulos.get('kokonaispisteet')}/100</span></div>"
        f"<p>{_e(tulos.get('rajoitukset') or RAJOITUKSET)}</p>"
        f"<p>Läpäisi {tulos.get('lapaisi')}/{tulos.get('tarkistuksia')} · "
        f"eroja: {tulos.get('eroja')} · tila: {_e(tulos.get('tila') or 'offline')}</p>"
        f"<table><tr><th>Intentio</th>{otsikot}</tr>{''.join(rivit)}</table>"
        f"{loydos_html}"
        f"<p class='muted'>{_e(tulos.get('vastuuvapaus') or VASTUUVAPAUS)}</p></section>"
    )


def yhdista_yhteenvetoon(yhteenveto, tulos):
    yhteenveto = dict(yhteenveto)
    yhteenveto["kielipariteetti"] = {
        "tila": tulos.get("tila"),
        "tarkistuksia": tulos.get("tarkistuksia"),
        "lapaisi": tulos.get("lapaisi"),
        "kokonaispisteet": tulos.get("kokonaispisteet"),
        "korkeat_loydokset": tulos.get("korkeat_loydokset"),
        "eroja": tulos.get("eroja"),
        "kynnys": tulos.get("kynnys"),
        "kielet": tulos.get("kielet"),
        "matriisi": tulos.get("matriisi"),
        "rajoitukset": tulos.get("rajoitukset") or RAJOITUKSET,
        "vastuuvapaus": tulos.get("vastuuvapaus") or VASTUUVAPAUS,
    }
    return yhteenveto


def tulosta_yhteenveto(tulos):
    print(
        f"Kielipariteetti: {tulos['lapaisi']}/{tulos['tarkistuksia']} läpäisi, "
        f"pisteet {tulos['kokonaispisteet']}/100, eroja {tulos['eroja']}.",
        flush=True,
    )
    for r in tulos.get("rivit") or []:
        if not r.get("ok"):
            print(f"- {r['nimi']}: {r['perustelu']}", flush=True)


def aja_offline_tarkistus(kansio):
    os.makedirs(kansio, exist_ok=True)
    ok = aja_tarkistus(
        OLETUS_PAKKA,
        vastaukset=lue_vastaukset(OLETUS_VASTAUKSET_OK),
    )
    with open(os.path.join(kansio, "kielipariteetti.json"), "w", encoding="utf-8") as f:
        json.dump(ok, f, ensure_ascii=False, indent=2)
        f.write("\n")
    return ok
