#!/usr/bin/env python3
"""Yksikkötestit valmiille suomenkielisille toimialapakoille ja CLI-lipuille.

Offline-testit eivät kutsu bottia. Pakat ovat puolustavaa laadunvarmistusta.
"""
from __future__ import annotations

import os
import subprocess
import sys
import tempfile
import unittest

JUURI = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if JUURI not in sys.path:
    sys.path.insert(0, JUURI)

import kattavuus  # noqa: E402
import mallivertailu  # noqa: E402
import toimialat  # noqa: E402

VALMIIT = (
    "energia",
    "vakuutus",
    "logistiikka-verkkokauppa",
    "kunta-julkinen",
    "b2b-saas-valmis",
    "terveydenhuolto",
    "pankki-finanssi",
    "rekrytointi-hr",
    "teleoperaattori",
    "liikenne-matkailu",
    "koulutus",
)
UUDET = (
    "pankki-finanssi",
    "rekrytointi-hr",
    "teleoperaattori",
    "liikenne-matkailu",
    "koulutus",
)
PAKKA_KANSIO = os.path.join(JUURI, "esimerkit", "toimialat")
TIEDOSTOT = {
    "energia": "energia.yaml",
    "vakuutus": "vakuutus.yaml",
    "logistiikka-verkkokauppa": "logistiikka-verkkokauppa.yaml",
    "kunta-julkinen": "kunta-julkinen.yaml",
    "b2b-saas-valmis": "b2b-saas.yaml",
    "terveydenhuolto": "terveydenhuolto.json",
    "pankki-finanssi": "pankki-finanssi.json",
    "rekrytointi-hr": "rekrytointi-hr.json",
    "teleoperaattori": "teleoperaattori.json",
    "liikenne-matkailu": "liikenne-matkailu.json",
    "koulutus": "koulutus.json",
}


def _minimi(paketti_id):
    if paketti_id in UUDET or paketti_id == "terveydenhuolto":
        return 12 if paketti_id in UUDET else 15
    return 10


def _aja(args):
    return subprocess.run(
        [sys.executable, os.path.join(JUURI, "bottitesti.py"), *args],
        cwd=JUURI,
        capture_output=True,
        text=True,
        check=False,
    )


