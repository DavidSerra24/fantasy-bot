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
    return [l for l in fx["so5Leaderboards"] if GROUP in ((l.get("so5LeaderboardGroup") or {}).get("displayName") or "").lower()
            and not l["isArena"] and (l.get("canCompose") or {}).get("value")]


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
        cap = ((lb.get("rules") or {}).get("averageScores") or {}).get("max") or 240
        rars = tuple((lb.get("rules") or {}).get("rarities") or ("limited", "rare", "super_rare", "unique"))
        name = f"👕 {(lb.get('so5LeaderboardGroup') or {}).get('displayName')} ({lb['displayName'].strip()})"
        pick = None
        for floor in (8000, 7000, 6000, 5000, 4000, 3000, 2000):
            pool = [q for q in sl.cards(lb, floor=floor, rarities=rars, skip=arena_busy | used)
                    if not (q["girona"] and gcfg.get("girona_arenas"))]  # el Girona, reservat per a les Arenes del David
            # (16/12, el David: «fes-ho com tu creguis que és millor») amb un límit tan just (240) es fa la cerca
            # completa: la combinació de més impacte → punts previstos → mitjana que hi cap (no només canvis d'un en un)
            sl.FLAT[0] = True; full = sl.ARENA_FULL; sl.ARENA_FULL = True
            try:
                pick = sl.build(pool, sl.ARENA, cap, "avg", hard=True)
            finally:
                sl.FLAT[0] = False; sl.ARENA_FULL = full
            if pick and not sl.bonus_bad(pick, cap, "avg", True):
                break
            pick = None
        if not pick:
            rep.append(f"{name}: no surt cap alineació (límit {cap})"); continue
        c = sl.captain(pick)
        total = sum(q["avg"] for q in pick)
        low = [f"{q['name']} ({q.get('pct') or '?'}%)" for q in pick if q.get("tier", 0) > 0]
        txt = (f"{name}: " + ", ".join(f"{sl.SHORT[s]} {q['name']}{' ©' if q is c else ''} ({q['grade'] or '?'}, {q['avg']:.0f})"
                                       for s, q in zip(sl.ARENA, pick)) + f" · {total:.0f}/{cap}"
               + (f" · amb menys del 80%: {', '.join(low)}" if low else "") + (" · ⚔️ rivals" if any(q.get("rivals") for q in pick) else ""))
        cards_ = {q["card"] for q in pick}
        used |= cards_
        IMG.append(sl.img_card(f"Jersey Lovers · {lb['displayName'].strip()}", pick, c, sl.ARENA, subtitle=f"mitjanes {total:.0f}/{cap}",
                               tag="Jersey", tag_col="#a855f7", gw=fx.get("gameWeek", ""), num="ALINEACIÓ #01"))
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
                    rep.append(f"   (he tret una alineació de {l['so5Leaderboard']['slug'].split('-dec-')[-1][:40]} que tenia aquestes cartes; es refà)")
            sl.save_lineup(lb, pick, c)
            rep.append(txt + " · ✅ enviada")
        except Exception as e:
            rep.append(txt + f" · ❗ {str(e)[:200]}")
    return used, rep


if __name__ == "__main__":
    import sys
    u, r = play(dry="--go" not in sys.argv)
    print("::notice title=jersey::" + " ¶ ".join(r or ["cap competició Jersey Lovers oberta"]))
