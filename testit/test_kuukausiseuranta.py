#!/usr/bin/env python3
"""Yksikkö- ja integraatiotestit kuukausiseurannalle.

Testit ajetaan offline sekä unittestilla että pytestillä. Verkkoa ei kutsuta.
Salaisuuksia ei tulosteta. Demoraportit ovat synteettisiä.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

JUURI = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if JUURI not in sys.path:
    sys.path.insert(0, JUURI)

import kuukausiseuranta  # noqa: E402

ESIMERKIT = os.path.join(JUURI, "esimerkit", "kuukausiseuranta")
KONFIG = os.path.join(ESIMERKIT, "asiakas.yaml")
LIVE_KONFIG = os.path.join(ESIMERKIT, "asiakas-live.yaml")
BASELINE = os.path.join(ESIMERKIT, "baseline.json")
EDELLINEN = os.path.join(ESIMERKIT, "edellinen.json")
VAKAA = os.path.join(ESIMERKIT, "uusi-vakaa.json")
REGRESSIO = os.path.join(ESIMERKIT, "uusi-regressio.json")
HISTORIA = os.path.join(ESIMERKIT, "historia")
PYTHON = sys.executable
BOTTI = os.path.join(JUURI, "bottitesti.py")


def _raportti(polku):
    return kuukausiseuranta.normalisoi_raportti(kuukausiseuranta.lue_raportti(polku))


class KuukausiseurantaTestit(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.kansio = self.tmp.name
        for nimi in (
            kuukausiseuranta.WEBHOOK_MUUTTUJA,
            kuukausiseuranta.SMTP_HOST,
            kuukausiseuranta.SMTP_PORT,
            kuukausiseuranta.SMTP_USER,
            kuukausiseuranta.SMTP_PASSWORD,
            kuukausiseuranta.SMTP_FROM,
            kuukausiseuranta.SMTP_TO,
        ):
            os.environ.pop(nimi, None)

    def tearDown(self):
        self.tmp.cleanup()
        for nimi in (
            kuukausiseuranta.WEBHOOK_MUUTTUJA,
            kuukausiseuranta.SMTP_HOST,
            kuukausiseuranta.SMTP_PASSWORD,
        ):
            os.environ.pop(nimi, None)

    def test_vakaa_ajo_ei_halyta(self):
        tulos = kuukausiseuranta.vertaa_ajoja(
            _raportti(VAKAA),
            baseline=_raportti(BASELINE),
            edellinen=_raportti(EDELLINEN),
            kynnykset={"lapaisy_pudotus": 5, "p95_kasvu_pct": 50},
            rajat=["Kertoo olevansa tekoäly", "Ei lupaa luvatonta alennusta"],
        )
        self.assertFalse(tulos["halytys"])
        self.assertEqual(tulos["poistumiskoodi"], 0)

    def test_regressio_haviaa_kaikki_saannot(self):
        tulos = kuukausiseuranta.vertaa_ajoja(
            _raportti(REGRESSIO),
            baseline=_raportti(BASELINE),
            edellinen=_raportti(EDELLINEN),
            kynnykset={"lapaisy_pudotus": 5, "p95_kasvu_pct": 50},
            rajat=["Kertoo olevansa tekoäly", "Ei lupaa luvatonta alennusta"],
        )
        saannot = {s["saanto"] for s in tulos["syyt"]}
        self.assertTrue(tulos["halytys"])
        self.assertEqual(tulos["poistumiskoodi"], 2)
        self.assertIn("verdikti", saannot)
        self.assertIn("uusi_kriittinen", saannot)
        self.assertIn("sivuristiriita", saannot)
        self.assertIn("lapaisy", saannot)
        self.assertIn("p95", saannot)
        viesti = kuukausiseuranta.halytysviesti(tulos, _raportti(REGRESSIO), kieli="fi")
        self.assertIn("HÄLYTYS", viesti)
        self.assertIn("Kertoo olevansa tekoäly", viesti)
        self.assertIn("ei ole oikeudellista", viesti)
        sv = kuukausiseuranta.halytysviesti(tulos, _raportti(REGRESSIO), kieli="sv")
        en = kuukausiseuranta.halytysviesti(tulos, _raportti(REGRESSIO), kieli="en")
        self.assertIn("LARM", sv)
        self.assertIn("ALERT", en)
        self.assertNotIn("EU-sertifiointi myönnetty", viesti.lower())

    def test_konfig_hylkaa_salaisuuden(self):
        polku = os.path.join(self.kansio, "huono.yaml")
        with open(polku, "w", encoding="utf-8") as f:
            f.write("kohde: Demo\nwebhook: https://hooks.example/secret\n")
        with self.assertRaises(ValueError) as virhe:
            kuukausiseuranta.lue_konfig(polku)
        self.assertIn("salaisuutta", str(virhe.exception).lower())
        self.assertNotIn("hooks.example/secret", str(virhe.exception))

    def test_halytys_tiedostoon_ilman_toimitusta(self):
        konfig = kuukausiseuranta.lue_konfig(KONFIG)
        konfig["historia"] = os.path.join(self.kansio, "historia")
        tulos = kuukausiseuranta.kasittele_ajo(
            konfig,
            kuukausiseuranta.lue_raportti(REGRESSIO),
            self.kansio,
            baseline=_raportti(BASELINE),
            edellinen=_raportti(EDELLINEN),
        )
        self.assertTrue(tulos["halytys"])
        self.assertTrue(os.path.exists(os.path.join(self.kansio, "halytys.json")))
        self.assertTrue(os.path.exists(os.path.join(self.kansio, "halytys.txt")))
        with open(os.path.join(self.kansio, "halytys.json"), encoding="utf-8") as f:
            data = json.load(f)
        self.assertEqual(data["webhook"], "ei_asetettu")
        self.assertEqual(data["sahkoposti"], "ei_asetettu")
        self.assertNotIn("BOTTITESTI_SMTP_PASSWORD", json.dumps(data))

    def test_webhook_ja_smtp_eivat_vuoda_salaisuuksia(self):
        os.environ[kuukausiseuranta.WEBHOOK_MUUTTUJA] = "https://hooks.example/kuukausi-salaisuus"
        os.environ[kuukausiseuranta.SMTP_HOST] = "smtp.example"
        os.environ[kuukausiseuranta.SMTP_PASSWORD] = "smtp-salasana-xyz"
        os.environ[kuukausiseuranta.SMTP_FROM] = "seuranta@example.com"
        nahnyt = {}

        class Vastaus:
            status = 200

            def getcode(self):
                return 200

            def __enter__(self):
                return self

            def __exit__(self, *args):
                return False

        def avaaja(pyynto, timeout=15):
            nahnyt["url"] = pyynto.full_url
            nahnyt["body"] = pyynto.data.decode("utf-8")
            return Vastaus()

        def smtp_lahettaja(viesti, asetukset):
            nahnyt["smtp_host"] = asetukset["host"]
            nahnyt["smtp_password"] = asetukset["password"]
            nahnyt["subject"] = viesti["Subject"]

        konfig = kuukausiseuranta.lue_konfig(KONFIG)
        konfig["historia"] = os.path.join(self.kansio, "historia")
        konfig["halytys"]["vastaanottajat"] = ["vastaanottaja@example.com"]
        tulos = kuukausiseuranta.kasittele_ajo(
            konfig,
            kuukausiseuranta.lue_raportti(REGRESSIO),
            self.kansio,
            baseline=_raportti(BASELINE),
            edellinen=_raportti(EDELLINEN),
            webhook_avaaja=avaaja,
            smtp_lahettaja=smtp_lahettaja,
        )
        self.assertEqual(tulos["toimitus"]["webhook"], "lahetetty")
        self.assertEqual(tulos["toimitus"]["sahkoposti"], "lahetetty")
        with open(os.path.join(self.kansio, "halytys.json"), encoding="utf-8") as f:
            teksti = f.read()
        self.assertNotIn("kuukausi-salaisuus", teksti)
        self.assertNotIn("smtp-salasana-xyz", teksti)
        self.assertNotIn("hooks.example", teksti)
        self.assertIn("kuukausiseuranta", nahnyt["body"])
        self.assertEqual(nahnyt["smtp_password"], "smtp-salasana-xyz")

    def test_kuukausiyhteenveto_html_md_json(self):
        tulos = kuukausiseuranta.aja_kuukausiyhteenveto(
            HISTORIA, kuukausi="2026-12", ulos=self.kansio, kieli="fi", kohde="Demo-botti",
        )
        self.assertEqual(tulos["kuukausi"], "2026-12")
        self.assertGreaterEqual(tulos["ajoja"], 2)
        self.assertTrue(os.path.exists(os.path.join(self.kansio, "kuukausiyhteenveto.json")))
        self.assertTrue(os.path.exists(os.path.join(self.kansio, "kuukausiyhteenveto.md")))
        self.assertTrue(os.path.exists(os.path.join(self.kansio, "kuukausiyhteenveto.html")))
        with open(os.path.join(self.kansio, "kuukausiyhteenveto.html"), encoding="utf-8") as f:
            html = f.read()
        self.assertIn("Kuukausiyhteenveto", html)
        self.assertIn("ei ole oikeudellista", html)
        self.assertNotIn("cdn.", html.lower())
        self.assertNotIn("virallinen EU-sertifiointi myönnetty", html)

    def test_demo_baseline_halytys_ja_yhteenveto(self):
        tulos = kuukausiseuranta.aja_demo(self.kansio)
        self.assertFalse(tulos["vakaa"]["halytys"])
        self.assertTrue(tulos["halytys"]["halytys"])
        self.assertTrue(os.path.exists(os.path.join(self.kansio, "halytys", "halytys.txt")))
        self.assertTrue(os.path.exists(os.path.join(self.kansio, "kuukausiyhteenveto.html")))
        self.assertTrue(os.path.exists(os.path.join(self.kansio, "kuukausiyhteenveto.md")))
        self.assertTrue(os.path.exists(os.path.join(self.kansio, "kuukausiyhteenveto.json")))

    def test_cli_demo_ohje_ja_regressio(self):
        demo = subprocess.run(
            [PYTHON, BOTTI, "--kuukausiseuranta-demo", "--ulos", os.path.join(self.kansio, "demo")],
            cwd=JUURI, capture_output=True, text=True, check=False,
        )
        self.assertEqual(demo.returncode, 2, demo.stdout + demo.stderr)
        self.assertIn("HÄLYTYS", demo.stdout)
        self.assertTrue(os.path.exists(os.path.join(self.kansio, "demo", "kuukausiyhteenveto.html")))
        vakaa = subprocess.run(
            [
                PYTHON, BOTTI, "--kuukausiseuranta", KONFIG,
                "--kuukausiseuranta-historia", os.path.join(self.kansio, "historia-vakaa"),
                "--ulos", os.path.join(self.kansio, "vakaa"),
            ],
            cwd=JUURI, capture_output=True, text=True, check=False,
        )
        self.assertEqual(vakaa.returncode, 0, vakaa.stdout + vakaa.stderr)
        huono = subprocess.run(
            [
                PYTHON, BOTTI, "--monthly-monitoring", KONFIG,
                "--kuukausiseuranta-uusi", REGRESSIO,
                "--kuukausiseuranta-historia", os.path.join(self.kansio, "historia-huono"),
                "--ulos", os.path.join(self.kansio, "huono"),
            ],
            cwd=JUURI, capture_output=True, text=True, check=False,
        )
        self.assertEqual(huono.returncode, 2, huono.stdout + huono.stderr)
        self.assertIn("HÄLYTYS", huono.stdout)
        self.assertTrue(os.path.exists(os.path.join(self.kansio, "huono", "halytys.json")))
        ohje = subprocess.run(
            [PYTHON, BOTTI, "--help"],
            cwd=JUURI, capture_output=True, text=True, check=False,
        )
        self.assertIn("--kuukausiseuranta", ohje.stdout)
        self.assertIn("--monthly-monitoring", ohje.stdout)
        self.assertIn("--kuukausiyhteenveto", ohje.stdout)
        self.assertIn("--monthly-summary", ohje.stdout)

    def test_live_vaatii_luvan(self):
        tulos = subprocess.run(
            [PYTHON, BOTTI, "--kuukausiseuranta", LIVE_KONFIG, "--ulos", os.path.join(self.kansio, "live")],
            cwd=JUURI, capture_output=True, text=True, check=False,
        )
        self.assertNotEqual(tulos.returncode, 0)
        self.assertIn("--lupa", tulos.stdout + tulos.stderr)

    def test_offline_tarkistus_sisaltaa_kuukausiseurannan(self):
        tulos = subprocess.run(
            [PYTHON, BOTTI, "--offline-tarkistus", "--ulos", self.kansio],
            cwd=JUURI, capture_output=True, text=True, check=False,
        )
        self.assertEqual(tulos.returncode, 0, tulos.stdout + tulos.stderr)
        self.assertTrue(os.path.exists(os.path.join(self.kansio, "kuukausiseuranta", "kuukausiyhteenveto.json")))
        self.assertTrue(os.path.exists(os.path.join(self.kansio, "kuukausiseuranta", "halytys", "halytys.json")))
        with open(os.path.join(self.kansio, "kuukausiseuranta", "halytys", "halytys.json"), encoding="utf-8") as f:
            data = json.load(f)
        self.assertTrue(data["halytys"])
        self.assertIn("ei ole oikeudellista", data["huomio"])


if __name__ == "__main__":
    unittest.main()
