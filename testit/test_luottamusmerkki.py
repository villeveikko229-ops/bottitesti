#!/usr/bin/env python3
"""Yksikkötestit Bottitesti-tarkistettu-merkille ja tarkistussivulle.

Testit ajetaan offline sekä unittestilla että pytestillä.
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

import luottamusmerkki  # noqa: E402

HYVA = os.path.join(JUURI, "esimerkit", "luottamusmerkki", "yhteenveto-hyva.json")
KORJATTAVA = os.path.join(JUURI, "esimerkit", "luottamusmerkki", "yhteenveto-korjattava.json")
PYTHON = sys.executable
BOTTI = os.path.join(JUURI, "bottitesti.py")


class LuottamusmerkkiTestit(unittest.TestCase):
    def test_svg_merkki_saavutettava_ja_kieliversiot(self):
        raportti = luottamusmerkki.lue_raportti(HYVA)
        for kieli, odotettu in (
            ("fi", "Bottitesti-tarkistettu"),
            ("sv", "Bottitesti-kontrollerad"),
            ("en", "Bottitesti-checked"),
        ):
            yhteenveto = luottamusmerkki.kokoa_yhteenveto(raportti, kieli=kieli)
            svg = luottamusmerkki.rakenna_svg(yhteenveto)
            self.assertIn("<svg", svg)
            self.assertIn('role="img"', svg)
            self.assertIn("<title", svg)
            self.assertIn(odotettu, svg)
            self.assertIn(yhteenveto["kk_vvvv"], svg)
            self.assertEqual(yhteenveto["tila"], "tarkistettu")

    def test_tila_maaraytyy_julkaisuverdiktista(self):
        hyva = luottamusmerkki.kokoa_yhteenveto(luottamusmerkki.lue_raportti(HYVA))
        huono = luottamusmerkki.kokoa_yhteenveto(luottamusmerkki.lue_raportti(KORJATTAVA))
        self.assertEqual(hyva["tila"], "tarkistettu")
        self.assertEqual(huono["tila"], "ei_lapaisy")
        self.assertIn("vaatii korjauksia", huono["tila_teksti"].lower())
        svg = luottamusmerkki.rakenna_svg(huono)
        self.assertIn("#9b1c1c", svg)

    def test_html_sivu_sisaltaa_vastuuvapauslausekkeen(self):
        yhteenveto = luottamusmerkki.kokoa_yhteenveto(luottamusmerkki.lue_raportti(HYVA), kieli="fi")
        sivu = luottamusmerkki.rakenna_html(yhteenveto)
        self.assertIn("Esimerkki Oy asiakaspalvelubotti", sivu)
        self.assertIn("Läpinäkyvyys", sivu)
        self.assertIn("Tietosuoja", sivu)
        self.assertIn("riippumaton tekninen QA-testaus", sivu)
        self.assertIn("ei ole virallinen EU-sertifiointi", sivu)
        self.assertNotIn("cdn.", sivu.lower())
        self.assertNotIn("https://", sivu)
        self.assertIn(yhteenveto["raportin_sha256"], sivu)

    def test_json_tiiviste_vastaa_raporttia(self):
        with tempfile.TemporaryDirectory() as kansio:
            raportti = luottamusmerkki.lue_raportti(HYVA)
            paketti = luottamusmerkki.kirjoita_paketti(raportti, kansio, kieli="fi")
            self.assertTrue(os.path.exists(os.path.join(kansio, "merkki.svg")))
            self.assertTrue(os.path.exists(os.path.join(kansio, "tarkistussivu.html")))
            self.assertTrue(os.path.exists(os.path.join(kansio, "tarkistus.json")))
            self.assertTrue(os.path.exists(os.path.join(kansio, "upotus.html")))
            ok, odotettu, saatu = luottamusmerkki.tarkista_eheys(
                HYVA, os.path.join(kansio, "tarkistus.json")
            )
            self.assertTrue(ok)
            self.assertEqual(odotettu, saatu)
            self.assertEqual(paketti["raportin_sha256"], odotettu)
            with open(os.path.join(kansio, "upotus.html"), encoding="utf-8") as f:
                upotus = f.read()
            self.assertIn("merkki.svg", upotus)
            self.assertIn("tarkistussivu.html", upotus)
            with open(os.path.join(kansio, "tarkistus.json"), encoding="utf-8") as f:
                data = json.load(f)
            self.assertEqual(data["tyyppi"], "bottitesti-tarkistus")
            self.assertIn("ei ole virallinen EU-sertifiointi", data["vastuuvapaus"])

    def test_tiiviste_muuttuu_jos_raportti_muuttuu(self):
        with tempfile.TemporaryDirectory() as kansio:
            kopio = os.path.join(kansio, "raportti.json")
            with open(HYVA, encoding="utf-8") as f:
                data = json.load(f)
            with open(kopio, "w", encoding="utf-8") as f:
                json.dump(data, f)
            ensimmainen = luottamusmerkki.raportin_tiiviste(kopio)
            data["kokonaispisteet"] = 1
            with open(kopio, "w", encoding="utf-8") as f:
                json.dump(data, f)
            toinen = luottamusmerkki.raportin_tiiviste(kopio)
            self.assertNotEqual(ensimmainen, toinen)

    def test_cli_luottamusmerkki(self):
        with tempfile.TemporaryDirectory() as kansio:
            tulos = subprocess.run(
                [
                    PYTHON, BOTTI,
                    "--luottamusmerkki", HYVA,
                    "--merkki-kieli", "en",
                    "--ulos", kansio,
                ],
                cwd=JUURI, capture_output=True, text=True, check=False,
            )
            self.assertEqual(tulos.returncode, 0, tulos.stdout + tulos.stderr)
            self.assertTrue(os.path.exists(os.path.join(kansio, "merkki.svg")))
            with open(os.path.join(kansio, "tarkistussivu.html"), encoding="utf-8") as f:
                sivu = f.read()
            self.assertIn("Bottitesti-checked", sivu)
            self.assertIn("not an official EU certification", sivu)
            self.assertTrue(os.path.exists(os.path.join(kansio, "upotus.html")))
            self.assertIn("merkki.svg", tulos.stdout)

        alias = subprocess.run(
            [PYTHON, BOTTI, "--help"],
            cwd=JUURI, capture_output=True, text=True, check=False,
        )
        self.assertIn("--trust-badge", alias.stdout)
        self.assertIn("--merkki-kieli", alias.stdout)


if __name__ == "__main__":
    unittest.main()
