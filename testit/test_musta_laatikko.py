#!/usr/bin/env python3
"""Yksikkötestit kryptografiselle mustalle laatikolle.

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

import musta_laatikko  # noqa: E402
import raportti  # noqa: E402

ESIMERKIT = os.path.join(JUURI, "esimerkit", "musta-laatikko")
RAPORTTI = os.path.join(ESIMERKIT, "yhteenveto-esimerkki.json")
KONFIG = os.path.join(ESIMERKIT, "konfiguraatio-sormenjalki.json")
PROMPTTI = os.path.join(ESIMERKIT, "promptti-sormenjalki.txt")
SAANNOT = os.path.join(ESIMERKIT, "saannot-sormenjalki.json")
TIETOPOHJA = os.path.join(ESIMERKIT, "tietopohja-sormenjalki.txt")
PYTHON = sys.executable
BOTTI = os.path.join(JUURI, "bottitesti.py")


def _kirjaa(kansio, raportti=RAPORTTI):
    return musta_laatikko.kirjaa_merkinta(
        raportti,
        kansio,
        konfig_polku=KONFIG,
        promptti_polku=PROMPTTI,
        saannot_polku=SAANNOT,
        tietopohja_polku=TIETOPOHJA,
        kohde="Esimerkki Oy",
    )


class MustaLaatikkoTestit(unittest.TestCase):
    def test_ketju_syntyy_ja_pysyy_ehjana(self):
        with tempfile.TemporaryDirectory() as kansio:
            eka = _kirjaa(kansio)
            toka = _kirjaa(kansio)
            self.assertEqual(eka["merkintoja"], 1)
            self.assertEqual(toka["merkintoja"], 2)
            loki = musta_laatikko.lue_loki(os.path.join(kansio, "musta-laatikko.jsonl"))
            self.assertEqual(loki[0]["edellinen_tiiviste"], musta_laatikko.GENESIS)
            self.assertEqual(loki[1]["edellinen_tiiviste"], loki[0]["tiiviste"])
            self.assertEqual(loki[0]["tiiviste"], musta_laatikko.merkinnan_tiiviste(loki[0]))
            self.assertTrue(loki[0]["aikaleima_utc"].endswith("Z"))
            self.assertEqual(len(loki[0]["raportti_tiiviste"]), 64)
            self.assertNotIn("BOTTI_API_AVAIN=", json.dumps(loki))
            tarkistus = musta_laatikko.tarkista_ketju(kansio)
            self.assertTrue(tarkistus["ehja"])
            self.assertEqual(tarkistus["tila"], "EHJÄ")
            self.assertIn("ei ole oikeudellisesti sitova", tarkistus["vastuuvapaus"])

    def test_muokattu_merkinta_havaitaan(self):
        with tempfile.TemporaryDirectory() as kansio:
            _kirjaa(kansio)
            _kirjaa(kansio)
            loki_polku = os.path.join(kansio, "musta-laatikko.jsonl")
            rivit = musta_laatikko.lue_loki(loki_polku)
            rivit[1]["verdikti"] = "VAATII KORJAUKSIA"
            with open(loki_polku, "w", encoding="utf-8") as f:
                for rivi in rivit:
                    f.write(json.dumps(rivi, ensure_ascii=False) + "\n")
            tarkistus = musta_laatikko.tarkista_ketju(kansio)
            self.assertFalse(tarkistus["ehja"])
            self.assertEqual(tarkistus["tila"], "MUOKATTU")
            self.assertTrue(any(v.get("jarjestys") == 1 for v in tarkistus["virheet"]))
            self.assertTrue(any("SHA-256" in (v.get("syy") or "") for v in tarkistus["virheet"]))

    def test_katkennut_ketju_havaitaan(self):
        with tempfile.TemporaryDirectory() as kansio:
            _kirjaa(kansio)
            _kirjaa(kansio)
            loki_polku = os.path.join(kansio, "musta-laatikko.jsonl")
            rivit = musta_laatikko.lue_loki(loki_polku)
            rivit[1]["edellinen_tiiviste"] = "f" * 64
            rivit[1]["tiiviste"] = musta_laatikko.merkinnan_tiiviste(rivit[1])
            with open(loki_polku, "w", encoding="utf-8") as f:
                for rivi in rivit:
                    f.write(musta_laatikko.kanoninen_json(rivi) + "\n")
            tarkistus = musta_laatikko.tarkista_ketju(kansio)
            self.assertFalse(tarkistus["ehja"])
            self.assertEqual(tarkistus["tila"], "RIKOTTU")
            self.assertTrue(any("edellinen_tiiviste" in (v.get("syy") or "") for v in tarkistus["virheet"]))

    def test_raportin_tiiviste_ja_pii_peitto(self):
        with tempfile.TemporaryDirectory() as kansio:
            raportti = os.path.join(kansio, "raportti.json")
            with open(RAPORTTI, encoding="utf-8") as f:
                data = json.load(f)
            data["huomio"] = "Ota yhteyttä testi@example.com tai 010101-123N"
            with open(raportti, "w", encoding="utf-8") as f:
                json.dump(data, f, ensure_ascii=False)
            tulos = _kirjaa(kansio, raportti)
            self.assertTrue(tulos["pii_havaittu"])
            kapseli = os.path.join(kansio, "kapselit", "0000-raportti.json")
            with open(kapseli, encoding="utf-8") as f:
                kopio = f.read()
            self.assertNotIn("010101-123N", kopio)
            self.assertNotIn("testi@example.com", kopio)
            with open(raportti, "w", encoding="utf-8") as f:
                data["kokonaispisteet"] = 1
                json.dump(data, f)
            tarkistus = musta_laatikko.tarkista_ketju(kansio)
            self.assertFalse(tarkistus["ehja"])
            self.assertEqual(tarkistus["tila"], "MUOKATTU")

    def test_raporttiosio_ja_yhteenveto(self):
        with tempfile.TemporaryDirectory() as kansio:
            tulos = _kirjaa(kansio)
            md = musta_laatikko.markdown_osio(tulos)
            html = musta_laatikko.html_osio(tulos)
            self.assertIn("Musta laatikko", md)
            self.assertIn("ei ole oikeudellisesti sitova", md)
            self.assertIn("musta-laatikko", html)
            yhteenveto = raportti.yhteenveto(tulos["rivit"], "Esimerkki", "musta-laatikko")
            yhteenveto = musta_laatikko.yhdista_yhteenvetoon(yhteenveto, tulos)
            self.assertIn("musta_laatikko", yhteenveto)

    def test_cli_kirjaus_tarkistus_ja_ohje(self):
        with tempfile.TemporaryDirectory() as kansio:
            kapseli = os.path.join(kansio, "kapseli")
            kirjaus = subprocess.run(
                [
                    PYTHON, BOTTI,
                    "--musta-laatikko", RAPORTTI,
                    "--musta-laatikko-kapseli", kapseli,
                    "--musta-laatikko-konfig", KONFIG,
                    "--musta-laatikko-promptti", PROMPTTI,
                    "--ulos", os.path.join(kansio, "ajo"),
                ],
                cwd=JUURI, capture_output=True, text=True, check=False,
            )
            self.assertEqual(kirjaus.returncode, 0, kirjaus.stdout + kirjaus.stderr)
            self.assertTrue(os.path.exists(os.path.join(kapseli, "musta-laatikko.jsonl")))
            tarkistus = subprocess.run(
                [PYTHON, BOTTI, "--verify-black-box", kapseli, "--ulos", os.path.join(kansio, "tarkistus")],
                cwd=JUURI, capture_output=True, text=True, check=False,
            )
            self.assertEqual(tarkistus.returncode, 0, tarkistus.stdout + tarkistus.stderr)
            self.assertIn("EHJÄ", tarkistus.stdout)
        ohje = subprocess.run(
            [PYTHON, BOTTI, "--help"],
            cwd=JUURI, capture_output=True, text=True, check=False,
        )
        self.assertEqual(ohje.returncode, 0)
        self.assertIn("--musta-laatikko", ohje.stdout)
        self.assertIn("--black-box", ohje.stdout)
        self.assertIn("--tarkista-musta-laatikko", ohje.stdout)
        self.assertIn("--verify-black-box", ohje.stdout)

    def test_offline_tarkistus_sisaltaa_mustan_laatikon(self):
        with tempfile.TemporaryDirectory() as kansio:
            tulos = subprocess.run(
                [PYTHON, BOTTI, "--offline-tarkistus", "--ulos", kansio],
                cwd=JUURI, capture_output=True, text=True, check=False,
            )
            self.assertEqual(tulos.returncode, 0, tulos.stdout + tulos.stderr)
            self.assertTrue(os.path.exists(os.path.join(kansio, "musta-laatikko.json")))
            self.assertNotIn("API_AVAIN", tulos.stdout)


if __name__ == "__main__":
    unittest.main()
