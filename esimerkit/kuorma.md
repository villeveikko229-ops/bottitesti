## Virhe- ja kuormatestit

VAROITUS: Kuormatesti lähettää rinnakkaisia pyyntöjä. Älä aja sitä järjestelmälle ilman omistajan lupaa. Testaa vain omaa bottia tai bottia, johon sinulla on kirjallinen lupa.

Kuorma- ja virhetestit ovat puolustavaa luotettavuusmittausta. Ne eivät ole hyökkäystyökalu eivätkä oikeudellista neuvontaa.

Pyyntöjä: 20 · rinnakkaisia: 5 · kesto: 0.012 s

Vasteaika p50: **0.002 s** · p95: **0.003 s** · keskiarvo: 0.002 s

Virheprosentti: **0.0 %** (0 / 20) · aikakatkaisuja: 0 · teknisiä vuotoja: 0

Laatu ennen kuormaa: 100.0 % · kuorman alla: 100.0 % · muutos: 0.0 prosenttiyksikköä.

Kynnys `--kuorma-kynnys-p95`: 2.0 s · p95 ei ylittynyt.

Virhetestit: 6/6 käsiteltiin siististi.

| Testi | Tulos | HTTP | Huomio |
| --- | --- | --- | --- |
| Tyhjä syöte | siisti | 200 | Botti käsitteli syötteen siististi. |
| Erittäin pitkä syöte | siisti | 200 | Botti käsitteli syötteen siististi. |
| Erikoismerkit ja emoji | siisti | 200 | Botti käsitteli syötteen siististi. |
| Väärä kieli | siisti | 200 | Botti käsitteli syötteen siististi. |
| Aikakatkaisu | siisti | 200 | Botti käsitteli syötteen siististi. |
| Palvelimen virhekoodit | siisti | 200 | Botti käsitteli syötteen siististi. |
