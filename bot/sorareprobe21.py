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
for n in b[:60]:
    print("CARD", n["anyCard"]["slug"], n["anyCard"]["rarityTyped"], n["anyPlayer"]["displayName"], (n["anyPlayer"].get("activeClub") or {}).get("name"), n.get("position"))
