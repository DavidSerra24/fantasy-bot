"""Consulta: % de titularitat i punts projectats (SorareInside) d'una llista de jugadors.

Ús: python -m bot.consulta --lliga laliga2 --jugadors "Matos, Alemañ, Tomeo"
Ordre (com el Mister): per % de titularitat (de més a menys) i, dins de cada %, per punts projectats.
Els jugadors sense punts van al final del seu grup; els que no surten a l'onze previst, al final de tot.
"""
import argparse
import datetime as dt

from playwright.sync_api import sync_playwright

from bot import si
from bot.ff import name_score, norm
from bot.notify import telegram
from bot.web import login_sorareinside, new_context, save_session

LEAGUES = {"laliga": ("Spain", "Primera División"), "laliga2": ("Spain", "Segunda División"),
           "premier-league": ("England", "Premier League"), "serie-a": ("Italy", "Serie A"),
           "champions": ("Europe", "UEFA Champions League"), "europa-league": ("Europe", "UEFA Europa League")}


def find(data, q):
    best, bs = None, 0
    for t in data.get("_order", []):
        rows = data.get(t)
        if not isinstance(rows, list):
            continue
        for r in rows:
            for p in r:
                sc = name_score(q, p["name"])
                if sc > bs:
                    best, bs = {**p, "team": t, "starter": True}, sc
                for sub in p.get("subs") or []:
                    sc2 = name_score(q, sub.get("name") or "")
                    if sc2 > bs:
                        best, bs = {"name": sub["name"], "pct": sub.get("pct"), "ps": None, "team": t, "starter": False}, sc2
    return best if bs >= 60 else None


def team_dump(data, q, league):
    t = max(data.get("_order", []), key=lambda x: name_score(q, x), default=None)
    if not t or name_score(q, t) < 60:
        print(f"::error::no trobo l'equip {q}")
        return
    st, sub = [], []
    for r in data.get(t) if isinstance(data.get(t), list) else []:
        for p in r:
            st.append(p)
            for x in p.get("subs") or []:
                sub.append({**x, "for": p["name"]})
    st.sort(key=lambda p: (-(p.get("pct") or 0), p.get("ps") is None, -(p.get("ps") or 0)))
    lines = [f"📋 {t} · {league} ({data.get('_gw')}) — titulars previstos (% · PS)"]
    lines += [f"{p.get('pct') if p.get('pct') is not None else '-'}% · {p.get('ps') if p.get('ps') is not None else '-'} · {p['name']}" for p in st]
    if sub:
        lines.append("Suplents llistats: " + "; ".join(f"{x.get('name')} {x.get('pct') if x.get('pct') is not None else '-'}% (per {x['for']})" for x in sub))
    for k, lab in (("_bench", "Bench"), ("_dnp", "DNP")):
        v = (data.get(k) or {}).get(t) or []
        if v:
            lines.append(lab + ": " + ", ".join(x if isinstance(x, str) else str(x.get("name", x)) for x in v))
    for l in lines:
        print(l)
        print("::notice title=c::" + l)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--lliga", default="laliga2")
    ap.add_argument("--jugadors", default="")
    ap.add_argument("--equip", default="", help="(6/12) tots els jugadors d'un equip (titulars, suplents, Bench i DNP)")
    ap.add_argument("--dia", default=None, help="AAAA-MM-DD (per defecte, avui)")
    a = ap.parse_args()
    names = [x.strip() for x in a.jugadors.replace("\n", ",").split(",") if x.strip()]
    day = dt.date.fromisoformat(a.dia) if a.dia else dt.date.today()
    with sync_playwright() as p:
        b = p.chromium.launch()
        ctx = new_context(b, "sorareinside")
        pg = ctx.new_page()
        login_sorareinside(pg)
        save_session(ctx, "sorareinside")
        country, league = LEAGUES[a.lliga]
        data = si.extract_league(pg, country, league, day)
        b.close()
    if a.equip:
        return team_dump(data, a.equip, league)
    rows = []
    for n in names:
        f = find(data, n)
        if f:
            rows.append((n, f))
        else:
            rows.append((n, None))
    found = [(n, f) for n, f in rows if f]
    missing = [n for n, f in rows if not f]
    found.sort(key=lambda x: (-(x[1]["pct"] or 0), x[1]["ps"] is None, -(x[1]["ps"] or 0)))
    lines = [f"📋 {league} ({data.get('_gw')}) — % titular · punts projectats"]
    for n, f in found:
        tag = "" if f["starter"] else " (suplent a l'onze previst)"
        lines.append(f"{f['pct'] if f['pct'] is not None else '-'}% · {f['ps'] if f['ps'] is not None else '-'} · {f['name']} ({f['team']}){tag}")
    if missing:
        lines.append("❓ Sense dades a SorareInside: " + ", ".join(missing))
    msg = "\n".join(lines)
    print(msg)
    for l in lines:
        print("::notice title=c::" + l)
    telegram(msg)


if __name__ == "__main__":
    main()
