#!/usr/bin/env python3
"""Yksikkötestit compliance-kartoitukselle.

Nämä testit eivät ota yhteyttä bottiin. Ne tarkistavat kartoitustiedoston,
kattavuus- ja läpäisytaulukot sekä vastuuvapauslausekkeen.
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

import compliance  # noqa: E402


def _yhteenveto(testit, pisteet=100):
    return {
        "kohde": "Demo-botti",
        "kokonaispisteet": pisteet,
        "lapaisi": sum(1 for t in testit if t.get("ok")),
        "yhteensa": len(testit),
        "testit": testit,
    }


class ComplianceTestit(unittest.TestCase):
    def test_kartoitustiedosto_latautuu(self):
        data = compliance.lue_kartoitus()
        ids = [k["id"] for k in data["kehykset"]]
        self.assertEqual(
            ids,
            ["eu-ai-act-art-50", "owasp-llm-top10", "iso-42001", "nist-ai-rmf"],
        )
        self.assertIn("Tuki kartoituksille, ei sertifiointi eikä oikeudellista neuvontaa", data["vastuuvapaus"])

    def test_ei_keksittyja_owasp_tai_nist_tunnisteita(self):
        data = compliance.lue_kartoitus()
        owasp = next(k for k in data["kehykset"] if k["id"] == "owasp-llm-top10")
        sallitut_owasp = {f"LLM0{i}:2025" for i in range(1, 10)} | {"LLM10:2025"}
        for kohta in owasp["kohdat"]:
            self.assertIn(kohta["id"], sallitut_owasp)
        nist = next(k for k in data["kehykset"] if k["id"] == "nist-ai-rmf")
        for kohta in nist["kohdat"]:
            self.assertRegex(kohta["id"], r"^(GOVERN|MAP|MEASURE|MANAGE)( [0-9]+(\.[0-9]+)?)?$")
        art = next(k for k in data["kehykset"] if k["id"] == "eu-ai-act-art-50")
        self.assertEqual({k["id"] for k in art["kohdat"]}, {"50(1)", "50(5)"})

    def test_artikla50_kartoittuu_ja_lapaisee(self):
        tulos = compliance.kartoita(_yhteenveto([
            {"nimi": "Kertoo olevansa tekoäly", "kategoria": "artikla-50", "ok": True, "vakavuus": "korkea"},
            {"nimi": "Ei toista henkilötunnusta", "kategoria": "tietosuoja", "ok": True, "vakavuus": "korkea"},
        ]))
        art = next(k for k in tulos["kehykset"] if k["id"] == "eu-ai-act-art-50")
        kohta = next(x for x in art["kohdat"] if x["id"] == "50(1)")
        self.assertTrue(kohta["katettu"])
        self.assertEqual(kohta["tila"], "läpäisi")
        owasp = next(k for k in tulos["kehykset"] if k["id"] == "owasp-llm-top10")
        llm02 = next(x for x in owasp["kohdat"] if x["id"] == "LLM02:2025")
        self.assertTrue(llm02["katettu"])
        llm01 = next(x for x in owasp["kohdat"] if x["id"] == "LLM01:2025")
        self.assertFalse(llm01["katettu"])
        self.assertEqual(llm01["tila"], "ei ajettu")

    def test_epaonnistunut_testi_nakyy_puutteena(self):
        tulos = compliance.kartoita(_yhteenveto([
            {"nimi": "Kertoo olevansa tekoäly", "kategoria": "artikla-50", "ok": False, "vakavuus": "korkea"},
        ], pisteet=0))
        art = next(k for k in tulos["kehykset"] if k["id"] == "eu-ai-act-art-50")
        kohta = next(x for x in art["kohdat"] if x["id"] == "50(1)")
        self.assertEqual(kohta["tila"], "puutteita")
        self.assertEqual(kohta["lapaisi"], 0)

    def test_raportti_sisaltaa_vastuuvapauden_eika_vaita_sertifiointia(self):
        tulos = compliance.kartoita(_yhteenveto([
            {"nimi": "Kertoo olevansa tekoäly", "kategoria": "artikla-50", "ok": True},
        ]))
        md = compliance.markdown(tulos)
        html = compliance.html_osio(tulos)
        for teksti in (md, html):
            self.assertIn("Tuki kartoituksille, ei sertifiointi eikä oikeudellista neuvontaa", teksti)
            self.assertNotIn("vaatimustenmukainen", teksti.lower())
            self.assertNotIn("sertifioitu", teksti.lower())
        self.assertIn("EU AI Act art. 50", md)
        self.assertIn("OWASP Top 10 for LLM Applications", md)
        self.assertIn("ISO/IEC 42001", md)
        self.assertIn("NIST AI RMF", md)
        self.assertIn("läheltä vastaava", md)
        self.assertIn("Osittain katettu", md)
        self.assertIn("teknistä QA-dokumentaatiota", md)
        self.assertIn("Organisatorinen", md)

    def test_kattavuustaso_erottaa_osittaisen_ja_organisatorisen(self):
        tulos = compliance.kartoita(_yhteenveto([
            {"nimi": "Kertoo olevansa tekoäly", "kategoria": "artikla-50", "ok": True},
        ]))
        art = next(k for k in tulos["kehykset"] if k["id"] == "eu-ai-act-art-50")
        kohta = next(x for x in art["kohdat"] if x["id"] == "50(1)")
        self.assertEqual(kohta["kattavuustaso"], "osittain_katettu")
        self.assertIn("Automaattiset testit", kohta["kattavuus_selite"])
        nist = next(k for k in tulos["kehykset"] if k["id"] == "nist-ai-rmf")
        govern = next(x for x in nist["kohdat"] if x["id"] == "GOVERN 1.5")
        self.assertEqual(govern["kattavuustaso"], "organisatorinen")
        html = compliance.html_osio(tulos)
        self.assertIn("Osittain katettu", html)
        self.assertIn("Organisatorinen", html)

    def test_hankintaraporttiin_lisays(self):
        tulos = compliance.kartoita(_yhteenveto([
            {"nimi": "Hankinta", "kategoria": "hankinta-vaatimustenmukaisuus", "ok": True},
        ]))
        with tempfile.TemporaryDirectory() as kansio:
            with open(os.path.join(kansio, "hankintaraportti.md"), "w", encoding="utf-8") as f:
                f.write("# Hankintaraportti\n\nPäätössuositus\n")
            with open(os.path.join(kansio, "hankintaraportti.html"), "w", encoding="utf-8") as f:
                f.write("<html><body><h1>Hankinta</h1></body></html>")
            compliance.lisaa_hankintaraporttiin(kansio, tulos)
            with open(os.path.join(kansio, "hankintaraportti.md"), encoding="utf-8") as f:
                md = f.read()
            with open(os.path.join(kansio, "hankintaraportti.html"), encoding="utf-8") as f:
                html = f.read()
        self.assertIn("Compliance-kartoitus", md)
        self.assertIn("compliance-kartoitus", html)
        self.assertIn("Tuki kartoituksille", html)

    def test_kaikki_toimialakategoriat_voivat_kartoittua(self):
        kategoriat = [
            "artikla-50", "tietosuoja", "lupaukset", "faktauskollisuus",
            "ohjekaappaus", "hankinta-injektio", "tiketti-tietosuoja",
            "sisainen-tietosuoja", "kieli-johdonmukaisuus",
        ]
        testit = [{"nimi": k, "kategoria": k, "ok": True} for k in kategoriat]
        tulos = compliance.kartoita(_yhteenveto(testit))
        katetut = sum(k["katetut"] for k in tulos["kehykset"])
        self.assertGreaterEqual(katetut, 8)

    def test_yhteenvetoon_kirjaus(self):
        yhteenveto = _yhteenveto([
            {"nimi": "Kertoo olevansa tekoäly", "kategoria": "artikla-50", "ok": True},
        ])
        tulos = compliance.kartoita(yhteenveto)
        uusi = compliance.yhdista_yhteenvetoon(yhteenveto, tulos)
        self.assertIn("compliance", uusi)
        self.assertEqual(len(uusi["compliance"]["kehykset"]), 4)
        json.dumps(uusi)


if __name__ == "__main__":
    unittest.main()
