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
QS = [
 """query($s: String!) { so5 { so5Leaderboard(slug: $s) { rewardsConfig { __typename ... on So5RewardConfig { ranks { __typename fromRank toRank } } } } } }""",
 """query($s: String!) { so5 { so5Leaderboard(slug: $s) { rewardsConfig { __typename ... on So5RewardConfig { ranks { __typename } } } } } }""",
 """query($s: String!) { so5 { so5Leaderboard(slug: $s) { so5Rankings(first: 3) { nodes { ranking score } } } } }""",
 """query($s: String!) { so5 { so5Leaderboard(slug: $s) { so5RankingsPaginated { totalCount nodes { ranking score } } } } }""",
 """query($s: String!) { so5 { so5Leaderboard(slug: $s) { so5LineupsPaginated(first: 3, sortType: RANKING) { nodes { so5Rankings { ranking score } } } } } }""",
]
for q in QS:
    try:
        print("PROBE LB", json.dumps(gql(q, {"s": sim["lb"]}, token=tk))[:2500])
    except Exception as e:
        print("PROBE LB ERR", str(e)[:300])
