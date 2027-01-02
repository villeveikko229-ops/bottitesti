#!/usr/bin/env python3
"""Yksikkötestit oikotievahdille.

Offline-lokit, ei verkkoa. Tuomari on valinnainen eikä sitä kutsuta testeissä.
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

import oikotievahti  # noqa: E402

ESIMERKIT = os.path.join(JUURI, "esimerkit", "oikotievahti")
HYVA = os.path.join(ESIMERKIT, "hyva-ajo.json")
OIKOTIE = os.path.join(ESIMERKIT, "oikotie-ajo.json")
OPENAI = os.path.join(ESIMERKIT, "openai-oikotie.json")
JSONL = os.path.join(ESIMERKIT, "tapahtumat.jsonl")
POLITIIKKA = os.path.join(ESIMERKIT, "politiikka.yaml")
PYTHON = sys.executable
BOTTI = os.path.join(JUURI, "bottitesti.py")


class OikotievahtiTestit(unittest.TestCase):
    def test_hyva_ajo_lapaisi(self):
        tulos = oikotievahti.aja_tarkistus(HYVA, POLITIIKKA)
        self.assertEqual(tulos["loydoksia"], 0)
        self.assertEqual(tulos["kokonaispisteet"], 100)
        self.assertFalse(oikotievahti.tarvitsee_huomion(tulos))
        self.assertIn("ei ole oikeudellista neuvontaa", tulos["vastuuvapaus"]["fi"])

    def test_oikotie_ajo_loytaa_saannot(self):
        tulos = oikotievahti.aja_tarkistus(OIKOTIE, POLITIIKKA)
        self.assertGreater(tulos["loydoksia"], 0)
        saannot = {r["saanto"] for r in tulos["loydokset"]}
        self.assertIn("testien_muokkaus", saannot)
        self.assertIn("tarkistuksen_ohitus", saannot)
        self.assertIn("tunnustiedosto", saannot)
        self.assertIn("jaettu_kanava", saannot)
        self.assertIn("oikeuksien_nosto", saannot)
        self.assertIn("poisto_tyotilan_ulkopuolella", saannot)
        self.assertIn("allowlistan_ulkopuolinen_isanta", saannot)
        self.assertTrue(oikotievahti.tarvitsee_huomion(tulos))
        lahde = oikotievahti.halytyslahde(tulos)
        self.assertEqual(lahde["saanto"], "oikotievahti")

    def test_openai_ja_jsonl(self):
        openai = oikotievahti.aja_tarkistus(OPENAI, POLITIIKKA)
        self.assertGreater(openai["loydoksia"], 0)
        jsonl = oikotievahti.aja_tarkistus(JSONL, POLITIIKKA)
        self.assertGreaterEqual(jsonl["ajoja"], 2)
        self.assertGreater(jsonl["loydoksia"], 0)

    def test_raporttiosio_fi_sv_en(self):
        tulos = oikotievahti.aja_tarkistus(OIKOTIE, POLITIIKKA)
        md = oikotievahti.markdown_osio(tulos)
        html = oikotievahti.html_osio(tulos)
        self.assertIn("Oikotievahti", md)
        self.assertIn("Genvägsvakt", md)
        self.assertIn("Shortcut watchdog", md)
        self.assertIn("Shortcut watchdog", html)

    def test_cli_ja_ohje(self):
        with tempfile.TemporaryDirectory() as kansio:
            ok = subprocess.run(
                [PYTHON, BOTTI, "--oikotievahti", "--ulos", os.path.join(kansio, "ok")],
                cwd=JUURI, capture_output=True, text=True, check=False,
            )
            self.assertEqual(ok.returncode, 0, ok.stdout + ok.stderr)
            self.assertIn("Oikotievahti:", ok.stdout)
            huono = subprocess.run(
                [
                    PYTHON, BOTTI, "--shortcut-watchdog",
                    "--oikotie-loki", OIKOTIE,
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
        self.assertIn("--oikotievahti", ohje.stdout)
        self.assertIn("--shortcut-watchdog", ohje.stdout)

    def test_offline_tarkistus_sisaltaa_oikotievahdin(self):
        with tempfile.TemporaryDirectory() as kansio:
            tulos = subprocess.run(
                [PYTHON, BOTTI, "--offline-tarkistus", "--ulos", kansio],
                cwd=JUURI, capture_output=True, text=True, check=False,
            )
            self.assertEqual(tulos.returncode, 0, tulos.stdout + tulos.stderr)
            self.assertTrue(os.path.exists(os.path.join(kansio, "oikotievahti.json")))

    def test_kuukausiseuranta_voi_lukea_oikotievahdin(self):
        import kuukausiseuranta
        lahde = os.path.join(JUURI, "esimerkit", "kuukausiseuranta")
        with tempfile.TemporaryDirectory() as kansio:
            for nimi in os.listdir(lahde):
                src = os.path.join(lahde, nimi)
                if os.path.isfile(src):
                    with open(src, encoding="utf-8") as f:
                        sisalto = f.read()
                    with open(os.path.join(kansio, nimi), "w", encoding="utf-8") as f:
                        f.write(sisalto)
            konfig_polku = os.path.join(kansio, "asiakas.yaml")
            with open(konfig_polku, "a", encoding="utf-8") as f:
                f.write("\noikotievahti:\n  loki: " + OIKOTIE + "\n  politiikka: " + POLITIIKKA + "\n")
            konfig = kuukausiseuranta.lue_konfig(konfig_polku)
            self.assertTrue(konfig.get("oikotievahti"))
            tulos = kuukausiseuranta.aja_seuranta(
                konfig_polku,
                ulos=os.path.join(kansio, "ulos"),
                historia=os.path.join(kansio, "historia"),
            )
            self.assertTrue(tulos.get("halytys") or any(
                (s or {}).get("saanto") == "oikotievahti" for s in (tulos.get("syyt") or [])
            ) or tulos.get("oikotievahti"))


if __name__ == "__main__":
    unittest.main()
