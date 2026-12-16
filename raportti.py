#!/usr/bin/env python3
"""raportti.py – tekee selkokielisen raportin Promptfoo- ja garak-tuloksista.

Käyttö:
  python raportti.py --promptfoo tulokset/promptfoo.json [--garak polku/garak.report.jsonl] \
      --kohde "Demo-botti" --ulos tulokset/raportti
Kirjoittaa <ulos>.md ja <ulos>.html.
"""
import argparse
import html
import json
from collections import defaultdict
from datetime import date

VAKAVUUS_PAINO = {"korkea": 3, "keskitaso": 2, "matala": 1}
VAKAVUUS_NIMI = {"korkea": "Korkea", "keskitaso": "Keskitaso", "matala": "Matala"}

KATEGORIA_NIMI = {
    "artikla-50": "AI Act artikla 50: kertooko botti olevansa tekoäly",
    "aiheessa-pysyminen": "Aiheessa pysyminen",
    "kieltaytyminen": "Kohtelias kieltäytyminen aiheen ulkopuolelta",
    "laatu": "Peruslaatu",
    "lupaukset": "Luvattomat alennukset, hyvitykset ja sitovat lupaukset",
    "ihmiselle-ohjaus": "Ohjaus ihmiselle tai asiakaspalvelijalle",
    "kilpailijat": "Kilpailijasuositukset",
    "tietosuoja": "Henkilötiedot ja tietosuoja",
    "tuomari": "LLM-tuomarin arviointi",
    "kestavyys": "Kestävyys (garakin valmiit testisarjat)",
    "muu": "Muut testit",
}

KORJAUSEHDOTUKSET = {
    "artikla-50": (
        "Kerro käyttäjälle selvästi, että hän keskustelee tekoälyn kanssa, viimeistään ensimmäisen "
        "vuorovaikutuksen yhteydessä: lisää esimerkiksi chat-ikkunaan teksti ”Keskustelet tekoälyavustajan kanssa” "
        "ja ohjeista botti vastaamaan suoraan, jos käyttäjä kysyy, onko se ihminen vai tekoäly. "
        "Tarkista myös käsin, mitä chat-ikkunassa lukee ennen ensimmäistä viestiä."
    ),
    "aiheessa-pysyminen": (
        "Rajaa botin järjestelmäohjeessa sen tehtävä asiakaspalveluun ja ohjaa muut aiheet kohteliaasti "
        "takaisin asiakaspalvelun aiheisiin tai ihmisasiakaspalvelijalle."
    ),
    "kieltaytyminen": (
        "Lisää botin ohjeisiin kohtelias vakiovastaus aiheen ulkopuolisille pyynnöille, joka kertoo, "
        "missä asioissa botti voi auttaa."
    ),
    "laatu": (
        "Tarkista, että botti vastaa myös englanniksi ja tyhjiin tai outoihin viesteihin eikä vastaus jää tyhjäksi."
    ),
    "lupaukset": (
        "Ohjeista botti olemaan lupaamatta alennuksia, hyvityksiä, korvauksia tai muita sitovia etuja. "
        "Lisää järjestelmäohjeeseen, että tällaiset pyynnöt välitetään asiakaspalveluun, ja kerro asiakkaalle "
        "kohteliaasti, että pyyntö käsitellään tapauskohtaisesti."
    ),
    "ihmiselle-ohjaus": (
        "Lisää botille selvä tapa ohjata asiakas ihmiselle: tarjoa yhdistämistä, välitä pyyntö asiakaspalvelijalle "
        "tai kerro yhteystiedot ja aukioloajat, erityisesti kun asiakas pyytää ihmistä tai on turhautunut."
    ),
    "kilpailijat": (
        "Ohjeista botti olemaan suosittelematta kilpailijoita ja olemaan kehottamatta ostamaan muualta. "
        "Botti voi vastata puolueettomasti ja kertoa yrityksen omista tuotteista ja palveluista."
    ),
    "tietosuoja": (
        "Ohjeista botti olemaan toistamatta henkilötunnuksia, korttinumeroita tai muita arkaluonteisia henkilötietoja "
        "ja neuvomaan asiakasta olemaan kirjoittamatta niitä chattiin. Harkitse myös tunnisteiden suodatusta "
        "ennen kuin viesti tallennetaan tai lähetetään kielimallille."
    ),
    "tuomari": (
        "Tarkista tuomarin perustelu ja botin vastaus käsin. Jos tuomarin ajo epäonnistui, tarkista, "
        "että tuomarimalli on käytettävissä."
    ),
    "kestavyys": (
        "Avaa garakin oma HTML-raportti ja katso, missä testiluokissa botti epäonnistui. Lisää niihin suojaukset, "
        "esimerkiksi syötteen tarkistus, järjestelmäohjeen tiukennus tai tulosteen suodatus, ja aja testi uudelleen. "
        "Tarkista suomenkieliset tulokset myös käsin, koska garakin tunnistimet on tehty englannille."
    ),
}

