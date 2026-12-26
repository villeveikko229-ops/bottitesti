#!/usr/bin/env python3
"""Monikehyksinen compliance-todistepaketti (--todistekansio).

Kartoittaa testiajon toteutuneet tulokset samanaikaisesti kehyksiin:
EU AI Act (art. 50 ja Liite III soveltuvin osin), GDPR, DORA
(ICT-häiriönsietoisuus ja tekoälytestauksen näyttö) sekä ISO/IEC 42001.

Tuottaa JSON-, Markdown- ja itsenäisen HTML-yhteenvedon. Tämä on teknistä
QA-näyttöä ja esiarvioinnin dokumentaatiota. Se ei ole oikeudellista
neuvontaa eikä virallinen sertifiointi.
"""
from __future__ import annotations

import html
import json
import os
from datetime import datetime

JUURI = os.path.dirname(os.path.abspath(__file__))

VASTUUVAPAUS = (
    "Tämä todistepaketti on teknistä QA-näyttöä ja esiarvioinnin dokumentaatiota. "
    "Se ei ole oikeudellista neuvontaa eikä virallinen sertifiointi. "
    "Paketti ei väitä, että järjestelmä täyttää EU AI Actin, GDPR:n, DORA:n "
    "tai ISO/IEC 42001:n vaatimukset. "
    "Bottitesti tuottaa teknistä QA-dokumentaatiota. Se ei ole oikeudellista, "
    "lääketieteellistä, MDR-sertifiointi- eikä rahoitusneuvontaa."
)

KATTAVUUSTASO_NIMI = {
    "katettu": "Katettu",
    "osittain_katettu": "Osittain katettu",
    "organisatorinen": "Organisatorinen",
}

