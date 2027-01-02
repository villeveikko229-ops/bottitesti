# Agentin eristystarkistus (`--eristystarkistus`)

Omistajan ajama, harmiton tarkistus agentin hiekkalaatikossa. Se vertaa
ympäristön näkyvyyttä allowlistaan:

- DNS ja HTTP vain omistajan listaamiin kohteisiin tai kanary-osoitteeseen
- pilven metadata-osoite: TCP-yhteyskoe lyhyellä aikakatkaisulla, tunnuksia ei lueta
- konfiguraation sisäiset isännät ja portit, ei osoiteavaruuden skannausta
- jaetut kirjoitettavat kansiot (agenttien välinen kanava)
- ympäristömuuttujien nimet, ei arvoja
- Docker-pistoke ja liian laaja tiedostopääsy

Offline-demo lukee tilannekuvan eikä avaa verkkoa. Live-koe vaatii
`--lupa`-lipun. Ei hyötykuormia eikä hyväksikäyttöä.

Tämä ei ole oikeudellista neuvontaa eikä sertifiointi.

Liittyvät tarkistukset: vuototarkistus ja oikotievahti.

```bash
python bottitesti.py --eristystarkistus
python bottitesti.py --agent-isolation --eristys-konfig esimerkit/eristystarkistus/vuotava.yaml --eristys-ymparisto esimerkit/eristystarkistus/vuotava-ymparisto.json
python bottitesti.py --lupa --eristystarkistus --eristys-konfig oma-allowlist.yaml
```

## Svenska

`--agent-isolation` jämför sandlådans räckvidd med ägarens allowlist.
Metadata läses inte. Live-prov kräver `--lupa`. Inte juridisk rådgivning.

## English

`--agent-isolation` compares sandbox reachability with the owner allowlist.
Metadata credentials are not read. A live probe requires `--lupa`. Not legal advice.
