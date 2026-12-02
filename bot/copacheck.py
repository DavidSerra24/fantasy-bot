"""Diagnosi (2/12): LiveScore, onze previst o oficial?"""
import json, requests
H = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/129.0 Safari/537.36"}
B = "https://prod-cdn-public-api.livescore.com/v1/api/app"
js = requests.get(f"{B}/date/soccer/20261202/0?MD=1", headers=H, timeout=20).json()
for st in js.get("Stages", []):
    for ev in st.get("Events", []):
        if str(ev.get("Esd", "")).startswith(("2026120218", "2026120219")) and st.get("Ccd") in ("england", "spain", "italy", "germany", "france"):
            sb = requests.get(f"{B}/scoreboard/soccer/{ev['Eid']}?MD=1", headers=H, timeout=20).json()
            lu = requests.get(f"{B}/lineups/soccer/{ev['Eid']}?MD=1", headers=H, timeout=20).json()
            print("EV", ev["Esd"], ev["T1"][0]["Nm"], "-", ev["T2"][0]["Nm"], "| sb:", {k: v for k, v in sb.items() if k.lower().startswith(("lu", "lc", "pre", "conf")) or "ineup" in k},
                  "| lukeys:", {k: (v if not isinstance(v, list) else len(v)) for k, v in lu.items()},
                  "| team keys:", [{k: v for k, v in t.items() if k != "Ps"} for t in lu.get("Lu", [])], flush=True)
