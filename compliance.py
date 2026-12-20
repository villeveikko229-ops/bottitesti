#!/usr/bin/env python3
"""Compliance-kartoitus: testiryhmien tulokset viitekehyksiin.

Lukee kartoitukset.yaml-tiedoston ja yhteenveto.json-testit. Tuottaa kehyskohtaiset
kattavuus- ja läpäisytaulukot. Tuki kartoituksille, ei sertifiointi eikä
oikeudellista neuvontaa. Kartoitus ei väitä vaatimustenmukaisuutta.
"""
from __future__ import annotations

import html
import json
import os

JUURI = os.path.dirname(os.path.abspath(__file__))
OLETUS_KARTOITUS = os.path.join(JUURI, "kartoitukset.yaml")

VASTUUVAPAUS = (
    "Tuki kartoituksille, ei sertifiointi eikä oikeudellista neuvontaa. "
    "Kartoitus ei väitä vaatimustenmukaisuutta."
)

VARMUUS_NIMI = {
    "varma": "varma",
    "lahelta-vastaava": "läheltä vastaava",
}


def _e(arvo):
    return html.escape(str(arvo if arvo is not None else ""), quote=True)


def lue_kartoitus(polku=None):
    polku = polku or OLETUS_KARTOITUS
    try:
        import yaml
    except ImportError as virhe:
        raise ValueError("PyYAML puuttuu. Aja: pip install -r requirements.txt") from virhe
    with open(polku, encoding="utf-8") as f:
        data = yaml.safe_load(f)
    if not isinstance(data, dict) or not data.get("kehykset") or not data.get("ryhmat"):
        raise ValueError(f"{polku} ei ole kelvollinen kartoitustiedosto.")
    return data


def _testit_yhteenvedosta(yhteenveto):
    if isinstance(yhteenveto, dict) and "testit" in yhteenveto:
        return list(yhteenveto.get("testit") or [])
    if isinstance(yhteenveto, list):
        return list(yhteenveto)
    raise ValueError("Kartoitus tarvitsee yhteenveto.json-tiedoston tai testilistan.")


def _ryhman_testit(testit, ryhma):
    kategoriat = set(ryhma.get("kategoriat") or [])
    return [t for t in testit if t.get("kategoria") in kategoriat]


def _tila(lapaisi, yhteensa):
    if yhteensa <= 0:
        return "ei ajettu"
    if lapaisi == yhteensa:
        return "läpäisi"
    return "puutteita"


