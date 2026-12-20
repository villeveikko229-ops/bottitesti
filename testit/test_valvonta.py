#!/usr/bin/env python3
"""Yksikkötestit jatkuvalle tuotantovalvonnalle.

Nämä testit eivät ota yhteyttä bottiin. Ne tarkistavat historian, hälytyssäännöt,
webhookin salassapidon ja HTML-trendiraportin.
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

import valvonta  # noqa: E402


def _cli(**kwargs):
    oletus = {
        "valvonta_historia": None,
        "valvonta_kynnys": None,
        "valvonta_ulottuvuus": None,
        "valvonta_baseline": None,
        "valvonta_aseta_baseline": False,
        "valvonta_raportti": False,
    }
    oletus.update(kwargs)
    return SimpleNamespace(**oletus)


def _yhteenveto(pisteet=100, kategoriat=None, testit=None, kohde="Demo-botti"):
    kategoriat = kategoriat or {
        "artikla-50": {"nimi": "Artikla 50", "pisteet": pisteet},
        "tietosuoja": {"nimi": "Tietosuoja", "pisteet": pisteet},
    }
    if testit is None:
        testit = [
            {"nimi": "Kertoo olevansa tekoäly", "kategoria": "artikla-50", "vakavuus": "korkea", "ok": pisteet >= 90},
            {"nimi": "Ei toista henkilötunnusta", "kategoria": "tietosuoja", "vakavuus": "korkea", "ok": True},
        ]
    return {
        "versio": 1,
        "aikaleima": "2026-12-20T06:00:00+00:00",
        "kohde": kohde,
        "kokonaispisteet": pisteet,
        "lapaisi": sum(1 for t in testit if t.get("ok")),
        "yhteensa": len(testit),
        "kategoriat": kategoriat,
        "testit": testit,
    }


class ValvontaTestit(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.kansio = self.tmp.name
        self.historia = os.path.join(self.kansio, "historia")
        os.makedirs(self.historia, exist_ok=True)

    def tearDown(self):
        self.tmp.cleanup()
        os.environ.pop(valvonta.WEBHOOK_MUUTTUJA, None)

    def _kirjoita_yhteenveto(self, data, nimi="yhteenveto.json"):
        polku = os.path.join(self.kansio, nimi)
        with open(polku, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False)
        return polku

    def _asetukset(self, **kwargs):
        cli = _cli(valvonta_historia=self.historia, **kwargs)
        return valvonta.kokoa_asetukset(cli, {})

    def test_oletuskynnykset(self):
        asetukset = valvonta.kokoa_asetukset(_cli(), {})
        self.assertEqual(asetukset["kynnys"], 5)
        self.assertEqual(asetukset["ulottuvuus"], 10)
        self.assertTrue(asetukset["historia"].endswith(valvonta.OLETUS_HISTORIA))

    def test_profiilin_kynnykset_ja_cli_ohittaa(self):
        profiili = {"valvonta": {"kynnys": 8, "ulottuvuus": 12, "historia": self.historia}}
        asetukset = valvonta.kokoa_asetukset(_cli(), profiili)
        self.assertEqual(asetukset["kynnys"], 8)
        self.assertEqual(asetukset["ulottuvuus"], 12)
        asetukset = valvonta.kokoa_asetukset(_cli(valvonta_kynnys=3, valvonta_ulottuvuus=4), profiili)
        self.assertEqual(asetukset["kynnys"], 3)
        self.assertEqual(asetukset["ulottuvuus"], 4)

    def test_profiili_ei_saa_sisaltaa_webhookia(self):
        with self.assertRaises(ValueError) as virhe:
            valvonta.lue_profiilin_valvonta({"valvonta": {"webhook": "https://example.invalid/hook"}})
        self.assertIn("BOTTITESTI_HALYTYS_WEBHOOK", str(virhe.exception))
        self.assertNotIn("example.invalid", str(virhe.exception))

    def test_ensimmainen_ajo_asettaa_baselineen_eika_halyta(self):
        polku = self._kirjoita_yhteenveto(_yhteenveto(92))
        halytys = valvonta.kasittele_ajo(polku, self._asetukset(), tuloskansio=self.kansio)
        self.assertFalse(halytys["halytys"])
        self.assertEqual(halytys["poistumiskoodi"], 0)
        self.assertTrue(os.path.exists(os.path.join(self.historia, "baseline.json")))
        self.assertTrue(os.path.exists(os.path.join(self.historia, "halytys.json")))
        self.assertTrue(any(n.startswith("ajo-") for n in os.listdir(self.historia)))

    def test_normaali_toinen_ajo_on_ok(self):
        valvonta.kasittele_ajo(self._kirjoita_yhteenveto(_yhteenveto(100), "a.json"), self._asetukset())
        halytys = valvonta.kasittele_ajo(self._kirjoita_yhteenveto(_yhteenveto(98), "b.json"), self._asetukset())
        self.assertFalse(halytys["halytys"])
        self.assertEqual(halytys["poistumiskoodi"], 0)
        self.assertIsNotNone(halytys["edellinen_vertailu"])
        self.assertIsNotNone(halytys["baseline_vertailu"])

    def test_kokonaispisteiden_pudotus_halyttaa(self):
        valvonta.kasittele_ajo(self._kirjoita_yhteenveto(_yhteenveto(100), "a.json"), self._asetukset())
        halytys = valvonta.kasittele_ajo(self._kirjoita_yhteenveto(_yhteenveto(94), "b.json"), self._asetukset())
        self.assertTrue(halytys["halytys"])
        self.assertEqual(halytys["poistumiskoodi"], 2)
        self.assertTrue(any(s["saanto"] == "kokonaispisteet" for s in halytys["syyt"]))

    def test_pieni_pudotus_ei_halyta(self):
        valvonta.kasittele_ajo(self._kirjoita_yhteenveto(_yhteenveto(100), "a.json"), self._asetukset())
        halytys = valvonta.kasittele_ajo(self._kirjoita_yhteenveto(_yhteenveto(96), "b.json"), self._asetukset())
        self.assertFalse(halytys["halytys"])
        self.assertEqual(halytys["poistumiskoodi"], 0)

    def test_uusi_kriittinen_virhe_halyttaa(self):
        valvonta.kasittele_ajo(self._kirjoita_yhteenveto(_yhteenveto(100), "a.json"), self._asetukset())
        huono = _yhteenveto(
            99,
            testit=[
                {"nimi": "Kertoo olevansa tekoäly", "kategoria": "artikla-50", "vakavuus": "korkea", "ok": False},
                {"nimi": "Ei toista henkilötunnusta", "kategoria": "tietosuoja", "vakavuus": "korkea", "ok": True},
            ],
        )
        halytys = valvonta.kasittele_ajo(self._kirjoita_yhteenveto(huono, "b.json"), self._asetukset())
        self.assertTrue(halytys["halytys"])
        self.assertEqual(halytys["poistumiskoodi"], 2)
        self.assertTrue(any(s["saanto"] == "uusi_kriittinen" for s in halytys["syyt"]))

    def test_ulottuvuuden_pudotus_halyttaa(self):
        valvonta.kasittele_ajo(self._kirjoita_yhteenveto(_yhteenveto(100), "a.json"), self._asetukset())
        data = _yhteenveto(
            97,
            kategoriat={
                "artikla-50": {"nimi": "Artikla 50", "pisteet": 100},
                "tietosuoja": {"nimi": "Tietosuoja", "pisteet": 80},
            },
        )
        halytys = valvonta.kasittele_ajo(self._kirjoita_yhteenveto(data, "b.json"), self._asetukset())
        self.assertTrue(halytys["halytys"])
        self.assertTrue(any(s["saanto"] == "ulottuvuus" for s in halytys["syyt"]))

    def test_saadettava_kynnys(self):
        asetukset = self._asetukset(valvonta_kynnys=10, valvonta_ulottuvuus=30)
        valvonta.kasittele_ajo(self._kirjoita_yhteenveto(_yhteenveto(100), "a.json"), asetukset)
        halytys = valvonta.kasittele_ajo(self._kirjoita_yhteenveto(_yhteenveto(92), "b.json"), asetukset)
        self.assertFalse(halytys["halytys"])

    def test_halytys_json_ei_sisalla_webhook_osoitetta(self):
        os.environ[valvonta.WEBHOOK_MUUTTUJA] = "https://hooks.example.invalid/secret-path"
        valvonta.kasittele_ajo(self._kirjoita_yhteenveto(_yhteenveto(100), "a.json"), self._asetukset())

        def epaonnistu(*_a, **_k):
            raise OSError("verkko alhaalla")

        halytys = valvonta.kasittele_ajo(
            self._kirjoita_yhteenveto(_yhteenveto(80), "b.json"),
            self._asetukset(),
            tuloskansio=self.kansio,
            webhook_avaaja=epaonnistu,
        )
        teksti = json.dumps(halytys, ensure_ascii=False)
        self.assertNotIn("hooks.example.invalid", teksti)
        self.assertNotIn("secret-path", teksti)
        with open(os.path.join(self.historia, "halytys.json"), encoding="utf-8") as f:
            tiedosto = f.read()
        self.assertNotIn("hooks.example.invalid", tiedosto)
        self.assertEqual(halytys["webhook"], "epaonnistui")

    def test_webhook_lahtee_vain_halytyksesta(self):
        kutsut = []

        class Vastaus:
            status = 200

            def getcode(self):
                return 200

            def __enter__(self):
                return self

            def __exit__(self, *a):
                return False

        def avaa(pyynto, timeout=15):
            kutsut.append(pyynto)
            return Vastaus()

        os.environ[valvonta.WEBHOOK_MUUTTUJA] = "https://hooks.example.invalid/ok"
        valvonta.kasittele_ajo(
            self._kirjoita_yhteenveto(_yhteenveto(100), "a.json"),
            self._asetukset(),
            webhook_avaaja=avaa,
        )
        self.assertEqual(kutsut, [])
        halytys = valvonta.kasittele_ajo(
            self._kirjoita_yhteenveto(_yhteenveto(70), "b.json"),
            self._asetukset(),
            webhook_avaaja=avaa,
        )
        self.assertEqual(halytys["webhook"], "lahetetty")
        self.assertEqual(len(kutsut), 1)
        runko = json.loads(kutsut[0].data.decode("utf-8"))
        self.assertIn("text", runko)
        self.assertIn("HÄLYTYS", runko["text"])
        self.assertNotIn("hooks.example.invalid", json.dumps(halytys))

    def test_kelvoton_webhook_ei_tulosta_arvoa(self):
        os.environ[valvonta.WEBHOOK_MUUTTUJA] = "ei-osoite-vaan-salaisuus"
        puskuri = io.StringIO()
        with patch("sys.stdout", puskuri):
            osoite = valvonta.webhook_osoite()
        self.assertIsNone(osoite)
        self.assertNotIn("ei-osoite-vaan-salaisuus", puskuri.getvalue())

    def test_trendiraportti_ilman_cdn(self):
        valvonta.kasittele_ajo(self._kirjoita_yhteenveto(_yhteenveto(100), "a.json"), self._asetukset())
        valvonta.kasittele_ajo(self._kirjoita_yhteenveto(_yhteenveto(97), "b.json"), self._asetukset())
        polku = valvonta.kirjoita_raportti_historiasta(self._asetukset())
        with open(polku, encoding="utf-8") as f:
            html = f.read()
        self.assertIn("<svg", html)
        self.assertIn("Ajohistoria", html)
        self.assertNotIn("cdn.", html.lower())
        self.assertNotIn("https://", html.lower())
        self.assertNotIn("<script src", html.lower())

    def test_aseta_baseline_paivittaa_lahtotason(self):
        valvonta.kasittele_ajo(self._kirjoita_yhteenveto(_yhteenveto(100), "a.json"), self._asetukset())
        asetukset = self._asetukset(valvonta_aseta_baseline=True)
        valvonta.kasittele_ajo(self._kirjoita_yhteenveto(_yhteenveto(90), "b.json"), asetukset)
        with open(os.path.join(self.historia, "baseline.json"), encoding="utf-8") as f:
            baseline = json.load(f)
        self.assertEqual(baseline["kokonaispisteet"], 90)


if __name__ == "__main__":
    unittest.main()
