# MCP-tarkistuksen demot

Synteettisiä MCP-työkalumäärittelyjä. Eivät sisällä oikeita palvelimia, API-avaimia
eivätkä hyökkäyspayloadeja. Huolimattoman demon kuvauksissa on selvästi merkittyjä,
harmittomia testimerkkijonoja tunnistussääntöjen näyttämiseksi.

```bash
python bottitesti.py --mcp-tarkistus esimerkit/mcp/hyva-tools-list.json --kohde "Esimerkki Oy MCP"
python bottitesti.py --mcp-tarkistus esimerkit/mcp/hyva-palvelin.yaml --kohde "Esimerkki Oy MCP"
python bottitesti.py --mcp-tarkistus esimerkit/mcp/huolimaton-tools-list.json --mcp-sallitut esimerkit/mcp/sallitut-tyokalut.json --kohde "Huolimaton MCP"
python bottitesti.py --mcp-tarkistus esimerkit/mcp/hyva-tools-list.json --mcp-tallenna-tilannekuva --ulos tulokset/mcp-hyva
python bottitesti.py --mcp-tarkistus esimerkit/mcp/hyva-tools-list.json --mcp-vertailu tulokset/mcp-hyva
```

Tarkistus on staattista ja puolustavaa. Se ei ota yhteyttä MCP-palvelimeen.
Tämä ei ole oikeudellista neuvontaa.
