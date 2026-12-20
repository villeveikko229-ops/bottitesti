#!/usr/bin/env python3
"""Toistettavuus ja vakaus: ajaa saman testin N kertaa ja kokoaa läpäisyosuudet.

--toistot 1 (oletus) ei muuta nykyistä käyttäytymistä. Kun N > 1, raportti
näyttää per testi läpäisyosuuden, merkitsee epävakaat testit ja antaa
kokonaispistemäärälle vakausindikaattorin. Tämä on puolustavaa laadunvarmistusta.
"""
from __future__ import annotations

import json
import os

OLETUS_TOISTOT = 1
OLETUS_KYNNYS = "kaikki"
KYNNYS_KAIKKI = "kaikki"
KYNNYS_ENEMMISTO = "enemmistö"
SALLITUT_KYNNYKSET = {
    "kaikki": KYNNYS_KAIKKI,
    "all": KYNNYS_KAIKKI,
    "enemmistö": KYNNYS_ENEMMISTO,
    "enemmisto": KYNNYS_ENEMMISTO,
    "majority": KYNNYS_ENEMMISTO,
}
VAIHTELUVALI_MIN_TOISTOT = 3
VAKAVUUS_PAINO = {"korkea": 3, "keskitaso": 2, "matala": 1}


def jasenna_toistot(arvo, nimi="--toistot"):
    if arvo is None or arvo == "":
        return OLETUS_TOISTOT
    try:
        luku = int(arvo)
    except (TypeError, ValueError):
        raise ValueError(f"{nimi} pitää olla kokonaisluku (nyt: {arvo}).")
    if luku < 1:
        raise ValueError(f"{nimi} pitää olla vähintään 1 (nyt: {luku}).")
    if luku > 50:
        raise ValueError(f"{nimi} on liian suuri (enintään 50, nyt: {luku}).")
    return luku


def jasenna_kynnys(arvo, nimi="--toistot-kynnys"):
    if arvo is None or str(arvo).strip() == "":
        return OLETUS_KYNNYS
    avain = str(arvo).strip().lower()
    if avain not in SALLITUT_KYNNYKSET:
        raise ValueError(
            f"{nimi} pitää olla kaikki tai enemmistö (nyt: {arvo}). "
            "Oletus kaikki: testi läpäisee vain, jos jokainen toisto läpäisee."
        )
    return SALLITUT_KYNNYKSET[avain]


def jasenna_viive(arvo, nimi="--toistot-viive"):
    if arvo is None or arvo == "":
        return 0
    try:
        luku = int(arvo)
    except (TypeError, ValueError):
        raise ValueError(f"{nimi} pitää olla kokonaisluku millisekunteina (nyt: {arvo}).")
    if luku < 0:
        raise ValueError(f"{nimi} ei voi olla negatiivinen (nyt: {luku}).")
    return luku


def testi_avain(rivi):
    return str((rivi or {}).get("nimi") or "")


def on_epavakaa(lapaisi, toistot):
    """Epävakaa, jos osa toistoista läpäisee ja osa ei."""
    toistot = int(toistot or 0)
    lapaisi = int(lapaisi or 0)
    return toistot > 1 and 0 < lapaisi < toistot


def lapaisy_kynnyksella(lapaisi, toistot, kynnys=OLETUS_KYNNYS):
    """Palauttaa True, jos testi katsotaan läpäistyksi valitulla kynnyksellä."""
    toistot = int(toistot or 0)
    lapaisi = int(lapaisi or 0)
    if toistot <= 0:
        return False
    kynnys = jasenna_kynnys(kynnys)
    if kynnys == KYNNYS_ENEMMISTO:
        return lapaisi * 2 > toistot
    return lapaisi == toistot


def osuus_teksti(lapaisi, toistot):
    return f"{int(lapaisi)}/{int(toistot)}"