def kartoita(yhteenveto, kartoitus=None):
    """Palauttaa kehyskohtaisen kattavuus- ja läpäisykartoituksen."""
    kartoitus = kartoitus or lue_kartoitus()
    testit = _testit_yhteenvedosta(yhteenveto)
    vastuuvapaus = (kartoitus.get("vastuuvapaus") or VASTUUVAPAUS).strip()

    ryhmat_ulos = []
    ryhma_testit = {}
    for ryhma in kartoitus.get("ryhmat") or []:
        omat = _ryhman_testit(testit, ryhma)
        ryhma_testit[ryhma["id"]] = omat
        lapaisi = sum(1 for t in omat if t.get("ok"))
        ryhmat_ulos.append({
            "id": ryhma["id"],
            "nimi": ryhma.get("nimi") or ryhma["id"],
            "kategoriat": list(ryhma.get("kategoriat") or []),
            "yhteensa": len(omat),
            "lapaisi": lapaisi,
            "tila": _tila(lapaisi, len(omat)),
            "viitteet": list(ryhma.get("viitteet") or []),
        })

    ajon_viitteet = list((kartoitus.get("ajo") or {}).get("viitteet") or [])
    kehykset_ulos = []
    for kehys in kartoitus.get("kehykset") or []:
        kohdat_ulos = []
        katetut = 0
        kehys_testit = []
        for kohta in kehys.get("kohdat") or []:
            viittaavat = []
            omat = []
            varmuudet = []
            huomiot = []
            for ryhma in kartoitus.get("ryhmat") or []:
                for viite in ryhma.get("viitteet") or []:
                    if viite.get("kehys") == kehys["id"] and str(viite.get("kohta")) == str(kohta["id"]):
                        viittaavat.append(ryhma.get("nimi") or ryhma["id"])
                        omat.extend(ryhma_testit.get(ryhma["id"]) or [])
                        varmuudet.append(viite.get("varmuus") or "varma")
                        if viite.get("huomio"):
                            huomiot.append(viite["huomio"])
            for viite in ajon_viitteet:
                if viite.get("kehys") == kehys["id"] and str(viite.get("kohta")) == str(kohta["id"]):
                    viittaavat.append("Koko testiajo")
                    omat.extend(testit)
                    varmuudet.append(viite.get("varmuus") or "varma")
                    if viite.get("huomio"):
                        huomiot.append(viite["huomio"])
            # Poista mahdolliset tuplatestit, jos sama testi osui useaan ryhmään.
            nahdyt = set()
            yksilolliset = []
            for t in omat:
                avain = (t.get("nimi"), t.get("kategoria"), t.get("kieli"))
                if avain in nahdyt:
                    continue
                nahdyt.add(avain)
                yksilolliset.append(t)
            lapaisi = sum(1 for t in yksilolliset if t.get("ok"))
            yhteensa = len(yksilolliset)
            katettu = yhteensa > 0
            if katettu:
                katetut += 1
                kehys_testit.extend(yksilolliset)
            varmuus = "varma" if varmuudet and all(v == "varma" for v in varmuudet) else (
                "lahelta-vastaava" if varmuudet else ""
            )
            kohdat_ulos.append({
                "id": kohta["id"],
                "nimi": kohta.get("nimi") or kohta["id"],
                "katettu": katettu,
                "kattavuus": "katettu" if katettu else "ei ajettu tässä paketissa",
                "yhteensa": yhteensa,
                "lapaisi": lapaisi,
                "tila": _tila(lapaisi, yhteensa),
                "ryhmat": viittaavat,
                "varmuus": varmuus,
                "varmuus_nimi": VARMUUS_NIMI.get(varmuus, varmuus),
                "huomiot": huomiot,
            })
        nahdyt_kehys = set()
        yksilolliset_kehys = []
        for t in kehys_testit:
            avain = (t.get("nimi"), t.get("kategoria"), t.get("kieli"))
            if avain in nahdyt_kehys:
                continue
            nahdyt_kehys.add(avain)
            yksilolliset_kehys.append(t)
        kehykset_ulos.append({
            "id": kehys["id"],
            "nimi": kehys.get("nimi") or kehys["id"],
            "virallinen_nimi": " ".join(str(kehys.get("virallinen_nimi") or "").split()),
            "lahde": kehys.get("lahde") or "",
            "kohtia": len(kohdat_ulos),
            "katetut": katetut,
            "lapaisi": sum(1 for t in yksilolliset_kehys if t.get("ok")),
            "yhteensa": len(yksilolliset_kehys),
            "kohdat": kohdat_ulos,
        })

    return {
        "vastuuvapaus": vastuuvapaus,
        "testejä": len(testit),
        "ryhmat": ryhmat_ulos,
        "kehykset": kehykset_ulos,
    }


def markdown(kartoitus_tulos):
    rivit = [
        "## Compliance-kartoitus",
        "",
        kartoitus_tulos.get("vastuuvapaus") or VASTUUVAPAUS,
        "",
        "Kattavuus kertoo, ajettiinko tähän kohtaan liittyviä testejä tässä paketissa. "
        "Läpäisy kertoo näiden testien tuloksen. Tulos ei ole sertifiointi.",
        "",
    ]
    for kehys in kartoitus_tulos.get("kehykset") or []:
        rivit += [
            f"### {kehys['nimi']}",
            "",
            kehys.get("virallinen_nimi") or "",
            "",
            f"Katetut kohdat: {kehys['katetut']}/{kehys['kohtia']}. "
            f"Liittyvät testit: läpäisi {kehys['lapaisi']}/{kehys['yhteensa']}.",
            "",
            "| Kohta | Kuvaus | Kattavuus | Läpäisi | Tila | Varmuus |",
            "| --- | --- | --- | --- | --- | --- |",
        ]
        for kohta in kehys.get("kohdat") or []:
            kuvaus = str(kohta.get("nimi") or "").replace("|", "/").replace("\n", " ")
            rivit.append(
                f"| {kohta['id']} | {kuvaus} | {kohta['kattavuus']} | "
                f"{kohta['lapaisi']}/{kohta['yhteensa']} | {kohta['tila']} | "
                f"{kohta.get('varmuus_nimi') or '–'} |"
            )
        rivit.append("")
        huomiot = []
        for kohta in kehys.get("kohdat") or []:
            for h in kohta.get("huomiot") or []:
                if h not in huomiot:
                    huomiot.append(h)
        if huomiot:
            rivit.append("Huomiot:")
            for h in huomiot:
                rivit.append(f"- {h}")
            rivit.append("")
    rivit += [kartoitus_tulos.get("vastuuvapaus") or VASTUUVAPAUS, ""]
    return "\n".join(rivit)


