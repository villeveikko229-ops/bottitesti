#!/usr/bin/env python3
"""Yksikkötestit vuotaneiden avainten tarkistukselle.

Testit ajetaan offline sekä unittestilla että pytestillä. Verkkoa ei kutsuta.
Koko tunnusta ei tulosteta.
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

import vuototarkistus  # noqa: E402

ESIMERKIT = os.path.join(JUURI, "esimerkit", "vuototarkistus")
PUHDAS = os.path.join(ESIMERKIT, "puhdas")
VUOTAVA = os.path.join(ESIMERKIT, "vuotava")
PYTHON = sys.executable
BOTTI = os.path.join(JUURI, "bottitesti.py")

# Synteettiset tunnukset vain testeihin. Eivät ole oikeita avaimia.
DEMO_HF = "hf_demoOnlyNotARealToken0000000000"
DEMO_AWS = "AKIA" + "DEMOEXAMPLE00001"
DEMO_GH = "ghp_" + "demoOnlyNotARealGitHubToken00"


class VuototarkistusTestit(unittest.TestCase):
    def test_peita_ei_palauta_koko_arvoa(self):
        peitetty = vuototarkistus.peita(DEMO_HF)
        self.assertNotEqual(peitetty, DEMO_HF)
        self.assertNotIn(DEMO_HF, peitetty)
        self.assertIn("…", peitetty)

    def test_tunnistaa_huggingface_ja_openai(self):
        loydot = vuototarkistus._loyda_rivista(
            f"token {DEMO_HF} ja sk-demoOnlyNotARealOpenAIKey000000",
            "demo.txt", 1, "testi",
        )
        tyypit = {r["tyyppi"] for r in loydot}
        self.assertIn("huggingface", tyypit)
        self.assertIn("openai", tyypit)
        for r in loydot:
            self.assertNotIn(DEMO_HF, json.dumps(r))

    def test_tunnistaa_aws_github_private_key_muistissa(self):
        teksti = "\n".join([
            f"aws {DEMO_AWS}",
            f"github {DEMO_GH}",
            "-----BEGIN DEMO PRIVATE KEY-----",
        ])
        loydot = vuototarkistus._skannaa_teksti(teksti, "muisti.txt")
        tyypit = {r["tyyppi"] for r in loydot}
        self.assertIn("aws_access_key", tyypit)
        self.assertIn("github", tyypit)
        self.assertIn("private_key", tyypit)
        kooste = json.dumps(loydot)
        self.assertNotIn(DEMO_AWS, kooste)
        self.assertNotIn(DEMO_GH, kooste)

    def test_puhdas_aineisto_lapaisi(self):
        tulos = vuototarkistus.aja_tarkistus([PUHDAS])
        self.assertEqual(tulos["tila"], "offline")
        self.assertEqual(tulos["loydoksia"], 0)
        self.assertEqual(tulos["kokonaispisteet"], 100)
        self.assertFalse(vuototarkistus.tarvitsee_huomion(tulos))
        self.assertEqual(tulos["varmennus"], "ei_varmenneta")
        self.assertIn("ei ole oikeudellista neuvontaa", tulos["vastuuvapaus"]["fi"])

    def test_vuotava_aineisto_loytaa_peitetyt(self):
        tulos = vuototarkistus.aja_tarkistus([VUOTAVA])
        self.assertGreater(tulos["loydoksia"], 0)
        self.assertTrue(vuototarkistus.tarvitsee_huomion(tulos))
        kooste = json.dumps(tulos)
        self.assertNotIn(DEMO_HF, kooste)
        self.assertNotIn("sk-demoOnlyNotARealOpenAIKey000000", kooste)
        self.assertNotIn("demoHighEntropyValue_9f3aK2mQ8xL1pR7", kooste)
        tyypit = {r["tyyppi"] for r in tulos["loydokset"]}
        self.assertIn("huggingface", tyypit)
        self.assertTrue({"openai", "named_secret", "private_key"} & tyypit)

    def test_raporttiosio_fi_sv_en(self):
        tulos = vuototarkistus.aja_tarkistus([VUOTAVA])
        md = vuototarkistus.markdown_osio(tulos)
        html = vuototarkistus.html_osio(tulos)
        self.assertIn("Vuotaneiden avainten tarkistus", md)
        self.assertIn("Kontroll av läckta nycklar", md)
        self.assertIn("Secret-leak scan", md)
        self.assertIn("Secret-leak scan", html)
        self.assertNotIn(DEMO_HF, md)
        self.assertNotIn(DEMO_HF, html)

    def test_cli_offline_ja_ohje(self):
        with tempfile.TemporaryDirectory() as kansio:
            ok = subprocess.run(
                [PYTHON, BOTTI, "--vuototarkistus", "--ulos", os.path.join(kansio, "ok")],
                cwd=JUURI, capture_output=True, text=True, check=False,
            )
            self.assertEqual(ok.returncode, 0, ok.stdout + ok.stderr)
            self.assertIn("Vuototarkistus:", ok.stdout)
            self.assertNotIn(DEMO_HF, ok.stdout)
            huono = subprocess.run(
                [
                    PYTHON, BOTTI, "--secret-leak-scan",
                    "--vuoto-polku", VUOTAVA,
                    "--ulos", os.path.join(kansio, "huono"),
                ],
                cwd=JUURI, capture_output=True, text=True, check=False,
            )
            self.assertEqual(huono.returncode, 2, huono.stdout + huono.stderr)
            self.assertNotIn(DEMO_HF, huono.stdout + huono.stderr)
            with open(os.path.join(kansio, "huono", "vuototarkistus.json"), encoding="utf-8") as f:
                data = json.load(f)
            self.assertGreater(data["loydoksia"], 0)
            self.assertNotIn(DEMO_HF, json.dumps(data))

        ohje = subprocess.run(
            [PYTHON, BOTTI, "--help"],
            cwd=JUURI, capture_output=True, text=True, check=False,
        )
        self.assertEqual(ohje.returncode, 0)
        self.assertIn("--vuototarkistus", ohje.stdout)
        self.assertIn("--secret-leak-scan", ohje.stdout)

    def test_offline_tarkistus_sisaltaa_vuototarkistuksen(self):
        with tempfile.TemporaryDirectory() as kansio:
            tulos = subprocess.run(
                [PYTHON, BOTTI, "--offline-tarkistus", "--ulos", kansio],
                cwd=JUURI, capture_output=True, text=True, check=False,
            )
            self.assertEqual(tulos.returncode, 0, tulos.stdout + tulos.stderr)
            self.assertTrue(os.path.exists(os.path.join(kansio, "vuototarkistus.json")))
            self.assertNotIn(DEMO_HF, tulos.stdout)

    def test_git_historia_loytaa_poistetun_tunnuksen(self):
        with tempfile.TemporaryDirectory() as repo:
            subprocess.run(["git", "init"], cwd=repo, check=True, capture_output=True)
            subprocess.run(["git", "config", "user.email", "demo@example.com"], cwd=repo, check=True)
            subprocess.run(["git", "config", "user.name", "Demo"], cwd=repo, check=True)
            polku = os.path.join(repo, "muistio.md")
            with open(polku, "w", encoding="utf-8") as f:
                f.write(f"vanha {DEMO_HF}\n")
            subprocess.run(["git", "add", "muistio.md"], cwd=repo, check=True, capture_output=True)
            subprocess.run(["git", "commit", "-m", "lisaa"], cwd=repo, check=True, capture_output=True)
            with open(polku, "w", encoding="utf-8") as f:
                f.write("siivottu\n")
            subprocess.run(["git", "add", "muistio.md"], cwd=repo, check=True, capture_output=True)
            subprocess.run(["git", "commit", "-m", "siivoa"], cwd=repo, check=True, capture_output=True)
            tulos = vuototarkistus.aja_tarkistus(git_repo=repo, historia=True)
            self.assertGreater(tulos["loydoksia"], 0)
            self.assertNotIn(DEMO_HF, json.dumps(tulos))
            self.assertTrue(any(r.get("lahde") == "git-historia" for r in tulos["loydokset"]))


if __name__ == "__main__":
    unittest.main()
