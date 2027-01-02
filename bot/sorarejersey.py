"""Jersey Lovers (el David, 16/12: «vull que sigui la primera a fer-se»): competició especial de Sorare (grup
«Jersey Lovers», format «Limited +», p. ex. GW740 `special-weekly-division-1`). Regles (llegides a l'API, 16/12):
5 jugadors (POR, DEF, MIG, DAV, Extra), cartes Limited, Rare, Super Rare o Unique de qualsevol temporada, capità, suma
de mitjanes ≤ 240 (obligatori, `rules.averageScores.max`), sense límit per club.
Es fa abans del tauler Pro, de les In Season i de les Classic: amb ≥80% (o titulars confirmats) i, si no surt,
baixant de franja (70%, 60%… fins al 20%); ordre com a les Arenes (impacte → punts previstos → mitjana), sense rivals
si es pot. Les seves cartes ja no entren a cap altra competició. Si una carta encara és en una altra alineació
(Classic d'una passada anterior), s'esborra aquella alineació (la passada Classic la refà)."""
from bot import sorarelineup as sl
from bot.sorare import gql, token

GROUP = "jersey lovers"
IMG = []  # targetes per a la imatge de Telegram (17/12, el David: «no m'ha fet foto de l'alineació Jersey»)
LBS = """query { so5 { so5Fixture(sport: FOOTBALL, type: UPCOMING, eventType: CLASSIC) { gameWeek
  so5Leaderboards { id slug displayName isArena mainRarityType canCompose { value } format { title }
    so5LeaderboardGroup { displayName } rules { rarities averageScores { max } } }
  mySo5Lineups { id so5Leaderboard { slug isArena } so5Appearances { captain anyCard { slug } } } } } }"""


def find(fx):
    # (2/1/2027, el David: «mira les instruccions del joc especial i fes-lo») també les especials «skin» (GW745:
    # «🏴🇫🇷 – Limited», jugadors de la Premier i de la Ligue 1, format Classic de 7, sense límit obligatori)
    return [l for l in fx["so5Leaderboards"] if (GROUP in ((l.get("so5LeaderboardGroup") or {}).get("displayName") or "").lower()
                                                  or "_skin_" in l["slug"])
            and not l["isArena"] and (l.get("canCompose") or {}).get("value")]


def best_proj(pool, cap, limit=6.0):
    """Les 5 cartes (POR, DEF, MIG, DAV, Extra) amb més punts previstos (+ el capità, que és el de més) i suma de
    mitjanes ≤ cap. Primer sense rivals; si no en surt cap, porter i defenses sense rivals; si tampoc, sense norma."""
    import time as _t
    for lvl in ("all", "back", "none"):
        sl.RIVALS[0] = lvl
        try:
            t0 = _t.time()
            cands = [sorted([q for q in pool if sl.fits(q, s_) and (s_ != "Extra" or q["pos"] != "Goalkeeper")],
                            key=lambda q: -(q.get("proj") or 0))[:45] for s_ in sl.ARENA]
            if not all(cands):
                return None
            maxp = [max(q.get("proj") or 0 for q in c) for c in cands]
            mina = [min(q["avg"] for q in c) for c in cands]
            best, cur = [None, None], []

            def key(team):
                pr = [q.get("proj") or 0 for q in team]
                return (sum(pr) + 0.5 * max(pr), sum(q["imp"] for q in team), sum(q.get("avg15") or q["avg"] for q in team))

            def dfs(k, pr, tot):
                if _t.time() - t0 > limit:
                    raise TimeoutError
                if k == 5:
                    kk = key(cur)
                    if best[0] is None or kk > best[0]:
                        best[0], best[1] = kk, list(cur)
                    return
                if tot + sum(mina[k:]) > cap:
                    return
                if best[0] is not None:
                    top = max([q.get("proj") or 0 for q in cur] + maxp[k:])
                    if pr + sum(maxp[k:]) + 0.5 * top < best[0][0]:
                        return
                for q in cands[k]:
                    if any(o["player"] == q["player"] or sl.faces(q, o) for o in cur) or tot + q["avg"] + sum(mina[k + 1:]) > cap:
                        continue
                    cur.append(q)
                    dfs(k + 1, pr + (q.get("proj") or 0), tot + q["avg"])
                    cur.pop()
            dfs(0, 0, 0)
            if best[1]:
                return [dict(q, rivals=lvl) for q in best[1]] if lvl != "all" else best[1]
        except TimeoutError:
            print("::warning title=jersey::cerca massa llarga")
            return None
        finally:
            sl.RIVALS[0] = "all"
    return None


