"""(1/1/2027) Porters del Girona a les cartes del David (slug, raresa) per al porter reservat."""
from bot import sorarelineup as sl
from bot.sorare import gql, token
fx = gql(sl.FIXTURE, token=token())["so5"]["so5Fixture"]
arena = next(l for l in fx["so5Leaderboards"] if l["isArena"] and "beginner" in l["slug"])
for n in sl.bench(arena["slug"], None, ["Goalkeeper"]):
    p = n["anyPlayer"]
    if "girona" in ((p.get("activeClub") or {}).get("name") or "").lower():
        print("PROBE", p["displayName"], p["slug"], n["anyCard"]["rarityTyped"], n["anyCard"]["slug"][-20:])
print("PROBE RES", sl.gw_cfg(fx.get("gameWeek")).get("gk_reserve"))
