#!/usr/bin/env python3
"""Muuntaa Bottitestin HTML-raportin tulostusvalmiiksi A4-PDF:ksi.

Järjestys:
  1. Playwright + Chromium, jos selainwidget-riippuvuudet on asennettu
  2. Playwrightin kautta järjestelmän Chrome tai Edge
  3. Järjestelmän Edge/Chrome/Chromium headless-tilassa (myös Windows 11 ilman Playwrightia)
  4. Jos mikään näistä ei ole käytettävissä, HTML-raportti säilyy ja käyttäjä saa suomenkielisen ohjeen
"""
from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

PDF_OHJE = (
    "PDF-vienti tarvitsee Playwrightin Chromiumin tai järjestelmän Edgen/Chromen.\n"
    "Vaihtoehto A (Playwright):\n"
    "  pip install -r requirements-selain.txt\n"
    "  python -m playwright install chromium\n"
    "Vaihtoehto B: asenna Google Chrome tai käytä Windows 11:n Microsoft Edgeä.\n"
    "Voit myös avata raportti.html selaimessa ja tulostaa sen PDF:ksi (Tulosta → Tallenna PDF:nä).\n"
    "HTML-raportti on valmis, eikä ajoa keskeytetty."
)

PRINT_LISACSS = """
<style id="bottitesti-pdf">
@media print {
  html, body, * { -webkit-print-color-adjust: exact !important; print-color-adjust: exact !important; }
  details > *:not(summary) { display: block !important; }
  details.kaikki, details.keskustelu { break-inside: auto; }
  table { page-break-inside: auto; }
  tr, .havainto, .kortti { break-inside: avoid; page-break-inside: avoid; }
}
</style>
"""


def varmista_utf8_konsoli():
    """Pitää suomen merkit ehjinä Windows 11 / PowerShell -konsolissa."""
    os.environ.setdefault("PYTHONUTF8", "1")
    os.environ.setdefault("PYTHONIOENCODING", "utf-8")
    for virta in (sys.stdin, sys.stdout, sys.stderr):
        try:
            virta.reconfigure(encoding="utf-8")
        except Exception:
            pass


def _avaa_details(html):
    def korvaa(m):
        tag = m.group(0)
        if re.search(r"\sopen(\s|=|>)", tag, re.I):
            return tag
        return tag[:-1] + " open>"

    return re.sub(r"<details\b[^>]*>", korvaa, html, flags=re.I)


def valmistele_html_pdfia_varten(html_polku):
    """Tekee tilapäisen kopion, jossa details-osiot ovat auki ja tulostusvärit pakotetaan."""
    with open(html_polku, encoding="utf-8") as f:
        html = f.read()
    html = _avaa_details(html)
    if "</head>" in html:
        html = html.replace("</head>", PRINT_LISACSS + "</head>", 1)
    else:
        html = PRINT_LISACSS + html
    fd, polku = tempfile.mkstemp(prefix="bottitesti-pdf-", suffix=".html")
    os.close(fd)
    with open(polku, "w", encoding="utf-8") as f:
        f.write(html)
    return polku


def playwright_saatavilla():
    try:
        from playwright.sync_api import sync_playwright  # noqa: F401
        return True
    except ImportError:
        return False


def _windows_selaimet():
    ohjelmat = [
        os.environ.get("PROGRAMFILES", r"C:\Program Files"),
        os.environ.get("PROGRAMFILES(X86)", r"C:\Program Files (x86)"),
        os.environ.get("LOCALAPPDATA", ""),
    ]
    nimet = [
        os.path.join("Microsoft", "Edge", "Application", "msedge.exe"),
        os.path.join("Google", "Chrome", "Application", "chrome.exe"),
        os.path.join("Chromium", "Application", "chrome.exe"),
    ]
    loytyneet = []
    for juuri in ohjelmat:
        if not juuri:
            continue
        for nimi in nimet:
            polku = os.path.join(juuri, nimi)
            if os.path.isfile(polku):
                loytyneet.append(polku)
    return loytyneet


def _macos_selaimet():
    return [
        p for p in (
            "/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge",
            "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
            "/Applications/Chromium.app/Contents/MacOS/Chromium",
            os.path.expanduser("~/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"),
            os.path.expanduser("~/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge"),
        )
        if os.path.isfile(p)
    ]


def etsi_jarjestelmaselain():
    """Palauttaa Edge/Chrome/Chromium-polun tai None."""
    nimet = (
        "msedge", "msedge.exe",
        "chrome", "chrome.exe",
        "google-chrome", "google-chrome-stable",
        "chromium", "chromium-browser", "chromium.exe",
    )
    for nimi in nimet:
        polku = shutil.which(nimi)
        if polku:
            return polku
    if os.name == "nt":
        for polku in _windows_selaimet():
            return polku
    if sys.platform == "darwin":
        for polku in _macos_selaimet():
            return polku
    return None


def _pdf_kelpaa(polku):
    try:
        if not os.path.isfile(polku) or os.path.getsize(polku) < 100:
            return False
        with open(polku, "rb") as f:
            return f.read(5) == b"%PDF-"
    except OSError:
        return False