def play(dry=False):
    """Torna (cartes fetes servir, línies d'informe)."""
    fx = gql(LBS, token=token())["so5"]["so5Fixture"]
    used, rep = set(), []
    IMG.clear()
    lbs = find(fx)
    if not lbs:
        return used, rep
    gcfg = sl.gw_cfg(fx.get("gameWeek"))
    lus = fx.get("mySo5Lineups") or []
    arena_busy = {a["anyCard"]["slug"] for l in lus if l["so5Leaderboard"]["isArena"] for a in l["so5Appearances"]}
    for lb in lbs:
        hard_cap = ((lb.get("rules") or {}).get("averageScores") or {}).get("max")
        skin = "_skin_" in lb["slug"]
        slots = sl.CLASSIC if skin and not hard_cap else sl.ARENA  # especial «skin» Classic: 7 jugadors, bonificació de 370
        cap = hard_cap or (370 if skin else 240)
        rars = tuple((lb.get("rules") or {}).get("rarities") or ("limited", "rare", "super_rare", "unique"))
        name = f"👕 {(lb.get('so5LeaderboardGroup') or {}).get('displayName')} ({lb['displayName'].strip()})"
        pick = None
        for floor in (8000, 7000, 6000, 5000, 4000, 3000, 2000):
            pool = [q for q in sl.cards(lb, floor=floor, rarities=rars, skip=arena_busy | used)
                    if not (q["girona"] and gcfg.get("girona_arenas"))]  # el Girona, reservat per a les Arenes del David
            # (17/12, el David: «ho vull tot igual») el mateix motor que les Classic i les Arenes: per lletra d'impacte →
            # punts previstos → mitjana i, si es passa del límit, es canvia el que menys impacte fa perdre (fit_bonus)
            sl.FLAT[0] = True
            try:
                pick = sl.build(pool, sl.ARENA, cap, "avg", hard=True) if slots is sl.ARENA else sl.build(pool, slots)
            finally:
                sl.FLAT[0] = False
            if pick and (slots is not sl.ARENA or not sl.bonus_bad(pick, cap, "avg", True)):
                break
            pick = None
        if not pick:
            rep.append(f"{name}: no surt cap alineació (límit {cap})"); continue
        c = sl.captain(pick)  # com a tot arreu: el d'impacte més alt
        total = sum(q["avg"] for q in pick)
        low = [f"{q['name']} ({q.get('pct') or '?'}%)" for q in pick if q.get("tier", 0) > 0]
        txt = (f"{name}: " + ", ".join(f"{sl.SHORT[s]} {q['name']}{' ©' if q is c else ''} ({q['grade'] or '?'} {q.get('proj') or 0:.0f}, {q['avg']:.0f})"
                                       for s, q in zip(slots, pick)) + f" · {total:.0f}/{cap} · previstos {sum(q.get('proj') or 0 for q in pick):.0f}"
               + (f" · amb menys del 80%: {', '.join(low)}" if low else "") + (" · ⚔️ rivals" if any(q.get("rivals") for q in pick) else ""))
        cards_ = {q["card"] for q in pick}
        used |= cards_
        IMG.append(sl.img_card(f"{'Especial' if skin else 'Jersey Lovers'} · {lb['displayName'].strip()}", pick, c, slots, subtitle=f"mitjanes {total:.0f}/{cap}",
                               tag="Especial" if skin else "Jersey", tag_col="#a855f7", gw=fx.get("gameWeek", ""), num="ALINEACIÓ #01", starters=False))
        have = next((l for l in lus if l["so5Leaderboard"]["slug"] == lb["slug"]), None)
        if have and {a["anyCard"]["slug"] for a in have["so5Appearances"]} == cards_ and \
                next((a["anyCard"]["slug"] for a in have["so5Appearances"] if a["captain"]), None) == c["card"]:
            rep.append(txt + " · sense canvis"); continue
        if dry:
            rep.append(txt + " (prova)"); continue
        try:
            if have:
                sl.delete_lineup(have["id"])
            for l in lus:  # cartes que encara són en una altra alineació (no Arena) d'una passada anterior
                if l is not have and not l["so5Leaderboard"]["isArena"] and cards_ & {a["anyCard"]["slug"] for a in l["so5Appearances"]}:
                    sl.delete_lineup(l["id"])
                    rep.append(f"   (he tret una alineació de {l['so5Leaderboard']['slug'][-45:]} que tenia aquestes cartes; es refà)")
            sl.save_lineup(lb, pick, c)
            rep.append(txt + " · ✅ enviada")
        except Exception as e:
            rep.append(txt + f" · ❗ {str(e)[:200]}")
    return used, rep


if __name__ == "__main__":
    import sys
    u, r = play(dry="--go" not in sys.argv)
    print("::notice title=jersey::" + " ¶ ".join(r or ["cap competició Jersey Lovers oberta"]))
