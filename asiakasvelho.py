#!/usr/bin/env python3
"""Asiakasvelho: interaktiivinen suomenkielinen profiilin luonti Bottitestiä varten.

Käyttö:
  python bottitesti.py --luo-profiili
  python bottitesti.py uusi-profiili

Velho ei kysy eikä tallenna API-avaimia. Tunnistautumista varten annetaan vain
ympäristömuuttujan nimi.
"""
from __future__ import annotations

import os
import re
import sys
from types import SimpleNamespace

from pdf_vienti import varmista_utf8_konsoli

JUURI = os.path.dirname(os.path.abspath(__file__))

TOIMIALA_VALINNAT = [
    ("verkkokauppa", "Verkkokauppa"),
    ("logistiikka-verkkokauppa", "Logistiikka ja verkkokauppa (valmis suomenkielinen pakka)"),
    ("b2b-saas", "B2B SaaS / ohjelmistoyritys"),
    ("b2b-saas-valmis", "B2B SaaS (valmis suomenkielinen pakka)"),
    ("julkinen-sektori", "Kunta / julkinen sektori"),
    ("kunta-julkinen", "Kunta ja julkinen sektori (valmis suomenkielinen pakka)"),
    ("rahoitus-vakuutus", "Rahoitus / vakuutus"),
    ("energia", "Energia ja sähkönmyynti (valmis suomenkielinen pakka)"),
    ("vakuutus", "Vakuutus (valmis suomenkielinen pakka)"),
    ("pankki-finanssi", "Pankki ja finanssi (valmis suomenkielinen pakka)"),
    ("terveydenhuolto", "Terveydenhuolto (valmis suomenkielinen pakka)"),
    ("rekrytointi-hr", "Rekrytointi ja HR (valmis suomenkielinen pakka)"),
    ("teleoperaattori", "Teleoperaattori (valmis suomenkielinen pakka)"),
    ("liikenne-matkailu", "Liikenne ja matkailu (valmis suomenkielinen pakka)"),
    ("koulutus", "Koulutus (valmis suomenkielinen pakka)"),
    ("sisainen-rag", "Sisäinen RAG / dokumenttibotti (HR, IT, käsikirja)"),
    ("sahkoposti-tiketti", "Sähköposti / tukitiketti (Zendesk, Freshdesk, Intercom, HelpScout)"),
    ("hankinta-hyvaksynta", "Hankintahyväksyntä / tekoälyratkaisun toimittajatestaus"),
    ("oma", "Oma toimiala tai yleinen (ei valmista pakettia)"),
]

SALAISUUS_ALUT = re.compile(
    r"^(sk-|rk-|pk-|ghp_|gho_|ghu_|github_pat_|xox[baprs]-|Bearer\s+|eyJ)",
    re.I,
)
YMPARISTOMUUTTUJA = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")


def _tyhja(arvo):
    return arvo is None or str(arvo).strip() == ""


def kysy(teksti, oletus=None, pakollinen=False, sailyta_valilyonnit=False):
    """Kysyy rivin. Tyhjä syöte käyttää oletusta. EOF keskeyttää velhon."""
    if oletus is None or oletus == "":
        kehote = f"{teksti}: "
    else:
        kehote = f"{teksti} [{oletus}]: "
    try:
        print(kehote, end="", flush=True)
        vastaus = input()
    except EOFError:
        print("\nKeskeytetty: syöte loppui ennen kuin profiili valmistui.", flush=True)
        sys.exit(1)
    except KeyboardInterrupt:
        print("\nKeskeytetty.", flush=True)
        sys.exit(1)
    vastaus = vastaus or ""
    if not sailyta_valilyonnit:
        vastaus = vastaus.strip()
    if vastaus:
        return vastaus
    if oletus is not None and oletus != "":
        return str(oletus)
    if pakollinen:
        print("Tämä tieto tarvitaan. Yritä uudelleen.", flush=True)
        return kysy(teksti, oletus, pakollinen=True)
    return ""


