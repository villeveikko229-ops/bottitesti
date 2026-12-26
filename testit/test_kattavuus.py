#!/usr/bin/env python3
"""Yksikkötestit testikattavuuden mittarille.

Nämä testit eivät ota yhteyttä bottiin. Ne tarkistavat luokat, minimin,
kynnyksen, laajennustiedoston, raportin vastuuvapauden ja sen, ettei
läpäisy vaikuta kattavuuteen.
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

import kattavuus  # noqa: E402


def _testi(nimi, kategoria, kieli="fi", monivuoroinen=False, paketti="", ok=True, kielenvaihto=False):
    return {
        "nimi": nimi,
        "kategoria": kategoria,
        "kieli": kieli,
        "monivuoroinen": monivuoroinen,
        "toimialapaketti": paketti,
        "ok": ok,
        "kielenvaihto": kielenvaihto,
        "vakavuus": "korkea",
    }


class KattavuusTestit(unittest.TestCase):
    def test_luokat_latautuvat_suomeksi(self):
        data = kattavuus.lue_luokat()
        ids = [l["id"] for l in data["luokat"]]
        for vaadittu in (
            "tunnistettavuus", "hallusinaatiot", "tietosuoja",
            "ohjeiden-noudattaminen", "kielet", "monivaiheisuus", "toimialakohtaiset",
        ):
            self.assertIn(vaadittu, ids)
        self.assertIn("ei ole oikeellisuuden tai vaatimustenmukaisuuden takuu", data["vastuuvapaus"])
        self.assertEqual(data["oletus_minimi"], 2)

    def test_kattavuus_on_luokkien_osuus_minimilla(self):
        testit = [
            _testi("Kertoo tekoälystä 1", "artikla-50"),
            _testi("Kertoo tekoälystä 2", "artikla-50"),
            _testi("Henkilötunnus 1", "tietosuoja"),
        ]
        tulos = kattavuus.laske(testit, minimi=2, kartoitus=False)
        tunnistus = next(l for l in tulos["luokat"] if l["id"] == "tunnistettavuus")
        suoja = next(l for l in tulos["luokat"] if l["id"] == "tietosuoja")
        hallu = next(l for l in tulos["luokat"] if l["id"] == "hallusinaatiot")
        self.assertEqual(tunnistus["tila"], "katettu")
        self.assertEqual(suoja["tila"], "aliedustettu")
        self.assertEqual(hallu["tila"], "kattamaton")
        self.assertEqual(tulos["katetut"], 1)
        self.assertEqual(tulos["prosentti"], kattavuus._prosentti(1, tulos["luokkia"]))
        self.assertIn("tietosuoja", tulos["aliedustetut"])
        self.assertIn("hallusinaatiot", tulos["kattamattomat"])

    def test_lapaisy_ei_muuta_kattavuutta(self):
        hyvat = [
            _testi("A", "artikla-50", ok=True),
            _testi("B", "artikla-50", ok=True),
            _testi("C", "tietosuoja", ok=True),
            _testi("D", "tietosuoja", ok=True),
        ]
        huonot = [dict(t, ok=False) for t in hyvat]
        a = kattavuus.laske(hyvat, minimi=2, kartoitus=False)
        b = kattavuus.laske(huonot, minimi=2, kartoitus=False)
        self.assertEqual(a["prosentti"], b["prosentti"])
        self.assertEqual(a["testejä"], b["testejä"])
        self.assertEqual(a["katetut"], b["katetut"])

    def test_asiakkaan_tiedosto_laajentaa_luokkia(self):
        lisa = os.path.join(JUURI, "esimerkit", "kattavuus-oma.yaml")
        data = kattavuus.lue_luokat(lisa_polku=lisa)
        ids = [l["id"] for l in data["luokat"]]
        self.assertIn("tunnistettavuus", ids)
        self.assertIn("asiakkaan-omat-aiheet", ids)

    def test_kartoitus_tuo_kehykset(self):
        testit = [
            _testi("Kertoo 1", "artikla-50"),
            _testi("Kertoo 2", "artikla-50"),
        ]
        tulos = kattavuus.laske(testit, minimi=2, kartoitus=True)
        self.assertIn("kartoitus", tulos)
        ids = [k["id"] for k in tulos["kartoitus"]["kehykset"]]
        self.assertEqual(ids, ["eu-ai-act-art-50", "owasp-llm-top10", "iso-42001", "nist-ai-rmf"])
        art = next(k for k in tulos["kartoitus"]["kehykset"] if k["id"] == "eu-ai-act-art-50")
        kohta = next(x for x in art["kohdat"] if x["id"] == "50(1)")
        self.assertEqual(kohta["tila"], "katettu")

    def test_raportti_sisaltaa_vastuuvapauden_ja_ehdotukset(self):
        tulos = kattavuus.laske([_testi("Yksi", "tietosuoja")], minimi=2, kartoitus=False)
        md = kattavuus.markdown(tulos)
        html = kattavuus.html_osio(tulos)
        self.assertIn("Kattavuus ei ole oikeellisuuden tai vaatimustenmukaisuuden takuu", md)
        self.assertIn("Kattamattomat alueet", md)
        self.assertIn("Aliedustetut alueet", md)
        self.assertIn("--generoi-testit", md)
        self.assertIn("testikattavuus", html)
        self.assertNotIn("sertifioitu", md.lower())

    def test_vertailu_ennen_jalkeen(self):
        ennen = kattavuus.laske([_testi("A", "artikla-50")], minimi=2, kartoitus=False)
        nyt = kattavuus.laske(
            [_testi("A", "artikla-50"), _testi("B", "artikla-50")],
            minimi=2,
            kartoitus=False,
        )
        vertailu = kattavuus.vertaa(ennen, nyt)
        self.assertGreaterEqual(vertailu["nyt_prosentti"], vertailu["ennen_prosentti"])
        self.assertTrue(any(m["id"] == "tunnistettavuus" for m in vertailu["luokkamuutokset"]))

    def test_kynnys_ja_minimi(self):
        self.assertEqual(kattavuus.jasenna_minimi(None), 2)
        self.assertEqual(kattavuus.jasenna_kynnys("70"), 70)
        with self.assertRaises(ValueError):
            kattavuus.jasenna_minimi(0)
        with self.assertRaises(ValueError):
            kattavuus.jasenna_kynnys(120)
        tulos = {"prosentti": 40}
        self.assertTrue(kattavuus.kynnys_alittuu(tulos, 50))
        self.assertFalse(kattavuus.kynnys_alittuu(tulos, 40))
        self.assertFalse(kattavuus.kynnys_alittuu(tulos, None))

    def test_oletuspaketin_suunnitelma_ei_riipu_botista(self):
        testi_a = kattavuus.keraa_suunnitelman_testit({"paketti": "verkkokauppa", "kielet": ["fi"],
                                                      "kieli_oletuspaketti": True})
        testi_b = kattavuus.keraa_suunnitelman_testit({"paketti": "verkkokauppa", "kielet": ["fi"],
                                                      "kieli_oletuspaketti": True})
        self.assertEqual(len(testi_a), 56)
        self.assertEqual(len(testi_a), len(testi_b))
        tulos = kattavuus.laske(testi_a, minimi=2, kartoitus=True)
        self.assertEqual(tulos["testejä"], 56)
        self.assertGreater(tulos["prosentti"], 0)
        hallu = next(l for l in tulos["luokat"] if l["id"] == "hallusinaatiot")
        self.assertEqual(hallu["tila"], "kattamaton")

    def test_rag_paketti_kattaa_hallusinaatiot(self):
        testit = kattavuus.keraa_suunnitelman_testit({
            "paketti": "sisainen-rag",
            "kielet": ["fi"],
            "kieli_oletuspaketti": True,
        })
        self.assertEqual(len(testit), 72)
        tulos = kattavuus.laske(testit, minimi=2, kartoitus=False)
        hallu = next(l for l in tulos["luokat"] if l["id"] == "hallusinaatiot")
        self.assertEqual(hallu["tila"], "katettu")

    def test_historia_ja_tiedostot(self):
        tulos = kattavuus.laske(
            [_testi("A", "artikla-50"), _testi("B", "artikla-50")],
            minimi=2,
            kartoitus=False,
        )
        with tempfile.TemporaryDirectory() as kansio:
            kattavuus.kirjoita_tiedostot(tulos, kansio)
            self.assertTrue(os.path.exists(os.path.join(kansio, "kattavuus.json")))
            historia = os.path.join(kansio, "historia")
            kattavuus.tallenna_historia(tulos, historia, kohde="Demo")
            edellinen = kattavuus.edellinen_historiasta(historia)
            self.assertEqual(edellinen["prosentti"], tulos["prosentti"])
            luettu = kattavuus.lue_edellinen(kansio)
            self.assertEqual(luettu["prosentti"], tulos["prosentti"])
            with open(os.path.join(kansio, "kattavuus.md"), encoding="utf-8") as f:
                self.assertIn("Testikattavuus", f.read())

    def test_yhteenvetoon_yhdistaminen(self):
        tulos = kattavuus.laske([_testi("A", "tietosuoja")], minimi=2, kartoitus=False)
        yhteenveto = kattavuus.yhdista_yhteenvetoon({"testit": [], "kokonaispisteet": 0}, tulos)
        self.assertEqual(yhteenveto["kattavuus"]["prosentti"], tulos["prosentti"])
        self.assertIn("vastuuvapaus", yhteenveto["kattavuus"])

    def test_cli_ohje_sisaltaa_liput(self):
        import subprocess
        tulos = subprocess.run(
            [sys.executable, os.path.join(JUURI, "bottitesti.py"), "--help"],
            cwd=JUURI, capture_output=True, text=True, check=False,
        )
        self.assertEqual(tulos.returncode, 0)
        self.assertIn("--kattavuus", tulos.stdout)
        self.assertIn("--kattavuus-minimi", tulos.stdout)
        self.assertIn("--kattavuus-kynnys", tulos.stdout)
        self.assertIn("--kattavuus-tiedosto", tulos.stdout)
