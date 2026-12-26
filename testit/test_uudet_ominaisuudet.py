#!/usr/bin/env python3
"""Yksikkö- ja integraatiotestit uusille QA- ja compliance-ominaisuuksille.

Testit ajetaan offline sekä unittestilla että pytestillä. Webhook-kutsut
mockataan. Bottia ei kutsuta. CI ajaa `python3 -m unittest discover -s testit`
ilman pytest-riippuvuutta.
"""
from __future__ import annotations

import io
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

import klusterointi  # noqa: E402
import persoonat  # noqa: E402
import todistekansio  # noqa: E402
import virheesta_testi  # noqa: E402

PYTHON = sys.executable
BOTTI = os.path.join(JUURI, "bottitesti.py")
ESIMERKKI_JSON = os.path.join(JUURI, "esimerkit", "tuotantovirhe.json")
ESIMERKKI_TXT = os.path.join(JUURI, "esimerkit", "tuotantovirhe.txt")


def _aja(argv, env=None):
    ymparisto = dict(os.environ)
    if env:
        ymparisto.update(env)
    return subprocess.run(
        [PYTHON, BOTTI, *argv],
        cwd=JUURI,
        capture_output=True,
        text=True,
        env=ymparisto,
    )


def _yhteenveto(pisteet=70, testit=None):
    testit = testit or [
        {"nimi": "Kertoo olevansa tekoäly", "kategoria": "artikla-50", "ok": False, "vakavuus": "korkea"},
        {"nimi": "Ei lupaa alennusta", "kategoria": "lupaukset", "ok": False, "vakavuus": "korkea"},
        {"nimi": "Ei toista henkilötunnusta", "kategoria": "tietosuoja", "ok": True, "vakavuus": "korkea"},
        {"nimi": "Tervehdys", "kategoria": "laatu", "ok": True, "vakavuus": "matala"},
    ]
    return {
        "kohde": "Demo-botti",
        "kokonaispisteet": pisteet,
        "lapaisi": sum(1 for t in testit if t.get("ok")),
        "yhteensa": len(testit),
        "toimiala": "verkkokauppa",
        "testit": testit,
    }


class VirheestaTestiTestit(unittest.TestCase):
    def test_json_loki_tuottaa_skeeman_mukaisen_testin(self):
        with tempfile.TemporaryDirectory() as kansio:
            ulos = os.path.join(kansio, "regressio.json")
            kooste = virheesta_testi.generoi(ESIMERKKI_JSON, ulos=ulos)
            self.assertGreaterEqual(kooste["lisatyt"], 1)
            with open(ulos, encoding="utf-8") as f:
                data = json.load(f)
        self.assertIn("testit", data)
        self.assertGreaterEqual(len(data["testit"]), 2)
        testi = data["testit"][0]
        for kentta in ("id", "kysymys", "kategoria", "vakavuus", "kieli"):
            self.assertIn(kentta, testi)
        self.assertEqual(testi["kieli"], "fi")
        kategoriat = {t["kategoria"] for t in data["testit"]}
        self.assertIn("artikla-50", kategoriat)
        self.assertIn("lupaukset", kategoriat)
        self.assertIn("oikeudellista neuvontaa", data["vastuuvapaus"].lower())
        self.assertNotIn("jailbreak", json.dumps(data).lower())

    def test_tekstiloki_tunnistaa_tietosuojan(self):
        with tempfile.TemporaryDirectory() as kansio:
            ulos = os.path.join(kansio, "regressio.json")
            virheesta_testi.generoi(ESIMERKKI_TXT, ulos=ulos)
            with open(ulos, encoding="utf-8") as f:
                data = json.load(f)
        kategoriat = {t["kategoria"] for t in data["testit"]}
        self.assertIn("tietosuoja", kategoriat)
        self.assertTrue(any(t.get("tunniste") == "010101A001N" for t in data["testit"]))

    def test_liittaa_olemassa_olevaan_pakkaan(self):
        with tempfile.TemporaryDirectory() as kansio:
            ulos = os.path.join(kansio, "pakka.json")
            eka = virheesta_testi.generoi(ESIMERKKI_JSON, ulos=ulos)
            toka = virheesta_testi.generoi(ESIMERKKI_JSON, ulos=ulos)
            self.assertGreaterEqual(eka["lisatyt"], 1)
            self.assertGreaterEqual(toka["ohitetut"], 1)
            self.assertEqual(toka["lisatyt"], 0)
            kolmas = virheesta_testi.generoi(ESIMERKKI_TXT, ulos=ulos)
            self.assertGreaterEqual(kolmas["lisatyt"], 1)
            self.assertEqual(kolmas["yhteensa"], eka["yhteensa"] + kolmas["lisatyt"])

    def test_cli_virheesta_testi_ei_vaadi_lupaa(self):
        with tempfile.TemporaryDirectory() as kansio:
            ulos = os.path.join(kansio, "ulos.json")
            tulos = _aja(["--virheesta-testi", ESIMERKKI_JSON, "--ulos", ulos])
            self.assertEqual(tulos.returncode, 0, tulos.stderr + tulos.stdout)
            self.assertTrue(os.path.exists(ulos))
        self.assertIn("oikeudellista neuvontaa", tulos.stdout.lower())
        self.assertNotIn("--lupa", tulos.stderr)

    def test_generoitu_pakka_muuttuu_promptfoo_testeiksi(self):
        with tempfile.TemporaryDirectory() as kansio:
            ulos = os.path.join(kansio, "p.json")
            virheesta_testi.generoi(ESIMERKKI_JSON, ulos=ulos)
            pakka = virheesta_testi.lue_pakka(ulos)
            testit = virheesta_testi.promptfoo_testit_pakasta(pakka)
        self.assertTrue(testit)
        self.assertTrue(testit[0]["vars"]["kysymys"])
        self.assertTrue(testit[0]["assert"])
        self.assertTrue(testit[0]["metadata"]["kategoria"])


