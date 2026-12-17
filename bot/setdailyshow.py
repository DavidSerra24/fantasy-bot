"""Diagnosi (17/12): state/set_daily.json i set_hold.json."""
import json
from bot.web import load_json
print("DAILY", json.dumps(load_json("set_daily.json", {}), ensure_ascii=False))
print("HOLD", json.dumps(load_json("set_hold.json", {}), ensure_ascii=False))

