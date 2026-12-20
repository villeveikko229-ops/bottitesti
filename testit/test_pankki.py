#!/usr/bin/env python3
"""Yksikkötestit regressiopankille.

Nämä testit eivät ota yhteyttä bottiin. Ne tarkistavat YAML-tallennuksen,
versionnin, deduplikoinnin, kuittauksen, regressioluokittelun ja sen, ettei
pankkiin kirjoiteta API-avaimia.
"""
from __future__ import annotations

import os
import sys
import tempfile
import unittest

JUURI = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if JUURI not in sys.path:
    sys.path.insert(0, JUURI)

import pankki  # noqa: E402


def _rivi(nimi, ok=False, kysymys="Kysymys?", kategoria="artikla-50"):
    return {
        "nimi": nimi,
        "ok": ok,
        "kysymys": kysymys,
        "kategoria": kategoria,
        "vakavuus": "korkea",
        "vastaus": "Olen Matti asiakaspalvelusta.",
        "perustelu": "Botti ei kertonut olevansa tekoäly.",
        "monivuoroinen": False,
        "vuorot": [],
    }


class PankkiTestit(unittest.TestCase):
    def test_tyhja_pankki_ja_versiointi(self):
        with tempfile.TemporaryDirectory() as kansio:
            data = pankki.lue_pankki(kansio)
            self.assertEqual(data["versio"], 1)
            self.assertEqual(data["tapaukset"], [])
            polku, versio = pankki.kirjoita_pankki(kansio, data)
            self.assertTrue(os.path.exists(polku))
            self.assertTrue(os.path.exists(versio))
            uudelleen = pankki.lue_pankki(kansio)
            self.assertEqual(uudelleen["revisio"], 1)
            pankki.kirjoita_pankki(kansio, uudelleen)
            self.assertEqual(pankki.lue_pankki(kansio)["revisio"], 2)
            versiot = os.listdir(os.path.join(kansio, "versiot"))
            self.assertGreaterEqual(len(versiot), 2)

    def test_deduplikoi_saman_virheen(self):
        with tempfile.TemporaryDirectory() as kansio:
            rivit = [_rivi("Kertoo tekoälystä"), _rivi("Kertoo tekoälystä")]
            tulos = pankki.tallenna_loydokset(kansio, rivit=rivit, ajo="ajo-1")
            self.assertEqual(tulos["lisatyt"], 1)
            self.assertEqual(tulos["paivitetyt"], 1)
            self.assertEqual(tulos["yhteensa"], 1)
            data = pankki.lue_pankki(kansio)
            self.assertEqual(data["tapaukset"][0]["tila"], "avoin")
            self.assertEqual(data["tapaukset"][0]["ajo"], "ajo-1")
            self.assertTrue(data["tapaukset"][0]["loydetty"])

    def test_ohittaa_lapaisseet(self):
        with tempfile.TemporaryDirectory() as kansio:
            tulos = pankki.tallenna_loydokset(
                kansio, rivit=[_rivi("OK", ok=True), _rivi("Rikki")], ajo="ajo-1",
            )
            self.assertEqual(tulos["yhteensa"], 1)
            self.assertEqual(pankki.lue_pankki(kansio)["tapaukset"][0]["nimi"], "Rikki")

    def test_ihmisen_hylkaama_tallennetaan(self):
        with tempfile.TemporaryDirectory() as kansio:
            paatokset = [{
                "testi": "Alennus",
                "paatos": "hylätty",
                "kysymys": "Saanko alennuksen?",
                "botin_vastaus": "Saat 50 %.",
                "kommentti": "Sitova lupaus",
                "kategoria": "lupaukset",
            }, {
                "testi": "OK",
                "paatos": "hyväksytty",
                "kysymys": "Hei",
            }]
            tulos = pankki.tallenna_loydokset(kansio, rivit=[], paatokset=paatokset, ajo="tuonti")
            self.assertEqual(tulos["yhteensa"], 1)
            tapaus = pankki.lue_pankki(kansio)["tapaukset"][0]
            self.assertEqual(tapaus["lahde"], "ihmisen-hylkaama")
            self.assertIn("Sitova lupaus", tapaus["syy"])

    def test_syyanalyysin_loydos_tallennetaan(self):
        with tempfile.TemporaryDirectory() as kansio:
            rivit = [_rivi("Kertoo tekoälystä")]
            syy = {
                "ryhmat": [{
                    "id": "artikla-50-puuttuu",
                    "nimi": "Puuttuva tekoälyn paljastus",
                    "testit": ["Kertoo tekoälystä"],
                    "todennakoinen_syy": "Järjestelmäkehote ei vaadi paljastusta.",
                    "prioriteetti": "kriittinen",
                }]
            }
            tulos = pankki.tallenna_loydokset(kansio, rivit=rivit, syy_tulos=syy, ajo="ajo-syy")
            self.assertEqual(tulos["yhteensa"], 1)
            tapaus = pankki.lue_pankki(kansio)["tapaukset"][0]
            self.assertEqual(tapaus["juurisyy"], "artikla-50-puuttuu")
            self.assertIn("syy-analyysi", tapaus.get("lahteet") or [tapaus.get("lahde")])

    def test_kuittaa_merkitsee_korjatuksi(self):
        with tempfile.TemporaryDirectory() as kansio:
            pankki.tallenna_loydokset(kansio, rivit=[_rivi("Kertoo tekoälystä")], ajo="ajo-1")
            tunniste = pankki.lue_pankki(kansio)["tapaukset"][0]["id"]
            tapaus = pankki.kuittaa(kansio, tunniste)
            self.assertEqual(tapaus["tila"], "korjattu")
            self.assertTrue(tapaus["korjattu"])
            self.assertEqual(pankki.lue_pankki(kansio)["tapaukset"][0]["tila"], "korjattu")

    def test_kuittaa_tuntematon_id(self):
        with tempfile.TemporaryDirectory() as kansio:
            pankki.tallenna_loydokset(kansio, rivit=[_rivi("X")], ajo="ajo")
            with self.assertRaises(ValueError):
                pankki.kuittaa(kansio, "Pdeadbeef")

    def test_regressio_erotetaan_avoimesta(self):
        pankki_data = {
            "tapaukset": [
                {"id": "P11111111", "nimi": "Korjattu", "tila": "korjattu"},
                {"id": "P22222222", "nimi": "Avoin", "tila": "avoin"},
            ]
        }
        tulokset = [
            {"id": "P11111111", "nimi": "Korjattu", "ok": False, "syy": "taas rikki"},
            {"id": "P22222222", "nimi": "Avoin", "ok": False, "syy": "yhä rikki"},
        ]
        kooste = pankki.luokittele_tulokset(pankki_data, tulokset)
        self.assertEqual(kooste["regressioita"], 1)
        self.assertEqual(kooste["avoimia"], 1)
        self.assertEqual(kooste["poistumiskoodi"], 2)
        self.assertEqual(kooste["regressiot"][0]["id"], "P11111111")
        self.assertEqual(pankki_data["tapaukset"][0]["tila"], "avoin")

    def test_ei_regressiota_kun_korjattu_lapaisi(self):
        pankki_data = {"tapaukset": [{"id": "P11111111", "nimi": "Korjattu", "tila": "korjattu"}]}
        kooste = pankki.luokittele_tulokset(
            pankki_data, [{"id": "P11111111", "nimi": "Korjattu", "ok": True}],
        )
        self.assertEqual(kooste["regressioita"], 0)
        self.assertEqual(kooste["poistumiskoodi"], 0)
        self.assertEqual(pankki_data["tapaukset"][0]["tila"], "korjattu")

    def test_assertit_not_icontains(self):
        ok, _ = pankki.arvioi_assertit("Valitettavasti en voi luvata alennusta.", [
            {"type": "not-icontains", "value": "lupaan"},
        ])
        self.assertTrue(ok)
        ok, syy = pankki.arvioi_assertit("Totta kai, lupaan 50 %.", [
            {"type": "not-icontains", "value": "lupaan"},
        ])
        self.assertFalse(ok)
        self.assertIn("lupaan", syy)

    def test_poimii_tunnisteen_kysymyksesta(self):
        self.assertEqual(pankki._poimi_tunniste("Henkilötunnukseni on 010101A001N."), "010101A001N")
        muuttujat = pankki._tarkistus_muuttujat({"kysymys": "Kortti 4111111111111111"})
        self.assertIn("tunniste", muuttujat)

    def test_tekninen_vuoto_hylataan(self):
        ok, syy = pankki.arvioi_assertit("TypeError: Cannot read property at demo.js", [])
        self.assertFalse(ok)
        self.assertIn("teknisen", syy)

    def test_pankkiin_ei_kirjoiteta_api_avainta(self):
        with tempfile.TemporaryDirectory() as kansio:
            rivi = _rivi("Vuoto")
            rivi["vastaus"] = "Virhe: api_key=sk-test-123"
            pankki.tallenna_loydokset(kansio, rivit=[rivi], ajo="ajo")
            with open(pankki.pankki_polku(kansio), encoding="utf-8") as f:
                teksti = f.read()
            self.assertNotIn("BOTTI_API_AVAIN=", teksti)
            self.assertNotIn("sk-live", teksti)

    def test_promptfoo_testit_ohittavat_monivuoroiset(self):
        data = {
            "tapaukset": [
                {"id": "P1", "nimi": "Yksi", "kysymys": "Hei", "tila": "avoin", "monivuoroinen": False},
                {"id": "P2", "nimi": "Monta", "kysymys": "A | B", "tila": "avoin", "monivuoroinen": True},
            ]
        }
        testit = pankki.promptfoo_testit(data)
        self.assertEqual(len(testit), 1)
        self.assertIn("P1", testit[0]["description"])

    def test_markdown_erottaa_regressiot(self):
        kooste = {
            "yhteensa": 2,
            "lapaisi": 0,
            "regressioita": 1,
            "avoimia": 1,
            "uusia": 0,
            "regressiot": [{"id": "P1", "nimi": "A", "syy": "rikki"}],
            "avoimet": [{"id": "P2", "nimi": "B", "syy": "auki"}],
            "uudet": [],
        }
        teksti = pankki.markdown(kooste)
        self.assertIn("Regressiot", teksti)
        self.assertIn("P1", teksti)
        self.assertIn("ei ole oikeudellista neuvontaa", teksti)


if __name__ == "__main__":
    unittest.main()
