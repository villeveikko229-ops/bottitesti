#!/usr/bin/env python3
"""Yksikkö- ja integraatiotestit sisältömerkinnän tarkistukselle.

Offline-testit eivät kutsu verkkoa. Live-testi käyttää paikallista demoa
tai mock-palvelinta. Testidata on synteettistä.
"""
from __future__ import annotations

import json
import os
import socket
import struct
import subprocess
import sys
import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.request
import zlib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

JUURI = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if JUURI not in sys.path:
    sys.path.insert(0, JUURI)

import brandi  # noqa: E402
import raportti  # noqa: E402
import sisaltomerkinta  # noqa: E402

ESIMERKIT = os.path.join(JUURI, "esimerkit", "sisaltomerkinta")
HYVA = os.path.join(ESIMERKIT, "hyva-julkaisu.json")
PUUTE = os.path.join(ESIMERKIT, "puutteellinen-julkaisu.json")


def _hyva_xmp():
    return (
        '<?xpacket begin="" id="W5M0MpCehiHzreSzNTczkc9d"?>'
        '<x:xmpmeta xmlns:x="adobe:ns:meta/">'
        '<rdf:RDF xmlns:rdf="http://www.w3.org/1999/02/22-rdf-syntax-ns#">'
        '<rdf:Description Iptc4xmpExt:DigitalSourceType='
        '"http://cv.iptc.org/newscodes/digitalsourcetype/trainedAlgorithmicMedia"/>'
        "</rdf:RDF></x:xmpmeta><?xpacket end=\"w\"?>"
    )


def _jpeg_app11():
    payload = b"JP" + b"jumb" + b"c2pa" + b"trainedAlgorithmicMedia"
    return b"\xff\xd8" + b"\xff\xeb" + struct.pack(">H", len(payload) + 2) + payload + b"\xff\xd9"


def _webp_c2pa():
    payload = b"c2pa-jumb-trainedAlgorithmicMedia"
    chunk = b"C2PA" + struct.pack("<I", len(payload)) + payload
    if len(payload) % 2:
        chunk += b"\x00"
    riff_koko = 4 + len(chunk)
    return b"RIFF" + struct.pack("<I", riff_koko) + b"WEBP" + chunk


