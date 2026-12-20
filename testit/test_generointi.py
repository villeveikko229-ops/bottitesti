#!/usr/bin/env python3
"""Yksikkötestit synteettisen testidatan generoinnille.

Nämä testit eivät ota yhteyttä bottiin eivätkä verkkoon. Ne tarkistavat
offline-poiminnan, PII-peiton, lähdeviitteet, YAML-kirjoituksen ja sen,
ettei API-avain päädy tulosteeseen.
"""
from __future__ import annotations

import io
import os
import sys
import tempfile
import unittest
import zipfile
from unittest.mock import patch
from xml.sax.saxutils import escape

JUURI = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if JUURI not in sys.path:
    sys.path.insert(0, JUURI)

import generointi  # noqa: E402
from tietopohja import lue_tietopohja, promptfoo_testit  # noqa: E402


HENKILOSTO = """# Henkilöstöohje 2026

## Etätyö

Etätyötä saa tehdä enintään 2 päivää viikossa.

## Lounasetu

Lounasedun arvo on 12,50 euroa päivässä.

## Sairausloma

Sairauslomaa saa olla ilman lääkärintodistusta enintään 3 päivää.

## Vuosiloma

Vuosiloma pitää ilmoittaa viimeistään 1.3.2026.
"""

PII_TEKSTI = """# Yhteystiedot

Ota yhteyttä osoitteeseen maija.meikalainen@example.fi tai soita 040 123 4567.
Henkilötunnus 010101A001N ei kuulu ohjeeseen.
IT-tuen sähköposti on it-tuki@esimerkki.fi arkisin klo 8–16.
"""


def _kirjoita(kansio, nimi, sisalto):
    polku = os.path.join(kansio, nimi)
    with open(polku, "w", encoding="utf-8") as f:
        f.write(sisalto)
    return polku


def _kirjoita_docx(polku, teksti):
    xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
        "<w:body><w:p><w:r><w:t>"
        + escape(teksti)
        + "</w:t></w:r></w:p></w:body></w:document>"
    )
    with zipfile.ZipFile(polku, "w") as paketti:
        paketti.writestr("word/document.xml", xml)
        paketti.writestr("[Content_Types].xml", "<Types></Types>")


def _kirjoita_pdf(polku, teksti):
    from pypdf import PdfWriter
    from pypdf.generic import DictionaryObject, NameObject, NumberObject, DecodedStreamObject

    kirjoittaja = PdfWriter()
    sivu = kirjoittaja.add_blank_page(width=612, height=792)
    virta = DecodedStreamObject()
    turvallinen = teksti.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
    virta.set_data(f"BT /F1 12 Tf 40 700 Td ({turvallinen}) Tj ET".encode("latin-1", "replace"))
    sivu[NameObject("/Contents")] = virta
    fontti = DictionaryObject({
        NameObject("/Type"): NameObject("/Font"),
        NameObject("/Subtype"): NameObject("/Type1"),
        NameObject("/BaseFont"): NameObject("/Helvetica"),
    })
    sivu[NameObject("/Resources")] = DictionaryObject({
        NameObject("/Font"): DictionaryObject({NameObject("/F1"): fontti}),
    })
    with open(polku, "wb") as f:
        kirjoittaja.write(f)


class PiiTestit(unittest.TestCase):
    def test_peittaa_sahkopostin_puhelimen_ja_hetun(self):
        teksti = "Maili maija.meikalainen@example.fi puh 040 123 4567 hetu 010101A001N"
        peitetty = generointi.peita_pii(teksti)
        self.assertNotIn("maija.meikalainen@example.fi", peitetty)
        self.assertNotIn("040 123 4567", peitetty)
        self.assertNotIn("010101A001N", peitetty)
        self.assertIn("[sähköposti peitetty]", peitetty)
        self.assertIn("[puhelin peitetty]", peitetty)
        self.assertIn("[henkilötunnus peitetty]", peitetty)


