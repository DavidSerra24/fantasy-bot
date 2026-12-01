"""Diagnosi (1/12): quins davanters del joc de la Copa surten titulars (onzes oficials d'ESPN)."""
import datetime as dt, sys
from bot import espn, fotmob as fm

NAMES = sys.argv[1:] or ["Ponce", "Etta Eyong", "Parrott", "Alemão", "Iñaki Williams", "Adama Traoré", "Pépé", "Peque",
                         "Mayoral", "Hugo Duro", "Raúl García", "Miguel", "Arana", "Iglesias", "Chupete", "Musuayi"]
now = dt.datetime.now(dt.timezone.utc)
evs = {e["id"]: e for d in (now.date(), (now + dt.timedelta(days=2)).date()) for e in espn.events("copa", d)}
for e in sorted(evs.values(), key=lambda x: x["start"]):
    if e["start"] < now - dt.timedelta(hours=3):
        continue
    st = espn.starters("copa", e["id"])
    print(f"MATCH {e['start']:%d/%m %H:%M}Z {e['home']} - {e['away']} onze={'sí' if st else 'no'}", flush=True)
    for team, names in (st or {}).items():
        hits = [n for n in NAMES if any(fm.same_player(n, x) for x in names)]
        print(f"   {team}: {', '.join(names)}  >> {hits}", flush=True)
