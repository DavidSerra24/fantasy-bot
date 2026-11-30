from bot.sorare import gql, token
for q in ("""query { anyPlayer(slug: "guido-rodriguez") { ... on Player { allPlayerGameScores(first: 1) { nodes { score anyGame { id date } ... on PlayerGameScore { projection { grade score } anyPlayerGameStats { ... on PlayerGameStats { minsPlayed gameStarted } } } } } } } }""",
          """query { anyPlayer(slug: "guido-rodriguez") { ... on Player { allPlayerGameScores(first: 1) { nodes { score anyGame { id date } ... on PlayerGameScore { projection { grade score } playerGameStats { minsPlayed gameStarted } } } } } } }"""):
    try:
        print("PROBE", gql(q, token=token()))
    except Exception as e:
        print("PROBE ERR", str(e)[:400])