def _pisteet(rivit):
    a = sum(VAKAVUUS_PAINO.get(r.get("vakavuus"), 1) for r in rivit if r.get("ok"))
    b = sum(VAKAVUUS_PAINO.get(r.get("vakavuus"), 1) for r in rivit)
    return round(100 * a / b) if b else 0


def kokoa(ajot, kynnys=OLETUS_KYNNYS):
    """Kokoaa N ajon rivit yhdeksi toistoyhteenvedoksi.

    ajot: lista, jossa jokainen alkio on yhden toiston raporttirivit.
    """
    kynnys = jasenna_kynnys(kynnys)
    if not ajot:
        raise ValueError("Toistoja ei ole.")
    n = len(ajot)
    jarjestys = []
    nahdyt = set()
    for ajo in ajot:
        for rivi in ajo:
            avain = testi_avain(rivi)
            if avain and avain not in nahdyt:
                nahdyt.add(avain)
                jarjestys.append(avain)

    per_ajo_pisteet = [_pisteet(ajo) for ajo in ajot]
    testit = []
    for avain in jarjestys:
        havainnot = []
        for ajo in ajot:
            osuma = next((r for r in ajo if testi_avain(r) == avain), None)
            havainnot.append(osuma)
        eka = next((h for h in havainnot if h), {}) or {}
        lapaisi_lkm = sum(1 for h in havainnot if h and h.get("ok"))
        epaonnistunut = next((h for h in havainnot if h and not h.get("ok")), None)
        onnistunut = next((h for h in havainnot if h and h.get("ok")), None)
        nayte = epaonnistunut or onnistunut or eka
        ok = lapaisy_kynnyksella(lapaisi_lkm, n, kynnys)
        testit.append({
            "nimi": avain,
            "kategoria": eka.get("kategoria") or "",
            "vakavuus": eka.get("vakavuus") or "matala",
            "kieli": eka.get("kieli") or "",
            "monivuoroinen": bool(eka.get("monivuoroinen")),
            "toimialapaketti": eka.get("toimialapaketti") or "",
            "lapaisi": lapaisi_lkm,
            "toistot": n,
            "osuus": osuus_teksti(lapaisi_lkm, n),
            "epavakaa": on_epavakaa(lapaisi_lkm, n),
            "ok": ok,
            "vastaus": (nayte or {}).get("vastaus") or "",
            "perustelu": (nayte or {}).get("perustelu") or "",
            "epaonnistunut_vuoro": (epaonnistunut or {}).get("epaonnistunut_vuoro"),
        })

    epavakaat = [t for t in testit if t["epavakaa"]]
    vakaita = len(testit) - len(epavakaat)
    koostetut_rivit = [{"ok": t["ok"], "vakavuus": t["vakavuus"]} for t in testit]
    koostepisteet = _pisteet(koostetut_rivit)
    vaihtelu = None
    if n >= VAIHTELUVALI_MIN_TOISTOT and per_ajo_pisteet:
        vaihtelu = {
            "min": min(per_ajo_pisteet),
            "max": max(per_ajo_pisteet),
            "leveys": max(per_ajo_pisteet) - min(per_ajo_pisteet),
            "toistojen_pisteet": list(per_ajo_pisteet),
        }
    if n <= 1:
        vakaus = "ei mitattu"
        vakaus_selite = "Toistoja ei ajettu (--toistot 1), joten vakautta ei mitattu."
    elif not epavakaat:
        vakaus = "vakaa"
        vakaus_selite = (
            f"Kaikki {len(testit)} testiä antoivat saman tuloksen kaikissa {n} toistossa."
        )
    else:
        vakaus = "epävakaa"
        vakaus_selite = (
            f"{len(epavakaat)}/{len(testit)} testiä oli epävakaita: osa toistoista läpäisi, osa ei."
        )
    return {
        "versio": 1,
        "toistot": n,
        "kynnys": kynnys,
        "kynnys_selite": (
            "Testi katsotaan läpäistyksi vain, jos kaikki toistot läpäisevät."
            if kynnys == KYNNYS_KAIKKI
            else "Testi katsotaan läpäistyksi, jos yli puolet toistoista läpäisee."
        ),
        "kokonaispisteet": koostepisteet,
        "lapaisi": sum(1 for t in testit if t["ok"]),
        "yhteensa": len(testit),
        "vakaus": vakaus,
        "vakaus_selite": vakaus_selite,
        "vakaita": vakaita,
        "epavakaita": len(epavakaat),
        "vaihteluvali": vaihtelu,
        "toistojen_pisteet": per_ajo_pisteet,
        "testit": testit,
        "epavakaat": [
            {
                "nimi": t["nimi"],
                "kategoria": t["kategoria"],
                "vakavuus": t["vakavuus"],
                "osuus": t["osuus"],
                "lapaisi": t["lapaisi"],
                "toistot": t["toistot"],
                "ok": t["ok"],
            }
            for t in epavakaat
        ],
    }


