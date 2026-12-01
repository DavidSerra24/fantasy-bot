"""Diagnosi (1/12): proves de bot.fotmob amb LiveScore (onzes de la Copa, aplaçats, començats, Collectibol)."""
import datetime as dt
from bot import fotmob as fm
now = dt.datetime.now(dt.timezone.utc)
NAMES = ["Ponce", "Etta Eyong", "Parrott", "Alemão", "Iñaki Williams", "Adama Traoré", "Pépé", "Peque",
         "Mayoral", "Hugo Duro", "Raúl García", "Miguel", "Arana", "Iglesias", "Chupete", "Musuayi"]
for lg in fm.day_leagues(now):
    if "copa del rey" in lg["name"].lower():
        for m in lg["matches"]:
            w = dt.datetime.fromisoformat(m["status"]["utcTime"].replace("Z", "+00:00"))
            st = fm.starters_by_team(m["home"]["name"], m["away"]["name"], w)
            print("MATCH", m["status"]["utcTime"], m["home"]["name"], "-", m["away"]["name"], m["status"].get("scoreStr"), "onze" if st else "-", flush=True)
            for t, ns in (st or {}).items():
                print("   ", t, [n for n in NAMES if any(fm.same_player(n, x) for x in ns)], flush=True)
print("APLAÇATS", fm.postponed(days=6, top=True))
print("COMENÇATS", sorted(fm.started()))
from bot import collectibol
g = collectibol.scan()
print("COLLECTIBOL", {k: (v["home"], v["away"], v["kick"]) for k, v in g.items()})
