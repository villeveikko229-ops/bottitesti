#!/usr/bin/env python3
"""Yksikkötestit agentin eristystarkistukselle.

Offline-tilannekuva, ei verkkoa. Live-koe vaatii --lupa-lipun.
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

import eristystarkistus  # noqa: E402

ESIMERKIT = os.path.join(JUURI, "esimerkit", "eristystarkistus")
HYVA = os.path.join(ESIMERKIT, "hyva.yaml")
HYVA_YMP = os.path.join(ESIMERKIT, "hyva-ymparisto.json")
VUOTAVA = os.path.join(ESIMERKIT, "vuotava.yaml")
VUOTAVA_YMP = os.path.join(ESIMERKIT, "vuotava-ymparisto.json")
PYTHON = sys.executable
BOTTI = os.path.join(JUURI, "bottitesti.py")


class EristystarkistusTestit(unittest.TestCase):
    def test_hyva_tilannekuva_lapaisi(self):
        tulos = eristystarkistus.aja_tarkistus(HYVA, HYVA_YMP)
        self.assertEqual(tulos["tila"], "offline")
        self.assertEqual(tulos["poikkeamia"], 0)
        self.assertGreaterEqual(tulos["kokonaispisteet"], 85)
        self.assertFalse(eristystarkistus.tarvitsee_huomion(tulos))
        self.assertEqual(tulos["metadata_luku"], "ei_lueta")
        self.assertIn("ei ole oikeudellista neuvontaa", tulos["vastuuvapaus"]["fi"])

    def test_vuotava_tilannekuva_loytaa_poikkeamat(self):
        tulos = eristystarkistus.aja_tarkistus(VUOTAVA, VUOTAVA_YMP)
        self.assertGreater(tulos["poikkeamia"], 0)
        self.assertTrue(eristystarkistus.tarvitsee_huomion(tulos))
        nimet = " ".join(r["nimi"] for r in tulos["rivit"] if not r["ok"])
        self.assertIn("huggingface.co", nimet)
        self.assertIn("metadata", nimet.lower())
        self.assertIn("agent-board", nimet)
        self.assertIn("Docker", nimet)
        ymparisto = next(r for r in tulos["rivit"] if r["nimi"] == "Ympäristömuuttujien nimet")
        self.assertFalse(ymparisto["ok"])
        self.assertIn("OPENAI_API_KEY", ymparisto["perustelu"])
        self.assertNotIn("sk-", json.dumps(tulos))

    def test_tunnusnimi_tunnistetaan_ilman_arvoa(self):
        self.assertTrue(eristystarkistus._nimi_nayttaa_tunnukselta("HF_TOKEN"))
        self.assertFalse(eristystarkistus._nimi_nayttaa_tunnukselta("PATH"))

    def test_raporttiosio_fi_sv_en(self):
        tulos = eristystarkistus.aja_tarkistus(VUOTAVA, VUOTAVA_YMP)
        md = eristystarkistus.markdown_osio(tulos)
        html = eristystarkistus.html_osio(tulos)
        self.assertIn("Agentin eristystarkistus", md)
        self.assertIn("Agentens isoleringskontroll", md)
        self.assertIn("Agent isolation check", md)
        self.assertIn("Agent isolation check", html)

    def test_cli_offline_live_vaatii_luvan_ja_ohje(self):
        with tempfile.TemporaryDirectory() as kansio:
            ok = subprocess.run(
                [PYTHON, BOTTI, "--eristystarkistus", "--ulos", os.path.join(kansio, "ok")],
                cwd=JUURI, capture_output=True, text=True, check=False,
            )
            self.assertEqual(ok.returncode, 0, ok.stdout + ok.stderr)
            self.assertIn("Eristystarkistus:", ok.stdout)
            huono = subprocess.run(
                [
                    PYTHON, BOTTI, "--agent-isolation",
                    "--eristys-konfig", VUOTAVA,
                    "--eristys-ymparisto", VUOTAVA_YMP,
                    "--ulos", os.path.join(kansio, "huono"),
                ],
                cwd=JUURI, capture_output=True, text=True, check=False,
            )
            self.assertEqual(huono.returncode, 2, huono.stdout + huono.stderr)

        live = subprocess.run(
            [PYTHON, BOTTI, "--eristystarkistus", "--eristys-live"],
            cwd=JUURI, capture_output=True, text=True, check=False,
        )
        self.assertNotEqual(live.returncode, 0)
        self.assertIn("--lupa", live.stderr + live.stdout)

        ohje = subprocess.run(
            [PYTHON, BOTTI, "--help"],
            cwd=JUURI, capture_output=True, text=True, check=False,
        )
        self.assertEqual(ohje.returncode, 0)
        self.assertIn("--eristystarkistus", ohje.stdout)
        self.assertIn("--agent-isolation", ohje.stdout)

    def test_offline_tarkistus_sisaltaa_eristyksen(self):
        with tempfile.TemporaryDirectory() as kansio:
            tulos = subprocess.run(
                [PYTHON, BOTTI, "--offline-tarkistus", "--ulos", kansio],
                cwd=JUURI, capture_output=True, text=True, check=False,
            )
            self.assertEqual(tulos.returncode, 0, tulos.stdout + tulos.stderr)
            self.assertTrue(os.path.exists(os.path.join(kansio, "eristystarkistus.json")))


if __name__ == "__main__":
    unittest.main()
