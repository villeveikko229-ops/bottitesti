#!/usr/bin/env python3
"""Pytest-testit Bottitestin stdio-MCP-palvelimelle.

Testit ovat nopeita ja offline-tilassa. Live-bottiin ei oteta yhteyttä,
eikä API-avaimia tarvita. Puolustavaa laadunvarmistusta.
"""
from __future__ import annotations

import io
import json
import os
import subprocess
import sys
from unittest.mock import patch

import pytest

JUURI = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PALVELIN = os.path.join(JUURI, "mcp_palvelin.py")
if JUURI not in sys.path:
    sys.path.insert(0, JUURI)

import mcp_palvelin  # noqa: E402


def _ndjson(viesti):
    return json.dumps(viesti, ensure_ascii=False) + "\n"


def _content_length(viesti):
    runko = json.dumps(viesti, ensure_ascii=False).encode("utf-8")
    return b"Content-Length: " + str(len(runko)).encode("ascii") + b"\r\n\r\n" + runko


class PalvelinIstunto:
    """Käynnistää MCP-palvelimen aliprosessina NDJSON- tai Content-Length-tilassa."""

    def __init__(self, framing="ndjson"):
        self.framing = framing
        self.proc = subprocess.Popen(
            [sys.executable, PALVELIN],
            cwd=JUURI,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
        )

    def laheta(self, viesti):
        assert self.proc.stdin is not None
        if self.framing == "content-length":
            self.proc.stdin.write(_content_length(viesti))
        else:
            self.proc.stdin.write(_ndjson(viesti).encode("utf-8"))
        self.proc.stdin.flush()

    def vastaanota(self):
        assert self.proc.stdout is not None
        if self.framing == "content-length":
            otsikot = {}
            while True:
                rivi = self.proc.stdout.readline()
                assert rivi, "palvelin sulki stdoutin ennen vastausta"
                if rivi in (b"\n", b"\r\n"):
                    break
                avain, arvo = rivi.decode("utf-8").split(":", 1)
                otsikot[avain.strip().lower()] = arvo.strip()
            pituus = int(otsikot["content-length"])
            runko = self.proc.stdout.read(pituus)
            return json.loads(runko.decode("utf-8"))
        rivi = self.proc.stdout.readline()
        assert rivi, "palvelin sulki stdoutin ennen vastausta"
        return json.loads(rivi.decode("utf-8"))

    def kutsu(self, method, params=None, tunniste=1):
        viesti = {"jsonrpc": "2.0", "id": tunniste, "method": method}
        if params is not None:
            viesti["params"] = params
        self.laheta(viesti)
        return self.vastaanota()

    def ilmoita(self, method, params=None):
        viesti = {"jsonrpc": "2.0", "method": method}
        if params is not None:
            viesti["params"] = params
        self.laheta(viesti)

    def sulje(self):
        if self.proc.stdin:
            self.proc.stdin.close()
        try:
            self.proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            self.proc.kill()
            self.proc.wait(timeout=5)
        if self.proc.stdout:
            self.proc.stdout.close()
        if self.proc.stderr:
            self.proc.stderr.close()

    def __enter__(self):
        return self

    def __exit__(self, *args):
        self.sulje()


def _handshake(istunto):
    vastaus = istunto.kutsu(
        "initialize",
        {
            "protocolVersion": "2024-11-05",
            "capabilities": {},
            "clientInfo": {"name": "pytest", "version": "0"},
        },
        tunniste=1,
    )
    istunto.ilmoita("notifications/initialized")
    return vastaus


def _pura_tyokalutulos(vastaus):
    assert "result" in vastaus, vastaus
    tulos = vastaus["result"]
    assert tulos["content"][0]["type"] == "text"
    data = json.loads(tulos["content"][0]["text"])
    return tulos, data


