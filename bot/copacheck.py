"""Diagnosi (1/12): FotMob i onzes de la Copa."""
import datetime as dt, requests
from bot import fotmob as fm
for u in ["https://www.fotmob.com/api/data/matches?date=20261201", "https://www.fotmob.com/api/matches?date=20261201"]:
    r = requests.get(u, headers=fm.H, timeout=20)
    print("URL", u, r.status_code, r.headers.get("content-type"), r.text[:300].replace("\n", " "), flush=True)
