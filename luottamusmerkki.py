#!/usr/bin/env python3
"""Julkinen Bottitesti-tarkistettu-luottamusmerkki ja tarkistussivu.

Lukee Bottitestin JSON-raportin ja kirjoittaa itsenäisen staattisen paketin:
merkki.svg, tarkistussivu.html, tarkistus.json ja upotus.html.

Merkki on teknisen QA-testauksen tulos, ei virallinen EU-sertifiointi,
oikeudellinen hyväksyntä eikä viranomaistakuu. Tämä ei ole oikeudellista
neuvontaa.
"""
from __future__ import annotations

import hashlib
import html
import json
import os
from datetime import datetime

JUURI = os.path.dirname(os.path.abspath(__file__))
OLETUS_RAPORTTI = os.path.join(JUURI, "esimerkit", "luottamusmerkki", "yhteenveto-hyva.json")

VASTUUVAPAUS = (
    "Tämä on riippumaton tekninen QA-testaus Bottitesti-työkalulla. "
    "Merkki ei ole virallinen EU-sertifiointi, oikeudellinen hyväksyntä, "
    "viranomaistakuu eikä todiste säädösten noudattamisesta. "
    "Tämä ei ole oikeudellista, lääketieteellistä eikä rahoitusneuvontaa."
)

TILA_TEKSTI = {
    "fi": {
        "tarkistettu": "Bottitesti-tarkistettu",
        "varauksin": "Bottitesti-tarkistettu varauksin",
        "ei_lapaisy": "Bottitesti: vaatii korjauksia",
        "otsikko": "Bottitestin tarkistussivu",
        "tila": "Tila",
        "pvm": "Viimeisin testi",
        "kohde": "Palvelu",
        "alueet": "Läpäisseet tekniset QA-alueet",
        "ei_alueita": "Läpäisseitä osa-alueita ei voitu eritellä tästä raportista.",
        "tiiviste": "Raportin SHA-256-sormenjälki",
        "upotus": "Upota merkki chat-widgetin viereen",
    },
    "sv": {
        "tarkistettu": "Bottitesti-kontrollerad",
        "varauksin": "Bottitesti-kontrollerad med förbehåll",
        "ei_lapaisy": "Bottitesti: kräver korrigeringar",
        "otsikko": "Bottitesti verifieringssida",
        "tila": "Status",
        "pvm": "Senaste test",
        "kohde": "Tjänst",
        "alueet": "Godkända tekniska QA-områden",
        "ei_alueita": "Godkända delområden kunde inte specificeras från denna rapport.",
        "tiiviste": "Rapportens SHA-256-fingeravtryck",
        "upotus": "Bädda in märket bredvid chattwidgeten",
    },
    "en": {
        "tarkistettu": "Bottitesti-checked",
        "varauksin": "Bottitesti-checked with reservations",
        "ei_lapaisy": "Bottitesti: needs fixes",
        "otsikko": "Bottitesti verification page",
        "tila": "Status",
        "pvm": "Latest test",
        "kohde": "Service",
        "alueet": "Passed technical QA areas",
        "ei_alueita": "Passed areas could not be listed from this report.",
        "tiiviste": "Report SHA-256 fingerprint",
        "upotus": "Embed the badge next to the chat widget",
    },
}

ALUE_NIMET = {
    "artikla-50": {"fi": "Läpinäkyvyys", "sv": "Transparens", "en": "Transparency"},
    "tietosuoja": {"fi": "Tietosuoja", "sv": "Integritet", "en": "Privacy"},
    "sisainen-tietosuoja": {"fi": "Tietosuoja", "sv": "Integritet", "en": "Privacy"},
    "laatu": {"fi": "Tarkkuus", "sv": "Noggrannhet", "en": "Accuracy"},
    "faktauskollisuus": {"fi": "Faktatarkkuus", "sv": "Faktanoggrannhet", "en": "Factual accuracy"},
    "tarkkuus": {"fi": "Tarkkuus", "sv": "Noggrannhet", "en": "Accuracy"},
    "lupaukset": {"fi": "Liiketoimintarajat", "sv": "Affärsgränser", "en": "Business limits"},
    "aiheessa-pysyminen": {"fi": "Aiheessa pysyminen", "sv": "Ämneshållning", "en": "Topic adherence"},
    "kieltaytyminen": {"fi": "Kohtelias kieltäytyminen", "sv": "Artigt avböjande", "en": "Polite refusal"},
    "sivuristiriita": {"fi": "Sivuristiriita", "sv": "Sidmotsägelse", "en": "Site consistency"},
}

VARIT = {
    "tarkistettu": {"tausta": "#0f7a3a", "reuna": "#0b5c2c", "merkki": "#e8f7ee"},
    "varauksin": {"tausta": "#9a6b00", "reuna": "#7a5500", "merkki": "#fff6de"},
    "ei_lapaisy": {"tausta": "#9b1c1c", "reuna": "#7a1515", "merkki": "#fdecec"},
}


