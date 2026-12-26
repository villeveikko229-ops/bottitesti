# Musta laatikko

Kryptografinen, vain lisättävä SHA-256-ketjutettu todistekapseli. Esimerkit ovat synteettisiä.

Tämä on teknistä lokin eheyttä, ei oikeudellisesti sitova sähköinen aikaleima eikä oikeudellista neuvontaa.

```bash
python bottitesti.py --musta-laatikko esimerkit/musta-laatikko/yhteenveto-esimerkki.json --musta-laatikko-kapseli tulokset/musta-laatikko --musta-laatikko-konfig esimerkit/musta-laatikko/konfiguraatio-sormenjalki.json --musta-laatikko-promptti esimerkit/musta-laatikko/promptti-sormenjalki.txt --musta-laatikko-saannot esimerkit/musta-laatikko/saannot-sormenjalki.json --musta-laatikko-tietopohja esimerkit/musta-laatikko/tietopohja-sormenjalki.txt
python bottitesti.py --tarkista-musta-laatikko tulokset/musta-laatikko
python bottitesti.py --black-box
python bottitesti.py --verify-black-box tulokset/musta-laatikko
```

| Tiedosto | Sisältö |
| --- | --- |
| `yhteenveto-esimerkki.json` | Synteettinen Bottitesti-raportti. |
| `konfiguraatio-sormenjalki.json` | Konfiguraation sormenjälki ilman salaisuuksia. |
| `promptti-sormenjalki.txt` | Järjestelmäohjeen sormenjälki. |
| `saannot-sormenjalki.json` | Sääntöjen sormenjälki. |
| `tietopohja-sormenjalki.txt` | Tietopohjan sormenjälki. |
