"""Prova (16/12): regles de Jersey Lovers («Limited +», special-weekly-division-1) i banc."""
import json
from bot.sorare import gql, token
from bot import sorarelineup as sl
SLUG = "football-18-22-dec-2026-special-weekly-division-1"
Q = """query { so5 { so5Leaderboard(slug: "%s") { %s } } }"""
ok = []
for f in ("rarities", "rarity", "minRarity", "allowedRarities", "averageScoreCap", "cap", "sameClubLimit", "sameClub", "captain", "positions",
          "minPlayers", "maxPlayers", "lineupSize", "seasons", "season", "inSeason", "competitions", "leagues", "nationalities", "ageMax", "ageMin",
          "maxAge", "minAge", "serialNumber", "cardEditions", "editions", "minimumSeasonCards", "teamsLimit", "sameTeamLimit", "u23Limit",
          "cardCount", "averageScore", "scoreCap", "playerCount", "requiredCards", "eligibility", "displayedRulesText", "description", "summary",
          "skins", "jersey", "cardBonus", "multipliers", "noBonus", "lineupBonus", "scarcityBonus", "tokenCount", "conditions", "displayedTypedRules"):
    try:
        d = gql(Q % (SLUG, "rules { %s }" % f), token=token())
        print("OK", f, json.dumps(d, ensure_ascii=False)[:800])
    except Exception as e:
        m = str(e)
        if "Did you mean" in m or "selections" in m or "subfields" in m:
            print("HINT", f, m[60:400])
for e in ("format { title }", "canCompose { value }", "mainRarityType", "so5LeaderboardType"):
    try: print("LB", e, json.dumps(gql(Q % (SLUG, e), token=token()), ensure_ascii=False)[:400])
    except Exception as x: print("ERR", e, str(x)[:200])
b = sl.bench(SLUG) + sl.bench(SLUG, None, ["Goalkeeper"])
print("BENCH", len(b))
for n in b[:60]:
    print("C", n["anyCard"]["slug"], n["anyCard"]["rarityTyped"], n["anyPlayer"]["displayName"], (n["anyPlayer"].get("activeClub") or {}).get("name"), n.get("position"))
