"""Diagnosi (5/12): per què un jugador de SorareInside no té PS estimat (Mister, LaLiga 2). Ús: python -m bot.psdiag ribes"""
import sys
from playwright.sync_api import sync_playwright
from bot.web import login_sorareinside, new_context, save_session
from bot import psest
from bot.ff import name_score, team_score
key = (sys.argv[1] if len(sys.argv) > 1 else "ribes").lower()
with sync_playwright() as p:
    b = p.chromium.launch()
    sctx = new_context(b, "sorareinside"); spg = sctx.new_page(); login_sorareinside(spg); save_session(sctx, "sorareinside")
    from bot.mistermarket import _si_next
    d = _si_next(spg, "Spain", "Segunda División")
R = psest.rosters()
print("::notice title=psdiag plantilles::" + ", ".join(sorted(R))[:2000])
for t in d.get("_order", []):
    rows = d.get(t)
    if not isinstance(rows, list):
        continue
    for r in rows:
        for pl in r:
            if key in (pl.get("name") or "").lower():
                slug = max(R, key=lambda s_: team_score(s_.replace("-", " "), t), default=None)
                cand = R.get(slug, []) if slug and team_score(slug.replace("-", " "), t) > 0 else []
                best = sorted(cand, key=lambda q: -name_score(pl["name"], q["name"]))[:3]
                print(f"::notice title=psdiag {pl['name']}::equip SI {t} → plantilla {slug} ({len(cand)} jugadors); jugador SI {pl}; "
                      f"millors: {[(q['name'], name_score(pl['name'], q['name']), q.get('avg')) for q in best]}; "
                      f"a totes: {[(q['name'], q.get('avg')) for v in R.values() for q in v if key in q['name'].lower()]}")
