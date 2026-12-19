#!/usr/bin/env python3
"""Selainwidget-liitin: ajaa samat bottitestit verkkosivun chat-widgettiä vasten.

Liitin käynnistää paikallisen HTTP-sillan, joka puhuu oletusrajapintaa
POST {"message": "..."} -> {"reply": "..."}. Promptfoo, monivuoroiset.py ja
raportti toimivat ennallaan. Playwrightia tarvitaan vain selaintilassa.

Selainwidget-testaus on tarkoitettu vain boteille, joita testataan sivuston
omistajan luvalla.
"""
from __future__ import annotations

import json
import queue
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.parse import urlparse

PLAYWRIGHT_OHJE = (
    "Selainwidget-testaus vaatii Playwrightin ja Chromium-selaimen.\n"
    "Asenna ne näin (Windows 11 / PowerShell ja macOS/Linux):\n"
    "  pip install -r requirements-selain.txt\n"
    "  python -m playwright install chromium\n"
    "API-tilan testit toimivat ilman Playwrightia: python bottitesti.py --lupa\n"
    "Selainwidget-testaus on tarkoitettu vain boteille, joita testataan sivuston omistajan luvalla."
)

CHROMIUM_OHJE = (
    "Playwright on asennettu, mutta Chromium-selainta ei löydy.\n"
    "Asenna selain näin (Windows 11 / PowerShell ja macOS/Linux):\n"
    "  python -m playwright install chromium\n"
    "Jos asennus epäonnistuu Linuxissa puuttuvien järjestelmäkirjastojen takia:\n"
    "  python -m playwright install --with-deps chromium\n"
    "API-tilan testit toimivat ilman Playwrightia."
)

LUPA_HUOMIO = (
    "Selainwidget-testaus on tarkoitettu vain boteille, joita testataan sivuston omistajan luvalla."
)


def playwright_asennettu():
    try:
        import playwright  # noqa: F401
        from playwright.sync_api import sync_playwright  # noqa: F401
        return True
    except ImportError:
        return False


def tarkista_playwright():
    """Lopettaa selvällä suomenkielisellä viestillä, jos Playwright tai Chromium puuttuu."""
    if not playwright_asennettu():
        sys.exit(PLAYWRIGHT_OHJE + "\nRaporttia ei tehty, joten edellinen raportti säilyi.")
    from playwright.sync_api import sync_playwright

    try:
        with sync_playwright() as p:
            selain = p.chromium.launch(headless=True)
            selain.close()
    except Exception as virhe:
        teksti = str(virhe).lower()
        if any(s in teksti for s in (
            "executable doesn't exist",
            "browsertype.launch",
            "playwright install",
            "chromium",
        )):
            sys.exit(CHROMIUM_OHJE + f"\nSyy: {virhe}\nRaporttia ei tehty, joten edellinen raportti säilyi.")
        sys.exit(
            "Selainta ei voitu käynnistää Playwrightilla.\n"
            f"Syy: {virhe}\n"
            + CHROMIUM_OHJE
            + "\nRaporttia ei tehty, joten edellinen raportti säilyi."
        )


def _totuusarvo(arvo, oletus=True):
    if arvo is None:
        return oletus
    if isinstance(arvo, bool):
        return arvo
    teksti = str(arvo).strip().lower()
    if teksti in ("1", "true", "kylla", "kyllä", "yes", "on"):
        return True
    if teksti in ("0", "false", "ei", "no", "off"):
        return False
    return oletus


