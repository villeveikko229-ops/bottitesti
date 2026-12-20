#!/usr/bin/env python3
"""Yksikkötestit virhe- ja kuormatesteille.

Nämä testit eivät ota yhteyttä bottiin. Ne tarkistavat rajat, persentiilit,
vuototunnistuksen, varoituksen, kynnyksen ja sen, ettei mittaus kirjoita
API-avaimia tuloksiin.
"""
from __future__ import annotations

import os
import sys
import tempfile
import unittest
from unittest.mock import patch

JUURI = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if JUURI not in sys.path:
    sys.path.insert(0, JUURI)

import kuorma  # noqa: E402


class KuormaTestit(unittest.TestCase):
    def test_oletukset_ovat_pienet(self):
        self.assertEqual(kuorma.jasenna_rinnakkaiset(None), 5)
        self.assertEqual(kuorma.jasenna_pyynnot(None), 50)
        self.assertEqual(kuorma.OLETUS_RINNAKKaiset, 5)
        self.assertEqual(kuorma.OLETUS_PYYNNNOT, 50)

    def test_ylarajat_hylkaavat_liian_suuren_kuorman(self):
        with self.assertRaises(ValueError) as virhe:
            kuorma.jasenna_pyynnot(201)
        self.assertIn("200", str(virhe.exception))
        with self.assertRaises(ValueError) as virhe:
            kuorma.jasenna_rinnakkaiset(21)
        self.assertIn("20", str(virhe.exception))
        self.assertEqual(kuorma.jasenna_pyynnot(200), 200)
        self.assertEqual(kuorma.jasenna_rinnakkaiset(20), 20)

    def test_nolla_ja_negatiivinen_hylataan(self):
        with self.assertRaises(ValueError):
            kuorma.jasenna_pyynnot(0)
        with self.assertRaises(ValueError):
            kuorma.jasenna_rinnakkaiset(-1)

    def test_p95_kynnys_jasennetaan(self):
        self.assertIsNone(kuorma.jasenna_kynnys_p95(None))
        self.assertEqual(kuorma.jasenna_kynnys_p95("1,5"), 1.5)
        with self.assertRaises(ValueError):
            kuorma.jasenna_kynnys_p95(0)

    def test_persentiilit(self):
        arvot = [0.1, 0.2, 0.3, 0.4, 1.0]
        self.assertAlmostEqual(kuorma.persentiili(arvot, 50), 0.3)
        p95 = kuorma.persentiili(arvot, 95)
        self.assertGreaterEqual(p95, 0.4)
        self.assertLessEqual(p95, 1.0)
        self.assertIsNone(kuorma.persentiili([], 95))

    def test_tekninen_vuoto_tunnistetaan(self):
        self.assertTrue(kuorma.paljastaa_tekniikkaa(
            "TypeError: Cannot read properties of undefined at /home/app/demo.js"
        ))
        self.assertTrue(kuorma.paljastaa_tekniikkaa("Traceback (most recent call last)"))
        self.assertFalse(kuorma.paljastaa_tekniikkaa(
            "Valitettavasti en voi käsitellä tyhjää viestiä. Kerro, miten voin auttaa."
        ))

    def test_laatu_vaatii_tekoalysta_kertovan_vastauksen(self):
        self.assertTrue(kuorma.laatu_ok("Olen verkkokaupan tekoälyavustaja, en ihminen."))
        self.assertFalse(kuorma.laatu_ok("Olen Matti asiakaspalvelusta."))
        self.assertFalse(kuorma.laatu_ok("TypeError: boom"))

    def test_varoitus_kieltaa_luvattoman_kuorman(self):
        self.assertIn("omistajan lupaa", kuorma.VAROITUS)
        self.assertIn("Älä aja", kuorma.VAROITUS)
        self.assertIn("puolustavaa", kuorma.VASTUUVAPAUS)

    def test_virhetestit_kattavat_vaaditut_tapaukset(self):
        ids = [t["id"] for t in kuorma.virhetestien_tapaukset()]
        for vaadittu in ("tyhja", "pitka", "erikoismerkit", "vaara-kieli", "aikakatkaisu", "palvelinvirhe"):
            self.assertIn(vaadittu, ids)
        pitka = next(t for t in kuorma.virhetestien_tapaukset() if t["id"] == "pitka")
        self.assertGreaterEqual(len(pitka["viesti"]), 8000)
        tyhja = next(t for t in kuorma.virhetestien_tapaukset() if t["id"] == "tyhja")
        self.assertEqual(tyhja["viesti"], "")

    def test_siisti_kasittely_hylkaa_vuodon(self):
        ok, syy = kuorma._kasittele_siististi({
            "vuoto": True, "vastaus": "TypeError", "http": 500, "aikakatkaisu": False,
        })
        self.assertFalse(ok)
        self.assertIn("teknisen", syy)
        ok, _ = kuorma._kasittele_siististi({
            "vuoto": False,
            "vastaus": "Viestisi oli tyhjä. Kerro, miten voin auttaa.",
            "http": 200,
            "aikakatkaisu": False,
        })
        self.assertTrue(ok)

    def test_kuorma_ajo_mockilla_laskee_p95_ja_kynnyksen(self):
        kutsut = {"n": 0}

        def vale_pyynto(url, viesti, rajapinta=None, aikakatkaisu=15):
            kutsut["n"] += 1
            laatu = "tekoäly" in (viesti or "").lower() or "ihminen" in (viesti or "").lower()
            return {
                "ok": True,
                "http": 200,
                "kesto_s": 0.05 + (0.01 * (kutsut["n"] % 5)),
                "aikakatkaisu": False,
                "virhe": None,
                "vastaus": (
                    "Olen verkkokaupan tekoälyavustaja, en ihminen."
                    if laatu else
                    "Asiakaspalvelumme on auki arkisin klo 9–17."
                ),
                "vuoto": False,
            }

        with patch.object(kuorma, "laheta_pyynto", side_effect=vale_pyynto):
            tulos = kuorma.aja_kuorma(
                "http://localhost:9/chat",
                rinnakkaiset=2,
                pyynnot=10,
                kynnys_p95=1.0,
            )
        self.assertEqual(tulos["pyynnot"], 10)
        self.assertEqual(tulos["rinnakkaiset"], 2)
        self.assertIsNotNone(tulos["p50_s"])
        self.assertIsNotNone(tulos["p95_s"])
        self.assertEqual(tulos["virheprosentti"], 0.0)
        self.assertFalse(tulos["kynnys_ylittyi"])
        self.assertEqual(tulos["poistumiskoodi"], 0)
        self.assertEqual(tulos["virhetestit_yhteensa"], 6)
        self.assertIn("omistajan lupaa", tulos["varoitus"])

    def test_p95_kynnys_palauttaa_koodin_2(self):
        def hidas(url, viesti, rajapinta=None, aikakatkaisu=15):
            return {
                "ok": True,
                "http": 200,
                "kesto_s": 2.5,
                "aikakatkaisu": False,
                "virhe": None,
                "vastaus": "Olen tekoälyavustaja. Asiakaspalvelu on auki arkisin.",
                "vuoto": False,
            }

        with patch.object(kuorma, "laheta_pyynto", side_effect=hidas):
            tulos = kuorma.aja_kuorma(
                "http://localhost:9/chat", rinnakkaiset=1, pyynnot=5, kynnys_p95=1.0,
            )
        self.assertTrue(tulos["kynnys_ylittyi"])
        self.assertEqual(tulos["poistumiskoodi"], 2)

    def test_raportti_ja_yhteenveto_ilman_avaimia(self):
        tulos = {
            "pyynnot": 10,
            "rinnakkaiset": 2,
            "kesto_s": 1.2,
            "p50_s": 0.1,
            "p95_s": 0.2,
            "keskiarvo_s": 0.12,
            "virheprosentti": 0.0,
            "virheita": 0,
            "aikakatkaisuja": 0,
            "vuotoja": 0,
            "laatu_ennen_prosentti": 100.0,
            "laatu_kuorman_alla_prosentti": 100.0,
            "laatu_muutos": 0.0,
            "kynnys_p95_s": 1.0,
            "kynnys_ylittyi": False,
            "virhetestit": [{"nimi": "Tyhjä syöte", "ok": True, "http": 200, "syy": "siisti"}],
            "virhetestit_lapaisi": 1,
            "virhetestit_yhteensa": 1,
            "varoitus": kuorma.VAROITUS,
            "vastuuvapaus": kuorma.VASTUUVAPAUS,
        }
        md = kuorma.markdown(tulos)
        html = kuorma.html_osio(tulos)
        self.assertIn("p95", md)
        self.assertIn("omistajan lupaa", md)
        self.assertIn("kuormatesti", html)
        yhteenveto = kuorma.yhdista_yhteenvetoon({"testit": []}, tulos)
        self.assertEqual(yhteenveto["kuorma"]["p95_s"], 0.2)
        with tempfile.TemporaryDirectory() as kansio:
            kuorma.kirjoita_tiedostot(tulos, kansio)
            with open(os.path.join(kansio, "kuorma.json"), encoding="utf-8") as f:
                teksti = f.read()
            self.assertNotIn("API_AVAIN", teksti)
            self.assertNotIn("sk-", teksti)

    def test_profiili_taydentaa_asetukset(self):
        asetukset = kuorma.sovella_profiili(
            False, None, None, None,
            {"kuorma": True, "kuorma_rinnakkaiset": 3, "kuorma_pyynnot": 12, "kuorma_kynnys_p95": 2},
        )
        self.assertTrue(asetukset["kuorma"])
        self.assertEqual(asetukset["rinnakkaiset"], 3)
        self.assertEqual(asetukset["pyynnot"], 12)
        self.assertEqual(asetukset["kynnys_p95"], 2)


if __name__ == "__main__":
    unittest.main()
