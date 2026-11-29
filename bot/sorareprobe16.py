from bot.sorare import gql, token
S = "guido-rodriguez-2026-common-9ef30165-791f-4714-a6d8-dcd7abaa6b4a"
for q in ("""query($s: String!) { anyCard(slug: $s) { anyPositions } }""",
          """query($s: String!) { anyCard(slug: $s) { anyPlayer { slug displayName ... on Player { activeClub { slug upcomingGames(first: 2) { id date homeTeam { slug } awayTeam { slug } } } } } } }""",
          """query($s: String!) { anyCard(slug: $s) { anyPlayer { ... on Player { activeInjuries { status } playingStatus } } } }""",
          """query { currentUser { cards(first: 3, sport: FOOTBALL, rarities: [common]) { totalCount pageInfo { hasNextPage endCursor } nodes { slug } } } }"""):
    try:
        print("PROBE", gql(q, {"s": S} if "$s" in q else None, token=token()))
    except Exception as e:
        print("PROBE ERR", str(e)[:300])
