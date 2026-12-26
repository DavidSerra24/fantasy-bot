"""(26/12) Diagnosi del banc del tauler d'equip del Set de futbol: partits i posicions, i on són les cartes."""
from collections import Counter
from bot import sorarefset as fs
for m in ("SQUAD", "CAREER"):
    st = (fs.gql_step({"m": m})["currentUser"]["setBoard"] or {}).get("myCurrentStep") or {}
    print("PROBE", m, st.get("id"), st.get("state"), st.get("level"), st.get("target"))
    if not st.get("id"):
        continue
    allb = fs.bench(st["id"], {"includeUsed": True})
    free = {n["anyCard"]["slug"] for n in fs.bench(st["id"], {})}
    c = Counter()
    for n in allb:
        gs = [g["anyGame"]["date"][:13] for g in (n.get("eligiblePlayerGameScores") or []) if g and g.get("anyGame")]
        c[(n.get("position"), gs[0] if gs else None, n["anyCard"]["slug"] in free)] += 1
    print("PROBE banc", len(allb), "lliures", len(free))
    for k, v in sorted(c.items(), key=lambda kv: str(kv[0])):
        print("PROBE", m, k, v)
    for n in allb:
        if n.get("position") == "Goalkeeper":
            gs = [g["anyGame"]["date"] for g in (n.get("eligiblePlayerGameScores") or []) if g and g.get("anyGame")]
            print("PROBE GK", m, n["anyPlayer"]["displayName"], n["anyCard"]["slug"][-12:], gs[:2], n["anyCard"]["slug"] in free)
