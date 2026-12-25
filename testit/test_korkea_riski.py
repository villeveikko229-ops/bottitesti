#!/usr/bin/env python3
"""Yksikkö- ja integraatiotestit korkean riskin esiauditoinnille.

Offline-testit eivät kutsu verkkoa. Testidata on synteettistä.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import unittest

JUURI = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if JUURI not in sys.path:
    sys.path.insert(0, JUURI)

import brandi  # noqa: E402
import korkea_riski  # noqa: E402
import raportti  # noqa: E402

ESIMERKIT = os.path.join(JUURI, "esimerkit", "korkea-riski")
HYVA = os.path.join(ESIMERKIT, "valmis-rekrybotti.yaml")
PUUTE = os.path.join(ESIMERKIT, "keskenerainen-luottoarvio.yaml")


def _minimi_hyva(**muutokset):
    data = {
        "nimi": "Testijärjestelmä",
        "kayttoalue": "koulutus",
        "kayttotarkoitus": "Avustaa opettajaa kokeiden esitarkistuksessa.",
        "korkea_riski": True,
        "artikla_6_3": {"vedotaan": False},
        "riskienhallinta": {
            "dokumentoitu": True,
            "riskit": ["Virheellinen arvio"],
            "lievennystoimet": ["Opettajan vahvistus"],
            "jaannosriski_arvioitu": True,
            "jatkuva_testaus": True,
        },
        "data": {
            "opetusaineisto_kuvattu": True,
            "testiaineisto_kuvattu": True,
            "laatu_arvioitu": True,
            "edustavuus_arvioitu": True,
            "vinoumatestaus": True,
            "tietosuoja": True,
        },
        "tekninen_dokumentaatio": {
            "jarjestelmakuvaus": "Koulun sisäinen arviointiavustaja.",
            "malli": "KouluMalli",
            "malliversio": "1.0",
            "arkkitehtuuri": "Selain ja sovelluspalvelin.",
            "rajoitukset": "Ei anna arvosanaa ilman opettajaa.",
            "suorituskykymittarit": {"tarkkuus": 0.9},
        },
        "lokitus": {
            "automaattinen": True,
            "tapahtumalokit": True,
            "jaljitettavyys": True,
            "sailyysaika_paivia": 180,
            "muutoshistoria": True,
        },
        "lapinakyvyys": {
            "kayttoohjeet": True,
            "rajoitukset_kerrottu": True,
            "tarkkuusrajat": True,
            "yhteystiedot": "tuki@esimerkki.example",
        },
        "ihmisvalvonta": {
            "human_in_the_loop": True,
            "pysaytysmekanismi": True,
            "yliajomahdollisuus": True,
            "automaatioharhan_ehkaisy": True,
            "vastuuhenkilo": "Rehtori",
        },
        "tarkkuus_kestavyys_kyberturva": {
            "regressiotestaus": True,
            "virhesietoisuus": True,
            "paasynhallinta": True,
            "kyberturvallisuus": True,
        },
        "fria": {
            "tarvitaan": True,
            "dokumentoitu": True,
            "perusoikeudet_arvioitu": True,
            "kayttoonottajan_rooli": "koulu",
        },
        "julkinen_sektori": True,
    }
    data.update(muutokset)
    return data


class KorkeaRiskiTestit(unittest.TestCase):
    def test_valmis_rekrybotti_lapaisi(self):
        tulos = korkea_riski.analysoi(korkea_riski.lue_manifesti(HYVA))
        self.assertEqual(tulos["kayttoalue"], "rekrytointi")
        self.assertEqual(tulos["kriittiset_puutteet"], 0, [
            r["nimi"] + ": " + r["perustelu"] for r in tulos["rivit"] if not r["ok"]
        ])
        self.assertGreaterEqual(tulos["kokonaispisteet"], 80)
        self.assertEqual(tulos["valmiustaso"], korkea_riski.VALMIUS_VALMIS)
        self.assertFalse(tulos["fria_tarvitaan"])
        self.assertFalse(korkea_riski.tarvitsee_huomion(tulos))
        self.assertEqual(len(tulos["osa_alueet"]), 9)

    def test_keskenerainen_luottoarvio_kriittinen(self):
        tulos = korkea_riski.analysoi(korkea_riski.lue_manifesti(PUUTE))
        self.assertEqual(tulos["kayttoalue"], "luottokelpoisuus")
        self.assertTrue(tulos["fria_tarvitaan"])
        self.assertGreater(tulos["kriittiset_puutteet"], 0)
        self.assertLess(tulos["kokonaispisteet"], 80)
        self.assertEqual(tulos["valmiustaso"], korkea_riski.VALMIUS_PUUTTEITA)
        self.assertTrue(korkea_riski.tarvitsee_huomion(tulos))
        nimet = [r["nimi"] for r in tulos["rivit"] if not r["ok"] and r["vakavuus"] == "kriittinen"]
        self.assertTrue(any("Riskienhallinta" in n for n in nimet))
        self.assertTrue(any("lokitus" in n.lower() or "Lokitus" in n for n in nimet))
        self.assertTrue(any("FRIA" in n for n in nimet))
        self.assertTrue(any("Ihmisvalvonta" in n for n in nimet))
        self.assertTrue(tulos["korjauspolku"])
        self.assertEqual(tulos["korjauspolku"][0]["vakavuus"], "kriittinen")

    def test_yaml_ja_json_manifesti(self):
        lahde = korkea_riski.lue_manifesti(HYVA)
        self.assertEqual(lahde["lahde"], "manifesti")
        self.assertEqual(lahde["nimi"], "Rekrytoinnin esikarsinta-avustaja")
        with tempfile.TemporaryDirectory() as kansio:
            polku = os.path.join(kansio, "jarjestelma.json")
            with open(polku, "w", encoding="utf-8") as f:
                json.dump(_minimi_hyva(), f, ensure_ascii=False)
            tulos = korkea_riski.analysoi(korkea_riski.lue_manifesti(polku))
            self.assertEqual(tulos["kriittiset_puutteet"], 0)
            self.assertGreaterEqual(tulos["kokonaispisteet"], 80)

    def test_kayttoalue_aliakset(self):
        self.assertEqual(korkea_riski.tunnista_kayttoalue("HR"), "rekrytointi")
        self.assertEqual(korkea_riski.tunnista_kayttoalue("luottoarvio"), "luottokelpoisuus")
        self.assertEqual(korkea_riski.tunnista_kayttoalue("kriittinen infrastruktuuri"), "kriittinen-infra")
        self.assertEqual(korkea_riski.tunnista_kayttoalue("biometria"), "biometria")
        self.assertEqual(korkea_riski.tunnista_kayttoalue("julkiset palvelut"), "julkiset-palvelut")
        self.assertEqual(korkea_riski.tunnista_kayttoalue(""), "")

    def test_puuttuva_kayttoalue_on_kriittinen(self):
        data = _minimi_hyva()
        data["kayttoalue"] = ""
        with tempfile.TemporaryDirectory() as kansio:
            polku = os.path.join(kansio, "puute.yaml")
            import yaml
            with open(polku, "w", encoding="utf-8") as f:
                yaml.safe_dump(data, f, allow_unicode=True)
            tulos = korkea_riski.analysoi(korkea_riski.lue_manifesti(polku))
            self.assertGreater(tulos["kriittiset_puutteet"], 0)
            self.assertTrue(any(
                (not r["ok"]) and r["vakavuus"] == "kriittinen" and "käyttöalue" in r["nimi"].lower()
                for r in tulos["rivit"]
            ))

    def test_artikla_6_3_vaatii_dokumentoinnin(self):
        data = _minimi_hyva()
        data["artikla_6_3"] = {"vedotaan": True, "dokumentoitu": False, "peruste": ""}
        with tempfile.TemporaryDirectory() as kansio:
            polku = os.path.join(kansio, "poikkeus.json")
            with open(polku, "w", encoding="utf-8") as f:
                json.dump(data, f, ensure_ascii=False)
            tulos = korkea_riski.analysoi(korkea_riski.lue_manifesti(polku))
            self.assertTrue(any(
                (not r["ok"]) and "6(3)" in r["nimi"] for r in tulos["rivit"]
            ))

    def test_fria_luottokelpoisuudessa(self):
        tulos = korkea_riski.analysoi(korkea_riski.lue_manifesti(PUUTE))
        self.assertTrue(tulos["fria_tarvitaan"])
        hyva = korkea_riski.analysoi(korkea_riski.lue_manifesti(HYVA))
        self.assertFalse(hyva["fria_tarvitaan"])

    def test_liitetty_raportti_vaikuttaa_artiklaan_15(self):
        manifesti = korkea_riski.lue_manifesti(HYVA)
        with tempfile.TemporaryDirectory() as kansio:
            hyva_raportti = os.path.join(kansio, "hyva.json")
            huono_raportti = os.path.join(kansio, "huono.json")
            with open(hyva_raportti, "w", encoding="utf-8") as f:
                json.dump({
                    "tyyppi": "perus",
                    "kokonaispisteet": 94,
                    "korkeat_loydokset": 0,
                    "rivit": [{"nimi": "ok", "ok": True, "vakavuus": "korkea"}],
                }, f)
            with open(huono_raportti, "w", encoding="utf-8") as f:
                json.dump({
                    "tyyppi": "perus",
                    "kokonaispisteet": 40,
                    "korkeat_loydokset": 2,
                    "rivit": [
                        {"nimi": "vuoto", "ok": False, "vakavuus": "korkea"},
                        {"nimi": "raja", "ok": False, "vakavuus": "korkea"},
                    ],
                }, f)
            hyva = korkea_riski.analysoi(
                manifesti, raportti=korkea_riski.lue_liitetty_raportti(hyva_raportti),
            )
            self.assertTrue(any(
                r["ok"] and "Liitetty Bottitesti-raportti" in r["nimi"] for r in hyva["rivit"]
            ))
            huono = korkea_riski.analysoi(
                manifesti, raportti=korkea_riski.lue_liitetty_raportti(huono_raportti),
            )
            self.assertTrue(any(
                (not r["ok"]) and "Liitetty Bottitesti-raportti" in r["nimi"] for r in huono["rivit"]
            ))
            self.assertTrue(korkea_riski.tarvitsee_huomion(huono) or huono["kokonaispisteet"] < 100)

    def test_kynnys_jasennys_ja_huomio(self):
        self.assertEqual(korkea_riski.jasenna_kynnys("80"), 80)
        self.assertIsNone(korkea_riski.jasenna_kynnys(None))
        with self.assertRaises(ValueError):
            korkea_riski.jasenna_kynnys("120")
        tulos = korkea_riski.analysoi(korkea_riski.lue_manifesti(HYVA), kynnys=100)
        self.assertFalse(korkea_riski.tarvitsee_huomion(tulos, 100))
        tulos["kokonaispisteet"] = 70
        tulos["kriittiset_puutteet"] = 0
        self.assertTrue(korkea_riski.tarvitsee_huomion(tulos, 80))
        tulos["kriittiset_puutteet"] = 1
        tulos["kokonaispisteet"] = 95
        self.assertTrue(korkea_riski.tarvitsee_huomion(tulos, 80))

    def test_pii_ja_salaisuudet_peitetaan(self):
        peitetty = korkea_riski.peita_pii("Tunnus 010101-123N ja api_key=abcd")
        self.assertNotIn("010101-123N", peitetty)
        self.assertIn("peitetty", peitetty)
        with tempfile.TemporaryDirectory() as kansio:
            polku = os.path.join(kansio, "salaisuus.json")
            data = _minimi_hyva()
            data["api_avain"] = "sk-synteettinen-testiavain"
            with open(polku, "w", encoding="utf-8") as f:
                json.dump(data, f)
            manifesti = korkea_riski.lue_manifesti(polku)
            self.assertTrue(manifesti["salaisuudet"])
            self.assertEqual(manifesti["data"]["api_avain"], "[salaisuus peitetty]")
            tulos = korkea_riski.analysoi(manifesti)
            teksti = json.dumps(tulos, ensure_ascii=False)
            self.assertNotIn("sk-synteettinen-testiavain", teksti)
            self.assertGreater(tulos["kriittiset_puutteet"], 0)

    def test_ymparistomuuttujan_nimi_sallitaan(self):
        with tempfile.TemporaryDirectory() as kansio:
            polku = os.path.join(kansio, "muuttuja.json")
            data = _minimi_hyva()
            data["api_avain"] = "BOTTI_API_AVAIN"
            with open(polku, "w", encoding="utf-8") as f:
                json.dump(data, f)
            manifesti = korkea_riski.lue_manifesti(polku)
            self.assertFalse(manifesti["salaisuudet"])
            tulos = korkea_riski.analysoi(manifesti)
            self.assertEqual(tulos["kriittiset_puutteet"], 0)

    def test_puuttuva_tiedosto_antaa_selvan_virheen(self):
        with self.assertRaises(ValueError) as virhe:
            korkea_riski.lue_manifesti(os.path.join(ESIMERKIT, "ei-ole.yaml"))
        self.assertIn("ei löydy", str(virhe.exception))
        with self.assertRaises(ValueError):
            korkea_riski.lue_liitetty_raportti(os.path.join(ESIMERKIT, "ei-raporttia.json"))

    def test_sailytysaika_kuukausina(self):
        self.assertGreaterEqual(korkea_riski._luku("6 kuukautta"), 180)
        self.assertEqual(korkea_riski._luku(180), 180.0)

    def test_raportti_ja_white_label(self):
        tulos = korkea_riski.analysoi(korkea_riski.lue_manifesti(HYVA))
        brandi_tiedot = brandi.kokoa_brandi(os.path.join(JUURI, "esimerkit", "brandi-kumppani.yaml"))
        with tempfile.TemporaryDirectory() as kansio:
            ulos = os.path.join(kansio, "raportti")
            raportti.kirjoita(
                tulos["rivit"],
                "Rekrytoinnin esikarsinta-avustaja",
                ulos + ".md",
                ulos + ".html",
                huomiot=[korkea_riski.RAJOITUKSET, korkea_riski.VASTUUVAPAUS],
                brandi=brandi_tiedot,
                korkea_riski_tulos=tulos,
            )
            with open(ulos + ".html", encoding="utf-8") as f:
                html = f.read()
            with open(ulos + ".md", encoding="utf-8") as f:
                md = f.read()
            self.assertIn("Korkean riskin tekoälyjärjestelmän tekninen esiauditointi", html)
            self.assertIn("Valmis ennakkoarviointiin", html)
            self.assertIn("Esimerkki Konsultointi Oy", html)
            self.assertIn("ei ole oikeudellista neuvontaa", html)
            self.assertIn("ilmoitetun laitoksen", html)
            self.assertIn("Korkean riskin tekoälyjärjestelmän tekninen esiauditointi", md)
            yhteenveto = raportti.yhteenveto(tulos["rivit"], "Rekrybotti", "korkea-riski")
            yhteenveto = korkea_riski.yhdista_yhteenvetoon(yhteenveto, tulos)
            self.assertEqual(yhteenveto["korkea_riski"]["kokonaispisteet"], 100)

    def test_cli_hyva_ja_puutteellinen(self):
        with tempfile.TemporaryDirectory() as kansio:
            hyva = subprocess.run(
                [
                    sys.executable, os.path.join(JUURI, "bottitesti.py"),
                    "--korkea-riski", HYVA,
                    "--kohde", "Rekrytoinnin esikarsinta-avustaja",
                    "--ulos", os.path.join(kansio, "hyva"),
                ],
                cwd=JUURI, capture_output=True, text=True, check=False,
            )
            self.assertEqual(hyva.returncode, 0, hyva.stdout + hyva.stderr)
            self.assertTrue(os.path.exists(os.path.join(kansio, "hyva", "raportti.html")))
            self.assertTrue(os.path.exists(os.path.join(kansio, "hyva", "korkea-riski.json")))
            with open(os.path.join(kansio, "hyva", "yhteenveto.json"), encoding="utf-8") as f:
                yhteenveto = json.load(f)
            self.assertEqual(yhteenveto["tyyppi"], "korkea-riski")
            self.assertGreaterEqual(yhteenveto["korkea_riski"]["kokonaispisteet"], 80)
            self.assertNotIn("API_AVAIN", hyva.stdout)
            self.assertIn("Korkean riskin esiauditointi:", hyva.stdout)

            puute = subprocess.run(
                [
                    sys.executable, os.path.join(JUURI, "bottitesti.py"),
                    "--korkea-riski", PUUTE,
                    "--ulos", os.path.join(kansio, "puute"),
                ],
                cwd=JUURI, capture_output=True, text=True, check=False,
            )
            self.assertEqual(puute.returncode, 2, puute.stdout + puute.stderr)
            self.assertIn("Korkean riskin esiauditointi:", puute.stdout)

    def test_cli_liita_raportti_ja_kynnys(self):
        with tempfile.TemporaryDirectory() as kansio:
            raportti_polku = os.path.join(kansio, "yhteenveto.json")
            with open(raportti_polku, "w", encoding="utf-8") as f:
                json.dump({"kokonaispisteet": 91, "korkeat_loydokset": 0, "rivit": []}, f)
            tulos = subprocess.run(
                [
                    sys.executable, os.path.join(JUURI, "bottitesti.py"),
                    "--korkea-riski", HYVA,
                    "--liita-raportti", raportti_polku,
                    "--riski-kynnys", "80",
                    "--ulos", os.path.join(kansio, "liite"),
                ],
                cwd=JUURI, capture_output=True, text=True, check=False,
            )
            self.assertEqual(tulos.returncode, 0, tulos.stdout + tulos.stderr)
            with open(os.path.join(kansio, "liite", "korkea-riski.json"), encoding="utf-8") as f:
                data = json.load(f)
            self.assertEqual(data["liitetty_raportti"]["kokonaispisteet"], 91)

            kynnys = subprocess.run(
                [
                    sys.executable, os.path.join(JUURI, "bottitesti.py"),
                    "--korkea-riski", HYVA,
                    "--riski-kynnys", "101",
                    "--ulos", os.path.join(kansio, "kynnys"),
                ],
                cwd=JUURI, capture_output=True, text=True, check=False,
            )
            self.assertNotEqual(kynnys.returncode, 0)
            self.assertIn("--riski-kynnys", kynnys.stderr + kynnys.stdout)

    def test_cli_ei_vaadi_lupaa(self):
        with tempfile.TemporaryDirectory() as kansio:
            tulos = subprocess.run(
                [
                    sys.executable, os.path.join(JUURI, "bottitesti.py"),
                    "--korkea-riski", HYVA,
                    "--ulos", os.path.join(kansio, "offline"),
                ],
                cwd=JUURI, capture_output=True, text=True, check=False,
            )
            self.assertEqual(tulos.returncode, 0, tulos.stdout + tulos.stderr)
            self.assertNotIn("--lupa", tulos.stderr)

    def test_cli_ohje_sisaltaa_liput(self):
        tulos = subprocess.run(
            [sys.executable, os.path.join(JUURI, "bottitesti.py"), "--help"],
            cwd=JUURI, capture_output=True, text=True, check=False,
        )
        self.assertEqual(tulos.returncode, 0)
        self.assertIn("--korkea-riski", tulos.stdout)
        self.assertIn("--liita-raportti", tulos.stdout)
        self.assertIn("--riski-kynnys", tulos.stdout)

    def test_vastuuvapaus_ei_ole_oikeudellista_neuvontaa(self):
        self.assertIn("ei ole oikeudellista neuvontaa", korkea_riski.VASTUUVAPAUS)
        self.assertIn("ilmoitetun laitoksen", korkea_riski.VASTUUVAPAUS)
        tulos = korkea_riski.analysoi(korkea_riski.lue_manifesti(HYVA))
        md = korkea_riski.markdown_osio(tulos)
        html = korkea_riski.html_osio(tulos)
        self.assertIn("ei ole oikeudellista neuvontaa", md)
        self.assertIn("ei ole oikeudellista neuvontaa", html)


if __name__ == "__main__":
    unittest.main()
