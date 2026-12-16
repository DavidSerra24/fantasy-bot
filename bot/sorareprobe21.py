"""Prova (16/12): competicions de la jornada UPCOMING (busca «Jersey Lovers») i les seves regles."""
import json
from bot.sorare import gql, token
Q = """query { so5 { so5Fixture(sport: FOOTBALL, type: UPCOMING, eventType: CLASSIC) { slug gameWeek cutOffDate
  so5Leaderboards { id slug displayName mainRarityType isArena canCompose { value } format { title } %s } } } }"""
fx = gql(Q % "", token=token())["so5"]["so5Fixture"]
print("PROBE GW", fx["gameWeek"], fx["cutOffDate"])
for l in fx["so5Leaderboards"]:
    if not l["isArena"]:
        print("LB", l["slug"], "|", l["displayName"], "|", l["mainRarityType"], "|", l["format"]["title"], "|", (l.get("canCompose") or {}).get("value"))
for extra in ("rules { __typename }", "displayedTypedRules { __typename }", "so5LeaderboardRules { __typename }", "description", "rewardsConfig { __typename }",
              "displayedRules { __typename }", "eligibilityRules { __typename }", "so5LeaderboardType", "seasonality", "trainingCenter",
              "rarityLimits { __typename }", "lineupRules { __typename }"):
    try:
        d = gql(Q % extra, token=token())["so5"]["so5Fixture"]["so5Leaderboards"]
        print("OK", extra, json.dumps([x for x in d if "jersey" in (x["slug"] + x["displayName"]).lower()][:2])[:1500])
    except Exception as e:
        print("ERR", extra, str(e)[:300])
