"""Prova (5/12): estadístiques dels picks de les missions (pick_stats) i imatge, sense enviar."""
import datetime as dt
from bot import soraremissions as sm
from bot.sorare import gql, token
from bot.digest import _ok
now = dt.datetime.now(dt.timezone.utc)
blocks = []
for pri, rarity, t in sm.list_tasks([]):
    tk = gql(sm.TASK, {"id": t["id"].split(":")[-1]}, token=token())["currentUser"]["task"]
    pl = []
    for a in (tk or {}).get("taskAppearances") or []:
        if a and a.get("game") and dt.datetime.fromisoformat(a["game"]["date"].replace("Z", "+00:00")) < now - dt.timedelta(hours=2):
            b = sm.pick_stats(t["sport"], tk, a)
            pl.append({"name": a["anyPlayer"]["displayName"], "pic": (a.get("anyCard") or {}).get("pictureUrl"), "ok": _ok(a.get("status")), "badge": b, "status": a.get("status")})
            print("PROBE", t["sport"], tk.get("title"), [x.get("name") for x in tk.get("decisiveStats") or []], a["anyPlayer"]["displayName"], a.get("status"), "→", b)
    if pl:
        blocks.append({"kind": "mission", "title": tk.get("title"), "tag": rarity, "won": True, "desc": tk.get("description") or "", "players": pl})
from bot.tgimg import render_digest
png = render_digest("🎁 Missions reclamades (prova)", blocks[:4])
print("PROBE imatge", len(png), "bytes")