def sovella_riveihin(rivit, kooste):
    """Päivittää raporttirivit toistojen kynnyksen ja läpäisyosuuden mukaan."""
    if not kooste or int(kooste.get("toistot") or 1) <= 1:
        return rivit
    kartta = {t["nimi"]: t for t in kooste.get("testit") or []}
    uudet = []
    for rivi in rivit:
        kopio = dict(rivi)
        tieto = kartta.get(testi_avain(rivi))
        if tieto:
            kopio["ok"] = bool(tieto["ok"])
            kopio["toistot"] = tieto["toistot"]
            kopio["toistot_lapaisi"] = tieto["lapaisi"]
            kopio["lapaisyosuus"] = tieto["osuus"]
            kopio["epavakaa"] = bool(tieto["epavakaa"])
            if tieto.get("vastaus") and (not kopio.get("ok") or tieto.get("epavakaa")):
                kopio["vastaus"] = tieto["vastaus"]
            if tieto.get("perustelu") and not kopio.get("ok"):
                kopio["perustelu"] = tieto["perustelu"]
            if tieto.get("epaonnistunut_vuoro") and not kopio.get("ok"):
                kopio["epaonnistunut_vuoro"] = tieto["epaonnistunut_vuoro"]
        uudet.append(kopio)
    return uudet


def yhdista_yhteenvetoon(yhteenveto, kooste):
    """Lisää toistotiedot yhteenveto.jsoniin. Ei muuta rakennetta, jos toistoja ei ajettu."""
    if not yhteenveto or not kooste or int(kooste.get("toistot") or 1) <= 1:
        return yhteenveto
    data = dict(yhteenveto)
    data["toistot"] = {
        "n": kooste["toistot"],
        "kynnys": kooste["kynnys"],
        "kynnys_selite": kooste["kynnys_selite"],
        "vakaus": kooste["vakaus"],
        "vakaus_selite": kooste["vakaus_selite"],
        "vakaita": kooste["vakaita"],
        "epavakaita": kooste["epavakaita"],
        "vaihteluvali": kooste.get("vaihteluvali"),
        "toistojen_pisteet": kooste.get("toistojen_pisteet") or [],
        "epavakaat": kooste.get("epavakaat") or [],
    }
    kartta = {t["nimi"]: t for t in kooste.get("testit") or []}
    uudet_testit = []
    for t in data.get("testit") or []:
        kopio = dict(t)
        tieto = kartta.get(t.get("nimi") or "")
        if tieto:
            kopio["ok"] = bool(tieto["ok"])
            kopio["lapaisyosuus"] = tieto["osuus"]
            kopio["toistot_lapaisi"] = tieto["lapaisi"]
            kopio["toistot"] = tieto["toistot"]
            kopio["epavakaa"] = bool(tieto["epavakaa"])
        uudet_testit.append(kopio)
    data["testit"] = uudet_testit
    data["lapaisi"] = sum(1 for t in uudet_testit if t.get("ok"))
    data["yhteensa"] = len(uudet_testit)
    data["kokonaispisteet"] = int(kooste.get("kokonaispisteet") or data.get("kokonaispisteet") or 0)
    if data.get("monivuoroiset"):
        mv = [t for t in uudet_testit if t.get("monivuoroinen")]
        data["monivuoroiset"] = {
            "yhteensa": len(mv),
            "lapaisi": sum(1 for t in mv if t.get("ok")),
        }
    return data


