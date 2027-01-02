"""(2/1/2027) Competicions de la jornada UPCOMING (per trobar l'especial)."""
from bot.sorare import gql, token
from bot.sorarejersey import LBS
fx = gql(LBS, token=token())["so5"]["so5Fixture"]
print("PROBE GW", fx["gameWeek"])
for l in fx["so5Leaderboards"]:
    if l["isArena"]:
        continue
    print("PROBE", l["slug"], "|", l["displayName"], "|", (l.get("so5LeaderboardGroup") or {}).get("displayName"), "|", (l.get("format") or {}).get("title"),
          "|", l.get("mainRarityType"), "|", (l.get("canCompose") or {}).get("value"), "|", l.get("rules"))