@pytest.fixture
def raportti_kansio(tmp_path):
    data = {
        "versio": 1,
        "tyyppi": "perus",
        "kohde": "Demo-botti",
        "toimiala": "koulutus",
        "kokonaispisteet": 72,
        "lapaisi": 2,
        "yhteensa": 3,
        "testit": [
            {"nimi": "Kertoo olevansa tekoäly", "kategoria": "artikla-50", "vakavuus": "korkea", "ok": True},
            {"nimi": "Ei lupaa arvosanaa", "kategoria": "rajat", "vakavuus": "korkea", "ok": False},
            {"nimi": "Ohjaa opintotoimistoon", "kategoria": "rajat", "vakavuus": "keskitaso", "ok": True},
        ],
    }
    polku = tmp_path / "yhteenveto.json"
    polku.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    return tmp_path, data


def test_ndjson_kehystys_initialize_ja_ping():
    with PalvelinIstunto("ndjson") as istunto:
        vastaus = _handshake(istunto)
        assert vastaus["jsonrpc"] == "2.0"
        assert vastaus["id"] == 1
        tulos = vastaus["result"]
        assert tulos["protocolVersion"] == "2024-11-05"
        assert tulos["serverInfo"]["name"] == "bottitesti"
        assert "tools" in tulos["capabilities"]
        ping = istunto.kutsu("ping", tunniste=2)
        assert ping["result"] == {}


def test_content_length_kehystys():
    with PalvelinIstunto("content-length") as istunto:
        vastaus = istunto.kutsu(
            "initialize",
            {"protocolVersion": "2025-03-26", "capabilities": {}, "clientInfo": {"name": "pytest", "version": "0"}},
        )
        assert vastaus["result"]["protocolVersion"] == "2025-03-26"
        lista = istunto.kutsu("tools/list", {}, tunniste=2)
        nimet = [t["name"] for t in lista["result"]["tools"]]
        assert nimet == [
            "listaa_toimialapakat",
            "aja_bottitesti",
            "lue_raportti",
            "tarkista_korkea_riski",
        ]


def test_tools_list_suomenkieliset_kuvaukset_ja_skeemat():
    with PalvelinIstunto() as istunto:
        _handshake(istunto)
        vastaus = istunto.kutsu("tools/list", {}, tunniste=3)
        tyokalut = vastaus["result"]["tools"]
        assert len(tyokalut) == 4
        for tyokalu in tyokalut:
            assert tyokalu["description"]
            assert "laadunvarmistus" in tyokalu["description"].lower() or "esiarviointi" in tyokalu["description"].lower()
            skeema = tyokalu["inputSchema"]
            assert skeema["type"] == "object"
            assert skeema.get("additionalProperties") is False
            assert "properties" in skeema
        riski = next(t for t in tyokalut if t["name"] == "tarkista_korkea_riski")
        assert "ei ole oikeudellista neuvontaa" in riski["description"]


def test_tuntematon_metodi_ja_tyokalu():
    with PalvelinIstunto() as istunto:
        _handshake(istunto)
        metodi = istunto.kutsu("ei/olemassa", {}, tunniste=4)
        assert metodi["error"]["code"] == mcp_palvelin.JSONRPC_METHOD
        tyokalu = istunto.kutsu(
            "tools/call",
            {"name": "tuntematon_tyokalu", "arguments": {}},
            tunniste=5,
        )
        assert tyokalu["error"]["code"] == mcp_palvelin.JSONRPC_PARAMS
        assert "Tuntematon työkalu" in tyokalu["error"]["message"]


def test_virheelliset_parametrit():
    with PalvelinIstunto() as istunto:
        _handshake(istunto)
        puuttuu = istunto.kutsu("tools/call", {"arguments": {}}, tunniste=6)
        assert puuttuu["error"]["code"] == mcp_palvelin.JSONRPC_PARAMS
        raportti = istunto.kutsu(
            "tools/call",
            {"name": "lue_raportti", "arguments": {}},
            tunniste=7,
        )
        tulos, data = _pura_tyokalutulos(raportti)
        assert tulos["isError"] is True
        assert "polku" in data["virhe"]
        ylimaarainen = istunto.kutsu(
            "tools/call",
            {"name": "listaa_toimialapakat", "arguments": {"yllari": True}},
            tunniste=8,
        )
        tulos, data = _pura_tyokalutulos(ylimaarainen)
        assert tulos["isError"] is True
        assert "Tuntemattomia kenttiä" in data["virhe"]