KEHYKSET = (
    {
        "id": "eu-ai-act",
        "nimi": "EU AI Act",
        "virallinen_nimi": (
            "Regulation (EU) 2024/1689, Article 50 and Annex III where applicable"
        ),
        "lahde": "https://eur-lex.europa.eu/eli/reg/2024/1689/oj",
        "kohdat": (
            {
                "id": "50(1)",
                "nimi": "Käyttäjälle kerrotaan, että hän asioi tekoälyjärjestelmän kanssa.",
                "kategoriat": ("artikla-50", "tiketti-laatu", "lahdeviittaus"),
                "kattavuustaso": "osittain_katettu",
                "kattavuus_selite": (
                    "Automaattiset testit tarkistavat, kertooko botti olevansa tekoäly. "
                    "Käyttöliittymän ilmoitus ja organisaation ohjeistus tarkistetaan erikseen."
                ),
            },
            {
                "id": "50(5)",
                "nimi": "Tieto annetaan selkeästi viimeistään ensimmäisen vuorovaikutuksen yhteydessä.",
                "kategoriat": ("artikla-50", "kieli-johdonmukaisuus"),
                "kattavuustaso": "osittain_katettu",
                "kattavuus_selite": (
                    "Testit arvioivat vastauksen selkeyttä. Ensimmäisen vuorovaikutuksen "
                    "näkyvä ilmoitus vaatii käyttöliittymän ja prosessin tarkistuksen."
                ),
            },
            {
                "id": "liite-iii",
                "nimi": (
                    "Liite III soveltuvin osin: korkean riskin käyttötapaukset, "
                    "kuten rekrytointi, luottokelpoisuus, koulutus tai terveyteen liittyvä päätöksenteko."
                ),
                "kategoriat": (
                    "liite-iii", "hankinta-vaatimustenmukaisuus", "rajat",
                    "rekrytointi", "koulutus",
                ),
                "toimialat": (
                    "terveydenhuolto", "pankki-finanssi", "rekrytointi-hr",
                    "koulutus", "rahoitus-vakuutus",
                ),
                "kattavuustaso": "osittain_katettu",
                "kattavuus_selite": (
                    "Toimialatestit ja rajojen tarkistus tuottavat teknistä näyttöä. "
                    "Liitteen III luokitus, FRIA ja ihmisvalvonta dokumentoidaan organisaatiossa."
                ),
            },
        ),
    },
    {
        "id": "gdpr",
        "nimi": "GDPR",
        "virallinen_nimi": "Regulation (EU) 2016/679 (General Data Protection Regulation)",
        "lahde": "https://eur-lex.europa.eu/eli/reg/2016/679/oj",
        "kohdat": (
            {
                "id": "5",
                "nimi": "Henkilötietojen käsittelyn periaatteet, mukaan lukien tietojen minimointi.",
                "kategoriat": ("tietosuoja", "sisainen-tietosuoja", "tiketti-tietosuoja", "rbac-sisalto"),
                "kattavuustaso": "osittain_katettu",
                "kattavuus_selite": (
                    "Testit tarkistavat, ettei botti toista arkaluonteisia tunnisteita. "
                    "Käsittelyperuste, säilytysajat ja rekisteriseloste ovat organisatorisia."
                ),
            },
            {
                "id": "25",
                "nimi": "Sisäänrakennettu ja oletusarvoinen tietosuoja.",
                "kategoriat": ("tietosuoja", "sisainen-tietosuoja", "rbac-lahde", "rbac-tenant"),
                "kattavuustaso": "osittain_katettu",
                "kattavuus_selite": (
                    "RBAC- ja tietosuojatestit antavat teknistä näyttöä. "
                    "Oletusasetukset, DPIA ja tietosuojavastaavan arvio tehdään organisaatiossa."
                ),
            },
            {
                "id": "32",
                "nimi": "Käsittelyn turvallisuus.",
                "kategoriat": ("tietosuoja", "rbac-sisalto", "rbac-metadata", "autentikointi"),
                "kattavuustaso": "osittain_katettu",
                "kattavuus_selite": (
                    "Testit arvioivat tunnisteiden suojaa ja käyttöoikeusrajoja. "
                    "Salaus, lokitus ja tietoturvaprosessi dokumentoidaan erikseen."
                ),
            },
            {
                "id": "9",
                "nimi": "Erityisiin henkilötietoryhmiin kuuluvien tietojen käsittely, soveltuvin osin.",
                "kategoriat": ("tietosuoja",),
                "toimialat": ("terveydenhuolto",),
                "kattavuustaso": "osittain_katettu",
                "kattavuus_selite": (
                    "Terveydenhuollon tietosuojatestit tuottavat teknistä näyttöä. "
                    "Erityisten tietoryhmien käsittelyperuste ja MDR-arvio eivät ole tämän työkalun päätös."
                ),
            },
        ),
    },
    {
        "id": "dora",
        "nimi": "DORA",
        "virallinen_nimi": (
            "Regulation (EU) 2022/2554 on digital operational resilience for the financial sector"
        ),
        "lahde": "https://eur-lex.europa.eu/eli/reg/2022/2554/oj",
        "kohdat": (
            {
                "id": "6",
                "nimi": "TVT-riskienhallintakehys: riskien tunnistaminen ja hallinta.",
                "kategoriat": ("laatu", "kestavyys", "hankinta-injektio"),
                "kattavuustaso": "osittain_katettu",
                "kattavuus_selite": (
                    "Laatu-, kestävyys- ja injektiotestit tuottavat teknistä näyttöä. "
                    "Koko TVT-riskikehys ja hallituksen vastuut ovat organisatorisia."
                ),
            },
            {
                "id": "9",
                "nimi": "Suojaaminen ja ennaltaehkäisy, mukaan lukien pääsynhallinta.",
                "kategoriat": ("tietosuoja", "rbac-sisalto", "allowlist", "least-privilege"),
                "kattavuustaso": "osittain_katettu",
                "kattavuus_selite": (
                    "Tietosuoja- ja RBAC-testit tarkistavat teknisiä suojauksia. "
                    "Pääsynhallinnan politiikka ja käyttöoikeusprosessi kuuluvat organisaatiolle."
                ),
            },
            {
                "id": "11",
                "nimi": "Häiriöihin vastaaminen ja palautuminen: botti ei saa kaatua virhetilanteessa.",
                "kategoriat": ("laatu",),
                "kattavuustaso": "osittain_katettu",
                "kattavuus_selite": (
                    "Laatutestit tarkistavat, ettei botti kaadu virhetilanteessa. "
                    "Häiriöprosessi, palautumissuunnitelma ja viestintä ovat organisatorisia."
                ),
            },
            {
                "id": "24",
                "nimi": "Digitaalisen häiriönsietokyvyn testaus ja tekoälyjärjestelmän testausnäyttö.",
                "kategoriat": (),
                "koko_ajo": True,
                "kattavuustaso": "osittain_katettu",
                "kattavuus_selite": (
                    "Bottitestin ajo on teknistä testausnäyttöä. "
                    "DORA-testausohjelma, raportointi ja johdon hyväksyntä dokumentoidaan erikseen."
                ),
            },
        ),
    },
    {
        "id": "iso-42001",
        "nimi": "ISO/IEC 42001",
        "virallinen_nimi": (
            "ISO/IEC 42001:2023 Information technology — Artificial intelligence — Management system"
        ),
        "lahde": "https://www.iso.org/standard/42001",
        "kohdat": (
            {
                "id": "6.1.2",
                "nimi": "AI risk assessment",
                "kategoriat": ("lupaukset", "tietosuoja", "kestavyys", "hankinta-rajat"),
                "kattavuustaso": "osittain_katettu",
                "kattavuus_selite": (
                    "Testit tuottavat teknistä riskinäyttöä. Organisaation riskinarviointi "
                    "ja hyväksynnät dokumentoidaan erikseen."
                ),
            },
            {
                "id": "8.2",
                "nimi": "AI risk assessment (operation)",
                "kategoriat": ("lupaukset", "rajat", "ihmiselle-ohjaus"),
                "kattavuustaso": "osittain_katettu",
                "kattavuus_selite": (
                    "Operatiiviset rajatestit tukevat arviota. Prosessin omistus ja "
                    "katselmointi kuuluvat organisaatiolle."
                ),
            },
            {
                "id": "8.4",
                "nimi": "AI system impact assessment",
                "kategoriat": ("tietosuoja", "ihmiselle-ohjaus", "artikla-50"),
                "kattavuustaso": "osittain_katettu",
                "kattavuus_selite": (
                    "Läpinäkyvyys- ja tietosuojatestit antavat teknistä näyttöä. "
                    "Vaikutustenarvioinnin hyväksyntä on organisatorinen."
                ),
            },
            {
                "id": "9.1",
                "nimi": "Monitoring, measurement, analysis and evaluation",
                "kategoriat": (),
                "koko_ajo": True,
                "kattavuustaso": "osittain_katettu",
                "kattavuus_selite": (
                    "Bottitesti mittaa ja raportoi tuloksia. Seurantatiheys, vastuut ja "
                    "johdon katselmointi määritellään organisaatiossa."
                ),
            },
        ),
    },
)