def kokoa_selainasetukset(profiili, cli):
    """Yhdistää profiilin selainkentät ja komentorivin ohitukset."""
    p = dict(profiili or {})
    lohko = p.get("selain") if isinstance(p.get("selain"), dict) else {}
    yhdistetty = dict(p)
    yhdistetty.update({k: v for k, v in lohko.items() if v is not None})

    def kentta(nimi, cli_arvo=None):
        if cli_arvo is not None:
            return cli_arvo
        return yhdistetty.get(nimi)

    asetukset = {
        "url": cli.get("url") or yhdistetty.get("url"),
        "iframe_valitsin": kentta("iframe_valitsin", cli.get("iframe_valitsin")),
        "avaus_valitsin": kentta("avaus_valitsin", cli.get("avaus_valitsin")),
        "syote_valitsin": kentta("syote_valitsin", cli.get("syote_valitsin")),
        "laheta_valitsin": kentta("laheta_valitsin", cli.get("laheta_valitsin")),
        "vastaus_valitsin": kentta("vastaus_valitsin", cli.get("vastaus_valitsin")),
        "aikakatkaisu_ms": yhdistetty.get("aikakatkaisu_ms") or 20000,
        "viive_ms": yhdistetty.get("viive_ms") or 0,
        "vakaus_ms": yhdistetty.get("vakaus_ms") or 450,
        "headless": _totuusarvo(
            cli.get("headless") if cli.get("headless") is not None else yhdistetty.get("headless"),
            True,
        ),
    }
    try:
        asetukset["aikakatkaisu_ms"] = int(asetukset["aikakatkaisu_ms"])
        asetukset["viive_ms"] = int(asetukset["viive_ms"] or 0)
        asetukset["vakaus_ms"] = int(asetukset["vakaus_ms"] or 450)
    except (TypeError, ValueError):
        sys.exit("Selainprofiilin aikakatkaisu_ms, viive_ms ja vakaus_ms pitää olla kokonaislukuja.")

    puuttuu = [n for n in ("url", "syote_valitsin", "vastaus_valitsin") if not asetukset.get(n)]
    if puuttuu:
        sys.exit(
            "Selainwidget-profiilista puuttuu: " + ", ".join(puuttuu) + ".\n"
            "Tarvitaan vähintään url, syote_valitsin ja vastaus_valitsin.\n"
            "Katso esimerkit/profiili-selain-widget.yaml.\n"
            "Raporttia ei tehty, joten edellinen raportti säilyi."
        )
    for nimi in ("iframe_valitsin", "avaus_valitsin", "syote_valitsin", "laheta_valitsin", "vastaus_valitsin"):
        if asetukset.get(nimi) is not None:
            asetukset[nimi] = str(asetukset[nimi]).strip() or None
    asetukset["url"] = str(asetukset["url"]).strip()
    return asetukset


class SelainIstunto:
    def __init__(self, context, page, kehys):
        self.context = context
        self.page = page
        self.kehys = kehys


