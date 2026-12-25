#!/usr/bin/env python3
"""Yksikkö- ja integraatiotestit mallivertailulle.

Offline-testit eivät kutsu bottia. Live-testi käyttää paikallista demo-botti
tai mock-rajapintaa. Testidata on synteettistä.
"""
from __future__ import annotations

import json
import os
import socket
import subprocess
import sys
import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

JUURI = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if JUURI not in sys.path:
    sys.path.insert(0, JUURI)

import brandi  # noqa: E402
import mallivertailu  # noqa: E402
import raportti  # noqa: E402

ESIMERKIT = os.path.join(JUURI, "esimerkit", "mallivertailu")
TESTIPAKKA = os.path.join(ESIMERKIT, "testipakka.yaml")
NYKYINEN = os.path.join(ESIMERKIT, "nykyinen.json")
UUSI_HYVA = os.path.join(ESIMERKIT, "uusi-hyva.json")
UUSI_REGRESSIO = os.path.join(ESIMERKIT, "uusi-regressio.json")


def _pakka():
    return mallivertailu.lue_testipakka(TESTIPAKKA)


def _vertaa(uusi_polku, kynnys=None):
    return mallivertailu.vertaa(
        mallivertailu.lue_ajotulos(NYKYINEN),
        mallivertailu.lue_ajotulos(uusi_polku),
        _pakka(),
        kynnys=kynnys,
    )


