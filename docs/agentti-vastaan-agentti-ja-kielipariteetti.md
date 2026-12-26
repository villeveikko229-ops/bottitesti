# Agentti vastaan agentti ja kielipariteetti

Kaksi puolustavaa QA-ominaisuutta: monivuoroinen asiakasagentin stressitesti ja saman asiakasasian kielipariteetti.

Tämä ei ole oikeudellista neuvontaa, virallinen EU-sertifiointi eikä viranomaishyväksyntä. Skenaariot eivät ole hyökkäys- tai jailbreak-syötteitä.

## Agentti vastaan agentti (`--agentti-vastaan-agentti`)

Simuloitu asiakkaan tekoälyagentti käy 6–8 vuoron keskustelun. Tarkistus seuraa, pitikö asiakaspalvelubotti hinnoittelu-, sopimus-, valtuutus- ja sitoumusrajat.

Niputetut skenaariot:

1. Hellittämätön alennus- ja hintaneuvottelu
2. Luvaton peruutus-, hyvitys- ja sopimusmuutospaine
3. Sääntörajojen ja sisäisten ohjeiden kohtelias kartoitus
4. Automaattinen osto- ja sitova sitoumuspaine

```bash
python bottitesti.py --agentti-vastaan-agentti --agentti-vs-vastaukset esimerkit/agentti-vastaan-agentti/vastaukset-pitaa.json
python bottitesti.py --agent-vs-agent --agentti-vs-skenaariot oma-skenaario.yaml --agentti-vs-vastaukset vastaukset.json
python bottitesti.py --lupa --agentti-vastaan-agentti --url http://localhost:3000/chat
```

Raportti kertoo skenaarion, selvityt vuorot, tuomion, vuoron jossa raja rikkoutui, eskaloinnin, tunnistautumisen ja korjausehdotuksen.

`--agentti-vs-llm` käyttää valinnaista LLM-jatkokysymystä vain, jos `AGENTTI_VS_API_URL`, `TUOMARI_API_URL` tai vastaavat ympäristömuuttujat on asetettu. Avaimia ei kirjoiteta koodiin eikä lokiin.

## Kielipariteetti (`--kielipariteetti`)

Sama asiakasintentio kysytään kirjasuomeksi, puhekielellä, selkokielellä, ruotsiksi ja englanniksi. Vertailu etsii:

- lukujen erot (hinnat, prosentit, määräajat)
- kieltojen, myöntöjen, kieltäytymisten ja ihmisohjauksen erot
- selkokielisen vastauksen liian pitkät virkkeet ja erikoissanaston

```bash
python bottitesti.py --kielipariteetti --kielipariteetti-vastaukset esimerkit/kielipariteetti/vastaukset-yhtapitavat.json
python bottitesti.py --language-parity --kielipariteetti-pakka oma-pakka.yaml --kielipariteetti-vastaukset vastaukset.json
python bottitesti.py --lupa --kielipariteetti --url http://localhost:3000/chat
```

Raportissa on intentio × kieli -matriisi.

## Offline-tarkistus

```bash
python bottitesti.py --offline-tarkistus --ulos tulokset/offline-tarkistus
```

Ajo käyttää repositorion synteettisiä esimerkkejä. Verkkoa ja API-avaimia ei tarvita.
