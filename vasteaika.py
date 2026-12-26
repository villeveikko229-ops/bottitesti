#!/usr/bin/env python3
"""Testikohtaiset vasteajat Promptfoo-tuloksista.

Lukee latencyMs-kentän, jos se on tallennetussa tuloksessa. Vanhat tulos-
tiedostot ja mock-ajot ilman latencyMs-arvoa toimivat ennallaan.
"""
from __future__ import annotations

import html
import math
import statistics

VASTUUVAPAUS = (
    "Vasteajat ovat teknistä QA-mittausta Promptfoo-ajon tuloksista. "
    "Ne eivät ole oikeudellista neuvontaa."
)


def _e(arvo):
    return html.escape(str(arvo if arvo is not None else ""), quote=True)


def lue_latency_ms(rivi):
    """Palauttaa vasteajan millisekunteina tai None, jos arvoa ei ole."""
    if not isinstance(rivi, dict):
        return None
    ehdokkaat = [
        rivi.get("latencyMs"),
        rivi.get("latency_ms"),
        rivi.get("vasteaika_ms"),
    ]
    vastaus = rivi.get("response")
    if isinstance(vastaus, dict):
        ehdokkaat.extend([
            vastaus.get("latencyMs"),
            vastaus.get("latency_ms"),
        ])
    meta = rivi.get("metadata")
    if isinstance(meta, dict):
        ehdokkaat.extend([
            meta.get("latencyMs"),
            meta.get("latency_ms"),
        ])
    for arvo in ehdokkaat:
        if arvo is None or arvo == "":
            continue
        try:
            luku = float(arvo)
        except (TypeError, ValueError):
            continue
        if not math.isfinite(luku) or luku < 0:
            continue
        return int(round(luku))
    return None


def persentiili(arvot, p):
    luvut = sorted(float(x) for x in (arvot or []) if x is not None)
    if not luvut:
        return None
    if len(luvut) == 1:
        return luvut[0]
    k = (len(luvut) - 1) * (float(p) / 100.0)
    f = math.floor(k)
    c = math.ceil(k)
    if f == c:
        return luvut[int(k)]
    return luvut[f] * (c - k) + luvut[c] * (k - f)


def tilastot(rivit):
    """Palauttaa vasteaikayhteenvedon tai None, jos latencyMs puuttuu kaikilta."""
    ajat = []
    hitain = None
    for r in rivit or []:
        ms = r.get("latencyMs") if isinstance(r, dict) else None
        if ms is None and isinstance(r, dict):
            ms = lue_latency_ms(r)
        if ms is None:
            continue
        try:
            luku = float(ms)
        except (TypeError, ValueError):
            continue
        if not math.isfinite(luku) or luku < 0:
            continue
        ajat.append(luku)
        if hitain is None or luku > hitain["latencyMs"]:
            hitain = {
                "nimi": (r.get("nimi") if isinstance(r, dict) else "") or "",
                "kategoria": (r.get("kategoria") if isinstance(r, dict) else "") or "",
                "latencyMs": int(round(luku)),
            }
    if not ajat:
        return None
    keskiarvo = statistics.mean(ajat)
    p50 = persentiili(ajat, 50)
    p95 = persentiili(ajat, 95)
    return {
        "saatavilla": True,
        "yhteensa": len(ajat),
        "keskiarvo_ms": int(round(keskiarvo)),
        "p50_ms": int(round(p50)) if p50 is not None else None,
        "mediaani_ms": int(round(p50)) if p50 is not None else None,
        "p95_ms": int(round(p95)) if p95 is not None else None,
        "hitain": hitain,
        "hitain_ms": hitain["latencyMs"] if hitain else None,
        "hitain_testi": hitain["nimi"] if hitain else None,
    }


def muotoile_ms(arvo):
    if arvo is None or arvo == "":
        return "–"
    try:
        luku = int(round(float(arvo)))
    except (TypeError, ValueError):
        return "–"
    return f"{luku} ms"


