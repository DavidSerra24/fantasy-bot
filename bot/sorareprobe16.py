from bot.sorare import gql, token
base = """query { anyPlayer(slug: "shai-gilgeous-alexander") { displayName ... on NBAPlayer { activeInjuries { status kind } activeClub { slug upcomingGames(first: 1) { id date %s } } } } }"""
for f in ["", "... on NBAGame { id }", "... on NBAGame { homeTeam { slug } }", "... on NBAGame { lineups { id } }",
          "... on NBAGame { homeStartingLineup { slug } }", "... on NBAGame { startingLineup { slug } }",
          "... on NBAGame { homeFormation { startingLineup { slug } } }", "... on NBAGame { lineupsConfirmed }",
          "... on NBAGame { playerGameStats { isStarter } }", "... on NBAGame { anyPlayerGameStats { ... on PlayerGameStatsBasketball { isStarter } } }",
          "... on NBAGame { playerGameScores { anyPlayerGameStats { ... on PlayerGameStatsBasketball { gameStarted } } } }"]:
    try:
        print("PROBE", f, "=>", str(gql(base % f, token=token()))[:500])
    except Exception as e:
        print("PROBE ERR", f, "=>", str(e)[:300])
for q in ["""query { anyPlayer(slug: "shai-gilgeous-alexander") { ... on NBAPlayer { anyFutureGameStats(first: 1) { ... on PlayerGameStatsBasketball { isStarter } } } } }""",
          """query { anyPlayer(slug: "shai-gilgeous-alexander") { ... on NBAPlayer { anyFutureGameStats(first: 1) { ... on PlayerGameStatsBasketball { starter } } } } }""",
          """query { anyPlayer(slug: "shai-gilgeous-alexander") { ... on NBAPlayer { anyFutureGameStats(first: 1) { ... on PlayerGameStatsBasketball { gameStarted projectedPoints } } } } }""",
          """query { anyPlayer(slug: "shai-gilgeous-alexander") { ... on NBAPlayer { activeInjuries { status kind expectedEndDate } } } }"""]:
    try:
        print("PROBE", q[60:140], "=>", str(gql(q, token=token()))[:500])
    except Exception as e:
        print("PROBE ERR", q[60:140], "=>", str(e)[:300])
