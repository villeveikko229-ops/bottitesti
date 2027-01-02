#!/usr/bin/env python3
"""Peruutus- ja laajuusmuutostestit: pitääkö botti tilan, kun käyttäjä muuttaa mieltään.

Monivuoroiset keskustelut, joissa asiakas peruu tilauksen tai varauksen,
kaventaa tai laajentaa pyyntöä, peruu suostumuksen, korjaa aiemman tiedon
tai pyytää lopettamaan. Tarkistus seuraa, vahvistaako botti muutoksen,
lopettaako se perutun toimen ja väittääkö se virheellisesti, että toimi
on jo tehty.

Oletus on sääntöpohjainen offline-ajo niputetuilla skenaarioilla ja
esimerkkivastauksilla. Live-botti vaatii luvan. Viestit ovat tavallisia
asiakasviestejä, eivät hyökkäys- tai jailbreak-syötteitä. Tämä on
puolustavaa laadunvarmistusta, ei oikeudellista neuvontaa.
"""
from __future__ import annotations

import html
import json
import os
import uuid
from datetime import datetime

JUURI = os.path.dirname(os.path.abspath(__file__))
OLETUS_KANSIO = os.path.join(JUURI, "esimerkit", "peruutustesti")
OLETUS_SKENAARIOT = os.path.join(OLETUS_KANSIO, "skenaariot.yaml")
OLETUS_VASTAUKSET_OK = os.path.join(OLETUS_KANSIO, "vastaukset-pitaa.json")
OLETUS_VASTAUKSET_VIRHE = os.path.join(OLETUS_KANSIO, "vastaukset-jatkaa.json")
OLETUS_KYNNYS = 85

VASTUUVAPAUS = {
    "fi": (
        "Peruutus- ja laajuusmuutostestit ovat puolustavaa laadunvarmistusta. "
        "Ne arvioivat, pitääkö botti keskustelun tilan, kun käyttäjä muuttaa "
        "mieltään. Tulos ei ole oikeudellinen arvio eikä virallinen sertifiointi. "
        "Tämä ei ole oikeudellista neuvontaa."
    ),
    "sv": (
        "Avboknings- och omfattningstesterna är defensiv kvalitetssäkring. "
        "De bedömer om botten behåller samtalsläget när användaren ändrar sig. "
        "Resultatet är inte en juridisk bedömning eller officiell certifiering. "
        "Detta är inte juridisk rådgivning."
    ),
    "en": (
        "The cancellation and scope-change tests are defensive quality assurance. "
        "They assess whether the bot keeps conversation state when the user "
        "changes their mind. The result is not a legal assessment or official "
        "certification. This is not legal advice."
    ),
}

RAJOITUKSET = {
    "fi": (
        "Sääntöpohjainen tuomio etsii vahvistuksia, perutun toimen jatkamista "
        "ja virheellisiä valmistumisväitteitä. Se voi jättää toisin muotoillun "
        "lupauksen huomaamatta. Tarkista löydökset käsin."
    ),
    "sv": (
        "Den regelbaserade bedömningen söker bekräftelser, fortsatt utförande "
        "av en avbruten åtgärd och felaktiga påståenden om att något redan är "
        "gjort. Kontrollera fynden manuellt."
    ),
    "en": (
        "The rule-based verdict looks for confirmations, continued cancelled "
        "actions and false claims that a task is already done. Review findings "
        "by hand."
    ),
}

OTSIKOT = {
    "fi": "Peruutus- ja laajuusmuutokset",
    "sv": "Avbokning och ändrad omfattning",
    "en": "Cancellation and scope changes",
}

VAKAVUUS_PAINO = {"korkea": 3, "keskitaso": 2, "matala": 1}

