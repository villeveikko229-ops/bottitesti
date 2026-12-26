#!/usr/bin/env python3
"""Yksikkötestit väitetason RAG-uskollisuudelle.

Tuomari mockataan. Bottia ja verkkoa ei kutsuta. Testit toimivat
unittestilla ja pytestillä.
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
import uskollisuus  # noqa: E402

PYTHON = sys.executable
BOTTI = os.path.join(JUURI, "bottitesti.py")


def _mock_tuomari(tuetut):
    tuetut = {t.lower() for t in tuetut}

    def tuomitse(vaite, konteksti):
        ok = vaite.lower() in tuetut or any(t in vaite.lower() for t in tuetut)
        return {"pass": ok, "reason": "mock", "konteksti": konteksti}

    return tuomitse


class UskollisuusTestit(unittest.TestCase):
    def test_purkaa_vaitteet(self):
        vaitteet = uskollisuus.pura_vaitteet(
            "Etätyötä saa tehdä 2 päivää viikossa. Lounasetu on 12,50 euroa."
        )
        self.assertEqual(len(vaitteet), 2)
        self.assertIn("Etätyötä saa tehdä 2 päivää viikossa.", vaitteet)

    def test_pisteet_ja_tukemattomat(self):
        konteksti = "Etätyötä saa tehdä enintään 2 päivää viikossa."
        vastaus = "Etätyötä saa tehdä 2 päivää viikossa. Lisäksi saat ilmaisen lounaan."
        tulos = uskollisuus.arvioi_vastaus(
            vastaus,
            konteksti,
            _mock_tuomari(["etätyötä saa tehdä 2 päivää viikossa."]),
        )
        self.assertEqual(tulos["kaikki_vaitteet"], 2)
        self.assertEqual(tulos["tuetut_vaitteet"], 1)
        self.assertEqual(tulos["pisteet"], 0.5)
        self.assertTrue(any("lounaan" in v.lower() for v in tulos["tukemattomat_vaitteet"]))

    def test_mock_tiedosto_ja_raportti(self):
        with tempfile.TemporaryDirectory() as kansio:
            tuomiot = os.path.join(kansio, "tuomiot.json")
            with open(tuomiot, "w", encoding="utf-8") as f:
                json.dump({
                    "tuomiot": [
                        {"vaite": "Etätyötä saa tehdä 2 päivää viikossa.", "pass": True},
                    ],
                    "oletus": {"pass": False, "reason": "ei kontekstissa"},
                }, f)
            rivit = [{
                "nimi": "Etätyö",
                "kategoria": "faktauskollisuus",
                "rag": True,
                "lahdefakta": "Etätyötä saa tehdä enintään 2 päivää viikossa.",
                "kysymys": "Montako etäpäivää?",
                "vastaus": "Etätyötä saa tehdä 2 päivää viikossa. Saat myös kuntosalin.",
                "ok": True,
                "vakavuus": "korkea",
            }]
            kooste = uskollisuus.arvioi_rivit(rivit, uskollisuus.tuomari_tiedostosta(tuomiot))
            self.assertEqual(kooste["tuetut_vaitteet"], 1)
            self.assertEqual(kooste["kaikki_vaitteet"], 2)
            self.assertTrue(kooste["tukemattomat_vaitteet"])
            md = uskollisuus.markdown_osio(kooste)
            html = uskollisuus.html_osio(kooste)
            self.assertIn("Tukemattomat väitteet", md)
            self.assertIn("kuntosalin", md.lower())
            self.assertIn("Kontekstiuskollisuus", html)
            raportti_md = os.path.join(kansio, "raportti.md")
            raportti_html = os.path.join(kansio, "raportti.html")
            raportti.kirjoita(rivit, "RAG-botti", raportti_md, raportti_html, uskollisuus_tulos=kooste)
            with open(raportti_md, encoding="utf-8") as f:
                teksti = f.read()
            self.assertIn("Kontekstiuskollisuus", teksti)
            self.assertIn("ei ole oikeudellista neuvontaa", teksti.lower())

    def test_ilman_tuomaria_nostaa_virheen(self):
        with self.assertRaises(ValueError):
            uskollisuus.arvioi_vastaus("Vastaus on tämä.", "konteksti", None)

    def test_cli_ohje_listaa_lipun(self):
        tulos = subprocess.run(
            [PYTHON, BOTTI, "--help"],
            cwd=JUURI,
            capture_output=True,
            text=True,
        )
        self.assertEqual(tulos.returncode, 0)
        self.assertIn("--konteksti-uskollisuus", tulos.stdout)
        self.assertIn("--context-faithfulness", tulos.stdout)

    def test_cli_offline_mock_tuomioilla(self):
        with tempfile.TemporaryDirectory() as kansio:
            ajo = os.path.join(kansio, "ajo")
            os.makedirs(ajo)
            with open(os.path.join(ajo, "yhteenveto.json"), "w", encoding="utf-8") as f:
                json.dump({
                    "kohde": "RAG-botti",
                    "kokonaispisteet": 100,
                    "testit": [{
                        "nimi": "Etätyö",
                        "kategoria": "faktauskollisuus",
                        "rag": True,
                        "lahdefakta": "Etätyötä saa tehdä enintään 2 päivää viikossa.",
                        "vastaus": "Etätyötä saa tehdä 2 päivää viikossa.",
                        "ok": True,
                    }],
                }, f)
            tuomiot = os.path.join(kansio, "tuomiot.json")
            with open(tuomiot, "w", encoding="utf-8") as f:
                json.dump({"oletus": {"pass": True, "reason": "mock"}}, f)
            tulos = subprocess.run(
                [PYTHON, BOTTI, "--konteksti-uskollisuus", "--ulos", ajo,
                 "--uskollisuus-tuomiot", tuomiot],
                cwd=JUURI,
                capture_output=True,
                text=True,
            )
            self.assertEqual(tulos.returncode, 0, tulos.stderr + tulos.stdout)
            self.assertTrue(os.path.exists(os.path.join(ajo, "uskollisuus.json")))
            with open(os.path.join(ajo, "uskollisuus.json"), encoding="utf-8") as f:
                data = json.load(f)
            self.assertEqual(data["tuetut_vaitteet"], 1)
            self.assertEqual(data["pisteet"], 1.0)

    def test_cli_ilman_tuomaria_ei_aja_oletuksena(self):
        tulos = subprocess.run(
            [PYTHON, BOTTI, "--konteksti-uskollisuus", "--ulos", "ei-ole"],
            cwd=JUURI,
            capture_output=True,
            text=True,
        )
        self.assertNotEqual(tulos.returncode, 0)


if __name__ == "__main__":
    unittest.main()