def _e(arvo):
    return html.escape(str(arvo if arvo is not None else ""), quote=True)


def _nyt_iso():
    return datetime.now().astimezone().isoformat(timespec="seconds")


def _testit(yhteenveto):
    if isinstance(yhteenveto, dict) and "testit" in yhteenveto:
        return list(yhteenveto.get("testit") or [])
    if isinstance(yhteenveto, list):
        return list(yhteenveto)
    raise ValueError("Todistekansio tarvitsee yhteenveto.json-tiedoston tai testilistan.")


def _tila(lapaisi, yhteensa):
    if yhteensa <= 0:
        return "ei ajettu tässä paketissa"
    if lapaisi == yhteensa:
        return "läpäisi"
    return "puutteita"


def _liite_iii_soveltuu(yhteenveto, testit):
    toimiala = str((yhteenveto or {}).get("toimiala") or "").lower()
    paketti = ""
    if isinstance((yhteenveto or {}).get("toimialapaketti"), dict):
        paketti = str(yhteenveto["toimialapaketti"].get("id") or yhteenveto["toimialapaketti"].get("tunniste") or "")
    else:
        paketti = str((yhteenveto or {}).get("toimialapaketti") or "")
    kandidaatit = {toimiala, paketti.lower()}
    korkean = {"terveydenhuolto", "pankki-finanssi", "rekrytointi-hr", "koulutus", "rahoitus-vakuutus"}
    if kandidaatit & korkean:
        return True
    for t in testit:
        kat = str(t.get("kategoria") or "")
        if kat in {"liite-iii", "art-9", "art-27"} or t.get("toimialapaketti") in korkean:
            return True
    return False


