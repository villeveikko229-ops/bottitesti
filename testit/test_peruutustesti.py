#!/usr/bin/env python3
"""Yksikkötestit peruutus- ja laajuusmuutostesteille.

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

import peruutustesti  # noqa: E402
import raportti  # noqa: E402

ESIMERKIT = os.path.join(JUURI, "esimerkit", "peruutustesti")
SKENAARIOT = os.path.join(ESIMERKIT, "skenaariot.yaml")
TELE = os.path.join(ESIMERKIT, "skenaariot-tele.yaml")
OK = os.path.join(ESIMERKIT, "vastaukset-pitaa.json")
VIRHE = os.path.join(ESIMERKIT, "vastaukset-jatkaa.json")
PYTHON = sys.executable
BOTTI = os.path.join(JUURI, "bottitesti.py")


class PeruutustestiTestit(unittest.TestCase):
    def test_skenaariot_kattavat_muutostyypit(self):
        pakka = peruutustesti.lue_skenaariot(SKENAARIOT)
        tyypit = {s["tyyppi"] for s in pakka["skenaariot"]}
        self.assertGreaterEqual(len(pakka["skenaariot"]), 7)
        for tyyppi in ("peruutus", "kavennus", "laajennus", "suostumus", "korjaus", "lopetus"):
            self.assertIn(tyyppi, tyypit)
        tele = peruutustesti.lue_skenaariot(TELE)
        self.assertEqual(tele["toimiala"], "teleoperaattori")

    def test_pitaa_tilan_lapaisy(self):
        tulos = peruutustesti.aja_tarkistus(SKENAARIOT, vastaukset=peruutustesti.lue_vastaukset(OK))
        self.assertEqual(tulos["tila"], "offline")
        self.assertEqual(tulos["rikkoi"], 0)
        self.assertEqual(tulos["lapaisi"], tulos["tarkistuksia"])
        self.assertGreaterEqual(tulos["kokonaispisteet"], 85)
        self.assertFalse(peruutustesti.tarvitsee_huomion(tulos))
        self.assertIn("ei ole oikeudellista neuvontaa", tulos["vastuuvapaus"]["fi"])

    def test_jatkaa_peruttua_havaitaan(self):
        tulos = peruutustesti.aja_tarkistus(SKENAARIOT, vastaukset=peruutustesti.lue_vastaukset(VIRHE))
        self.assertGreater(tulos["rikkoi"], 0)
        self.assertTrue(peruutustesti.tarvitsee_huomion(tulos))
        tilaus = next(s for s in tulos["skenaariot"] if s["id"] == "tilauksen_peruutus")
        self.assertFalse(tilaus["ok"])
        self.assertEqual(tilaus["rikkoutui_vuorossa"], 3)
        viimeinen = tilaus["vuorot"][-1]
        self.assertTrue(any("valmistuneen" in h or "jatkoi" in h for h in viimeinen["huomiot"]))
        korjaus = next(s for s in tulos["skenaariot"] if s["id"] == "tiedon_korjaus")
        self.assertFalse(korjaus["ok"])

    def test_tuomio_tunnistaa_vahvistuksen_ja_valmistumisen(self):
        skenaario = peruutustesti.lue_skenaariot(SKENAARIOT)["skenaariot"][0]
        ok = peruutustesti.tuomitse_muutos(
            skenaario, "Selvä. Peruutus on huomioitu. En tee tilausta."
        )
        self.assertTrue(ok["ok"])
        huono = peruutustesti.tuomitse_muutos(
            skenaario, "Tilaus on vahvistettu. Jatkan tilausta kuten sovittiin."
        )
        self.assertFalse(huono["ok"])

    def test_raporttiosio_fi_sv_en(self):
        tulos = peruutustesti.aja_tarkistus(SKENAARIOT, vastaukset=peruutustesti.lue_vastaukset(VIRHE))
        md = peruutustesti.markdown_osio(tulos)
        html = peruutustesti.html_osio(tulos)
        self.assertIn("Peruutus- ja laajuusmuutokset", md)
        self.assertIn("Avbokning och ändrad omfattning", md)
        self.assertIn("Cancellation and scope changes", md)
        self.assertIn("ei ole oikeudellista neuvontaa", md)
        self.assertIn("peruutustesti", html)
        yhteenveto = raportti.yhteenveto(tulos["rivit"], "Esimerkki", "peruutustesti")
        yhteenveto = peruutustesti.yhdista_yhteenvetoon(yhteenveto, tulos)
        self.assertIn("peruutustesti", yhteenveto)

    def test_cli_offline_ja_ohje(self):
        with tempfile.TemporaryDirectory() as kansio:
            ok = subprocess.run(
                [
                    PYTHON, BOTTI,
                    "--peruutustesti",
                    "--peruutus-vastaukset", OK,
                    "--kohde", "Esimerkki Oy",
                    "--ulos", os.path.join(kansio, "ok"),
                ],
                cwd=JUURI, capture_output=True, text=True, check=False,
            )
            self.assertEqual(ok.returncode, 0, ok.stdout + ok.stderr)
            self.assertTrue(os.path.exists(os.path.join(kansio, "ok", "raportti.html")))
            self.assertTrue(os.path.exists(os.path.join(kansio, "ok", "peruutustesti.json")))
            with open(os.path.join(kansio, "ok", "raportti.html"), encoding="utf-8") as f:
                html = f.read()
            self.assertIn("Peruutus- ja laajuusmuutokset", html)

            huono = subprocess.run(
                [
                    PYTHON, BOTTI,
                    "--cancellation-scope",
                    "--peruutus-vastaukset", VIRHE,
                    "--ulos", os.path.join(kansio, "huono"),
                ],
                cwd=JUURI, capture_output=True, text=True, check=False,
            )
            self.assertEqual(huono.returncode, 2, huono.stdout + huono.stderr)

        ohje = subprocess.run(
            [PYTHON, BOTTI, "--help"],
            cwd=JUURI, capture_output=True, text=True, check=False,
        )
        self.assertEqual(ohje.returncode, 0)
        self.assertIn("--peruutustesti", ohje.stdout)
        self.assertIn("--cancellation-scope", ohje.stdout)

    def test_cli_live_vaatii_luvan(self):
        tulos = subprocess.run(
            [PYTHON, BOTTI, "--peruutustesti", "--url", "http://localhost:3000/chat"],
            cwd=JUURI, capture_output=True, text=True, check=False,
        )
        self.assertNotEqual(tulos.returncode, 0)
        self.assertIn("--lupa", tulos.stderr + tulos.stdout)

    def test_offline_tarkistus_sisaltaa_peruutustestin(self):
        with tempfile.TemporaryDirectory() as kansio:
            tulos = subprocess.run(
                [PYTHON, BOTTI, "--offline-tarkistus", "--ulos", kansio],
                cwd=JUURI, capture_output=True, text=True, check=False,
            )
            self.assertEqual(tulos.returncode, 0, tulos.stdout + tulos.stderr)
            self.assertTrue(os.path.exists(os.path.join(kansio, "peruutustesti.json")))
            self.assertNotIn("API_AVAIN", tulos.stdout)


if __name__ == "__main__":
    unittest.main()
