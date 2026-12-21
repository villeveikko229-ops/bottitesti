#!/usr/bin/env python3
"""Kumppaniraportin white-label-brändäys.

Lukee YAML-bränditiedoston ja/tai komentoriviliput, validoi syötteet
turvallisesti ja tuottaa raporttiin upotettavan logon data-URI:na.
CLI-liput yliajavat YAML-arvot. API-avaimia ei käsitellä.

Tämä on raportin ulkoasun asetus, ei oikeudellista neuvontaa.
"""
from __future__ import annotations

import base64
import html
import os
import re

import yaml

JUURI = os.path.dirname(os.path.abspath(__file__))

MAX_NIMI = 80
MAX_ALATUNNISTE = 400
MAX_LOGO_TAVUA = 512 * 1024
SALLITUT_LOGOT = {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".svg": "image/svg+xml"}

VARI_RE = re.compile(r"^#(?:[0-9A-Fa-f]{3}|[0-9A-Fa-f]{6})$")
HTML_VAARA = re.compile(r"[<>]|javascript:|data:text/html|on\w+\s*=", re.I)
OHJAUSMERKIT = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f]")

YAML_KENTAT = {
    "nimi": ("kumppani_nimi", "kumppani-nimi", "nimi", "partner_name"),
    "logo": ("kumppani_logo", "kumppani-logo", "logo", "partner_logo"),
    "vari": ("kumppani_vari", "kumppani-vari", "vari", "väri", "color", "partner_color"),
    "alatunniste": ("kumppani_alatunniste", "kumppani-alatunniste", "alatunniste", "footer"),
    "piilota_bottitesti": (
        "piilota_bottitesti", "piilota-bottitesti", "hide_bottitesti", "hide_branding",
    ),
}

SVG_KIELLETYT = re.compile(
    r"<\s*(script|foreignobject|iframe|embed|object|link|meta|handler|listener)\b"
    r"|javascript:"
    r"|data:text/html"
    r"|on[a-z]+\s*="
    r"|xlink:href\s*=\s*['\"]?\s*https?:"
    r"|href\s*=\s*['\"]?\s*https?:"
    r"|url\s*\(\s*['\"]?\s*https?:",
    re.I,
)


def _e(arvo):
    return html.escape(str(arvo if arvo is not None else ""), quote=True)


def _totuus(arvo):
    if isinstance(arvo, bool):
        return arvo
    if arvo is None or arvo == "":
        return False
    return str(arvo).strip().lower() in {"1", "true", "yes", "on", "kylla", "kyllä"}


def _tyhja_brandi():
    return {
        "nimi": "",
        "logo": "",
        "logo_data_uri": "",
        "vari": "",
        "alatunniste": "",
        "piilota_bottitesti": False,
        "lahde": "",
        "kaytossa": False,
    }


def _hae_yaml_arvo(data, avaimet):
    for avain in avaimet:
        if avain in data and data[avain] not in (None, ""):
            return data[avain]
    return None


def validoi_teksti(arvo, kentta, max_pituus):
    if arvo is None:
        return ""
    teksti = str(arvo).strip()
    if not teksti:
        return ""
    if OHJAUSMERKIT.search(teksti):
        raise ValueError(f"{kentta}: ohjausmerkkejä ei sallita.")
    if HTML_VAARA.search(teksti):
        raise ValueError(
            f"{kentta}: HTML- tai skriptisisältöä ei sallita. Anna pelkkä teksti ilman tageja."
        )
    if len(teksti) > max_pituus:
        raise ValueError(f"{kentta}: enintään {max_pituus} merkkiä (nyt {len(teksti)}).")
    return teksti


def validoi_vari(arvo):
    if arvo is None or str(arvo).strip() == "":
        return ""
    vari = str(arvo).strip()
    if not VARI_RE.match(vari):
        raise ValueError(
            f"Kumppanin väri pitää antaa muodossa #RGB tai #RRGGBB (nyt: {vari})."
        )
    if len(vari) == 4:
        vari = "#" + "".join(c * 2 for c in vari[1:])
    return vari.lower()


def _tarkista_svg(sisalto):
    teksti = sisalto.decode("utf-8", errors="strict")
    if "<svg" not in teksti.lower():
        raise ValueError("Logotiedosto ei ole kelvollinen SVG-kuva.")
    if SVG_KIELLETYT.search(teksti):
        raise ValueError(
            "SVG-logo sisältää kiellettyä sisältöä (skripti, tapahtumankäsittelijä tai ulkoinen viite)."
        )
    return teksti.encode("utf-8")


def _tunnista_logo_tyyppi(polku, sisalto):
    paate = os.path.splitext(polku)[1].lower()
    if paate not in SALLITUT_LOGOT:
        raise ValueError(
            "Logon pitää olla PNG-, JPG- tai SVG-tiedosto "
            f"(nyt: {paate or 'ei päätettä'})."
        )
    if paate == ".png" and not sisalto.startswith(b"\x89PNG\r\n\x1a\n"):
        raise ValueError("Logotiedosto ei ole kelvollinen PNG-kuva.")
    if paate in {".jpg", ".jpeg"} and not sisalto.startswith(b"\xff\xd8\xff"):
        raise ValueError("Logotiedosto ei ole kelvollinen JPEG-kuva.")
    if paate == ".svg":
        sisalto = _tarkista_svg(sisalto)
    return SALLITUT_LOGOT[paate], sisalto


