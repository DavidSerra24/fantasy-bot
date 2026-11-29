from bot.sorare import gql, token
from bot import sorarefset as F
b = F.gql_step({"m": "CAREER"})["currentUser"]["setBoard"]
st = b["myCurrentStep"]
for N in (100, 20):
    Q = """query($st: String!, $after: String, $f: BenchFilterInput!) { currentUser { step(id: $st) { myFilteredBench(filters: $f, first: %d, after: $after) {
      pageInfo { hasNextPage endCursor } nodes { ... on ComposeTeamBenchCard { anyCard { slug } anyPlayer { slug displayName } } } } } } }""" % N
    out, after, more, pages, sizes = [], None, True, 0, []
    while more and pages < 300:
        d = gql(Q, {"st": st["id"], "after": after, "f": {"includeUsed": True}}, token=token())["currentUser"]["step"]["myFilteredBench"]
        ns = [n for n in d["nodes"] if n]; out += ns; sizes.append(len(d["nodes"])); pages += 1
        more = d["pageInfo"]["hasNextPage"]; after = d["pageInfo"]["endCursor"]
    print("PROBE first", N, "pages", pages, "cards", len(out), "unique", len({n["anyCard"]["slug"] for n in out}), "sizes", sizes[:8], "guido", [n["anyPlayer"]["displayName"] for n in out if "uido" in n["anyPlayer"]["displayName"]])
