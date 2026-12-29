"""(29/12) Punts de la simulació All Star Limited GW742 (Hogarth) i classificació de la competició."""
import json
from bot.sorare import gql, token
tk = token()
sim = json.load(open("config/sim_allstar_gw742.json"))
F = """query($s: String!) { anyPlayer(slug: $s) { displayName ... on Player { allPlayerGameScores(first: 5) { nodes { score
  anyGame { date statusTyped homeTeam { name } awayTeam { name } }
  ... on PlayerGameScore { anyPlayerGameStats { ... on PlayerGameStats { minsPlayed } } } } } } } }"""
for i, lu in enumerate([], 1):
    for p in lu:
        try:
            d = gql(F, {"s": p["player"]}, token=tk)["anyPlayer"]
            ns = [n for n in d["allPlayerGameScores"]["nodes"] if "2026-12-26" <= n["anyGame"]["date"][:10] <= "2026-12-30"]
            print("PROBE", i, p["pos"], p["name"], "C" if p["cap"] else "", [(n["anyGame"]["date"][5:16], n["anyGame"]["statusTyped"], n["score"],
                  (n.get("anyPlayerGameStats") or {}).get("minsPlayed")) for n in ns])
        except Exception as e:
            print("PROBE", i, p["name"], "ERR", str(e)[:150])
import base64
q0 = """query($s: String!, $a: String) { so5 { so5Leaderboard(slug: $s) { so5RankingsPaginated(after: $a) { pageInfo { endCursor } nodes { ranking score } } } } }"""
r = gql(q0, {"s": sim["lb"], "a": None}, token=tk)["so5"]["so5Leaderboard"]["so5RankingsPaginated"]
c = r["pageInfo"]["endCursor"]
print("PROBE cursor", c, base64.b64decode(c + "==").decode(errors="replace"))
dec = base64.b64decode(c + "==").decode(errors="replace")
import re
for rank in (100, 250, 500, 1000, 2000, 3000, 5000, 8000, 10000):
    cur = base64.b64encode(re.sub(r"\d+", str(rank - 1), dec, count=1).encode()).decode()
    try:
        rr = gql(q0, {"s": sim["lb"], "a": cur}, token=tk)["so5"]["so5Leaderboard"]["so5RankingsPaginated"]["nodes"]
        print("PROBE rank", rank, rr[:1])
    except Exception as e:
        print("PROBE rank ERR", rank, str(e)[:200])
for q in ["""query($s: String!) { so5 { so5Leaderboard(slug: $s) { rewardsConfig { __typename } } } }"""]:
    try:
        print("PROBE RC", json.dumps(gql(q, {"s": sim["lb"]}, token=tk))[:800])
    except Exception as e:
        print("PROBE RC ERR", str(e)[:300])
