"""Repte «Anhelos Regionales 2» de futbolfantasy.com (el David, 2/1/2027: «el joc especial de LaLiga» i «D'acord» a fer-lo
sol i repartir per comunitats). Cada episodi (un per jornada, 8 en total, targeta «Retos · J…»): 11 jugadors espanyols de
Primera o Segona, sense tàctica. Els punts de cada jugador sumen per a la comunitat on va néixer; cal arribar a uns
mínims a cada comunitat al llarg dels 8 episodis.

Com tria: candidats de SorareInside (LaLiga amb el % de futbolfantasy.com ≥70%, LaLiga 2 ≥80%) que surten al selector del
repte (només hi surten els espanyols), ordenats per PS + una bonificació si la seva comunitat encara necessita jugadors
(objectiu de jugadors per comunitat segons el mínim: 20 punts → 4, 10 → 2, La Rioja 1, Ceuta/Melilla 1), sense rivals.
La comunitat surt de la fitxa del jugador («Región …», state/ff_regions.json). Els onzes de cada episodi es desen a
state/ff_reto.json. Ús: python -m bot.ffreto [--go] [--final]"""
import re
import sys
import unicodedata
import datetime as dt

from playwright.sync_api import sync_playwright

from bot import ff, si
from bot.web import login_futbolfantasy, login_sorareinside, new_context, inject, load_json, save_json

TARGET = {**{r: 4 for r in ("Andalucía", "Islas Baleares", "Canarias", "Castilla y León", "Cataluña", "Comunidad Valenciana",
                            "Galicia", "Comunidad de Madrid", "Comunidad Foral de Navarra", "País Vasco", "Región de Murcia")},
          **{r: 2 for r in ("Aragón", "Principado de Asturias", "Cantabria", "Castilla-La Mancha", "Extremadura")},
          "La Rioja": 1, "Ceuta": 1, "Melilla": 1}
SEED1 = ["Joan Garcia", "Marc Cucurella", "Marc Bartra", "Alejandro Francés", "Marcos Llorente", "Pau Cubarsí",
         "Alberto Moleiro", "Pablo Barrios", "Iván Jaime", "Nico Williams", "Lamine Yamal"]  # episodi I (2/1/2027), fet a mà
ROMAN = {"I": 1, "II": 2, "III": 3, "IV": 4, "V": 5, "VI": 6, "VII": 7, "VIII": 8, "IX": 9, "X": 10}


def slugify(s):
    s = unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", "-", s).strip("-")


def region_of(pg, names, cache):
    for n in names:
        if n in cache:
            return cache[n]
    for n in names:
        try:
            pg.goto(f"https://www.futbolfantasy.com/jugadores/{slugify(n)}", wait_until="domcontentloaded", timeout=30000)
            pg.wait_for_timeout(1200)
            m = re.search(r"Región\s+(.+?)\s+Nacionalidad", re.sub(r"\s+", " ", pg.inner_text("body")))
            if m:
                for k in names:
                    cache[k] = m.group(1).strip()
                return cache[names[0]]
        except Exception:
            pass
    return ""


def find_card(cards):
    return next((c for c in cards if (c.get("label") or "").startswith("Retos ·")), None)


