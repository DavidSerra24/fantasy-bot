"""Prova (16/12): regles de Jersey Lovers («Limited +», special-weekly-division-1) i banc."""
import json
from bot.sorare import gql, token
from bot import sorarelineup as sl
SLUG = "football-18-22-dec-2026-special-weekly-division-1"
Q = """query { so5 { so5Leaderboard(slug: "%s") { %s } } }"""
ok = []
for f in ("averageScores", "averageScores { __typename }", "sameActiveClub", "sameActiveClub { __typename }", "seasons { name startYear }",
          "competitions { slug displayName }", "leagues { slug displayName }", "nationalities { code }", "cardEditionsCount",
          "cardEditionsCount { __typename }", "minimumPlayersAverageScore", "sameNationality", "playerHeight", "playerHeight { __typename }",
          "serialNumber", "captain", "rarities"):
    try:
        d = gql(Q % (SLUG, "rules { %s }" % f), token=token())
        print("OK", f, json.dumps(d, ensure_ascii=False)[:1500])
    except Exception as e:
        print("HINT", f, str(e)[60:400])
for e in ("format { title }", "canCompose { value }", "mainRarityType", "so5LeaderboardType"):
    try: print("LB", e, json.dumps(gql(Q % (SLUG, e), token=token()), ensure_ascii=False)[:400])
    except Exception as x: print("ERR", e, str(x)[:200])
b = sl.bench(SLUG) + sl.bench(SLUG, None, ["Goalkeeper"])
print("BENCH", len(b))
def first(pos, n, used):
    out = []
    for c in b:
        if c.get("position") == pos and c["anyPlayer"]["slug"] not in used and c["anyCard"]["rarityTyped"] == "limited":
            out.append(c); used.add(c["anyPlayer"]["slug"])
            if len(out) == n: break
    return out
for f in ("averageScores { cap }", "averageScores { value }", "averageScores { max }", "averageScores { limit }", "averageScores { sum }",
          "minimumPlayersAverageScore { min max }", "minimumPlayersAverageScore { min }", "sameActiveClub { min max }"):
    try: print("OK", f, json.dumps(gql(Q % (SLUG, "rules { %s }" % f), token=token()), ensure_ascii=False)[:500])
    except Exception as e: print("HINT", f, str(e)[60:300])
for n, poss in ((7, ["Goalkeeper", "Defender", "Defender", "Midfielder", "Midfielder", "Forward", "Midfielder"]), (5, ["Goalkeeper", "Defender", "Midfielder", "Forward", "Midfielder"])):
    used = set(); pick = []
    for pos in poss:
        pick += first(pos, 1, used)
    a = [{"cardSlug": c["anyCard"]["slug"], "captain": i == 1, "index": i} for i, c in enumerate(pick)]
    try:
        d = gql(sl.PREVIEW, {"slug": SLUG, "a": a}, token=token())["so5"]["so5Leaderboard"]["previewSo5Lineup"]
        print("PREV", n, [c["anyPlayer"]["displayName"] for c in pick], json.dumps(d, ensure_ascii=False)[:2500])
    except Exception as e:
        print("PREVERR", n, str(e)[:500])
