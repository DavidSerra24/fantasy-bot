"""Prova (3/12): bonificació (%) de les cartes al banc del Set (futbol i NBA)."""
from collections import Counter
from bot.sorare import gql, token
from bot.sorareset import gql_step
Q = """query($st: String!, $after: String) { currentUser { step(id: $st) { myFilteredBench(filters: {}, first: 100, after: $after) {
  pageInfo { hasNextPage endCursor } nodes { ... on ComposeTeamBenchCard { bonus anyCard { slug xp } anyPlayer { displayName } } } } } } }"""
for sp in ("FOOTBALL", "NBA"):
    st = gql_step({"sp": sp, "m": "CAREER"})["currentUser"]["setBoard"]["myCurrentStep"]
    out, after = [], None
    for _ in range(40):
        d = gql(Q, {"st": st["id"], "after": after}, token=token())["currentUser"]["step"]["myFilteredBench"]
        out += [n for n in d["nodes"] if n]
        if not d["pageInfo"]["hasNextPage"]:
            break
        after = d["pageInfo"]["endCursor"]
    c = Counter(round(n.get("bonus") or 0, 3) for n in out)
    print("PROBE", sp, len(out), sorted(c.items()))
    top = sorted(out, key=lambda n: -(n.get("bonus") or 0))[:8]
    print("PROBE top", sp, [(n["anyPlayer"]["displayName"], n.get("bonus"), n["anyCard"]["xp"]) for n in top])