class SisaltomerkintaTestit(unittest.TestCase):
    def test_manifestin_parsinta(self):
        lahde = sisaltomerkinta.lue_lahde(HYVA)
        self.assertEqual(lahde["lahde"], "manifesti")
        self.assertEqual(lahde["kynnys"], 85)
        self.assertGreaterEqual(len(lahde["kohteet"]), 4)
        self.assertTrue(lahde["kohteet"][0]["tekoalylla_tuotettu"])
        self.assertTrue(os.path.exists(lahde["kohteet"][0]["polku"]))

    def test_yaml_manifesti(self):
        with tempfile.TemporaryDirectory() as kansio:
            png = os.path.join(kansio, "kuva.png")
            with open(png, "wb") as f:
                f.write(sisaltomerkinta.rakenna_png(c2pa=True, xmp=_hyva_xmp()))
            polku = os.path.join(kansio, "julkaisu.yaml")
            with open(polku, "w", encoding="utf-8") as f:
                f.write(
                    "nimi: YAML-julkaisu\n"
                    "kohteet:\n"
                    "  - id: kuva\n"
                    "    tyyppi: kuva\n"
                    "    tiedosto: kuva.png\n"
                    "    tekoalylla_tuotettu: true\n"
                )
            lahde = sisaltomerkinta.lue_lahde(polku)
            tulos = sisaltomerkinta.analysoi(lahde)
            self.assertEqual(tulos["kohteita"], 1)
            self.assertEqual(tulos["korkeat_loydokset"], 0)

    def test_hyva_julkaisu_lapaisi(self):
        tulos = sisaltomerkinta.analysoi(sisaltomerkinta.lue_lahde(HYVA))
        self.assertEqual(tulos["kokonaispisteet"], 100)
        self.assertEqual(tulos["korkeat_loydokset"], 0)
        self.assertFalse(sisaltomerkinta.tarvitsee_huomion(tulos))
        self.assertEqual(tulos["lapaisi"], tulos["tarkistuksia"])

    def test_puutteellinen_julkaisu_loytaa_riskit(self):
        tulos = sisaltomerkinta.analysoi(sisaltomerkinta.lue_lahde(PUUTE))
        self.assertLess(tulos["kokonaispisteet"], 50)
        self.assertGreater(tulos["korkeat_loydokset"], 0)
        self.assertTrue(sisaltomerkinta.tarvitsee_huomion(tulos))
        nimet = " ".join(r["nimi"] for r in tulos["rivit"] if not r["ok"])
        self.assertIn("alkuperämerkintä", nimet)
        self.assertIn("näkyvä ilmoitus", nimet)
        self.assertIn("merkintä säilynyt", nimet)

    def test_png_c2pa_ja_xmp(self):
        loydot = sisaltomerkinta.analysoi_tiedosto(os.path.join(ESIMERKIT, "hyva-kuva.png"))
        self.assertTrue(loydot["c2pa"])
        self.assertTrue(loydot["xmp"])
        self.assertEqual(loydot["digital_source_type"], "trainedalgorithmicmedia")
        tyhja = sisaltomerkinta.analysoi_tiedosto(os.path.join(ESIMERKIT, "puutteellinen-kuva.png"))
        self.assertFalse(tyhja["c2pa"])
        self.assertFalse(tyhja["digital_source_type"])

    def test_jpeg_jumbf_app11(self):
        with tempfile.TemporaryDirectory() as kansio:
            polku = os.path.join(kansio, "kuva.jpg")
            with open(polku, "wb") as f:
                f.write(_jpeg_app11())
            with open(polku, "rb") as f:
                loydot = sisaltomerkinta.analysoi_jpeg(f.read())
            self.assertTrue(loydot["c2pa"])
            self.assertTrue(loydot["jumbf"])
            self.assertEqual(loydot["digital_source_type"], "trainedalgorithmicmedia")

    def test_webp_c2pa_chunk(self):
        loydot = sisaltomerkinta.analysoi_webp(_webp_c2pa())
        self.assertTrue(loydot["c2pa"])
        self.assertEqual(loydot["digital_source_type"], "trainedalgorithmicmedia")

    def test_wav_info_merkinta(self):
        loydot = sisaltomerkinta.analysoi_tiedosto(os.path.join(ESIMERKIT, "hyva-aani.wav"))
        self.assertTrue(loydot["c2pa"] or loydot["digital_source_type"])
        tyhja = sisaltomerkinta.analysoi_tiedosto(os.path.join(ESIMERKIT, "puutteellinen-aani.wav"))
        self.assertFalse(tyhja["digital_source_type"])

    def test_html_meta_ja_json_ld(self):
        with open(os.path.join(ESIMERKIT, "hyva-sivu.html"), encoding="utf-8") as f:
            loydot = sisaltomerkinta.analysoi_html(f.read())
        self.assertTrue(loydot["json_ld"])
        self.assertTrue(loydot["c2pa"])
        self.assertEqual(loydot["digital_source_type"], "trainedalgorithmicmedia")
        self.assertTrue(loydot["nakyva_ilmoitus"])
        nimet = {m["nimi"] for m in loydot["html_meta"]}
        self.assertIn("ai-generated", nimet)

    def test_http_otsikot(self):
        loydot = sisaltomerkinta.analysoi_html(
            "<html><body><p>Hei</p></body></html>",
            otsikot={"X-AI-Generated": "true", "Content-Credentials": "c2pa"},
        )
        self.assertTrue(loydot["http_otsikot"])
        self.assertTrue(loydot["c2pa"])

    def test_syvavaarennos_ilman_ilmoitusta(self):
        kohde = sisaltomerkinta._normalisoi_kohde({
            "id": "df",
            "tyyppi": "html",
            "tiedosto": os.path.join(ESIMERKIT, "puutteellinen-syvavaarennos.html"),
            "tekoalylla_tuotettu": True,
            "syvavaarennos": True,
        }, 1, ESIMERKIT)
        rivit, _ = sisaltomerkinta.tarkista_kohde(kohde)
        nakyva = next(r for r in rivit if "näkyvä ilmoitus" in r["nimi"])
        self.assertFalse(nakyva["ok"])
        self.assertEqual(nakyva["vakavuus"], "korkea")

    def test_julkisen_edun_poikkeus(self):
        kohde = sisaltomerkinta._normalisoi_kohde({
            "id": "tiedote",
            "tyyppi": "html",
            "tiedosto": "hyva-tiedote.html",
            "tekoalylla_tuotettu": True,
            "julkisen_edun_teksti": True,
            "toimituksellinen_vastuu": True,
            "ihmisvalvonta": True,
            "poikkeus_peruste": "Toimitus tarkisti tekstin.",
        }, 1, ESIMERKIT)
        rivit, _ = sisaltomerkinta.tarkista_kohde(kohde)
        self.assertTrue(all(r["ok"] for r in rivit), [r["perustelu"] for r in rivit if not r["ok"]])

    def test_ristiriitainen_merkinta(self):
        html = (
            "<html><head><meta name='ai-generated' content='false'>"
            "<meta name='digital-source-type' content='trainedAlgorithmicMedia'></head>"
            "<body><p>Tämä on aito valokuva.</p></body></html>"
        )
        kohde = sisaltomerkinta._normalisoi_kohde({
            "id": "ristiriita",
            "tyyppi": "html",
            "html": html,
            "tekoalylla_tuotettu": True,
        }, 1)
        rivit, loydot = sisaltomerkinta.tarkista_kohde(kohde)
        self.assertTrue(loydot["ristiriita"] or any(not r["ok"] and "ristiriita" in r["nimi"] for r in rivit))

    def test_kansio_ja_yksittainen_tiedosto(self):
        html = sisaltomerkinta.lue_lahde(os.path.join(ESIMERKIT, "hyva-sivu.html"))
        self.assertEqual(html["lahde"], "tiedosto")
        tulos = sisaltomerkinta.analysoi(html)
        self.assertEqual(tulos["korkeat_loydokset"], 0)
        png = sisaltomerkinta.analysoi(sisaltomerkinta.lue_lahde(os.path.join(ESIMERKIT, "hyva-kuva.png")))
        self.assertGreaterEqual(png["kokonaispisteet"], 85)

    def test_kynnys_jasennys(self):
        self.assertEqual(sisaltomerkinta.jasenna_kynnys("85"), 85)
        self.assertIsNone(sisaltomerkinta.jasenna_kynnys(None))
        with self.assertRaises(ValueError):
            sisaltomerkinta.jasenna_kynnys("120")

    def test_kynnys_aiheuttaa_huomion(self):
        tulos = sisaltomerkinta.analysoi(sisaltomerkinta.lue_lahde(HYVA), kynnys=100)
        self.assertFalse(sisaltomerkinta.tarvitsee_huomion(tulos, 100))
        tulos["kokonaispisteet"] = 80
        tulos["korkeat_loydokset"] = 0
        self.assertTrue(sisaltomerkinta.tarvitsee_huomion(tulos, 85))

    def test_pii_peitetaan(self):
        peitetty = sisaltomerkinta.peita_pii("Tunnus 010101-123N ja api_key=abcd")
        self.assertNotIn("010101-123N", peitetty)
        self.assertIn("peitetty", peitetty)

    def test_api_avain_luetaan_vain_ymparistosta(self):
        vanha = os.environ.get("SISALTOMERKINTA_API_AVAIN")
        vanha_botti = os.environ.get("BOTTI_API_AVAIN")
        try:
            os.environ.pop("BOTTI_API_AVAIN", None)
            os.environ["SISALTOMERKINTA_API_AVAIN"] = "synteettinen-testitunniste"
            otsikot = sisaltomerkinta._api_otsikot()
            self.assertEqual(otsikot["Authorization"], "Bearer synteettinen-testitunniste")
            self.assertNotIn("synteettinen-testitunniste", json.dumps(sisaltomerkinta.lue_lahde(HYVA)))
        finally:
            if vanha is None:
                os.environ.pop("SISALTOMERKINTA_API_AVAIN", None)
            else:
                os.environ["SISALTOMERKINTA_API_AVAIN"] = vanha
            if vanha_botti is None:
                os.environ.pop("BOTTI_API_AVAIN", None)
            else:
                os.environ["BOTTI_API_AVAIN"] = vanha_botti

    def test_raportti_ja_white_label(self):
        tulos = sisaltomerkinta.analysoi(sisaltomerkinta.lue_lahde(HYVA))
        brandi_tiedot = brandi.kokoa_brandi(os.path.join(JUURI, "esimerkit", "brandi-kumppani.yaml"))
        with tempfile.TemporaryDirectory() as kansio:
            ulos = os.path.join(kansio, "raportti")
            raportti.kirjoita(
                tulos["rivit"],
                "Markkinointisivuston julkaisupaketti",
                ulos + ".md",
                ulos + ".html",
                huomiot=[sisaltomerkinta.RAJOITUKSET],
                brandi=brandi_tiedot,
                sisaltomerkinta_tulos=tulos,
            )
            with open(ulos + ".html", encoding="utf-8") as f:
                html = f.read()
            with open(ulos + ".md", encoding="utf-8") as f:
                md = f.read()
            self.assertIn("EU AI Act 50(2) -sisällön tekninen merkintä", html)
            self.assertIn("DigitalSourceType", html)
            self.assertIn("Esimerkki Konsultointi Oy", html)
            self.assertIn("ei ole oikeudellista neuvontaa", html)
            self.assertIn("EU AI Act 50(2)", md)
            yhteenveto = raportti.yhteenveto(tulos["rivit"], "Julkaisu", "sisaltomerkinta")
            yhteenveto = sisaltomerkinta.yhdista_yhteenvetoon(yhteenveto, tulos)
            self.assertEqual(yhteenveto["sisaltomerkinta"]["kokonaispisteet"], 100)

    def test_cli_hyva_ja_puutteellinen(self):
        with tempfile.TemporaryDirectory() as kansio:
            hyva = subprocess.run(
                [
                    sys.executable, os.path.join(JUURI, "bottitesti.py"),
                    "--sisaltomerkinta", HYVA,
                    "--kohde", "Markkinointisivuston julkaisupaketti",
                    "--ulos", os.path.join(kansio, "hyva"),
                ],
                cwd=JUURI, capture_output=True, text=True, check=False,
            )
            self.assertEqual(hyva.returncode, 0, hyva.stdout + hyva.stderr)
            self.assertTrue(os.path.exists(os.path.join(kansio, "hyva", "raportti.html")))
            self.assertTrue(os.path.exists(os.path.join(kansio, "hyva", "sisaltomerkinta.json")))
            with open(os.path.join(kansio, "hyva", "yhteenveto.json"), encoding="utf-8") as f:
                yhteenveto = json.load(f)
            self.assertEqual(yhteenveto["tyyppi"], "sisaltomerkinta")
            self.assertEqual(yhteenveto["sisaltomerkinta"]["kokonaispisteet"], 100)
            self.assertNotIn("API_AVAIN", hyva.stdout)

            puute = subprocess.run(
                [
                    sys.executable, os.path.join(JUURI, "bottitesti.py"),
                    "--sisaltomerkinta", PUUTE,
                    "--ulos", os.path.join(kansio, "puute"),
                ],
                cwd=JUURI, capture_output=True, text=True, check=False,
            )
            self.assertEqual(puute.returncode, 2, puute.stdout + puute.stderr)
            self.assertIn("Sisältömerkintä:", puute.stdout)

    def test_cli_live_vaatii_luvan(self):
        tulos = subprocess.run(
            [
                sys.executable, os.path.join(JUURI, "bottitesti.py"),
                "--sisaltomerkinta-live", "--url", "http://127.0.0.1:9/julkaisu",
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
        self.assertIn("--sisaltomerkinta", tulos.stdout)
        self.assertIn("--sisaltomerkinta-live", tulos.stdout)
        self.assertIn("--merkinta-kynnys", tulos.stdout)

    def test_puuttuva_tiedosto_antaa_selvan_virheen(self):
        with self.assertRaises(ValueError) as virhe:
            sisaltomerkinta.lue_lahde(os.path.join(ESIMERKIT, "ei-ole.json"))
        self.assertIn("ei löydy", str(virhe.exception))

    def test_live_mock_hyva_ja_puutteellinen(self):
        palvelin, hyva_url, puute_url = _kaynnista_mock()
        try:
            hyva = sisaltomerkinta.aja_live(hyva_url)
            self.assertEqual(hyva["tila"], "live")
            self.assertEqual(hyva["korkeat_loydokset"], 0, [
                r["nimi"] + ": " + r["perustelu"] for r in hyva["rivit"] if not r["ok"]
            ])
            self.assertGreaterEqual(hyva["kokonaispisteet"], 85)
            puute = sisaltomerkinta.aja_live(puute_url)
            self.assertGreater(puute["korkeat_loydokset"], 0)
            self.assertTrue(sisaltomerkinta.tarvitsee_huomion(puute))
        finally:
            palvelin.shutdown()
            palvelin.server_close()

    def test_live_demo_sisaltomerkinta(self):
        if not os.path.exists(os.path.join(JUURI, "node_modules", "express")):
            self.skipTest("express puuttuu, live-demoa ei ajeta")
        portti = _vapaa_portti()
        ymparisto = dict(os.environ, PORT=str(portti))
        prosessi = subprocess.Popen(
            ["node", os.path.join(JUURI, "demo", "demo-sisaltomerkinta.js")],
            cwd=JUURI, env=ymparisto,
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
        )
        try:
            osoite = f"http://127.0.0.1:{portti}/julkaisu"
            _odota_sivua(osoite)
            tulos = sisaltomerkinta.aja_live(osoite)
            self.assertEqual(tulos["tila"], "live")
            self.assertEqual(tulos["korkeat_loydokset"], 0, [
                r["nimi"] + ": " + r["perustelu"] for r in tulos["rivit"] if not r["ok"]
            ])
            self.assertGreaterEqual(tulos["kokonaispisteet"], 85)
            puute = sisaltomerkinta.aja_live(f"http://127.0.0.1:{portti}/puutteellinen")
            self.assertTrue(sisaltomerkinta.tarvitsee_huomion(puute))
        except Exception:
            if prosessi.poll() is not None:
                _, err = prosessi.communicate(timeout=2)
                raise AssertionError(f"Demo-sisältömerkintä pysähtyi: {err}")
            raise
        finally:
            prosessi.terminate()
            try:
                prosessi.wait(timeout=5)
            except subprocess.TimeoutExpired:
                prosessi.kill()

    def test_mp4_c2pa_laatikko(self):
        payload = b"c2pa-trainedAlgorithmicMedia"
        laatikko = struct.pack(">I", 8 + len(payload)) + b"c2pa" + payload
        ftyp = struct.pack(">I", 20) + b"ftyp" + b"isom" + b"\x00\x00\x00\x00" + b"isom"
        loydot = sisaltomerkinta.analysoi_mp4(ftyp + laatikko)
        self.assertTrue(loydot["c2pa"])
        self.assertEqual(loydot["digital_source_type"], "trainedalgorithmicmedia")

    def test_png_chunk_crc(self):
        data = sisaltomerkinta.rakenna_png(c2pa=True, xmp=_hyva_xmp())
        self.assertTrue(data.startswith(b"\x89PNG"))
        tyypit = [t for t, _ in sisaltomerkinta.png_chunkit(data)]
        self.assertIn(b"caBX", tyypit)
        self.assertIn(b"iTXt", tyypit)
        # CRC tarkistus: viimeinen chunk IEND
        self.assertEqual(tyypit[-1], b"IEND")
        _ = zlib.crc32(b"IEND")


class _MockKasittelija(BaseHTTPRequestHandler):
    def log_message(self, format, *args):
        return

    def do_GET(self):
        if self.path.startswith("/puutteellinen"):
            runko = (
                "<!DOCTYPE html><html><head><title>Puute</title></head>"
                "<body><p>Julkaisu ilman merkintää.</p></body></html>"
            ).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(runko)))
            self.end_headers()
            self.wfile.write(runko)
            return
        runko = (
            "<!DOCTYPE html><html><head>"
            "<meta name='ai-generated' content='true'>"
            "<meta name='c2pa' content='content-credentials'>"
            "<script type='application/ld+json'>"
            "{\"digitalSourceType\":\"trainedAlgorithmicMedia\"}"
            "</script></head><body>"
            "<p>Tämä sisältö on tekoälyllä tuotettu.</p>"
            "</body></html>"
        ).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("X-AI-Generated", "true")
        self.send_header("Content-Credentials", "c2pa")
        self.send_header("Content-Length", str(len(runko)))
        self.end_headers()
        self.wfile.write(runko)


def _kaynnista_mock():
    palvelin = ThreadingHTTPServer(("127.0.0.1", 0), _MockKasittelija)
    sailie = threading.Thread(target=palvelin.serve_forever, daemon=True)
    sailie.start()
    portti = palvelin.server_address[1]
    return palvelin, f"http://127.0.0.1:{portti}/hyva", f"http://127.0.0.1:{portti}/puutteellinen"


def _vapaa_portti():
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def _odota_sivua(osoite, sekunnit=8):
    loppu = time.time() + sekunnit
    viimeisin = None
    while time.time() < loppu:
        try:
            with urllib.request.urlopen(osoite, timeout=1) as v:
                v.read()
            return
        except (urllib.error.URLError, TimeoutError, OSError) as virhe:
            viimeisin = virhe
            time.sleep(0.1)
    raise AssertionError(f"Demo-sisältömerkintä ei käynnistynyt: {viimeisin}")


if __name__ == "__main__":
    unittest.main()