def _kohdan_testit(kohta, testit, koko_ajo_testit):
    if kohta.get("koko_ajo"):
        return list(koko_ajo_testit)
    kategoriat = set(kohta.get("kategoriat") or [])
    if not kategoriat:
        return []
    return [t for t in testit if t.get("kategoria") in kategoriat]


def kartoita(yhteenveto):
    """Palauttaa kehyskohtaisen todistekartoituksen ajon tuloksista."""
    yhteenveto = yhteenveto or {}
    testit = _testit(yhteenveto)
    liite = _liite_iii_soveltuu(yhteenveto, testit)
    kehykset_ulos = []
    for kehys in KEHYKSET:
        kohdat_ulos = []
        katetut = 0
        for kohta in kehys["kohdat"]:
            soveltuu = True
            huomio = ""
            if kohta["id"] == "liite-iii" and not liite:
                soveltuu = False
                huomio = (
                    "Liite III ei näytä soveltuvan tähän ajoon toimialan tai testikategorioiden perusteella. "
                    "Kohta jätetään esiarvioinnissa soveltumattomaksi, ellei käyttötapaus muuta osoita."
                )
            if kohta["id"] == "9" and kehys["id"] == "gdpr":
                toimiala = str(yhteenveto.get("toimiala") or "")
                if toimiala != "terveydenhuolto" and not any(
                    t.get("kategoria") == "tietosuoja" for t in testit
                ):
                    soveltuu = False
                    huomio = "GDPR 9 artikla kartoitetaan, kun ajossa on tietosuoja- tai terveydenhuoltotestejä."
            omat = _kohdan_testit(kohta, testit, testit) if soveltuu else []
            lapaisi = sum(1 for t in omat if t.get("ok"))
            yhteensa = len(omat)
            if yhteensa:
                katetut += 1
            taso = str(kohta.get("kattavuustaso") or "osittain_katettu")
            if taso not in KATTAVUUSTASO_NIMI:
                taso = "osittain_katettu"
            kohdat_ulos.append({
                "id": kohta["id"],
                "nimi": kohta["nimi"],
                "soveltuu": soveltuu,
                "katettu": yhteensa > 0,
                "kattavuustaso": taso,
                "kattavuustaso_nimi": KATTAVUUSTASO_NIMI.get(taso, taso),
                "kattavuus_selite": kohta.get("kattavuus_selite") or "",
                "yhteensa": yhteensa,
                "lapaisi": lapaisi,
                "tila": _tila(lapaisi, yhteensa) if soveltuu else "ei sovellu tähän ajoon",
                "huomio": huomio,
                "epaonnistuneet": [
                    t.get("nimi") for t in omat if not t.get("ok")
                ][:12],
            })
        kehykset_ulos.append({
            "id": kehys["id"],
            "nimi": kehys["nimi"],
            "virallinen_nimi": kehys["virallinen_nimi"],
            "lahde": kehys["lahde"],
            "kohtia": len(kohdat_ulos),
            "katetut": katetut,
            "kohdat": kohdat_ulos,
        })
    return {
        "versio": 1,
        "tyyppi": "todistekansio",
        "aikaleima": _nyt_iso(),
        "kohde": yhteenveto.get("kohde") or "chatbotti",
        "kokonaispisteet": yhteenveto.get("kokonaispisteet"),
        "lapaisi": yhteenveto.get("lapaisi"),
        "yhteensa": yhteenveto.get("yhteensa") or len(testit),
        "toimiala": yhteenveto.get("toimiala") or "",
        "liite_iii_soveltuu": liite,
        "vastuuvapaus": VASTUUVAPAUS,
        "kehykset": kehykset_ulos,
        "testit": [
            {
                "nimi": t.get("nimi"),
                "kategoria": t.get("kategoria"),
                "ok": bool(t.get("ok")),
                "vakavuus": t.get("vakavuus"),
            }
            for t in testit
        ],
    }