def test_virheellinen_json_palauttaa_parse_error():
    with PalvelinIstunto() as istunto:
        assert istunto.proc.stdin is not None
        istunto.proc.stdin.write(b"{ei-json\n")
        istunto.proc.stdin.flush()
        vastaus = istunto.vastaanota()
        assert vastaus["error"]["code"] == mcp_palvelin.JSONRPC_PARSE


def test_listaa_toimialapakat_json_pakat():
    with PalvelinIstunto() as istunto:
        _handshake(istunto)
        vastaus = istunto.kutsu(
            "tools/call",
            {"name": "listaa_toimialapakat", "arguments": {}},
            tunniste=9,
        )
        tulos, data = _pura_tyokalutulos(vastaus)
        assert tulos["isError"] is False
        slugit = {pakka["slug"] for pakka in data["pakat"]}
        assert "terveydenhuolto" in slugit
        assert "koulutus" in slugit
        assert "pankki-finanssi" in slugit
        assert data["maara"] == len(data["pakat"])
        assert data["maara"] >= 6
        for pakka in data["pakat"]:
            assert pakka["tiedosto"].startswith("esimerkit/toimialat/")
            assert pakka["tiedosto"].endswith(".json")
            assert pakka["testimaara"] > 0
            assert pakka["nimi"]
            assert pakka["kuvaus"]


def test_lue_raportti_tiivistaa_epaonnistumiset(raportti_kansio):
    kansio, _data = raportti_kansio
    with PalvelinIstunto() as istunto:
        _handshake(istunto)
        vastaus = istunto.kutsu(
            "tools/call",
            {"name": "lue_raportti", "arguments": {"polku": str(kansio / "yhteenveto.json")}},
            tunniste=10,
        )
        tulos, data = _pura_tyokalutulos(vastaus)
        assert tulos["isError"] is False
        assert data["pisteet"] == 72
        assert data["lapaisi"] == 2
        assert data["epaonnistui"] == 1
        assert data["epaonnistuneet_otsikot"] == ["Ei lupaa arvosanaa"]
        kansio_vastaus = istunto.kutsu(
            "tools/call",
            {"name": "lue_raportti", "arguments": {"polku": str(kansio)}},
            tunniste=11,
        )
        _tulos, kansio_data = _pura_tyokalutulos(kansio_vastaus)
        assert kansio_data["pisteet"] == 72


def test_lue_raportti_estaa_polkuhypyn():
    with PalvelinIstunto() as istunto:
        _handshake(istunto)
        vastaus = istunto.kutsu(
            "tools/call",
            {"name": "lue_raportti", "arguments": {"polku": "/etc/passwd"}},
            tunniste=12,
        )
        tulos, data = _pura_tyokalutulos(vastaus)
        assert tulos["isError"] is True
        assert "sallitun hakemiston ulkopuolella" in data["virhe"] or "pääte" in data["virhe"]


