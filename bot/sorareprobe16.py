from bot.sorare import gql, token
from bot import sorarefset as F
b = F.gql_step({"m": "CAREER"})["currentUser"]["setBoard"]
st = b["myCurrentStep"]
out = F.bench(st["id"], {"includeUsed": True})
names = [n["anyPlayer"]["displayName"] for n in out]
for k in ("ngumoha", "kerkez", "mykolenko", "keane", "barry", "dibling", "guido", "dimitri", "moi g", "kamada"):
    print("PROBE", k, [x for x in names if k in x.lower()])
Q = """query { currentUser { cards(first: 50, sport: FOOTBALL, playerSlugs: ["guido-rodriguez"]) { nodes { slug rarityTyped seasonYear } } } }"""
try:
    print("PROBE cards", gql(Q, token=token()))
except Exception as e:
    print("PROBE cards ERR", str(e)[:400])