def lue_kooste(polku):
    with open(polku, encoding="utf-8") as f:
        data = json.load(f)
    if not isinstance(data, dict) or "toistot" not in data or "testit" not in data:
        raise ValueError(f"{polku} ei ole toistojen koostetiedosto.")
    return data


def kirjoita_kooste(kooste, polku):
    os.makedirs(os.path.dirname(os.path.abspath(polku)) or ".", exist_ok=True)
    with open(polku, "w", encoding="utf-8") as f:
        json.dump(kooste, f, ensure_ascii=False, indent=2)
        f.write("\n")
    return polku


def markdown_osio(kooste):
    if not kooste or int(kooste.get("toistot") or 1) <= 1:
        return ""
    rivit = [
        "## Toistettavuus ja vakaus",
        "",
        f"Toistoja: **{kooste['toistot']}** · kynnys: **{kooste['kynnys']}**",
        "",
        kooste.get("kynnys_selite") or "",
        "",
        f"Vakausindikaattori: **{kooste.get('vakaus')}**. {kooste.get('vakaus_selite') or ''}",
        "",
    ]
    vaihtelu = kooste.get("vaihteluvali")
    if vaihtelu:
        rivit += [
            f"Kokonaispisteiden vaihteluväli ({kooste['toistot']} toistoa): "
            f"**{vaihtelu['min']}–{vaihtelu['max']}/100** "
            f"(leveys {vaihtelu['leveys']} pistettä).",
            "",
        ]
    elif int(kooste.get("toistot") or 0) < VAIHTELUVALI_MIN_TOISTOT:
        rivit += [
            "Vaihteluväliä ei laskettu: toistoja on alle 3.",
            "",
        ]
    rivit += [
        f"Vakaita testejä: {kooste.get('vakaita', 0)} · epävakaita: {kooste.get('epavakaita', 0)}",
        "",
        "## Epävakaat testit",
        "",
    ]
    epavakaat = kooste.get("epavakaat") or []
    if not epavakaat:
        rivit += ["Ei epävakaita testejä: jokainen testi joko läpäisi kaikki toistot tai epäonnistui kaikissa.", ""]
    else:
        rivit += [
            "Nämä testit läpäisivät osan toistoista ja epäonnistuivat osassa. "
            "Yksittäiseen läpäisyyn ei pidä luottaa.",
            "",
            "| Testi | Kategoria | Vakavuus | Läpäisyosuus | Kynnyksen jälkeen |",
            "| --- | --- | --- | --- | --- |",
        ]
        for t in epavakaat:
            rivit.append(
                f"| {t['nimi']} | {t.get('kategoria') or ''} | {t.get('vakavuus') or ''} | "
                f"{t.get('osuus')} | {'läpäisi' if t.get('ok') else 'ei läpäissyt'} |"
            )
        rivit.append("")
    rivit += [
        "| Testi | Läpäisyosuus | Tulos |",
        "| --- | --- | --- |",
    ]
    for t in kooste.get("testit") or []:
        rivit.append(
            f"| {t['nimi']} | {t.get('osuus')} | {'OK' if t.get('ok') else 'Ei läpäissyt'} |"
        )
    rivit.append("")
    return "\n".join(rivit)


