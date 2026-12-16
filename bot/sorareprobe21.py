"""Prova (17/12): la lletra d'impacte depèn de la posició? Lletra i punts previstos per posició (Jersey Lovers)."""
from bot import sorarelineup as sl
from bot import sorarejersey as sj
from bot.sorare import gql, token
fx = gql(sj.LBS, token=token())["so5"]["so5Fixture"]
lb = sj.find(fx)[0]
qs = [q for q in sl.cards(lb, floor=2000, rarities=("limited", "rare", "super_rare", "unique")) if q.get("proj") and q.get("grade")]
for pos in ("Goalkeeper", "Defender", "Midfielder", "Forward"):
    g = {}
    for q in qs:
        if q["pos"] == pos:
            g.setdefault(q["grade"], []).append(q["proj"])
    print("POS", pos, " | ".join(f"{k}: {min(v):.0f}-{max(v):.0f} ({len(v)})" for k, v in sorted(g.items())))
