from bot.sorare import gql, token
from bot import sorareset as N
b = N.gql_step({"sp": "NBA", "m": "CAREER"})["currentUser"]["setBoard"]
st = b["myCurrentStep"]
Q = """query($st: String!, $after: String, $f: BenchFilterInput!) { currentUser { step(id: $st) { myFilteredBench(filters: $f, first: 100, after: $after) {
  pageInfo { hasNextPage endCursor } nodes { ... on ComposeTeamBenchCard { anyPlayer { displayName ... on NBAPlayer { activeInjuries { status kind expectedEndDate } } }
  eligiblePlayerGameScores(stepId: $st) { anyGame { date } projectedScore } } } } } } }"""
after, more = None, True
while more:
    try:
        d = gql(Q, {"st": st["id"], "after": after, "f": {"includeUsed": True}}, token=token())["currentUser"]["step"]["myFilteredBench"]
    except Exception as e:
        print("PROBE ERR", str(e)[:300]); break
    for n in d["nodes"]:
        if n and n["anyPlayer"].get("activeInjuries"):
            print("PROBE", n["anyPlayer"]["displayName"], n["anyPlayer"]["activeInjuries"], [(g["anyGame"]["date"][5:16], g["projectedScore"]) for g in n.get("eligiblePlayerGameScores") or [] if g][:2])
    more = d["pageInfo"]["hasNextPage"]; after = d["pageInfo"]["endCursor"]
