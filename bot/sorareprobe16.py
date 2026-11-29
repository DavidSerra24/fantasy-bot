from collections import Counter
from bot.sorare import gql, token
from bot import sorarefset as F
b = F.gql_step({"m": "CAREER"})["currentUser"]["setBoard"]
st = b["myCurrentStep"]
Q = """query($st: String!, $after: String, $f: BenchFilterInput!) { currentUser { step(id: $st) { myFilteredBench(filters: $f, first: 100, after: $after) {
  pageInfo { hasNextPage endCursor } nodes { __typename } } } } }"""
c, after, more = Counter(), None, True
while more:
    d = gql(Q, {"st": st["id"], "after": after, "f": {"includeUsed": True}}, token=token())["currentUser"]["step"]["myFilteredBench"]
    c.update(str((n or {}).get("__typename")) for n in d["nodes"]); more = d["pageInfo"]["hasNextPage"]; after = d["pageInfo"]["endCursor"]
print("PROBE types", dict(c))
