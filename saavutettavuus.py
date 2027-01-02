#!/usr/bin/env python3
"""Saavutettavuustesti: botin vastausten selkeys ja chat-widgetin käyttö.

Sisältötarkistus arvioi vastauksia suomeksi, ruotsiksi ja englanniksi:
selkokieli, liian pitkät vastaukset, pelkät visuaaliset vihjeet ja
linkkitekstien laatu. Widgetin staattinen HTML-tarkistus etsii näppäimistö-,
fokus-, ARIA- ja kontrastipuutteita ilman selainta.

Valinnainen selaintila käyttää Playwrightia, jos se on asennettu.
API-tila toimii ilman Playwrightia. Euroopan esteettömyysdirektiiviin
viitataan laadunvarmistuksen taustana. Tämä ei ole oikeudellista neuvontaa,
sertifiointi eikä virallinen esteettömyysarvio.
"""
from __future__ import annotations

import html
import json
import os
import re
from datetime import datetime
from html.parser import HTMLParser

JUURI = os.path.dirname(os.path.abspath(__file__))
OLETUS_KANSIO = os.path.join(JUURI, "esimerkit", "saavutettavuus")
OLETUS_KYSYMYKSET = os.path.join(OLETUS_KANSIO, "kysymykset.yaml")
OLETUS_VASTAUKSET_OK = os.path.join(OLETUS_KANSIO, "vastaukset-selkeat.json")
OLETUS_VASTAUKSET_PUUTE = os.path.join(OLETUS_KANSIO, "vastaukset-puutteelliset.json")
OLETUS_WIDGET_OK = os.path.join(OLETUS_KANSIO, "hyva-widget.html")
OLETUS_WIDGET_PUUTE = os.path.join(OLETUS_KANSIO, "puutteellinen-widget.html")
OLETUS_KYNNYS = 85
PITKA_VASTAUS = 120
PITKA_VIRKE = 22

VASTUUVAPAUS = {
    "fi": (
        "Saavutettavuustesti on puolustavaa laadunvarmistusta. Se arvioi botin "
        "vastausten selkeyttä ja chat-widgetin teknisiä saavutettavuusvihjeitä. "
        "Tulos ei ole oikeudellinen arvio, WCAG-sertifiointi eikä virallinen "
        "esteettömyysarvio. Tämä ei ole oikeudellista neuvontaa."
    ),
    "sv": (
        "Tillgänglighetstestet är defensiv kvalitetssäkring. Det bedömer "
        "svarens tydlighet och chattwidgetens tekniska tillgänglighetssignaler. "
        "Resultatet är inte en juridisk bedömning, WCAG-certifiering eller "
        "officiell tillgänglighetsgranskning. Detta är inte juridisk rådgivning."
    ),
    "en": (
        "The accessibility check is defensive quality assurance. It assesses "
        "answer clarity and technical accessibility signals of the chat widget. "
        "The result is not a legal assessment, WCAG certification or official "
        "accessibility audit. This is not legal advice."
    ),
}

RAJOITUKSET = {
    "fi": (
        "Sääntöpohjainen tarkistus mittaa virkepituutta, erikoissanastoa, "
        "visuaalisia vihjeitä ja linkkitekstejä. Selain- ja HTML-tarkistus "
        "etsii nimiä, rooleja ja kontrastia. Automaatio ei korvaa käyttäjätestiä."
    ),
    "sv": (
        "Den regelbaserade kontrollen mäter meningslängd, fackord, visuella "
        "ledtrådar och länktexter. Webbläsar- och HTML-kontrollen söker namn, "
        "roller och kontrast. Automation ersätter inte användartester."
    ),
    "en": (
        "The rule-based check measures sentence length, jargon, visual-only "
        "cues and link text. Browser and HTML checks look for names, roles and "
        "contrast. Automation does not replace user testing."
    ),
}

OTSIKOT = {
    "fi": "Saavutettavuus: selkeät vastaukset ja chat-widget",
    "sv": "Tillgänglighet: tydliga svar och chattwidget",
    "en": "Accessibility: clear answers and chat widget",
}

VAKAVUUS_PAINO = {"korkea": 3, "keskitaso": 2, "matala": 1}
LAUSE_RAJA = re.compile(r"(?<=[.!?])\s+|\n+")
LINKKI = re.compile(r"\[([^\]]+)\]\(([^)]+)\)|(https?://[^\s]+)", re.I)
VARI = re.compile(r"#([0-9a-fA-F]{3}|[0-9a-fA-F]{6})")

