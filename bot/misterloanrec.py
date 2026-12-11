"""Recomanació de cessions per a l'alineació del Mister (decisió del David, 7/11: «que el bot em recomani què fitxar de
cessions perquè li vagi bé per fer l'alineació»). Només lectura: no demana cap cessió (les fa el David).

Mira els cedibles dels altres mànagers (misterclause.main, loan_only), els afegeix a la plantilla i prova totes les
combinacions de fins a MAX["M"] migcampistes, MAX["D"] defenses i MAX["F"] davanters (el que el David pot aconseguir)
amb el mateix motor de l'alineació (misterlineup.best_lineup: franges de %, PS i norma de rivals). Es queda la
combinació amb més punts esperats (PS × % dels onze) i, a igualtat, la de menys cessions; només recomana els que
entrarien a l'onze.
Ús: python -m bot.misterloanrec [Quique] [M=3] [D=1] [F=0] [--send]
"""
import itertools
import sys

from playwright.sync_api import sync_playwright

from bot.mister import login, new_context as mister_context
from bot.misterlineup import best_lineup, match_keys
from bot.misterplan import LEAGUES
from bot.mistermarket import league_data
from bot.notify import telegram
from bot.web import login_sorareinside, new_context, save_session

PN = {1: "G", 2: "D", 3: "M", 4: "F"}
LBL = {"G": "POR", "D": "DEF", "M": "MIG", "F": "DAV"}


def expected(pick):
    return sum(((q.get("si") or {}).get("ps") or 0) * (q.get("pct") or 0) / 100 for q in pick)


def evaluate(squad):
    res = best_lineup(squad)
    if not res:
        return None
    tac, pick, cap = res
    # rivals amb la norma estricta (cap jugador amb un de l'equip rival): un onze que només surt relaxant-la va després
    riv = sum(1 for a, b in itertools.combinations(pick, 2) if a.get("match") and a["match"] == b.get("match") and a.get("side") != b.get("side"))
    return (len(pick), -riv, -sum(1 for q in pick if q.get("rule_skip")), round(expected(pick), 1)), tac, pick, cap


def ff_plain(x):
    import unicodedata
    return unicodedata.normalize("NFKD", x or "").encode("ascii", "ignore").decode().lower().strip()


