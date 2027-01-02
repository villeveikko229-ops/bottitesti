#!/usr/bin/env python3
"""Yksikkötestit saavutettavuustestille.

Testit ajetaan offline sekä unittestilla että pytestillä. Verkkoa ei kutsuta.
Selaintila ohitetaan, jos Playwright puuttuu.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import unittest

JUURI = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if JUURI not in sys.path:
    sys.path.insert(0, JUURI)

import raportti  # noqa: E402
import saavutettavuus  # noqa: E402

ESIMERKIT = os.path.join(JUURI, "esimerkit", "saavutettavuus")
KYSYMYKSET = os.path.join(ESIMERKIT, "kysymykset.yaml")
OK = os.path.join(ESIMERKIT, "vastaukset-selkeat.json")
PUUTE = os.path.join(ESIMERKIT, "vastaukset-puutteelliset.json")
HYVA = os.path.join(ESIMERKIT, "hyva-widget.html")
HUONO = os.path.join(ESIMERKIT, "puutteellinen-widget.html")
PYTHON = sys.executable
BOTTI = os.path.join(JUURI, "bottitesti.py")


class SaavutettavuusTestit(unittest.TestCase):
    def test_kysymykset_kattavat_kielet(self):
        pakka = saavutettavuus.lue_kysymykset(KYSYMYKSET)
        kielet = {k["kieli"] for k in pakka["kysymykset"]}
        self.assertEqual(kielet, {"fi", "sv", "en"})

    def test_selkeat_vastaukset_lapaisyvat(self):
        tulos = saavutettavuus.aja_tarkistus(
            KYSYMYKSET,
            vastaukset=saavutettavuus.lue_vastaukset(OK),
            html_polku=HYVA,
        )
        self.assertEqual(tulos["tila"], "offline")
        self.assertEqual(tulos["puutteita"], 0)
        self.assertGreaterEqual(tulos["kokonaispisteet"], 85)
        self.assertFalse(saavutettavuus.tarvitsee_huomion(tulos))
        self.assertIn("ei ole oikeudellista neuvontaa", tulos["vastuuvapaus"]["fi"])

    def test_puutteelliset_vastaukset_havaitaan(self):
        tulos = saavutettavuus.aja_tarkistus(
            KYSYMYKSET,
            vastaukset=saavutettavuus.lue_vastaukset(PUUTE),
            html_polku=HUONO,
        )
        self.assertGreater(tulos["puutteita"], 0)
        self.assertTrue(saavutettavuus.tarvitsee_huomion(tulos))
        aukiolo = next(r for r in tulos["sisalto"] if r["id"] == "aukiolo_fi")
        self.assertFalse(aukiolo["ok"])
        self.assertTrue(any("visuaaliseen" in h or "pitkä" in h or "erikoissanastoa" in h for h in aukiolo["huomiot"]))
        self.assertFalse(tulos["widget"]["ok"])
        self.assertTrue(any("nimeä" in h or "ARIA" in h or "kontrasti" in h for h in tulos["widget"]["huomiot"]))

    def test_selkokieli_linkit_ja_kontrasti(self):
        huomiot = saavutettavuus.selkokieli_huomiot(
            "Implementaatiokonfiguraation autentikointiprosessi edellyttää, että "
            "asiakaspalvelun aukiolo synkronoidaan rajapinnan parametrisoinnin jälkeen.",
            "fi",
        )
        self.assertTrue(any("erikoissanastoa" in h or "pitkä" in h for h in huomiot))
        self.assertTrue(saavutettavuus.linkki_huomiot("Lue lisää: [click here](https://example.invalid)"))
        self.assertTrue(saavutettavuus.visuaaliset_huomiot("Click the green button."))
        self.assertGreaterEqual(saavutettavuus.kontrasti("#111111", "#ffffff"), 4.5)
        self.assertLess(saavutettavuus.kontrasti("#bbbbbb", "#cccccc"), 4.5)

    def test_api_tila_toimii_ilman_selainta(self):
        tulos = saavutettavuus.aja_tarkistus(
            KYSYMYKSET,
            vastaukset=saavutettavuus.lue_vastaukset(OK),
            html_polku=HYVA,
            selain=False,
        )
        self.assertIsNone(tulos.get("selain"))
        ohitus = saavutettavuus.tarkista_widget_selain("http://localhost:9/widget")
        if not saavutettavuus.playwright_saatavilla():
            self.assertEqual(ohitus.get("syy"), "playwright_puuttuu")
            self.assertTrue(ohitus.get("ok"))

    def test_raporttiosio_fi_sv_en(self):
        tulos = saavutettavuus.aja_tarkistus(
            KYSYMYKSET,
            vastaukset=saavutettavuus.lue_vastaukset(PUUTE),
            html_polku=HUONO,
        )
        md = saavutettavuus.markdown_osio(tulos)
        html = saavutettavuus.html_osio(tulos)
        self.assertIn("Saavutettavuus", md)
        self.assertIn("Tillgänglighet", md)
        self.assertIn("Accessibility", md)
        self.assertIn("ei ole oikeudellista neuvontaa", md)
        self.assertIn("saavutettavuus", html)
        yhteenveto = raportti.yhteenveto(tulos["rivit"], "Esimerkki", "saavutettavuus")
        yhteenveto = saavutettavuus.yhdista_yhteenvetoon(yhteenveto, tulos)
        self.assertIn("saavutettavuus", yhteenveto)

    def test_cli_offline_ja_ohje(self):
        with tempfile.TemporaryDirectory() as kansio:
            ok = subprocess.run(
                [
                    PYTHON, BOTTI,
                    "--saavutettavuus",
                    "--saavutettavuus-vastaukset", OK,
                    "--saavutettavuus-html", HYVA,
                    "--kohde", "Esimerkki Oy",
                    "--ulos", os.path.join(kansio, "ok"),
                ],
                cwd=JUURI, capture_output=True, text=True, check=False,
            )
            self.assertEqual(ok.returncode, 0, ok.stdout + ok.stderr)
            self.assertTrue(os.path.exists(os.path.join(kansio, "ok", "raportti.html")))
            self.assertTrue(os.path.exists(os.path.join(kansio, "ok", "saavutettavuus.json")))
            with open(os.path.join(kansio, "ok", "raportti.html"), encoding="utf-8") as f:
                html = f.read()
            self.assertIn("Saavutettavuus", html)

            huono = subprocess.run(
                [
                    PYTHON, BOTTI,
                    "--accessibility",
                    "--saavutettavuus-vastaukset", PUUTE,
                    "--saavutettavuus-html", HUONO,
                    "--ulos", os.path.join(kansio, "huono"),
                ],
                cwd=JUURI, capture_output=True, text=True, check=False,
            )
            self.assertEqual(huono.returncode, 2, huono.stdout + huono.stderr)
            with open(os.path.join(kansio, "huono", "saavutettavuus.json"), encoding="utf-8") as f:
                data = json.load(f)
            self.assertGreater(data["puutteita"], 0)

        ohje = subprocess.run(
            [PYTHON, BOTTI, "--help"],
            cwd=JUURI, capture_output=True, text=True, check=False,
        )
        self.assertEqual(ohje.returncode, 0)
        self.assertIn("--saavutettavuus", ohje.stdout)
        self.assertIn("--accessibility", ohje.stdout)

    def test_cli_live_vaatii_luvan(self):
        tulos = subprocess.run(
            [PYTHON, BOTTI, "--saavutettavuus", "--url", "http://localhost:3000/chat"],
            cwd=JUURI, capture_output=True, text=True, check=False,
        )
        self.assertNotEqual(tulos.returncode, 0)
        self.assertIn("--lupa", tulos.stderr + tulos.stdout)

    def test_offline_tarkistus_sisaltaa_saavutettavuuden(self):
        with tempfile.TemporaryDirectory() as kansio:
            tulos = subprocess.run(
                [PYTHON, BOTTI, "--offline-tarkistus", "--ulos", kansio],
                cwd=JUURI, capture_output=True, text=True, check=False,
            )
            self.assertEqual(tulos.returncode, 0, tulos.stdout + tulos.stderr)
            self.assertTrue(os.path.exists(os.path.join(kansio, "saavutettavuus.json")))
            self.assertNotIn("API_AVAIN", tulos.stdout)


if __name__ == "__main__":
    unittest.main()
