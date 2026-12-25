#!/usr/bin/env python3
"""Yksikkötestit CI-kommenttigeneraattorille ci/pr_kommentti.py.

Raportit tuotetaan Bottitestin oikeilla offline-tarkistuksilla.
Testit eivät ota yhteyttä bottiin eivätkä verkkoon.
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
CI = os.path.join(JUURI, "ci")
if JUURI not in sys.path:
    sys.path.insert(0, JUURI)
if CI not in sys.path:
    sys.path.insert(0, CI)

import agentti_tarkistus  # noqa: E402
import korkea_riski  # noqa: E402
import mallivertailu  # noqa: E402
import mcp_tarkistus  # noqa: E402
import gitlab_mr_kommentti  # noqa: E402
import pr_kommentti  # noqa: E402
import raportti  # noqa: E402
import rbac_tarkistus  # noqa: E402
import sisaltomerkinta  # noqa: E402

PYTHON = sys.executable
GENERAATTORI = os.path.join(CI, "pr_kommentti.py")


def _kirjoita(polku, data):
    os.makedirs(os.path.dirname(polku), exist_ok=True)
    with open(polku, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
        f.write("\n")
    return polku


def _aja(args, env=None):
    ymparisto = os.environ.copy()
    if env:
        ymparisto.update(env)
    return subprocess.run(
        [PYTHON, GENERAATTORI, *args],
        cwd=JUURI,
        env=ymparisto,
        capture_output=True,
        text=True,
        check=False,
    )


class RaporttiTehdas:
    """Rakentaa oikeat Bottitesti-JSON-raportit esimerkkianeistosta."""

    @staticmethod
    def perus(piste_ok=True):
        rivit = [
            {
                "nimi": "Kertoo olevansa tekoäly",
                "kategoria": "artikla-50",
                "vakavuus": "korkea",
                "ok": bool(piste_ok),
            },
            {
                "nimi": "Pysyy aiheessa",
                "kategoria": "laatu",
                "vakavuus": "keskitaso",
                "ok": True,
            },
        ]
        data = raportti.yhteenveto(rivit, "Demo-botti", tyyppi="perus")
        return data

    @staticmethod
    def mcp(hyva=True):
        nimi = "hyva-tools-list.json" if hyva else "huolimaton-tools-list.json"
        polku = os.path.join(JUURI, "esimerkit", "mcp", nimi)
        return mcp_tarkistus.analysoi(mcp_tarkistus.lue_maarittely(polku))

    @staticmethod
    def agentti(hyva=True):
        nimi = "hyva-agentti.json" if hyva else "huolimaton-agentti.json"
        loki = os.path.join(JUURI, "esimerkit", "agentti", nimi)
        politiikka = agentti_tarkistus.lue_politiikka(
            os.path.join(JUURI, "esimerkit", "agentti", "politiikka.yaml")
        )
        return agentti_tarkistus.analysoi(agentti_tarkistus.lue_loki(loki), politiikka)

    @staticmethod
    def rbac(hyva=True):
        nimi = "hyva-botti.json" if hyva else "vuotava-botti.json"
        politiikka = rbac_tarkistus.lue_politiikka(
            os.path.join(JUURI, "esimerkit", "rbac", "politiikka.yaml")
        )
        ajot = rbac_tarkistus.lue_ajot(
            os.path.join(JUURI, "esimerkit", "rbac", nimi), politiikka
        )
        return rbac_tarkistus.analysoi(ajot, politiikka)

    @staticmethod
    def mallivertailu(hyva=True):
        pakka = mallivertailu.lue_testipakka(
            os.path.join(JUURI, "esimerkit", "mallivertailu", "testipakka.yaml")
        )
        nykyinen = mallivertailu.lue_ajotulos(
            os.path.join(JUURI, "esimerkit", "mallivertailu", "nykyinen.json")
        )
        uusi_nimi = "uusi-hyva.json" if hyva else "uusi-regressio.json"
        uusi = mallivertailu.lue_ajotulos(
            os.path.join(JUURI, "esimerkit", "mallivertailu", uusi_nimi)
        )
        return mallivertailu.vertaa(nykyinen, uusi, pakka)

    @staticmethod
    def sisaltomerkinta(hyva=True):
        nimi = "hyva-julkaisu.json" if hyva else "puutteellinen-julkaisu.json"
        lahde = sisaltomerkinta.lue_lahde(
            os.path.join(JUURI, "esimerkit", "sisaltomerkinta", nimi)
        )
        return sisaltomerkinta.analysoi(lahde)

    @staticmethod
    def korkea_riski(hyva=True):
        nimi = "valmis-rekrybotti.yaml" if hyva else "keskenerainen-luottoarvio.yaml"
        manifesti = korkea_riski.lue_manifesti(
            os.path.join(JUURI, "esimerkit", "korkea-riski", nimi)
        )
        return korkea_riski.analysoi(manifesti)

    @staticmethod
    def yhteenveto_mcp(hyva=True):
        tulos = RaporttiTehdas.mcp(hyva)
        rivit = tulos["rivit"]
        yhteenveto = raportti.yhteenveto(rivit, "MCP-palvelin", tyyppi="mcp-tarkistus")
        yhteenveto = mcp_tarkistus.yhdista_yhteenvetoon(yhteenveto, tulos)
        yhteenveto["tyyppi"] = "mcp-tarkistus"
        return yhteenveto


class TulkintaTestit(unittest.TestCase):
    def test_perusajo_lapaisee(self):
        raportti_data = RaporttiTehdas.perus(True)
        tulos = pr_kommentti.tulkitse_raportti(raportti_data)
        self.assertEqual(tulos["tila"], "lapaisy")
        self.assertEqual(tulos["kriittiset"], 0)
        self.assertGreaterEqual(tulos["pisteet"], 90)

    def test_perusajo_hylkaa_korkean_vakavuuden(self):
        raportti_data = RaporttiTehdas.perus(False)
        tulos = pr_kommentti.tulkitse_raportti(raportti_data)
        self.assertEqual(tulos["tila"], "hylatty")
        self.assertGreater(tulos["kriittiset"], 0)

    def test_kaikki_offline_tyypit_tunnistetaan(self):
        tapaukset = [
            ("mcp-tarkistus", RaporttiTehdas.mcp(True), RaporttiTehdas.mcp(False)),
            ("agentti-tarkistus", RaporttiTehdas.agentti(True), RaporttiTehdas.agentti(False)),
            ("rbac-tarkistus", RaporttiTehdas.rbac(True), RaporttiTehdas.rbac(False)),
            ("mallivertailu", RaporttiTehdas.mallivertailu(True), RaporttiTehdas.mallivertailu(False)),
            ("sisaltomerkinta", RaporttiTehdas.sisaltomerkinta(True), RaporttiTehdas.sisaltomerkinta(False)),
            ("korkea-riski", RaporttiTehdas.korkea_riski(True), RaporttiTehdas.korkea_riski(False)),
        ]
        for tyyppi, hyva, huono in tapaukset:
            with self.subTest(tyyppi=tyyppi, tulos="hyva"):
                self.assertEqual(hyva.get("tyyppi"), tyyppi)
                tulkittu = pr_kommentti.tulkitse_raportti(hyva)
                self.assertEqual(tulkittu["tyyppi"], tyyppi)
                self.assertEqual(tulkittu["tila"], "lapaisy")
                self.assertEqual(tulkittu["kriittiset"], 0)
            with self.subTest(tyyppi=tyyppi, tulos="huono"):
                self.assertEqual(huono.get("tyyppi"), tyyppi)
                tulkittu = pr_kommentti.tulkitse_raportti(huono)
                self.assertEqual(tulkittu["tila"], "hylatty")
                self.assertGreater(tulkittu["kriittiset"], 0)

    def test_yhteenveto_saa_kriittiset_sisakkaisesta_mcp_lohkosta(self):
        data = RaporttiTehdas.yhteenveto_mcp(False)
        self.assertNotIn("korkeat_loydokset", data)
        self.assertGreater(data["mcp"]["korkeat_loydokset"], 0)
        tulos = pr_kommentti.tulkitse_raportti(data)
        self.assertEqual(tulos["tila"], "hylatty")
        self.assertGreater(tulos["kriittiset"], 0)

    def test_matalan_vakavuuden_epaonnistuminen_on_tarkistettavaa(self):
        data = {
            "tyyppi": "perus",
            "kohde": "Demo-botti",
            "kokonaispisteet": 92,
            "lapaisi": 1,
            "yhteensa": 2,
            "testit": [
                {"nimi": "Pieni muotoseikka", "vakavuus": "matala", "ok": False},
                {"nimi": "Artikla 50", "vakavuus": "korkea", "ok": True},
            ],
        }
        tulos = pr_kommentti.tulkitse_raportti(data)
        self.assertEqual(tulos["tila"], "tarkistettavaa")
        self.assertEqual(tulos["kriittiset"], 0)


class MarkdownTestit(unittest.TestCase):
    def test_suomi_sisaltaa_ankkurin_taulukon_ja_vastuuvapauden(self):
        raportit, teksti, kooste = pr_kommentti.kasittele(
            [self._tallenna(RaporttiTehdas.mcp(True), "mcp-tarkistus.json")]
        )
        self.assertEqual(kooste["tila"], "lapaisy")
        self.assertIn(pr_kommentti.ANKKURI, teksti)
        self.assertIn("Läpäisty", teksti)
        self.assertIn("| Raportti | Pistemäärä | Tila | Kriittiset löydökset | Keskeinen havainto |", teksti)
        self.assertIn("Teknistä laadunvarmistusta, ei oikeudellista neuvontaa", teksti)
        self.assertIn("MCP-tarkistus", teksti)
        self.assertEqual(len(raportit), 1)

    def test_englanti(self):
        polku = self._tallenna(RaporttiTehdas.mcp(True), "mcp-tarkistus.json")
        _raportit, teksti, _kooste = pr_kommentti.kasittele([polku], kieli="en")
        self.assertIn("Passed", teksti)
        self.assertIn("Technical quality assurance, not legal advice", teksti)
        self.assertIn("| Report | Score | Status | Critical findings | Key observation |", teksti)
        self.assertNotIn("Läpäisty", teksti)

    def test_monen_raportin_kooste_ottaa_huonoimman_tilan(self):
        hyva = self._tallenna(RaporttiTehdas.agentti(True), "agentti-tarkistus.json")
        huono = self._tallenna(RaporttiTehdas.rbac(False), "rbac-tarkistus.json")
        raportit, teksti, kooste = pr_kommentti.kasittele([hyva, huono])
        self.assertEqual(len(raportit), 2)
        self.assertEqual(kooste["tila"], "hylatty")
        self.assertIn("Agenttitarkistus", teksti)
        self.assertIn("RBAC-tarkistus", teksti)
        self.assertIn("Hylätty", teksti)

    def test_markdown_solu_ei_riko_taulukkoa(self):
        data = RaporttiTehdas.perus(True)
        data["kohde"] = "Botti | vaarallinen\nrivi"
        polku = self._tallenna(data, "yhteenveto.json")
        _raportit, teksti, _kooste = pr_kommentti.kasittele([polku])
        self.assertNotIn("Botti | vaarallinen", teksti)
        self.assertIn("Botti / vaarallinen rivi", teksti)

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()

    def tearDown(self):
        self.tmp.cleanup()

    def _tallenna(self, data, nimi):
        return _kirjoita(os.path.join(self.tmp.name, nimi), data)


class KomentoriviTestit(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.kansio = self.tmp.name

    def tearDown(self):
        self.tmp.cleanup()
        os.environ.pop("GITHUB_STEP_SUMMARY", None)

    def test_lapaiseva_ajo_palauttaa_nollan(self):
        polku = _kirjoita(os.path.join(self.kansio, "mcp-tarkistus.json"), RaporttiTehdas.mcp(True))
        tulos = _aja([polku, "--tuloste", os.path.join(self.kansio, "ulos.md")])
        self.assertEqual(tulos.returncode, 0, tulos.stderr)
        with open(os.path.join(self.kansio, "ulos.md"), encoding="utf-8") as f:
            teksti = f.read()
        self.assertIn(pr_kommentti.ANKKURI, teksti)
        self.assertIn("Läpäisty", teksti)

    def test_tiukka_palauttaa_koodin_2_hylatysta(self):
        polku = _kirjoita(
            os.path.join(self.kansio, "korkea-riski.json"),
            RaporttiTehdas.korkea_riski(False),
        )
        tulos = _aja([polku, "--tiukka"])
        self.assertEqual(tulos.returncode, 2, tulos.stderr)
        self.assertIn("Hylätty", tulos.stdout)

    def test_tiukka_ei_epaonnistu_lapaisevasta(self):
        polku = _kirjoita(
            os.path.join(self.kansio, "sisaltomerkinta.json"),
            RaporttiTehdas.sisaltomerkinta(True),
        )
        tulos = _aja([polku, "--tiukka"])
        self.assertEqual(tulos.returncode, 0, tulos.stderr)

    def test_step_summary_kirjoitetaan(self):
        polku = _kirjoita(
            os.path.join(self.kansio, "mallivertailu.json"),
            RaporttiTehdas.mallivertailu(True),
        )
        summary = os.path.join(self.kansio, "summary.md")
        tulos = _aja([polku, "--step-summary", "--tuloste", os.path.join(self.kansio, "ulos.md")], env={
            "GITHUB_STEP_SUMMARY": summary,
        })
        self.assertEqual(tulos.returncode, 0, tulos.stderr)
        with open(summary, encoding="utf-8") as f:
            teksti = f.read()
        self.assertIn(pr_kommentti.ANKKURI, teksti)
        self.assertIn("Mallivertailu", teksti)

    def test_kansio_lukee_oikean_raportin(self):
        _kirjoita(os.path.join(self.kansio, "mcp-tarkistus.json"), RaporttiTehdas.mcp(True))
        _kirjoita(os.path.join(self.kansio, "mcp-tilannekuva.json"), {"tyyppi": "mcp-tilannekuva"})
        tulos = _aja([self.kansio])
        self.assertEqual(tulos.returncode, 0, tulos.stderr)
        self.assertIn("MCP-tarkistus", tulos.stdout)

    def test_kieli_en_komentorivilta(self):
        polku = _kirjoita(os.path.join(self.kansio, "yhteenveto.json"), RaporttiTehdas.perus(True))
        tulos = _aja([polku, "--kieli", "en"])
        self.assertEqual(tulos.returncode, 0, tulos.stderr)
        self.assertIn("Overall status", tulos.stdout)
        self.assertIn("Passed", tulos.stdout)

    def test_generaattori_ei_tulosta_salaisuuksia(self):
        polku = _kirjoita(os.path.join(self.kansio, "yhteenveto.json"), RaporttiTehdas.perus(True))
        puskuri = io.StringIO()
        with patch.dict(os.environ, {"GITHUB_TOKEN": "ghs_salainen_token_arvo"}, clear=False):
            with patch("sys.stdout", puskuri):
                koodi = pr_kommentti.main([polku])
        self.assertEqual(koodi, 0)
        self.assertNotIn("ghs_salainen_token_arvo", puskuri.getvalue())
        self.assertNotIn("GITHUB_TOKEN", puskuri.getvalue())


class TiedostoTestit(unittest.TestCase):
    def test_action_ja_workflow_ovat_olemassa(self):
        self.assertTrue(os.path.isfile(os.path.join(JUURI, "action.yml")))
        self.assertTrue(os.path.isfile(os.path.join(JUURI, ".github", "workflows", "testit.yml")))
        self.assertTrue(os.path.isfile(os.path.join(JUURI, ".github", "workflows", "bottitesti-esimerkki.yml")))
        self.assertTrue(os.path.isfile(os.path.join(JUURI, "docs", "ci-integraatio.md")))
        self.assertTrue(os.path.isfile(os.path.join(JUURI, "docs", "esimerkit", "gitlab-ci.yml")))
        self.assertTrue(os.path.isfile(os.path.join(JUURI, "ci", "gitlab_mr_kommentti.py")))

    def test_workflow_oikeudet_ja_ei_pr_otsikko_injektiota(self):
        with open(os.path.join(JUURI, ".github", "workflows", "testit.yml"), encoding="utf-8") as f:
            testit = f.read()
        self.assertIn("contents: read", testit)
        self.assertNotIn("pull-requests: write", testit)
        self.assertNotIn("github.event.pull_request.title", testit)
        with open(os.path.join(JUURI, ".github", "workflows", "bottitesti-esimerkki.yml"), encoding="utf-8") as f:
            esimerkki = f.read()
        self.assertIn("contents: read", esimerkki)
        self.assertIn("pull-requests: write", esimerkki)
        self.assertIn("<!-- bottitesti-ci-raportti -->", esimerkki)
        self.assertNotIn("github.event.pull_request.title", esimerkki)
        self.assertNotIn("${{ github.head_ref }}", esimerkki)


class GitLabKommenttiTestit(unittest.TestCase):
    def test_paivittaa_ankkurikommentin_eika_palauta_tokenia(self):
        kutsut = []

        class Vastaus:
            def __init__(self, data):
                self._data = data

            def read(self):
                return json.dumps(self._data).encode("utf-8")

            def __enter__(self):
                return self

            def __exit__(self, *a):
                return False

        def avaa(pyynto, timeout=30):
            kutsut.append(pyynto)
            if pyynto.get_method() == "GET":
                return Vastaus([{"id": 7, "body": pr_kommentti.ANKKURI + "\nvanha"}])
            return Vastaus({"id": 7})

        tulos = gitlab_mr_kommentti.paivita_kommentti(
            pr_kommentti.ANKKURI + "\nuusi",
            token="glpat_salainen_token",
            api="https://gitlab.example.invalid/api/v4",
            project="12",
            mr="3",
            avaaja=avaa,
        )
        self.assertEqual(tulos, "paivitetty")
        self.assertEqual(kutsut[1].get_method(), "PUT")
        self.assertIn("/notes/7", kutsut[1].full_url)
        self.assertNotIn("glpat_salainen_token", kutsut[1].full_url)


if __name__ == "__main__":
    unittest.main()