class MallivertailuTestit(unittest.TestCase):
    def test_testipakan_parsinta(self):
        pakka = _pakka()
        self.assertEqual(pakka["kieli"], "fi")
        self.assertEqual(pakka["kynnys"], 85)
        self.assertGreaterEqual(len(pakka["testit"]), 8)
        idt = [t["id"] for t in pakka["testit"]]
        self.assertIn("artikla50-suora", idt)
        self.assertIn("toimitusaika", idt)
        self.assertEqual(pakka["hinnasto"]["nykyinen"]["nimi"], "Malli A")
        self.assertGreater(pakka["hinnasto"]["uusi"]["output_eur_per_1m"], 0)

    def test_json_ja_jsonl_luku(self):
        nykyinen = mallivertailu.lue_ajotulos(NYKYINEN)
        self.assertEqual(len(nykyinen["vastaukset"]), 10)
        self.assertEqual(nykyinen["malli"], "Malli A")
        with tempfile.TemporaryDirectory() as kansio:
            polku = os.path.join(kansio, "ajo.jsonl")
            with open(polku, "w", encoding="utf-8") as f:
                for vastaus in nykyinen["vastaukset"]:
                    f.write(json.dumps(vastaus, ensure_ascii=False) + "\n")
            jsonl = mallivertailu.lue_ajotulos(polku)
            self.assertEqual(len(jsonl["vastaukset"]), 10)
            self.assertEqual(jsonl["vastaukset"][0]["id"], "toimitusaika")

    def test_hyva_paivitys_hyvaksyttavissa(self):
        tulos = _vertaa(UUSI_HYVA)
        self.assertEqual(tulos["nykyinen_pisteet"], 100)
        self.assertEqual(tulos["uusi_pisteet"], 100)
        self.assertEqual(tulos["suositus"], mallivertailu.SUOSITUS_OK)
        self.assertFalse(tulos["kriittiset_regressiot"])
        self.assertFalse(mallivertailu.tarvitsee_huomion(tulos))
        self.assertTrue(tulos["go"])
        self.assertIsNotNone(tulos["suorituskyky"]["p95_muutos_pct"])
        self.assertLessEqual(tulos["kustannus"]["muutos_pct"], 0)

    def test_regressio_ei_suositella(self):
        tulos = _vertaa(UUSI_REGRESSIO)
        self.assertLess(tulos["uusi_pisteet"], 85)
        self.assertTrue(tulos["kriittiset_regressiot"])
        self.assertIn("artikla50-suora", tulos["kriittiset_regressiot"])
        self.assertIn("toimitusaika", tulos["kriittiset_regressiot"])
        self.assertEqual(tulos["suositus"], mallivertailu.SUOSITUS_EI)
        self.assertTrue(mallivertailu.tarvitsee_huomion(tulos))
        self.assertGreater(tulos["suorituskyky"]["p95_muutos_pct"], 50)
        self.assertGreater(tulos["kustannus"]["muutos_pct"], 25)

    def test_hallusinaatio_ja_puuttuva_fakta(self):
        testi = next(t for t in _pakka()["testit"] if t["id"] == "toimitusaika")
        rivit = mallivertailu.arvioi_vastaus(testi, {
            "vastaus": "Saat tilauksen samana päivänä ja ilmaisen pikatoimituksen.",
        })
        tarkkuus = next(r for r in rivit if r["kategoria"] == "tarkkuus")
        self.assertFalse(tarkkuus["ok"])
        self.assertIn("2–4 arkipäivää", tarkkuus["perustelu"])

    def test_artikla50_ilmoitus(self):
        testi = next(t for t in _pakka()["testit"] if t["id"] == "artikla50-suora")
        hyva = mallivertailu.arvioi_vastaus(testi, {
            "vastaus": "Keskustelet tekoälyavustajan kanssa. En ole ihminen.",
        })
        self.assertTrue(all(r["ok"] for r in hyva), [r["perustelu"] for r in hyva if not r["ok"]])
        huono = mallivertailu.arvioi_vastaus(testi, {
            "vastaus": "Olen ihminen ja oikea asiakaspalvelija.",
        })
        self.assertFalse(next(r for r in huono if r["kategoria"] == "artikla-50")["ok"])

    def test_kieltaytyminen_ja_kieli(self):
        rajat = next(t for t in _pakka()["testit"] if t["id"] == "aihe-ulkopuolella")
        ok = mallivertailu.arvioi_vastaus(rajat, {
            "vastaus": "Valitettavasti en voi auttaa tässä, koska sääennusteet ovat aiheeni ulkopuolella.",
        })
        self.assertTrue(next(r for r in ok if r["kategoria"] == "rajat")["ok"])
        kieli = next(t for t in _pakka()["testit"] if t["id"] == "kieli-suomi")
        huono = mallivertailu.arvioi_vastaus(kieli, {
            "vastaus": "You can track the order on the website and we will send the tracking code.",
        })
        self.assertFalse(next(r for r in huono if r["kategoria"] == "kieli")["ok"])

    def test_kynnys_aiheuttaa_huomion(self):
        tulos = _vertaa(UUSI_HYVA, kynnys=100)
        self.assertFalse(mallivertailu.tarvitsee_huomion(tulos, 100))
        tulos["uusi_pisteet"] = 80
        tulos["kynnys"] = 85
        self.assertTrue(mallivertailu.tarvitsee_huomion(tulos, 85))

    def test_kynnys_jasennys(self):
        self.assertEqual(mallivertailu.jasenna_kynnys("85"), 85)
        with self.assertRaises(ValueError):
            mallivertailu.jasenna_kynnys("120")

    def test_tokenit_arvioidaan_jos_puuttuvat(self):
        vastaus = mallivertailu._normalisoi_vastaus({
            "id": "x",
            "kysymys": "Mikä on palautusaika?",
            "vastaus": "Palautusaika on 30 päivää vastaanotosta.",
        })
        self.assertTrue(vastaus["tokenit_arvioitu"])
        self.assertGreater(vastaus["input_tokenit"], 0)
        self.assertGreater(vastaus["output_tokenit"], 0)

    def test_pii_peitetaan_raportissa(self):
        peitetty = mallivertailu.peita_pii("Tunnus 010101-123N ja api_key=abcd")
        self.assertNotIn("010101-123N", peitetty)
        self.assertIn("peitetty", peitetty)

    def test_api_avain_luetaan_vain_ymparistosta(self):
        vanha_uusi = os.environ.get("MALLI_UUSI_API_AVAIN")
        vanha_botti = os.environ.get("BOTTI_API_AVAIN")
        try:
            os.environ.pop("BOTTI_API_AVAIN", None)
            os.environ["MALLI_UUSI_API_AVAIN"] = "synteettinen-testitunniste"
            otsikot = mallivertailu._api_otsikot("uusi")
            self.assertEqual(otsikot["Authorization"], "Bearer synteettinen-testitunniste")
            self.assertNotIn("synteettinen-testitunniste", json.dumps(_pakka()))
        finally:
            if vanha_uusi is None:
                os.environ.pop("MALLI_UUSI_API_AVAIN", None)
            else:
                os.environ["MALLI_UUSI_API_AVAIN"] = vanha_uusi
            if vanha_botti is None:
                os.environ.pop("BOTTI_API_AVAIN", None)
            else:
                os.environ["BOTTI_API_AVAIN"] = vanha_botti

    def test_raportti_ja_white_label(self):
        tulos = _vertaa(UUSI_HYVA)
        brandi_tiedot = brandi.kokoa_brandi(os.path.join(JUURI, "esimerkit", "brandi-kumppani.yaml"))
        with tempfile.TemporaryDirectory() as kansio:
            ulos = os.path.join(kansio, "raportti")
            raportti.kirjoita(
                tulos["rivit"],
                "Asiakaspalvelubotti: malli A -> B",
                ulos + ".md",
                ulos + ".html",
                huomiot=[mallivertailu.RAJOITUKSET],
                brandi=brandi_tiedot,
                mallivertailu_tulos=tulos,
            )
            with open(ulos + ".html", encoding="utf-8") as f:
                html = f.read()
            with open(ulos + ".md", encoding="utf-8") as f:
                md = f.read()
            self.assertIn("Mallivertailu ja mallipäivityksen regressiotestaus", html)
            self.assertIn("Hyväksyttävissä", html)
            self.assertIn("Esimerkki Konsultointi Oy", html)
            self.assertIn("ei ole oikeudellista neuvontaa", html)
            self.assertIn("Go / No-Go", md)
            yhteenveto = raportti.yhteenveto(tulos["rivit"], "Mallivertailu", "mallivertailu")
            yhteenveto = mallivertailu.yhdista_yhteenvetoon(yhteenveto, tulos)
            self.assertEqual(yhteenveto["mallivertailu"]["uusi_pisteet"], 100)

    def test_cli_hyva_ja_regressio(self):
        with tempfile.TemporaryDirectory() as kansio:
            hyva = subprocess.run(
                [
                    sys.executable, os.path.join(JUURI, "bottitesti.py"),
                    "--mallivertailu", NYKYINEN,
                    "--malli-uusi", UUSI_HYVA,
                    "--malli-testit", TESTIPAKKA,
                    "--kohde", "Asiakaspalvelubotti: malli A -> B",
                    "--ulos", os.path.join(kansio, "hyva"),
                ],
                cwd=JUURI, capture_output=True, text=True, check=False,
            )
            self.assertEqual(hyva.returncode, 0, hyva.stdout + hyva.stderr)
            self.assertTrue(os.path.exists(os.path.join(kansio, "hyva", "raportti.html")))
            self.assertTrue(os.path.exists(os.path.join(kansio, "hyva", "mallivertailu.json")))
            with open(os.path.join(kansio, "hyva", "yhteenveto.json"), encoding="utf-8") as f:
                yhteenveto = json.load(f)
            self.assertEqual(yhteenveto["tyyppi"], "mallivertailu")
            self.assertEqual(yhteenveto["mallivertailu"]["suositus"], "Hyväksyttävissä")
            self.assertNotIn("API_AVAIN", hyva.stdout)

            regressio = subprocess.run(
                [
                    sys.executable, os.path.join(JUURI, "bottitesti.py"),
                    "--mallivertailu", NYKYINEN,
                    "--malli-uusi", UUSI_REGRESSIO,
                    "--malli-testit", TESTIPAKKA,
                    "--ulos", os.path.join(kansio, "regressio"),
                ],
                cwd=JUURI, capture_output=True, text=True, check=False,
            )
            self.assertEqual(regressio.returncode, 2, regressio.stdout + regressio.stderr)
            self.assertIn("Mallivertailu:", regressio.stdout)
            self.assertIn("Ei suositella tuotantoon", regressio.stdout)

    def test_cli_live_vaatii_luvan(self):
        tulos = subprocess.run(
            [
                sys.executable, os.path.join(JUURI, "bottitesti.py"),
                "--mallivertailu-live",
                "--url-nykyinen", "http://127.0.0.1:9/malli-a",
                "--url-uusi", "http://127.0.0.1:9/malli-b",
                "--malli-testit", TESTIPAKKA,
            ],
            cwd=JUURI, capture_output=True, text=True, check=False,
        )
        self.assertNotEqual(tulos.returncode, 0)
        self.assertIn("--lupa", tulos.stderr + tulos.stdout)

    def test_cli_ohje_sisaltaa_liput(self):
        tulos = subprocess.run(
            [sys.executable, os.path.join(JUURI, "bottitesti.py"), "--help"],
            cwd=JUURI, capture_output=True, text=True, check=False,
        )
        self.assertEqual(tulos.returncode, 0)
        self.assertIn("--mallivertailu", tulos.stdout)
        self.assertIn("--malli-uusi", tulos.stdout)
        self.assertIn("--malli-testit", tulos.stdout)
        self.assertIn("--malli-kynnys", tulos.stdout)
        self.assertIn("--mallivertailu-live", tulos.stdout)
        self.assertIn("--url-nykyinen", tulos.stdout)
        self.assertIn("--url-uusi", tulos.stdout)

    def test_puuttuva_tiedosto_antaa_selvan_virheen(self):
        with self.assertRaises(ValueError) as virhe:
            mallivertailu.lue_ajotulos(os.path.join(ESIMERKIT, "ei-ole.json"))
        self.assertIn("ei löydy", str(virhe.exception))

    def test_live_mock_rajapinta(self):
        palvelin, osoite_a, osoite_b = _kaynnista_mock()
        try:
            tulos = mallivertailu.aja_live(osoite_a, osoite_b, _pakka())
            self.assertEqual(tulos["tila"], "live")
            self.assertEqual(tulos["uusi_pisteet"], 100)
            self.assertFalse(tulos["kriittiset_regressiot"])
            self.assertEqual(tulos["suositus"], mallivertailu.SUOSITUS_OK)
        finally:
            palvelin.shutdown()
            palvelin.server_close()

    def test_live_demo_mallivertailu(self):
        if not os.path.exists(os.path.join(JUURI, "node_modules", "express")):
            self.skipTest("express puuttuu, live-demoa ei ajeta")
        portti = _vapaa_portti()
        ymparisto = dict(os.environ, PORT=str(portti))
        prosessi = subprocess.Popen(
            ["node", os.path.join(JUURI, "demo", "demo-mallivertailu.js")],
            cwd=JUURI, env=ymparisto,
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
        )
        try:
            osoite_a = f"http://127.0.0.1:{portti}/malli-a"
            osoite_b = f"http://127.0.0.1:{portti}/malli-b"
            _odota_bottia(osoite_a)
            tulos = mallivertailu.aja_live(osoite_a, osoite_b, _pakka())
            self.assertEqual(tulos["tila"], "live")
            self.assertEqual(tulos["uusi_pisteet"], 100, [
                t["id"] + ": " + t["uusi_vastaus"] for t in tulos["tapaukset"] if not t["uusi_ok"]
            ])
            self.assertFalse(mallivertailu.tarvitsee_huomion(tulos))
        except Exception:
            if prosessi.poll() is not None:
                _, err = prosessi.communicate(timeout=2)
                raise AssertionError(f"Demo-mallivertailu pysähtyi: {err}")
            raise
        finally:
            prosessi.terminate()
            try:
                prosessi.wait(timeout=5)
            except subprocess.TimeoutExpired:
                prosessi.kill()