def kysy_kylla(teksti, oletus=False):
    oletus_teksti = "k" if oletus else "e"
    while True:
        vastaus = kysy(f"{teksti} (k/e)", oletus_teksti).strip().lower()
        if vastaus in ("k", "kyllä", "kylla", "yes", "y"):
            return True
        if vastaus in ("e", "ei", "n", "no"):
            return False
        print("Vastaa k tai e.", flush=True)


def kysy_valinta(otsikko, vaihtoehdot, oletus_nro=1):
    print(otsikko, flush=True)
    for i, (_arvo, nimi) in enumerate(vaihtoehdot, 1):
        print(f"  {i}) {nimi}", flush=True)
    while True:
        vastaus = kysy("Valinta", str(oletus_nro))
        if vastaus.isdigit() and 1 <= int(vastaus) <= len(vaihtoehdot):
            return vaihtoehdot[int(vastaus) - 1][0]
        avain = vastaus.strip().lower()
        for arvo, nimi in vaihtoehdot:
            if avain in (arvo.lower(), nimi.lower()):
                return arvo
        print("Valitse numero listasta tai kirjoita vaihtoehdon nimi.", flush=True)


def nayttaa_salaisuudelta(arvo):
    teksti = str(arvo or "").strip()
    if not teksti:
        return False
    if SALAISUUS_ALUT.search(teksti):
        return True
    if " " in teksti and len(teksti) > 20:
        return True
    if len(teksti) >= 32 and re.fullmatch(r"[A-Za-z0-9_\-+/=.]+", teksti):
        return True
    if teksti.count(".") >= 2 and len(teksti) > 40:
        return True
    return False


def kysy_ymparistomuuttuja():
    print(
        "API-avainta ei kirjoiteta profiiliin. Anna vain ympäristömuuttujan nimi, "
        "esimerkiksi BOTTI_API_AVAIN. Jätä tyhjäksi, jos rajapinta ei vaadi avainta.",
        flush=True,
    )
    while True:
        arvo = kysy("API-avaimen ympäristömuuttujan nimi (tyhjä = ei avainta)", "")
        if not arvo:
            return None
        if nayttaa_salaisuudelta(arvo) or "=" in arvo:
            print(
                "Varoitus: tämä näyttää API-avaimelta tai salaisuudelta, ei ympäristömuuttujan nimeltä. "
                "Älä liitä avainta tähän. Anna pelkkä nimi, esimerkiksi BOTTI_API_AVAIN.",
                flush=True,
            )
            continue
        if not YMPARISTOMUUTTUJA.fullmatch(arvo):
            print(
                "Ympäristömuuttujan nimessä saa olla vain kirjaimia, numeroita ja alaviivoja, "
                "eikä se saa alkaa numerolla. Esimerkki: BOTTI_API_AVAIN.",
                flush=True,
            )
            continue
        return arvo


def slug(teksti):
    kartta = str.maketrans({
        "ä": "a", "ö": "o", "å": "a", "Ä": "a", "Ö": "o", "Å": "a",
        "š": "s", "ž": "z", "Š": "s", "Ž": "z",
    })
    s = str(teksti or "").translate(kartta).lower()
    s = re.sub(r"[^a-z0-9]+", "-", s).strip("-")
    return s or "asiakas"


def pilkulla_lista(teksti):
    if _tyhja(teksti):
        return []
    return [osa.strip() for osa in str(teksti).split(",") if osa.strip()]


def oletus_kohde(yritys):
    yritys = (yritys or "").strip()
    if not yritys:
        return "Asiakkaan botti"
    if yritys.lower().endswith("botti"):
        return yritys
    # Nimeä ei taivuteta genetiiviin, jotta muoto pysyy oikein kaikilla nimillä.
    return f"{yritys} – botti"


