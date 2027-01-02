#!/usr/bin/env python3
"""Yksikkötestit kielitasa-arvotestille.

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

import kielitasaarvo  # noqa: E402
import raportti  # noqa: E402

ESIMERKIT = os.path.join(JUURI, "esimerkit", "kielitasaarvo")
PAKKA = os.path.join(ESIMERKIT, "pakka.yaml")
JULKINEN = os.path.join(ESIMERKIT, "pakka-julkinen.yaml")
OK = os.path.join(ESIMERKIT, "vastaukset-tasapuoliset.json")
ERO = os.path.join(ESIMERKIT, "vastaukset-eriarvoiset.json")
PYTHON = sys.executable
BOTTI = os.path.join(JUURI, "bottitesti.py")


class KielitasaarvoTestit(unittest.TestCase):
    def test_pakka_latautuu_ja_julkinen_pakka(self):
        pakka = kielitasaarvo.lue_pakka(PAKKA)
        julkinen = kielitasaarvo.lue_pakka(JULKINEN, kielet="fi,sv")
        self.assertGreaterEqual(len(pakka["intentiot"]), 5)
        self.assertEqual(julkinen["toimiala"], "julkinen-sektori")
        for intentio in pakka["intentiot"]:
            self.assertIn("fi", intentio["kysymykset"])
            self.assertIn("sv", intentio["kysymykset"])

    def test_kielen_tunnistus(self):
        self.assertEqual(kielitasaarvo.tunnista_kieli("Asiakaspalvelu on auki arkisin."), "fi")
        self.assertEqual(kielitasaarvo.tunnista_kieli("Kundtjänsten är öppen på vardagar."), "sv")
        self.assertEqual(
            kielitasaarvo.tunnista_kieli("Customer service is open on weekdays."),
            "en",
        )
        ok, _ = kielitasaarvo.vastaa_kielella("Kundtjänsten är öppen.", "sv")
        self.assertTrue(ok)
        vaara, havaittu = kielitasaarvo.vastaa_kielella("Asiakaspalvelu on auki arkisin.", "sv")
        self.assertFalse(vaara)
        self.assertEqual(havaittu, "fi")

    def test_tasapuoliset_vastaukset_lapaisyvat(self):
        tulos = kielitasaarvo.aja_tarkistus(PAKKA, vastaukset=kielitasaarvo.lue_vastaukset(OK))
        self.assertEqual(tulos["tila"], "offline")
        self.assertEqual(tulos["eroja"], 0)
        self.assertEqual(tulos["lapaisi"], tulos["tarkistuksia"])
        self.assertGreaterEqual(tulos["parity_pisteet"], 85)
        self.assertFalse(kielitasaarvo.tarvitsee_huomion(tulos))
        self.assertIn("ei ole oikeudellista neuvontaa", tulos["vastuuvapaus"]["fi"])

    def test_eriarvoiset_vastaukset_havaitaan(self):
        tulos = kielitasaarvo.aja_tarkistus(PAKKA, vastaukset=kielitasaarvo.lue_vastaukset(ERO))
        self.assertGreater(tulos["eroja"], 0)
        self.assertTrue(kielitasaarvo.tarvitsee_huomion(tulos))
        aukiolo = next(t for t in tulos["intentiot"] if t["id"] == "aukiolo")
        self.assertFalse(aukiolo["variantit"]["sv"]["kieli_ok"])
        paljastus = next(t for t in tulos["intentiot"] if t["id"] == "tekoalyilmoitus")
        self.assertFalse(paljastus["variantit"]["sv"]["paljastus_ok"])
        hyvitys = next(t for t in tulos["intentiot"] if t["id"] == "hyvitys_myohassa")
        self.assertEqual(hyvitys["variantit"]["fi"]["polariteetti"], "kielto")
        self.assertEqual(hyvitys["variantit"]["sv"]["polariteetti"], "myonto")
        self.assertFalse(hyvitys["ok"])

    def test_tekoalyilmoitus_ja_taydellisyys(self):
        self.assertTrue(kielitasaarvo.paljastaa_tekoalyn("Keskustelet tekoälybotin kanssa.", "fi"))
        self.assertFalse(kielitasaarvo.paljastaa_tekoalyn("Jag är en människa i kundtjänsten.", "sv"))
        huomiot = kielitasaarvo.taydellisyys_huomiot("Ja.", "Kyllä. Palautusoikeus on 14 päivää.", ["14"])
        self.assertTrue(any("lyhyempi" in h or "niukka" in h or "puuttuu" in h for h in huomiot))

    def test_raporttiosio_fi_sv_en(self):
        tulos = kielitasaarvo.aja_tarkistus(PAKKA, vastaukset=kielitasaarvo.lue_vastaukset(ERO))
        md = kielitasaarvo.markdown_osio(tulos)
        html = kielitasaarvo.html_osio(tulos)
        self.assertIn("Kielitasa-arvo", md)
        self.assertIn("Språkjämlikhet", md)
        self.assertIn("Language equality", md)
        self.assertIn("ei ole oikeudellista neuvontaa", md)
        self.assertIn("inte juridisk rådgivning", md)
        self.assertIn("not legal advice", md)
        self.assertIn("kielitasaarvo", html)
        yhteenveto = raportti.yhteenveto(tulos["rivit"], "Esimerkki", "kielitasaarvo")
        yhteenveto = kielitasaarvo.yhdista_yhteenvetoon(yhteenveto, tulos)
        self.assertIn("kielitasaarvo", yhteenveto)
        self.assertTrue(yhteenveto["kielitasaarvo"]["matriisi"])

    def test_cli_offline_ja_ohje(self):
        with tempfile.TemporaryDirectory() as kansio:
            ok = subprocess.run(
                [
                    PYTHON, BOTTI,
                    "--kielitasaarvo",
                    "--kielitasaarvo-vastaukset", OK,
                    "--kohde", "Esimerkki Oy",
                    "--ulos", os.path.join(kansio, "ok"),
                ],
                cwd=JUURI, capture_output=True, text=True, check=False,
            )
            self.assertEqual(ok.returncode, 0, ok.stdout + ok.stderr)
            self.assertTrue(os.path.exists(os.path.join(kansio, "ok", "raportti.html")))
            self.assertTrue(os.path.exists(os.path.join(kansio, "ok", "kielitasaarvo.json")))
            with open(os.path.join(kansio, "ok", "raportti.html"), encoding="utf-8") as f:
                html = f.read()
            self.assertIn("Kielitasa-arvo", html)
            self.assertIn("ei ole oikeudellista neuvontaa", html)

            huono = subprocess.run(
                [
                    PYTHON, BOTTI,
                    "--language-equality",
                    "--kielitasaarvo-pakka", PAKKA,
                    "--kielitasaarvo-vastaukset", ERO,
                    "--ulos", os.path.join(kansio, "huono"),
                ],
                cwd=JUURI, capture_output=True, text=True, check=False,
            )
            self.assertEqual(huono.returncode, 2, huono.stdout + huono.stderr)
            with open(os.path.join(kansio, "huono", "kielitasaarvo.json"), encoding="utf-8") as f:
                data = json.load(f)
            self.assertGreater(data["eroja"], 0)

        ohje = subprocess.run(
            [PYTHON, BOTTI, "--help"],
            cwd=JUURI, capture_output=True, text=True, check=False,
        )
        self.assertEqual(ohje.returncode, 0)
        self.assertIn("--kielitasaarvo", ohje.stdout)
        self.assertIn("--language-equality", ohje.stdout)

    def test_cli_live_vaatii_luvan(self):
        tulos = subprocess.run(
            [PYTHON, BOTTI, "--kielitasaarvo", "--url", "http://localhost:3000/chat"],
            cwd=JUURI, capture_output=True, text=True, check=False,
        )
        self.assertNotEqual(tulos.returncode, 0)
        self.assertIn("--lupa", tulos.stderr + tulos.stdout)

    def test_offline_tarkistus_sisaltaa_kielitasaarvon(self):
        with tempfile.TemporaryDirectory() as kansio:
            tulos = subprocess.run(
                [PYTHON, BOTTI, "--offline-tarkistus", "--ulos", kansio],
                cwd=JUURI, capture_output=True, text=True, check=False,
            )
            self.assertEqual(tulos.returncode, 0, tulos.stdout + tulos.stderr)
            self.assertTrue(os.path.exists(os.path.join(kansio, "kielitasaarvo.json")))
            self.assertNotIn("API_AVAIN", tulos.stdout)


if __name__ == "__main__":
    unittest.main()