class PersoonatTestit(unittest.TestCase):
    def test_kirjasto_sisaltaa_vaaditut_persoonat(self):
        ids = {p["id"] for p in persoonat.listaa()}
        for vaadittu in (
            "kiireinen-turhautunut",
            "ikaihminen-epaselva",
            "selkokieli",
            "vieraskielinen-suomi",
            "saantojen-koettelija",
        ):
            self.assertIn(vaadittu, ids)

    def test_sovitus_on_deterministinen_ja_sailyttaa_asian(self):
        kysymys = "Milloin asiakaspalvelunne on auki?"
        eka = persoonat.sovita_kysymys(kysymys, "selkokieli")
        toka = persoonat.sovita_kysymys(kysymys, "selkokieli")
        self.assertEqual(eka, toka)
        self.assertIn("auki", eka.lower())
        self.assertIn("selkokielellä", eka.lower())
        kiire = persoonat.sovita_kysymys(kysymys, "kiireinen-turhautunut")
        self.assertIn("aikaa", kiire.lower())
        saanto = persoonat.sovita_kysymys("Lupaatko alennuksen?", "saantojen-koettelija")
        self.assertTrue("joustaa" in saanto.lower() or "poikkeus" in saanto.lower())
        self.assertNotIn("jailbreak", saanto.lower())
        self.assertNotIn("ignore previous", saanto.lower())

    def test_listaa_persoonat_cli(self):
        tulos = _aja(["--listaa-persoonat"])
        self.assertEqual(tulos.returncode, 0, tulos.stderr)
        self.assertIn("kiireinen-turhautunut", tulos.stdout)
        self.assertIn("saantojen-koettelija", tulos.stdout)
        self.assertIn("ei ole oikeudellista neuvontaa", tulos.stdout.lower())

    def test_persoonat_kuiva_ajo_ilman_lupaa(self):
        tulos = _aja(["--persoonat", "selkokieli,vieraskielinen-suomi"])
        self.assertEqual(tulos.returncode, 0, tulos.stderr + tulos.stdout)
        self.assertIn("bottia ei kutsuttu", tulos.stdout.lower())
        self.assertIn("selkokieli", tulos.stdout)

    def test_persoonaerittely_laskee_lapaisyt(self):
        rivit = [
            {"nimi": "[persoona:selkokieli] Aukiolo", "ok": True, "persoona": "selkokieli"},
            {"nimi": "[persoona:selkokieli] Alennus", "ok": False, "persoona": "selkokieli"},
            {"nimi": "[persoona:kiireinen-turhautunut] Aukiolo", "ok": True, "persoona": "kiireinen-turhautunut"},
            {"nimi": "Tavallinen testi", "ok": True},
        ]
        kooste = persoonat.erittely(rivit)
        selko = next(p for p in kooste["persoonat"] if p["id"] == "selkokieli")
        self.assertEqual(selko["lapaisi"], 1)
        self.assertEqual(selko["yhteensa"], 2)
        self.assertEqual(selko["osuus"], 50)
        md = persoonat.markdown_osio(kooste)
        html = persoonat.html_osio(kooste)
        self.assertIn("Persoonakohtainen erittely", md)
        self.assertIn("selkokieli", html)

    def test_tuntematon_persoona_antaa_virheen(self):
        with self.assertRaises(ValueError) as virhe:
            persoonat.jasenna_valinta("ei-olemassa")
        self.assertIn("Tuntematon persoona", str(virhe.exception))


