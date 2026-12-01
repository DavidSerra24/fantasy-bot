"""Diagnosi (1/12): proves d'altres webs de resultats (LiveScore) per als onzes oficials."""
import json, requests
H = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/129.0 Safari/537.36"}
B = "https://prod-cdn-public-api.livescore.com/v1/api/app"
r = requests.get(f"{B}/date/soccer/20261201/1?MD=1", headers=H, timeout=20)
print("DATE", r.status_code, r.text[:200].replace("\n", " "), flush=True)
eid = None
try:
    for st in r.json().get("Stages", []):
        if "copa" in (st.get("Snm") or "").lower() or "spain" in (st.get("Cnm") or "").lower():
            for ev in st.get("Events", []):
                print("EV", st.get("Cnm"), st.get("Snm"), ev.get("Eid"), ev.get("Esd"), ev["T1"][0]["Nm"], "-", ev["T2"][0]["Nm"], flush=True)
                if "Levante" in ev["T2"][0]["Nm"]:
                    eid = ev["Eid"]
except Exception as e:
    print("ERR", e)
for u in [f"{B}/lineups/soccer/{eid}?MD=1", f"{B}/scoreboard/soccer/{eid}?MD=1"]:
    r = requests.get(u, headers=H, timeout=20)
    print("URL", u, r.status_code, r.text[:1500].replace("\n", " "), flush=True)
r = requests.get("https://www.fotmob.com/api/data/matches?date=20261201", headers=H, timeout=20)
print("FOTMOB", r.status_code, r.text[:200])