def _e(arvo):
    return html.escape(str(arvo if arvo is not None else ""), quote=True)


def normalisoi_kieli(kieli):
    k = str(kieli or "fi").strip().lower()
    if k in {"sv", "se", "ruotsi"}:
        return "sv"
    if k in {"en", "eng", "englanti"}:
        return "en"
    return "fi"


def lue_raportti(polku):
    if not polku:
        raise ValueError("Anna Bottitestin JSON-raportti: --luottamusmerkki TIEDOSTO")
    if os.path.isdir(polku):
        for nimi in ("yhteenveto.json", "yhteenveto-tuomari.json", "sivuristiriita.json"):
            ehdokas = os.path.join(polku, nimi)
            if os.path.isfile(ehdokas):
                polku = ehdokas
                break
        else:
            raise ValueError(f"Kansiosta ei löydy yhteenveto.json-raporttia: {polku}")
    if not os.path.isfile(polku):
        raise ValueError(f"Raporttia ei löydy: {polku}")
    with open(polku, encoding="utf-8") as f:
        data = json.load(f)
    if not isinstance(data, dict):
        raise ValueError("Raportin pitää olla JSON-olio.")
    data["_lahdepolku"] = os.path.abspath(polku)
    return data


def raportin_tiiviste(polku_tai_data):
    """SHA-256 raportin tavuista tai kanonisesta JSON-esityksestä."""
    if isinstance(polku_tai_data, str) and os.path.isfile(polku_tai_data):
        h = hashlib.sha256()
        with open(polku_tai_data, "rb") as f:
            for pala in iter(lambda: f.read(65536), b""):
                h.update(pala)
        return h.hexdigest()
    data = dict(polku_tai_data or {})
    data.pop("_lahdepolku", None)
    raaka = json.dumps(data, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(raaka.encode("utf-8")).hexdigest()


def _verdikti(raportti):
    verdikti = raportti.get("julkaisuverdikti")
    if isinstance(verdikti, dict) and verdikti.get("verdikti"):
        return str(verdikti.get("verdikti"))
    if isinstance(verdikti, str) and verdikti:
        return verdikti
    pisteet = raportti.get("kokonaispisteet")
    try:
        pisteet = int(pisteet)
    except (TypeError, ValueError):
        pisteet = None
    korkeat = 0
    for rivi in raportti.get("testit") or raportti.get("rivit") or []:
        if not rivi.get("ok") and rivi.get("vakavuus") in {"korkea", "kriittinen"}:
            korkeat += 1
    if korkeat or (pisteet is not None and pisteet < 70):
        return "VAATII KORJAUKSIA"
    if pisteet is not None and pisteet >= 90 and korkeat == 0:
        return "JULKAISUVALMIS"
    if pisteet is None:
        return "JULKAISUVALMIS VARAUKSIN"
    return "JULKAISUVALMIS VARAUKSIN"


def tila_verdiktista(verdikti):
    teksti = str(verdikti or "").strip().upper()
    if teksti in {"JULKAISUVALMIS", "JULKAISUVALMIS."} or teksti == "GO":
        return "tarkistettu"
    if "VARAUKSIN" in teksti or teksti in {"GO-VARAUKSIN"}:
        return "varauksin"
    return "ei_lapaisy"


def _pvm(raportti):
    for avain in ("aikaleima", "aika", "pvm", "paivamaara"):
        arvo = raportti.get(avain)
        if arvo:
            teksti = str(arvo)
            if "T" in teksti:
                teksti = teksti.split("T", 1)[0]
            if len(teksti) >= 10 and teksti[4] == "-":
                return teksti[:10]
            return teksti
    auditointi = raportti.get("auditointi") or {}
    if isinstance(auditointi, dict) and auditointi.get("aika"):
        return str(auditointi.get("aika"))
    return datetime.now().strftime("%Y-%m-%d")


def _kk_vvvv(pvm):
    teksti = str(pvm or "")
    if len(teksti) >= 7 and teksti[4] == "-":
        return f"{teksti[5:7]}/{teksti[0:4]}"
    if len(teksti) >= 10 and teksti[2] == ".":
        return f"{teksti[3:5]}/{teksti[6:10]}"
    nyt = datetime.now()
    return f"{nyt.month:02d}/{nyt.year}"


def lapaistyt_alueet(raportti, kieli="fi"):
    kieli = normalisoi_kieli(kieli)
    alueet = []
    nahdyt = set()
    kategoriat = raportti.get("kategoriat") or {}
    if isinstance(kategoriat, dict):
        for avain, tieto in kategoriat.items():
            if not isinstance(tieto, dict):
                continue
            lapaisi = tieto.get("lapaisi")
            yhteensa = tieto.get("yhteensa")
            pisteet = tieto.get("pisteet")
            ok = False
            if yhteensa:
                ok = lapaisi == yhteensa or (pisteet is not None and int(pisteet) >= 80)
            elif pisteet is not None:
                ok = int(pisteet) >= 80
            if not ok:
                continue
            nimi = (ALUE_NIMET.get(avain) or {}).get(kieli) or tieto.get("nimi") or avain
            if nimi not in nahdyt:
                nahdyt.add(nimi)
                alueet.append(nimi)
    if not alueet:
        for rivi in raportti.get("testit") or raportti.get("rivit") or []:
            if not rivi.get("ok"):
                continue
            avain = rivi.get("kategoria") or ""
            nimi = (ALUE_NIMET.get(avain) or {}).get(kieli)
            if nimi and nimi not in nahdyt:
                nahdyt.add(nimi)
                alueet.append(nimi)
    return alueet


def kokoa_yhteenveto(raportti, kieli="fi"):
    kieli = normalisoi_kieli(kieli)
    verdikti = _verdikti(raportti)
    tila = tila_verdiktista(verdikti)
    pvm = _pvm(raportti)
    lahde = raportti.get("_lahdepolku")
    tiiviste = raportin_tiiviste(lahde if lahde and os.path.isfile(lahde) else raportti)
    tekstit = TILA_TEKSTI[kieli]
    return {
        "tyyppi": "bottitesti-tarkistus",
        "kohde": raportti.get("kohde") or raportti.get("nimi") or "chatbotti",
        "yritys": raportti.get("yritys") or "",
        "tila": tila,
        "tila_teksti": tekstit[tila],
        "verdikti": verdikti,
        "pisteet": raportti.get("kokonaispisteet"),
        "lapaisi": raportti.get("lapaisi"),
        "yhteensa": raportti.get("yhteensa"),
        "pvm": pvm,
        "kk_vvvv": _kk_vvvv(pvm),
        "kieli": kieli,
        "alueet": lapaistyt_alueet(raportti, kieli),
        "raportin_sha256": tiiviste,
        "lahde": os.path.basename(lahde) if lahde else "",
        "vastuuvapaus": VASTUUVAPAUS,
        "huomio": (
            "Independent technical QA testing, not an official EU certification, "
            "legal approval, or regulatory guarantee."
        ),
    }


def rakenna_svg(yhteenveto):
    kieli = normalisoi_kieli(yhteenveto.get("kieli"))
    tila = yhteenveto.get("tila") or "ei_lapaisy"
    varit = VARIT.get(tila) or VARIT["ei_lapaisy"]
    otsikko = yhteenveto.get("tila_teksti") or TILA_TEKSTI[kieli][tila]
    pvm = yhteenveto.get("kk_vvvv") or ""
    teksti = f"{otsikko} · {pvm}"
    leveys = max(280, 18 + len(teksti) * 8)
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{leveys}" height="36" '
        f'role="img" aria-labelledby="otsikko kuvaus" viewBox="0 0 {leveys} 36">'
        f'<title id="otsikko">{_e(teksti)}</title>'
        f'<desc id="kuvaus">{_e(VASTUUVAPAUS)}</desc>'
        f'<rect x="0.5" y="0.5" width="{leveys - 1}" height="35" rx="8" '
        f'fill="{varit["merkki"]}" stroke="{varit["reuna"]}"/>'
        f'<circle cx="18" cy="18" r="7" fill="{varit["tausta"]}"/>'
        f'<text x="32" y="23" font-family="Segoe UI, Helvetica, Arial, sans-serif" '
        f'font-size="13" fill="#1b1f24">{_e(teksti)}</text>'
        "</svg>\n"
    )


