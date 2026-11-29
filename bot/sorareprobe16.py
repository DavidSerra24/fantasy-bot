from bot.sorare import gql, token
for q in ("""query { anyCard(slug: "guido-rodriguez-2026-common-9ef30165-791f-4714-a6d8-dcd7abaa6b4a") { slug xp sealed activeTaskAppearances { __typename locked } } }""",
          """query { anyCard(slug: "guido-rodriguez-2026-common-9ef30165-791f-4714-a6d8-dcd7abaa6b4a") { slug walletStatus onSale: liveSingleSaleOffer { id } } }""",
          """query { anyCard(slug: "guido-rodriguez-2026-common-9ef30165-791f-4714-a6d8-dcd7abaa6b4a") { slug createdAt ... on Card { pictureUrl } } }"""):
    try:
        print("PROBE", gql(q, token=token()))
    except Exception as e:
        print("PROBE ERR", str(e)[:300])