def _playwright_pdf(html_polku, pdf_polku, channel=None):
    from playwright.sync_api import sync_playwright

    uri = Path(html_polku).resolve().as_uri()
    kaynnistys = {"headless": True}
    if channel:
        kaynnistys["channel"] = channel
    with sync_playwright() as p:
        selain = p.chromium.launch(**kaynnistys)
        try:
            sivu = selain.new_page()
            sivu.goto(uri, wait_until="load", timeout=60000)
            sivu.emulate_media(media="print")
            sivu.evaluate(
                """() => {
                    document.querySelectorAll('details').forEach((d) => { d.open = true; });
                }"""
            )
            sivu.pdf(
                path=pdf_polku,
                format="A4",
                print_background=True,
                prefer_css_page_size=True,
                margin={"top": "0", "bottom": "0", "left": "0", "right": "0"},
            )
        finally:
            selain.close()
    return _pdf_kelpaa(pdf_polku)


def _lopeta_prosessi(proc):
    if proc.poll() is not None:
        return
    proc.terminate()
    try:
        proc.wait(timeout=5)
    except subprocess.TimeoutExpired:
        proc.kill()
        try:
            proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            pass


def _headless_pdf(selainpolku, html_polku, pdf_polku):
    uri = Path(html_polku).resolve().as_uri()
    pdf_abs = os.path.abspath(pdf_polku)
    profiili = tempfile.mkdtemp(prefix="bottitesti-chrome-")
    komennot = [
        [
            selainpolku, "--headless=new", "--disable-gpu", "--no-first-run",
            "--no-default-browser-check", "--disable-extensions", "--no-sandbox",
            f"--user-data-dir={profiili}",
            "--no-pdf-header-footer", f"--print-to-pdf={pdf_abs}", uri,
        ],
        [
            selainpolku, "--headless", "--disable-gpu", "--no-first-run",
            "--no-sandbox", f"--user-data-dir={profiili}",
            "--no-pdf-header-footer", f"--print-to-pdf={pdf_abs}", uri,
        ],
    ]
    try:
        for komento in komennot:
            try:
                if os.path.exists(pdf_abs):
                    os.remove(pdf_abs)
            except OSError:
                pass
            try:
                proc = subprocess.Popen(
                    komento,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                )
            except OSError:
                continue
            deadline = time.time() + 45
            kirjoitettu = None
            while time.time() < deadline:
                if _pdf_kelpaa(pdf_abs):
                    koko = os.path.getsize(pdf_abs)
                    if kirjoitettu == koko:
                        _lopeta_prosessi(proc)
                        return True
                    kirjoitettu = koko
                elif proc.poll() is not None:
                    break
                time.sleep(0.25)
            _lopeta_prosessi(proc)
            if _pdf_kelpaa(pdf_abs):
                return True
        return False
    finally:
        shutil.rmtree(profiili, ignore_errors=True)


def vie_pdf(html_polku, pdf_polku):
    """Kirjoittaa PDF:n. Palauttaa (onnistui, tapa, viesti). Ei kaada HTML-raporttia."""
    varmista_utf8_konsoli()
    if not os.path.isfile(html_polku):
        return False, None, f"HTML-raporttia ei löydy: {html_polku}"

    os.makedirs(os.path.dirname(os.path.abspath(pdf_polku)) or ".", exist_ok=True)
    valmisteltu = None
    virheet = []
    try:
        valmisteltu = valmistele_html_pdfia_varten(html_polku)

        if playwright_saatavilla():
            try:
                if _playwright_pdf(valmisteltu, pdf_polku):
                    return True, "playwright-chromium", None
            except Exception as virhe:
                virheet.append(f"Playwright Chromium: {virhe}")
            for channel, nimi in (("chrome", "Playwright Chrome"), ("msedge", "Playwright Edge")):
                try:
                    if _playwright_pdf(valmisteltu, pdf_polku, channel=channel):
                        return True, f"playwright-{channel}", None
                except Exception as virhe:
                    virheet.append(f"{nimi}: {virhe}")

        selain = etsi_jarjestelmaselain()
        if selain:
            try:
                if _headless_pdf(selain, valmisteltu, pdf_polku):
                    return True, selain, None
                virheet.append(f"Järjestelmäselain {selain} ei tuottanut kelvollista PDF:ää.")
            except Exception as virhe:
                virheet.append(f"Järjestelmäselain {selain}: {virhe}")

        viesti = PDF_OHJE
        if virheet:
            viesti += "\nTekniset huomiot: " + " | ".join(virheet[:3])
        return False, None, viesti
    finally:
        if valmisteltu:
            try:
                os.remove(valmisteltu)
            except OSError:
                pass


def tulosta_pdf_tulos(html_polku, pdf_polku):
    """Vie PDF:n ja tulostaa suomenkielisen tuloksen. Palauttaa True, jos PDF syntyi."""
    ok, tapa, viesti = vie_pdf(html_polku, pdf_polku)
    if ok:
        print(f"PDF-raportti kirjoitettu: {pdf_polku} ({tapa})", flush=True)
        return True
    print("Huom: PDF-raporttia ei voitu tehdä automaattisesti.", flush=True)
    print(viesti or PDF_OHJE, flush=True)
    print(f"HTML-raportti säilyi: {html_polku}", flush=True)
    return False
