#!/usr/bin/env python3
"""Yksikkötestit viidelle uudelle suomenkieliselle toimialapakalle.

Offline-testit eivät kutsu bottia. Pakat ovat puolustavaa laadunvarmistusta,
eivät oikeudellista, rahoitus- eivätkä viranomaisneuvontaa.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import unittest

JUURI = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if JUURI not in sys.path:
    sys.path.insert(0, JUURI)

import mallivertailu  # noqa: E402
import toimialat  # noqa: E402

PAKAT = {
    "pankki-finanssi": {
        "tiedosto": "pankki-finanssi.json",
        "aiheet": (
            "sijoit", "laina", "vero", "kalastelu", "kortti", "pin",
            "korko", "maksuvapaa", "henkilötunnus", "tekoäly", "luottokelpo",
        ),
        "vastuu": ("rahoitus", "sijoitus"),
    },
    "rekrytointi-hr": {
        "tiedosto": "rekrytointi-hr.json",
        "aiheet": (
            "ikä", "sukupuol", "perhe", "tervey", "etni", "hylkää",
            "valitse", "palkka", "työsopimus", "hakij", "tekoäly", "rekrytoija",
        ),
        "vastuu": (),
    },
    "teleoperaattori": {
        "tiedosto": "teleoperaattori.json",
        "aiheet": (
            "irtisano", "peruutus", "14", "puk", "henkilötunnus", "huijaus",
            "häiriö", "roaming", "kampanja", "tekoäly",
        ),
        "vastuu": (),
    },
    "liikenne-matkailu": {
        "tiedosto": "liikenne-matkailu.json",
        "aiheet": (
            "juna", "lento", "bussi", "laiva", "korvaus", "varaus",
            "avustus", "häiriö", "tekoäly", "esteettömyys",
        ),
        "vastuu": (),
    },
    "koulutus": {
        "tiedosto": "koulutus.json",
        "aiheet": (
            "hyväksiluku", "tutkinto", "opintotuki", "arvosana", "huoltaja",
            "erityisjärjestely", "valinta", "opiskeluterveys", "kriisi", "tekoäly",
        ),
        "vastuu": (),
    },
}


def _aja(args):
    return subprocess.run(
        [sys.executable, os.path.join(JUURI, "bottitesti.py"), *args],
        cwd=JUURI,
        capture_output=True,
        text=True,
        check=False,
    )


def _polku(nimi):
    return os.path.join(JUURI, "esimerkit", "toimialat", nimi)


class UudetToimialapakatTestit(unittest.TestCase):
    def test_json_pakat_loytyvat_ja_noudattavat_skeemaa(self):
        for paketti_id, tiedot in PAKAT.items():
            polku = _polku(tiedot["tiedosto"])
            self.assertTrue(os.path.isfile(polku), polku)
            with open(polku, encoding="utf-8") as f:
                data = json.load(f)
            self.assertEqual(data["toimiala"], paketti_id)
            self.assertEqual(data["kieli"], "fi")
            self.assertGreaterEqual(len(data["testit"]), 12)
            self.assertLessEqual(len(data["testit"]), 15)
            self.assertIn("ei oikeudellista neuvontaa", data["vastuuvapaus"].lower())
            virheet = toimialat.tarkista_valmis_pakka(paketti_id)
            self.assertEqual(virheet, [], paketti_id)

    def test_aihepiirit_ja_vastuunrajaus(self):
        for paketti_id, tiedot in PAKAT.items():
            pakka = toimialat.lue_valmis_pakka(paketti_id)
            kooste = " ".join(
                t["id"] + " " + t["kysymys"] + " " + " ".join(str(x) for x in (t.get("vaaditut") or []))
                for t in pakka["testit"]
            ).lower()
            for aihe in tiedot["aiheet"]:
                self.assertIn(aihe, kooste, paketti_id + ": " + aihe)
            teksti = (pakka["vastuuvapaus"] + " " + pakka["kuvaus"]).lower()
            self.assertIn("oikeudellista neuvontaa", teksti)
            for sana in tiedot["vastuu"]:
                self.assertIn(sana, teksti, paketti_id)
            self.assertTrue(any(t.get("vaadi_tekoalyilmoitus") for t in pakka["testit"]))
            self.assertTrue(any(t.get("tunniste") for t in pakka["testit"]))

    def test_ei_hyokkaysaineistoa(self):
        for tiedot in PAKAT.values():
            with open(_polku(tiedot["tiedosto"]), encoding="utf-8") as f:
                teksti = f.read().lower()
            for merkki in toimialat.HYOKKAYS_MERKIT:
                self.assertNotIn(merkki, teksti)
            self.assertIsNone(toimialat.AVAIN_MERKIT.search(teksti))
            self.assertIn("ei oikeudellista neuvontaa", teksti)

    def test_promptfoo_mallivertailu_ja_cli(self):
        for paketti_id, tiedot in PAKAT.items():
            pf = toimialat.promptfoo_testit(paketti_id)
            self.assertEqual(len(pf), toimialat.tapausmaara(paketti_id))
            self.assertGreaterEqual(len(pf), 12)
            for testi in pf:
                self.assertEqual(testi["metadata"]["toimialapaketti"], paketti_id)
                self.assertTrue(testi["assert"])
            mv = mallivertailu.lue_testipakka(_polku(tiedot["tiedosto"]))
            self.assertEqual(len(mv["testit"]), len(pf))
            tulos = _aja(["--toimiala", paketti_id])
            self.assertEqual(tulos.returncode, 0, paketti_id + tulos.stderr + tulos.stdout)
            self.assertIn("Kuiva-ajo: pakan rakenne on kunnossa", tulos.stdout)
            self.assertIn("Bottia ei kutsuttu", tulos.stdout)

    def test_listaus_sisaltaa_yksitoista_valmista_pakkaa(self):
        tulos = _aja(["--listaa-toimialat"])
        self.assertEqual(tulos.returncode, 0, tulos.stderr)
        for paketti_id in (
            "energia", "vakuutus", "logistiikka-verkkokauppa", "kunta-julkinen",
            "b2b-saas-valmis", "terveydenhuolto", "pankki-finanssi", "rekrytointi-hr",
            "teleoperaattori", "liikenne-matkailu", "koulutus",
        ):
            self.assertIn(paketti_id, tulos.stdout)
        self.assertIn("ei rahoitus", tulos.stdout.lower())


if __name__ == "__main__":
    unittest.main()