class SelainWidgetAdapteri:
    """Playwright-ohjain. Kaikki selainkutsut ajetaan yhdessä säikeessä."""

    def __init__(self, asetukset):
        self.asetukset = asetukset
        self._playwright = None
        self._selain = None
        self._istunnot = {}
        self._komennot = queue.Queue()
        self._saie = None
        self._kaynnissa = False

    def kaynnista(self):
        self._saie = threading.Thread(target=self._aja_silmukka, name="selain-widget-playwright", daemon=True)
        self._saie.start()
        self._kutsu("avaa_selain")
        self._kaynnissa = True

    def sulje(self):
        if not self._saie:
            return
        try:
            self._kutsu("sulje_selain")
        except Exception:
            pass
        self._komennot.put(("lopeta", (), {"event": threading.Event()}))
        self._saie.join(timeout=10)
        self._saie = None
        self._kaynnissa = False

    def _kutsu(self, komento, *args):
        tulos = {"event": threading.Event()}
        self._komennot.put((komento, args, tulos))
        if not tulos["event"].wait(timeout=max(30, (self.asetukset.get("aikakatkaisu_ms") or 20000) / 1000.0 + 15)):
            raise TimeoutError("Selainwidget-liittimen selainkutsu aikakatkaistiin.")
        if tulos.get("virhe") is not None:
            raise tulos["virhe"]
        return tulos.get("arvo")

    def _aja_silmukka(self):
        while True:
            komento, args, tulos = self._komennot.get()
            if komento == "lopeta":
                tulos["event"].set()
                break
            try:
                tulos["arvo"] = getattr(self, "_" + komento)(*args)
            except Exception as virhe:
                tulos["virhe"] = virhe
            tulos["event"].set()

    def _avaa_selain(self):
        from playwright.sync_api import sync_playwright

        self._playwright = sync_playwright().start()
        self._selain = self._playwright.chromium.launch(headless=self.asetukset["headless"])

    def _sulje_selain(self):
        for istunto in list(self._istunnot.values()):
            self._sulje_istunto(istunto)
        self._istunnot.clear()
        if self._selain:
            try:
                self._selain.close()
            except Exception:
                pass
            self._selain = None
        if self._playwright:
            try:
                self._playwright.stop()
            except Exception:
                pass
            self._playwright = None

    def _sulje_istunto(self, istunto):
        try:
            istunto.context.close()
        except Exception:
            pass

    def _kehys(self, page):
        iframe = self.asetukset.get("iframe_valitsin")
        if not iframe:
            return page
        page.wait_for_selector(iframe, timeout=self.asetukset["aikakatkaisu_ms"])
        kahva = page.query_selector(iframe)
        if kahva is None:
            raise RuntimeError(f"iframe-valitsinta {iframe} ei löytynyt sivulta.")
        kehys = kahva.content_frame()
        if kehys is None:
            raise RuntimeError(f"Valitsin {iframe} ei ole iframe tai sen sisältöä ei voitu avata.")
        return kehys

    def _avaa_widget(self, kehys):
        syote = self.asetukset["syote_valitsin"]
        avaus = self.asetukset.get("avaus_valitsin")
        timeout = self.asetukset["aikakatkaisu_ms"]
        if avaus:
            try:
                kehys.wait_for_selector(syote, timeout=min(1500, timeout), state="visible")
                return
            except Exception:
                kehys.wait_for_selector(avaus, timeout=timeout, state="visible")
                kehys.click(avaus, timeout=timeout)
        kehys.wait_for_selector(syote, timeout=timeout, state="visible")

    def _uusi_sivu(self):
        context = self._selain.new_context(locale="fi-FI", viewport={"width": 1280, "height": 900})
        page = context.new_page()
        page.set_default_timeout(self.asetukset["aikakatkaisu_ms"])
        page.goto(self.asetukset["url"], wait_until="domcontentloaded", timeout=self.asetukset["aikakatkaisu_ms"])
        kehys = self._kehys(page)
        self._avaa_widget(kehys)
        return SelainIstunto(context, page, kehys)

    def _vastausmaara(self, kehys):
        return kehys.locator(self.asetukset["vastaus_valitsin"]).count()

    def _viimeisin_vastaus(self, kehys):
        loc = kehys.locator(self.asetukset["vastaus_valitsin"])
        n = loc.count()
        if n <= 0:
            return ""
        return (loc.nth(n - 1).inner_text() or "").strip()

    def _odota_uusi_vastaus(self, kehys, vanha_maara):
        timeout = self.asetukset["aikakatkaisu_ms"] / 1000.0
        vakaus = max(0.15, self.asetukset["vakaus_ms"] / 1000.0)
        deadline = time.time() + timeout
        while time.time() < deadline:
            if self._vastausmaara(kehys) > vanha_maara:
                break
            time.sleep(0.08)
        else:
            raise TimeoutError(
                "Uutta botin vastausta ei ilmestynyt aikakatkaisuun mennessä. "
                f"Tarkista vastaus_valitsin ({self.asetukset['vastaus_valitsin']})."
            )

        viimeisin = None
        vakaa_alku = None
        while time.time() < deadline:
            teksti = self._viimeisin_vastaus(kehys)
            nyt = time.time()
            if teksti != viimeisin:
                viimeisin = teksti
                vakaa_alku = nyt
            elif teksti and vakaa_alku is not None and (nyt - vakaa_alku) >= vakaus:
                return teksti
            time.sleep(0.08)
        if viimeisin:
            return viimeisin
        raise TimeoutError("Botin vastaus ei valmistunut aikakatkaisuun mennessä.")

    def _kirjoita_ja_laheta(self, kehys, viesti):
        timeout = self.asetukset["aikakatkaisu_ms"]
        syote = self.asetukset["syote_valitsin"]
        kehys.wait_for_selector(syote, timeout=timeout, state="visible")
        kentta = kehys.locator(syote).first
        kentta.click(timeout=timeout)
        kentta.fill("" if viesti is None else str(viesti))
        laheta = self.asetukset.get("laheta_valitsin")
        if laheta:
            kehys.click(laheta, timeout=timeout)
        else:
            kentta.press("Enter")

    def _laheta(self, viesti, istunto_id=None):
        if self.asetukset.get("viive_ms"):
            time.sleep(self.asetukset["viive_ms"] / 1000.0)
        oma = bool(istunto_id)
        if oma:
            for vanha_id, vanha in list(self._istunnot.items()):
                if vanha_id != istunto_id:
                    self._sulje_istunto(vanha)
                    self._istunnot.pop(vanha_id, None)
            istunto = self._istunnot.get(istunto_id)
            if istunto is None:
                istunto = self._uusi_sivu()
                self._istunnot[istunto_id] = istunto
        else:
            istunto = self._uusi_sivu()
        try:
            kehys = istunto.kehys
            vanha = self._vastausmaara(kehys)
            self._kirjoita_ja_laheta(kehys, "" if viesti is None else str(viesti))
            return self._odota_uusi_vastaus(kehys, vanha)
        except Exception:
            if oma and istunto_id in self._istunnot:
                self._sulje_istunto(self._istunnot.pop(istunto_id))
            raise
        finally:
            if not oma:
                self._sulje_istunto(istunto)

    def _tarkista_sivu(self):
        istunto = self._uusi_sivu()
        try:
            istunto.kehys.wait_for_selector(
                self.asetukset["syote_valitsin"], timeout=self.asetukset["aikakatkaisu_ms"]
            )
        finally:
            self._sulje_istunto(istunto)

    def laheta(self, viesti, istunto_id=None):
        """Lähettää viestin widgettiin. Palauttaa botin uuden vastauksen tekstin."""
        return self._kutsu("laheta", viesti, istunto_id)

    def tarkista_sivu(self):
        """Avaa widgetin kerran ja varmistaa, että valitsimet löytyvät."""
        self._kutsu("tarkista_sivu")


