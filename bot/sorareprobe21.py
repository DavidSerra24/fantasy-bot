"""Prova (16/12): regles de les competicions «skin» de la jornada UPCOMING (Jersey Lovers?)."""
import json
from bot.sorare import gql, token
Q = """query { so5 { so5Fixture(sport: FOOTBALL, type: UPCOMING, eventType: CLASSIC) { gameWeek
  so5Leaderboards { slug displayName %s } } } }"""
def run(extra):
    try:
        d = gql(Q % extra, token=token())["so5"]["so5Fixture"]["so5Leaderboards"]
        for x in d:
            if "skin" in x["slug"] or "division-1" in x["slug"]:
                print("OK", extra[:40], "|", json.dumps(x, ensure_ascii=False)[:3000])
    except Exception as e:
        print("ERR", extra[:60], str(e)[:400])
for e in ("description so5LeaderboardType seasonality trainingCenter", "rules { __typename }", "displayedRules { __typename }",
          "rules { id }", "rules { __typename ... on So5Rules { __typename } }", "displayedRules { title description }",
          "rules { title description }", "so5LeaderboardGroup { slug displayName }", "iconUrl svgLogoUrl", "rarityType"):
    run(e)
