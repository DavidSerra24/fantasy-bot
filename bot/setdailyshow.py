"""Diagnosi (17/12): state/set_daily.json i set_hold.json."""
import json
from bot.web import load_json
print("DAILY", json.dumps(load_json("set_daily.json", {}), ensure_ascii=False))
print("HOLD", json.dumps(load_json("set_hold.json", {}), ensure_ascii=False))

# (17/12) arreglar una vegada el dia 17/12 del futbol, lligat per error al nivell 2 ja reclamat
from bot.web import save_json
d = load_json("set_daily.json", {})
if (d.get("FOOTBALL", {}).get("2026-12-17") or {}).get("step") == "Tasks::Task:a4b64b91-a503-4f2a-a93d-26407cf1abc1":
    d["FOOTBALL"].pop("2026-12-17"); save_json("set_daily.json", d); print("FIXED 17/12")
