from bot.sorare import gql, token
from bot import sorarefset as F
b = F.gql_step({"m": "CAREER"})["currentUser"]["setBoard"]
st = b["myCurrentStep"]
Q = """query($st: String!, $after: String, $f: BenchFilterInput!) { currentUser { step(id: $st) { myFilteredBench(filters: $f, first: 100, after: $after) {
  pageInfo { hasNextPage endCursor } nodes { ... on ComposeTeamBenchCard { anyCard { slug } anyPlayer { slug displayName } } } } } } }"""
for k in ("query",):
    f = {"includeUsed": True, k: True if not k in ("playerName", "query", "search", "name") else "Guido"}
    try:
        out, after, more = [], None, True
        while more:
            d = gql(Q, {"st": st["id"], "after": after, "f": f}, token=token())["currentUser"]["step"]["myFilteredBench"]
            out += [n for n in d["nodes"] if n]; more = d["pageInfo"]["hasNextPage"]; after = d["pageInfo"]["endCursor"]
        print("PROBE", k, len(out), [(n["anyPlayer"]["displayName"], n["anyPlayer"]["slug"]) for n in out])
    except Exception as e:
        print("PROBE", k, "ERR", str(e)[:300])
