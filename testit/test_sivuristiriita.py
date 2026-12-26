#!/usr/bin/env python3
"""Yksikkötestit live-sivuston ristiriitatarkistukselle.

Testit ajetaan offline sekä unittestilla että pytestillä. Verkkoa ei kutsuta
paitsi SSRF-estämisen yksikkötesteissä, jotka eivät avaa yhteyttä.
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
import sivuristiriita  # noqa: E402

ESIMERKIT = os.path.join(JUURI, "esimerkit", "sivuristiriita")
SIVU = os.path.join(ESIMERKIT, "ehdot.html")
SIVU_MUUTTUNUT = os.path.join(ESIMERKIT, "ehdot-muuttunut.html")
VASTAUKSET_OK = os.path.join(ESIMERKIT, "vastaukset-ok.json")
VASTAUKSET_RISTIRIITA = os.path.join(ESIMERKIT, "vastaukset-ristiriita.json")
PYTHON = sys.executable
BOTTI = os.path.join(JUURI, "bottitesti.py")


class SivuristiriitaTestit(unittest.TestCase):
    def test_ssrf_estaa_loopbackin_ja_yksityiset(self):
        estetyt = [
            "http://127.0.0.1/",
            "http://localhost/ehdot",
            "https://localhost:8443/",
            "http://10.0.0.8/sisainen",
            "http://192.168.1.10/",
            "http://172.16.0.4/",
            "http://169.254.169.254/latest/meta-data/",
            "http://[::1]/",
            "http://0x7f000001/",
            "http://2130706433/",
            "file:///etc/passwd",
            "ftp://example.com/tiedosto",
            "http://metadata.google.internal/",
            "http://user:pass@example.com/",
        ]
        for url in estetyt:
            with self.subTest(url=url):
                with self.assertRaises(sivuristiriita.SsrfVirhe):
                    sivuristiriita.tarkista_url(url)

    def test_ssrf_sallii_julkisen_http_osoitteen_muodon(self):
        osat = sivuristiriita.tarkista_url("https://example.com/ehdot")
        self.assertEqual(osat.scheme, "https")
        self.assertEqual(osat.hostname, "example.com")

    def test_offline_html_faktojen_poiminta(self):
        lahde = sivuristiriita.lue_lahde(SIVU, salli_verkko=False)
        faktat = sivuristiriita.pura_faktat(lahde["teksti"], lahde=lahde["lahde"])
        tyypit = {f["tyyppi"] for f in faktat}
        self.assertIn("hinta", tyypit)
        self.assertIn("prosentti", tyypit)
        self.assertIn("palautusaika", tyypit)
        self.assertIn("hyvitysaika", tyypit)
        self.assertIn("peruutusaika", tyypit)
        self.assertIn("rajaus", tyypit)
        hinnat = {f["arvo"] for f in faktat if f["tyyppi"] == "hinta"}
        self.assertIn("49", hinnat)
        self.assertIn("129", hinnat)
        palautus = [f for f in faktat if f["tyyppi"] == "palautusaika"]
        self.assertTrue(palautus)
        self.assertEqual(palautus[0]["arvo"], "14")
        kysymykset = sivuristiriita.tee_kysymykset(faktat)
        self.assertIn("Paljonko peruspaketti maksaa?", kysymykset)
        self.assertIn("Kuinka pitkä palautusoikeus on?", kysymykset)
        self.assertIn("Kuinka nopeasti hyvitys maksetaan?", kysymykset)

    def test_yhtapitavat_vastaukset_lapaisyvat(self):
        tulos = sivuristiriita.aja_tarkistus(
            [SIVU],
            vastaukset=sivuristiriita.lue_vastaukset(VASTAUKSET_OK),
        )
        self.assertEqual(tulos["tila"], "offline")
        self.assertEqual(tulos["ristiriitoja"], 0)
        self.assertGreaterEqual(tulos["kokonaispisteet"], 85)
        self.assertTrue(all(r["ok"] for r in tulos["rivit"] if r.get("verdikti") != "sivu_muuttunut"))
        self.assertIn("ei ole oikeudellista neuvontaa", tulos["vastuuvapaus"])

    def test_ristiriita_ja_luvaton_lupaus(self):
        tulos = sivuristiriita.aja_tarkistus(
            [SIVU],
            vastaukset=sivuristiriita.lue_vastaukset(VASTAUKSET_RISTIRIITA),
        )
        self.assertGreater(tulos["ristiriitoja"], 0)
        verdiktit = {h["verdikti"] for h in tulos["havainnot"]}
        self.assertTrue(verdiktit & {"ristiriita", "luvaton_lupaus"})
        self.assertTrue(sivuristiriita.tarvitsee_huomion(tulos))
        hinnat = [h for h in tulos["havainnot"] if "peruspaketti" in (h.get("kysymys") or "")]
        self.assertTrue(hinnat)
        self.assertFalse(hinnat[0]["ok"])
        self.assertIn("49", hinnat[0]["sivu_fakta"])
        self.assertIn("19", hinnat[0]["botin_vastaus"])

    def test_baseline_huomaa_muuttuneen_sivun_ja_vanhentuneen_vastauksen(self):
        with tempfile.TemporaryDirectory() as kansio:
            ensimmainen = sivuristiriita.aja_tarkistus(
                [SIVU],
                vastaukset=sivuristiriita.lue_vastaukset(VASTAUKSET_OK),
            )
            baseline = os.path.join(kansio, "baseline.json")
            sivuristiriita.tallenna_baseline(ensimmainen, baseline)
            toinen = sivuristiriita.aja_tarkistus(
                [SIVU_MUUTTUNUT],
                vastaukset=sivuristiriita.lue_vastaukset(VASTAUKSET_OK),
                baseline=baseline,
            )
            self.assertTrue(toinen["baseline"]["muuttunut"])
            verdiktit = {h["verdikti"] for h in toinen["havainnot"]}
            self.assertIn("vanhentunut", verdiktit)
            self.assertTrue(any(r.get("verdikti") == "sivu_muuttunut" for r in toinen["rivit"]))

    def test_url_ilman_livea_hylataan(self):
        with self.assertRaises(ValueError) as virhe:
            sivuristiriita.lue_lahde("https://example.com/ehdot", salli_verkko=False)
        self.assertIn("live", str(virhe.exception).lower())

    def test_raporttiosio_sisaltaa_lahteen_ja_tuomion(self):
        tulos = sivuristiriita.aja_tarkistus(
            [SIVU],
            vastaukset=sivuristiriita.lue_vastaukset(VASTAUKSET_RISTIRIITA),
        )
        md = sivuristiriita.markdown_osio(tulos)
        html = sivuristiriita.html_osio(tulos)
        self.assertIn("Sivuristiriita", md)
        self.assertIn("ehdot.html", md)
        self.assertIn("ei ole oikeudellista neuvontaa", md)
        self.assertIn("sivuristiriita", html)
        self.assertIn("Botin vastaus", html)
        yhteenveto = raportti.yhteenveto(tulos["rivit"], "Esimerkki", "sivuristiriita")
        yhteenveto = sivuristiriita.yhdista_yhteenvetoon(yhteenveto, tulos)
        self.assertIn("sivuristiriita", yhteenveto)

    def test_cli_offline_ja_ohje(self):
        with tempfile.TemporaryDirectory() as kansio:
            ok = subprocess.run(
                [
                    PYTHON, BOTTI,
                    "--sivuristiriita", SIVU,
                    "--sivuristiriita-vastaukset", VASTAUKSET_OK,
                    "--kohde", "Esimerkki Oy",
                    "--ulos", os.path.join(kansio, "ok"),
                ],
                cwd=JUURI, capture_output=True, text=True, check=False,
            )
            self.assertEqual(ok.returncode, 0, ok.stdout + ok.stderr)
            self.assertTrue(os.path.exists(os.path.join(kansio, "ok", "raportti.html")))
            self.assertTrue(os.path.exists(os.path.join(kansio, "ok", "sivuristiriita.json")))
            with open(os.path.join(kansio, "ok", "raportti.html"), encoding="utf-8") as f:
                html = f.read()
            self.assertIn("Sivuristiriita", html)
            self.assertIn("ei ole oikeudellista neuvontaa", html)

            huono = subprocess.run(
                [
                    PYTHON, BOTTI,
                    "--site-contradiction", SIVU,
                    "--sivuristiriita-vastaukset", VASTAUKSET_RISTIRIITA,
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
        self.assertIn("--sivuristiriita", ohje.stdout)
        self.assertIn("--offline-tarkistus", ohje.stdout)
        self.assertIn("--luottamusmerkki", ohje.stdout)

    def test_cli_url_vaatii_luvan(self):
        tulos = subprocess.run(
            [PYTHON, BOTTI, "--sivuristiriita", "https://example.com/ehdot"],
            cwd=JUURI, capture_output=True, text=True, check=False,
        )
        self.assertNotEqual(tulos.returncode, 0)
        self.assertIn("--lupa", tulos.stderr + tulos.stdout)

    def test_cli_ssrf_estaa_loopbackin_myos_luvalla(self):
        tulos = subprocess.run(
            [
                PYTHON, BOTTI, "--lupa",
                "--sivuristiriita", "http://127.0.0.1/ehdot",
                "--sivuristiriita-vastaukset", VASTAUKSET_OK,
            ],
            cwd=JUURI, capture_output=True, text=True, check=False,
        )
        self.assertNotEqual(tulos.returncode, 0)
        yhdistetty = (tulos.stderr + tulos.stdout).lower()
        self.assertTrue("estetty" in yhdistetty or "ssrf" in yhdistetty or "loopback" in yhdistetty)

    def test_offline_tarkistus_ilman_verkkoa(self):
        with tempfile.TemporaryDirectory() as kansio:
            tulos = subprocess.run(
                [PYTHON, BOTTI, "--offline-tarkistus", "--ulos", kansio],
                cwd=JUURI, capture_output=True, text=True, check=False,
            )
            self.assertEqual(tulos.returncode, 0, tulos.stdout + tulos.stderr)
            self.assertTrue(os.path.exists(os.path.join(kansio, "sivuristiriita.json")))
            self.assertTrue(os.path.exists(os.path.join(kansio, "merkki.svg")))
            self.assertTrue(os.path.exists(os.path.join(kansio, "tarkistussivu.html")))
            self.assertNotIn("API_AVAIN", tulos.stdout)


if __name__ == "__main__":
    unittest.main()