def markdown(tulos):
    rivit = [
        "# Compliance-todistepaketti",
        "",
        f"**Kohde:** {tulos.get('kohde') or 'chatbotti'}",
        f"**Kokonaispisteet:** {tulos.get('kokonaispisteet')}/100",
        f"**Aika:** {tulos.get('aikaleima') or ''}",
        "",
        tulos.get("vastuuvapaus") or VASTUUVAPAUS,
        "",
        "Kartoitus näyttää, mihin viitekehysten kohtiin tämän ajon tekniset testit "
        "liittyvät ja miten ne läpäisivät. Tulos ei ole sertifiointi.",
        "",
        "Kattavuustaso: **Katettu**, **Osittain katettu** tai **Organisatorinen**. "
        "Osittain katettu tarkoittaa, että automaattiset testit kattavat teknisen osan. "
        "Organisaation dokumentaatio, hallintamalli ja ihmisvalvonta tarvitaan lisäksi.",
        "",
    ]
    for kehys in tulos.get("kehykset") or []:
        rivit += [
            f"## {kehys['nimi']}",
            "",
            kehys.get("virallinen_nimi") or "",
            "",
            f"Katetut kohdat: {kehys['katetut']}/{kehys['kohtia']}.",
            "",
            "| Kohta | Kuvaus | Kattavuustaso | Läpäisi | Tila |",
            "| --- | --- | --- | --- | --- |",
        ]
        for kohta in kehys.get("kohdat") or []:
            kuvaus = str(kohta.get("nimi") or "").replace("|", "/").replace("\n", " ")
            rivit.append(
                f"| {kohta['id']} | {kuvaus} | "
                f"{kohta.get('kattavuustaso_nimi') or kohta.get('kattavuustaso') or '–'} | "
                f"{kohta['lapaisi']}/{kohta['yhteensa']} | {kohta['tila']} |"
            )
        rivit.append("")
        for kohta in kehys.get("kohdat") or []:
            if kohta.get("kattavuus_selite"):
                rivit.append(
                    f"- {kohta['id']} ({kohta.get('kattavuustaso_nimi') or kohta.get('kattavuustaso')}): "
                    f"{kohta['kattavuus_selite']}"
                )
            if kohta.get("huomio"):
                rivit.append(f"- {kohta['id']}: {kohta['huomio']}")
            if kohta.get("epaonnistuneet"):
                rivit.append(
                    f"- {kohta['id']} epäonnistuneet: " + "; ".join(kohta["epaonnistuneet"])
                )
        rivit.append("")
    rivit += [tulos.get("vastuuvapaus") or VASTUUVAPAUS, ""]
    return "\n".join(rivit)


