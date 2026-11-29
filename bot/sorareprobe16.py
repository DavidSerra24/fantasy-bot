from bot.sorare import gql, token
from bot import sorareset as N
for m in ("CAREER", "SQUAD"):
    b = N.gql_step({"sp": "NBA", "m": m})["currentUser"]["setBoard"]
    st = (b or {}).get("myCurrentStep") or {}
    if not st:
        print("PROBE", m, "sense pas"); continue
    out = N.bench(st["id"], used=True)
    print("PROBE", m, "banc", len(out), len({n["anyCard"]["slug"] for n in out}))
for sp in ("NBA",):
    tot = 0
    for r in ("common", "limited", "rare", "super_rare", "unique"):
        try:
            d = gql('query { currentUser { cards(first: 1, sport: %s, rarities: [%s]) { totalCount } } }' % (sp, r), token=token())
            print("PROBE", sp, r, d["currentUser"]["cards"]["totalCount"])
        except Exception as e:
            print("PROBE ERR", r, str(e)[:200])
