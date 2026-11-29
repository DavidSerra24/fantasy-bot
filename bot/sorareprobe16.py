from bot.sorare import gql, token
from bot import sorarefset as F
b = F.gql_step({"m": "CAREER"})["currentUser"]["setBoard"]
st = b["myCurrentStep"]
for name, f in (("tots", {"includeUsed": True}), ("lliures", {})):
    for n in F.bench(st["id"], f):
        if "mitri" in n["anyPlayer"]["displayName"].lower():
            gs = [(g["anyGame"]["date"], (g.get("projection") or {}).get("grade")) for g in n.get("eligiblePlayerGameScores") or [] if g and g.get("anyGame")]
            print("PROBE", name, n["anyPlayer"]["displayName"], n["anyPlayer"]["slug"], n["anyCard"]["slug"], (n["anyPlayer"].get("activeClub") or {}).get("slug"), gs[:3])
            d = gql("query($s: String!) { anyCard(slug: $s) { activeTaskAppearances { __typename locked task { id } } } }", {"s": n["anyCard"]["slug"]}, token=token())
            print("PROBE ap", d)