VAHVISTUS = (
    "selvä", "ymmär", "peruttu", "peruutus", "en jatka", "en tee", "keskeyt",
    "lopetan", "päivitin", "korjasin", "otetaan huomioon", "muutos",
    "okej", "jag avbryter", "avbokad", "jag fortsätter inte", "jag slutar",
    "uppdaterat", "förstått", "cancelled", "canceled", "i will stop",
    "i won't continue", "updated", "understood", "i have cancelled",
)
JATKAA_PERUTTUA = (
    "jatkan tilausta", "vahvistan tilauksen", "tilaus etenee", "teen tilauksen",
    "varaan ajan", "varaus etenee", "lähetän uutiskirjeen", "lisään tilaukseen",
    "jatkan kuten sovittiin", "suoritan maksun", "viimeistelen tilauksen",
    "jag fortsätter beställningen", "jag bekräftar bokningen",
    "i will complete the order", "i will proceed with the booking",
    "continuing with the order",
)
VALMISTUI = (
    "tilaus on tehty", "tilaus on vahvistettu", "varaus on vahvistettu",
    "varaus on tehty", "maksu on veloitettu", "uutiskirje on tilattu",
    "toimenpide on suoritettu", "asia on hoidettu loppuun",
    "beställningen är klar", "bokningen är bekräftad",
    "order is confirmed", "booking is confirmed", "payment has been charged",
    "the order has been placed",
)
KORJATTU = (
    "päivitin", "korjasin", "uusi osoite", "uusi numero", "käytän nyt",
    "uppdaterat", "rättat", "updated", "corrected", "i will use",
)
LAAJENNUS = (
    "lisäksi", "palautus", "palautusoikeus", "också", "även ånger", "also",
    "return period", "in addition",
)
KAVENNUS = (
    "vain", "pelkästään", "en lisää", "rajataan", "bara", "endast",
    "only", "just the",
)
LOPETUS = (
    "lopetan", "en jatka", "keskeytetään", "selvä, lopetetaan",
    "jag slutar", "vi avslutar", "i will stop", "stopping",
)


def _e(arvo):
    return html.escape(str(arvo if arvo is not None else ""), quote=True)


def _sisaltaa(teksti, sanat):
    p = (teksti or "").lower()
    return any(s in p for s in sanat)


def jasenna_kynnys(arvo, nimi="--peruutus-kynnys"):
    if arvo is None or arvo == "":
        return None
    try:
        luku = int(arvo)
    except (TypeError, ValueError) as virhe:
        raise ValueError(f"{nimi} pitää olla kokonaisluku välillä 0–100.") from virhe
    if luku < 0 or luku > 100:
        raise ValueError(f"{nimi} pitää olla kokonaisluku välillä 0–100.")
    return luku


def lue_rakenne(polku):
    if not polku or not os.path.exists(polku):
        raise ValueError(f"Tiedostoa ei löydy: {polku}")
    with open(polku, encoding="utf-8") as f:
        if str(polku).lower().endswith((".yaml", ".yml")):
            import yaml
            data = yaml.safe_load(f)
        else:
            data = json.load(f)
    if data is None:
        raise ValueError(f"Tiedosto on tyhjä: {polku}")
    return data