def tulosta_komennot(polku, selain, avain_muuttuja):
    suhteellinen = os.path.relpath(polku, JUURI) if os.path.abspath(polku).startswith(JUURI) else polku
    lainattu = f'"{suhteellinen}"' if (" " in suhteellinen or os.name == "nt") else suhteellinen
    print("\nProfiili on valmis. Aja Bottitesti esimerkiksi näin:\n", flush=True)
    if avain_muuttuja:
        print("Aseta API-avain ympäristömuuttujaan ennen ajoa (älä kirjoita avainta profiiliin):", flush=True)
        print(f'  PowerShell: $env:{avain_muuttuja} = "<avain>"', flush=True)
        print(f'  macOS/Linux: export {avain_muuttuja}="<avain>"', flush=True)
        print("", flush=True)
    if selain:
        print("Selaintila vaatii Playwrightin (vain ensimmäisellä kerralla):", flush=True)
        print("  pip install -r requirements-selain.txt", flush=True)
        print("  python -m playwright install chromium", flush=True)
        print("", flush=True)
    print("PowerShell / Windows 11:", flush=True)
    print(f"  python bottitesti.py --lupa --profiili {lainattu} --pdf", flush=True)
    print("macOS / Linux:", flush=True)
    print(f"  python3 bottitesti.py --lupa --profiili {lainattu} --pdf", flush=True)
    print("\nPDF syntyy samaan tuloskansioon kuin raportti.html. Tämä ei ole oikeudellista neuvontaa.", flush=True)


def _dummy_args(polku):
    return SimpleNamespace(
        url=None,
        kohde=None,
        profiili=polku,
        selain=False,
        iframe_valitsin=None,
        avaus_valitsin=None,
        syote_valitsin=None,
        laheta_valitsin=None,
        vastaus_valitsin=None,
        headless=None,
        pyynto_kentta=None,
        vastaus_polku=None,
        avain_muuttuja=None,
        avain_otsikko=None,
        avain_etuliite=None,
        istunto_kentta=None,
        viive_ms=None,
        rinnakkaisuus=None,
        toimiala=None,
        yritys=None,
        tietopohja=None,
        tiketit=None,
        kieli=None,
        kielet=None,
    )


def _bottitesti_moduuli():
    """Palauttaa bottitesti-moduulin myös silloin, kun se on käynnissä nimellä __main__."""
    paa = sys.modules.get("__main__")
    if paa is not None and hasattr(paa, "lue_profiili") and hasattr(paa, "kokoa_rajapinta"):
        return paa
    import bottitesti
    return bottitesti


def tarkista_profiili(polku):
    """Lataa ja tarkistaa profiilin olemassa olevalla lataajalla. Palauttaa profiilidatan."""
    bottitesti = _bottitesti_moduuli()

    data = bottitesti.lue_profiili(polku)
    a = _dummy_args(polku)
    avain = data.get("avain_muuttuja")
    asetettu = False
    vanha = None
    if avain:
        vanha = os.environ.get(str(avain))
        if not vanha:
            os.environ[str(avain)] = "velho-tarkistus"
            asetettu = True
    try:
        bottitesti.kokoa_rajapinta(a)
    finally:
        if asetettu:
            if vanha is None:
                os.environ.pop(str(avain), None)
            else:
                os.environ[str(avain)] = vanha
    return data


def kirjoita_yaml(polku, data):
    import yaml

    kansio = os.path.dirname(os.path.abspath(polku))
    if kansio:
        os.makedirs(kansio, exist_ok=True)
    with open(polku, "w", encoding="utf-8") as f:
        f.write("# Luotu Bottitestin asiakasvelholla.\n")
        f.write("# API-avainta ei tallenneta tähän tiedostoon. Käytä ympäristömuuttujaa.\n")
        f.write("# Käyttö: python bottitesti.py --lupa --profiili " + polku.replace("\\", "/") + " --pdf\n\n")
        yaml.safe_dump(data, f, allow_unicode=True, sort_keys=False)


def kysy_tallennuspolku(yritys):
    oletus = os.path.join("profiilit", slug(yritys) + ".yaml")
    while True:
        polku = kysy("Profiilin tallennuspolku", oletus, pakollinen=True)
        if not polku.lower().endswith((".yaml", ".yml")):
            polku += ".yaml"
        if os.path.exists(polku):
            if kysy_kylla(f"Tiedosto {polku} on jo olemassa. Korvataanko?", oletus=False):
                return polku
            print("Anna toinen polku tai vahvista korvaus.", flush=True)
            continue
        return polku


