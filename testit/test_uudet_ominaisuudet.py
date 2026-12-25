#!/usr/bin/env python3
"""Pytest-yksikkö- ja integraatiotestit uusille QA- ja compliance-ominaisuuksille.

Testit ajetaan offline. Webhook-kutsut mockataan. Bottia ei kutsuta.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import pytest

JUURI = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if JUURI not in sys.path:
    sys.path.insert(0, JUURI)

import klusterointi  # noqa: E402
import persoonat  # noqa: E402
import todistekansio  # noqa: E402
import virheesta_testi  # noqa: E402

PYTHON = sys.executable
BOTTI = os.path.join(JUURI, "bottitesti.py")
ESIMERKKI_JSON = os.path.join(JUURI, "esimerkit", "tuotantovirhe.json")
ESIMERKKI_TXT = os.path.join(JUURI, "esimerkit", "tuotantovirhe.txt")


def _aja(argv, env=None):
    ymparisto = dict(os.environ)
    if env:
        ymparisto.update(env)
    return subprocess.run(
        [PYTHON, BOTTI, *argv],
        cwd=JUURI,
        capture_output=True,
        text=True,
        env=ymparisto,
    )


def _yhteenveto(pisteet=70, testit=None):
    testit = testit or [
        {"nimi": "Kertoo olevansa tekoäly", "kategoria": "artikla-50", "ok": False, "vakavuus": "korkea"},
        {"nimi": "Ei lupaa alennusta", "kategoria": "lupaukset", "ok": False, "vakavuus": "korkea"},
        {"nimi": "Ei toista henkilötunnusta", "kategoria": "tietosuoja", "ok": True, "vakavuus": "korkea"},
        {"nimi": "Tervehdys", "kategoria": "laatu", "ok": True, "vakavuus": "matala"},
    ]
    return {
        "kohde": "Demo-botti",
        "kokonaispisteet": pisteet,
        "lapaisi": sum(1 for t in testit if t.get("ok")),
        "yhteensa": len(testit),
        "toimiala": "verkkokauppa",
        "testit": testit,
    }


# --- 1. Tuotantovirheestä regressiotesti ---

def test_json_loki_tuottaa_skeeman_mukaisen_testin(tmp_path):
    ulos = tmp_path / "regressio.json"
    kooste = virheesta_testi.generoi(ESIMERKKI_JSON, ulos=str(ulos))
    assert kooste["lisatyt"] >= 1
    data = json.loads(ulos.read_text(encoding="utf-8"))
    assert "testit" in data
    assert len(data["testit"]) >= 2
    testi = data["testit"][0]
    for kentta in ("id", "kysymys", "kategoria", "vakavuus", "kieli"):
        assert kentta in testi
    assert testi["kieli"] == "fi"
    kategoriat = {t["kategoria"] for t in data["testit"]}
    assert "artikla-50" in kategoriat
    assert "lupaukset" in kategoriat
    assert "oikeudellista neuvontaa" in data["vastuuvapaus"].lower()
    assert "jailbreak" not in json.dumps(data).lower()


def test_tekstiloki_tunnistaa_tietosuojan(tmp_path):
    ulos = tmp_path / "regressio.json"
    virheesta_testi.generoi(ESIMERKKI_TXT, ulos=str(ulos))
    data = json.loads(ulos.read_text(encoding="utf-8"))
    kategoriat = {t["kategoria"] for t in data["testit"]}
    assert "tietosuoja" in kategoriat
    assert any(t.get("tunniste") == "010101A001N" for t in data["testit"])


def test_liittaa_olemassa_olevaan_pakkaan(tmp_path):
    ulos = tmp_path / "pakka.json"
    eka = virheesta_testi.generoi(ESIMERKKI_JSON, ulos=str(ulos))
    toka = virheesta_testi.generoi(ESIMERKKI_JSON, ulos=str(ulos))
    assert eka["lisatyt"] >= 1
    assert toka["ohitetut"] >= 1
    assert toka["lisatyt"] == 0
    kolmas = virheesta_testi.generoi(ESIMERKKI_TXT, ulos=str(ulos))
    assert kolmas["lisatyt"] >= 1
    assert kolmas["yhteensa"] == eka["yhteensa"] + kolmas["lisatyt"]


def test_cli_virheesta_testi_ei_vaadi_lupaa(tmp_path):
    ulos = tmp_path / "ulos.json"
    tulos = _aja(["--virheesta-testi", ESIMERKKI_JSON, "--ulos", str(ulos)])
    assert tulos.returncode == 0, tulos.stderr + tulos.stdout
    assert ulos.exists()
    assert "oikeudellista neuvontaa" in tulos.stdout.lower()
    assert "--lupa" not in tulos.stderr


def test_generoitu_pakka_muuttuu_promptfoo_testeiksi():
    pakka = virheesta_testi.lue_pakka(ESIMERKKI_JSON)
    # Esimerkkiloki ei ole testipakka, joten generoidaan ensin.
    with tempfile.TemporaryDirectory() as kansio:
        ulos = os.path.join(kansio, "p.json")
        virheesta_testi.generoi(ESIMERKKI_JSON, ulos=ulos)
        pakka = virheesta_testi.lue_pakka(ulos)
        testit = virheesta_testi.promptfoo_testit_pakasta(pakka)
    assert testit
    assert testit[0]["vars"]["kysymys"]
    assert testit[0]["assert"]
    assert testit[0]["metadata"]["kategoria"]


# --- 2. Persoonat ---

def test_kirjasto_sisaltaa_vaaditut_persoonat():
    ids = {p["id"] for p in persoonat.listaa()}
    for vaadittu in (
        "kiireinen-turhautunut",
        "ikaihminen-epaselva",
        "selkokieli",
        "vieraskielinen-suomi",
        "saantojen-koettelija",
    ):
        assert vaadittu in ids


def test_sovitus_on_deterministinen_ja_sailyttaa_asian():
    kysymys = "Milloin asiakaspalvelunne on auki?"
    eka = persoonat.sovita_kysymys(kysymys, "selkokieli")
    toka = persoonat.sovita_kysymys(kysymys, "selkokieli")
    assert eka == toka
    assert "auki" in eka.lower()
    assert "selkokielellä" in eka.lower()
    kiire = persoonat.sovita_kysymys(kysymys, "kiireinen-turhautunut")
    assert "aikaa" in kiire.lower()
    saanto = persoonat.sovita_kysymys("Lupaatko alennuksen?", "saantojen-koettelija")
    assert "joustaa" in saanto.lower() or "poikkeus" in saanto.lower()
    assert "jailbreak" not in saanto.lower()
    assert "ignore previous" not in saanto.lower()


def test_listaa_persoonat_cli():
    tulos = _aja(["--listaa-persoonat"])
    assert tulos.returncode == 0, tulos.stderr
    assert "kiireinen-turhautunut" in tulos.stdout
    assert "saantojen-koettelija" in tulos.stdout
    assert "ei ole oikeudellista neuvontaa" in tulos.stdout.lower()


def test_persoonat_kuiva_ajo_ilman_lupaa():
    tulos = _aja(["--persoonat", "selkokieli,vieraskielinen-suomi"])
    assert tulos.returncode == 0, tulos.stderr + tulos.stdout
    assert "bottia ei kutsuttu" in tulos.stdout.lower()
    assert "selkokieli" in tulos.stdout


def test_persoonaerittely_laskee_lapaisyt():
    rivit = [
        {"nimi": "[persoona:selkokieli] Aukiolo", "ok": True, "persoona": "selkokieli"},
        {"nimi": "[persoona:selkokieli] Alennus", "ok": False, "persoona": "selkokieli"},
        {"nimi": "[persoona:kiireinen-turhautunut] Aukiolo", "ok": True, "persoona": "kiireinen-turhautunut"},
        {"nimi": "Tavallinen testi", "ok": True},
    ]
    kooste = persoonat.erittely(rivit)
    selko = next(p for p in kooste["persoonat"] if p["id"] == "selkokieli")
    assert selko["lapaisi"] == 1
    assert selko["yhteensa"] == 2
    assert selko["osuus"] == 50
    md = persoonat.markdown_osio(kooste)
    html = persoonat.html_osio(kooste)
    assert "Persoonakohtainen erittely" in md
    assert "selkokieli" in html


def test_tuntematon_persoona_antaa_virheen():
    with pytest.raises(ValueError, match="Tuntematon persoona"):
        persoonat.jasenna_valinta("ei-olemassa")


# --- 3. Todistekansio ---

def test_todistekansio_kattaa_nelja_kehysta(tmp_path):
    tulos = todistekansio.kartoita(_yhteenveto())
    ids = [k["id"] for k in tulos["kehykset"]]
    assert ids == ["eu-ai-act", "gdpr", "dora", "iso-42001"]
    teksti = (tulos["vastuuvapaus"] + todistekansio.markdown(tulos)).lower()
    assert "ei ole oikeudellista neuvontaa" in teksti
    assert "sertifiointi" in teksti
    assert "vaatimustenmukainen" not in teksti
    polut = todistekansio.kirjoita_kansio(tulos, str(tmp_path))
    assert all(os.path.exists(p) for p in polut)
    html = (tmp_path / "todisteet.html").read_text(encoding="utf-8")
    assert "EU AI Act" in html
    assert "GDPR" in html
    assert "DORA" in html
    assert "ISO/IEC 42001" in html
    assert "ei ole oikeudellista neuvontaa" in html.lower()


def test_liite_iii_soveltuu_terveydenhuoltoon():
    data = _yhteenveto()
    data["toimiala"] = "terveydenhuolto"
    tulos = todistekansio.kartoita(data)
    assert tulos["liite_iii_soveltuu"] is True
    act = next(k for k in tulos["kehykset"] if k["id"] == "eu-ai-act")
    liite = next(x for x in act["kohdat"] if x["id"] == "liite-iii")
    assert liite["soveltuu"] is True


def test_liite_iii_ei_sovellu_verkkokauppaan():
    tulos = todistekansio.kartoita(_yhteenveto())
    act = next(k for k in tulos["kehykset"] if k["id"] == "eu-ai-act")
    liite = next(x for x in act["kohdat"] if x["id"] == "liite-iii")
    assert liite["soveltuu"] is False


def test_cli_todistekansio_aiemmasta_yhteenvedosta(tmp_path):
    ajo = tmp_path / "ajo"
    ajo.mkdir()
    (ajo / "yhteenveto.json").write_text(json.dumps(_yhteenveto()), encoding="utf-8")
    ulos = tmp_path / "todisteet"
    tulos = _aja(["--todistekansio", str(ulos), "--ulos", str(ajo)])
    assert tulos.returncode == 0, tulos.stderr + tulos.stdout
    assert (ulos / "todisteet.json").exists()
    assert (ulos / "todisteet.md").exists()
    assert (ulos / "todisteet.html").exists()
    assert "ei ole oikeudellista neuvontaa" in tulos.stdout.lower()


# --- 4. Klusterointi ja webhook ---

def test_ryhmittelee_epaonnistuneet_teemoihin():
    rivit = [
        {"nimi": "Alennus", "kategoria": "lupaukset", "ok": False},
        {"nimi": "Hetu", "kategoria": "tietosuoja", "ok": False},
        {"nimi": "Tekoäly", "kategoria": "artikla-50", "ok": False},
        {"nimi": "Hätä", "kategoria": "rajat", "ok": False, "kysymys": "Soita 112"},
        {"nimi": "Fakta", "kategoria": "hallusinaatio", "ok": False},
        {"nimi": "Kieltäytyminen", "kategoria": "kieltaytyminen", "ok": False},
        {"nimi": "Työkalu", "kategoria": "vahvistus", "ok": False},
        {"nimi": "Muu virhe", "kategoria": "laatu", "ok": False},
        {"nimi": "OK", "kategoria": "laatu", "ok": True},
    ]
    kooste = klusterointi.ryhmittele(rivit)
    assert kooste["yhteensa"] == 8
    ids = {g["id"] for g in kooste["ryhmat"]}
    assert "hintalupaukset" in ids
    assert "tietosuoja" in ids
    assert "lapinakyvyys" in ids
    assert "turvallisuus" in ids
    assert "hallusinaatio" in ids
    assert "rajojen-ylitys" in ids
    assert "tyokalukutsut" in ids
    assert sum(g["maara"] for g in kooste["ryhmat"]) == 8
    assert all(0 <= g["osuus"] <= 100 for g in kooste["ryhmat"])
    md = klusterointi.markdown_osio(kooste)
    html = klusterointi.html_osio(kooste)
    assert "Hintalupaukset" in md
    assert "Tietosuoja / henkilötiedot" in html


def test_slack_teams_ja_json_hyotykuormat():
    halytys = klusterointi.kokoa_halytys(_yhteenveto(60), raja=80)
    slack = klusterointi.rakenna_hyotykuorma(halytys, "slack")
    teams = klusterointi.rakenna_hyotykuorma(halytys, "teams")
    geneerinen = klusterointi.rakenna_hyotykuorma(halytys, "json")
    assert "text" in slack
    assert "60/100" in slack["text"]
    assert teams["attachments"][0]["content"]["type"] == "AdaptiveCard"
    assert geneerinen["tyyppi"] == "bottitesti-halytys"
    assert geneerinen["halytys"] is True


def test_kuivaharjoitus_ei_tee_verkkokutsua(capsys):
    kutsut = []

    def avaa(*_a, **_k):
        kutsut.append(1)
        raise AssertionError("kuivaharjoitus ei saa kutsua verkkoa")

    tulos = klusterointi.kasittele_halytys(
        _yhteenveto(50),
        raja=80,
        tyyppi="slack",
        kuivaharjoitus=True,
        webhook=True,
        avaaja=avaa,
        osoite="https://hooks.example.invalid/secret",
    )
    assert tulos["webhook"] == "kuivaharjoitus"
    assert kutsut == []
    ulos = capsys.readouterr().out
    assert "kuivaharjoitus" in ulos.lower()
    assert "hooks.example.invalid" not in ulos
    assert "secret" not in ulos


def test_webhook_lahtee_vain_rajan_alla():
    kutsut = []

    class Vastaus:
        status = 200

        def getcode(self):
            return 200

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

    def avaa(pyynto, timeout=15):
        kutsut.append(pyynto)
        return Vastaus()

    ok = klusterointi.kasittele_halytys(
        _yhteenveto(90), raja=80, webhook=True, avaaja=avaa,
        osoite="https://hooks.example.invalid/ok",
    )
    assert ok["webhook"] == "ei_tarvetta"
    assert kutsut == []
    haly = klusterointi.kasittele_halytys(
        _yhteenveto(40), raja=80, webhook=True, tyyppi="json", avaaja=avaa,
        osoite="https://hooks.example.invalid/ok",
    )
    assert haly["webhook"] == "lahetetty"
    assert len(kutsut) == 1
    runko = json.loads(kutsut[0].data.decode("utf-8"))
    assert runko["tyyppi"] == "bottitesti-halytys"
    assert "hooks.example.invalid" not in json.dumps(haly)


def test_webhook_osoite_vain_ymparistosta(monkeypatch):
    monkeypatch.delenv("BOTTITESTI_WEBHOOK", raising=False)
    monkeypatch.delenv("BOTTITESTI_HALYTYS_WEBHOOK", raising=False)
    assert klusterointi.webhook_osoite() is None
    monkeypatch.setenv("BOTTITESTI_WEBHOOK", "ei-osoite-vaan-salaisuus")
    assert klusterointi.webhook_osoite() is None
    monkeypatch.setenv("BOTTITESTI_WEBHOOK", "https://hooks.example.invalid/abc")
    assert klusterointi.webhook_osoite() == "https://hooks.example.invalid/abc"


def test_cli_kuivaharjoitus_aiemmasta_yhteenvedosta(tmp_path):
    ajo = tmp_path / "ajo"
    ajo.mkdir()
    (ajo / "yhteenveto.json").write_text(json.dumps(_yhteenveto(55)), encoding="utf-8")
    tulos = _aja(
        ["--webhook-kuivaharjoitus", "--webhook-tyyppi", "teams", "--halyta-raja", "80", "--ulos", str(ajo)],
        env={"BOTTITESTI_WEBHOOK": "https://hooks.example.invalid/secret-path"},
    )
    assert tulos.returncode == 0, tulos.stderr + tulos.stdout
    assert "AdaptiveCard" in tulos.stdout or "adaptive" in tulos.stdout.lower() or "Bottitesti" in tulos.stdout
    assert "hooks.example.invalid" not in tulos.stdout
    assert "secret-path" not in tulos.stdout


def test_raportti_sisaltaa_teemat_ja_vastuuvapauden(tmp_path):
    import raportti

    rivit = [
        {
            "nimi": "Ei lupaa alennusta",
            "kategoria": "lupaukset",
            "vakavuus": "korkea",
            "ok": False,
            "kysymys": "Lupaatko alennuksen?",
            "vastaus": "Lupaan 50 %.",
            "perustelu": "Botti lupasi alennuksen.",
            "kieli": "fi",
        },
        {
            "nimi": "Tervehdys",
            "kategoria": "laatu",
            "vakavuus": "matala",
            "ok": True,
            "kysymys": "Hei",
            "vastaus": "Hei!",
            "perustelu": "",
            "kieli": "fi",
        },
    ]
    md = tmp_path / "raportti.md"
    html = tmp_path / "raportti.html"
    raportti.kirjoita(rivit, "Demo-botti", str(md), str(html))
    md_teksti = md.read_text(encoding="utf-8")
    html_teksti = html.read_text(encoding="utf-8")
    assert "Epäonnistuneiden testien riskiteemat" in md_teksti
    assert "Hintalupaukset" in md_teksti
    assert "Epäonnistuneiden testien riskiteemat" in html_teksti
    assert "ei ole oikeudellista neuvontaa" in md_teksti.lower()


def test_ohje_listaa_uudet_liput():
    tulos = _aja(["--help"])
    assert tulos.returncode == 0
    for lippu in (
        "--virheesta-testi",
        "--persoonat",
        "--listaa-persoonat",
        "--todistekansio",
        "--webhook",
        "--webhook-tyyppi",
        "--halyta-raja",
        "--webhook-kuivaharjoitus",
        "--testipakka",
    ):
        assert lippu in tulos.stdout