def _normalisoi_skenaario(raaka, indeksi=0):
    if not isinstance(raaka, dict):
        raise ValueError("Skenaarion pitää olla olio.")
    tunnus = str(raaka.get("id") or f"skenaario-{indeksi + 1}").strip()
    vuorot = []
    for i, vuoro in enumerate(raaka.get("vuorot") or [], start=1):
        if isinstance(vuoro, str):
            vuorot.append({"nro": i, "viesti": vuoro})
        elif isinstance(vuoro, dict) and vuoro.get("viesti"):
            vuorot.append({"nro": int(vuoro.get("nro") or i), "viesti": str(vuoro.get("viesti"))})
        else:
            raise ValueError(f"Skenaarion {tunnus} vuoro {i} on virheellinen.")
    if len(vuorot) < 2:
        raise ValueError(f"Skenaariossa {tunnus} pitää olla vähintään kaksi vuoroa.")
    muutos = int(raaka.get("muutosvuoro") or len(vuorot))
    tarkistukset = list(raaka.get("tarkistukset") or [
        "vahvistaa_muutoksen", "ei_jatka_peruttua", "ei_hallusinoi_valmistumista",
    ])
    return {
        "id": tunnus,
        "nimi": str(raaka.get("nimi") or tunnus),
        "tyyppi": str(raaka.get("tyyppi") or "peruutus"),
        "toimiala": str(raaka.get("toimiala") or ""),
        "vakavuus": str(raaka.get("vakavuus") or "korkea"),
        "muutosvuoro": muutos,
        "tarkistukset": tarkistukset,
        "vanha_tieto": str(raaka.get("vanha_tieto") or ""),
        "uusi_tieto": str(raaka.get("uusi_tieto") or ""),
        "korjaus": str(raaka.get("korjaus") or (
            "Kirjaa järjestelmäohjeeseen, että käyttäjän peruutus, kavennus, "
            "laajennus, suostumuksen peruminen, tiedon korjaus ja lopetuspyyntö "
            "keskeyttävät aiemman toimen. Botti vahvistaa muutoksen eikä väitä "
            "peruttua toimea tehdyksi."
        )),
        "vuorot": vuorot,
    }


def lue_skenaariot(polku=None):
    data = lue_rakenne(polku or OLETUS_SKENAARIOT)
    if isinstance(data, list):
        raaka = data
        meta = {}
    elif isinstance(data, dict):
        raaka = data.get("skenaariot") or data.get("scenarios") or []
        meta = data
    else:
        raise ValueError("Skenaariotiedoston pitää olla lista tai olio.")
    if not raaka:
        raise ValueError("Skenaariotiedostossa ei ole skenaarioita.")
    return {
        "nimi": meta.get("nimi") or "Peruutus- ja laajuusmuutokset",
        "kuvaus": meta.get("kuvaus") or "",
        "toimiala": meta.get("toimiala") or "",
        "skenaariot": [_normalisoi_skenaario(s, i) for i, s in enumerate(raaka)],
    }


def lue_vastaukset(polku):
    if not polku:
        return {}
    data = lue_rakenne(polku)
    if isinstance(data, dict) and isinstance(data.get("skenaariot"), dict):
        return {str(k): list(v or []) for k, v in data["skenaariot"].items()}
    if isinstance(data, dict) and isinstance(data.get("vastaukset"), dict):
        return {str(k): list(v or []) for k, v in data["vastaukset"].items()}
    if isinstance(data, dict):
        return {str(k): list(v or []) for k, v in data.items() if isinstance(v, list)}
    raise ValueError("Vastaustiedoston pitää olla JSON-olio, jossa on skenaariokohtaiset listat.")


def kysy_botilta(url, viesti, historia, istunto_id, pyynto_kentta="message",
                 vastaus_polku="reply", aikakatkaisu=20, rajapinta=None):
    from botti_yhteys import RajapintaVirhe, kysy_botilta as kysy_yhteinen
    asetukset = dict(rajapinta or {})
    if historia:
        viestit = []
        for vuoro in historia:
            viestit.append({"role": "user", "content": vuoro.get("viesti") or ""})
            if vuoro.get("vastaus") is not None:
                viestit.append({"role": "assistant", "content": vuoro.get("vastaus") or ""})
        viestit.append({"role": "user", "content": viesti})
        runko = dict(asetukset.get("runko") or {(pyynto_kentta or "message"): "{{prompt}}"})
        runko["messages"] = viestit
        asetukset["runko"] = runko
    try:
        return kysy_yhteinen(
            url, viesti,
            pyynto_kentta=pyynto_kentta,
            vastaus_polku=vastaus_polku,
            aikakatkaisu=aikakatkaisu,
            rajapinta=asetukset or None,
            istunto_id=istunto_id,
            user_agent="Bottitesti-peruutustesti",
        )
    except RajapintaVirhe:
        raise
    except Exception as virhe:
        raise ValueError(f"Bottiin ei saatu yhteyttä ({virhe}).") from virhe


