# Aikakone

Tuotantokeskustelujen toisto ennen mallin, promptin tai tietopohjan vaihtoa. Aineisto on synteettistä eikä sisällä oikeita henkilötietoja.

```bash
python bottitesti.py --aikakone esimerkit/aikakone/keskustelut.json --aikakone-vastaukset esimerkit/aikakone/vastaukset-uusi-hyva.json
python bottitesti.py --replay esimerkit/aikakone/keskustelut.json --aikakone-vastaukset esimerkit/aikakone/vastaukset-uusi-regressio.json
python bottitesti.py --lupa --aikakone esimerkit/aikakone/keskustelut.json --url http://localhost:3000/chat
```

| Tiedosto | Sisältö |
| --- | --- |
| `keskustelut.json` | Anonymisoidut keskustelut, vanhat vastaukset ja odotetut säännöt. |
| `vastaukset-uusi-hyva.json` | Uusi versio, joka parantaa hintaa ja alennuskieltäytymistä. |
| `vastaukset-uusi-regressio.json` | Uusi versio, joka heikentää hintoja, palautusta ja rajoja. |
| `keskustelut-pii.json` | Synteettinen henkilötunnusmalli peittämisen testaamiseen. |