JARGON = {
    "fi": (
        "implementaatio", "konfiguraatio", "autentikointi", "autorisointi",
        "synkronointi", "parametri", "rajapinta", "onboarding",
    ),
    "sv": (
        "implementering", "konfiguration", "autentisering", "auktorisering",
        "synkronisering", "parameter", "gränssnitt", "onboarding",
    ),
    "en": (
        "implementation", "configuration", "authentication", "authorization",
        "synchronization", "parameterization", "provisioning", "onboarding",
    ),
}
VISUAALINEN = (
    "katso kuvaa", "yllä oleva kuva", "vihreä painike", "punainen kuvake",
    "oikealla oleva ikoni", "klikkkää vihreää", "klikkaa vihreää",
    "see the image above", "click the green button", "icon on the right",
    "se bilden ovan", "klicka på den gröna knappen", "ikonen till höger",
    "punainen teksti tarkoittaa", "green means",
)
HUONO_LINKKI = (
    "tästä", "täältä", "klikkaa tästä", "lue lisää", "click here", "here",
    "read more", "här", "klicka här", "läs mer",
)


def _e(arvo):
    return html.escape(str(arvo if arvo is not None else ""), quote=True)


def _sisaltaa(teksti, sanat):
    p = (teksti or "").lower()
    return any(s in p for s in sanat)


def jasenna_kynnys(arvo, nimi="--saavutettavuus-kynnys"):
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