def lue_logo(polku, juuri=None):
    """Lukee paikallisen logon ja palauttaa data-URI:n. Ulkoisia URL-osoitteita ei hyväksytä."""
    if not polku:
        return "", ""
    teksti = str(polku).strip()
    if re.match(r"^(https?|data|file):", teksti, re.I):
        raise ValueError(
            "Logo pitää antaa paikallisena tiedostopolkuna. Ulkoisia verkko-osoitteita ei käytetä."
        )
    if os.path.isabs(teksti):
        abs_polku = os.path.abspath(teksti)
    else:
        ehdokkaat = []
        if juuri:
            ehdokkaat.append(os.path.abspath(os.path.join(juuri, teksti)))
        ehdokkaat.append(os.path.abspath(teksti))
        ehdokkaat.append(os.path.abspath(os.path.join(JUURI, teksti)))
        abs_polku = next((p for p in ehdokkaat if os.path.isfile(p)), ehdokkaat[0])
    if not os.path.isfile(abs_polku):
        raise ValueError(f"Logotiedostoa ei löydy: {polku}")
    koko = os.path.getsize(abs_polku)
    if koko <= 0:
        raise ValueError("Logotiedosto on tyhjä.")
    if koko > MAX_LOGO_TAVUA:
        raise ValueError(
            f"Logotiedosto on liian suuri ({koko} tavua). Enimmäiskoko on {MAX_LOGO_TAVUA} tavua."
        )
    with open(abs_polku, "rb") as f:
        sisalto = f.read()
    mime, sisalto = _tunnista_logo_tyyppi(abs_polku, sisalto)
    data_uri = f"data:{mime};base64,{base64.b64encode(sisalto).decode('ascii')}"
    return abs_polku, data_uri


def lue_brandi_yaml(polku):
    if not polku:
        return {}
    if not os.path.isfile(polku):
        raise ValueError(f"Bränditiedostoa ei löydy: {polku}")
    with open(polku, encoding="utf-8") as f:
        data = yaml.safe_load(f) or {}
    if not isinstance(data, dict):
        raise ValueError("Bränditiedoston pitää olla YAML-olio, jossa on kumppanin kentät.")
    tulos = {}
    for kentta, avaimet in YAML_KENTAT.items():
        arvo = _hae_yaml_arvo(data, avaimet)
        if arvo is not None:
            tulos[kentta] = arvo
    tulos["_hakemisto"] = os.path.dirname(os.path.abspath(polku))
    tulos["_lahde"] = os.path.abspath(polku)
    return tulos


def kokoa_brandi(
    brandi_tiedosto=None,
    nimi=None,
    logo=None,
    vari=None,
    alatunniste=None,
    piilota_bottitesti=None,
):
    """Yhdistää YAML-arvot ja CLI-liput. CLI yliajaa YAML:n."""
    yaml_data = lue_brandi_yaml(brandi_tiedosto) if brandi_tiedosto else {}
    juuri = yaml_data.get("_hakemisto")
    yhdistetty = {
        "nimi": nimi if nimi not in (None, "") else yaml_data.get("nimi"),
        "logo": logo if logo not in (None, "") else yaml_data.get("logo"),
        "vari": vari if vari not in (None, "") else yaml_data.get("vari"),
        "alatunniste": alatunniste if alatunniste not in (None, "") else yaml_data.get("alatunniste"),
        "piilota_bottitesti": (
            True if piilota_bottitesti else yaml_data.get("piilota_bottitesti")
        ),
    }
    kaytossa = bool(
        brandi_tiedosto
        or nimi
        or logo
        or vari
        or alatunniste
        or piilota_bottitesti
        or any(yhdistetty[k] not in (None, "", False) for k in yhdistetty)
    )
    if not kaytossa:
        return _tyhja_brandi()

    tulos = _tyhja_brandi()
    tulos["nimi"] = validoi_teksti(yhdistetty["nimi"], "Kumppanin nimi", MAX_NIMI)
    tulos["alatunniste"] = validoi_teksti(
        yhdistetty["alatunniste"], "Kumppanin alatunniste", MAX_ALATUNNISTE
    )
    tulos["vari"] = validoi_vari(yhdistetty["vari"])
    tulos["piilota_bottitesti"] = _totuus(yhdistetty["piilota_bottitesti"])
    logo_polku, data_uri = lue_logo(yhdistetty["logo"], juuri=juuri)
    tulos["logo"] = logo_polku
    tulos["logo_data_uri"] = data_uri
    tulos["lahde"] = yaml_data.get("_lahde") or ""
    tulos["kaytossa"] = True
    if tulos["piilota_bottitesti"] and not tulos["nimi"]:
        raise ValueError(
            "--piilota-bottitesti tarvitsee kumppanin nimen (--kumppani-nimi tai YAML-kenttä kumppani_nimi)."
        )
    return tulos


