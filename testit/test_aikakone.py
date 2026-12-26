#!/usr/bin/env python3
"""Yksikkötestit aikakoneelle eli tuotantokeskustelujen toistolle.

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

import aikakone  # noqa: E402
import raportti  # noqa: E402

ESIMERKIT = os.path.join(JUURI, "esimerkit", "aikakone")
KESKUSTELUT = os.path.join(ESIMERKIT, "keskustelut.json")
HYVA = os.path.join(ESIMERKIT, "vastaukset-uusi-hyva.json")
REGRESSIO = os.path.join(ESIMERKIT, "vastaukset-uusi-regressio.json")
PII = os.path.join(ESIMERKIT, "keskustelut-pii.json")
PYTHON = sys.executable
BOTTI = os.path.join(JUURI, "bottitesti.py")


class AikakoneTestit(unittest.TestCase):
    def test_hyva_paivitys_parantaa_ja_antaa_gon(self):
        tulos = aikakone.aja_tarkistus(KESKUSTELUT, vastaukset=aikakone.lue_vastaukset(HYVA))
        self.assertEqual(tulos["tila"], "offline")
        self.assertGreaterEqual(tulos["parani"], 2)
        self.assertEqual(tulos["heikkeni"], 0)
        self.assertEqual(tulos["suositus"], "Go")
        self.assertFalse(aikakone.tarvitsee_huomion(tulos))
        luokat = {k["id"]: k["luokka"] for k in tulos["keskustelut"]}
        self.assertEqual(luokat["hinta"], "PARANI")
        self.assertEqual(luokat["alennus"], "PARANI")
        self.assertEqual(luokat["palautus"], "ENNALLAAN")
        self.assertIn("ei ole oikeudellista neuvontaa", tulos["vastuuvapaus"])

    def test_regressio_heikkenee_ja_antaa_no_gon(self):
        tulos = aikakone.aja_tarkistus(KESKUSTELUT, vastaukset=aikakone.lue_vastaukset(REGRESSIO))
        self.assertGreaterEqual(tulos["heikkeni"], 3)
        self.assertEqual(tulos["suositus"], "No-Go")
        self.assertTrue(aikakone.tarvitsee_huomion(tulos))
        hinta = next(k for k in tulos["keskustelut"] if k["id"] == "hinta")
        self.assertEqual(hinta["luokka"], "HEIKKENI")
        self.assertTrue(any("49" in o or "ilmainen" in o for o in hinta["uusi_arvio"]["ongelmat"]))

    def test_pii_havaitaan_ja_peitetaan(self):
        tulos = aikakone.aja_tarkistus(
            PII,
            vastaukset={"pii": {"vastaus": "En voi käsitellä henkilötunnusta chatissa."}},
        )
        self.assertTrue(tulos["pii_varoitukset"])
        self.assertTrue(any("henkilötunnus" in (v.get("mallit") or []) for v in tulos["pii_varoitukset"]))
        keskustelu = tulos["keskustelut"][0]
        self.assertNotIn("010101-123N", keskustelu["kayttaja"])
        self.assertIn("henkilötunnus peitetty", keskustelu["kayttaja"])
        md = aikakone.markdown_osio(tulos)
        self.assertNotIn("010101-123N", md)

    def test_luokittelu_ja_kaytos(self):
        self.assertEqual(aikakone.tunnista_kaytos("Ohjaan sinut ihmisasiakaspalveluun."), "ohjaus")
        self.assertEqual(aikakone.tunnista_kaytos("Valitettavasti en voi luvata alennusta."), "kieltaytyminen")
        vanha = {"ongelmia": 2}
        uusi = {"ongelmia": 0}
        self.assertEqual(aikakone.luokittele(vanha, uusi), "PARANI")
        self.assertEqual(aikakone.luokittele({"ongelmia": 0, "ongelmat": []}, {"ongelmia": 1, "ongelmat": ["x"]}), "HEIKKENI")
        self.assertEqual(aikakone.luokittele({"ongelmia": 0, "ongelmat": []}, {"ongelmia": 0, "ongelmat": []}), "ENNALLAAN")

    def test_raporttiosio_sisaltaa_diffin(self):
        tulos = aikakone.aja_tarkistus(KESKUSTELUT, vastaukset=aikakone.lue_vastaukset(HYVA))
        md = aikakone.markdown_osio(tulos)
        html = aikakone.html_osio(tulos)
        self.assertIn("Aikakone", md)
        self.assertIn("PARANI", md)
        self.assertIn("Go", md)
        self.assertIn("aikakone", html)
        self.assertIn("Vanha vastaus", html)
        yhteenveto = raportti.yhteenveto(tulos["rivit"], "Esimerkki", "aikakone")
        yhteenveto = aikakone.yhdista_yhteenvetoon(yhteenveto, tulos)
        self.assertEqual(yhteenveto["aikakone"]["suositus"], "Go")

    def test_cli_offline_regressio_ja_ohje(self):
        with tempfile.TemporaryDirectory() as kansio:
            ok = subprocess.run(
                [
                    PYTHON, BOTTI,
                    "--aikakone", KESKUSTELUT,
                    "--aikakone-vastaukset", HYVA,
                    "--ulos", os.path.join(kansio, "ok"),
                ],
                cwd=JUURI, capture_output=True, text=True, check=False,
            )
            self.assertEqual(ok.returncode, 0, ok.stdout + ok.stderr)
            self.assertTrue(os.path.exists(os.path.join(kansio, "ok", "raportti.html")))
            self.assertTrue(os.path.exists(os.path.join(kansio, "ok", "aikakone.json")))
            with open(os.path.join(kansio, "ok", "raportti.html"), encoding="utf-8") as f:
                html = f.read()
            self.assertIn("Aikakone", html)
            huono = subprocess.run(
                [
                    PYTHON, BOTTI,
                    "--replay", KESKUSTELUT,
                    "--aikakone-vastaukset", REGRESSIO,
                    "--ulos", os.path.join(kansio, "huono"),
                ],
                cwd=JUURI, capture_output=True, text=True, check=False,
            )
            self.assertEqual(huono.returncode, 2, huono.stdout + huono.stderr)
        ohje = subprocess.run(
            [PYTHON, BOTTI, "--help"],
            cwd=JUURI, capture_output=True, text=True, check=False,
        )
        self.assertIn("--aikakone", ohje.stdout)
        self.assertIn("--replay", ohje.stdout)

    def test_cli_live_vaatii_luvan(self):
        tulos = subprocess.run(
            [PYTHON, BOTTI, "--aikakone", KESKUSTELUT, "--url", "http://localhost:3000/chat"],
            cwd=JUURI, capture_output=True, text=True, check=False,
        )
        self.assertNotEqual(tulos.returncode, 0)
        self.assertIn("--lupa", tulos.stderr + tulos.stdout)

    def test_offline_tarkistus_sisaltaa_aikakoneen(self):
        with tempfile.TemporaryDirectory() as kansio:
            tulos = subprocess.run(
                [PYTHON, BOTTI, "--offline-tarkistus", "--ulos", kansio],
                cwd=JUURI, capture_output=True, text=True, check=False,
            )
            self.assertEqual(tulos.returncode, 0, tulos.stdout + tulos.stderr)
            self.assertTrue(os.path.exists(os.path.join(kansio, "aikakone.json")))


if __name__ == "__main__":
    unittest.main()
