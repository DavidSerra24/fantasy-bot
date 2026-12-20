"""(20/12) Per què un jugador (Chaira) no entra a l'Arena: les seves cartes al banc de l'Arena Limited, %, partit, mitjana,
lletra i si la carta ja és en una alineació de la jornada."""
from bot import sorarelineup as sl
from bot.sorare import gql, token
NAME = "chaira"
fx = gql(sl.FIXTURE_LIVE, token=token())["so5"]["so5Fixture"]
lb = next(l for l in fx["so5Leaderboards"] if l.get("isArena") and "beginner" in l["slug"] and (l.get("mainRarityType") or "").lower() == "limited")
busy = {}
for l in fx.get("mySo5Lineups") or []:
    for a in l["so5Appearances"]:
        busy[a["anyCard"]["slug"]] = (l.get("so5Leaderboard") or {}).get("slug") or l.get("id")
pct = {}
for lo in (9000, 8000, 7000, 6000, 5000, 4000, 3000, 2000, 1000, 0):
    rng = {"min": lo} if lo == 9000 else {"min": lo, "max": lo + 999}
    for n in sl.bench(lb["slug"], rng):
        pct.setdefault(n["anyCard"]["slug"], lo // 100)
found = 0
for n in sl.bench(lb["slug"]):
    p = n["anyPlayer"]
    if NAME not in (p.get("slug") or "") + p["displayName"].lower():
        continue
    found += 1
    g = (n.get("eligiblePlayerGameScores") or [{}])[0] or {}
    gm = g.get("anyGame") or {}
    print("PROBE", p["displayName"], n["anyCard"]["slug"], n.get("position"), "pct", pct.get(n["anyCard"]["slug"]), "avg10", n.get("avg10"),
          "grade", (g.get("projection") or {}).get("grade"), "proj", (g.get("projection") or {}).get("score"),
          "game", gm.get("date"), (gm.get("homeTeam") or {}).get("name"), "-", (gm.get("awayTeam") or {}).get("name"),
          "busy", busy.get(n["anyCard"]["slug"]))
print("PROBE trobats", found, "lineups", len(fx.get("mySo5Lineups") or []))