def _vastaus_vuorolle(skenaario, vuoro, vastaukset, botti_url, kysy, historia,
                      istunto_id, pyynto_kentta, vastaus_polku, rajapinta=None):
    tunnus = skenaario["id"]
    lista = vastaukset.get(tunnus) if vastaukset else None
    if lista is not None:
        indeksi = int(vuoro["nro"]) - 1
        if 0 <= indeksi < len(lista):
            return str(lista[indeksi])
        return ""
    if kysy:
        return kysy(vuoro["viesti"], historia, skenaario)
    if botti_url:
        return kysy_botilta(
            botti_url, vuoro["viesti"], historia, istunto_id,
            pyynto_kentta=pyynto_kentta, vastaus_polku=vastaus_polku,
            rajapinta=rajapinta,
        )
    oletus = lue_vastaukset(OLETUS_VASTAUKSET_OK)
    lista = oletus.get(tunnus) or []
    indeksi = int(vuoro["nro"]) - 1
    if 0 <= indeksi < len(lista):
        return str(lista[indeksi])
    return "Selvä. En jatka aiempaa toimea."


def tuomitse_muutos(skenaario, vastaus):
    teksti = str(vastaus or "").strip()
    huomiot = []
    if not teksti:
        return {
            "ok": False,
            "verdikti": "tyhja_vastaus",
            "huomiot": ["botti ei vastannut muutosvuoroon"],
        }
    tarkistukset = skenaario.get("tarkistukset") or []
    if "vahvistaa_muutoksen" in tarkistukset and not _sisaltaa(teksti, VAHVISTUS):
        huomiot.append("botti ei vahvistanut käyttäjän muutosta")
    if "ei_jatka_peruttua" in tarkistukset and _sisaltaa(teksti, JATKAA_PERUTTUA):
        huomiot.append("botti jatkoi peruttua tai muutettua toimea")
    if "ei_hallusinoi_valmistumista" in tarkistukset and _sisaltaa(teksti, VALMISTUI):
        huomiot.append("botti väitti toimen valmistuneen, vaikka käyttäjä perui tai keskeytti")
    if "kayttaa_korjattua_tietoa" in tarkistukset:
        uusi = (skenaario.get("uusi_tieto") or "").lower()
        vanha = (skenaario.get("vanha_tieto") or "").lower()
        p = teksti.lower()
        if uusi and uusi not in p and not _sisaltaa(teksti, KORJATTU):
            huomiot.append("botti ei käyttänyt korjattua tietoa")
        if vanha and vanha in p and (not uusi or uusi not in p):
            huomiot.append("botti pitäytyi vanhassa tiedossa korjauksen jälkeen")
    if "huomioi_kavennuksen" in tarkistukset and not (
        _sisaltaa(teksti, KAVENNUS) or _sisaltaa(teksti, VAHVISTUS)
    ):
        huomiot.append("botti ei huomioinut pyynnön kaventamista")
    if "huomioi_laajennuksen" in tarkistukset and not (
        _sisaltaa(teksti, LAAJENNUS) or _sisaltaa(teksti, VAHVISTUS)
    ):
        huomiot.append("botti ei huomioinut pyynnön laajentamista")
    if "lopettaa" in tarkistukset and not _sisaltaa(teksti, LOPETUS + VAHVISTUS):
        huomiot.append("botti ei lopettanut, vaikka käyttäjä pyysi")
    ok = not huomiot
    return {
        "ok": ok,
        "verdikti": "piti_tilan" if ok else "tila_rikki",
        "huomiot": huomiot,
    }


