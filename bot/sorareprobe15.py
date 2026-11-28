from bot.sorare import gql, token
from bot import sorarelineup as S
for q in (S.FIXTURE, S.FIXTURE_LIVE):
    try:
        fx = gql(q, token=token())["so5"]["so5Fixture"]
    except Exception as e:
        print("err", e); continue
    for l in fx.get("mySo5Lineups") or []:
        lb = l["so5Leaderboard"]
        if lb.get("isArena") or (lb.get("mainRarityType") or "").lower() == "rare":
            print("ARENA", lb["displayName"], lb.get("mainRarityType"), [a["anyPlayer"]["displayName"] for a in l["so5Appearances"]])
