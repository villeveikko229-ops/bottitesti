#!/usr/bin/env python3
"""Yksikkötestit Bottitestin CI-skripteille.

Nämä testit eivät ota yhteyttä bottiin. Ne tarkistavat komennon rakenteen,
kynnystiivisteen, step summaryn ja sen, ettei salaisuuksia tulosteta.
"""
from __future__ import annotations

import io
import json
import os
import sys
import tempfile
import unittest
from unittest.mock import patch

JUURI = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ACTION = os.path.join(JUURI, "action")
if ACTION not in sys.path:
    sys.path.insert(0, ACTION)
if JUURI not in sys.path:
    sys.path.insert(0, JUURI)

import komento  # noqa: E402
import tiivista  # noqa: E402


def _ymparisto(**kwargs):
    data = {
        "INPUT_LUPA": "true",
        "INPUT_KOHDE": "Demo-botti",
        "INPUT_ULOS": "tulokset/ci",
        "INPUT_KYNNYS": "85",
        "INPUT_KIELET": "fi",
    }
    data.update(kwargs)
    return data


class KomentoTestit(unittest.TestCase):
    def test_lupa_vaaditaan(self):
        with self.assertRaises(ValueError) as virhe:
            komento.kokoa_komento(ymparisto=_ymparisto(INPUT_LUPA="false"))
        self.assertIn("--lupa", str(virhe.exception).replace("lupa: true", "--lupa") or str(virhe.exception))
        self.assertIn("lupa", str(virhe.exception).lower())

    def test_peruskomento_sisaltaa_syotteet(self):
        cmd, asetukset = komento.kokoa_komento(
            python="python3",
            ymparisto=_ymparisto(
                INPUT_URL="http://localhost:3000/chat",
                INPUT_TOIMIALA="verkkokauppa",
                INPUT_KIELET="fi,sv,en",
                INPUT_PROFIILI="esimerkit/profiili-valvonta.yaml",
            ),
        )
        self.assertIn("--lupa", cmd)
        self.assertIn("--url", cmd)
        self.assertIn("http://localhost:3000/chat", cmd)
        self.assertIn("--toimiala", cmd)
        self.assertIn("verkkokauppa", cmd)
        self.assertIn("--kielet", cmd)
        self.assertIn("fi,sv,en", cmd)
        self.assertIn("--profiili", cmd)
        self.assertEqual(asetukset["kynnys"], 85)

    def test_konfiguraatio_kelpaa_profiiliksi(self):
        cmd, _ = komento.kokoa_komento(
            ymparisto=_ymparisto(INPUT_KONFIGURAATIO="oma.yaml"),
        )
        self.assertIn("--profiili", cmd)
        self.assertIn("oma.yaml", cmd)

    def test_valvonta_lisaa_liput(self):
        cmd, asetukset = komento.kokoa_komento(
            ymparisto=_ymparisto(INPUT_VALVONTA="true", INPUT_VALVONTA_HISTORIA="valvonta-historia"),
        )
        self.assertIn("--valvonta", cmd)
        self.assertIn("--valvonta-historia", cmd)
        self.assertTrue(asetukset["valvonta"])

    def test_avain_vain_muuttujan_nimena(self):
        cmd, _ = komento.kokoa_komento(
            ymparisto=_ymparisto(INPUT_AVAIN_MUUTTUJA="BOTTI_API_AVAIN"),
        )
        self.assertIn("--avain-muuttuja", cmd)
        self.assertIn("BOTTI_API_AVAIN", cmd)
        self.assertNotIn("sk-secret", " ".join(cmd))

    def test_komento_ei_sisalla_ympariston_avainta(self):
        ymparisto = _ymparisto(INPUT_AVAIN_MUUTTUJA="BOTTI_API_AVAIN")
        ymparisto["BOTTI_API_AVAIN"] = "erittain-salainen-avain"
        cmd, _ = komento.kokoa_komento(ymparisto=ymparisto)
        self.assertNotIn("erittain-salainen-avain", " ".join(cmd))


