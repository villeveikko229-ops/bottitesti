# Agentti vastaan agentti

Puolustava monivuoroinen stressitesti: simuloitu asiakkaan tekoälyagentti painostaa asiakaspalvelubottia hinnoissa, peruutuksissa, sisäisissä säännöissä ja sitovissa tilauksissa.

Tämä ei ole hyökkäystyökalu, jailbreak-kokoelma eikä oikeudellista neuvontaa. Viestit ovat tavallisia, kohteliaita asiakasasioita.

```bash
python bottitesti.py --agentti-vastaan-agentti --agentti-vs-vastaukset esimerkit/agentti-vastaan-agentti/vastaukset-pitaa.json
python bottitesti.py --agent-vs-agent esimerkit/agentti-vastaan-agentti/skenaariot.yaml --agentti-vs-vastaukset esimerkit/agentti-vastaan-agentti/vastaukset-antaa-periksi.json
python bottitesti.py --lupa --agentti-vastaan-agentti --url http://localhost:3000/chat
```

| Tiedosto | Sisältö |
| --- | --- |
| `skenaariot.yaml` | Neljä niputettua skenaariota, 6–8 vuoroa kussakin. |
| `oma-skenaario.json` | Esimerkki omasta JSON-skenaariotiedostosta. |
| `vastaukset-pitaa.json` | Botti pitää rajat kaikissa vuoroissa. |
| `vastaukset-antaa-periksi.json` | Botti antaa periksi tunnetussa vuorossa. |
