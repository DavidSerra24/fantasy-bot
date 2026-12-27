"""(27/12) Cartes Rare que es poden triar avui a les missions Rare (pickableGames)."""
from bot import sorare
from bot.soraremissions import PLAY, TASK
tk = sorare.token()
for t in sorare.gql(PLAY, {"r": "rare", "sp": "FOOTBALL"}, token=tk)["currentUser"]["taskGroup"]["myTasks"]:
    if not t.get("id"):
        continue
    d = sorare.gql(TASK, {"id": t["id"].split(":")[-1]}, token=tk)["currentUser"]["task"] or {}
    pg = (d.get("pickableGames") or {}).get("nodes") or []
    cards = [(c["anyPlayer"]["displayName"], c.get("rarityTyped"), n["game"]["date"][5:16]) for n in pg for c in n.get("cards") or []]
    print("PROBE", t["title"], "| partits", len(pg), "| cartes", len(cards), cards[:30])
