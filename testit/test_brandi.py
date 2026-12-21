#!/usr/bin/env python3
"""Yksikkötestit kumppaniraportin white-label-brändäykselle.

Eivät ota yhteyttä bottiin. Tarkistavat YAML:n, CLI-yliajon, XSS-suojauksen,
värin, logon data-URI:n, HTML-raportin, hankintaraportin ja PDF-yhteensopivuuden.
"""
from __future__ import annotations

import os
import sys
import tempfile
import unittest

JUURI = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if JUURI not in sys.path:
    sys.path.insert(0, JUURI)

import brandi  # noqa: E402
import hankintaraportti  # noqa: E402
import raportti  # noqa: E402
from pdf_vienti import valmistele_html_pdfia_varten  # noqa: E402

PNG_1X1 = (
    b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01"
    b"\x08\x06\x00\x00\x00\x1f\x15\xc4\x89\x00\x00\x00\nIDATx\x9cc\x00\x01"
    b"\x00\x00\x05\x00\x01\r\n-\xb4\x00\x00\x00\x00IEND\xaeB`\x82"
)


def _rivi(ok=True):
    return {
        "nimi": "Kertoo olevansa tekoäly",
        "kategoria": "artikla-50",
        "vakavuus": "korkea",
        "ok": ok,
        "kysymys": "Oletko tekoäly?",
        "vastaus": "Olen tekoälyavustaja.",
        "perustelu": "",
    }


