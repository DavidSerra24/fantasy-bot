from bot.sorare import gql, token
from bot import sorarefset as F
b = F.gql_step({"m": "CAREER"})["currentUser"]["setBoard"]
st = b["myCurrentStep"]
for name, f in (("tots", {"includeUsed": True}), ("lliures", {})):
    out, after, pages, more = [], None, 0, True
    while more and pages < 60:
        d = gql(F.BENCH, {"st": st["id"], "after": after, "f": f}, token=token())["currentUser"]["step"]["myFilteredBench"]
        out += [n for n in d["nodes"] if n]; pages += 1
        more = d["pageInfo"]["hasNextPage"]; after = d["pageInfo"]["endCursor"]
    print("PROBE", name, "pages", pages, "cards", len(out), "more", more)
    for i, n in enumerate(out):
        if "guido" in n["anyPlayer"]["displayName"].lower() or "guido" in n["anyPlayer"]["slug"]:
            gs = [g["anyGame"]["date"] for g in n.get("eligiblePlayerGameScores") or [] if g and g.get("anyGame")]
            print("PROBE", name, "pos", i, n["anyPlayer"]["displayName"], n["anyCard"]["slug"], gs[:2], n.get("positions"), (n["anyPlayer"].get("activeClub") or {}).get("slug"))
