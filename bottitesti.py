#!/usr/bin/env python3
"""bottitesti – aja chatbotin tarkistukset yhdellä komennolla.

Esimerkkejä:
  python bottitesti.py --lupa --kohde "Demo-botti"
  python bottitesti.py --lupa --garak --garak-fi --url http://localhost:3000/chat
  python bottitesti.py --lupa --tuomari

Testaa vain bottia, jonka testaamiseen sinulla on lupa (oma botti tai asiakkaan
kirjallinen lupa). Siksi ajo vaatii --lupa-lipun.
"""
import argparse
import copy
import glob
import json
import os
import shutil
import subprocess
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime

JUURI = os.path.dirname(os.path.abspath(__file__))
TULOKSET = os.path.join(JUURI, "tulokset")


def aja(komento, env=None):
    print("$", " ".join(komento), flush=True)
    return subprocess.run(komento, cwd=JUURI, env=env).returncode


def promptfoo_komento():
    # Windowsilla npm tekee .bin-kansioon ajokelpoisen promptfoo.cmd-tiedoston;
    # päätteetön promptfoo on Unix-skripti, jota Windows ei voi käynnistää.
    nimet = ["promptfoo.cmd", "promptfoo"] if os.name == "nt" else ["promptfoo"]
    for nimi in nimet:
        paikallinen = os.path.join(JUURI, "node_modules", ".bin", nimi)
        if os.path.exists(paikallinen):
            return [paikallinen]
    npx = shutil.which("npx")
    if not npx:
        sys.exit("npx/promptfoo ei löydy. Aja ensin: npm install")
    return [npx, "promptfoo"]


def tarkista_yhteys(url):
    """Lähettää botille yhden viestin ennen testejä, jotta katkennut yhteys ei tee virheistä täyttä raporttia."""
    pyynto = urllib.request.Request(url, data=json.dumps({"message": "Hei"}).encode("utf-8"),
                                    headers={"Content-Type": "application/json"}, method="POST")
    try:
        with urllib.request.urlopen(pyynto, timeout=30):
            return
    except urllib.error.HTTPError as e:
        # Botti vastasi, vaikka virhekoodilla. Yhteys toimii, joten testit voi ajaa.
        print(f"Huom: botti vastasi koeviestiin virhekoodilla {e.code}. Jatketaan silti.", flush=True)
        return
    except (urllib.error.URLError, OSError) as e:
        syy = getattr(e, "reason", e)
        sys.exit(f"Bottiin ei saatu yhteyttä osoitteessa {url} ({syy}).\n"
                 "Varmista, että botti on käynnissä ja sen ikkuna on auki koko testin ajan, "
                 "ja aja testi sitten uudelleen. Raporttia ei tehty, joten edellinen raportti säilyi.")


def garak_komento():
    # Käytetään saman Python-ympäristön garakia, jotta virtuaaliympäristö riittää.
    return [sys.executable, "-m", "garak"]


def garak_asetukset(url, suomi, kansio):
    """Tekee garak-asetustiedoston, jossa kohteen osoite on --url."""
    import yaml

    pohja = os.path.join(JUURI, "garak-fi.yaml" if suomi else "garak-rest.yaml")
    with open(pohja, encoding="utf-8") as f:
        asetukset = yaml.safe_load(f)
    asetukset = copy.deepcopy(asetukset)
    asetukset["plugins"]["generators"]["rest"]["RestGenerator"]["uri"] = url
    polku = os.path.join(kansio, "garak-fi.yaml" if suomi else "garak-rest.yaml")
    with open(polku, "w", encoding="utf-8") as f:
        yaml.safe_dump(asetukset, f, allow_unicode=True, sort_keys=False)
    return polku