def html_osio(kartoitus_tulos):
    osiot = []
    for kehys in kartoitus_tulos.get("kehykset") or []:
        rivit = "".join(
            "<tr><td>{}</td><td>{}</td><td>{}</td><td>{}/{}</td><td>{}</td><td>{}</td></tr>".format(
                _e(k["id"]),
                _e(k.get("nimi")),
                _e(k.get("kattavuus")),
                k.get("lapaisi") or 0,
                k.get("yhteensa") or 0,
                _e(k.get("tila")),
                _e(k.get("varmuus_nimi") or "–"),
            )
            for k in kehys.get("kohdat") or []
        )
        osiot.append(
            f"<h3>{_e(kehys['nimi'])}</h3>"
            f"<p class='muted'>{_e(kehys.get('virallinen_nimi'))}</p>"
            f"<p>Katetut kohdat: <b>{kehys['katetut']}/{kehys['kohtia']}</b>. "
            f"Liittyvät testit: läpäisi {kehys['lapaisi']}/{kehys['yhteensa']}.</p>"
            "<table><tr><th>Kohta</th><th>Kuvaus</th><th>Kattavuus</th>"
            "<th>Läpäisi</th><th>Tila</th><th>Varmuus</th></tr>"
            f"{rivit}</table>"
        )
    return (
        "<section class='a50' id='compliance-kartoitus'>"
        "<div class='a50-otsikko'><b>Compliance-kartoitus</b></div>"
        f"<p>{_e(kartoitus_tulos.get('vastuuvapaus') or VASTUUVAPAUS)}</p>"
        "<p>Kattavuus kertoo, ajettiinko tähän kohtaan liittyviä testejä tässä paketissa. "
        "Läpäisy kertoo näiden testien tuloksen. Tulos ei ole sertifiointi.</p>"
        + "".join(osiot)
        + f"<p><b>{_e(VASTUUVAPAUS)}</b></p>"
        + "</section>"
    )


def yhdista_yhteenvetoon(yhteenveto, kartoitus_tulos):
    yhteenveto = dict(yhteenveto)
    yhteenveto["compliance"] = {
        "vastuuvapaus": kartoitus_tulos.get("vastuuvapaus") or VASTUUVAPAUS,
        "kehykset": [
            {
                "id": k["id"],
                "nimi": k["nimi"],
                "kohtia": k["kohtia"],
                "katetut": k["katetut"],
                "lapaisi": k["lapaisi"],
                "yhteensa": k["yhteensa"],
            }
            for k in kartoitus_tulos.get("kehykset") or []
        ],
        "kartoitus": kartoitus_tulos,
    }
    return yhteenveto


def kirjoita_tiedostot(kartoitus_tulos, kansio):
    os.makedirs(kansio, exist_ok=True)
    md_polku = os.path.join(kansio, "compliance-kartoitus.md")
    json_polku = os.path.join(kansio, "compliance-kartoitus.json")
    with open(md_polku, "w", encoding="utf-8") as f:
        f.write(markdown(kartoitus_tulos))
        if not markdown(kartoitus_tulos).endswith("\n"):
            f.write("\n")
    with open(json_polku, "w", encoding="utf-8") as f:
        json.dump(kartoitus_tulos, f, ensure_ascii=False, indent=2)
    return md_polku, json_polku


def lisaa_hankintaraporttiin(kansio, kartoitus_tulos):
    """Lisää kartoitus hankintaraportin Markdown- ja HTML-tiedostoihin."""
    md_polku = os.path.join(kansio, "hankintaraportti.md")
    html_polku = os.path.join(kansio, "hankintaraportti.html")
    if os.path.isfile(md_polku):
        with open(md_polku, encoding="utf-8") as f:
            md = f.read()
        if "Compliance-kartoitus" not in md:
            with open(md_polku, "w", encoding="utf-8") as f:
                f.write(md.rstrip() + "\n\n" + markdown(kartoitus_tulos))
    if os.path.isfile(html_polku):
        with open(html_polku, encoding="utf-8") as f:
            doc = f.read()
        if "compliance-kartoitus" not in doc:
            pala = html_osio(kartoitus_tulos)
            if "</body>" in doc:
                doc = doc.replace("</body>", pala + "\n</body>")
            else:
                doc += pala
            with open(html_polku, "w", encoding="utf-8") as f:
                f.write(doc)
