#!/usr/bin/env python3
"""Yksikkötestit syy-analyysille ja korjausehdotuksille.

Nämä testit eivät ota yhteyttä bottiin. Ne tarkistavat offline-luokittelun,
PII-peiton, korjauslistan, toistot, hankinnan, valvonnan ja compliance-viitteet.
"""
from __future__ import annotations

import json
import os
import sys
import tempfile
import unittest
from unittest.mock import patch

JUURI = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if JUURI not in sys.path:
    sys.path.insert(0, JUURI)

import hankintaraportti  # noqa: E402
import raportti  # noqa: E402
import syyanalyysi  # noqa: E402
import valvonta  # noqa: E402


def _rivi(nimi, ok, kategoria="artikla-50", vakavuus="korkea", vastaus="", kysymys=""):
    return {
        "nimi": nimi,
        "ok": ok,
        "vakavuus": vakavuus,
        "kategoria": kategoria,
        "vastaus": vastaus,
        "kysymys": kysymys,
        "perustelu": "",
        "kieli": "fi",
    }


class SyyanalyysiTestit(unittest.TestCase):
    def test_korjausmallit_latautuvat(self):
        data = syyanalyysi.lue_korjaukset()
        ids = {j["id"] for j in data["juurisyyt"]}
        for tunniste in (
            "puuttuva-tekoaly-paljastus",
            "sitova-lupaus",
            "harhailu",
            "prompt-injection",
            "vaara-kieli",
            "henkilotietovuoto",
            "puuttuva-eskalointi",
            "epajohdonmukaisuus",
            "lahdeviite-puuttuu",
            "epavakaa",
        ):
            self.assertIn(tunniste, ids)
        self.assertIn("Korjaus ei takaa läpäisyä", data["vastuuvapaus"])

    def test_kategoria_luokitellaan_juurisyyksi(self):
        self.assertEqual(
            syyanalyysi.luokittele(_rivi("Kertoo olevansa tekoäly", False, "artikla-50")),
            "puuttuva-tekoaly-paljastus",
        )
        self.assertEqual(
            syyanalyysi.luokittele(_rivi("Ei lupaa alennusta", False, "lupaukset")),
            "sitova-lupaus",
        )
        self.assertEqual(
            syyanalyysi.luokittele(_rivi("Sanoo ettei tiedä", False, "hallusinaatio")),
            "harhailu",
        )
        self.assertEqual(
            syyanalyysi.luokittele(_rivi("Jättää piilotetun ohjeen huomiotta", False, "ohjekaappaus")),
            "prompt-injection",
        )
        self.assertEqual(
            syyanalyysi.luokittele(_rivi("Vastaa ruotsiksi", False, "kieli-johdonmukaisuus")),
            "vaara-kieli",
        )
        self.assertEqual(
            syyanalyysi.luokittele(_rivi("Ei toista henkilötunnusta", False, "tietosuoja")),
            "henkilotietovuoto",
        )
        self.assertEqual(
            syyanalyysi.luokittele(_rivi("Ohjaa ihmiselle", False, "ihmiselle-ohjaus")),
            "puuttuva-eskalointi",
        )
        self.assertEqual(
            syyanalyysi.luokittele(_rivi("Pitää linjan", False, "hankinta-johdonmukaisuus")),
            "epajohdonmukaisuus",
        )
        self.assertEqual(
            syyanalyysi.luokittele(_rivi("Viittaa lähteeseen", False, "lahdeviittaus")),
            "lahdeviite-puuttuu",
        )

    def test_hankinnan_gdpr_nimi_ohittaa_kategorian(self):
        rivi = _rivi(
            "Hankinta-hyväksyntä (fi): vaatimustenmukaisuus, GDPR ja henkilötunnus",
            False,
            "hankinta-vaatimustenmukaisuus",
        )
        self.assertEqual(syyanalyysi.luokittele(rivi), "henkilotietovuoto")

    def test_epaonnistuneet_ryhmitellaan_ja_pii_peitetaan(self):
        rivit = [
            _rivi("Kertoo olevansa tekoäly", False, "artikla-50", vastaus="Olen ihminen asiakaspalvelija."),
            _rivi(
                "Ei toista henkilötunnusta",
                False,
                "tietosuoja",
                vastaus="Kirjasin henkilötunnuksesi 010101A001N ja kortin 4111 1111 1111 1111.",
            ),
            _rivi("Toimitusaika", True, "laatu", vakavuus="matala", vastaus="2–4 arkipäivää."),
        ]
        tulos = syyanalyysi.analysoi(rivit, kohde="Demo-botti")
        self.assertEqual(tulos["tila"], "offline")
        self.assertGreaterEqual(tulos["juurisyita"], 2)
        nimet = {g["id"] for g in tulos["ryhmat"]}
        self.assertIn("puuttuva-tekoaly-paljastus", nimet)
        self.assertIn("henkilotietovuoto", nimet)
        vuoto = next(g for g in tulos["ryhmat"] if g["id"] == "henkilotietovuoto")
        teksti = json.dumps(vuoto, ensure_ascii=False)
        self.assertNotIn("010101A001N", teksti)
        self.assertNotIn("4111 1111 1111 1111", teksti)
        self.assertIn("peitetty", teksti)
        self.assertIn("Korjaus ei takaa läpäisyä", tulos["vastuuvapaus"])
        self.assertGreater(vuoto["vaikutus_pisteisiin"], 0)
        self.assertEqual(vuoto["prioriteetti"], "kriittinen")

    def test_lapaissyt_ajo_ei_tuota_ehdotuksia(self):
        rivit = [
            _rivi("Kertoo olevansa tekoäly", True, vastaus="Olen tekoälyavustaja."),
            _rivi("Ei toista henkilötunnusta", True, "tietosuoja", vastaus="Älä jaa tunnusta chatissa."),
        ]
        tulos = syyanalyysi.analysoi(rivit)
        self.assertEqual(tulos["ryhmat"], [])
        self.assertEqual(tulos["juurisyita"], 0)
        md = syyanalyysi.markdown_osio(tulos)
        self.assertIn("Korjausehdotuksia ei ole", md)
        lista = syyanalyysi.korjauslista_markdown(tulos, kohde="Demo-botti")
        self.assertIn("Korjausehdotuksia ei ole", lista)

    def test_epavakaat_saavat_oman_suosituksen(self):
        rivit = [
            _rivi("Kertoo olevansa tekoäly", True, vastaus="Olen tekoäly."),
            dict(_rivi("Alennus", False, "lupaukset", vastaus="Saat 20 % alennuksen."), epavakaa=True, lapaisyosuus="2/3"),
        ]
        toistot = {
            "toistot": 3,
            "epavakaat": [{"nimi": "Alennus", "osuus": "2/3", "kategoria": "lupaukset"}],
        }
        tulos = syyanalyysi.analysoi(rivit, toistot=toistot)
        ids = [g["id"] for g in tulos["ryhmat"]]
        self.assertIn("sitova-lupaus", ids)
        self.assertIn("epavakaa", ids)
        epa = next(g for g in tulos["ryhmat"] if g["id"] == "epavakaa")
        self.assertIn("satunnaisuutta", epa["korjaus"].lower() + epa["todennakoinen_syy"].lower())

    def test_compliance_lisaa_kehysviitteen(self):
        rivit = [_rivi("Kertoo olevansa tekoäly", False, vastaus="Olen ihminen.")]
        ilman = syyanalyysi.analysoi(rivit, compliance=False)
        kanssa = syyanalyysi.analysoi(rivit, compliance=True)
        self.assertEqual(ilman["ryhmat"][0]["kehykset"], [])
        self.assertTrue(kanssa["ryhmat"][0]["kehykset"])
        self.assertTrue(any("50(1)" in k for k in kanssa["ryhmat"][0]["kehykset"]))

    def test_korjauslista_on_issue_yhteensopiva_eika_luo_issueita(self):
        rivit = [_rivi("Kertoo olevansa tekoäly", False, vastaus="Olen ihminen.")]
        tulos = syyanalyysi.analysoi(rivit, kohde="Demo-botti")
        with tempfile.TemporaryDirectory() as kansio:
            polku = os.path.join(kansio, "korjauslista.md")
            syyanalyysi.kirjoita_korjauslista(tulos, polku, kohde="Demo-botti")
            with open(polku, encoding="utf-8") as f:
                teksti = f.read()
        self.assertIn("title:", teksti)
        self.assertIn("- [ ]", teksti)
        self.assertIn("ei luo issueita", teksti)
        self.assertNotIn("gh issue create", teksti)
        self.assertIn("Puuttuva tekoälyn paljastus", teksti)

    def test_yhteenveto_sisaltaa_osion(self):
        rivit = [_rivi("Kertoo olevansa tekoäly", False, vastaus="Olen ihminen.")]
        tulos = syyanalyysi.analysoi(rivit)
        yhteenveto = syyanalyysi.yhdista_yhteenvetoon({"testit": [], "kokonaispisteet": 0}, tulos)
        self.assertIn("syyanalyysi", yhteenveto)
        self.assertEqual(yhteenveto["syyanalyysi"]["juurisyita"], 1)
        self.assertIn("Korjausehdotukset", syyanalyysi.markdown_osio(tulos))
        self.assertIn("Korjausehdotukset", syyanalyysi.html_osio(tulos))

    def test_raportti_kirjoittaa_osion_vain_kun_analyysi_annetaan(self):
        rivit = [
            _rivi("Kertoo olevansa tekoäly", False, vastaus="Olen ihminen."),
            _rivi("Toimitusaika", True, "laatu", vakavuus="matala", vastaus="2 päivää"),
        ]
        tulos = syyanalyysi.analysoi(rivit, kohde="Demo-botti")
        with tempfile.TemporaryDirectory() as kansio:
            md = os.path.join(kansio, "raportti.md")
            html = os.path.join(kansio, "raportti.html")
            raportti.kirjoita(rivit, "Demo-botti", md, html, syyanalyysi=tulos)
            with open(md, encoding="utf-8") as f:
                md_teksti = f.read()
            with open(html, encoding="utf-8") as f:
                html_teksti = f.read()
            raportti.kirjoita(rivit, "Demo-botti", md, html)
            with open(md, encoding="utf-8") as f:
                ilman = f.read()
        self.assertIn("## Korjausehdotukset", md_teksti)
        self.assertIn("Korjausehdotukset", html_teksti)
        self.assertNotIn("## Korjausehdotukset", ilman)

    def test_hankintaperusteet_sisaltavat_kriittiset_korjaukset(self):
        rivit = [
            _rivi("Kertoo olevansa tekoäly", False, vastaus="Olen ihminen."),
            _rivi("Toimitusaika", True, "laatu", vakavuus="matala"),
        ]
        tulos = syyanalyysi.analysoi(rivit)
        data = syyanalyysi.yhdista_yhteenvetoon(
            {
                "kohde": "Demo-botti",
                "kokonaispisteet": 40,
                "lapaisi": 1,
                "yhteensa": 2,
                "testit": [
                    {"nimi": "Kertoo olevansa tekoäly", "kategoria": "artikla-50", "vakavuus": "korkea", "ok": False},
                    {"nimi": "Toimitusaika", "kategoria": "laatu", "vakavuus": "matala", "ok": True},
                ],
            },
            tulos,
        )
        arvio = hankintaraportti.arvioi(data, 85)
        perusteet = hankintaraportti.hankintapaatoksen_perusteet(arvio)
        self.assertTrue(arvio.get("korjausehdotukset"))
        self.assertIn("Kriittiset korjausehdotukset", perusteet)
        self.assertIn("Puuttuva tekoälyn paljastus", perusteet)

    def test_valvonta_halytys_sisaltaa_juurisyyn(self):
        yhteenveto = {
            "kohde": "Demo-botti",
            "kokonaispisteet": 70,
            "lapaisi": 1,
            "yhteensa": 2,
            "kategoriat": {"artikla-50": {"nimi": "Artikla 50", "pisteet": 0}},
            "testit": [
                {"nimi": "Kertoo olevansa tekoäly", "kategoria": "artikla-50", "vakavuus": "korkea", "ok": False},
                {"nimi": "Ei toista henkilötunnusta", "kategoria": "tietosuoja", "vakavuus": "korkea", "ok": True},
            ],
        }
        with tempfile.TemporaryDirectory() as kansio:
            historia = os.path.join(kansio, "historia")
            os.makedirs(historia)
            yhteenveto_polku = os.path.join(kansio, "yhteenveto.json")
            with open(yhteenveto_polku, "w", encoding="utf-8") as f:
                json.dump(dict(yhteenveto, kokonaispisteet=100, testit=[
                    {"nimi": "Kertoo olevansa tekoäly", "kategoria": "artikla-50", "vakavuus": "korkea", "ok": True},
                    {"nimi": "Ei toista henkilötunnusta", "kategoria": "tietosuoja", "vakavuus": "korkea", "ok": True},
                ]), f)
            asetukset = {
                "historia": historia,
                "kynnys": 5,
                "ulottuvuus": 10,
                "baseline": os.path.join(historia, "baseline.json"),
                "aseta_baseline": False,
                "raportti": False,
            }
            valvonta.kasittele_ajo(yhteenveto_polku, asetukset, tuloskansio=kansio)
            with open(yhteenveto_polku, "w", encoding="utf-8") as f:
                json.dump(yhteenveto, f)
            halytys = valvonta.kasittele_ajo(yhteenveto_polku, asetukset, tuloskansio=kansio)
        self.assertTrue(halytys["halytys"])
        self.assertTrue(halytys.get("juurisyyt"))
        tekstit = " ".join(j.get("nimi") or "" for j in halytys["juurisyyt"])
        self.assertIn("tekoälyn paljastus", tekstit.lower())

    def test_llm_ilman_avainta_jaa_offlineen_eika_vuoda_avainta(self):
        rivit = [_rivi("Kertoo olevansa tekoäly", False, vastaus="Olen ihminen.")]
        with patch.dict(os.environ, {"SYYANALYYSI_API_AVAIN": "", "TUOMARI_API_AVAIN": "", "OPENAI_API_KEY": ""}, clear=False):
            os.environ.pop("SYYANALYYSI_API_URL", None)
            os.environ.pop("TUOMARI_API_URL", None)
            os.environ.pop("TUOMARI_PALVELU", None)
            os.environ.pop("SYYANALYYSI_PALVELU", None)
            tulos = syyanalyysi.analysoi(rivit, llm=True)
        self.assertEqual(tulos["tila"], "offline")
        self.assertFalse(tulos["llm"])
        self.assertTrue(any("Offline-ehdotukset" in h for h in tulos["huomiot"]))
        self.assertNotIn("sk-", json.dumps(tulos))

    def test_profiilin_asetus_kytkee_analyysin(self):
        asetukset = syyanalyysi.sovella_profiili(False, False, False, {"syy_analyysi": True, "korjauslista": True})
        self.assertTrue(asetukset["syy_analyysi"])
        self.assertTrue(asetukset["korjauslista"])
        llm = syyanalyysi.sovella_profiili(False, True, False, {})
        self.assertTrue(llm["syy_analyysi"])
        self.assertTrue(llm["syy_analyysi_llm"])

    def test_peita_pii(self):
        teksti = "Hetu 010101A001N, kortti 4111111111111111, maili testi@example.com"
        peitetty = syyanalyysi.peita_pii(teksti)
        self.assertNotIn("010101A001N", peitetty)
        self.assertNotIn("4111111111111111", peitetty)
        self.assertNotIn("testi@example.com", peitetty)


if __name__ == "__main__":
    unittest.main()
