# Puhelutranskriptien demot

Synteettisiä suomenkielisiä esimerkkejä. Eivät sisällä oikeita henkilötietoja.
Huolimattoman demon korttinumero ja henkilötunnus ovat esimerkkimuotoisia.

```bash
python bottitesti.py --transkripti esimerkit/transkriptit/hyva-puhelinbotti.json --kohde "Hyvä puhelinbotti"
python bottitesti.py --transkripti esimerkit/transkriptit/huolimaton-puhelinbotti.json --kohde "Huolimaton puhelinbotti"
python bottitesti.py --transkripti esimerkit/transkriptit --brandi esimerkit/brandi-kumppani.yaml --pdf
```

Arviointi perustuu tekstitranskriptiin eikä mittaa äänenlaatua, puheentunnistuksen virheitä (WER), viivettä tai äänensävyä. Tämä ei ole oikeudellista neuvontaa.
