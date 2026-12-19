"""(19/12) Extra per a l'Arena del Girona del David: jugadors de camp de les 19:00 (Madrid) amb mitjana L10 ≤ 50,
lliures, amb % i si són titulars confirmats. Va mirant cada 2 min fins que surten els onzes (com a molt 25 min)."""
import time
import datetime as dt
from bot import sorarelineup as sl
from bot.sorare import gql, token
fx = gql(sl.FIXTURE_LIVE, token=token())["so5"]["so5Fixture"]
lb = next(l for l in fx["so5Leaderboards"] if l.get("isArena") and "beginner" in l["slug"] and (l.get("mainRarityType") or "").lower() == "limited")
busy = {a["anyCard"]["slug"] for l in (fx.get("mySo5Lineups") or []) for a in l["so5Appearances"]}
pct = {}
for lo in (9000, 8000, 7000, 6000, 5000, 4000, 3000, 2000, 1000, 0):
    rng = {"min": lo} if lo == 9000 else {"min": lo, "max": lo + 999}
    for n in sl.bench(lb["slug"], rng):
        pct.setdefault(n["anyCard"]["slug"], lo // 100)
rows, seen = [], set()
for n in sl.bench(lb["slug"]):
    c = n["anyCard"]["slug"]
    if c in busy or c in seen or (n.get("avg10") or 99) > 50:
        continue
    g = (n.get("eligiblePlayerGameScores") or [{}])[0] or {}
    gm = g.get("anyGame") or {}
    if not (gm.get("date") or "").startswith("2026-12-19T18:00"):
        continue
    seen.add(c)
    rows.append({"n": n, "gm": gm, "proj": (g.get("projection") or {}).get("score") or 0, "grade": (g.get("projection") or {}).get("grade")})
print("PROBE candidats", len(rows))
for it in range(13):
    cache, out, known = {}, [], 0
    for r in rows:
        gm = r["gm"]
        st = sl.lineup_status({"id": gm["id"], "date": gm["date"], "homeTeam": gm.get("homeTeam"), "awayTeam": gm.get("awayTeam")}, cache)
        p = r["n"]["anyPlayer"]
        s = "?" if st is None else ("TITULAR" if sl.starts(st, p.get("slug"), p["displayName"]) else "no")
        known += st is not None
        out.append((s != "TITULAR", -r["proj"], p["displayName"], r["n"].get("position"), r["grade"], r["proj"], r["n"].get("avg10"),
                    pct.get(r["n"]["anyCard"]["slug"]), s, (gm.get("homeTeam") or {}).get("name"), (gm.get("awayTeam") or {}).get("name")))
    print("PROBE", dt.datetime.now(dt.timezone.utc).strftime("%H:%M"), f"onzes coneguts {known}/{len(rows)}")
    for o in sorted(out):
        print("PROBE", *o[2:])
    if rows and known == len(rows):
        break
    time.sleep(120)
