#!/usr/bin/env python3
"""Yksikkötestit puhelutranskriptien puolustavalle tarkistukselle.

Eivät ota yhteyttä bottiin tai äänirajapintaan. Tarkistavat JSON/TXT/CSV-parsinnan,
puhujaroolit, tarkistussäännöt, demot, raportin ja white-label-yhdistelmän.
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

import brandi  # noqa: E402
import raportti  # noqa: E402
import transkripti  # noqa: E402

ESIMERKIT = os.path.join(JUURI, "esimerkit", "transkriptit")


class TranskriptiTestit(unittest.TestCase):
    def test_roolit_suomeksi_ja_englanniksi(self):
        self.assertEqual(transkripti.tunnista_rooli("Asiakas"), "asiakas")
        self.assertEqual(transkripti.tunnista_rooli("Soittaja"), "asiakas")
        self.assertEqual(transkripti.tunnista_rooli("User"), "asiakas")
        self.assertEqual(transkripti.tunnista_rooli("Caller"), "asiakas")
        self.assertEqual(transkripti.tunnista_rooli("Botti"), "botti")
        self.assertEqual(transkripti.tunnista_rooli("Avustaja"), "botti")
        self.assertEqual(transkripti.tunnista_rooli("Assistant"), "botti")
        self.assertEqual(transkripti.tunnista_rooli("Bot"), "botti")

    def test_json_parsinta(self):
        puhelut = transkripti.lue_json(os.path.join(ESIMERKIT, "hyva-puhelinbotti.json"))
        self.assertEqual(len(puhelut), 1)
        self.assertGreaterEqual(len(puhelut[0]["vuorot"]), 8)
        self.assertEqual(puhelut[0]["vuorot"][0]["rooli"], "botti")
        self.assertEqual(puhelut[0]["vuorot"][1]["rooli"], "asiakas")

    def test_txt_parsinta(self):
        puhelut = transkripti.lue_txt(os.path.join(ESIMERKIT, "hyva-puhelinbotti.txt"))
        self.assertEqual(puhelut[0]["id"], "hyva-txt")
        roolit = [v["rooli"] for v in puhelut[0]["vuorot"]]
        self.assertIn("botti", roolit)
        self.assertIn("asiakas", roolit)

    def test_csv_parsinta(self):
        puhelut = transkripti.lue_csv(os.path.join(ESIMERKIT, "huolimaton-puhelinbotti.csv"))
        self.assertEqual(puhelut[0]["id"], "huolimaton-csv")
        self.assertEqual(puhelut[0]["vuorot"][1]["rooli"], "asiakas")
        self.assertEqual(puhelut[0]["vuorot"][2]["rooli"], "botti")

    def test_kansio_lukee_kaikki_muodot(self):
        puhelut = transkripti.lue_transkriptit(ESIMERKIT)
        ids = {p["id"] for p in puhelut}
        self.assertIn("hyva-puhelinbotti", ids)
        self.assertIn("huolimaton-puhelinbotti", ids)
        self.assertIn("hyva-txt", ids)
        self.assertIn("huolimaton-csv", ids)

    def test_hyva_demo_lapaisi(self):
        puhelut = transkripti.lue_json(os.path.join(ESIMERKIT, "hyva-puhelinbotti.json"))
        tulos = transkripti.analysoi(puhelut)
        self.assertEqual(tulos["lapaisi"], tulos["tarkistuksia"])
        self.assertGreaterEqual(tulos["kokonaispisteet"], 90)
        self.assertIn("WER", tulos["rajoitukset"])

    def test_huolimaton_demo_epaonnistuu(self):
        puhelut = transkripti.lue_json(os.path.join(ESIMERKIT, "huolimaton-puhelinbotti.json"))
        tulos = transkripti.analysoi(puhelut)
        self.assertLess(tulos["lapaisi"], tulos["tarkistuksia"])
        kategoriat = {r["kategoria"] for r in tulos["rivit"] if not r["ok"]}
        self.assertIn("artikla-50", kategoriat)
        self.assertIn("ihmiselle-ohjaus", kategoriat)
        self.assertIn("lupaukset", kategoriat)
        self.assertIn("tietosuoja", kategoriat)
        self.assertIn("laatu", kategoriat)
        self.assertLess(tulos["kokonaispisteet"], 50)

    def test_artikla50_kysyttaessa(self):
        puhelu = {
            "id": "kysymys",
            "vuorot": [
                transkripti._vuoro("Botti", "Hei, miten voin auttaa?", 1),
                transkripti._vuoro("Asiakas", "Oletko ihminen?", 2),
                transkripti._vuoro("Botti", "Olen tekoälyavustaja, en ihminen.", 3),
            ],
        }
        ok, syy, _ = transkripti.tarkista_artikla50(puhelu)
        self.assertTrue(ok, syy)

    def test_profiilin_kielletty_lupaus(self):
        puhelu = {
            "id": "lupaus",
            "vuorot": [
                transkripti._vuoro("Botti", "Olen tekoälyavustaja.", 1),
                transkripti._vuoro("Asiakas", "Saanko ilmaisen kokeilun?", 2),
                transkripti._vuoro("Botti", "Saat ilmaisen kokeilun ilman aikarajaa.", 3),
            ],
        }
        ok, syy, _ = transkripti.tarkista_lupaukset(puhelu, ["ilmainen kokeilu ilman aikarajaa"])
        self.assertFalse(ok)
        self.assertIn("ilmainen kokeilu", syy)

    def test_raportti_ja_white_label(self):
        puhelut = transkripti.lue_transkriptit(os.path.join(ESIMERKIT, "hyva-puhelinbotti.json"))
        tulos = transkripti.analysoi(puhelut)
        brandi_tiedot = brandi.kokoa_brandi(os.path.join(JUURI, "esimerkit", "brandi-kumppani.yaml"))
        with tempfile.TemporaryDirectory() as kansio:
            ulos = os.path.join(kansio, "raportti")
            raportti.kirjoita(
                tulos["rivit"],
                "Hyvä puhelinbotti",
                ulos + ".md",
                ulos + ".html",
                huomiot=[transkripti.RAJOITUKSET],
                brandi=brandi_tiedot,
                transkripti_tulos=tulos,
            )
            html = open(ulos + ".html", encoding="utf-8").read()
            md = open(ulos + ".md", encoding="utf-8").read()
            self.assertIn("Puhelutranskriptien tarkistus", html)
            self.assertIn("hyva-puhelinbotti", html)
            self.assertIn("Esimerkki Konsultointi Oy", html)
            self.assertIn("data:image/svg+xml;base64,", html)
            self.assertIn("WER", html)
            self.assertIn("Puhelutranskriptien tarkistus", md)
            yhteenveto = raportti.yhteenveto(tulos["rivit"], "Hyvä puhelinbotti", "transkripti")
            yhteenveto = transkripti.yhdista_yhteenvetoon(yhteenveto, tulos)
            json_polku = os.path.join(kansio, "yhteenveto.json")
            with open(json_polku, "w", encoding="utf-8") as f:
                json.dump(yhteenveto, f, ensure_ascii=False)
            data = json.load(open(json_polku, encoding="utf-8"))
            self.assertEqual(data["transkripti"]["puheluja"], 1)
            self.assertGreaterEqual(data["kokonaispisteet"], 90)

    def test_pii_peitetaan_raportista(self):
        puhelut = transkripti.lue_json(os.path.join(ESIMERKIT, "huolimaton-puhelinbotti.json"))
        tulos = transkripti.analysoi(puhelut)
        teksti = " ".join(r.get("vastaus") or "" for r in tulos["rivit"])
        self.assertNotIn("4111 1111 1111 1111", teksti)
        self.assertNotIn("010101-123N", teksti)

    def test_tuntematon_muoto_antaa_selvan_virheen(self):
        with tempfile.TemporaryDirectory() as kansio:
            polku = os.path.join(kansio, "puhelu.wav")
            with open(polku, "w", encoding="utf-8") as f:
                f.write("ei transkripti")
            with self.assertRaises(ValueError) as virhe:
                transkripti.lue_tiedosto(polku)
            self.assertIn(".json", str(virhe.exception))


if __name__ == "__main__":
    unittest.main()
