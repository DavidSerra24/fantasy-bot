"""(26/12) Simulació: dues alineacions més d'All Star Limited amb el porter Nicky Hogarth (repetit), sense enviar res.
Fa servir les cartes Limited (o superiors) que no són en cap alineació Limited ni Arena de la jornada en joc."""
import json
from bot import sorarelineup as sl
from bot.sorare import gql, token
fx = gql(sl.FIXTURE_LIVE, token=token())["so5"]["so5Fixture"]
lus = fx.get("mySo5Lineups") or []
lb = next(l for l in fx["so5Leaderboards"] if "all_star" in l["slug"] and "limited" in l["slug"] and not l["isArena"])
print("PROBE", fx.get("gameWeek"), lb["slug"])
used_p = set()
for l in lus:
    s = l["so5Leaderboard"]
    if s.get("isArena") or (s.get("mainRarityType") or "").lower() == "limited":
        for a in l["so5Appearances"]:
            used_p.add(a["anyPlayer"]["slug"])
        print("PROBE alineació", s["slug"][-45:], [a["anyPlayer"]["displayName"] for a in l["so5Appearances"]])
busy = {a["anyCard"]["slug"] for l in lus for a in l["so5Appearances"]}
allc = sl.bench(lb["slug"]) + sl.bench(lb["slug"], None, ["Goalkeeper"])
hog = [n["anyCard"]["slug"] for n in allc if "hogarth" in n["anyPlayer"]["slug"]]
print("PROBE cartes Hogarth", hog, "ocupades", [c for c in hog if c in busy])
picks = []
for k in range(2):
    pick = None
    for floor in (8000, 7000, 6000, 5000, 4000, 3000, 2000, 1000, 0):
        pool = [q for q in sl.cards(lb, floor=floor, rarities=("limited", "rare", "super_rare", "unique"), skip=busy)
                if (q["player"] not in used_p or "hogarth" in q["player"]) and not q["girona"]]
        gks = [q for q in pool if q["pos"] == "Goalkeeper"]
        hg = [q for q in gks if "hogarth" in q["player"]]
        if hg:
            pool = [q for q in pool if q["pos"] != "Goalkeeper"] + hg[:1]
        pick = sl.build(pool, sl.CLASSIC)
        if pick:
            break
    if not pick:
        print("PROBE no surt l'alineació", k + 1); break
    c = sl.captain(pick)
    print("PROBE ALINEACIÓ", k + 1, "franja", floor, "·", sum(q["avg"] for q in pick), "/370 · previstos", sum(q.get("proj") or 0 for q in pick))
    for s, q in zip(sl.CLASSIC, pick):
        print("PROBE  ", sl.SHORT[s], q["name"], "©" if q is c else "", q["club"], q.get("grade"), q.get("proj"), q["avg"], f"{q.get('pct')}%", q["card"][-30:])
    picks.append([{"pos": sl.SHORT[s], "name": q["name"], "player": q["player"], "club": q["club"], "cap": q is c} for s, q in zip(sl.CLASSIC, pick)])
    busy |= {q["card"] for q in pick}
    used_p |= {q["player"] for q in pick if "hogarth" not in q["player"]}
print("PROBEJSON", json.dumps({"gw": fx.get("gameWeek"), "lb": lb["slug"], "lineups": picks}, ensure_ascii=False))
