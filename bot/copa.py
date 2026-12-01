"""FutbolFantasy · extra «Goles en la primera ronda de la Copa del Rey» (16 places, gol = 10 punts).

Criteri (David, 27/10): de cada equip de LaLiga, el davanter amb més % de ser titular a la Copa segons les
alineacions probables de FutbolFantasy (/copa-del-rey/posibles-alineaciones). Desempat: més mitjana de punts.
Ús: python -m bot.copa [--dry] [--joc 1051]
"""
import argparse
import re

from playwright.sync_api import sync_playwright

from bot import ff
from bot.ff import FF, name_score
from bot.notify import telegram
from bot.web import inject, load_json, login_futbolfantasy, new_context, save_json, save_session

PLAYERS_JS = """(url) => [...document.querySelectorAll('[class*="jugador_"]')].map(e => {
    const a = e.querySelector('a[data-probabilidad]'); if (!a) return null;
    const name = e.querySelector('img[alt]')?.alt && e.querySelector('img[alt]').alt !== 'Más info' ? e.querySelector('img[alt]').alt
                 : e.innerText.replace(/\\s+/g, ' ').trim().replace(/^[\\d.%\\s]+/, '');
    return { name: name.replace(/^[%\\s]+/, '').trim(), url, pct: parseInt(a.getAttribute('data-probabilidad')) || 0,
             lesion: a.getAttribute('data-lesion'), media: parseFloat(a.getAttribute('data-totalpuntosfutmondostatspartido')) || 0,
             suplente: e.getAttribute('data-onceff') === 'suplente' };
}).filter(Boolean)"""


confirmed = []  # equips amb l'onze oficial ja publicat


def _slug(t):
    return re.sub(r"[^a-z]", "", ff.plain(t).lower().split()[-1]) if t else ""


def copa_players(pg, only=None):
    pg.goto(f"{FF}/copa-del-rey/posibles-alineaciones", wait_until="domcontentloaded", timeout=60000)
    pg.wait_for_timeout(3000)
    links = pg.evaluate("() => [...new Set([...document.querySelectorAll('a[href*=\"/partidos/\"]')].map(a => a.href.split('#')[0]))]")
    teams = ("espanyol", "elche", "villarreal", "rayo", "malaga", "alaves", "levante", "betis", "celta", "valencia",
             "getafe", "osasuna", "athletic", "sevilla", "racing", "deportivo")
    if only:  # (30/11) equips del «Filtro de equipos» del joc
        teams = tuple(_slug(t) for t in only)
    links = [u for u in links if u.rstrip("/").split("-")[-1] in teams]
    out, copa = [], []
    confirmed.clear()
    for url in links[:40]:
        pg.goto(url, wait_until="domcontentloaded", timeout=60000)
        pg.wait_for_timeout(2500)
        if "copa" not in pg.inner_text("body")[:600].lower():
            continue  # partit de LaLiga, no de Copa
        copa.append(url)
        if re.search(r"alineaci[oó]n (oficial|confirmada)", pg.inner_text("body")[:3000], re.I):
            confirmed.append(url.rstrip("/").split("-")[-1])
        rows = pg.evaluate(PLAYERS_JS, url)
        for i, r in enumerate(rows):
            r["idx"] = len(out) + i  # ordre a la pàgina (la Copa no té %)
        out += rows
    return copa, out


