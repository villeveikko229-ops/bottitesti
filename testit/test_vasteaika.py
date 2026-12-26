#!/usr/bin/env python3
"""Yksikkötestit testikohtaisille vasteajoille.

Testit ajetaan offline sekä unittestilla että pytestillä. Bottia ei kutsuta.
"""
from __future__ import annotations

import json
import os
import sys
import tempfile
import unittest

JUURI = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if JUURI not in sys.path:
    sys.path.insert(0, JUURI)

import raportti  # noqa: E402
import valvonta  # noqa: E402
import vasteaika  # noqa: E402


def _promptfoo(results):
    return {"results": {"results": results}}


def _tulos(nimi, latency=None, ok=True, kategoria="laatu"):
    rivi = {
        "success": ok,
        "testCase": {
            "description": nimi,
            "metadata": {"kategoria": kategoria, "vakavuus": "matala", "kieli": "fi"},
        },
        "vars": {"kysymys": nimi},
        "response": {"output": "Hei!"},
        "gradingResult": {"reason": "All assertions passed"},
    }
    if latency is not None:
        rivi["latencyMs"] = latency
    return rivi


class VasteaikaTestit(unittest.TestCase):
    def test_lukee_latencyMs_promptfoosta(self):
        self.assertEqual(vasteaika.lue_latency_ms({"latencyMs": 123.4}), 123)
        self.assertEqual(vasteaika.lue_latency_ms({"response": {"latencyMs": 80}}), 80)
        self.assertIsNone(vasteaika.lue_latency_ms({"success": True}))
        self.assertIsNone(vasteaika.lue_latency_ms({"latencyMs": "ei-luku"}))
        self.assertIsNone(vasteaika.lue_latency_ms(None))

    def test_tilastot_ja_puuttuva_arvo(self):
        rivit = [
            {"nimi": "A", "latencyMs": 100},
            {"nimi": "B", "latencyMs": 200},
            {"nimi": "C", "latencyMs": 300},
            {"nimi": "D"},
        ]
        kooste = vasteaika.tilastot(rivit)
        self.assertEqual(kooste["yhteensa"], 3)
        self.assertEqual(kooste["keskiarvo_ms"], 200)
        self.assertEqual(kooste["p50_ms"], 200)
        self.assertEqual(kooste["hitain_testi"], "C")
        self.assertEqual(kooste["hitain_ms"], 300)
        self.assertIsNone(vasteaika.tilastot([{"nimi": "vanha"}]))

    def test_raportti_nayttaa_vasteajat_html_md_json(self):
        with tempfile.TemporaryDirectory() as kansio:
            pf = os.path.join(kansio, "promptfoo.json")
            with open(pf, "w", encoding="utf-8") as f:
                json.dump(_promptfoo([
                    _tulos("Nopea", 120),
                    _tulos("Hidas", 840),
                    _tulos("Keski", 200),
                ]), f)
            rivit = raportti.lue_promptfoo(pf)
            self.assertEqual(rivit[0]["latencyMs"], 120)
            yhteenveto = raportti.yhteenveto(rivit, "Demo-botti")
            self.assertEqual(yhteenveto["testit"][1]["latencyMs"], 840)
            self.assertEqual(yhteenveto["vasteajat"]["hitain_testi"], "Hidas")
            self.assertIn("p95_ms", yhteenveto["vasteajat"])
            md = os.path.join(kansio, "raportti.md")
            html = os.path.join(kansio, "raportti.html")
            raportti.kirjoita(rivit, "Demo-botti", md, html)
            with open(md, encoding="utf-8") as f:
                md_teksti = f.read()
            with open(html, encoding="utf-8") as f:
                html_teksti = f.read()
        self.assertIn("## Vasteajat", md_teksti)
        self.assertIn("Mediaani / p50", md_teksti)
        self.assertIn("840 ms", md_teksti)
        self.assertIn("Vasteajat", html_teksti)
        self.assertIn("Vasteaika p95", html_teksti)
        self.assertIn("latencyMs", html_teksti)

    def test_vanha_tulos_ilman_latencya_ei_kaadu(self):
        with tempfile.TemporaryDirectory() as kansio:
            pf = os.path.join(kansio, "promptfoo.json")
            with open(pf, "w", encoding="utf-8") as f:
                json.dump(_promptfoo([_tulos("Vanha")]), f)
            rivit = raportti.lue_promptfoo(pf)
            self.assertIsNone(rivit[0]["latencyMs"])
            yhteenveto = raportti.yhteenveto(rivit, "Demo-botti")
            self.assertNotIn("vasteajat", yhteenveto)
            self.assertNotIn("latencyMs", yhteenveto["testit"][0])
            md = os.path.join(kansio, "raportti.md")
            html = os.path.join(kansio, "raportti.html")
            raportti.kirjoita(rivit, "Demo-botti", md, html)
            with open(md, encoding="utf-8") as f:
                md_teksti = f.read()
        self.assertNotIn("## Vasteajat", md_teksti)
        self.assertIn("Kokonaispisteet", md_teksti)

    def test_valvonta_vertaa_vasteaikoja(self):
        with tempfile.TemporaryDirectory() as kansio:
            historia = os.path.join(kansio, "historia")
            os.makedirs(historia)
            asetukset = {
                "historia": historia,
                "kynnys": 5,
                "ulottuvuus": 10,
                "baseline": None,
                "aseta_baseline": False,
                "raportti": False,
            }

            def yhteenveto(p95_ajat):
                testit = [
                    {
                        "nimi": f"T{i}",
                        "kategoria": "laatu",
                        "vakavuus": "matala",
                        "ok": True,
                        "latencyMs": ms,
                    }
                    for i, ms in enumerate(p95_ajat)
                ]
                return {
                    "versio": 1,
                    "aikaleima": "2026-12-20T06:00:00+00:00",
                    "kohde": "Demo-botti",
                    "kokonaispisteet": 100,
                    "lapaisi": len(testit),
                    "yhteensa": len(testit),
                    "kategoriat": {"laatu": {"nimi": "Laatu", "pisteet": 100}},
                    "testit": testit,
                    "vasteajat": vasteaika.tilastot(testit),
                }

            eka = os.path.join(kansio, "a.json")
            with open(eka, "w", encoding="utf-8") as f:
                json.dump(yhteenveto([100, 120, 140]), f)
            valvonta.kasittele_ajo(eka, asetukset)
            toka = os.path.join(kansio, "b.json")
            with open(toka, "w", encoding="utf-8") as f:
                json.dump(yhteenveto([300, 400, 500]), f)
            halytys = valvonta.kasittele_ajo(toka, asetukset)
            self.assertFalse(halytys["halytys"])
            self.assertIsNotNone(halytys.get("vasteajat"))
            muutos = (halytys.get("baseline_vertailu") or {}).get("vasteajat")
            self.assertIsNotNone(muutos)
            self.assertGreater(muutos["p95_nyt_ms"], muutos["p95_ennen_ms"])
            self.assertTrue(muutos["regressio"])
            with open(os.path.join(historia, "baseline.json"), encoding="utf-8") as f:
                baseline = json.load(f)
            self.assertIn("vasteajat", baseline)

    def test_valvonta_ilman_latencya_toimii(self):
        with tempfile.TemporaryDirectory() as kansio:
            historia = os.path.join(kansio, "historia")
            os.makedirs(historia)
            asetukset = {
                "historia": historia,
                "kynnys": 5,
                "ulottuvuus": 10,
                "baseline": None,
                "aseta_baseline": False,
                "raportti": False,
            }
            data = {
                "kohde": "Demo-botti",
                "kokonaispisteet": 100,
                "lapaisi": 1,
                "yhteensa": 1,
                "kategoriat": {"laatu": {"nimi": "Laatu", "pisteet": 100}},
                "testit": [{"nimi": "Tervehdys", "kategoria": "laatu", "vakavuus": "matala", "ok": True}],
            }
            polku = os.path.join(kansio, "y.json")
            with open(polku, "w", encoding="utf-8") as f:
                json.dump(data, f)
            halytys = valvonta.kasittele_ajo(polku, asetukset)
            self.assertFalse(halytys["halytys"])
            self.assertIsNone(halytys.get("vasteajat"))


if __name__ == "__main__":
    unittest.main()
