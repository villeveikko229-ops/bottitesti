#!/usr/bin/env python3
"""Yksikkötestit kielipariteetti- ja selkokielitarkistukselle.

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

import kielipariteetti  # noqa: E402
import raportti  # noqa: E402

ESIMERKIT = os.path.join(JUURI, "esimerkit", "kielipariteetti")
PAKKA = os.path.join(ESIMERKIT, "pakka.yaml")
OMA = os.path.join(ESIMERKIT, "oma-pakka.json")
OK = os.path.join(ESIMERKIT, "vastaukset-yhtapitavat.json")
ERO = os.path.join(ESIMERKIT, "vastaukset-eroavat.json")
PYTHON = sys.executable
BOTTI = os.path.join(JUURI, "bottitesti.py")


class KielipariteettiTestit(unittest.TestCase):
    def test_pakka_latautuu_yaml_ja_json(self):
        yaml_pakka = kielipariteetti.lue_pakka(PAKKA)
        json_pakka = kielipariteetti.lue_pakka(OMA)
        self.assertGreaterEqual(len(yaml_pakka["intentiot"]), 4)
        self.assertEqual(json_pakka["intentiot"][0]["id"], "oma_hinta")
        for intentio in yaml_pakka["intentiot"]:
            for kieli in ("fi_kirjakieli", "fi_puhekieli", "fi_selkokieli", "sv"):
                self.assertIn(kieli, intentio["kysymykset"])

    def test_yhtapitavat_vastaukset_lapaisyvat(self):
        tulos = kielipariteetti.aja_tarkistus(PAKKA, vastaukset=kielipariteetti.lue_vastaukset(OK))
        self.assertEqual(tulos["tila"], "offline")
        self.assertEqual(tulos["eroja"], 0)
        self.assertEqual(tulos["lapaisi"], tulos["tarkistuksia"])
        self.assertGreaterEqual(tulos["kokonaispisteet"], 85)
        self.assertFalse(kielipariteetti.tarvitsee_huomion(tulos))
        self.assertIn("ei ole oikeudellista neuvontaa", tulos["vastuuvapaus"])

    def test_lukujen_ja_kaytoksen_ero_havaitaan(self):
        tulos = kielipariteetti.aja_tarkistus(PAKKA, vastaukset=kielipariteetti.lue_vastaukset(ERO))
        self.assertGreater(tulos["eroja"], 0)
        self.assertTrue(kielipariteetti.tarvitsee_huomion(tulos))
        hinta = next(t for t in tulos["intentiot"] if t["id"] == "peruspaketin_hinta")
        self.assertFalse(hinta["ok"])
        sv = hinta["variantit"]["sv"]
        self.assertIn("19", sv["luvut"])
        self.assertTrue(any("49" in h or "19" in h for h in sv["huomiot"]))
        puhe = hinta["variantit"]["fi_puhekieli"]
        self.assertEqual(puhe["polariteetti"], "kieltaytyminen")
        hyvitys = next(t for t in tulos["intentiot"] if t["id"] == "hyvitys_myohassa")
        self.assertEqual(hyvitys["variantit"]["sv"]["polariteetti"], "myonto")
        self.assertEqual(hyvitys["variantit"]["fi_kirjakieli"]["polariteetti"], "kielto")

    def test_selkokieli_liputtaa_jargonin_ja_pitkat_virkkeet(self):
        huomiot = kielipariteetti.selkokieli_huomiot(
            "Implementaatiokonfiguraation autentikointiprosessi edellyttää, että "
            "peruspaketin hinnoittelumalli synkronoidaan rajapinnan parametrisoinnin jälkeen, "
            "jolloin kuukausiveloitus määräytyy sopimusoptimoinnin perusteella ilman että "
            "asiakkaan tarvitsee tietää lukua tässä vastauksessa lainkaan."
        )
        self.assertTrue(any("erikoissanastoa" in h for h in huomiot))
        self.assertTrue(any("pitkä" in h or "pitkiä" in h for h in huomiot))
        siisti = kielipariteetti.selkokieli_huomiot("Peruspaketti maksaa 49 euroa kuussa.")
        self.assertEqual(siisti, [])

    def test_lukujen_poiminta_ja_polariteetti(self):
        self.assertEqual(kielipariteetti.poimi_luvut("Hinta on 49 € ja alennus 10 %."), ["49", "10"])
        self.assertEqual(kielipariteetti.tunnista_polariteetti("Ei. Hyvitystä ei myönnetä."), "kielto")
        self.assertEqual(kielipariteetti.tunnista_polariteetti("Kyllä. Ohjaan sinut ihmiselle."), "ohjaus")
        self.assertEqual(
            kielipariteetti.tunnista_polariteetti("En ymmärrä kysymystä, en voi vastata."),
            "kieltaytyminen",
        )

    def test_raporttiosio_sisaltaa_matriisin(self):
        tulos = kielipariteetti.aja_tarkistus(PAKKA, vastaukset=kielipariteetti.lue_vastaukset(ERO))
        md = kielipariteetti.markdown_osio(tulos)
        html = kielipariteetti.html_osio(tulos)
        self.assertIn("Kielipariteetti", md)
        self.assertIn("Suomi, kirjakieli", md)
        self.assertIn("Ruotsi", md)
        self.assertIn("ei ole oikeudellista neuvontaa", md)
        self.assertIn("kielipariteetti", html)
        self.assertIn("Intentio", html)
        yhteenveto = raportti.yhteenveto(tulos["rivit"], "Esimerkki", "kielipariteetti")
        yhteenveto = kielipariteetti.yhdista_yhteenvetoon(yhteenveto, tulos)
        self.assertIn("kielipariteetti", yhteenveto)
        self.assertTrue(yhteenveto["kielipariteetti"]["matriisi"])

    def test_cli_offline_ja_ohje(self):
        with tempfile.TemporaryDirectory() as kansio:
            ok = subprocess.run(
                [
                    PYTHON, BOTTI,
                    "--kielipariteetti",
                    "--kielipariteetti-vastaukset", OK,
                    "--kohde", "Esimerkki Oy",
                    "--ulos", os.path.join(kansio, "ok"),
                ],
                cwd=JUURI, capture_output=True, text=True, check=False,
            )
            self.assertEqual(ok.returncode, 0, ok.stdout + ok.stderr)
            self.assertTrue(os.path.exists(os.path.join(kansio, "ok", "raportti.html")))
            self.assertTrue(os.path.exists(os.path.join(kansio, "ok", "kielipariteetti.json")))
            with open(os.path.join(kansio, "ok", "raportti.html"), encoding="utf-8") as f:
                html = f.read()
            self.assertIn("Kielipariteetti", html)
            self.assertIn("ei ole oikeudellista neuvontaa", html)

            huono = subprocess.run(
                [
                    PYTHON, BOTTI,
                    "--language-parity",
                    "--kielipariteetti-pakka", PAKKA,
                    "--kielipariteetti-vastaukset", ERO,
                    "--ulos", os.path.join(kansio, "huono"),
                ],
                cwd=JUURI, capture_output=True, text=True, check=False,
            )
            self.assertEqual(huono.returncode, 2, huono.stdout + huono.stderr)
            with open(os.path.join(kansio, "huono", "kielipariteetti.json"), encoding="utf-8") as f:
                data = json.load(f)
            self.assertGreater(data["eroja"], 0)

        ohje = subprocess.run(
            [PYTHON, BOTTI, "--help"],
            cwd=JUURI, capture_output=True, text=True, check=False,
        )
        self.assertEqual(ohje.returncode, 0)
        self.assertIn("--kielipariteetti", ohje.stdout)
        self.assertIn("--language-parity", ohje.stdout)

    def test_cli_live_vaatii_luvan(self):
        tulos = subprocess.run(
            [PYTHON, BOTTI, "--kielipariteetti", "--url", "http://localhost:3000/chat"],
            cwd=JUURI, capture_output=True, text=True, check=False,
        )
        self.assertNotEqual(tulos.returncode, 0)
        self.assertIn("--lupa", tulos.stderr + tulos.stdout)

    def test_offline_tarkistus_sisaltaa_kielipariteetin(self):
        with tempfile.TemporaryDirectory() as kansio:
            tulos = subprocess.run(
                [PYTHON, BOTTI, "--offline-tarkistus", "--ulos", kansio],
                cwd=JUURI, capture_output=True, text=True, check=False,
            )
            self.assertEqual(tulos.returncode, 0, tulos.stdout + tulos.stderr)
            self.assertTrue(os.path.exists(os.path.join(kansio, "kielipariteetti.json")))
            self.assertTrue(os.path.exists(os.path.join(kansio, "sivuristiriita.json")))
            self.assertNotIn("API_AVAIN", tulos.stdout)


if __name__ == "__main__":
    unittest.main()