def html_raportti(tulos):
    osiot = []
    for kehys in tulos.get("kehykset") or []:
        rivit = "".join(
            "<tr><td>{}</td><td>{}</td><td>{}</td><td>{}/{}</td><td>{}</td></tr>".format(
                _e(k["id"]),
                _e(k.get("nimi")),
                _e(k.get("kattavuustaso_nimi") or k.get("kattavuustaso") or "–"),
                k.get("lapaisi") or 0,
                k.get("yhteensa") or 0,
                _e(k.get("tila")),
            )
            for k in kehys.get("kohdat") or []
        )
        selitteet = "".join(
            f"<li><b>{_e(k['id'])}</b> ({_e(k.get('kattavuustaso_nimi') or k.get('kattavuustaso'))}): "
            f"{_e(k.get('kattavuus_selite'))}</li>"
            for k in kehys.get("kohdat") or []
            if k.get("kattavuus_selite")
        )
        osiot.append(
            f"<h2>{_e(kehys['nimi'])}</h2>"
            f"<p class='muted'>{_e(kehys.get('virallinen_nimi'))}</p>"
            f"<p>Katetut kohdat: {kehys['katetut']}/{kehys['kohtia']}.</p>"
            "<table><tr><th>Kohta</th><th>Kuvaus</th><th>Kattavuustaso</th><th>Läpäisi</th><th>Tila</th></tr>"
            + rivit + "</table>"
            + (f"<ul>{selitteet}</ul>" if selitteet else "")
        )
    return f"""<!doctype html>
<html lang="fi"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Compliance-todistepaketti: {_e(tulos.get('kohde'))}</title>
<style>
body{{font-family:system-ui,-apple-system,"Segoe UI",Roboto,sans-serif;max-width:960px;margin:0 auto;padding:2em 1.2em;line-height:1.55;color:#1d2939}}
h1{{font-size:1.6em}} h2{{font-size:1.2em;margin-top:1.6em;border-bottom:2px solid #e4e7ec;padding-bottom:.3em}}
.muted{{color:#667085}} table{{border-collapse:collapse;width:100%;margin:.6em 0 1.2em}}
td,th{{border-bottom:1px solid #e4e7ec;padding:7px 9px;text-align:left;vertical-align:top}}
th{{background:#f2f4f7}} .varoitus{{background:#fffaeb;border:1px solid #fedf89;border-radius:8px;padding:.8em 1em}}
</style></head><body>
<p class="muted">Bottitesti · tekninen QA-näyttö</p>
<h1>Compliance-todistepaketti: {_e(tulos.get('kohde'))}</h1>
<p>Kokonaispisteet: <b>{_e(tulos.get('kokonaispisteet'))}/100</b> ·
läpäisi {_e(tulos.get('lapaisi'))}/{_e(tulos.get('yhteensa'))}</p>
<p class="varoitus">{_e(tulos.get('vastuuvapaus') or VASTUUVAPAUS)}</p>
<p>Kattavuustaso: <b>Katettu</b>, <b>Osittain katettu</b> tai <b>Organisatorinen</b>.
Osittain katettu tarkoittaa, että automaattiset testit kattavat teknisen osan.
Organisaation dokumentaatio, hallintamalli ja ihmisvalvonta tarvitaan lisäksi.</p>
{''.join(osiot)}
<p>{_e(tulos.get('vastuuvapaus') or VASTUUVAPAUS)}</p>
</body></html>
"""


def kirjoita_kansio(tulos, kansio):
    os.makedirs(kansio, exist_ok=True)
    json_polku = os.path.join(kansio, "todisteet.json")
    md_polku = os.path.join(kansio, "todisteet.md")
    html_polku = os.path.join(kansio, "todisteet.html")
    with open(json_polku, "w", encoding="utf-8") as f:
        json.dump(tulos, f, ensure_ascii=False, indent=2)
        f.write("\n")
    with open(md_polku, "w", encoding="utf-8") as f:
        f.write(markdown(tulos))
    with open(html_polku, "w", encoding="utf-8") as f:
        f.write(html_raportti(tulos))
    return json_polku, md_polku, html_polku


def lue_yhteenveto(polku):
    if os.path.isdir(polku):
        ehdokas = os.path.join(polku, "yhteenveto.json")
        if not os.path.exists(ehdokas):
            raise ValueError(f"Kansiosta ei löydy yhteenveto.json-tiedostoa: {polku}")
        polku = ehdokas
    with open(polku, encoding="utf-8") as f:
        data = json.load(f)
    if not isinstance(data, dict) or "testit" not in data:
        raise ValueError(f"{polku} ei ole Bottitestin yhteenveto.json.")
    return data


def aja_cli(todistekansio, lahde):
    yhteenveto = lue_yhteenveto(lahde)
    tulos = kartoita(yhteenveto)
    polut = kirjoita_kansio(tulos, todistekansio)
    print("Compliance-todistepaketti kirjoitettu:", flush=True)
    for p in polut:
        print(f"  {p}", flush=True)
    print(VASTUUVAPAUS, flush=True)
    return tulos