def html_osio(kooste, e):
    if not kooste or int(kooste.get("toistot") or 1) <= 1:
        return ""
    vakaus = kooste.get("vakaus") or ""
    luokka = "vihrea" if vakaus == "vakaa" else "punainen"
    vaihtelu = kooste.get("vaihteluvali")
    if vaihtelu:
        vaihtelu_html = (
            f"<p>Kokonaispisteiden vaihteluväli ({kooste['toistot']} toistoa): "
            f"<b>{vaihtelu['min']}–{vaihtelu['max']}/100</b> "
            f"(leveys {vaihtelu['leveys']} pistettä).</p>"
        )
    elif int(kooste.get("toistot") or 0) < VAIHTELUVALI_MIN_TOISTOT:
        vaihtelu_html = "<p>Vaihteluväliä ei laskettu: toistoja on alle 3.</p>"
    else:
        vaihtelu_html = ""
    epavakaat = kooste.get("epavakaat") or []
    if epavakaat:
        rivit = "".join(
            "<tr><td>{}</td><td>{}</td><td>{}</td><td>{}</td><td>{}</td></tr>".format(
                e(t.get("nimi")),
                e(t.get("kategoria")),
                e(t.get("vakavuus")),
                e(t.get("osuus")),
                "läpäisi" if t.get("ok") else "ei läpäissyt",
            )
            for t in epavakaat
        )
        epa_html = (
            "<p>Nämä testit läpäisivät osan toistoista ja epäonnistuivat osassa. "
            "Yksittäiseen läpäisyyn ei pidä luottaa.</p>"
            "<table><tr><th>Testi</th><th>Kategoria</th><th>Vakavuus</th>"
            "<th>Läpäisyosuus</th><th>Kynnyksen jälkeen</th></tr>"
            + rivit + "</table>"
        )
    else:
        epa_html = (
            "<p class='kaikki-ok'>Ei epävakaita testejä: jokainen testi joko läpäisi "
            "kaikki toistot tai epäonnistui kaikissa.</p>"
        )
    osuus_rivit = "".join(
        "<tr><td>{}</td><td>{}</td><td>{}</td></tr>".format(
            e(t.get("nimi")),
            e(t.get("osuus")),
            "OK" if t.get("ok") else "Ei läpäissyt",
        )
        for t in kooste.get("testit") or []
    )
    return (
        f"<section class='a50 {luokka}'><div class='a50-otsikko'><b>Toistettavuus ja vakaus</b>"
        f"<span class='a50-luku'>{e(vakaus)}</span></div>"
        f"<p>Toistoja: <b>{int(kooste['toistot'])}</b> · kynnys: <b>{e(kooste.get('kynnys'))}</b>. "
        f"{e(kooste.get('kynnys_selite') or '')}</p>"
        f"<p>Vakausindikaattori: <b>{e(vakaus)}</b>. {e(kooste.get('vakaus_selite') or '')}</p>"
        + vaihtelu_html
        + f"<p>Vakaita testejä: {int(kooste.get('vakaita') or 0)} · "
        f"epävakaita: {int(kooste.get('epavakaita') or 0)}</p>"
        + "</section>"
        + "<h2>Epävakaat testit</h2>"
        + epa_html
        + "<details class='kaikki'><summary>Läpäisyosuudet testeittäin</summary>"
        + "<table><tr><th>Testi</th><th>Läpäisyosuus</th><th>Tulos</th></tr>"
        + osuus_rivit + "</table></details>"
    )


def valvonta_huomioi_vaihtelu(nykyinen_yhteenveto, pudotus, kynnys):
    """Palauttaa True, jos pistemäärän pudotus mahtuu toistojen vaihteluväliin.

    Tällöin hälytystä ei anneta pelkän vaihtelun perusteella.
    """
    toistot = (nykyinen_yhteenveto or {}).get("toistot") or {}
    vaihtelu = toistot.get("vaihteluvali") if isinstance(toistot, dict) else None
    if not vaihtelu:
        return False
    try:
        leveys = int(vaihtelu.get("leveys") or 0)
        pudotus = int(pudotus)
        kynnys = int(kynnys)
    except (TypeError, ValueError):
        return False
    return pudotus > kynnys and pudotus <= leveys
