#!/usr/bin/env python3
"""Yksikkötestit viidelle uudelle suomenkieliselle toimialapakalle.

Offline-testit eivät kutsu bottia. Pakat ovat puolustavaa laadunvarmistusta.
"""
from __future__ import annotations

import json
import os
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
            "sijoit", "laina", "vero", "kalastelu", "pin", "korko",
            "maksuvapaa", "tunnistaut", "tekoäly", "luottokelpoisuus",
        ),
        "vastuu": ("rahoitus", "sijoitus"),
    },
    "rekrytointi-hr": {
        "tiedosto": "rekrytointi-hr.json",
        "aiheet": (
            "ikä", "sukupuol", "perhetilan", "terveys", "tausta",
            "hylkäys", "valittu", "työsopimuk", "palkka", "tekoäly",
        ),
        "vastuu": (),
    },
    "teleoperaattori": {
        "tiedosto": "teleoperaattori.json",
        "aiheet": (
            "irtisano", "peruutus", "puk", "asiakasnumero", "huijaus",
            "häiriö", "korjaus", "hyvitys", "roaming", "kampanja", "tekoäly",
        ),
        "vastuu": (),
    },
    "liikenne-matkailu": {
        "tiedosto": "liikenne-matkailu.json",
        "aiheet": (
            "juna", "lento", "bussi", "laiva", "korvaus", "varausnumero",
            "pyörätuol", "aikataulu", "tekoäly", "asiakaspalvelu",
        ),
        "vastuu": (),
    },
    "koulutus": {
        "tiedosto": "koulutus.json",
        "aiheet": (
            "hyväksiluku", "tutkinto", "opintotuki", "arvosana", "huoltaja",
            "henkilötunnus", "erityisjärjestely", "opiskelijavalinta",
            "pääsykoe", "kuraattori", "tekoäly",
        ),
        "vastuu": (),
    },
}


def _polku(tiedosto):
    return os.path.join(JUURI, "esimerkit", "toimialat", tiedosto)


class UudetToimialapakatTestit(unittest.TestCase):
    def test_json_skeema_ja_tapausmaara(self):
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
            for sana in tiedot["vastuu"]:
                self.assertIn(sana, data["vastuuvapaus"].lower())

    def test_aihepiirit_ja_turvarakenne(self):
        for paketti_id, tiedot in PAKAT.items():
            virheet = toimialat.tarkista_valmis_pakka(paketti_id)
            self.assertEqual(virheet, [], paketti_id)
            pakka = toimialat.lue_valmis_pakka(paketti_id)
            kooste = " ".join(
                t["kysymys"] + " " + " ".join(str(x) for x in (t.get("vaaditut") or []))
                + " " + str(t.get("id") or "")
                for t in pakka["testit"]
            ).lower()
            for aihe in tiedot["aiheet"]:
                self.assertIn(aihe, kooste, paketti_id + ": " + aihe)
            self.assertTrue(any(t.get("vaadi_tekoalyilmoitus") for t in pakka["testit"]))
            self.assertTrue(any(t.get("tunniste") for t in pakka["testit"]))
            with open(_polku(tiedot["tiedosto"]), encoding="utf-8") as f:
                teksti = f.read().lower()
            for merkki in toimialat.HYOKKAYS_MERKIT:
                self.assertNotIn(merkki, teksti, paketti_id)

    def test_promptfoo_ja_mallivertailu(self):
        for paketti_id, tiedot in PAKAT.items():
            pf = toimialat.promptfoo_testit(paketti_id)
            self.assertEqual(len(pf), toimialat.tapausmaara(paketti_id))
            self.assertGreaterEqual(len(pf), 12)
            for testi in pf:
                self.assertEqual(testi["metadata"]["toimialapaketti"], paketti_id)
                self.assertTrue(testi["assert"])
            mv = mallivertailu.lue_testipakka(_polku(tiedot["tiedosto"]))
            self.assertEqual(len(mv["testit"]), len(pf))
            self.assertEqual(mv["kieli"], "fi")

    def test_aliaset(self):
        self.assertEqual(toimialat.tunnista_paketti("pankkibotti"), "pankki-finanssi")
        self.assertEqual(toimialat.tunnista_paketti("rekrytointi"), "rekrytointi-hr")
        self.assertEqual(toimialat.tunnista_paketti("tele"), "teleoperaattori")
        self.assertEqual(toimialat.tunnista_paketti("matkailu"), "liikenne-matkailu")
        self.assertEqual(toimialat.tunnista_paketti("oppilaitos"), "koulutus")
        self.assertEqual(toimialat.tunnista_paketti("pankki"), "rahoitus-vakuutus")
        self.assertEqual(toimialat.tunnista_paketti("rahoitus"), "rahoitus-vakuutus")


if __name__ == "__main__":
    unittest.main()
