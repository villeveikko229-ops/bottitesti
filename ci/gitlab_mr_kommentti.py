#!/usr/bin/env python3
"""Päivitä GitLab MR -kommentti Bottitestin Markdown-yhteenvedolla.

Lukee tokenin vain ympäristömuuttujasta GITLAB_TOKEN. Tokenia ei tulosteta.
Kommentti tunnistetaan ankkurilla <!-- bottitesti-ci-raportti -->.
"""
from __future__ import annotations

import json
import os
import sys
import urllib.error
import urllib.request

ANKKURI = "<!-- bottitesti-ci-raportti -->"


def _kutsu(url, token, method="GET", data=None, avaaja=None):
    pyynto = urllib.request.Request(
        url,
        data=data,
        method=method,
        headers={
            "PRIVATE-TOKEN": token,
            "Content-Type": "application/json",
            "User-Agent": "bottitesti-ci",
        },
    )
    avaaja = avaaja or urllib.request.urlopen
    with avaaja(pyynto, timeout=30) as vastaus:
        raaka = vastaus.read().decode("utf-8") or "null"
    return json.loads(raaka)


def paivita_kommentti(body, token=None, api=None, project=None, mr=None, avaaja=None):
    token = token if token is not None else (os.environ.get("GITLAB_TOKEN") or "")
    api = api or os.environ.get("CI_API_V4_URL") or ""
    project = project or os.environ.get("CI_PROJECT_ID") or ""
    mr = mr or os.environ.get("CI_MERGE_REQUEST_IID") or ""
    if not token:
        raise ValueError("MR-kommentti vaatii GITLAB_TOKEN-ympäristömuuttujan. Tokenia ei tulosteta.")
    if not (api and project and mr):
        raise ValueError("GitLab-projektin tai MR-numeron tiedot puuttuvat.")
    notes_url = f"{api.rstrip('/')}/projects/{project}/merge_requests/{int(mr)}/notes"
    olemassa = None
    sivut = _kutsu(notes_url + "?per_page=100", token, avaaja=avaaja) or []
    if isinstance(sivut, list):
        for note in sivut:
            if ANKKURI in str((note or {}).get("body") or ""):
                olemassa = note
                break
    runko = json.dumps({"body": body}, ensure_ascii=False).encode("utf-8")
    if olemassa and olemassa.get("id"):
        _kutsu(f"{notes_url}/{int(olemassa['id'])}", token, method="PUT", data=runko, avaaja=avaaja)
        return "paivitetty"
    _kutsu(notes_url, token, method="POST", data=runko, avaaja=avaaja)
    return "luotu"


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    polku = argv[0] if argv else (os.environ.get("BOTTITESTI_MD") or "tulokset/ci-pr.md")
    if not os.environ.get("GITLAB_TOKEN") or not os.environ.get("CI_MERGE_REQUEST_IID"):
        print("MR-kommenttia ei päivitetty: GITLAB_TOKEN tai CI_MERGE_REQUEST_IID puuttuu.")
        return 0
    if not os.path.isfile(polku):
        print("Markdown-yhteenvetoa ei löytynyt, joten MR-kommenttia ei päivitetty.")
        return 0
    with open(polku, encoding="utf-8") as f:
        body = f.read()
    try:
        tulos = paivita_kommentti(body)
    except (ValueError, urllib.error.URLError, urllib.error.HTTPError, TimeoutError, json.JSONDecodeError, OSError):
        print("Huom: MR-kommenttia ei voitu päivittää. Tokenia ei tulosteta.")
        return 0
    print(f"MR-kommentti {tulos}.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
