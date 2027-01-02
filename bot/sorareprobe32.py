"""(2/1/2027) Regles de la competició especial 🏴🇫🇷."""
import json
from bot.sorare import gql, token
S = "football-5-8-jan-2027-global-england_france-england_france_skin_limited"
QS = [
 "query($s:String!){so5{so5Leaderboard(slug:$s){displayName description iconUrl}}}",
 "query($s:String!){so5{so5Leaderboard(slug:$s){rules{__typename rarities averageScores{max} sameClubLimit:captainRequired}}}}",
 "query($s:String!){so5{so5Leaderboard(slug:$s){rules{__typename rarities averageScores{max} leagues{displayName} competitions{displayName} nationalities{code} activeClubs{name}}}}}",
 "query($s:String!){so5{so5Leaderboard(slug:$s){rules{__typename rarities averageScores{max} competitions{slug displayName}}}}}",
 "query($s:String!){so5{so5Leaderboard(slug:$s){rules{__typename rarities averageScores{max} nationalities{code}}}}}",
 "query($s:String!){so5{so5Leaderboard(slug:$s){so5LeaderboardGroup{displayName description} format{title description}}}}",
 "query($s:String!){so5{so5Leaderboard(slug:$s){displayedRules:so5LeaderboardRules{__typename}}}}",
]
for q in QS:
    try:
        print("PROBE", json.dumps(gql(q, {"s": S}, token=token()), ensure_ascii=False)[:1500])
    except Exception as e:
        print("PROBE ERR", str(e)[:400])