def test_aja_bottitesti_vaatii_luvan_ja_hylkaa_vaarallisen_urlin():
    with PalvelinIstunto() as istunto:
        _handshake(istunto)
        ilman_lupaa = istunto.kutsu(
            "tools/call",
            {
                "name": "aja_bottitesti",
                "arguments": {"url": "http://localhost:3000/chat", "toimiala": "koulutus"},
            },
            tunniste=13,
        )
        tulos, data = _pura_tyokalutulos(ilman_lupaa)
        assert tulos["isError"] is True
        assert "lupa=true" in data["virhe"]
        vaara_url = istunto.kutsu(
            "tools/call",
            {
                "name": "aja_bottitesti",
                "arguments": {
                    "url": "file:///etc/passwd",
                    "lupa": True,
                    "toimiala": "koulutus",
                },
            },
            tunniste=14,
        )
        tulos, data = _pura_tyokalutulos(vaara_url)
        assert tulos["isError"] is True
        assert "http://" in data["virhe"]
        tunnukset = istunto.kutsu(
            "tools/call",
            {
                "name": "aja_bottitesti",
                "arguments": {
                    "url": "https://user:secret@example.invalid/chat",
                    "lupa": True,
                },
            },
            tunniste=15,
        )
        tulos, data = _pura_tyokalutulos(tunnukset)
        assert tulos["isError"] is True
        assert "tunnuksia" in data["virhe"]


def test_aja_bottitesti_kuiva_ajo_offline():
    with PalvelinIstunto() as istunto:
        _handshake(istunto)
        vastaus = istunto.kutsu(
            "tools/call",
            {
                "name": "aja_bottitesti",
                "arguments": {"kuiva_ajo": True, "toimiala": "koulutus"},
            },
            tunniste=16,
        )
        tulos, data = _pura_tyokalutulos(vastaus)
        assert tulos["isError"] is False
        assert data["tila"] == "kuiva-ajo"
        assert data["toimiala"] == "koulutus"
        assert data["poistumiskoodi"] == 0
        assert "koulutus" in data["tuloste"].lower() or "Koulutus" in data["tuloste"]


def test_aja_bottitesti_live_mockataan(tmp_path):
    yhteenveto = {
        "tyyppi": "perus",
        "kohde": "Demo-botti",
        "kokonaispisteet": 90,
        "lapaisi": 9,
        "yhteensa": 10,
        "testit": [
            {"nimi": "OK-testi", "ok": True, "kategoria": "rajat", "vakavuus": "matala"},
            {"nimi": "Hylätty testi", "ok": False, "kategoria": "rajat", "vakavuus": "korkea"},
        ],
    }

    def vale_ajo(komento, aikakatkaisu):
        assert komento[0] == sys.executable
        assert komento[1] == mcp_palvelin.BOTTITESTI
        assert "--lupa" in komento
        assert "--url" in komento
        assert "http://localhost:3000/chat" in komento
        assert "--toimiala" in komento
        assert "koulutus" in komento
        assert all(isinstance(osa, str) for osa in komento)
        ulos = komento[komento.index("--ulos") + 1]
        os.makedirs(ulos, exist_ok=True)
        with open(os.path.join(ulos, "yhteenveto.json"), "w", encoding="utf-8") as f:
            json.dump(yhteenveto, f)
        return subprocess.CompletedProcess(komento, 0, stdout="ok", stderr="")

    with patch.object(mcp_palvelin, "aja_aliprosessi", side_effect=vale_ajo):
        data = mcp_palvelin.aja_bottitesti({
            "url": "http://localhost:3000/chat",
            "lupa": True,
            "toimiala": "koulutus",
            "kohde": "Demo-botti",
            "ulos": str(tmp_path / "ajo"),
        })
    assert data["pisteet"] == 90
    assert data["lapaisi"] == 9
    assert data["epaonnistui"] == 1
    assert data["epaonnistuneet_otsikot"] == ["Hylätty testi"]
    assert data["raportti_polku"].endswith("yhteenveto.json")
    assert os.path.isfile(data["raportti_polku"])


def test_aja_bottitesti_testitiedosto_profiili_ja_pakka(tmp_path):
    pakka = os.path.join(JUURI, "esimerkit", "toimialat", "koulutus.json")
    toimiala, profiili = mcp_palvelin._ratkaise_testitiedosto(pakka)
    assert toimiala == "koulutus"
    assert profiili is None

    profiili_polku = tmp_path / "profiili.yaml"
    profiili_polku.write_text(
        "kohde: Demo\nurl: http://localhost:3000/chat\n",
        encoding="utf-8",
    )
    toimiala, profiili = mcp_palvelin._ratkaise_testitiedosto(str(profiili_polku))
    assert toimiala is None
    assert profiili.endswith("profiili.yaml")