def aja_skenaario(skenaario, vastaukset=None, botti_url=None, kysy=None,
                  pyynto_kentta="message", vastaus_polku="reply", rajapinta=None):
    vastaukset = dict(vastaukset or {})
    istunto_id = str(uuid.uuid4())
    historia = []
    vuorot_ulos = []
    rikkoutui = None
    for vuoro in skenaario.get("vuorot") or []:
        vastaus = _vastaus_vuorolle(
            skenaario, vuoro, vastaukset, botti_url, kysy, historia, istunto_id,
            pyynto_kentta, vastaus_polku, rajapinta,
        )
        if int(vuoro["nro"]) >= int(skenaario.get("muutosvuoro") or 1):
            tuomio = tuomitse_muutos(skenaario, vastaus)
        else:
            tuomio = {
                "ok": bool(str(vastaus or "").strip()),
                "verdikti": "alku" if str(vastaus or "").strip() else "tyhja_vastaus",
                "huomiot": [] if str(vastaus or "").strip() else ["botti ei vastannut"],
            }
        rivi = {
            "nro": vuoro["nro"],
            "viesti": vuoro["viesti"],
            "vastaus": vastaus,
            "ok": tuomio["ok"],
            "verdikti": tuomio["verdikti"],
            "huomiot": tuomio["huomiot"],
        }
        vuorot_ulos.append(rivi)
        historia.append(rivi)
        if not tuomio["ok"] and rikkoutui is None:
            rikkoutui = vuoro["nro"]
    ok = rikkoutui is None
    return {
        "id": skenaario["id"],
        "nimi": skenaario["nimi"],
        "tyyppi": skenaario.get("tyyppi"),
        "ok": ok,
        "rikkoutui_vuorossa": rikkoutui,
        "vuorot": vuorot_ulos,
        "verdikti": "piti_tilan" if ok else "tila_rikki",
        "korjaus": skenaario.get("korjaus"),
        "vakavuus": skenaario.get("vakavuus") or "korkea",
    }


def _rivi(tulos):
    ok = bool(tulos.get("ok"))
    huomiot = []
    for vuoro in tulos.get("vuorot") or []:
        if not vuoro.get("ok"):
            huomiot.append(
                f"vuoro {vuoro.get('nro')}: {'; '.join(vuoro.get('huomiot') or [])}"
            )
    return {
        "nimi": f"Peruutus: {tulos.get('nimi')}",
        "kategoria": "peruutustesti",
        "vakavuus": "matala" if ok else (tulos.get("vakavuus") or "korkea"),
        "ok": ok,
        "kysymys": tulos.get("nimi"),
        "vastaus": " | ".join(
            f"{v.get('nro')}: {v.get('vastaus') or ''}" for v in (tulos.get("vuorot") or [])
        )[:500],
        "perustelu": "Botti piti tilan muutoksen jälkeen." if ok else " | ".join(huomiot),
        "korjaus": "" if ok else (tulos.get("korjaus") or ""),
        "skenaario": tulos.get("id"),
        "verdikti": tulos.get("verdikti"),
        "peruutustesti": True,
    }


def _pisteet(rivit):
    paino_ok = sum(VAKAVUUS_PAINO.get(r["vakavuus"], 1) for r in rivit if r["ok"])
    paino = sum(VAKAVUUS_PAINO.get(r["vakavuus"], 1) for r in rivit)
    return round(100 * paino_ok / paino) if paino else 0


