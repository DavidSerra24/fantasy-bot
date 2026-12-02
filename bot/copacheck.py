"""Diagnosi (2/12): fonts d'onzes oficials de l'NBA (RotoWire, ESPN)."""
import re, requests
H = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/129.0 Safari/537.36"}
r = requests.get("https://www.rotowire.com/basketball/nba-lineups.php", headers=H, timeout=30)
print("RW", r.status_code, len(r.text))
t = r.text
for m in re.finditer(r'lineup__status[^>]*>([^<]+)<', t):
    print("RW status", m.group(1).strip())
i = t.find("lineup__list")
print("RW snippet", re.sub(r"\s+", " ", t[i:i + 3000]))
s = requests.get("https://site.api.espn.com/apis/site/v2/sports/basketball/nba/scoreboard", headers=H, timeout=20).json()
ev = s["events"][0]
print("ESPN", ev["id"], ev["name"], ev["date"])
d = requests.get(f"https://site.api.espn.com/apis/site/v2/sports/basketball/nba/summary?event={ev['id']}", headers=H, timeout=20).json()
print("ESPN keys", list(d.keys()))
print("ESPN boxscore", str(d.get("boxscore"))[:600])
print("ESPN injuries", str(d.get("injuries"))[:600])