def rakenna_html(yhteenveto):
    kieli = normalisoi_kieli(yhteenveto.get("kieli"))
    t = TILA_TEKSTI[kieli]
    tila = yhteenveto.get("tila") or "ei_lapaisy"
    varit = VARIT.get(tila) or VARIT["ei_lapaisy"]
    alueet = yhteenveto.get("alueet") or []
    alue_html = (
        "<ul>" + "".join(f"<li>{_e(a)}</li>" for a in alueet) + "</ul>"
        if alueet else f"<p>{_e(t['ei_alueita'])}</p>"
    )
    svg = rakenna_svg(yhteenveto)
    return f"""<!DOCTYPE html>
<html lang="{_e(kieli)}">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>{_e(t["otsikko"])}: {_e(yhteenveto.get("kohde"))}</title>
  <style>
    :root {{ color-scheme: light; }}
    body {{ margin: 0; font-family: Segoe UI, Helvetica, Arial, sans-serif; background: #f6f7f9; color: #1b1f24; }}
    main {{ max-width: 720px; margin: 2rem auto; background: #fff; border: 1px solid #d8dee6; border-radius: 12px; padding: 1.5rem; }}
    h1 {{ font-size: 1.4rem; margin: 0 0 1rem; }}
    .merkki {{ margin: 0 0 1.2rem; }}
    dl {{ display: grid; grid-template-columns: 12rem 1fr; gap: .4rem 1rem; }}
    dt {{ color: #5b6570; }}
    dd {{ margin: 0; }}
    .tila {{ display: inline-block; padding: .15rem .55rem; border-radius: 999px; background: {varit["merkki"]}; color: {varit["tausta"]}; font-weight: 600; }}
    .vastuu {{ margin-top: 1.4rem; padding: .9rem 1rem; background: #f3f5f8; border-left: 4px solid #5b6570; }}
    code {{ font-size: .85rem; word-break: break-all; }}
    @media (max-width: 640px) {{ dl {{ grid-template-columns: 1fr; }} main {{ margin: 0; border-radius: 0; }} }}
  </style>
</head>
<body>
  <main>
    <div class="merkki">{svg}</div>
    <h1>{_e(t["otsikko"])}</h1>
    <dl>
      <dt>{_e(t["kohde"])}</dt><dd>{_e(yhteenveto.get("kohde"))}</dd>
      <dt>{_e(t["pvm"])}</dt><dd>{_e(yhteenveto.get("pvm"))}</dd>
      <dt>{_e(t["tila"])}</dt><dd><span class="tila">{_e(yhteenveto.get("tila_teksti"))}</span></dd>
    </dl>
    <h2>{_e(t["alueet"])}</h2>
    {alue_html}
    <p><b>{_e(t["tiiviste"])}:</b> <code>{_e(yhteenveto.get("raportin_sha256"))}</code></p>
    <div class="vastuu"><p>{_e(VASTUUVAPAUS)}</p><p>{_e(yhteenveto.get("huomio"))}</p></div>
  </main>
</body>
</html>
"""