def run(go=False, final=False):
    rep = []
    with sync_playwright() as p:
        b = p.chromium.launch()
        pg = new_context(b, "futbolfantasy").new_page()
        login_futbolfantasy(pg)
        cs = ff.cards(pg)
        card = find_card(cs)
        if not card or card.get("hours") is None or card["hours"] <= 0:
            return ["cap repte obert"]
        jid = card["id"]
        txt = pg.evaluate("(id) => document.getElementById('juego-' + id).innerText.replace(/\\s+/g,' ')", jid)
        m = re.search(r"Episodio\s+([IVX]+)\s+de\s+([IVX]+)", txt)
        ep, tot = (ROMAN.get(m.group(1), 1), ROMAN.get(m.group(2), 8)) if m else (1, 8)
        st = load_json("ff_reto.json", {})
        st.update({"id": jid, "end": card["end"]})
        save_json("ff_reto.json", st)
        if not final and card["hours"] > 30:
            return [f"Repte episodi {ep}: tanca d'aquí a {card['hours']:.0f} h, encara no"]
        if "1" not in (st.get("eps") or {}):
            regs0 = load_json("ff_regions.json", {})
            st.setdefault("eps", {})["1"] = [{"name": n, "reg": region_of(pg, [n], regs0), "team": ""} for n in SEED1]
            save_json("ff_regions.json", regs0)
            save_json("ff_reto.json", st)
        if card["empty"] == 0 and not final:
            return [f"Repte episodi {ep}: ja està ple (la revisió final es fa abans de tancar)"]
        spg = new_context(b, "sorareinside").new_page()
        login_sorareinside(spg)
        end = dt.datetime.strptime(card["end"], "%Y-%m-%d %H:%M:%S").replace(tzinfo=ff.MADRID)
        cands = []
        for slug in ("laliga", "laliga2"):
            label, _, (country, league) = next(c for c in ff.COMPS if c[1] == slug)
            sidata = si.extract_league(spg, country, league, end.date(), use_cache=False)
            if slug == "laliga2":  # (2/1/2027, el David: «com al Mister») jugadors de Segona sense PS: PS estimat (≈)
                try:
                    from bot import psest
                    sidata = psest.fill(sidata, source="ff", comp=slug)
                except Exception as e:
                    print("::warning title=repte::PS estimat " + str(e)[:120])
            official = ff.official_lineups(slug, end, sidata) if final else {}
            ffp = None
            if slug == "laliga":
                try:
                    from bot.sources import ff_probs
                    ffp = ff_probs(pg)
                except Exception as e:
                    print("::warning title=repte::ff_probs " + str(e)[:120])
            cc = ff.candidates(sidata, official, ffp)
            cands += cc
        cands.sort(key=lambda c: -c["ps"])
        ff.cards(pg)
        inject(pg, "ff")
        removed = None
        if not pg.locator(f'a.fantasy-add[data-juego="{jid}"]').count():  # ple: es treu un jugador per poder obrir el selector
            sl0 = (pg.evaluate("(id) => __ff.slots(id)", jid) or [None])[0]
            if not sl0 or not go:
                return [f"Repte episodi {ep}: ple; la revisió necessita treure un jugador (només amb --go)"]
            ff.remove_slot(pg, jid, sl0["slot"])
            removed = sl0
            ff.cards(pg)
            inject(pg, "ff")
        try:
            found, _ = ff.lookup(pg, jid, cands, limit=140)
        except Exception:
            if removed:  # tornar-lo a posar
                ff.open_picker(pg, jid)
                pg.evaluate("(q) => __ff.search(q)", removed["name"])
                pg.locator(".modal.show .sel-item:visible").first.click()
            raise
        # comunitats: els 45 millors per PS (la resta, si ja se sap)
        regs = load_json("ff_regions.json", {})
        for i, c in enumerate(found):
            if i < 45 or c["ff"] in regs:
                c["reg"] = region_of(pg, [c["ff"], c["si"]], regs)
            else:
                c["reg"] = ""
        save_json("ff_regions.json", regs)
        # què falta per comunitat (episodis anteriors)
        done = {}
        for e, picks in (st.get("eps") or {}).items():
            if int(e) < ep:
                for x in picks:
                    done[x.get("reg", "")] = done.get(x.get("reg", ""), 0) + 1
        left = max(1, tot - ep + 1)
        for c in found:
            need = TARGET.get(c["reg"], 0) - done.get(c["reg"], 0)
            c["score"] = c["ps"] + (14 * min(1.0, need / left) + 4 if need > 0 else 0)
        found.sort(key=lambda c: -c["score"])
        pick, per = [], {}
        for c in found:
            if any(c["opp"] == o["team"] for o in pick) or any(o["ffid"] == c["ffid"] for o in pick):
                continue
            need = TARGET.get(c["reg"], 0) - done.get(c["reg"], 0)
            if c["reg"] and per.get(c["reg"], 0) >= max(2, need):  # no omplir una comunitat que ja té prou
                continue
            pick.append(c)
            per[c["reg"]] = per.get(c["reg"], 0) + 1
            if len(pick) == 11:
                break
        desc = ", ".join(f"{c['ff']} ({c['reg'] or '?'}, {c['ps']:.0f})" for c in pick)
        rep.append(f"🏆 Repte Anhelos Regionales 2 · episodi {ep}/{tot}{' (revisió final)' if final else ''}: {desc}")
        if len(pick) < 11:
            rep.append(f"   ⚠️ només {len(pick)} jugadors")
        if go and pick:
            ff.cards(pg)
            inject(pg, "ff")
            have = pg.evaluate("(id) => __ff.slots(id)", jid) or []
            want = {c["ffid"] for c in pick}
            for s in have:  # treure els que ja no hi han de ser
                if str(s.get("img")) not in want:
                    try:
                        ff.remove_slot(pg, jid, s["slot"])
                    except Exception as e:
                        rep.append(f"   ❗ no he pogut treure {s.get('name')}: {str(e)[:80]}")
            ff.cards(pg)
            inject(pg, "ff")
            have_ids = {str(s.get("img")) for s in pg.evaluate("(id) => __ff.slots(id)", jid) or []}
            for c in pick:
                if c["ffid"] in have_ids:
                    continue
                try:
                    ff.open_picker(pg, jid)
                    pg.evaluate("(q) => __ff.search(q)", c["ff"])
                    pg.locator(".modal.show .sel-item:visible").filter(has=pg.locator(".sel-nombre", has_text=c["ff"])).first.click()
                    pg.wait_for_timeout(1800)
                    if pg.locator(".modal.show").count():
                        ff.close_modal(pg)
                except Exception as e:
                    rep.append(f"   ❗ {c['ff']}: {str(e)[:80]}")
                    ff.close_modal(pg)
            ff.cards(pg)
            inject(pg, "ff")
            now_ = pg.evaluate("(id) => __ff.slots(id)", jid) or []
            rep.append(f"   desat: {len(now_)}/11 ({', '.join(s['name'] for s in now_)})")
            st.setdefault("eps", {})[str(ep)] = [{"name": c["ff"], "reg": c["reg"], "team": c["team"]} for c in pick]
            save_json("ff_reto.json", st)
            tot_ = {}
            for e, picks in st["eps"].items():
                for x in picks:
                    tot_[x["reg"]] = tot_.get(x["reg"], 0) + 1
            falta = [f"{r} {TARGET[r] - tot_.get(r, 0)}" for r in TARGET if TARGET[r] - tot_.get(r, 0) > 0]
            rep.append("   jugadors que encara falten per comunitat: " + (", ".join(falta) or "cap"))
    return rep


if __name__ == "__main__":
    r = run(go="--go" in sys.argv, final="--final" in sys.argv)
    print("::notice title=repte::" + " ¶ ".join(r))