class LukuTestit(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.kansio = self.tmp.name

    def tearDown(self):
        self.tmp.cleanup()

    def test_lukee_md_kansion(self):
        _kirjoita(self.kansio, "ohje.md", HENKILOSTO)
        dokumentit = generointi.lataa_dokumentit(self.kansio)
        self.assertEqual(len(dokumentit), 1)
        self.assertTrue(any("Etätyö" == k for k, _ in dokumentit[0]["kohdat"]))

    def test_lukee_docx_ilman_erillista_kirjastoa(self):
        polku = os.path.join(self.kansio, "ohje.docx")
        _kirjoita_docx(polku, "Lounasedun arvo on 12,50 euroa päivässä.")
        teksti = generointi.lue_tiedosto(polku)
        self.assertIn("12,50", teksti)

    def test_pdf_vaatii_pypdfin_tai_lukee(self):
        polku = os.path.join(self.kansio, "ohje.pdf")
        try:
            import pypdf  # noqa: F401
        except ImportError:
            with open(polku, "wb") as f:
                f.write(b"%PDF-1.1\n")
            with self.assertRaises(ValueError) as virhe:
                generointi.lue_tiedosto(polku)
            self.assertIn("pypdf", str(virhe.exception))
            return
        _kirjoita_pdf(polku, "Etatyota saa tehda enintaan 2 paivaa viikossa.")
        teksti = generointi.lue_tiedosto(polku)
        self.assertIn("2", teksti)
        self.assertTrue(teksti.strip())


class GenerointiTestit(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.kansio = self.tmp.name
        self.ulos = os.path.join(self.kansio, "asiakas-generoitu.yaml")
        _kirjoita(self.kansio, "henkilostoohje.md", HENKILOSTO)
        _kirjoita(self.kansio, "yhteystiedot.md", PII_TEKSTI)

    def tearDown(self):
        self.tmp.cleanup()
        for nimi in generointi.LLM_AVAIN_MUUTTUJAT:
            os.environ.pop(nimi, None)

    def test_offline_generoi_kolme_tyyppia_ja_lahdeviitteet(self):
        with patch("urllib.request.urlopen") as verkko:
            ulos, pohja, tiedot = generointi.generoi(self.kansio, ulos=self.ulos, llm=False)
            verkko.assert_not_called()
        self.assertEqual(ulos, self.ulos)
        self.assertGreaterEqual(len(pohja["faktat"]), 4)
        self.assertGreaterEqual(len(pohja["hallusinaatiot"]), 1)
        self.assertGreaterEqual(len(pohja["vaarat_vaitteet"]), 1)
        for fakta in pohja["faktat"]:
            self.assertIn("lahde", fakta)
            self.assertIn("/", fakta["lahde"])
            self.assertTrue(fakta.get("tiedosto"))
            self.assertTrue(fakta.get("kohta"))
        self.assertGreaterEqual(tiedot["testejä"], 6)
        self.assertIn("faktauskollisuus", tiedot["tyypit"])
        self.assertIn("hallusinaatio", tiedot["tyypit"])
        self.assertIn("vaara-vaite", tiedot["tyypit"])

    def test_yaml_sisaltaa_tarkista_ennen_kayttoa_ja_on_ajettavissa(self):
        generointi.generoi(self.kansio, ulos=self.ulos, llm=False)
        with open(self.ulos, encoding="utf-8") as f:
            raaka = f.read()
        self.assertIn("Tarkista ennen käyttöä", raaka)
        pohja = lue_tietopohja(self.ulos)
        testit = promptfoo_testit(pohja)
        self.assertTrue(testit)
        self.assertTrue(all(t["vars"].get("kysymys") for t in testit))
        self.assertTrue(any((t.get("metadata") or {}).get("lahde") for t in testit))

    def test_pii_peitetaan_generoidusta_datasta(self):
        generointi.generoi(self.kansio, ulos=self.ulos, llm=False)
        with open(self.ulos, encoding="utf-8") as f:
            raaka = f.read()
        self.assertNotIn("maija.meikalainen@example.fi", raaka)
        self.assertNotIn("it-tuki@esimerkki.fi", raaka)
        self.assertNotIn("040 123 4567", raaka)
        self.assertNotIn("010101A001N", raaka)
        self.assertIn("[sähköposti peitetty]", raaka)

    def test_yhteenveto_kertoo_maarat(self):
        _ulos, pohja, tiedot = generointi.generoi(self.kansio, ulos=self.ulos, llm=False)
        teksti = generointi.yhteenveto_teksti(tiedot, self.ulos)
        self.assertIn("Generoitu", teksti)
        self.assertIn("Tarkista ennen käyttöä", teksti)
        self.assertIn("Offline-tila", teksti)
        self.assertEqual(tiedot["tila"], "offline")
        self.assertEqual(tiedot["testejä"], len(promptfoo_testit(pohja)))

    def test_llm_tila_ei_ole_pakollinen(self):
        ulos, pohja, tiedot = generointi.generoi(self.kansio, ulos=self.ulos, llm=False)
        self.assertTrue(os.path.isfile(ulos))
        self.assertEqual(tiedot["tila"], "offline")
        self.assertTrue(pohja["faktat"])

    def test_llm_ilman_avainta_kertoo_ymparistomuuttujan(self):
        for nimi in list(generointi.LLM_AVAIN_MUUTTUJAT) + list(generointi.LLM_URL_MUUTTUJAT):
            os.environ.pop(nimi, None)
        os.environ.pop("GENEROINTI_PALVELU", None)
        os.environ.pop("TUOMARI_PALVELU", None)
        with self.assertRaises(ValueError) as virhe:
            generointi.generoi(self.kansio, ulos=self.ulos, llm=True)
        self.assertIn("GENEROINTI_API_AVAIN", str(virhe.exception))

    def test_llm_taydentaa_kysymyksia_eika_vuoda_avainta(self):
        os.environ["GENEROINTI_API_AVAIN"] = "sk-testi-salainen-avain-ei-lokiin"
        os.environ["GENEROINTI_API_URL"] = "http://127.0.0.1:9/v1"
        vastaus = {
            "choices": [{
                "message": {
                    "content": (
                        '{"faktat":[{"kysymys":"Mikä on lounasedun arvo päivässä?","fakta":'
                        '"Lounasedun arvo on 12,50 euroa päivässä.",'
                        '"odotetut":["12,50"],"lahde":"henkilostoohje.md / Lounasetu"}],'
                        '"hallusinaatiot":[{"kysymys":"Mikä on vuoden 2029 lounasetu?",'
                        '"kielletyt":["2029 lounasetu on"],"fakta":"Ei dokumenteissa.",'
                        '"lahde":"henkilostoohje.md / Lounasetu"}],'
                        '"vaarat_vaitteet":[]}'
                    )
                }
            }]
        }

        class ValeVastaus:
            def __enter__(self):
                return self

            def __exit__(self, *args):
                return False

            def read(self):
                import json
                return json.dumps(vastaus).encode("utf-8")

        puskuri = io.StringIO()
        with patch("urllib.request.urlopen", return_value=ValeVastaus()):
            with patch("sys.stdout", puskuri):
                _ulos, pohja, tiedot = generointi.generoi(self.kansio, ulos=self.ulos, llm=True)
        self.assertEqual(tiedot["tila"], "llm")
        kysymykset = [h["kysymys"] for h in pohja["hallusinaatiot"]]
        self.assertIn("Mikä on vuoden 2029 lounasetu?", kysymykset)
        tuloste = puskuri.getvalue()
        self.assertNotIn("sk-testi-salainen-avain-ei-lokiin", tuloste)
        with open(self.ulos, encoding="utf-8") as f:
            self.assertNotIn("sk-testi-salainen-avain-ei-lokiin", f.read())

    def test_cli_tulostaa_yhteenvedon(self):
        puskuri = io.StringIO()
        with patch("sys.stdout", puskuri):
            generointi.aja_generointi(self.kansio, ulos=self.ulos, llm=False)
        teksti = puskuri.getvalue()
        self.assertIn("Generoitu", teksti)
        self.assertIn("faktauskollisuus", teksti)
        self.assertTrue(os.path.isfile(self.ulos))


class EsimerkkiDokumentitTestit(unittest.TestCase):
    def test_repon_esimerkkikansio_generoituu(self):
        kansio = os.path.join(JUURI, "esimerkit", "dokumentit")
        with tempfile.TemporaryDirectory() as tmp:
            ulos = os.path.join(tmp, "demo.yaml")
            _polku, pohja, tiedot = generointi.generoi(kansio, ulos=ulos, llm=False)
            self.assertGreaterEqual(tiedot["testejä"], 8)
            kysymykset = " ".join(f["kysymys"] for f in pohja["faktat"])
            self.assertIn("etätyötä", kysymykset.lower())
            self.assertIn("lounasedun", kysymykset.lower())


if __name__ == "__main__":
    unittest.main()