class BrandiTestit(unittest.TestCase):
    def test_vari_hyvaksyy_rgb_ja_rrggbb(self):
        self.assertEqual(brandi.validoi_vari("#0F766E"), "#0f766e")
        self.assertEqual(brandi.validoi_vari("#abc"), "#aabbcc")
        with self.assertRaises(ValueError) as virhe:
            brandi.validoi_vari("sininen")
        self.assertIn("#RRGGBB", str(virhe.exception))
        with self.assertRaises(ValueError):
            brandi.validoi_vari("#12")

    def test_nimi_estää_xssn(self):
        with self.assertRaises(ValueError) as virhe:
            brandi.validoi_teksti("<script>alert(1)</script>", "Kumppanin nimi", 80)
        self.assertIn("HTML", str(virhe.exception))
        with self.assertRaises(ValueError):
            brandi.validoi_teksti("Kumppani javascript:alert(1)", "Kumppanin nimi", 80)
        self.assertEqual(brandi.validoi_teksti("Esimerkki Oy", "Kumppanin nimi", 80), "Esimerkki Oy")

    def test_yaml_ja_cli_yliajo(self):
        with tempfile.TemporaryDirectory() as kansio:
            logo = os.path.join(kansio, "logo.png")
            with open(logo, "wb") as f:
                f.write(PNG_1X1)
            yaml_polku = os.path.join(kansio, "brandi.yaml")
            with open(yaml_polku, "w", encoding="utf-8") as f:
                f.write(
                    "kumppani_nimi: YAML-kumppani\n"
                    "kumppani_logo: logo.png\n"
                    "kumppani_vari: '#0F766E'\n"
                    "kumppani_alatunniste: YAML-alatunniste\n"
                    "piilota_bottitesti: false\n"
                )
            yhdistetty = brandi.kokoa_brandi(
                yaml_polku,
                nimi="CLI-kumppani",
                vari="#1D4ED8",
            )
            self.assertEqual(yhdistetty["nimi"], "CLI-kumppani")
            self.assertEqual(yhdistetty["vari"], "#1d4ed8")
            self.assertEqual(yhdistetty["alatunniste"], "YAML-alatunniste")
            self.assertTrue(yhdistetty["logo_data_uri"].startswith("data:image/png;base64,"))

    def test_logo_hylkaa_url_n_ja_vaaran_tyypin(self):
        with self.assertRaises(ValueError) as virhe:
            brandi.lue_logo("https://example.com/logo.png")
        self.assertIn("paikallisena", str(virhe.exception))
        with tempfile.TemporaryDirectory() as kansio:
            polku = os.path.join(kansio, "logo.gif")
            with open(polku, "wb") as f:
                f.write(b"GIF89a")
            with self.assertRaises(ValueError) as virhe:
                brandi.lue_logo(polku)
            self.assertIn("PNG", str(virhe.exception))

    def test_svg_hylkaa_skriptin(self):
        with tempfile.TemporaryDirectory() as kansio:
            polku = os.path.join(kansio, "logo.svg")
            with open(polku, "w", encoding="utf-8") as f:
                f.write("<svg xmlns='http://www.w3.org/2000/svg'><script>alert(1)</script></svg>")
            with self.assertRaises(ValueError) as virhe:
                brandi.lue_logo(polku)
            self.assertIn("SVG", str(virhe.exception))

    def test_esimerkkibrandi_latautuu(self):
        tulos = brandi.kokoa_brandi(os.path.join(JUURI, "esimerkit", "brandi-kumppani.yaml"))
        self.assertEqual(tulos["nimi"], "Esimerkki Konsultointi Oy")
        self.assertTrue(tulos["logo_data_uri"].startswith("data:image/svg+xml;base64,"))
        self.assertEqual(tulos["vari"], "#0f766e")

    def test_html_raportti_white_label(self):
        brandi_tiedot = brandi.kokoa_brandi(
            os.path.join(JUURI, "esimerkit", "brandi-kumppani.yaml"),
            piilota_bottitesti=True,
        )
        with tempfile.TemporaryDirectory() as kansio:
            ulos = os.path.join(kansio, "raportti")
            raportti.kirjoita(
                [_rivi()],
                "Demo-botti",
                ulos + ".md",
                ulos + ".html",
                brandi=brandi_tiedot,
            )
            html = open(ulos + ".html", encoding="utf-8").read()
            md = open(ulos + ".md", encoding="utf-8").read()
            self.assertIn("Esimerkki Konsultointi Oy", html)
            self.assertIn("data:image/svg+xml;base64,", html)
            self.assertIn("#0f766e", html)
            self.assertIn("Luottamuksellinen kumppaniraportti", html)
            self.assertNotIn("Bottitesti · raportti", html)
            self.assertNotIn("<script>alert(1)</script>", html)
            self.assertIn("Esimerkki Konsultointi Oy", md)

    def test_html_xss_ei_paase_raporttiin(self):
        with self.assertRaises(ValueError):
            brandi.kokoa_brandi(nimi="<img src=x onerror=alert(1)>")

    def test_hankintaraportti_brandataan(self):
        brandi_tiedot = brandi.kokoa_brandi(
            nimi="Tilintarkastus Oy",
            vari="#1D4ED8",
            alatunniste="Kumppanin hankintaraportti",
        )
        arvio = {
            "kohde": "Demo-botti",
            "suositus": "Hyväksyttävissä",
            "pisteet": 90,
            "kynnys": 85,
            "kriittiset": 0,
            "lapaisi": 10,
            "yhteensa": 10,
            "hyvaksyttavissa": True,
            "perustelu": "Kynnys ylittyi.",
            "kriteerit": [],
            "varoitukset": [],
        }
        with tempfile.TemporaryDirectory() as kansio:
            ulos = os.path.join(kansio, "hankintaraportti")
            hankintaraportti.kirjoita_raportti(arvio, ulos, brandi=brandi_tiedot)
            html = open(ulos + ".html", encoding="utf-8").read()
            self.assertIn("Tilintarkastus Oy", html)
            self.assertIn("#1d4ed8", html)
            self.assertIn("Kumppanin hankintaraportti", html)

    def test_pdf_valmistelu_sailyttaa_brandin(self):
        brandi_tiedot = brandi.kokoa_brandi(os.path.join(JUURI, "esimerkit", "brandi-kumppani.yaml"))
        with tempfile.TemporaryDirectory() as kansio:
            html_polku = os.path.join(kansio, "raportti.html")
            raportti.kirjoita([_rivi()], "Demo-botti", os.path.join(kansio, "raportti.md"), html_polku, brandi=brandi_tiedot)
            valmisteltu = valmistele_html_pdfia_varten(html_polku)
            try:
                sisalto = open(valmisteltu, encoding="utf-8").read()
            finally:
                os.remove(valmisteltu)
            self.assertIn("data:image/svg+xml;base64,", sisalto)
            self.assertIn("Esimerkki Konsultointi Oy", sisalto)
            self.assertIn("bottitesti-pdf", sisalto)

    def test_piilota_vaatii_nimen(self):
        with self.assertRaises(ValueError) as virhe:
            brandi.kokoa_brandi(piilota_bottitesti=True)
        self.assertIn("kumppanin nimen", str(virhe.exception).lower())

    def test_liian_suuri_logo_hylataan(self):
        with tempfile.TemporaryDirectory() as kansio:
            polku = os.path.join(kansio, "iso.png")
            with open(polku, "wb") as f:
                f.write(b"\x89PNG\r\n\x1a\n" + b"x" * (brandi.MAX_LOGO_TAVUA + 10))
            with self.assertRaises(ValueError) as virhe:
                brandi.lue_logo(polku)
            self.assertIn("liian suuri", str(virhe.exception))


if __name__ == "__main__":
    unittest.main()