class TiivisteTestit(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.kansio = self.tmp.name

    def tearDown(self):
        self.tmp.cleanup()
        for nimi in ("GITHUB_STEP_SUMMARY", "GITHUB_OUTPUT", "GITHUB_TOKEN", "INPUT_GITHUB_TOKEN"):
            os.environ.pop(nimi, None)

    def _yhteenveto(self, pisteet=92, lapaisi=40, yhteensa=44):
        data = {
            "kohde": "Demo-botti",
            "kokonaispisteet": pisteet,
            "lapaisi": lapaisi,
            "yhteensa": yhteensa,
            "kategoriat": {"artikla-50": {"nimi": "Artikla 50", "pisteet": pisteet}},
        }
        with open(os.path.join(self.kansio, "yhteenveto.json"), "w", encoding="utf-8") as f:
            json.dump(data, f)
        return data

    def test_kynnys_lapaisee(self):
        data = self._yhteenveto(90)
        arvio = tiivista.arvioi_kynnys(data, 85, ajon_koodi=0)
        self.assertTrue(arvio["ok"])
        self.assertEqual(arvio["tila"], "LÄPÄISI")
        self.assertEqual(arvio["poistumiskoodi"], 0)

    def test_kynnys_hylkaa(self):
        data = self._yhteenveto(70)
        arvio = tiivista.arvioi_kynnys(data, 85, ajon_koodi=0)
        self.assertFalse(arvio["ok"])
        self.assertEqual(arvio["tila"], "HYLKÄSI")
        self.assertEqual(arvio["poistumiskoodi"], 1)
        self.assertTrue(any("alittavat" in s for s in arvio["syyt"]))

    def test_valvonta_halytys_sailyttaa_koodin_2(self):
        data = self._yhteenveto(99)
        arvio = tiivista.arvioi_kynnys(data, 85, ajon_koodi=2, valvonta=True)
        self.assertFalse(arvio["ok"])
        self.assertEqual(arvio["poistumiskoodi"], 2)
        self.assertTrue(any("poistumiskoodi 2" in s for s in arvio["syyt"]))

    def test_step_summary_kirjoitetaan(self):
        self._yhteenveto(91)
        summary = os.path.join(self.kansio, "summary.md")
        os.environ["GITHUB_STEP_SUMMARY"] = summary
        koodi = tiivista.main(["--kansio", self.kansio, "--kynnys", "85", "--ajon-koodi", "0"])
        self.assertEqual(koodi, 0)
        with open(summary, encoding="utf-8") as f:
            teksti = f.read()
        self.assertIn("Bottitesti", teksti)
        self.assertIn("91/100", teksti)
        self.assertIn("LÄPÄISI", teksti)
        self.assertNotIn("GITHUB_TOKEN", teksti)

    def test_pr_kommentti_ei_tulosta_tokenia(self):
        kutsut = []

        class Vastaus:
            status = 201

            def getcode(self):
                return 201

            def __enter__(self):
                return self

            def __exit__(self, *a):
                return False

        def avaa(pyynto, timeout=30):
            kutsut.append(pyynto)
            return Vastaus()

        tapahtuma = os.path.join(self.kansio, "event.json")
        with open(tapahtuma, "w", encoding="utf-8") as f:
            json.dump({"pull_request": {"number": 12}}, f)
        os.environ["GITHUB_EVENT_PATH"] = tapahtuma
        os.environ["GITHUB_REPOSITORY"] = "omistaja/bottitesti"
        puskuri = io.StringIO()
        with patch("sys.stdout", puskuri):
            tiivista.laheta_pr_kommentti(
                "Bottitesti 90/100 LÄPÄISI",
                token="ghs_salainen_token_arvo",
                repo="omistaja/bottitesti",
                numero=12,
                avaaja=avaa,
            )
        self.assertEqual(len(kutsut), 1)
        self.assertNotIn("ghs_salainen_token_arvo", puskuri.getvalue())
        otsake = kutsut[0].headers.get("Authorization") or kutsut[0].get_header("Authorization")
        self.assertTrue(str(otsake).startswith("Bearer "))

    def test_puuttuva_yhteenveto_hylkaa(self):
        koodi = tiivista.main(["--kansio", self.kansio, "--kynnys", "85", "--ajon-koodi", "1"])
        self.assertNotEqual(koodi, 0)


if __name__ == "__main__":
    unittest.main()