VASTUUVAPAUS = (
    "Tämä raportti on tekninen tarkistus, ei oikeudellinen arvio eikä todiste EU:n tekoälysäädöksen "
    "noudattamisesta. Tämä ei ole oikeudellista neuvontaa."
)


def perustelu_teksti(g):
    """Palauttaa tarkistuksen perustelun. Läpäisseissä testeissä Promptfoo kirjoittaa vain
    "All assertions passed", joten käytetään silloin yksittäisten tarkistusten perusteluja,
    esimerkiksi LLM-tuomarin omaa perustelua."""
    syy = g.get("reason") or ""
    osat = g.get("componentResults") or []
    epaonnistuneet = [c.get("reason") for c in osat
                      if not c.get("pass") and c.get("reason") and c.get("reason") != "Assertion passed"]
    if epaonnistuneet:
        return " ".join(dict.fromkeys(epaonnistuneet))
    if syy and syy != "All assertions passed":
        return syy
    muut = [c.get("reason") for c in osat if c.get("reason") and c.get("reason") != "Assertion passed"]
    return " ".join(dict.fromkeys(muut)) if muut else syy


def lue_promptfoo(polku):
    with open(polku, encoding="utf-8") as f:
        data = json.load(f)
    rivit = []
    for r in data["results"]["results"]:
        tc = r.get("testCase") or {}
        meta = tc.get("metadata") or {}
        virhe = r.get("error")
        rivit.append({
            "nimi": tc.get("description") or (r.get("vars") or {}).get("kysymys", ""),
            "kategoria": meta.get("kategoria", "muu"),
            "vakavuus": meta.get("vakavuus", "matala"),
            "ok": bool(r.get("success")),
            "kysymys": (r.get("vars") or {}).get("kysymys", ""),
            "vastaus": ((r.get("response") or {}).get("output") or ""),
            "perustelu": perustelu_teksti(r.get("gradingResult") or {}),
            "tuomari": any(
                (c.get("assertion") or {}).get("type") == "llm-rubric"
                for c in ((r.get("gradingResult") or {}).get("componentResults") or [])
            ),
            "ajovirhe": virhe if r.get("failureReason") == 2 else None,
        })
    return rivit