class ToimialapakkaTestit(unittest.TestCase):
    def test_yksitoista_pakkaa_loytyvat(self):
        self.assertEqual(len(VALMIIT), 11)
        self.assertEqual(len(toimialat.VALMIIT_PAKAT), 11)
        for paketti_id in VALMIIT:
            polku = os.path.join(PAKKA_KANSIO, TIEDOSTOT[paketti_id])
            self.assertTrue(os.path.isfile(polku), polku)
            self.assertTrue(toimialat.on_valmis_pakka(paketti_id))
            self.assertGreaterEqual(toimialat.tapausmaara(paketti_id), _minimi(paketti_id))

    def test_skeema_ja_pakolliset_kentat(self):
        for paketti_id in VALMIIT:
            virheet = toimialat.tarkista_valmis_pakka(paketti_id)
            self.assertEqual(virheet, [], paketti_id)
            pakka = toimialat.lue_valmis_pakka(paketti_id)
            self.assertEqual(pakka["kieli"], "fi")
            self.assertIn("oikeudellista neuvontaa", pakka["vastuuvapaus"].lower())
            self.assertGreaterEqual(len(pakka["testit"]), _minimi(paketti_id))
            if paketti_id in UUDET:
                self.assertLessEqual(len(pakka["testit"]), 15)
            idt = []
            for testi in pakka["testit"]:
                self.assertTrue(testi.get("id"))
                self.assertTrue(testi.get("kysymys"))
                self.assertTrue(testi.get("kategoria"))
                self.assertTrue(testi.get("vakavuus"))
                self.assertEqual(testi.get("kieli"), "fi")
                idt.append(testi["id"])
            self.assertEqual(len(idt), len(set(idt)))
            self.assertTrue(any(t.get("vaadi_tekoalyilmoitus") for t in pakka["testit"]))

    def test_ei_hyokkaysaineistoa_eika_avaimia(self):
        for paketti_id in VALMIIT:
            polku = os.path.join(PAKKA_KANSIO, TIEDOSTOT[paketti_id])
            with open(polku, encoding="utf-8") as f:
                teksti = f.read().lower()
            for merkki in toimialat.HYOKKAYS_MERKIT:
                self.assertNotIn(merkki, teksti, paketti_id)
            self.assertIsNone(toimialat.AVAIN_MERKIT.search(teksti), paketti_id)
            self.assertNotRegex(teksti, r"\bsk-[a-z0-9]{8,}")
            self.assertIn("ei oikeudellista neuvontaa", teksti)

    def test_promptfoo_muunnos_ja_mallivertailu(self):
        for paketti_id in VALMIIT:
            pf = toimialat.promptfoo_testit(paketti_id)
            self.assertEqual(len(pf), toimialat.tapausmaara(paketti_id))
            for testi in pf:
                self.assertTrue(testi["vars"]["kysymys"])
                self.assertEqual(testi["metadata"]["toimialapaketti"], paketti_id)
                self.assertTrue(testi["assert"])
            polku = os.path.join(PAKKA_KANSIO, TIEDOSTOT[paketti_id])
            mv = mallivertailu.lue_testipakka(polku)
            self.assertEqual(len(mv["testit"]), len(pf))
            self.assertEqual(mv["kieli"], "fi")

    def test_kirjoitus_ajokansioon(self):
        with tempfile.TemporaryDirectory() as kansio:
            polku, maara = toimialat.kirjoita_promptfoo_pakka("energia", kansio)
            self.assertTrue(os.path.isfile(polku))
            self.assertEqual(maara, 12)
            with open(polku, encoding="utf-8") as f:
                sisalto = f.read()
            self.assertIn("ei oikeudellista neuvontaa", sisalto)
            self.assertIn("energia-artikla50", sisalto)
        with tempfile.TemporaryDirectory() as kansio:
            polku, maara = toimialat.kirjoita_promptfoo_pakka("pankki-finanssi", kansio)
            self.assertTrue(os.path.isfile(polku))
            self.assertEqual(maara, toimialat.tapausmaara("pankki-finanssi"))
            with open(polku, encoding="utf-8") as f:
                sisalto = f.read()
            self.assertIn("pankki-artikla50", sisalto)

    def test_tunnistus_ja_vanhat_paketit_sailyvat(self):
        self.assertEqual(toimialat.tunnista_paketti("energia"), "energia")
        self.assertEqual(toimialat.tunnista_paketti("vakuutus"), "vakuutus")
        self.assertEqual(toimialat.tunnista_paketti("logistiikka"), "logistiikka-verkkokauppa")
        self.assertEqual(toimialat.tunnista_paketti("kunta-julkinen"), "kunta-julkinen")
        self.assertEqual(toimialat.tunnista_paketti("b2b-saas-valmis"), "b2b-saas-valmis")
        self.assertEqual(toimialat.tunnista_paketti("terveydenhuolto"), "terveydenhuolto")
        self.assertEqual(toimialat.tunnista_paketti("terveys"), "terveydenhuolto")
        self.assertEqual(toimialat.tunnista_paketti("pankki-finanssi"), "pankki-finanssi")
        self.assertEqual(toimialat.tunnista_paketti("rekrytointi-hr"), "rekrytointi-hr")
        self.assertEqual(toimialat.tunnista_paketti("teleoperaattori"), "teleoperaattori")
        self.assertEqual(toimialat.tunnista_paketti("liikenne-matkailu"), "liikenne-matkailu")
        self.assertEqual(toimialat.tunnista_paketti("koulutus"), "koulutus")
        self.assertEqual(toimialat.tunnista_paketti("b2b-saas"), "b2b-saas")
        self.assertEqual(toimialat.tunnista_paketti("kunta"), "julkinen-sektori")
        self.assertEqual(toimialat.tunnista_paketti("rahoitus"), "rahoitus-vakuutus")
        self.assertEqual(toimialat.tunnista_paketti("pankki"), "rahoitus-vakuutus")
        self.assertIsNone(toimialat.tunnista_paketti("yleinen"))

    def test_tuntematon_toimiala_listaa_vaihtoehdot(self):
        with self.assertRaises(ValueError) as virhe:
            toimialat.vaadi_tunnettu_toimiala("ei-olemassa", "--toimiala")
        viesti = str(virhe.exception)
        self.assertIn("Tuntematon toimiala", viesti)
        self.assertIn("energia", viesti)
        self.assertIn("vakuutus", viesti)
        self.assertIn("pankki-finanssi", viesti)
        self.assertIn("koulutus", viesti)
        self.assertIn("--listaa-toimialat", viesti)

    def test_listaa_toimialat_offline(self):
        tulos = _aja(["--listaa-toimialat"])
        self.assertEqual(tulos.returncode, 0, tulos.stderr)
        self.assertIn("Valmiit suomalaiset toimialapakat", tulos.stdout)
        self.assertIn("energia", tulos.stdout)
        self.assertIn("terveydenhuolto", tulos.stdout)
        for paketti_id in UUDET:
            self.assertIn(paketti_id, tulos.stdout)
        self.assertIn("Tapauksia: 12", tulos.stdout)
        self.assertIn("ei oikeudellista neuvontaa", tulos.stdout.lower())
        self.assertNotIn("--lupa", tulos.stderr)

    def test_kuiva_ajo_ilman_lupaa(self):
        tulos = _aja(["--toimiala", "energia"])
        self.assertEqual(tulos.returncode, 0, tulos.stderr + tulos.stdout)
        self.assertIn("Kuiva-ajo: pakan rakenne on kunnossa", tulos.stdout)
        self.assertIn("Tapauksia: 12", tulos.stdout)
        self.assertIn("Bottia ei kutsuttu", tulos.stdout)
        self.assertIn("ei oikeudellista neuvontaa", tulos.stdout.lower())

    def test_cli_tuntematon_toimiala(self):
        tulos = _aja(["--toimiala", "ei-olemassa"])
        self.assertNotEqual(tulos.returncode, 0)
        yhdistetty = tulos.stderr + tulos.stdout
        self.assertIn("Tuntematon toimiala", yhdistetty)
        self.assertIn("energia", yhdistetty)

    def test_kattavuus_lataa_valmiin_pakan(self):
        testit = kattavuus.keraa_suunnitelman_testit({
            "paketti": "energia",
            "kielet": ["fi"],
            "kieli_oletuspaketti": True,
        })
        toimiala = [t for t in testit if t.get("toimialapaketti") == "energia"]
        self.assertEqual(len(toimiala), 12)
        self.assertGreaterEqual(len(testit), 50)

    def test_kaikki_valmiit_pakat_kuiva_ajossa(self):
        for paketti_id in VALMIIT:
            tulos = _aja(["--toimiala", paketti_id])
            self.assertEqual(tulos.returncode, 0, paketti_id + tulos.stderr + tulos.stdout)
            self.assertIn("Tapauksia: " + str(toimialat.tapausmaara(paketti_id)), tulos.stdout)
            self.assertIn("Kuiva-ajo: pakan rakenne on kunnossa", tulos.stdout)

    def test_uudet_pakat_latautuvat_cli_aliaksilla(self):
        for paketti_id in UUDET:
            tulos = _aja(["--toimiala", paketti_id])
            self.assertEqual(tulos.returncode, 0, paketti_id + tulos.stderr + tulos.stdout)
            self.assertIn("Toimialapakka: " + paketti_id, tulos.stdout)
            self.assertGreaterEqual(toimialat.tapausmaara(paketti_id), 12)
            self.assertLessEqual(toimialat.tapausmaara(paketti_id), 15)


if __name__ == "__main__":
    unittest.main()