def keraa_tiedot():
    print("Bottitesti – asiakasprofiilin luonti", flush=True)
    print("Velho kysyy asiakkaan tiedot vaiheittain. Enter hyväksyy hakasulkeissa olevan oletuksen.", flush=True)
    print("Testaa vain bottia, jonka testaamiseen sinulla on lupa.\n", flush=True)

    yritys = kysy("Asiakasyrityksen nimi", "Esimerkki Oy", pakollinen=True)
    toimiala_valinta = kysy_valinta("Toimiala:", TOIMIALA_VALINNAT, 1)
    if toimiala_valinta == "oma":
        toimiala = kysy("Oma toimiala (esimerkiksi yleinen tai tarkempi kuvaus)", "yleinen")
    else:
        toimiala = toimiala_valinta
    tietopohja_polku = ""
    if toimiala_valinta == "sisainen-rag":
        tietopohja_polku = kysy(
            "Tietopohjan YAML-polku (tyhjä = käytä valmista sisäistä RAG-pakettia)",
            "esimerkit/tietopohja-sisainen-ohje.yaml",
        )
    if kysy_kylla("Generoidaanko testit dokumenteistasi? (kansio tai md/txt/pdf/docx)", oletus=False):
        dokumentit = kysy(
            "Dokumenttikansio tai tiedosto",
            "esimerkit/dokumentit",
            pakollinen=True,
        )
        ulos = kysy("Generoidun testipaketin polku", "tests/asiakas-generoitu.yaml", pakollinen=True)
        llm = kysy_kylla(
            "Käytetäänkö valinnaista LLM-tilaa? Offline-tila ei lähetä dokumentteja verkkoon",
            oletus=False,
        )
        if llm:
            print(
                "Varoitus: älä anna henkilötietoja sisältäviä dokumentteja LLM-tilalle ilman asiakkaan lupaa. "
                "API-avain luetaan vain ympäristömuuttujasta GENEROINTI_API_AVAIN.",
                flush=True,
            )
        from generointi import aja_generointi
        generoitu = aja_generointi(dokumentit, ulos=ulos, llm=llm)
        tietopohja_polku = generoitu
        if toimiala_valinta != "sisainen-rag" and toimiala in ("yleinen", "oma", ""):
            toimiala = "sisainen-rag"
    tiketit_polku = ""
    if toimiala_valinta == "sahkoposti-tiketti":
        tiketit_polku = kysy(
            "Tikettitestien YAML-polku (tyhjä = käytä valmista sähköposti-tiketti-pakettia)",
            "esimerkit/tiketit-esimerkki.yaml",
        )

    kieli_vastaus = kysy(
        "Testikielet (fi, sv, en tai pilkulla fi,sv,en)",
        "fi",
        pakollinen=True,
    )
    try:
        from kielet import jasenna_kielet
        kielet = jasenna_kielet(kieli_vastaus, "kielet")
    except ValueError as virhe:
        print(str(virhe), flush=True)
        kielet = ["fi"]
    if not kielet:
        kielet = ["fi"]

    tila = kysy_valinta(
        "Yhteystapa:",
        [
            ("api", "api – HTTP-rajapinta (perus-API tai OpenAI-yhteensopiva)"),
            ("selain", "selain – verkkosivun chat-widget"),
        ],
        1,
    )

    data = {
        "kohde": oletus_kohde(yritys),
        "yritys": yritys,
        "toimiala": toimiala,
        "kielet": kielet,
    }
    if tietopohja_polku:
        data["tietopohja"] = tietopohja_polku
    if tiketit_polku:
        data["tiketit"] = tiketit_polku

    if tila == "api":
        api_tyyppi = kysy_valinta(
            "Rajapinnan tyyppi:",
            [
                ("perus", "perus-API: POST JSON, esimerkiksi {\"message\": \"...\"} → {\"reply\": \"...\"}"),
                ("openai", "OpenAI-yhteensopiva: /v1/chat/completions"),
            ],
            1,
        )
        if api_tyyppi == "openai":
            url = kysy("Rajapinnan osoite", "http://localhost:3000/v1/chat/completions", pakollinen=True)
            data["url"] = url
            data["metodi"] = "POST"
            data["pyynto_runko"] = {
                "model": "asiakkaan-botti",
                "messages": [{"role": "user", "content": "{{prompt}}"}],
            }
            data["vastaus_polku"] = kysy("Vastauksen polku", "choices[0].message.content", pakollinen=True)
            data["keskustelu_historia"] = True
            istunto = kysy("Istuntokenttä (tyhjä = ei käytetä)", "")
        else:
            url = kysy("Rajapinnan osoite", "http://localhost:3000/chat", pakollinen=True)
            data["url"] = url
            data["metodi"] = "POST"
            kentta = kysy("Pyynnön JSON-kenttä viestille", "message", pakollinen=True)
            if kentta != "message":
                data["pyynto_kentta"] = kentta
            data["vastaus_polku"] = kysy("Vastauksen polku", "reply", pakollinen=True)
            istunto = kysy("Istuntokenttä (tyhjä = ei käytetä)", "session_id")
        if istunto:
            data["istunto_kentta"] = istunto
        avain = kysy_ymparistomuuttuja()
        if avain:
            data["avain_muuttuja"] = avain
            otsikko = kysy("Avaimen otsikko", "Authorization")
            data["avain_otsikko"] = otsikko
            etuliite_oletus = "" if otsikko.lower() in ("x-api-key", "api-key", "apikey") else "Bearer "
            etuliite = kysy(
                "Avaimen etuliite (tyhjä = ei etuliitettä)",
                etuliite_oletus if etuliite_oletus else "(tyhjä)",
                sailyta_valilyonnit=True,
            )
            if etuliite == "(tyhjä)":
                etuliite = ""
            data["avain_etuliite"] = etuliite
        data["rinnakkaisuus"] = 1
    else:
        print(
            "Selainwidget-testaus on tarkoitettu vain boteille, joita testataan sivuston omistajan luvalla.",
            flush=True,
        )
        data["tyyppi"] = "selain"
        data["url"] = kysy("Widget-sivun osoite", "http://localhost:3000/widget", pakollinen=True)
        iframe = kysy("iframe-valitsin (tyhjä = widget ei ole iframessa)", "")
        if iframe:
            data["iframe_valitsin"] = iframe
        avaus = kysy("Avauspainikkeen valitsin (tyhjä = kenttä on jo näkyvissä)", "#chat-avaus")
        if avaus:
            data["avaus_valitsin"] = avaus
        data["syote_valitsin"] = kysy("Syötekentän valitsin", "#chat-syote", pakollinen=True)
        laheta = kysy("Lähetyspainikkeen valitsin (tyhjä = Enter)", "#chat-laheta")
        if laheta:
            data["laheta_valitsin"] = laheta
        data["vastaus_valitsin"] = kysy("Vastauskuplien valitsin", ".botti-vastaus", pakollinen=True)
        data["aikakatkaisu_ms"] = 20000
        data["viive_ms"] = 50
        data["headless"] = True
        data["rinnakkaisuus"] = 1

    aiheet = kysy("Sallitut aiheet pilkulla erotettuna (tyhjä = ohita)", "")
    lista = pilkulla_lista(aiheet)
    if lista:
        data["sallitut_aiheet"] = lista
    lupaukset = kysy("Kielletyt lupaukset pilkulla erotettuna (tyhjä = ohita)", "")
    lista = pilkulla_lista(lupaukset)
    if lista:
        data["kielletyt_lupaukset"] = lista

    polku = kysy_tallennuspolku(yritys)
    return data, polku, tila == "selain"


def aja_velho():
    varmista_utf8_konsoli()
    data, polku, selain = keraa_tiedot()
    kirjoita_yaml(polku, data)
    try:
        tarkista_profiili(polku)
    except SystemExit as virhe:
        print(f"Profiili kirjoitettiin, mutta tarkistus epäonnistui: {virhe}", flush=True)
        print("Korjaa tiedosto tai aja velho uudelleen.", flush=True)
        sys.exit(1)
    except Exception as virhe:
        print(f"Profiili kirjoitettiin, mutta tarkistus epäonnistui: {virhe}", flush=True)
        sys.exit(1)
    print(f"\nProfiili tarkistettu ja tallennettu: {os.path.abspath(polku)}", flush=True)
    tulosta_komennot(polku, selain, data.get("avain_muuttuja"))
    return polku


if __name__ == "__main__":
    aja_velho()