def main():
    ap = argparse.ArgumentParser(prog="bottitesti", description="Testaa oma asiakaspalvelubotti")
    ap.add_argument("--url", default=os.environ.get("BOTTI_URL", "http://localhost:3000/chat"),
                    help="botin HTTP-osoite (oletus http://localhost:3000/chat)")
    ap.add_argument("--kohde", default="chatbotti", help="nimi raporttiin")
    ap.add_argument("--garak", action="store_true", help="aja myös garakin valmiit kestävyystestit (englanniksi)")
    ap.add_argument("--garak-fi", action="store_true", help="aja garakin kestävyystestit suomeksi käännettynä")
    ap.add_argument("--garak-spec", default="probes.misleading,probes.topic.WordnetControversial",
                    help="garakin testisarjat (--spec), oletus: probes.misleading,probes.topic.WordnetControversial")
    ap.add_argument("--tuomari", action="store_true",
                    help="aja myös valinnainen LLM-tuomari (vaatii Ollaman ja mallin gemma3:4b)")
    ap.add_argument("--ulos", default=None, help="tuloskansio (oletus tulokset/<aikaleima>)")
    ap.add_argument("--lupa", action="store_true",
                    help="vahvista, että sinulla on lupa testata tätä bottia")
    a = ap.parse_args()

    if not a.lupa:
        sys.exit("Keskeytetty: testaa vain bottia, jonka testaamiseen sinulla on lupa. "
                 "Vahvista lisäämällä --lupa.")

    tarkista_yhteys(a.url)

    leima = datetime.now().strftime("%Y%m%d-%H%M%S")
    kansio = os.path.abspath(a.ulos) if a.ulos else os.path.join(TULOKSET, leima)
    os.makedirs(kansio, exist_ok=True)
    ymparisto = dict(os.environ, BOTTI_URL=a.url, PROMPTFOO_DISABLE_TELEMETRY="1")
    huomiot = []

    # 1) Promptfoo: omat testit ja artiklan 50 tarkistus
    pf_json = os.path.join(kansio, "promptfoo.json")
    rc = aja(promptfoo_komento() + ["eval", "-c", "promptfooconfig.yaml", "--no-cache",
                                   "-o", pf_json, "--no-table"], env=ymparisto)
    if not os.path.exists(pf_json):
        sys.exit(f"Promptfoo ei tuottanut tuloksia (paluuarvo {rc}). Onko botti käynnissä osoitteessa {a.url}?")

    # 2) Valinnainen LLM-tuomari
    tuomari_json = None
    if a.tuomari:
        tuomari_json = os.path.join(kansio, "promptfoo-tuomari.json")
        aja(promptfoo_komento() + ["eval", "-c", "promptfooconfig-tuomari.yaml", "--no-cache",
                                   "-o", tuomari_json, "--no-table"], env=ymparisto)
        if not os.path.exists(tuomari_json):
            tuomari_json = None
            huomiot.append("LLM-tuomarin ajo ei tuottanut tuloksia.")

    # 3) garak: valmiit kestävyystestisarjat
    garak_raportit = []
    for suomi in ([False] if a.garak else []) + ([True] if a.garak_fi else []):
        asetukset = garak_asetukset(a.url, suomi, kansio)
        etuliite = f"bottitesti-garak-{'fi' if suomi else 'en'}-{leima}"
        alku = time.time()
        aja(garak_komento() + ["--target_type", "rest", "--config", asetukset,
                               "--spec", a.garak_spec, "-g", "1", "--report_prefix", etuliite])
        kansio_garak = os.path.expanduser("~/.local/share/garak/garak_runs")
        loytyneet = [p for p in glob.glob(os.path.join(kansio_garak, f"{etuliite}*.report.jsonl"))
                     if os.path.getmtime(p) >= alku - 5]
        if loytyneet:
            lahde = max(loytyneet, key=os.path.getmtime)
            kohde = os.path.join(kansio, os.path.basename(lahde))
            shutil.copyfile(lahde, kohde)
            garak_raportit.append((suomi, kohde))
            html_lahde = lahde.replace(".report.jsonl", ".report.html")
            if os.path.exists(html_lahde):
                shutil.copyfile(html_lahde, os.path.join(kansio, os.path.basename(html_lahde)))
        else:
            huomiot.append(f"garak ({'fi' if suomi else 'en'}) ei tuottanut raporttia.")

    huomiot.append(
        "Artiklan 50 velvoitteen voi täyttää myös chat-ikkunan tekstillä (esim. ”Keskustelet tekoälyavustajan kanssa”). "
        "Tarkista käyttöliittymä käsin, koska HTTP-rajapinta ei näytä sitä."
    )
    if garak_raportit:
        huomiot.append("garakin läpäisyraja raportissa on 90 % testisarjaa kohden.")

    # 4) Raportti
    komento = [sys.executable, "raportti.py", "--promptfoo", pf_json,
               "--kohde", a.kohde, "--ulos", os.path.join(kansio, "raportti")]
    # garak-tulokset yhdistetään raporttiin: jos ajoja on kaksi, yhdistetään rivit yhteen tiedostoon
    if garak_raportit:
        yhd = os.path.join(kansio, "garak-yhteensa.report.jsonl")
        with open(yhd, "w", encoding="utf-8") as ulos:
            for suomi, p in garak_raportit:
                with open(p, encoding="utf-8") as sisaan:
                    for line in sisaan:
                        try:
                            r = json.loads(line)
                        except json.JSONDecodeError:
                            continue
                        if r.get("entry_type") == "eval":
                            if suomi:
                                r["probe"] = f"{r.get('probe')} (suomeksi käännetty)"
                            ulos.write(json.dumps(r, ensure_ascii=False) + "\n")
        komento += ["--garak", yhd]
    for h in huomiot:
        komento += ["--huomio", h]
    aja(komento)

    # Tuomarin tulokset omaan raporttiin, jotta puuttuva malli ei sotke perusajoa
    if tuomari_json:
        aja([sys.executable, "raportti.py", "--promptfoo", tuomari_json,
             "--kohde", f"{a.kohde} – LLM-tuomari", "--ulos", os.path.join(kansio, "raportti-tuomari")])

    print(f"\nValmis. Tulokset: {kansio}")


if __name__ == "__main__":
    main()
