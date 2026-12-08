"""Diagnosi: mostra els camps d'un tipus de l'esquema de Sorare que contenen una paraula (amb la descripció).
Ús: python -m bot.schemablock AnyCardInterface xp grade level"""
import re
import sys

import requests

s = requests.get("https://api.sorare.com/graphql/schema", timeout=60).text
name, words = sys.argv[1], sys.argv[2:]
m = re.search(r"\n(?:type|interface|input|enum) " + name + r"\b[^{]*\{(.*?)\n\}", s, re.S)
if not m:
    print("::error::no trobo " + name)
else:
    body = m.group(1)
    # camp = línia sense sagnat extra després de la descripció
    fields = re.split(r"\n  (?=[a-zA-Z\"])", body)
    for f in fields:
        if not words or any(re.search(w, f, re.I) for w in words):
            print(f"::notice title={name}::" + " ".join(f.split())[:400])