def run(dry=False, jid="1051", teams=None):
    report = []
    with sync_playwright() as p:
        b = p.chromium.launch()
        ctx = new_context(b, "futbolfantasy")
        pg = ctx.new_page()
        login_futbolfantasy(pg)
        links, players = copa_players(pg, teams)
        report.append(f"Partits llegits: {len(links)}, jugadors: {len(players)}; onzes oficials: {', '.join(confirmed) or 'cap encara'}")
        print("::notice title=links::" + " | ".join(links))
        # posició i equip de cada jugador al selector del joc
        pg.goto(f"{FF}/fantasy/activas", wait_until="domcontentloaded"); pg.wait_for_timeout(2500)
        inject(pg, "ff")
        cards0 = ff.cards(pg)
        me = next((c for c in cards0 if c["id"] == jid), None)
        look = jid
        if me and not me["empty"]:  # (1/12) joc ple: es buida sencer i es torna a omplir (el selector només surt amb places lliures)
            for _ in range(len(me["ids"]) + 2):
                cur = next((c for c in ff.cards(pg) if c["id"] == jid), None)
                if not cur or not cur["ids"]:
                    break
                try:
                    ff.remove_slot(pg, jid, sorted(cur["slots"])[0] if cur.get("slots") else None)
                except Exception as e:
                    print(f"::warning title=copa::no he pogut buidar una casella: {str(e)[:120]}")
                    break
                pg.goto(f"{FF}/fantasy/activas", wait_until="domcontentloaded"); pg.wait_for_timeout(2000)
                inject(pg, "ff")
            cards0 = ff.cards(pg)
            me = next((c for c in cards0 if c["id"] == jid), None)
            report.append(f"Buidat per refer-lo: {len(me['ids']) if me else '?'} jugadors hi queden")
        if not me or not me["empty"]:  # joc ple (revisió): es busca amb el selector d'un altre joc de LaLiga amb places lliures
            look = next((c["id"] for c in cards0 if c["empty"] and re.search(r"Trío|revulsivo|antagonista", c["label"] + c["title"], re.I)), None)
            if not look:
                raise RuntimeError("no hi ha cap joc amb places lliures per buscar jugadors")
            pg.goto(f"{FF}/fantasy/activas", wait_until="domcontentloaded"); pg.wait_for_timeout(2500)
            inject(pg, "ff")
        ff.open_picker(pg, look)
        cands = []
        for q in sorted([q for q in players if not q["suplente"] and str(q["lesion"]) in ("-1", "", "None")],
                        key=lambda q: (-q["pct"], q["idx"])):
            res = pg.evaluate("(s) => __ff.search(s)", q["name"]) or []
            if not res:
                res = pg.evaluate("(s) => __ff.search(s)", ff.plain(q["name"]).split()[-1]) or []
            res = [r for r in res if name_score(q["name"], r["n"]) >= 80]
            if len(res) == 1 and res[0]["p"] == "DEL":
                cands.append({**q, "ff": res[0]["n"], "ffid": res[0]["id"], "team": res[0]["t"]})
        ff.close_modal(pg)
        best = {}
        for c in cands:
            k = c["team"]
            if k not in best or (c["pct"], c["media"], -c["idx"]) > (best[k]["pct"], best[k]["media"], -best[k]["idx"]):
                best[k] = c
        nmax = len(me["slots"]) if me and me.get("slots") else 16
        pick = sorted(best.values(), key=lambda c: (-c["pct"], -c["media"]))[:nmax]
        # (1/12, el David: «falta posar un davanter, tria tu») si sobren places, els millors davanters que queden
        # (titulars a l'onze probable, per % i mitjana), encara que el seu equip ja en tingui un
        if len(pick) < nmax:
            got_ids = {c["ffid"] for c in pick}
            rest = sorted([c for c in cands if c["ffid"] not in got_ids], key=lambda c: (-c["pct"], -c["media"], c["idx"]))
            seen = set()
            for c in rest:
                if len(pick) >= nmax:
                    break
                if c["ffid"] in seen:
                    continue
                seen.add(c["ffid"])
                pick.append(c)
        names = ", ".join(f"{c['ff']} ({c['url'].rstrip('/').split('-')[-1]})" for c in pick)
        got = {c['url'] for c in pick}
        report.append("Sense davanter a l'onze probable: " + (", ".join(u.rstrip('/').split('-')[-1] for u in links if u not in got) or "cap"))
        report.append(f"Davanters ({len(pick)} equips): {names}")
        if dry and pick:
            card = next((c for c in ff.cards(pg) if c["id"] == jid), None)
            names = load_json("copa_pick.json", {})
            report.append("Canviaria: surten " + (", ".join(names.get(i, i) for i in card["ids"] if i not in {c["ffid"] for c in pick}) or "cap")
                          + " | entren " + (", ".join(c["ff"] for c in pick if c["ffid"] not in set(card["ids"])) or "cap"))
        if not dry and pick:
            card = next((c for c in ff.cards(pg) if c["id"] == jid), None)
            have = set(card["ids"]) if card else set()
            out_ids = [i for i in card["ids"] if i not in {c["ffid"] for c in pick}] if card else []
            todo = [c for c in pick if c["ffid"] not in have]
            names = load_json("copa_pick.json", {})
            if out_ids:  # revisió: es treuen els que ja no hi són i després s'omplen les places buides
                gone = []
                for oid in out_ids:
                    pg.goto(f"{FF}/fantasy/activas", wait_until="domcontentloaded"); pg.wait_for_timeout(2500)
                    inject(pg, "ff")
                    cur = next((c for c in ff.cards(pg) if c["id"] == jid), None)
                    if not cur or oid not in cur["ids"]:
                        continue
                    slot = sorted(cur["slots"])[cur["ids"].index(oid)]
                    try:
                        ff.remove_slot(pg, jid, slot)
                        gone.append(names.get(oid, oid))
                    except Exception as e:
                        print(f"::warning title=copa::no he pogut treure {oid}: {str(e)[:120]}")
                report.append("Surten: " + (", ".join(gone) or "cap"))
                pg.goto(f"{FF}/fantasy/activas", wait_until="domcontentloaded"); pg.wait_for_timeout(2500)
                inject(pg, "ff")
                card = next((c for c in ff.cards(pg) if c["id"] == jid), None)
                have = set(card["ids"]) if card else set()
                todo = [c for c in pick if c["ffid"] not in have]
            save_json("copa_pick.json", {c["ffid"]: c["ff"] for c in pick})
            pg.goto(f"{FF}/fantasy/activas", wait_until="domcontentloaded"); pg.wait_for_timeout(2500)
            inject(pg, "ff")
            ff.fill(pg, jid, todo)
            after = next((c for c in ff.cards(pg) if c["id"] == jid), {"ids": [], "empty": 16})
            report.append(f"{'✅' if after['empty'] == 16 - len(pick) else '⚠️'} posats: {len(after['ids'])}, buits: {after['empty']}")
        save_session(ctx, "futbolfantasy")
        b.close()
    msg = "FutbolFantasy · Copa del Rey" + (" (prova)" if dry else "") + "\n" + "\n".join(report)
    for l in report:
        print("::notice title=copa::" + l)
    telegram(msg)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry", action="store_true")
    ap.add_argument("--joc", default="1051")
    a = ap.parse_args()
    try:
        run(a.dry, a.joc)
    except Exception:
        import traceback
        print("::notice title=tb::" + traceback.format_exc().replace("\n", " | ")[-1500:])
        raise