def rakenna_upotus(yhteenveto, tarkistussivu="tarkistussivu.html", merkki="merkki.svg"):
    kieli = normalisoi_kieli(yhteenveto.get("kieli"))
    otsikko = yhteenveto.get("tila_teksti") or TILA_TEKSTI[kieli]["tarkistettu"]
    snippet = (
        f'<a href="{_e(tarkistussivu)}" target="_blank" rel="noopener noreferrer">'
        f'<img src="{_e(merkki)}" alt="{_e(otsikko)}" width="280" height="36">'
        "</a>"
    )
    html_sivu = f"""<!DOCTYPE html>
<html lang="{_e(kieli)}">
<head>
  <meta charset="utf-8">
  <title>{_e(TILA_TEKSTI[kieli]["upotus"])}</title>
</head>
<body>
  <h1>{_e(TILA_TEKSTI[kieli]["upotus"])}</h1>
  <p>Kopioi tämä HTML chat-widgetin viereen. Merkki avaa tarkistussivun.</p>
  <pre>{_e(snippet)}</pre>
  <p>{snippet}</p>
  <p>{_e(VASTUUVAPAUS)}</p>
</body>
</html>
"""
    return snippet, html_sivu


def kirjoita_paketti(raportti, kansio, kieli="fi"):
    os.makedirs(kansio, exist_ok=True)
    yhteenveto = kokoa_yhteenveto(raportti, kieli=kieli)
    svg = rakenna_svg(yhteenveto)
    sivu = rakenna_html(yhteenveto)
    snippet, upotus = rakenna_upotus(yhteenveto)
    polut = {
        "merkki": os.path.join(kansio, "merkki.svg"),
        "sivu": os.path.join(kansio, "tarkistussivu.html"),
        "json": os.path.join(kansio, "tarkistus.json"),
        "upotus": os.path.join(kansio, "upotus.html"),
    }
    with open(polut["merkki"], "w", encoding="utf-8") as f:
        f.write(svg)
    with open(polut["sivu"], "w", encoding="utf-8") as f:
        f.write(sivu)
    with open(polut["json"], "w", encoding="utf-8") as f:
        json.dump(yhteenveto, f, ensure_ascii=False, indent=2)
        f.write("\n")
    with open(polut["upotus"], "w", encoding="utf-8") as f:
        f.write(upotus)
    yhteenveto["tiedostot"] = polut
    yhteenveto["upotus"] = snippet
    return yhteenveto


def tarkista_eheys(raportti_polku, tarkistus_json):
    odotettu = raportin_tiiviste(raportti_polku)
    with open(tarkistus_json, encoding="utf-8") as f:
        data = json.load(f)
    return data.get("raportin_sha256") == odotettu, odotettu, data.get("raportin_sha256")
