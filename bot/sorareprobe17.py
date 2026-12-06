"""Prova (6/12): punts previstos, lletra, % i mitjana de jugadors concrets al banc de l'Arena Beginner (Limited)."""
from bot import sorarelineup as sl
from bot.sorare import gql, token
NAMES = ["judd", "min-su", "minsu", "kim min", "camara", "camará"]
fx = gql(sl.FIXTURE_LIVE, token=token())["so5"]["so5Fixture"]
print("PROBE GW", fx["gameWeek"])
lbs = [l for l in fx["so5Leaderboards"] if (l.get("mainRarityType") or "").lower() == "limited" and (l.get("canCompose") or {}).get("value")]
print("PROBE oberts", [l["slug"] for l in lbs])
lb = next((l for l in lbs if l.get("isArena") and "beginner" in l["slug"]), None) or next((l for l in lbs if "all_star" in l["slug"]), lbs[0])
print("PROBE lb", lb["slug"])
pct = {}
for lo in (9000, 8000, 7000, 6000, 5000, 4000, 3000, 2000, 1000, 0):
    rng = {"min": lo} if lo == 9000 else {"min": lo, "max": lo + 999}
    for n in sl.bench(lb["slug"], rng):
        pct.setdefault(n["anyCard"]["slug"], lo // 100)
for n in sl.bench(lb["slug"]):
    p = n["anyPlayer"]; nm = (p["displayName"] + " " + p["slug"]).lower()
    if any(x in nm for x in NAMES):
        g = (n.get("eligiblePlayerGameScores") or [{}])[0] or {}
        gm = g.get("anyGame") or {}
        print("PROBE", p["displayName"], (p.get("activeClub") or {}).get("name"), n["anyCard"]["rarityTyped"], n.get("position"),
              "grade", (g.get("projection") or {}).get("grade"), "proj", (g.get("projection") or {}).get("score"),
              "pct", pct.get(n["anyCard"]["slug"]), "avg10", n.get("avg10"), gm.get("date"),
              (gm.get("homeTeam") or {}).get("name"), "-", (gm.get("awayTeam") or {}).get("name"))