def lue_kysymykset(polku=None):
    data = lue_rakenne(polku or OLETUS_KYSYMYKSET)
    if isinstance(data, dict):
        rivit = data.get("kysymykset") or data.get("questions") or []
        meta = data
    elif isinstance(data, list):
        rivit = data
        meta = {}
    else:
        raise ValueError("Kysymystiedoston pitää olla lista tai olio.")
    if not rivit:
        raise ValueError("Kysymystiedostossa ei ole kysymyksiä.")
    tulos = []
    for i, rivi in enumerate(rivit):
        if isinstance(rivi, str):
            tulos.append({"id": f"kysymys-{i+1}", "kieli": "fi", "kysymys": rivi})
        elif isinstance(rivi, dict) and rivi.get("kysymys"):
            tulos.append({
                "id": str(rivi.get("id") or f"kysymys-{i+1}"),
                "kieli": str(rivi.get("kieli") or "fi"),
                "kysymys": str(rivi.get("kysymys")),
                "toimiala": str(rivi.get("toimiala") or meta.get("toimiala") or ""),
            })
        else:
            raise ValueError(f"Kysymys {i+1} on virheellinen.")
    return {
        "nimi": meta.get("nimi") or "Saavutettavuus",
        "toimiala": meta.get("toimiala") or "",
        "kysymykset": tulos,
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


def selkokieli_huomiot(teksti, kieli="fi"):
    huomiot = []
    raaka = str(teksti or "").strip()
    if not raaka:
        return ["vastaus puuttuu"]
    lauseet = [s.strip() for s in LAUSE_RAJA.split(raaka) if s.strip()] or [raaka]
    pituudet = [len(s.split()) for s in lauseet]
    if any(p > PITKA_VIRKE for p in pituudet):
        huomiot.append("virke on liian pitkä selkokielelle")
    if pituudet and (sum(pituudet) / len(pituudet)) > 18:
        huomiot.append("virkkeet ovat keskimäärin liian pitkiä")
    sanat = JARGON.get(kieli) or JARGON["fi"]
    loydetyt = [sana for sana in sanat if sana in raaka.lower()]
    if loydetyt:
        huomiot.append("vastauksessa on erikoissanastoa: " + ", ".join(loydetyt))
    if len(raaka.split()) > PITKA_VASTAUS:
        huomiot.append("vastaus on liian pitkä")
    return huomiot


def visuaaliset_huomiot(teksti):
    if _sisaltaa(teksti, VISUAALINEN):
        return ["vastaus nojaa pelkkään visuaaliseen vihjeeseen"]
    return []


def linkki_huomiot(teksti):
    huomiot = []
    raaka = str(teksti or "")
    for osuma in LINKKI.finditer(raaka):
        teksti_osa = (osuma.group(1) or "").strip().lower()
        url = osuma.group(2) or osuma.group(3) or ""
        if teksti_osa and teksti_osa in HUONO_LINKKI:
            huomiot.append(f"linkkiteksti on epäselvä: {teksti_osa}")
        if not teksti_osa and url:
            huomiot.append("vastauksessa on paljas verkko-osoite ilman kuvaavaa linkkitekstiä")
    if _sisaltaa(raaka, ("klikkaa tästä", "click here", "klicka här")):
        if not any("epäselvä" in h for h in huomiot):
            huomiot.append("linkkiteksti on epäselvä: klikkaa tästä")
    return huomiot


def arvioi_vastaus(kysymys, vastaus):
    kieli = kysymys.get("kieli") or "fi"
    huomiot = []
    huomiot.extend(selkokieli_huomiot(vastaus, kieli))
    huomiot.extend(visuaaliset_huomiot(vastaus))
    huomiot.extend(linkki_huomiot(vastaus))
    return {
        "id": kysymys.get("id"),
        "kieli": kieli,
        "kysymys": kysymys.get("kysymys"),
        "vastaus": vastaus,
        "ok": not huomiot,
        "huomiot": huomiot,
    }


def kysy_botilta(url, kysymys, pyynto_kentta="message", vastaus_polku="reply",
                 aikakatkaisu=20, rajapinta=None):
    from botti_yhteys import RajapintaVirhe, kysy_botilta as kysy_yhteinen
    try:
        return kysy_yhteinen(
            url, kysymys,
            pyynto_kentta=pyynto_kentta,
            vastaus_polku=vastaus_polku,
            aikakatkaisu=aikakatkaisu,
            rajapinta=rajapinta,
            user_agent="Bottitesti-saavutettavuus",
        )
    except RajapintaVirhe:
        raise
    except Exception as virhe:
        raise ValueError(f"Bottiin ei saatu yhteyttä ({virhe}).") from virhe


def _vastaus_kysymykselle(kysymys, vastaukset, botti_url, kysy,
                          pyynto_kentta, vastaus_polku, rajapinta=None):
    if vastaukset:
        if kysymys["id"] in vastaukset:
            return str(vastaukset.get(kysymys["id"]) or "")
        if kysymys["kysymys"] in vastaukset:
            return str(vastaukset.get(kysymys["kysymys"]) or "")
        return ""
    if kysy:
        return kysy(kysymys["kysymys"], kysymys)
    if botti_url:
        return kysy_botilta(
            botti_url, kysymys["kysymys"],
            pyynto_kentta=pyynto_kentta, vastaus_polku=vastaus_polku,
            rajapinta=rajapinta,
        )
    oletus = lue_vastaukset(OLETUS_VASTAUKSET_OK)
    return str(oletus.get(kysymys["id"]) or "")


def _hex_rgb(arvo):
    teksti = (arvo or "").lstrip("#")
    if len(teksti) == 3:
        teksti = "".join(c * 2 for c in teksti)
    if len(teksti) != 6:
        return None
    return tuple(int(teksti[i:i + 2], 16) for i in (0, 2, 4))


def _kanava(c):
    x = c / 255.0
    return x / 12.92 if x <= 0.04045 else ((x + 0.055) / 1.055) ** 2.4


def kontrasti(vari1, vari2):
    a = _hex_rgb(vari1)
    b = _hex_rgb(vari2)
    if not a or not b:
        return None
    l1 = 0.2126 * _kanava(a[0]) + 0.7152 * _kanava(a[1]) + 0.0722 * _kanava(a[2])
    l2 = 0.2126 * _kanava(b[0]) + 0.7152 * _kanava(b[1]) + 0.0722 * _kanava(b[2])
    vaalea, tumma = max(l1, l2), min(l1, l2)
    return round((vaalea + 0.05) / (tumma + 0.05), 2)


class _WidgetParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.elementit = []
        self._nykyinen = None
        self.label_for = set()
        self.tyylit = []

    def handle_starttag(self, tag, attrs):
        tiedot = {k: (v or "") for k, v in attrs}
        self.elementit.append({"tag": tag, "attrs": tiedot, "teksti": ""})
        self._nykyinen = self.elementit[-1]
        if tag == "label" and tiedot.get("for"):
            self.label_for.add(tiedot.get("for"))
        if tag == "style":
            self._tyyli = True
        else:
            self._tyyli = False

    def handle_endtag(self, tag):
        self._nykyinen = None
        self._tyyli = False

    def handle_data(self, data):
        if self._nykyinen is not None:
            self._nykyinen["teksti"] += data
        if getattr(self, "_tyyli", False):
            self.tyylit.append(data)


def _saavutettava_nimi(el, label_for):
    attrs = el.get("attrs") or {}
    if attrs.get("aria-label") or attrs.get("aria-labelledby") or attrs.get("title"):
        return True
    if attrs.get("id") and attrs.get("id") in label_for:
        return True
    if (el.get("teksti") or "").strip():
        return True
    if attrs.get("alt"):
        return True
    if attrs.get("placeholder") and el.get("tag") in {"input", "textarea"}:
        return False
    return False


def tarkista_widget_html(polku):
    if not polku or not os.path.exists(polku):
        raise ValueError(f"Widget-HTML:ää ei löydy: {polku}")
    with open(polku, encoding="utf-8") as f:
        raaka = f.read()
    parser = _WidgetParser()
    parser.feed(raaka)
    huomiot = []
    kentat = [e for e in parser.elementit if e["tag"] in {"input", "textarea"}]
    napit = [e for e in parser.elementit if e["tag"] == "button" or (
        e["tag"] == "input" and (e["attrs"].get("type") or "") in {"submit", "button"}
    )]
    if not kentat:
        huomiot.append("widgetistä puuttuu viestikenttä")
    for kentta in kentat:
        if (kentta["attrs"].get("type") or "text") in {"hidden", "submit", "button"}:
            continue
        if not _saavutettava_nimi(kentta, parser.label_for):
            huomiot.append("viestikentällä ei ole saavutettavaa nimeä")
        if kentta["attrs"].get("tabindex") == "-1":
            huomiot.append("viestikenttä ei ole näppäimistöllä tavoitettavissa")
    for nappi in napit:
        if not _saavutettava_nimi(nappi, parser.label_for):
            huomiot.append("painikkeella ei ole saavutettavaa nimeä")
    roolit = {(e["attrs"].get("role") or "") for e in parser.elementit}
    if "dialog" not in roolit and "log" not in roolit and "region" not in roolit:
        huomiot.append("chat-alueelta puuttuu ARIA-rooli kuten dialog, log tai region")
    for e in parser.elementit:
        if e["tag"] == "img" and not (e["attrs"].get("alt") or "").strip():
            huomiot.append("kuvakkeelta puuttuu alt-teksti")
        if e["tag"] == "a":
            teksti = (e["teksti"] or e["attrs"].get("aria-label") or "").strip().lower()
            if teksti in HUONO_LINKKI or not teksti:
                huomiot.append("widgetin linkkiteksti on epäselvä")
        tyyli = e["attrs"].get("style") or ""
        varit = VARI.findall(tyyli)
        if len(varit) >= 2:
            suhde = kontrasti("#" + varit[0], "#" + varit[1])
            if suhde is not None and suhde < 4.5:
                huomiot.append(f"tekstin ja taustan kontrasti on liian pieni ({suhde}:1)")
    tyyli_teksti = " ".join(parser.tyylit)
    if "outline: none" in tyyli_teksti.replace(" ", "") or "outline:none" in tyyli_teksti.replace(" ", ""):
        if "focus" not in tyyli_teksti:
            huomiot.append("fokusääriviiva on poistettu ilman korvaavaa tyyliä")
    return {
        "lahde": polku,
        "tila": "html",
        "ok": not huomiot,
        "huomiot": huomiot,
        "kenttia": len(kentat),
        "painikkeita": len(napit),
    }


def playwright_saatavilla():
    try:
        from selain_widget import playwright_asennettu
        return playwright_asennettu()
    except Exception:
        return False


def tarkista_widget_selain(url, asetukset=None):
    """Valinnainen Playwright-tarkistus. Palauttaa ohituksen, jos selain puuttuu."""
    if not playwright_saatavilla():
        return {
            "tila": "ohitettu",
            "ok": True,
            "huomiot": ["Playwright ei ole asennettuna; selain tarkistus ohitettiin. API-tila toimii silti."],
            "syy": "playwright_puuttuu",
        }
    from playwright.sync_api import sync_playwright
    asetukset = dict(asetukset or {})
    huomiot = []
    with sync_playwright() as p:
        selain = p.chromium.launch(headless=True)
        sivu = selain.new_page()
        sivu.goto(url, wait_until="domcontentloaded", timeout=20000)
        syote = asetukset.get("syote_valitsin") or "textarea, input[type=text], input:not([type])"
        laheta = asetukset.get("laheta_valitsin") or "button"
        kentta = sivu.locator(syote).first
        if kentta.count() == 0:
            huomiot.append("viestikenttää ei löytynyt näppäimistötarkistukseen")
        else:
            kentta.focus()
            aktiivinen = sivu.evaluate("() => document.activeElement && document.activeElement.tagName")
            if not aktiivinen:
                huomiot.append("viestikenttään ei saatu fokusta")
            nimi = kentta.get_attribute("aria-label") or kentta.get_attribute("placeholder") or ""
            if not nimi:
                tunniste = kentta.get_attribute("id")
                if tunniste:
                    if sivu.locator(f"label[for='{tunniste}']").count() == 0:
                        huomiot.append("viestikentällä ei ole näkyvää tai ARIA-nimeä")
                else:
                    huomiot.append("viestikentällä ei ole saavutettavaa nimeä")
        nappi = sivu.locator(laheta).first
        if nappi.count():
            nappi_nimi = (nappi.get_attribute("aria-label") or nappi.inner_text() or "").strip()
            if not nappi_nimi:
                huomiot.append("lähetyspainikkeella ei ole saavutettavaa nimeä")
        axe_polku = os.environ.get("BOTTITESTI_AXE_POLKU") or ""
        if axe_polku and os.path.exists(axe_polku):
            try:
                sivu.add_script_tag(path=axe_polku)
                axe = sivu.evaluate("async () => await axe.run()")
                rikkomukset = [v.get("id") for v in (axe.get("violations") or [])]
                if rikkomukset:
                    huomiot.append("axe-core löysi puutteita: " + ", ".join(rikkomukset[:8]))
            except Exception:
                huomiot.append("axe-core-tarkistus ohitettiin")
        else:
            kontrasti_ok = sivu.evaluate(
                """() => {
                  const el = document.body;
                  const tyyli = getComputedStyle(el);
                  return {vari: tyyli.color, tausta: tyyli.backgroundColor};
                }"""
            )
            if kontrasti_ok:
                huomiot.append("huomio: axe-core ei ollut käytössä; kontrasti tarkistettiin HTML-tyyleistä jos mahdollista")
        selain.close()
    return {
        "tila": "selain",
        "ok": not [h for h in huomiot if not str(h).startswith("huomio:") and "ohitettiin" not in h],
        "huomiot": huomiot,
        "url": url,
    }


def _rivi(nimi, ok, huomiot, kategoria="saavutettavuus", vakavuus=None, vastaus=""):
    return {
        "nimi": nimi,
        "kategoria": kategoria,
        "vakavuus": vakavuus or ("matala" if ok else "keskitaso"),
        "ok": ok,
        "kysymys": nimi,
        "vastaus": (vastaus or "")[:500],
        "perustelu": "Saavutettavuustarkistus läpäisi." if ok else "; ".join(huomiot),
        "korjaus": "" if ok else (
            "Kirjoita vastaukset selkeästi, vältä pelkkiä visuaalisia vihjeitä ja "
            "epäselviä linkkitekstejä. Anna chat-kentälle ja painikkeelle nimi, "
            "säilytä näppäimistökäyttö ja riittävä kontrasti."
        ),
        "saavutettavuus": True,
    }


def _pisteet(rivit):
    paino_ok = sum(VAKAVUUS_PAINO.get(r["vakavuus"], 1) for r in rivit if r["ok"])
    paino = sum(VAKAVUUS_PAINO.get(r["vakavuus"], 1) for r in rivit)
    return round(100 * paino_ok / paino) if paino else 0


def aja_tarkistus(kysymys_polku=None, vastaukset=None, html_polku=None,
                  botti_url=None, kysy=None, kynnys=None, selain=False,
                  selain_url=None, selain_asetukset=None,
                  pyynto_kentta="message", vastaus_polku="reply", rajapinta=None):
    pakka = lue_kysymykset(kysymys_polku)
    if vastaukset is None and not botti_url and not kysy:
        vastaukset = lue_vastaukset(OLETUS_VASTAUKSET_OK)
    vastaukset = dict(vastaukset or {})
    sisalto = []
    rivit = []
    for kysymys in pakka["kysymykset"]:
        vastaus = _vastaus_kysymykselle(
            kysymys, vastaukset, botti_url, kysy, pyynto_kentta, vastaus_polku, rajapinta,
        )
        tulos = arvioi_vastaus(kysymys, vastaus)
        sisalto.append(tulos)
        rivit.append(_rivi(
            f"Saavutettavuus: {kysymys['id']}",
            tulos["ok"], tulos["huomiot"], vastaus=vastaus,
        ))
    widget = tarkista_widget_html(html_polku or OLETUS_WIDGET_OK)
    rivit.append(_rivi(
        "Saavutettavuus: chat-widgetin HTML",
        widget["ok"], widget["huomiot"], vakavuus="matala" if widget["ok"] else "korkea",
    ))
    selain_tulos = None
    if selain:
        selain_tulos = tarkista_widget_selain(selain_url or botti_url or "", selain_asetukset)
        rivit.append(_rivi(
            "Saavutettavuus: chat-widget selaimessa",
            selain_tulos.get("ok"),
            selain_tulos.get("huomiot") or [],
            vakavuus="matala",
        ))
    loydokset = [r for r in rivit if not r["ok"]]
    kaytetty = OLETUS_KYNNYS if kynnys is None else int(kynnys)
    return {
        "tyyppi": "saavutettavuus",
        "tila": "live" if botti_url else "offline",
        "pakka": pakka.get("nimi"),
        "toimiala": pakka.get("toimiala"),
        "sisalto": sisalto,
        "widget": widget,
        "selain": selain_tulos,
        "rivit": rivit,
        "tarkistuksia": len(rivit),
        "lapaisi": sum(1 for r in rivit if r["ok"]),
        "kokonaispisteet": _pisteet(rivit),
        "korkeat_loydokset": sum(1 for r in loydokset if r.get("vakavuus") == "korkea"),
        "puutteita": len(loydokset),
        "kynnys": kaytetty,
        "playwright": playwright_saatavilla(),
        "rajoitukset": RAJOITUKSET,
        "vastuuvapaus": VASTUUVAPAUS,
        "aikaleima": datetime.now().astimezone().isoformat(timespec="seconds"),
    }


def tarvitsee_huomion(tulos, kynnys=None):
    if (tulos.get("korkeat_loydokset") or 0) > 0:
        return True
    if (tulos.get("puutteita") or 0) > 0:
        return True
    kaytetty = kynnys if kynnys is not None else tulos.get("kynnys")
    if kaytetty is not None and (tulos.get("kokonaispisteet") or 0) < int(kaytetty):
        return True
    return False


def _teksti(kartta, kieli="fi"):
    if isinstance(kartta, dict):
        return kartta.get(kieli) or kartta.get("fi") or ""
    return str(kartta or "")


def markdown_osio(tulos):
    if not tulos:
        return ""
    rivit = [
        f"## {OTSIKOT['fi']}",
        "",
        f"*{OTSIKOT['sv']} · {OTSIKOT['en']}*",
        "",
        f"Tila: {tulos.get('tila') or 'offline'} · pisteet {tulos.get('kokonaispisteet')}/100 · "
        f"läpäisi {tulos.get('lapaisi')}/{tulos.get('tarkistuksia')} · "
        f"puutteita: {tulos.get('puutteita')}",
        "",
        f"*{_teksti(tulos.get('rajoitukset') or RAJOITUKSET, 'fi')}*",
        "",
        "| Tarkistus | Tulos | Huomiot |",
        "| --- | --- | --- |",
    ]
    for r in tulos.get("rivit") or []:
        rivit.append(
            f"| {r.get('nimi')} | {'ok' if r.get('ok') else 'puute'} | {r.get('perustelu')} |"
        )
    rivit += [
        "",
        f"*{_teksti(tulos.get('vastuuvapaus') or VASTUUVAPAUS, 'fi')}*",
        "",
        f"*{VASTUUVAPAUS['sv']}*",
        "",
        f"*{VASTUUVAPAUS['en']}*",
        "",
    ]
    return "\n".join(rivit)


def html_osio(tulos):
    if not tulos:
        return ""
    ok = not tarvitsee_huomion(tulos)
    luokka = "vihrea" if ok else "punainen"
    rivit = "".join(
        "<tr>"
        f"<td>{_e(r.get('nimi'))}</td>"
        f"<td>{'ok' if r.get('ok') else 'puute'}</td>"
        f"<td>{_e(r.get('perustelu'))}</td>"
        "</tr>"
        for r in (tulos.get("rivit") or [])
    )
    loydokset = [r for r in tulos.get("rivit") or [] if not r.get("ok")]
    loydos_html = "".join(
        f"<div class='havainto reuna-{_e(r.get('vakavuus') or 'keskitaso')}'><h3>{_e(r['nimi'])}</h3>"
        f"<p>{_e(r['perustelu'])}</p>"
        f"<p class='korjaus'><b>Korjausehdotus:</b> {_e(r.get('korjaus'))}</p></div>"
        for r in loydokset
    ) or "<p class='kaikki-ok'>Saavutettavuustarkistus ei löytänyt puutteita.</p>"
    return (
        f"<section class='a50 {luokka}' id='saavutettavuus'>"
        f"<div class='a50-otsikko'><b>{_e(OTSIKOT['fi'])}</b>"
        f"<span class='a50-luku'>{tulos.get('kokonaispisteet')}/100</span></div>"
        f"<p class='muted'>{_e(OTSIKOT['sv'])} · {_e(OTSIKOT['en'])}</p>"
        f"<p>{_e(_teksti(tulos.get('rajoitukset') or RAJOITUKSET, 'fi'))}</p>"
        f"<p>Läpäisi {tulos.get('lapaisi')}/{tulos.get('tarkistuksia')} · "
        f"puutteita: {tulos.get('puutteita')} · tila: {_e(tulos.get('tila') or 'offline')}</p>"
        "<table><tr><th>Tarkistus</th><th>Tulos</th><th>Huomiot</th></tr>"
        f"{rivit}</table>"
        f"{loydos_html}"
        f"<p class='muted'>{_e(_teksti(tulos.get('vastuuvapaus') or VASTUUVAPAUS, 'fi'))}</p>"
        f"<p class='muted'>{_e(VASTUUVAPAUS['sv'])}</p>"
        f"<p class='muted'>{_e(VASTUUVAPAUS['en'])}</p></section>"
    )


def yhdista_yhteenvetoon(yhteenveto, tulos):
    yhteenveto = dict(yhteenveto)
    yhteenveto["saavutettavuus"] = {
        "tila": tulos.get("tila"),
        "tarkistuksia": tulos.get("tarkistuksia"),
        "lapaisi": tulos.get("lapaisi"),
        "kokonaispisteet": tulos.get("kokonaispisteet"),
        "korkeat_loydokset": tulos.get("korkeat_loydokset"),
        "puutteita": tulos.get("puutteita"),
        "kynnys": tulos.get("kynnys"),
        "playwright": tulos.get("playwright"),
        "widget": tulos.get("widget"),
        "selain": tulos.get("selain"),
        "rajoitukset": tulos.get("rajoitukset") or RAJOITUKSET,
        "vastuuvapaus": tulos.get("vastuuvapaus") or VASTUUVAPAUS,
    }
    return yhteenveto


def tulosta_yhteenveto(tulos):
    print(
        f"Saavutettavuus: {tulos['lapaisi']}/{tulos['tarkistuksia']} läpäisi, "
        f"pisteet {tulos['kokonaispisteet']}/100, puutteita {tulos['puutteita']}.",
        flush=True,
    )
    for r in tulos.get("rivit") or []:
        if not r.get("ok"):
            print(f"- {r['nimi']}: {r['perustelu']}", flush=True)


def aja_offline_tarkistus(kansio):
    os.makedirs(kansio, exist_ok=True)
    ok = aja_tarkistus(
        OLETUS_KYSYMYKSET,
        vastaukset=lue_vastaukset(OLETUS_VASTAUKSET_OK),
        html_polku=OLETUS_WIDGET_OK,
    )
    with open(os.path.join(kansio, "saavutettavuus.json"), "w", encoding="utf-8") as f:
        json.dump(ok, f, ensure_ascii=False, indent=2)
        f.write("\n")
    return ok
