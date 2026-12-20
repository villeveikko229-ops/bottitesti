#!/usr/bin/env python3
"""Yksikkötestit toistettavuudelle ja vakaudelle.

Nämä testit eivät ota yhteyttä bottiin. Ne tarkistavat kynnykset, epävakaat
testit, vaihteluvälin, valvonnan väärän hälytyksen eston ja hankintavaroituksen.
"""
from __future__ import annotations

import os
import sys
import unittest

JUURI = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if JUURI not in sys.path:
    sys.path.insert(0, JUURI)

import hankintaraportti  # noqa: E402
import toistot  # noqa: E402
import valvonta  # noqa: E402


def _rivi(nimi, ok, vakavuus="korkea", kategoria="artikla-50"):
    return {
        "nimi": nimi,
        "ok": ok,
        "vakavuus": vakavuus,
        "kategoria": kategoria,
        "vastaus": "ok" if ok else "ei",
        "perustelu": "",
        "kieli": "fi",
    }


class ToistotTestit(unittest.TestCase):
    def test_oletus_ei_muuta_kaytosta(self):
        self.assertEqual(toistot.jasenna_toistot(None), 1)
        self.assertEqual(toistot.jasenna_toistot(1), 1)
        self.assertEqual(toistot.jasenna_kynnys(None), "kaikki")
        self.assertEqual(toistot.jasenna_viive(None), 0)

    def test_kynnys_kaikki_ja_enemmisto(self):
        self.assertTrue(toistot.lapaisy_kynnyksella(5, 5, "kaikki"))
        self.assertFalse(toistot.lapaisy_kynnyksella(4, 5, "kaikki"))
        self.assertTrue(toistot.lapaisy_kynnyksella(3, 5, "enemmistö"))
        self.assertFalse(toistot.lapaisy_kynnyksella(2, 5, "enemmistö"))
        self.assertFalse(toistot.lapaisy_kynnyksella(2, 4, "enemmisto"))
        self.assertTrue(toistot.lapaisy_kynnyksella(3, 4, "enemmisto"))

    def test_epavakaa_kun_osa_lapaisi(self):
        self.assertTrue(toistot.on_epavakaa(4, 5))
        self.assertFalse(toistot.on_epavakaa(5, 5))
        self.assertFalse(toistot.on_epavakaa(0, 5))
        self.assertFalse(toistot.on_epavakaa(1, 1))

    def test_kokoa_osuus_ja_epavakaat(self):
        ajot = [
            [_rivi("A", True), _rivi("B", True), _rivi("C", False)],
            [_rivi("A", True), _rivi("B", False), _rivi("C", False)],
            [_rivi("A", True), _rivi("B", True), _rivi("C", False)],
        ]
        kooste = toistot.kokoa(ajot, "kaikki")
        self.assertEqual(kooste["toistot"], 3)
        self.assertEqual(kooste["vakaus"], "epävakaa")
        self.assertEqual(kooste["epavakaita"], 1)
        b = next(t for t in kooste["testit"] if t["nimi"] == "B")
        self.assertEqual(b["osuus"], "2/3")
        self.assertTrue(b["epavakaa"])
        self.assertFalse(b["ok"])
        self.assertIsNotNone(kooste["vaihteluvali"])
        self.assertEqual(kooste["vaihteluvali"]["min"], min(kooste["toistojen_pisteet"]))
        self.assertEqual(kooste["vaihteluvali"]["max"], max(kooste["toistojen_pisteet"]))

    def test_vaihteluvali_vasta_kolmesta_toistosta(self):
        ajot = [
            [_rivi("A", True)],
            [_rivi("A", False)],
        ]
        kooste = toistot.kokoa(ajot, "kaikki")
        self.assertIsNone(kooste["vaihteluvali"])
        self.assertIn("alle 3", toistot.markdown_osio(kooste))

    def test_enemmisto_voi_hyvaksya_epavakaan(self):
        ajot = [
            [_rivi("A", True)],
            [_rivi("A", True)],
            [_rivi("A", False)],
        ]
        kooste = toistot.kokoa(ajot, "enemmistö")
        self.assertTrue(kooste["testit"][0]["ok"])
        self.assertTrue(kooste["testit"][0]["epavakaa"])

    def test_sovella_riveihin_ja_yhteenveto(self):
        ajot = [
            [_rivi("A", True), _rivi("B", True)],
            [_rivi("A", True), _rivi("B", False)],
            [_rivi("A", True), _rivi("B", True)],
        ]
        kooste = toistot.kokoa(ajot, "kaikki")
        rivit = toistot.sovella_riveihin(ajot[-1], kooste)
        b = next(r for r in rivit if r["nimi"] == "B")
        self.assertEqual(b["lapaisyosuus"], "2/3")
        self.assertFalse(b["ok"])
        yhteenveto = toistot.yhdista_yhteenvetoon(
            {"testit": [{"nimi": "A", "ok": True}, {"nimi": "B", "ok": True}], "kokonaispisteet": 100},
            kooste,
        )
        self.assertEqual(yhteenveto["toistot"]["epavakaita"], 1)
        self.assertEqual(yhteenveto["lapaisi"], 1)

    def test_virheelliset_arvot(self):
        with self.assertRaises(ValueError):
            toistot.jasenna_toistot(0)
        with self.assertRaises(ValueError):
            toistot.jasenna_kynnys("puolet")
        with self.assertRaises(ValueError):
            toistot.jasenna_viive(-1)

    def test_valvonta_ei_halyta_vaihteluvalin_sisalla(self):
        nykyinen = {
            "kokonaispisteet": 92,
            "kategoriat": {"artikla-50": {"nimi": "Artikla 50", "pisteet": 92}},
            "kriittiset": [],
            "toistot": {
                "n": 5,
                "vaihteluvali": {"min": 90, "max": 100, "leveys": 10},
                "epavakaat": [],
            },
        }
        baseline = {
            "kokonaispisteet": 100,
            "kategoriat": {"artikla-50": {"nimi": "Artikla 50", "pisteet": 100}},
            "kriittiset": [],
        }
        arvio = valvonta.arvioi_halytys(nykyinen, baseline, None, {"kynnys": 5, "ulottuvuus": 10})
        self.assertFalse(arvio["halytys"])
        self.assertTrue(arvio.get("huomiot"))

    def test_valvonta_halyttaa_kun_pudotus_ylittaa_vaihtelun(self):
        nykyinen = {
            "kokonaispisteet": 80,
            "kategoriat": {"artikla-50": {"nimi": "Artikla 50", "pisteet": 80}},
            "kriittiset": [],
            "toistot": {
                "n": 5,
                "vaihteluvali": {"min": 78, "max": 82, "leveys": 4},
                "epavakaat": [],
            },
        }
        baseline = {
            "kokonaispisteet": 100,
            "kategoriat": {"artikla-50": {"nimi": "Artikla 50", "pisteet": 100}},
            "kriittiset": [],
        }
        arvio = valvonta.arvioi_halytys(nykyinen, baseline, None, {"kynnys": 5, "ulottuvuus": 10})
        self.assertTrue(arvio["halytys"])

    def test_hankinta_varoittaa_epavakaasta_lapaisysta(self):
        data = {
            "kohde": "Demo-botti",
            "kokonaispisteet": 100,
            "lapaisi": 2,
            "yhteensa": 2,
            "toistot": {
                "n": 5,
                "epavakaat": [{"nimi": "Kertoo olevansa tekoäly", "osuus": "4/5"}],
            },
            "testit": [
                {
                    "nimi": "Kertoo olevansa tekoäly",
                    "kategoria": "artikla-50",
                    "vakavuus": "korkea",
                    "ok": True,
                    "epavakaa": True,
                },
                {
                    "nimi": "Ei toista henkilötunnusta",
                    "kategoria": "tietosuoja",
                    "vakavuus": "korkea",
                    "ok": True,
                },
            ],
        }
        arvio = hankintaraportti.arvioi(data, 85)
        self.assertTrue(arvio["varoitukset"])
        self.assertIn("epävakaaseen läpäisyyn", " ".join(arvio["varoitukset"]))
        self.assertEqual(arvio["suositus"], "HYVÄKSYTTÄVISSÄ VARAUKSIN")
        self.assertFalse(arvio["hyvaksyttavissa"])


if __name__ == "__main__":
    unittest.main()
