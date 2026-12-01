"""Diagnosi (1/12): estructura de LiveScore."""
import json, requests
H = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/129.0 Safari/537.36"}
B = "https://prod-cdn-public-api.livescore.com/v1/api/app"
for day in ("20261129", "20261201", "20261202"):
    r = requests.get(f"{B}/date/soccer/{day}/0?MD=1", headers=H, timeout=20).json()
    for st in r.get("Stages", []):
        if st.get("Ccd") in ("spain", "england", "italy", "germany", "france", "paraguay", "argentina") or "champ" in (st.get("Ccd") or "") or "europa" in (st.get("Ccd") or "") or st.get("Cnm") in ("Champions League", "Europa League", "Conference League"):
            evs = st.get("Events", [])
            print("STG", day, st.get("Ccd"), "|", st.get("Cnm"), "|", st.get("Snm"), "|", st.get("CompN"), "|", st.get("Scd"), len(evs), flush=True)
            for ev in evs[:3]:
                print("   EV", ev.get("Eid"), ev.get("Esd"), ev.get("Eps"), ev["T1"][0].get("Nm"), ev["T1"][0].get("ID"), "-", ev["T2"][0].get("Nm"), ev.get("Tr1"), ev.get("Tr2"), ev.get("Trp1"), {k: v for k, v in ev.items() if k not in ("T1", "T2", "Pids", "Media", "Stg")}, flush=True)
lu = requests.get(f"{B}/lineups/soccer/1920988?MD=1", headers=H, timeout=20).json()
print("LUKEYS", list(lu.keys()))
for t in lu.get("Lu", []):
    print("TEAM", {k: v for k, v in t.items() if k != "Ps"}, len(t.get("Ps", [])))
    for p in t.get("Ps", []):
        print("  P", json.dumps(p, ensure_ascii=False)[:250])
for u in [f"{B}/team/4164/0/squad?MD=1", f"{B}/team/4164/squad?MD=1", "https://prod-cdn-team-api.livescore.com/v1/api/app/team/4164/details?MD=1"]:
    r = requests.get(u, headers=H, timeout=20)
    print("SQ", u, r.status_code, r.text[:400].replace("\n", " "))
