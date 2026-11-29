from bot.sorare import gql, token
d = gql("""query { anyPlayer(slug: "xavi-simons") { displayName ... on Player { activeClub { upcomingGames(first: 1) { id date } } } } }""", token=token())
print("PROBE", d)
g = d["anyPlayer"]["activeClub"]["upcomingGames"][0]["id"].split(":")[-1]
for q in ("""query($g: ID!) { anyPlayer(slug: "xavi-simons") { ... on Player { playerGameScore(gameId: $g) { projectedScore ... on PlayerGameScore { projection { grade score } } } } } }""",):
    try:
        print("PROBE", gql(q, {"g": g}, token=token()))
    except Exception as e:
        print("PROBE ERR", str(e)[:300])
