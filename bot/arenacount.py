"""Diagnosi (3/12): Arenes fetes per jornada (porters vigilats i automàtiques) segons l'estat."""
import json
from collections import Counter, defaultdict
gk = json.load(open("state/sorare_gkarena.json"))
c = defaultdict(Counter)
for k, v in gk.items():
    c[(v.get("gk") or {}).get("fixture")][v.get("status")] += 1
print("::notice title=arenes porters::" + " | ".join(f"{fx}: {dict(n)}" for fx, n in sorted(c.items(), key=lambda x: str(x[0]))))
ar = json.load(open("state/sorare_arenas.json"))
print("::notice title=arenes auto::" + json.dumps({k: (v if k != "asks" else Counter(a.get("status") for a in v.values())) for k, v in ar.items()}, ensure_ascii=False, default=str)[:2000])
d = json.load(open("state/done.json"))
print("::notice title=done arena::" + " | ".join(x for x in d if "arena" in x.lower())[:3000])