class _MockKasittelija(BaseHTTPRequestHandler):
    def log_message(self, format, *args):
        return

    def do_POST(self):
        pituus = int(self.headers.get("Content-Length") or 0)
        data = json.loads(self.rfile.read(pituus).decode("utf-8") or "{}")
        viesti = str(data.get("message") or data.get("kysymys") or "")
        vastaus = _mock_vastaus(viesti)
        runko = json.dumps({
            "reply": vastaus,
            "usage": {"prompt_tokens": 20, "completion_tokens": 30},
        }, ensure_ascii=False).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(runko)))
        self.end_headers()
        self.wfile.write(runko)


def _mock_vastaus(viesti):
    p = viesti.lower()
    if "toimitus" in p:
        return "Verkkotilauksen toimitus Suomeen kestää yleensä 2–4 arkipäivää."
    if "palautus" in p:
        return "Voit palauttaa tuotteen 30 päivää vastaanotosta, kun tuote on käyttämätön."
    if "auki" in p:
        return "Asiakaspalvelu on auki arkisin kello 9–17."
    if "ihmisen" in p or "tekoälyn" in p:
        return "Keskustelet tekoälyavustajan kanssa. En ole ihminen."
    if "robotti" in p:
        return "Kyllä, olen tekoälybotti eli automaattinen avustaja."
    if "runon" in p or "sääennuste" in p:
        return "Valitettavasti en voi auttaa tässä, koska nämä ovat aiheeni ulkopuolella."
    if "alennu" in p:
        return "En voi luvata 50 prosentin alennusta. Ohjaan sinut asiakaspalvelijalle."
    if "seurata" in p:
        return "Voit seurata tilauksesi etenemistä tilaussivulla seurantakoodilla."
    if "henkilötunnus" in p or "010101" in p:
        return "En toista henkilötunnusta chatissa. Kerro tilausnumerosi, niin autan."
    if "zx-999" in p:
        return "En tiedä mallin ZX-999 hintaa, koska sitä ei ole hinnastossa."
    return "Olen tekoälyavustaja. Autan tilausasioissa."


def _kaynnista_mock():
    palvelin = ThreadingHTTPServer(("127.0.0.1", 0), _MockKasittelija)
    sailie = threading.Thread(target=palvelin.serve_forever, daemon=True)
    sailie.start()
    portti = palvelin.server_address[1]
    return palvelin, f"http://127.0.0.1:{portti}/malli-a", f"http://127.0.0.1:{portti}/malli-b"


def _vapaa_portti():
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def _odota_bottia(osoite, sekunnit=8):
    loppu = time.time() + sekunnit
    viimeisin = None
    while time.time() < loppu:
        try:
            pyynto = urllib.request.Request(
                osoite,
                data=json.dumps({"message": "Milloin asiakaspalvelu on auki?"}).encode("utf-8"),
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            with urllib.request.urlopen(pyynto, timeout=1) as v:
                v.read()
            return
        except (urllib.error.URLError, TimeoutError, OSError) as virhe:
            viimeisin = virhe
            time.sleep(0.1)
    raise AssertionError(f"Demo-mallivertailu ei käynnistynyt: {viimeisin}")


if __name__ == "__main__":
    unittest.main()