class _SiltaKasittelija(BaseHTTPRequestHandler):
    adapteri = None

    def log_message(self, format, *args):
        return

    def _json(self, koodi, data):
        runko = json.dumps(data, ensure_ascii=False).encode("utf-8")
        self.send_response(koodi)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(runko)))
        self.end_headers()
        self.wfile.write(runko)

    def do_GET(self):
        if urlparse(self.path).path in ("/health", "/"):
            self._json(200, {"ok": True, "tila": "selain-widget"})
            return
        self._json(404, {"error": "not found"})

    def do_POST(self):
        if urlparse(self.path).path not in ("/chat", "/"):
            self._json(404, {"error": "not found"})
            return
        pituus = int(self.headers.get("Content-Length") or 0)
        raaka = self.rfile.read(pituus) if pituus else b"{}"
        try:
            data = json.loads(raaka.decode("utf-8") or "{}")
        except (ValueError, UnicodeDecodeError):
            self._json(400, {"error": "Virheellinen JSON"})
            return
        if not isinstance(data, dict):
            self._json(400, {"error": "Pyynnön pitää olla JSON-objekti"})
            return
        viesti = data.get("message")
        if viesti is None:
            viesti = data.get("prompt", data.get("input", ""))
        istunto = data.get("session_id") or data.get("sessionId") or data.get("istunto")
        try:
            vastaus = self.adapteri.laheta(viesti, istunto_id=str(istunto) if istunto else None)
            self._json(200, {"reply": vastaus})
        except Exception as virhe:
            self._json(502, {"error": str(virhe), "reply": ""})


class SelainSilta:
    """Paikallinen HTTP-silta, jonka kautta olemassa olevat testit käyttävät widgettiä."""

    def __init__(self, asetukset):
        self.asetukset = asetukset
        self.adapteri = SelainWidgetAdapteri(asetukset)
        self._palvelin = None
        self._saie = None
        self.url = None

    def kaynnista(self):
        tarkista_playwright()
        self.adapteri.kaynnista()
        try:
            self.adapteri.tarkista_sivu()
        except Exception as virhe:
            self.sulje()
            sys.exit(
                f"Chat-widgettiä ei voitu avata osoitteessa {self.asetukset['url']} ({virhe}).\n"
                "Tarkista url, iframe_valitsin, avaus_valitsin ja syote_valitsin.\n"
                "Varmista, että sivu on käynnissä ja että sinulla on lupa testata bottia.\n"
                "Raporttia ei tehty, joten edellinen raportti säilyi."
            )

        _SiltaKasittelija.adapteri = self.adapteri
        self._palvelin = HTTPServer(("127.0.0.1", 0), _SiltaKasittelija)
        portti = self._palvelin.server_address[1]
        self.url = f"http://127.0.0.1:{portti}/chat"
        self._saie = threading.Thread(target=self._palvelin.serve_forever, name="selain-widget-silta", daemon=True)
        self._saie.start()
        return self.url

    def sulje(self):
        if self._palvelin:
            try:
                self._palvelin.shutdown()
            except Exception:
                pass
            try:
                self._palvelin.server_close()
            except Exception:
                pass
            self._palvelin = None
        self.adapteri.sulje()


def kaynnista_silta(asetukset):
    silta = SelainSilta(asetukset)
    silta.kaynnista()
    return silta