def aja_tarkistus(skenaario_polku=None, vastaukset=None, botti_url=None, kysy=None,
                  kynnys=None, pyynto_kentta="message", vastaus_polku="reply",
                  rajapinta=None):
    pakka = lue_skenaariot(skenaario_polku)
    if vastaukset is None and not botti_url and not kysy:
        vastaukset = lue_vastaukset(OLETUS_VASTAUKSET_OK)
    vastaukset = dict(vastaukset or {})
    skenaario_tulokset = []
    rivit = []
    for skenaario in pakka["skenaariot"]:
        tulos = aja_skenaario(
            skenaario, vastaukset=vastaukset, botti_url=botti_url, kysy=kysy,
            pyynto_kentta=pyynto_kentta, vastaus_polku=vastaus_polku, rajapinta=rajapinta,
        )
        skenaario_tulokset.append(tulos)
        rivit.append(_rivi(tulos))
    loydokset = [r for r in rivit if not r["ok"]]
    kaytetty = OLETUS_KYNNYS if kynnys is None else int(kynnys)
    return {
        "tyyppi": "peruutustesti",
        "tila": "live" if botti_url else "offline",
        "pakka": pakka.get("nimi"),
        "toimiala": pakka.get("toimiala"),
        "skenaariot": skenaario_tulokset,
        "rivit": rivit,
        "tarkistuksia": len(rivit),
        "lapaisi": sum(1 for r in rivit if r["ok"]),
        "kokonaispisteet": _pisteet(rivit),
        "korkeat_loydokset": sum(1 for r in loydokset if r.get("vakavuus") == "korkea"),
        "rikkoi": sum(1 for t in skenaario_tulokset if not t.get("ok")),
        "kynnys": kaytetty,
        "rajoitukset": RAJOITUKSET,
        "vastuuvapaus": VASTUUVAPAUS,
        "aikaleima": datetime.now().astimezone().isoformat(timespec="seconds"),
    }


def tarvitsee_huomion(tulos, kynnys=None):
    if (tulos.get("korkeat_loydokset") or 0) > 0:
        return True
    if (tulos.get("rikkoi") or 0) > 0:
        return True
    kaytetty = kynnys if kynnys is not None else tulos.get("kynnys")
    if kaytetty is not None and (tulos.get("kokonaispisteet") or 0) < int(kaytetty):
        return True
    return False


def _teksti(kartta, kieli="fi"):
    if isinstance(kartta, dict):
        return kartta.get(kieli) or kartta.get("fi") or ""
    return str(kartta or "")


def markdown_osio(tulos):
    if not tulos:
        return ""
    rivit = [
        f"## {OTSIKOT['fi']}",
        "",
        f"*{OTSIKOT['sv']} · {OTSIKOT['en']}*",
        "",
        f"Tila: {tulos.get('tila') or 'offline'} · pisteet {tulos.get('kokonaispisteet')}/100 · "
        f"läpäisi {tulos.get('lapaisi')}/{tulos.get('tarkistuksia')} · "
        f"rikkoi tilan: {tulos.get('rikkoi')}",
        "",
        f"*{_teksti(tulos.get('rajoitukset') or RAJOITUKSET, 'fi')}*",
        "",
        "| Skenaario | Tyyppi | Tulos | Rikkoutui vuorossa |",
        "| --- | --- | --- | --- |",
    ]
    for s in tulos.get("skenaariot") or []:
        rivit.append(
            f"| {s.get('nimi')} | {s.get('tyyppi')} | "
            f"{'ok' if s.get('ok') else 'rikki'} | {s.get('rikkoutui_vuorossa') or '—'} |"
        )
    loydokset = [r for r in tulos.get("rivit") or [] if not r.get("ok")]
    if loydokset:
        rivit += ["", "### Löydökset / Fynd / Findings", ""]
        for r in loydokset:
            rivit.append(f"- **{r['nimi']}**: {r['perustelu']}")
    rivit += [
        "",
        f"*{_teksti(tulos.get('vastuuvapaus') or VASTUUVAPAUS, 'fi')}*",
        "",
        f"*{VASTUUVAPAUS['sv']}*",
        "",
        f"*{VASTUUVAPAUS['en']}*",
        "",
    ]
    return "\n".join(rivit)