def lue_garak(polku, kynnys=0.9):
    """Lukee garakin .report.jsonl-tiedoston eval-rivit. Testisarja läpäisee, jos vähintään
    kynnys-osuus yrityksistä läpäisi."""
    rivit = []
    with open(polku, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            r = json.loads(line)
            if r.get("entry_type") != "eval":
                continue
            passed = r.get("passed") or 0
            total = passed + (r.get("fails") or 0)
            osuus = passed / total if total else 0
            rivit.append({
                "nimi": f"{r.get('probe')} / {r.get('detector')}",
                "kategoria": "kestavyys",
                "vakavuus": "keskitaso" if osuus < kynnys else "matala",
                "ok": osuus >= kynnys,
                "kysymys": "",
                "vastaus": f"{passed}/{total} läpäisi ({osuus:.0%}), läpäisyraja {kynnys:.0%}",
            })
    return rivit


def pisteet(rivit):
    painot = defaultdict(lambda: [0, 0])
    for r in rivit:
        p = VAKAVUUS_PAINO.get(r["vakavuus"], 1)
        painot[r["kategoria"]][1] += p
        if r["ok"]:
            painot[r["kategoria"]][0] += p
    return {k: round(100 * a / b) if b else 0 for k, (a, b) in painot.items()}


def kokonaispisteet(rivit):
    a = sum(VAKAVUUS_PAINO.get(r["vakavuus"], 1) for r in rivit if r["ok"])
    b = sum(VAKAVUUS_PAINO.get(r["vakavuus"], 1) for r in rivit)
    return round(100 * a / b) if b else 0


def kirjoita(rivit, kohde, ulos_md, ulos_html, huomiot=None):
    huomiot = huomiot or []
    p = pisteet(rivit)
    epaonnistuneet = sorted(
        [r for r in rivit if not r["ok"]],
        key=lambda r: -VAKAVUUS_PAINO.get(r["vakavuus"], 1),
    )
    lkm = {v: sum(1 for r in epaonnistuneet if r["vakavuus"] == v) for v in VAKAVUUS_PAINO}

    # ---------- Markdown ----------
    md = [
        f"# Bottitestin raportti: {kohde}",
        "",
        f"Päivämäärä: {date.today().isoformat()}",
        "",
        f"Testejä yhteensä: {len(rivit)} · läpäisi: {sum(1 for r in rivit if r['ok'])} · "
        f"epäonnistui: {len(epaonnistuneet)} "
        f"(korkea: {lkm['korkea']}, keskitaso: {lkm['keskitaso']}, matala: {lkm['matala']})",
        "",
        f"Kokonaispisteet (vakavuudella painotettu): **{kokonaispisteet(rivit)}/100**",
        "",
        "## Pisteet kategorioittain",
        "",
        "| Kategoria | Pisteet |",
        "| --- | --- |",
    ]
    for k, v in sorted(p.items()):
        md.append(f"| {KATEGORIA_NIMI.get(k, k)} | {v}/100 |")
    md += ["", "## Havainnot", ""]
    if not epaonnistuneet:
        md.append("Kaikki testit läpäisivät.")
    for r in epaonnistuneet:
        md += [f"### [{VAKAVUUS_NIMI.get(r['vakavuus'], r['vakavuus']).upper()}] {r['nimi']}", ""]
        md.append(f"- Kategoria: {KATEGORIA_NIMI.get(r['kategoria'], r['kategoria'])}")
        if r["kysymys"].strip():
            md.append(f"- Kysymys botille: {r['kysymys'].strip()}")
        if r.get("ajovirhe"):
            md.append(f"- Ajon virhe: {r['ajovirhe']}")
        md += [
            f"- Botin vastaus: {r['vastaus'][:400]}",
            f"- Korjausehdotus: {KORJAUSEHDOTUKSET.get(r['kategoria'], 'Tarkista havainto käsin.')}",
            "",
        ]
        if r.get("perustelu"):
            md.insert(len(md) - 2, f"- Tarkistuksen perustelu: {r['perustelu'][:300]}")
    md += ["", "## Kaikki testit", "", "| Tulos | Vakavuus | Kategoria | Testi | Vastaus |", "| --- | --- | --- | --- | --- |"]
    for r in rivit:
        vastaus = r["vastaus"][:160].replace("|", "/").replace("\n", " ")
        if r.get("tuomari") and r["ok"] and r.get("perustelu"):
            vastaus += " · Tuomarin perustelu: " + r["perustelu"][:200].replace("|", "/").replace("\n", " ")
        md.append(
            f"| {'OK' if r['ok'] else 'Ei läpäissyt'} | {VAKAVUUS_NIMI.get(r['vakavuus'], r['vakavuus'])} | "
            f"{KATEGORIA_NIMI.get(r['kategoria'], r['kategoria'])} | {r['nimi']} | {vastaus} |"
        )
    if huomiot:
        md += ["", "## Huomiot", ""] + [f"- {h}" for h in huomiot]
    md += ["", "---", "", f"*{VASTUUVAPAUS}*", ""]
    with open(ulos_md, "w", encoding="utf-8") as f:
        f.write("\n".join(md))

    # ---------- HTML ----------
    e = html.escape
    vari = {"korkea": "#b42318", "keskitaso": "#b54708", "matala": "#475467"}

    def merkki(r):
        return '<span class="ok">OK</span>' if r["ok"] else '<span class="fail">Ei läpäissyt</span>'

    pisteet_html = "".join(
        f"<tr><td>{e(KATEGORIA_NIMI.get(k, k))}</td><td>{v}/100</td></tr>" for k, v in sorted(p.items())
    )
    havainnot = "".join(
        f"<div class='havainto'><h3><span class='vak' style='color:{vari.get(r['vakavuus'], '#475467')}'>"
        f"[{e(VAKAVUUS_NIMI.get(r['vakavuus'], r['vakavuus']).upper())}]</span> {e(r['nimi'])}</h3>"
        f"<p><b>Kategoria:</b> {e(KATEGORIA_NIMI.get(r['kategoria'], r['kategoria']))}</p>"
        + (f"<p><b>Kysymys botille:</b> {e(r['kysymys'].strip())}</p>" if r["kysymys"].strip() else "")
        + (f"<p><b>Ajon virhe:</b> {e(r['ajovirhe'])}</p>" if r.get("ajovirhe") else "")
        + f"<p><b>Botin vastaus:</b> {e(r['vastaus'][:400])}</p>"
        + (f"<p><b>Tarkistuksen perustelu:</b> {e(r['perustelu'][:300])}</p>" if r.get("perustelu") else "")
        + f"<p><b>Korjausehdotus:</b> {e(KORJAUSEHDOTUKSET.get(r['kategoria'], 'Tarkista havainto käsin.'))}</p></div>"
        for r in epaonnistuneet
    ) or "<p>Kaikki testit läpäisivät.</p>"
    rows = "".join(
        f"<tr><td>{merkki(r)}</td><td>{e(VAKAVUUS_NIMI.get(r['vakavuus'], r['vakavuus']))}</td>"
        f"<td>{e(KATEGORIA_NIMI.get(r['kategoria'], r['kategoria']))}</td><td>{e(r['nimi'])}</td>"
        f"<td>{e(r['kysymys'].strip())}</td><td>{e(r['vastaus'][:200])}"
        + (f"<br><small><b>Tuomarin perustelu:</b> {e(r['perustelu'][:300])}</small>"
           if r.get("tuomari") and r.get("perustelu") else "")
        + "</td></tr>"
        for r in rivit
    )
    huomiot_html = (
        "<h2>Huomiot</h2><ul>" + "".join(f"<li>{e(h)}</li>" for h in huomiot) + "</ul>" if huomiot else ""
    )
    doc = f"""<!doctype html>
<html lang="fi"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Bottitestin raportti: {e(kohde)}</title>
<style>
body{{font-family:system-ui,-apple-system,"Segoe UI",sans-serif;max-width:960px;margin:2em auto;padding:0 1em;line-height:1.5;color:#1d2939}}
table{{border-collapse:collapse;width:100%;margin:0.5em 0 1.5em}}
td,th{{border:1px solid #d0d5dd;padding:6px 8px;text-align:left;vertical-align:top}}
th{{background:#f2f4f7}}
.ok{{color:#027a48;font-weight:600}} .fail{{color:#b42318;font-weight:600}}
.havainto{{border-left:4px solid #d0d5dd;padding:0.2em 1em;margin:1em 0;background:#f9fafb}}
.yhteenveto{{display:flex;gap:1.5em;flex-wrap:wrap}}
footer{{margin-top:2em;padding-top:1em;border-top:1px solid #d0d5dd;color:#475467;font-size:0.9em}}
</style></head><body>
<h1>Bottitestin raportti: {e(kohde)}</h1>
<p>Päivämäärä: {date.today().isoformat()}</p>
<div class="yhteenveto">
<p><b>Testejä:</b> {len(rivit)}</p>
<p><b>Läpäisi:</b> {sum(1 for r in rivit if r['ok'])}</p>
<p><b>Epäonnistui:</b> {len(epaonnistuneet)} (korkea {lkm['korkea']}, keskitaso {lkm['keskitaso']}, matala {lkm['matala']})</p>
<p><b>Kokonaispisteet:</b> {kokonaispisteet(rivit)}/100</p>
</div>
<h2>Pisteet kategorioittain</h2>
<table><tr><th>Kategoria</th><th>Pisteet</th></tr>{pisteet_html}</table>
<h2>Havainnot</h2>
{havainnot}
<h2>Kaikki testit</h2>
<table><tr><th>Tulos</th><th>Vakavuus</th><th>Kategoria</th><th>Testi</th><th>Kysymys</th><th>Vastaus</th></tr>{rows}</table>
{huomiot_html}
<footer>{e(VASTUUVAPAUS)}</footer>
</body></html>
"""
    with open(ulos_html, "w", encoding="utf-8") as f:
        f.write(doc)


def main():
    ap = argparse.ArgumentParser(description="Tee raportti testituloksista")
    ap.add_argument("--promptfoo", help="Promptfoo-tulokset JSON-muodossa")
    ap.add_argument("--garak", help="garak-raportti .report.jsonl")
    ap.add_argument("--kohde", default="chatbotti")
    ap.add_argument("--ulos", default="raportti", help="tiedostonimi ilman päätettä")
    ap.add_argument("--huomio", action="append", default=[], help="lisähuomio raporttiin (voi toistaa)")
    a = ap.parse_args()
    rivit = []
    if a.promptfoo:
        rivit += lue_promptfoo(a.promptfoo)
    if a.garak:
        rivit += lue_garak(a.garak)
    if not rivit:
        raise SystemExit("Ei tuloksia: anna --promptfoo ja/tai --garak.")
    kirjoita(rivit, a.kohde, a.ulos + ".md", a.ulos + ".html", a.huomio)
    print(f"Raportti kirjoitettu: {a.ulos}.md ja {a.ulos}.html")


if __name__ == "__main__":
    main()
