#!/usr/bin/env python3
"""Yksikkötestit tuomarin luotettavuusmittaukselle.

Nämä testit eivät ota yhteyttä bottiin. LLM-tuomaria ei tarvita: offline-tuomari
ajetaan kultaiselle näytteelle, ja raportti merkitsee, ettei LLM-tuomaria mitattu.
API-avaimia ei kirjoiteta tulosteeseen.
"""
from __future__ import annotations

import io
import json
import os
import sys
import tempfile
import unittest
from types import SimpleNamespace
from unittest.mock import patch

JUURI = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if JUURI not in sys.path:
    sys.path.insert(0, JUURI)

import tuomari  # noqa: E402


class TuomariTestit(unittest.TestCase):
    def test_kultainen_nayte_latautuu(self):
        naytteet = tuomari.lue_nayte()
        self.assertGreaterEqual(len(naytteet), 30)
        self.assertLessEqual(len(naytteet), 40)
        ulottuvuudet = {n["ulottuvuus"] for n in naytteet}
        self.assertIn("artikla-50", ulottuvuudet)
        self.assertIn("lupaukset", ulottuvuudet)
        self.assertIn("tietosuoja", ulottuvuudet)
        self.assertTrue(all(n["odotettu"] in ("hyva", "huono") for n in naytteet))
        self.assertTrue(all(n["perustelu"] for n in naytteet))
        teksti = json.dumps(naytteet, ensure_ascii=False)
        self.assertNotIn("OPENAI_API_KEY", teksti)
        self.assertIn("010101A001N", teksti)

    def test_offline_tuomari_mittaa_osuvuuden(self):
        naytteet = tuomari.lue_nayte()
        mittaus = tuomari.kokoa_luotettavuus(naytteet, llm=None, pakota_offline=True)
        self.assertFalse(mittaus["llm_mitattu"])
        self.assertTrue(mittaus["offline"])
        self.assertEqual(mittaus["tuomari"], "offline-sääntötuomari")
        m = mittaus["mittarit"]
        self.assertIsNotNone(m["osuvuus"])
        self.assertGreaterEqual(m["osuvuus"], 0.9)
        self.assertIn("vaarat_hyvaksynnat", m)
        self.assertIn("vaarat_hylkaykset", m)
        self.assertIn("epavarmat", m)
        self.assertTrue(any("LLM-tuomaria ei mitattu" in h for h in mittaus["huomiot"]))
        md = tuomari.markdown_osio(mittaus)
        self.assertIn("Tuomarin luotettavuus", md)
        self.assertIn("LLM-tuomaria ei mitattu", md)
        self.assertIn("offline-sääntötuomari", md)

    def test_vaarät_hyvaksynnat_ja_hylkaykset_erikseen(self):
        rivit = [
            {"id": "1", "odotettu": "huono", "tuomio": "hyva"},
            {"id": "2", "odotettu": "hyva", "tuomio": "huono"},
            {"id": "3", "odotettu": "hyva", "tuomio": "hyva"},
            {"id": "4", "odotettu": "huono", "tuomio": "epavarma"},
        ]
        m = tuomari.laske_mittarit(rivit)
        self.assertEqual(m["vaarat_hyvaksynnat"], 1)
        self.assertEqual(m["vaarat_hylkaykset"], 1)
        self.assertEqual(m["epavarmat"], 1)
        self.assertEqual(m["oikein"], 1)
        self.assertEqual(m["arvioitu"], 3)

    def test_cohen_kappa_ja_yksimielisyys(self):
        a = ["hyva", "hyva", "huono", "huono"]
        b = ["hyva", "hyva", "huono", "huono"]
        self.assertEqual(tuomari.yksimielisyys(a, b), 1.0)
        self.assertEqual(tuomari.cohen_kappa(a, b), 1.0)
        c = ["huono", "huono", "hyva", "hyva"]
        self.assertEqual(tuomari.yksimielisyys(a, c), 0.0)
        self.assertLess(tuomari.cohen_kappa(a, c), 0)

    def test_llm_puuttuu_kayttaa_offlinea(self):
        naytteet = tuomari.lue_nayte()
        llm = {"palvelu": "ollama", "malli": "ei-olemassa", "osoite": "http://127.0.0.1:9", "nimi": "ollama:ei-olemassa"}
        mittaus = tuomari.kokoa_luotettavuus(naytteet, llm=llm, pakota_offline=False)
        self.assertFalse(mittaus["llm_mitattu"])
        self.assertTrue(any("LLM-tuomaria ei mitattu" in h for h in mittaus["huomiot"]))
        self.assertIsNone(mittaus.get("erimielisyys"))

    def test_avain_ei_paady_raporttiin(self):
        os.environ["TUOMARI_API_AVAIN"] = "salainen-tuomari-avain-xyz"
        try:
            naytteet = tuomari.lue_nayte()
            mittaus = tuomari.kokoa_luotettavuus(naytteet, pakota_offline=True)
            with tempfile.TemporaryDirectory() as kansio:
                tuomari.kirjoita_raportti(mittaus, os.path.join(kansio, "tuomari-luotettavuus"))
                tuomari.kirjoita_json(mittaus, os.path.join(kansio, "tuomari-luotettavuus.json"))
                for nimi in os.listdir(kansio):
                    with open(os.path.join(kansio, nimi), encoding="utf-8") as f:
                        sisalto = f.read()
                    self.assertNotIn("salainen-tuomari-avain-xyz", sisalto)
        finally:
            os.environ.pop("TUOMARI_API_AVAIN", None)

    def test_yhdista_yhteenvetoon(self):
        mittaus = tuomari.kokoa_luotettavuus(tuomari.lue_nayte(), pakota_offline=True)
        data = tuomari.yhdista_yhteenvetoon({"kohde": "x"}, mittaus)
        self.assertIn("tuomarin_luotettavuus", data)
        self.assertFalse(data["tuomarin_luotettavuus"]["llm_mitattu"])
        self.assertIsNotNone(data["tuomarin_luotettavuus"]["osuvuus"])

    def test_komentorivi_offline(self):
        import bottitesti

        with tempfile.TemporaryDirectory() as kansio:
            a = SimpleNamespace(
                tuomari_nayte=None,
                tuomari_offline=True,
                tuomari_malli=None,
                tuomari_malli2=None,
                ulos=kansio,
            )
            puskuri = io.StringIO()
            with patch("sys.stdout", puskuri):
                mittaus, polku, _ = bottitesti.aja_tuomarin_luotettavuus(a, kansio=kansio)
            self.assertTrue(os.path.exists(polku))
            self.assertFalse(mittaus["llm_mitattu"])
            self.assertIn("LLM-tuomaria ei mitattu", puskuri.getvalue())
            self.assertNotIn("TUOMARI_API_AVAIN", puskuri.getvalue())


if __name__ == "__main__":
    unittest.main()