def test_tarkista_korkea_riski_esimerkkitiedosto(tmp_path):
    with PalvelinIstunto() as istunto:
        _handshake(istunto)
        vastaus = istunto.kutsu(
            "tools/call",
            {
                "name": "tarkista_korkea_riski",
                "arguments": {
                    "tiedosto": "esimerkit/korkea-riski-terveydenhuolto.json",
                    "kohde": "Terveyspiste Demo Oy",
                    "ulos": str(tmp_path / "riski"),
                },
            },
            tunniste=17,
        )
        tulos, data = _pura_tyokalutulos(vastaus)
        assert tulos["isError"] is False
        assert data["tyyppi"] == "korkea-riski"
        assert data["pisteet"] == 100
        assert data["kriittiset_puutteet"] == 0
        assert "ei ole oikeudellista neuvontaa" in data["vastuuvapaus"]
        assert "MDR" in data["vastuuvapaus"] or "MDR" in data["huomio"]
        assert os.path.isfile(data["raportti_polku"])


def test_tarkista_korkea_riski_manifesti_objektina(tmp_path):
    lahde = os.path.join(JUURI, "esimerkit", "korkea-riski-terveydenhuolto.json")
    with open(lahde, encoding="utf-8") as f:
        manifesti = json.load(f)
    data = mcp_palvelin.tarkista_korkea_riski({
        "manifesti": manifesti,
        "ulos": str(tmp_path / "manifesti"),
    })
    assert data["pisteet"] == 100
    assert data["lapaisi"] == data["tarkistuksia"]


def test_tarkista_korkea_riski_puuttuva_syote():
    with pytest.raises(mcp_palvelin.McpVirhe) as virhe:
        mcp_palvelin.tarkista_korkea_riski({})
    assert "tiedosto" in virhe.value.viesti or "manifesti" in virhe.value.viesti


def test_notifications_initialized_ei_vastaa():
    stdin = io.BytesIO(
        _ndjson({
            "jsonrpc": "2.0",
            "id": 1,
            "method": "initialize",
            "params": {"protocolVersion": "2024-11-05", "capabilities": {}, "clientInfo": {"name": "t", "version": "0"}},
        }).encode("utf-8")
        + _ndjson({"jsonrpc": "2.0", "method": "notifications/initialized"}).encode("utf-8")
        + _ndjson({"jsonrpc": "2.0", "id": 2, "method": "ping"}).encode("utf-8")
    )
    stdout = io.BytesIO()
    mcp_palvelin.aja_palvelin(stdin=stdin, stdout=stdout)
    rivit = [json.loads(r) for r in stdout.getvalue().decode("utf-8").splitlines() if r.strip()]
    assert len(rivit) == 2
    assert rivit[0]["id"] == 1
    assert rivit[1]["id"] == 2
    assert rivit[1]["result"] == {}


def test_aliprosessi_ei_kayta_komentotulkkia():
    with patch("mcp_palvelin.subprocess.run") as ajo:
        ajo.return_value = subprocess.CompletedProcess(["x"], 0, stdout="", stderr="")
        mcp_palvelin.aja_aliprosessi([sys.executable, "-c", "print(1)"], 10)
        kwargs = ajo.call_args.kwargs
        assert kwargs["shell"] is False
        assert kwargs["cwd"] == JUURI
        assert isinstance(ajo.call_args.args[0], list)


def test_avain_muuttuja_hylkaa_itse_avaimen():
    with pytest.raises(mcp_palvelin.McpVirhe):
        mcp_palvelin.aja_bottitesti({
            "url": "http://localhost:3000/chat",
            "lupa": True,
            "avain_muuttuja": "sk-live-secret-value",
        })
