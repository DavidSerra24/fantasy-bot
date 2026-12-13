"""Prova (13/12): jugadors del Girona (Limited i Rare) al banc de les Arenes Beginner de la jornada en joc: punts previstos,
lletra, %, mitjana L10 i partit (per a les Arenes manuals del David)."""
from bot import sorarelineup as sl
from bot.sorare import gql, token
for q in (sl.FIXTURE_LIVE,):
    fx = gql(q, token=token())["so5"]["so5Fixture"]
    print("PROBE GW", fx["gameWeek"])
    for rar in ("limited", "rare"):
        lbs = [l for l in fx["so5Leaderboards"] if (l.get("mainRarityType") or "").lower() == rar and (l.get("canCompose") or {}).get("value")]
        lb = next((l for l in lbs if l.get("isArena") and "beginner" in l["slug"]), None)
        if not lb:
            print("PROBE", rar, "sense Arena Beginner oberta", [l["slug"] for l in lbs][:8]); continue
        pct = {}
        for lo in (9000, 8000, 7000, 6000, 5000, 4000, 3000, 2000, 1000, 0):
            rng = {"min": lo} if lo == 9000 else {"min": lo, "max": lo + 999}
            for pos in (None, ["Goalkeeper"]):
                for n in sl.bench(lb["slug"], rng, pos):
                    pct.setdefault(n["anyCard"]["slug"], lo // 100)
        rows = []
        seen = set()
        for n in sl.bench(lb["slug"]) + sl.bench(lb["slug"], None, ["Goalkeeper"]):
            p = n["anyPlayer"]
            if "girona" not in ((p.get("activeClub") or {}).get("name") or "").lower() or n["anyCard"]["slug"] in seen:
                continue
            seen.add(n["anyCard"]["slug"])
            g = (n.get("eligiblePlayerGameScores") or [{}])[0] or {}
            gm = g.get("anyGame") or {}
            rows.append(((g.get("projection") or {}).get("score") or 0, p["displayName"], n["anyCard"]["rarityTyped"], n.get("position"),
                         (g.get("projection") or {}).get("grade"), pct.get(n["anyCard"]["slug"]), n.get("avg10"), gm.get("date"),
                         (gm.get("homeTeam") or {}).get("name"), (gm.get("awayTeam") or {}).get("name")))
        print("PROBE", rar, lb["slug"], len(rows))
        for r in sorted(rows, reverse=True):
            print("PROBE", *r)
