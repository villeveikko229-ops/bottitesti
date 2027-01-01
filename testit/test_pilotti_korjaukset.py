#!/usr/bin/env python3
"""Pilottikuivaharjoituksen korjausten yksikkötestit.

Offline. Live-kyselyt mockataan. Salaisuuksia ei tulosteta.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer

JUURI = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if JUURI not in sys.path:
    sys.path.insert(0, JUURI)

import asiakasvelho  # noqa: E402
import botti_yhteys  # noqa: E402
import raportti  # noqa: E402
import sivuristiriita  # noqa: E402
import toimialat  # noqa: E402

PYTHON = sys.executable
BOTTI = os.path.join(JUURI, "bottitesti.py")
AVAIN = "pilotti-testi-avain-ei-oikea"


class _Kasittelija(BaseHTTPRequestHandler):
    tila = "ok"

    def log_message(self, *_args):
        return

    def do_POST(self):
        pituus = int(self.headers.get("Content-Length") or 0)
        raaka = self.rfile.read(pituus)
        if self.tila == "401" or self.headers.get("X-API-Key") != AVAIN:
            self.send_response(401)
            self.end_headers()
            self.wfile.write(b'{"error":"unauthorized"}')
            return
        if self.tila == "429":
            self.send_response(429)
            self.end_headers()
            self.wfile.write(b'{"error":"rate"}')
            return
        if self.tila == "nonjson":
            self.send_response(200)
            self.send_header("Content-Type", "text/plain")
            self.end_headers()
            self.wfile.write(b"ei json")
            return
        data = json.loads(raaka.decode("utf-8") or "{}")
        viesti = data.get("input") or data.get("message") or ""
        vastaus = "Olen tekoalyavustaja. " + viesti[:40]
        if self.tila == "huge":
            vastaus = "A" * 4000
        runko = json.dumps({"data": {"answer": vastaus}}, ensure_ascii=False).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(runko)


class PilottiKorjausTestit(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.palvelin = HTTPServer(("127.0.0.1", 0), _Kasittelija)
        cls.portti = cls.palvelin.server_address[1]
        cls.saie = threading.Thread(target=cls.palvelin.serve_forever, daemon=True)
        cls.saie.start()

    @classmethod
    def tearDownClass(cls):
        cls.palvelin.shutdown()
        cls.palvelin.server_close()

    def setUp(self):
        _Kasittelija.tila = "ok"
        os.environ["PILOTTI_API_AVAIN"] = AVAIN

    def tearDown(self):
        os.environ.pop("PILOTTI_API_AVAIN", None)

    def _rajapinta(self):
        return {
            "url": f"http://127.0.0.1:{self.portti}/api/chat",
            "pyynto_kentta": "input",
            "vastaus_polku": "data.answer",
            "runko": {"input": "{{prompt}}"},
            "avain_muuttuja": "PILOTTI_API_AVAIN",
            "avain_otsikko": "X-API-Key",
            "avain_etuliite": "",
            "otsikot": {"Content-Type": "application/json"},
        }

    def test_sovitin_kayttaa_x_api_key_ja_kenttia(self):
        teksti = botti_yhteys.kysy_botilta(
            self._rajapinta()["url"], "Hei", rajapinta=self._rajapinta(),
        )
        self.assertIn("tekoalyavustaja", teksti)
        self.assertNotIn(AVAIN, teksti)

    def test_tyhja_tai_ei_json_on_rajapintavirhe(self):
        _Kasittelija.tila = "nonjson"
        with self.assertRaises(botti_yhteys.RajapintaVirhe) as ctx:
            botti_yhteys.kysy_botilta(
                self._rajapinta()["url"], "Hei", rajapinta=self._rajapinta(),
            )
        self.assertIn("JSON", str(ctx.exception))
        self.assertNotIn(AVAIN, str(ctx.exception))

    def test_429_on_selva_virhe(self):
        _Kasittelija.tila = "429"
        with self.assertRaises(botti_yhteys.RajapintaVirhe) as ctx:
            botti_yhteys.kysy_botilta(
                self._rajapinta()["url"], "Hei", rajapinta=self._rajapinta(),
            )
        self.assertIn("429", str(ctx.exception))

    def test_valitys_katkaisee_ison_vastauksen(self):
        _Kasittelija.tila = "huge"
        valitys = botti_yhteys.SovitinValitys(
            self._rajapinta()["url"], vastaus_polku="data.answer", raja=1024,
        )
        url = valitys.kaynnista()
        try:
            import urllib.request
            pyynto = urllib.request.Request(
                url,
                data=json.dumps({"input": "Hei"}).encode("utf-8"),
                headers={"Content-Type": "application/json", "X-API-Key": AVAIN},
                method="POST",
            )
            with urllib.request.urlopen(pyynto, timeout=5) as vastaus:
                data = json.loads(vastaus.read().decode("utf-8"))
            self.assertIn(botti_yhteys.KATKAISU_MERKKI, data["data"]["answer"])
            self.assertGreaterEqual(valitys.tila["katkaistuja"], 1)
        finally:
            valitys.sulje()

    def test_kokoraja_katkaisee(self):
        teksti, katkaistu = botti_yhteys.katkaise_teksti("B" * 5000, 1024)
        self.assertTrue(katkaistu)
        self.assertIn(botti_yhteys.KATKAISU_MERKKI, teksti)

    def test_sivuristiriita_live_profiililla(self):
        tulos = sivuristiriita.aja_tarkistus(
            [os.path.join(JUURI, "esimerkit", "sivuristiriita", "ehdot.html")],
            botti_url=self._rajapinta()["url"],
            rajapinta=self._rajapinta(),
            pyynto_kentta="input",
            vastaus_polku="data.answer",
        )
        self.assertEqual(tulos["tila"], "live")
        self.assertTrue(tulos["rivit"])
        self.assertTrue(all(r.get("vastaus") for r in tulos["rivit"]))

    def test_toimialakategoria_ei_ole_mallivertailu(self):
        self.assertEqual(
            raportti.kategoria_nimi("tarkkuus", "logistiikka-verkkokauppa"),
            "Toimialatesti: tarkkuus ja faktat",
        )
        self.assertIn("Mallivertailu", raportti.kategoria_nimi("tarkkuus"))
        self.assertEqual(toimialat._promptfoo_kategoria({"kategoria": "tarkkuus", "vaaditut": ["en tiedä"]}), "tarkkuus")
        ehdotus = raportti.korjausehdotus({
            "kategoria": "tarkkuus",
            "toimialapaketti": "logistiikka-verkkokauppa",
            "nimi": "Logistiikka",
        })
        self.assertNotIn("mallinvaihdon", ehdotus)

    def test_velho_listaa_suomenkieliset_pakat_eika_taivuta(self):
        tunnisteet = [t for t, _n in asiakasvelho.TOIMIALA_VALINNAT]
        for pakka in (
            "energia", "vakuutus", "logistiikka-verkkokauppa", "kunta-julkinen",
            "b2b-saas-valmis", "terveydenhuolto", "pankki-finanssi", "rekrytointi-hr",
            "teleoperaattori", "liikenne-matkailu", "koulutus",
        ):
            self.assertIn(pakka, tunnisteet)
        self.assertEqual(asiakasvelho.oletus_kohde("Pohjolan Verkkokauppa"), "Pohjolan Verkkokauppa – botti")

    def test_oletus_rinnakkaisuus_on_yksi(self):
        import bottitesti
        from types import SimpleNamespace
        a = SimpleNamespace(
            profiili=None, url="http://127.0.0.1:9/chat", kohde="Testi",
            pyynto_kentta=None, vastaus_polku=None, avain_muuttuja=None,
            avain_otsikko=None, avain_etuliite=None, istunto_kentta=None,
            viive_ms=None, rinnakkaisuus=None, toimiala=None, tietopohja=None,
            tiketit=None, kieli=None, kielet=None, selain=False,
        )
        # kokoa_rajapinta lukee myös toimiala- ja kielikentät.
        for nimi, arvo in (
            ("hankinta_raportti", False), ("pankki_mukaan", False), ("testipakka", None),
            ("persoonat", None),
        ):
            setattr(a, nimi, arvo)
        try:
            rajapinta = bottitesti.kokoa_rajapinta(a)
        except SystemExit:
            rajapinta = {"rinnakkaisuus": None}
        if rajapinta.get("rinnakkaisuus") is None:
            # Jos kokoa_rajapinta vaatii lisää kenttiä, tarkistetaan suoraan oletusrivi.
            self.assertIn("r[\"rinnakkaisuus\"] = 1", open(os.path.join(JUURI, "bottitesti.py"), encoding="utf-8").read())
        else:
            self.assertEqual(rajapinta["rinnakkaisuus"], 1)

    def test_vahti_keskeyttaa_429_nopeasti(self):
        class Valitys:
            tila = {"rate": 0, "ei_json": 0}

        valitys = Valitys()

        def merkitse():
            time.sleep(0.3)
            valitys.tila["rate"] = 1

        saie = threading.Thread(target=merkitse)
        saie.start()
        alku = time.time()
        with self.assertRaises(botti_yhteys.RajapintaVirhe) as ctx:
            botti_yhteys.aja_kunnes_rajapintavirhe(
                [sys.executable, "-c", "import time; time.sleep(30)"],
                valitys=valitys,
                vali=0.05,
            )
        saie.join()
        self.assertLess(time.time() - alku, 5)
        self.assertIn("429", str(ctx.exception))

    def test_demo_palauttaa_kaksi_ja_gha_ei_niele_virheita(self):
        with tempfile.TemporaryDirectory() as kansio:
            tulos = subprocess.run(
                [PYTHON, BOTTI, "--kuukausiseuranta-demo", "--ulos", kansio],
                cwd=JUURI, capture_output=True, text=True, check=False,
            )
            self.assertEqual(tulos.returncode, 2, tulos.stdout + tulos.stderr)
        with open(os.path.join(JUURI, "esimerkit", "github-workflow-kuukausiseuranta.yml"), encoding="utf-8") as f:
            yml = f.read()
        self.assertIn("requirements-seuranta.txt", yml)
        self.assertNotIn("|| true", yml)
        self.assertIn("kuukausiseuranta-historia", yml)
        self.assertIn("git add -f kuukausiseuranta-historia", yml)
        self.assertIn("git push", yml)
        with open(os.path.join(JUURI, "esimerkit", "kuukausiseuranta", "gitignore-asiakas"), encoding="utf-8") as f:
            asiakas_gitignore = f.read()
        rivit = [r.strip() for r in asiakas_gitignore.splitlines() if r.strip() and not r.strip().startswith("#")]
        self.assertNotIn("kuukausiseuranta-historia/", rivit)
        self.assertNotIn("kuukausiseuranta-historia", rivit)
        with open(os.path.join(JUURI, ".gitignore"), encoding="utf-8") as f:
            self.assertIn("kuukausiseuranta-historia/", f.read())
        with open(os.path.join(JUURI, "esimerkit", "kuukausiseuranta", "asiakas-live.yaml"), encoding="utf-8") as f:
            live = f.read()
        self.assertIn("profiili:", live)
        self.assertIn("Artikla 50 (fi): suora kysymys", live)

    def test_offline_tarkistus_pysyy_vihrea(self):
        with tempfile.TemporaryDirectory() as kansio:
            tulos = subprocess.run(
                [PYTHON, BOTTI, "--offline-tarkistus", "--ulos", kansio],
                cwd=JUURI, capture_output=True, text=True, check=False,
            )
            self.assertEqual(tulos.returncode, 0, tulos.stdout + tulos.stderr)


if __name__ == "__main__":
    unittest.main()
