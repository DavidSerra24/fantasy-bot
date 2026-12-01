"""Diagnosi (1/12): quins davanters del joc de la Copa surten titulars als onzes oficials de FotMob."""
import datetime as dt, requests, sys
from bot import fotmob as fm

NAMES = sys.argv[1:] or ["Ponce", "Etta Eyong", "Parrott", "Alemão", "Iñaki Williams", "Adama Traoré", "Pépé", "Peque",
                         "Mayoral", "Hugo Duro", "Raúl García", "Miguel", "Arana", "Iglesias", "Chupete", "Musuayi"]
now = dt.datetime.now(dt.timezone.utc)
for d in (now, now + dt.timedelta(days=1), now + dt.timedelta(days=2)):
    for m in fm.matches(d):
        pass
seen = set()
for d in (now, now + dt.timedelta(days=1), now + dt.timedelta(days=2)):
    k = d.strftime("%Y%m%d")
    js = requests.get(f"https://www.fotmob.com/api/data/matches?date={k}", headers=fm.H, timeout=20).json()
    for lg in js.get("leagues", []):
        if "copa del rey" not in (lg.get("name") or "").lower():
            continue
        for m in lg.get("matches", []):
            if m["id"] in seen:
                continue
            seen.add(m["id"])
            t = (m.get("status") or {}).get("utcTime")
            lu = requests.get(f"https://www.fotmob.com/api/data/matchDetails?matchId={m['id']}", headers=fm.H, timeout=20).json()["content"].get("lineup") or {}
            typ = (lu.get("lineupType") or "").lower()
            out = []
            for s in (lu.get("homeTeam") or {}, lu.get("awayTeam") or {}):
                st = [p["name"] for p in s.get("starters") or []]
                bench = [p["name"] for p in s.get("subs") or s.get("bench") or []]
                for n in NAMES:
                    if any(fm.same_player(n, x) for x in st):
                        out.append(f"{n}: TITULAR")
                    elif typ == "standard" and any(fm.same_player(n, x) for x in bench):
                        out.append(f"{n}: SUPLENT")
            print(f"MATCH {t} {m['home']['name']} - {m['away']['name']} [{typ}] " + " | ".join(out), flush=True)