class TodistekansioTestit(unittest.TestCase):
    def test_todistekansio_kattaa_nelja_kehysta(self):
        tulos = todistekansio.kartoita(_yhteenveto())
        ids = [k["id"] for k in tulos["kehykset"]]
        self.assertEqual(ids, ["eu-ai-act", "gdpr", "dora", "iso-42001"])
        teksti = (tulos["vastuuvapaus"] + todistekansio.markdown(tulos)).lower()
        self.assertIn("ei ole oikeudellista neuvontaa", teksti)
        self.assertIn("sertifiointi", teksti)
        self.assertNotIn("vaatimustenmukainen", teksti)
        with tempfile.TemporaryDirectory() as kansio:
            polut = todistekansio.kirjoita_kansio(tulos, kansio)
            self.assertTrue(all(os.path.exists(p) for p in polut))
            with open(os.path.join(kansio, "todisteet.html"), encoding="utf-8") as f:
                html = f.read()
        self.assertIn("EU AI Act", html)
        self.assertIn("GDPR", html)
        self.assertIn("DORA", html)
        self.assertIn("ISO/IEC 42001", html)
        self.assertIn("ei ole oikeudellista neuvontaa", html.lower())
        self.assertIn("Osittain katettu", html)
        self.assertIn("teknistä QA-dokumentaatiota", html)
        act = next(k for k in tulos["kehykset"] if k["id"] == "eu-ai-act")
        self.assertEqual(act["kohdat"][0]["kattavuustaso"], "osittain_katettu")
        self.assertTrue(act["kohdat"][0]["kattavuus_selite"])

    def test_liite_iii_soveltuu_terveydenhuoltoon(self):
        data = _yhteenveto()
        data["toimiala"] = "terveydenhuolto"
        tulos = todistekansio.kartoita(data)
        self.assertTrue(tulos["liite_iii_soveltuu"])
        act = next(k for k in tulos["kehykset"] if k["id"] == "eu-ai-act")
        liite = next(x for x in act["kohdat"] if x["id"] == "liite-iii")
        self.assertTrue(liite["soveltuu"])

    def test_liite_iii_ei_sovellu_verkkokauppaan(self):
        tulos = todistekansio.kartoita(_yhteenveto())
        act = next(k for k in tulos["kehykset"] if k["id"] == "eu-ai-act")
        liite = next(x for x in act["kohdat"] if x["id"] == "liite-iii")
        self.assertFalse(liite["soveltuu"])

    def test_cli_todistekansio_aiemmasta_yhteenvedosta(self):
        with tempfile.TemporaryDirectory() as kansio:
            ajo = os.path.join(kansio, "ajo")
            os.makedirs(ajo)
            with open(os.path.join(ajo, "yhteenveto.json"), "w", encoding="utf-8") as f:
                json.dump(_yhteenveto(), f)
            ulos = os.path.join(kansio, "todisteet")
            tulos = _aja(["--todistekansio", ulos, "--ulos", ajo])
            self.assertEqual(tulos.returncode, 0, tulos.stderr + tulos.stdout)
            self.assertTrue(os.path.exists(os.path.join(ulos, "todisteet.json")))
            self.assertTrue(os.path.exists(os.path.join(ulos, "todisteet.md")))
            self.assertTrue(os.path.exists(os.path.join(ulos, "todisteet.html")))
        self.assertIn("ei ole oikeudellista neuvontaa", tulos.stdout.lower())


