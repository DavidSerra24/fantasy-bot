"""Diagnosi: busca paraules a l'esquema GraphQL de Sorare. Ús: python -m bot.schemagrep paraula1 paraula2"""
import re
import sys

import requests

s = requests.get("https://api.sorare.com/graphql/schema", timeout=60).text
print("mida", len(s))
blocks = re.split(r"\n(?=(?:type|input|enum|interface|union|scalar) )", s)
for w in sys.argv[1:]:
    for b in blocks:
        head = b.split("\n", 1)[0]
        if re.search(w, head, re.I):
            print(f"::notice title={w} bloc::" + b[:1500].replace("\n", " | "))
    # camps de Mutation / Query
    for b in blocks:
        if b.startswith("type Mutation") or b.startswith("type Query") or b.startswith("type CurrentUser") or b.startswith("type Card ") or b.startswith("interface CardInterface"):
            for line in b.split("\n"):
                if re.search(w, line, re.I):
                    print(f"::notice title={w} {b.split()[1]}::" + line.strip()[:400])