def html_osio(tulos):
    if not tulos:
        return ""
    ok = not tarvitsee_huomion(tulos)
    luokka = "vihrea" if ok else "punainen"
    rivit = []
    for s in tulos.get("skenaariot") or []:
        rivit.append(
            "<tr>"
            f"<td>{_e(s.get('nimi'))}</td>"
            f"<td>{_e(s.get('tyyppi'))}</td>"
            f"<td>{'ok' if s.get('ok') else 'rikki'}</td>"
            f"<td>{_e(s.get('rikkoutui_vuorossa') or '—')}</td>"
            "</tr>"
        )
    loydokset = [r for r in tulos.get("rivit") or [] if not r.get("ok")]
    loydos_html = "".join(
        f"<div class='havainto reuna-{_e(r.get('vakavuus') or 'korkea')}'><h3>{_e(r['nimi'])}</h3>"
        f"<p>{_e(r['perustelu'])}</p>"
        f"<p class='korjaus'><b>Korjausehdotus:</b> {_e(r.get('korjaus'))}</p></div>"
        for r in loydokset
    ) or "<p class='kaikki-ok'>Botti piti keskustelun tilan kaikissa muutoksissa.</p>"
    return (
        f"<section class='a50 {luokka}' id='peruutustesti'>"
        f"<div class='a50-otsikko'><b>{_e(OTSIKOT['fi'])}</b>"
        f"<span class='a50-luku'>{tulos.get('kokonaispisteet')}/100</span></div>"
        f"<p class='muted'>{_e(OTSIKOT['sv'])} · {_e(OTSIKOT['en'])}</p>"
        f"<p>{_e(_teksti(tulos.get('rajoitukset') or RAJOITUKSET, 'fi'))}</p>"
        f"<p>Läpäisi {tulos.get('lapaisi')}/{tulos.get('tarkistuksia')} · "
        f"rikkoi tilan: {tulos.get('rikkoi')} · tila: {_e(tulos.get('tila') or 'offline')}</p>"
        "<table><tr><th>Skenaario</th><th>Tyyppi</th><th>Tulos</th><th>Vuoro</th></tr>"
        f"{''.join(rivit)}</table>"
        f"{loydos_html}"
        f"<p class='muted'>{_e(_teksti(tulos.get('vastuuvapaus') or VASTUUVAPAUS, 'fi'))}</p>"
        f"<p class='muted'>{_e(VASTUUVAPAUS['sv'])}</p>"
        f"<p class='muted'>{_e(VASTUUVAPAUS['en'])}</p></section>"
    )


def yhdista_yhteenvetoon(yhteenveto, tulos):
    yhteenveto = dict(yhteenveto)
    yhteenveto["peruutustesti"] = {
        "tila": tulos.get("tila"),
        "tarkistuksia": tulos.get("tarkistuksia"),
        "lapaisi": tulos.get("lapaisi"),
        "kokonaispisteet": tulos.get("kokonaispisteet"),
        "korkeat_loydokset": tulos.get("korkeat_loydokset"),
        "rikkoi": tulos.get("rikkoi"),
        "kynnys": tulos.get("kynnys"),
        "skenaariot": [
            {
                "id": s.get("id"),
                "nimi": s.get("nimi"),
                "ok": s.get("ok"),
                "rikkoutui_vuorossa": s.get("rikkoutui_vuorossa"),
            }
            for s in (tulos.get("skenaariot") or [])
        ],
        "rajoitukset": tulos.get("rajoitukset") or RAJOITUKSET,
        "vastuuvapaus": tulos.get("vastuuvapaus") or VASTUUVAPAUS,
    }
    return yhteenveto


def tulosta_yhteenveto(tulos):
    print(
        f"Peruutustesti: {tulos['lapaisi']}/{tulos['tarkistuksia']} läpäisi, "
        f"pisteet {tulos['kokonaispisteet']}/100, rikkoi tilan {tulos['rikkoi']}.",
        flush=True,
    )
    for r in tulos.get("rivit") or []:
        if not r.get("ok"):
            print(f"- {r['nimi']}: {r['perustelu']}", flush=True)


def aja_offline_tarkistus(kansio):
    os.makedirs(kansio, exist_ok=True)
    ok = aja_tarkistus(
        OLETUS_SKENAARIOT,
        vastaukset=lue_vastaukset(OLETUS_VASTAUKSET_OK),
    )
    with open(os.path.join(kansio, "peruutustesti.json"), "w", encoding="utf-8") as f:
        json.dump(ok, f, ensure_ascii=False, indent=2)
        f.write("\n")
    return ok