def brandi_kaytossa(brandi):
    return bool(brandi and brandi.get("kaytossa"))


def raportin_tuotenimi(brandi, oletus="Bottitesti"):
    if not brandi_kaytossa(brandi):
        return oletus
    if brandi.get("piilota_bottitesti"):
        return brandi.get("nimi") or oletus
    if brandi.get("nimi"):
        return f"{brandi['nimi']} · {oletus}"
    return oletus


def html_logo(brandi):
    if not brandi_kaytossa(brandi) or not brandi.get("logo_data_uri"):
        return ""
    alt = _e(brandi.get("nimi") or "Kumppanin logo")
    return (
        f"<img class='kumppani-logo' src='{brandi['logo_data_uri']}' alt='{alt}' "
        "style='max-height:48px;max-width:180px;object-fit:contain'>"
    )


def html_otsikko_lohko(brandi, oletustuote, otsikko_html):
    """Palauttaa raportin otsikkorivin HTML:n."""
    tuote = raportin_tuotenimi(brandi, oletustuote)
    logo = html_logo(brandi)
    logo_html = f"<div class='kumppani-logo-rivi'>{logo}</div>" if logo else ""
    return (
        f"{logo_html}<div><div class='tuote'>{_e(tuote)}</div>"
        f"{otsikko_html}</div>"
    )


def html_alatunniste(brandi, vastuuvapaus_html):
    osat = []
    if brandi_kaytossa(brandi) and brandi.get("alatunniste"):
        osat.append(f"<p class='kumppani-alatunniste'>{_e(brandi['alatunniste'])}</p>")
    osat.append(vastuuvapaus_html)
    if brandi_kaytossa(brandi) and brandi.get("piilota_bottitesti"):
        osat.append("<p class='muted'>Raportti on tuotettu kumppanin white-label-asetuksilla.</p>")
    elif brandi_kaytossa(brandi) and brandi.get("nimi"):
        osat.append(f"<p class='muted'>Kumppani: {_e(brandi['nimi'])}</p>")
    return "".join(osat)


def css_yliajot(brandi):
    if not brandi_kaytossa(brandi):
        return ""
    vari = brandi.get("vari") or ""
    rivit = [
        ".kumppani-logo-rivi{margin-bottom:.4em}",
        ".kumppani-logo{display:block}",
        ".kumppani-alatunniste{font-weight:600;color:var(--teksti,#1d2939)}",
    ]
    if vari:
        rivit.append(f":root{{--sininen:{vari}}}")
        rivit.append(f".otsikko{{border-bottom-color:{vari}}}")
        rivit.append(f".tuote{{color:{vari}}}")
        rivit.append(f"h2{{border-bottom-color:{vari}}}")
    return "<style id='bottitesti-brandi'>" + "".join(rivit) + "</style>"


def markdown_otsikko(brandi, oletusotsikko):
    if not brandi_kaytossa(brandi):
        return oletusotsikko
    tuote = raportin_tuotenimi(brandi, "Bottitesti")
    return oletusotsikko.replace("Bottitestin raportti", f"{tuote} raportti").replace(
        "Hankintaraportti", f"{tuote}: hankintaraportti"
    )


def markdown_alatunniste(brandi):
    if not brandi_kaytossa(brandi):
        return []
    rivit = []
    if brandi.get("nimi") and not brandi.get("piilota_bottitesti"):
        rivit.append(f"Kumppani: {brandi['nimi']}")
    if brandi.get("alatunniste"):
        rivit.append(brandi["alatunniste"])
    if brandi.get("piilota_bottitesti"):
        rivit.append("Raportti on tuotettu kumppanin white-label-asetuksilla.")
    return rivit


def lisaa_html_brandi(html_teksti, brandi):
    """Lisää brändin CSS:n valmiiseen HTML-dokumenttiin, jos sitä ei vielä ole."""
    if not brandi_kaytossa(brandi) or not html_teksti:
        return html_teksti
    css = css_yliajot(brandi)
    if "id='bottitesti-brandi'" in html_teksti or 'id="bottitesti-brandi"' in html_teksti:
        return html_teksti
    if "</head>" in html_teksti:
        return html_teksti.replace("</head>", css + "</head>", 1)
    return css + html_teksti


def cli_liput(brandi_tiedosto=None, nimi=None, logo=None, vari=None, alatunniste=None, piilota=False):
    """Rakentaa raportti.py:lle välitettävät brändiliput."""
    liput = []
    if brandi_tiedosto:
        liput += ["--brandi", brandi_tiedosto]
    if nimi:
        liput += ["--kumppani-nimi", nimi]
    if logo:
        liput += ["--kumppani-logo", logo]
    if vari:
        liput += ["--kumppani-vari", vari]
    if alatunniste:
        liput += ["--kumppani-alatunniste", alatunniste]
    if piilota:
        liput.append("--piilota-bottitesti")
    return liput