def run(name="Quique", maxn=None, send=False, skip=()):
    from bot.misterclause import main as scan
    maxn = maxn or {"M": 3, "D": 1, "F": 0}
    loans = scan(name, "TOT", 60, loan_only=True, maxpct=100, send=False)
    report, cache = [], {}
    with sync_playwright() as p:
        b = p.chromium.launch()
        sctx = new_context(b, "sorareinside"); spg = sctx.new_page(); login_sorareinside(spg); save_session(sctx, "sorareinside")
        pg = mister_context(b).new_page()
        login(pg)
        for n, cid, (country, league), minimum in LEAGUES:
            if n != name:
                continue
            bal, squad, market, have, cap = league_data(b, pg, spg, cid, country, league, report, cache)
            sid = cache.get("sid:" + league)
            slots_ = (cap or 20) - (have or len(squad))  # places lliures a la plantilla (màx. 20; el David, 7/11: amb 17 només 3)
        b.close()
    # (20/11, el David) sense límit per posició: com a molt tantes cessions com places lliures a la plantilla
    N = max(0, slots_)
    have = {q["pid"] for q in squad}
    cands = []
    for c in loans:
        P = PN.get(c.get("P"))
        if not P or c["pid"] in have or not c.get("si_e") or c.get("pct") is None:
            continue
        if any(ff_plain(c["name"]) == ff_plain(x) for x in skip):  # (11/12) «--sense=Jon Balda»: ja no s'hi és a temps
            continue
        cands.append({"pid": c["pid"], "name": c["name"], "short": f"{c['name']} (cessió de {c['owner']})", "P": P, "pct": c["pct"],
                      "si": c["si_e"], "onsale": False, "loaned": False, "team": c.get("team"), "owner": c["owner"], "loan": c.get("loan"), "new": True})
    allq = squad + cands
    match_keys(allq, sid)
    order = (sid or {}).get("_order", [])
    for q in allq:  # el costat del partit, el mateix per a tots: l'equip de SorareInside
        k = str(((q.get("si") or {}).get("key")) or "")
        if k in order:
            q["side"] = k
    base = evaluate(squad) or ((0, 0, 0, 0.0), "-", [], None)
    print("::notice title=onze d'ara::" + base[1] + ": " + ", ".join(q["name"] for q in base[2]) + f" · {base[0]}")
    # cerca voraç: a cada pas s'afegeix la cessió que més millora l'onze (més jugadors, menys rivals, més punts esperats)
    pool = sorted(cands, key=lambda c: -((c["si"].get("ps") or 0) * c["pct"]))[:30]
    best = (base[0], 0), base, ()
    add = []
    while len(add) < N:
        top = None
        for c in pool:
            if c in add:
                continue
            r = evaluate(squad + add + [c])
            if not r or c not in r[2]:
                continue
            key = (r[0], -(len(add) + 1))
            if top is None or key > top[0]:
                top = (key, r, c)
        if not top or top[0][0] <= best[0][0]:
            break
        add.append(top[2])
        best = top[0], top[1], tuple(add)
    maxn = {"N": N}
    (_, (bkey, tac, pick, capn), add) = best[0], best[1], best[2]
    o = {"G": 0, "D": 1, "M": 2, "F": 3}
    fmt = lambda q: f"{q['short'] if not q.get('new') else q['name']}{' ©' if q is capn else ''} ({q.get('xpct') if q.get('xpct') is not None else '?'}%/{q.get('xps') if q.get('xps') is not None else '-'})"
    lines = [f"🔁 {name} · demana la cessió d'aquests jugadors (tens {N} places lliures a la plantilla):"]
    if not add:
        lines.append("Cap cessió millora l'onze d'ara." + (f" ({len(cands)} cedibles mirats)" if cands else " No hi ha cedibles amb dades de SorareInside."))
    else:
        for q in sorted(add, key=lambda q: o[q["P"]]):
            ps = q["si"].get("ps")
            lines.append(f"• {LBL[q['P']]} {q['name']} ({q['team']}) · {q['pct']}% · PS {('≈' if q['si'].get('ps_est') else '') + str(ps) if ps is not None else '-'} · de {q['owner']}")
        lines.append(f"Punts esperats de l'onze: {base[0][3]} → {bkey[3]} (+{bkey[3] - base[0][3]:.1f})"
                     + (f" · onze complet ({bkey[0]} jugadors; ara {base[0][0]})" if bkey[0] > base[0][0] else ""))
    lines.append(f"Onze ({tac}): " + ", ".join(fmt(q) for q in sorted(pick, key=lambda q: o[q["P"]])))
    if add:
        lines.append("El bot no les pot demanar: les demanes tu. Quan els tinguis, l'alineació els tindrà en compte.")
    msg = "\n".join(lines)
    print("::notice title=cessions recomanades::" + msg.replace("\n", " ¶ "))
    print("::notice title=cedibles mirats::" + ", ".join(f"{c['name']} {LBL[c['P']]} {c['pct']}%/{c['si'].get('ps')}" for c in cands)[:3000])
    if send:
        telegram(msg)
    return msg


if __name__ == "__main__":
    a = [x for x in sys.argv[1:] if not x.startswith("--")]
    sk = [x.split("=", 1)[1] for x in sys.argv[1:] if x.startswith("--sense=")]
    nm = next((x for x in a if "=" not in x), "Quique")
    mx = {"M": 3, "D": 1, "F": 0}
    for x in a:
        if "=" in x:
            k, v = x.split("=")
            mx[k.upper()] = int(v)
    run(nm, mx, send="--send" in sys.argv, skip=sk)