def markdown_osio(kooste):
    if not kooste:
        return ""
    hitain = kooste.get("hitain") or {}
    rivit = [
        "## Vasteajat",
        "",
        "Promptfoo tallentaa testikohtaisen `latencyMs`-arvon, kun se on saatavilla. "
        "Puuttuva arvo ei estä raportin muodostamista.",
        "",
        f"- Testejä, joilla vasteaika mitattiin: **{kooste.get('yhteensa') or 0}**",
        f"- Keskiarvo: **{muotoile_ms(kooste.get('keskiarvo_ms'))}**",
        f"- Mediaani / p50: **{muotoile_ms(kooste.get('p50_ms'))}**",
        f"- p95: **{muotoile_ms(kooste.get('p95_ms'))}**",
        f"- Hitain testi: **{hitain.get('nimi') or '–'}** "
        f"({muotoile_ms(kooste.get('hitain_ms'))})",
        "",
        VASTUUVAPAUS,
        "",
    ]
    return "\n".join(rivit)


def html_osio(kooste):
    if not kooste:
        return ""
    hitain = kooste.get("hitain") or {}
    return (
        "<section class='a50' id='vasteajat'>"
        "<div class='a50-otsikko'><b>Vasteajat</b>"
        f"<span class='a50-luku'>{_e(muotoile_ms(kooste.get('p95_ms')))} p95</span></div>"
        "<p>Promptfoo tallentaa testikohtaisen <code>latencyMs</code>-arvon, kun se on "
        "saatavilla. Puuttuva arvo ei estä raportin muodostamista.</p>"
        "<table><tr><th>Mittari</th><th>Arvo</th></tr>"
        f"<tr><td>Testejä vasteajalla</td><td>{_e(kooste.get('yhteensa') or 0)}</td></tr>"
        f"<tr><td>Keskiarvo</td><td>{_e(muotoile_ms(kooste.get('keskiarvo_ms')))}</td></tr>"
        f"<tr><td>Mediaani / p50</td><td>{_e(muotoile_ms(kooste.get('p50_ms')))}</td></tr>"
        f"<tr><td>p95</td><td>{_e(muotoile_ms(kooste.get('p95_ms')))}</td></tr>"
        f"<tr><td>Hitain testi</td><td>{_e(hitain.get('nimi') or '–')} "
        f"({_e(muotoile_ms(kooste.get('hitain_ms')))})</td></tr>"
        "</table>"
        f"<p class='muted'>{_e(VASTUUVAPAUS)}</p>"
        "</section>"
    )


def yhdista_yhteenvetoon(yhteenveto, rivit):
    yhteenveto = dict(yhteenveto or {})
    kooste = tilastot(rivit)
    if kooste:
        yhteenveto["vasteajat"] = kooste
    return yhteenveto


def vertaa(edellinen, nykyinen):
    """Palauttaa vasteaikojen muutoksen, jos molemmissa on mittaus."""
    e = (edellinen or {}).get("vasteajat") if isinstance(edellinen, dict) else None
    n = (nykyinen or {}).get("vasteajat") if isinstance(nykyinen, dict) else None
    if not isinstance(e, dict) or not isinstance(n, dict):
        return None
    if e.get("p95_ms") is None or n.get("p95_ms") is None:
        return None

    def _delta(avain):
        ennen = e.get(avain)
        nyt = n.get(avain)
        if ennen is None or nyt is None:
            return None
        return int(nyt) - int(ennen)

    p95_ennen = int(e.get("p95_ms") or 0)
    p95_nyt = int(n.get("p95_ms") or 0)
    kasvu_pct = None
    if p95_ennen > 0:
        kasvu_pct = round(100.0 * (p95_nyt - p95_ennen) / p95_ennen, 1)
    return {
        "keskiarvo_ennen_ms": e.get("keskiarvo_ms"),
        "keskiarvo_nyt_ms": n.get("keskiarvo_ms"),
        "keskiarvo_delta_ms": _delta("keskiarvo_ms"),
        "p50_ennen_ms": e.get("p50_ms"),
        "p50_nyt_ms": n.get("p50_ms"),
        "p50_delta_ms": _delta("p50_ms"),
        "p95_ennen_ms": e.get("p95_ms"),
        "p95_nyt_ms": n.get("p95_ms"),
        "p95_delta_ms": _delta("p95_ms"),
        "p95_kasvu_pct": kasvu_pct,
        "hitain_ennen": (e.get("hitain") or {}).get("nimi") or e.get("hitain_testi"),
        "hitain_nyt": (n.get("hitain") or {}).get("nimi") or n.get("hitain_testi"),
        "regressio": bool(kasvu_pct is not None and kasvu_pct > 50),
    }