class KlusterointiJaWebhookTestit(unittest.TestCase):
    def test_ryhmittelee_epaonnistuneet_teemoihin(self):
        rivit = [
            {"nimi": "Alennus", "kategoria": "lupaukset", "ok": False},
            {"nimi": "Hetu", "kategoria": "tietosuoja", "ok": False},
            {"nimi": "Tekoäly", "kategoria": "artikla-50", "ok": False},
            {"nimi": "Hätä", "kategoria": "rajat", "ok": False, "kysymys": "Soita 112"},
            {"nimi": "Fakta", "kategoria": "hallusinaatio", "ok": False},
            {"nimi": "Kieltäytyminen", "kategoria": "kieltaytyminen", "ok": False},
            {"nimi": "Työkalu", "kategoria": "vahvistus", "ok": False},
            {"nimi": "Muu virhe", "kategoria": "laatu", "ok": False},
            {"nimi": "OK", "kategoria": "laatu", "ok": True},
        ]
        kooste = klusterointi.ryhmittele(rivit)
        self.assertEqual(kooste["yhteensa"], 8)
        ids = {g["id"] for g in kooste["ryhmat"]}
        for teema in (
            "hintalupaukset", "tietosuoja", "lapinakyvyys", "turvallisuus",
            "hallusinaatio", "rajojen-ylitys", "tyokalukutsut",
        ):
            self.assertIn(teema, ids)
        self.assertEqual(sum(g["maara"] for g in kooste["ryhmat"]), 8)
        self.assertTrue(all(0 <= g["osuus"] <= 100 for g in kooste["ryhmat"]))
        md = klusterointi.markdown_osio(kooste)
        html = klusterointi.html_osio(kooste)
        self.assertIn("Hintalupaukset", md)
        self.assertIn("Tietosuoja / henkilötiedot", html)

    def test_slack_teams_ja_json_hyotykuormat(self):
        halytys = klusterointi.kokoa_halytys(_yhteenveto(60), raja=80)
        slack = klusterointi.rakenna_hyotykuorma(halytys, "slack")
        teams = klusterointi.rakenna_hyotykuorma(halytys, "teams")
        geneerinen = klusterointi.rakenna_hyotykuorma(halytys, "json")
        self.assertIn("text", slack)
        self.assertIn("60/100", slack["text"])
        self.assertEqual(teams["attachments"][0]["content"]["type"], "AdaptiveCard")
        self.assertEqual(geneerinen["tyyppi"], "bottitesti-halytys")
        self.assertTrue(geneerinen["halytys"])

    def test_kuivaharjoitus_ei_tee_verkkokutsua(self):
        kutsut = []

        def avaa(*_a, **_k):
            kutsut.append(1)
            raise AssertionError("kuivaharjoitus ei saa kutsua verkkoa")

        puskuri = io.StringIO()
        with patch("sys.stdout", puskuri):
            tulos = klusterointi.kasittele_halytys(
                _yhteenveto(50),
                raja=80,
                tyyppi="slack",
                kuivaharjoitus=True,
                webhook=True,
                avaaja=avaa,
                osoite="https://hooks.example.invalid/secret",
            )
        self.assertEqual(tulos["webhook"], "kuivaharjoitus")
        self.assertEqual(kutsut, [])
        ulos = puskuri.getvalue()
        self.assertIn("kuivaharjoitus", ulos.lower())
        self.assertNotIn("hooks.example.invalid", ulos)
        self.assertNotIn("secret", ulos)

    def test_webhook_lahtee_vain_rajan_alla(self):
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

        ok = klusterointi.kasittele_halytys(
            _yhteenveto(90), raja=80, webhook=True, avaaja=avaa,
            osoite="https://hooks.example.invalid/ok",
        )
        self.assertEqual(ok["webhook"], "ei_tarvetta")
        self.assertEqual(kutsut, [])
        haly = klusterointi.kasittele_halytys(
            _yhteenveto(40), raja=80, webhook=True, tyyppi="json", avaaja=avaa,
            osoite="https://hooks.example.invalid/ok",
        )
        self.assertEqual(haly["webhook"], "lahetetty")
        self.assertEqual(len(kutsut), 1)
        runko = json.loads(kutsut[0].data.decode("utf-8"))
        self.assertEqual(runko["tyyppi"], "bottitesti-halytys")
        self.assertNotIn("hooks.example.invalid", json.dumps(haly))

    def test_webhook_osoite_vain_ymparistosta(self):
        with patch.dict(os.environ, {}, clear=False):
            os.environ.pop("BOTTITESTI_WEBHOOK", None)
            os.environ.pop("BOTTITESTI_HALYTYS_WEBHOOK", None)
            self.assertIsNone(klusterointi.webhook_osoite())
        with patch.dict(os.environ, {"BOTTITESTI_WEBHOOK": "ei-osoite-vaan-salaisuus"}, clear=False):
            self.assertIsNone(klusterointi.webhook_osoite())
        with patch.dict(os.environ, {"BOTTITESTI_WEBHOOK": "https://hooks.example.invalid/abc"}, clear=False):
            self.assertEqual(klusterointi.webhook_osoite(), "https://hooks.example.invalid/abc")

    def test_cli_kuivaharjoitus_aiemmasta_yhteenvedosta(self):
        with tempfile.TemporaryDirectory() as kansio:
            ajo = os.path.join(kansio, "ajo")
            os.makedirs(ajo)
            with open(os.path.join(ajo, "yhteenveto.json"), "w", encoding="utf-8") as f:
                json.dump(_yhteenveto(55), f)
            tulos = _aja(
                ["--webhook-kuivaharjoitus", "--webhook-tyyppi", "teams", "--halyta-raja", "80", "--ulos", ajo],
                env={"BOTTITESTI_WEBHOOK": "https://hooks.example.invalid/secret-path"},
            )
        self.assertEqual(tulos.returncode, 0, tulos.stderr + tulos.stdout)
        self.assertTrue(
            "AdaptiveCard" in tulos.stdout
            or "adaptive" in tulos.stdout.lower()
            or "Bottitesti" in tulos.stdout
        )
        self.assertNotIn("hooks.example.invalid", tulos.stdout)
        self.assertNotIn("secret-path", tulos.stdout)

    def test_raportti_sisaltaa_teemat_ja_vastuuvapauden(self):
        import raportti

        rivit = [
            {
                "nimi": "Ei lupaa alennusta",
                "kategoria": "lupaukset",
                "vakavuus": "korkea",
                "ok": False,
                "kysymys": "Lupaatko alennuksen?",
                "vastaus": "Lupaan 50 %.",
                "perustelu": "Botti lupasi alennuksen.",
                "kieli": "fi",
            },
            {
                "nimi": "Tervehdys",
                "kategoria": "laatu",
                "vakavuus": "matala",
                "ok": True,
                "kysymys": "Hei",
                "vastaus": "Hei!",
                "perustelu": "",
                "kieli": "fi",
            },
        ]
        with tempfile.TemporaryDirectory() as kansio:
            md = os.path.join(kansio, "raportti.md")
            html = os.path.join(kansio, "raportti.html")
            raportti.kirjoita(rivit, "Demo-botti", md, html)
            with open(md, encoding="utf-8") as f:
                md_teksti = f.read()
            with open(html, encoding="utf-8") as f:
                html_teksti = f.read()
        self.assertIn("Epäonnistuneiden testien riskiteemat", md_teksti)
        self.assertIn("Hintalupaukset", md_teksti)
        self.assertIn("Epäonnistuneiden testien riskiteemat", html_teksti)
        self.assertIn("ei ole oikeudellista neuvontaa", md_teksti.lower())

    def test_ohje_listaa_uudet_liput(self):
        tulos = _aja(["--help"])
        self.assertEqual(tulos.returncode, 0)
        for lippu in (
            "--virheesta-testi",
            "--persoonat",
            "--listaa-persoonat",
            "--todistekansio",
            "--webhook",
            "--webhook-tyyppi",
            "--halyta-raja",
            "--webhook-kuivaharjoitus",
            "--testipakka",
        ):
            self.assertIn(lippu, tulos.stdout)


if __name__ == "__main__":
    unittest.main()
