"""(26/12) Missions Limited: títol/descripció/estadística de l'API en anglès i en castellà, i els picks (per comparar
amb l'app: «Goles – Todos los partidos» que el bot llegia com «Assist»)."""
import requests
from bot import sorare
from bot.soraremissions import PLAY, TASK
tk = sorare.token()
ids = [t["id"] for r_ in ("limited", "rare") for t in sorare.gql(PLAY, {"r": r_, "sp": "FOOTBALL"}, token=tk)["currentUser"]["taskGroup"]["myTasks"] if t.get("id")]
for lang in ("en", "es"):
    for tid in ids:
        h = dict(sorare.UA, Authorization=f"Bearer {tk}", **{"JWT-AUD": sorare.AUD, "Accept-Language": lang})
        r = requests.post(sorare.API, json={"query": TASK, "variables": {"id": tid.split(":")[-1]}}, headers=h, timeout=30).json()
        t = ((r.get("data") or {}).get("currentUser") or {}).get("task") or {}
        print("PROBE", lang, t.get("rarity"), tid[-12:], "|", t.get("title"), "|", (t.get("description") or "")[:110], "|", t.get("decisiveActions"), t.get("decisiveStats"),
              "|", [(a["anyPlayer"]["displayName"], a.get("status")) for a in t.get("taskAppearances") or []], r.get("errors"))
