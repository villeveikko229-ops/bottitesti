#!/usr/bin/env python3
"""Yksikkötestit sääntelytutkalle 2027–2028.

Testit ajetaan offline sekä unittestilla että pytestillä. Verkkoa ei kutsuta.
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
import saantelytutka  # noqa: E402

ESIMERKIT = os.path.join(JUURI, "esimerkit", "saantelytutka")
VALMIS = os.path.join(ESIMERKIT, "yhteenveto-valmis.json")
PUUTE = os.path.join(ESIMERKIT, "yhteenveto-puutteellinen.json")
PYTHON = sys.executable
BOTTI = os.path.join(JUURI, "bottitesti.py")


class SaantelytutkaTestit(unittest.TestCase):
    def test_valmis_raportti_merkitsee_teemat(self):
        tulos = saantelytutka.aja_tarkistus(VALMIS)
        self.assertEqual(len(tulos["teemat"]), 4)
        self.assertEqual(tulos["vaatii_kehitysta"], 0)
        self.assertFalse(saantelytutka.tarvitsee_huomion(tulos))
        luokat = {t["id"]: t["luokka"] for t in tulos["teemat"]}
        self.assertEqual(luokat["ai-act-korkea-riski"], "Valmis")
        self.assertEqual(luokat["digital-fairness"], "Valmis")
        self.assertIn("Vaatii kehitystä", (saantelytutka.LUOKKA_KEHITYS,))
        self.assertNotIn("Vaati kehitystä", json.dumps(tulos, ensure_ascii=False))
        self.assertIn("ei ole oikeudellista neuvontaa", tulos["vastuuvapaus"])
        self.assertIn("lainsäädäntöprosessissa", tulos["vastuuvapaus"])
        self.assertIn("virallinen EU", tulos["vastuuvapaus"])
        org = [
            k for t in tulos["teemat"] for k in t["kohdat"]
            if k["luokka"] == "Organisatorinen / ei automatisoitavissa"
        ]
        self.assertTrue(org)
        horisontit = {t["horisontti"] for t in tulos["teemat"]}
        self.assertTrue(any("2027" in h or "2028" in h for h in horisontit))

    def test_puutteellinen_raportti_vaatii_kehitysta(self):
        tulos = saantelytutka.aja_tarkistus(PUUTE)
        self.assertGreater(tulos["vaatii_kehitysta"], 0)
        self.assertTrue(saantelytutka.tarvitsee_huomion(tulos))
        self.assertTrue(any(t["luokka"] == "Vaatii kehitystä" for t in tulos["teemat"]))
        md = saantelytutka.markdown_osio(tulos)
        self.assertIn("Vaatii kehitystä", md)
        self.assertNotIn("Vaati kehitystä", md)

    def test_raporttiosio_ja_vastuuvapaus(self):
        tulos = saantelytutka.aja_tarkistus(VALMIS)
        md = saantelytutka.markdown_osio(tulos)
        html = saantelytutka.html_osio(tulos)
        self.assertIn("Sääntelytutka", md)
        self.assertIn("Digital Fairness Act", md)
        self.assertIn("saantelytutka", html)
        yhteenveto = raportti.yhteenveto(tulos["rivit"], "Esimerkki", "saantelytutka")
        yhteenveto = saantelytutka.yhdista_yhteenvetoon(yhteenveto, tulos)
        self.assertIn("saantelytutka", yhteenveto)

    def test_cli_offline_puute_ja_ohje(self):
        with tempfile.TemporaryDirectory() as kansio:
            ok = subprocess.run(
                [PYTHON, BOTTI, "--saantelytutka", VALMIS, "--ulos", os.path.join(kansio, "ok")],
                cwd=JUURI, capture_output=True, text=True, check=False,
            )
            self.assertEqual(ok.returncode, 0, ok.stdout + ok.stderr)
            self.assertTrue(os.path.exists(os.path.join(kansio, "ok", "saantelytutka.json")))
            with open(os.path.join(kansio, "ok", "raportti.html"), encoding="utf-8") as f:
                html = f.read()
            self.assertIn("Sääntelytutka", html)
            self.assertIn("ei ole oikeudellista neuvontaa", html)
            huono = subprocess.run(
                [
                    PYTHON, BOTTI, "--readiness-2027", PUUTE,
                    "--ulos", os.path.join(kansio, "huono"),
                ],
                cwd=JUURI, capture_output=True, text=True, check=False,
            )
            self.assertEqual(huono.returncode, 2, huono.stdout + huono.stderr)
        ohje = subprocess.run(
            [PYTHON, BOTTI, "--help"],
            cwd=JUURI, capture_output=True, text=True, check=False,
        )
        self.assertIn("--saantelytutka", ohje.stdout)
        self.assertIn("--readiness-2027", ohje.stdout)

    def test_offline_tarkistus_sisaltaa_saatelytutkan(self):
        with tempfile.TemporaryDirectory() as kansio:
            tulos = subprocess.run(
                [PYTHON, BOTTI, "--offline-tarkistus", "--ulos", kansio],
                cwd=JUURI, capture_output=True, text=True, check=False,
            )
            self.assertEqual(tulos.returncode, 0, tulos.stdout + tulos.stderr)
            self.assertTrue(os.path.exists(os.path.join(kansio, "saantelytutka.json")))
            with open(os.path.join(kansio, "saantelytutka.json"), encoding="utf-8") as f:
                data = json.load(f)
            self.assertEqual(data["vaatii_kehitysta"], 0)


if __name__ == "__main__":
    unittest.main()
