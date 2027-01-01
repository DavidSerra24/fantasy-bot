"""Sorare Pro · alineacions Classic de la propera jornada (per l'API oficial).

Regles del David (CLAUDE.md, «Sorare Pro»):
- Només Classic. Primer Rare (1 alineació, a la primera competició possible), després Limited (fins a 4 per competició).
  Prioritat: U23 (només si hi ha porter U23 titular) → Champion → All Star.
- Tots els jugadors amb ≥80% de ser titulars (filtre de titularitat de Sorare, que és el de SorareInside).
- Ordre: impacte previst (A → F); a igualtat, l'ordre de la llista de Sorare.
- Sense repetir jugadors entre alineacions; sense jugadors d'equips que s'enfrontin.
- Capità: el d'impacte més alt; si empaten i un és porter, el de camp; si no, el primer de la llista.
- Cartes repetides: la de més XP.
- Bonificació: màxim 2 jugadors del mateix club i suma de mitjanes ≤ 370; es quadra canviant el que menys impacte perdi.
- Girona: no a All Star (Arena del David), excepte si l'essència Rare és < 100 (llavors sí, a All Star Rare).
- Gazzaniga: es reserven 2 Limited (i 1 Rare si no va a All Star Rare); els que sobrin, sempre els últims.
- Arena (Beginner, 100 d'essència): amb els sobrants, només una PROPOSTA per Telegram; mai sense el «sí» del David.
Seguretat: només llegeix i (quan s'activi) envia alineacions. Mai compra, ven, fa ofertes ni mou diners.
Ús: python -m bot.sorarelineup [dry|fill|final]  (dry: només proposta; fill: omple/actualitza; final: fill + Arena amb el «sí»)
"""
import argparse

from bot.notify import telegram
from bot.sorare import gql, token

GRADE = {"A": 5, "B": 4, "C": 3, "D": 2, "E": 1, "F": 0}
# (24/11) European Contenders (especial de setmana europea, tanca dijous) abans d'All Star: «Contender prioritat abans que
# All Star, quan es quedi sense jugadors 80-90 passa a All Star» (el David)
# (9/12) setmanes europees: primer les especials de Champions i d'Europa League / Conference (el David: «que intenti fer
# primer les especials», s'havia fet l'All Star); si no surt cap alineació (p. ex. sense porter), es passa a la següent
COMPS = [("Champions", "special-weekly-european-champions"), ("Europa", "special-weekly-european-contenders"),
         ("U23", "under_twenty_one"), ("Champion", "seasonal-champions"),
         ("All Star", "seasonal-all_star-all_seasons_all_star_")]
CAP = 370  # bonificació Classic: suma de mitjanes L10 jugades ≤ 370
ARENA_CAP = 260  # Arena Beginner: límit obligatori de la suma de mitjanes
# Classic (Pro): 7 jugadors (índexs 0-6 com a Sorare); Arena: 5
CLASSIC = ["Goalkeeper", "Defender", "Defender", "Midfielder", "Midfielder", "Forward", "Extra"]
ARENA = ["Goalkeeper", "Defender", "Midfielder", "Forward", "Extra"]
LOG = []
SHORT = {"Goalkeeper": "POR", "Defender": "DEF", "Midfielder": "MIG", "Forward": "DAV", "Extra": "EXT"}

FIXTURE = """query { so5 { so5Fixture(sport: FOOTBALL, type: UPCOMING, eventType: CLASSIC) { slug gameWeek cutOffDate
  so5Leaderboards { id slug displayName mainRarityType isArena format { title entryItem { id myEntryItemId ... on So5CardShardsEntryItem { quantity rarity } } } }
  mySo5Lineups { id so5Leaderboard { slug displayName isArena mainRarityType format { title } } so5Appearances { captain anyCard { slug } anyPlayer { displayName slug } } } } } }"""

SAVE = """mutation($input: createOrUpdateSo5LineupInput!) { createOrUpdateSo5Lineup(input: $input) {
  so5Lineup { id } errors { message code } } }"""
DELETE = """mutation($input: deleteSo5LineupInput!) { deleteSo5Lineup(input: $input) { errors { message code } } }"""
GKS = """query($slug: String!, $r: RangeInput, $after: String) { so5 { so5Leaderboard(slug: $slug) {
  myBench(first: 50, after: $after, includeUsed: true, positions: [Goalkeeper], starterOddsBasisPointsRange: $r) { pageInfo { hasNextPage endCursor } nodes {
    ... on ComposeTeamBenchCard { anyCard { slug rarityTyped } anyPlayer { displayName slug activeClub { name } }
      eligiblePlayerGameScores(so5LeaderboardSlug: $slug) { anyGame { id date homeTeam { name } awayTeam { name } } } } } } } } }"""

BENCH = """query($slug: String!, $r: RangeInput, $after: String, $pos: [Position!]) { so5 { so5Leaderboard(slug: $slug) {
  myBench(first: 50, after: $after, includeUsed: true, starterOddsBasisPointsRange: $r, positions: $pos) { pageInfo { hasNextPage endCursor } nodes {
    ... on ComposeTeamBenchCard { position positions avg10: averageScore(type: LAST_TEN_PLAYED_SO5_AVERAGE_SCORE) avg15: averageScore(type: LAST_FIFTEEN_SO5_AVERAGE_SCORE)
      anyCard { slug rarityTyped xp pictureUrl }
      anyPlayer { displayName slug age activeClub { name slug } ... on Player { position } }
      eligiblePlayerGameScores(so5LeaderboardSlug: $slug) { projection { grade score } anyGame { id date homeTeam { name } awayTeam { name } } } } } } } } }"""

ESSENCE = """query { currentUser { cardShardsChests(sport: FOOTBALL) { rarity cardShardsCount } } }"""

PREVIEW = """query($slug: String!, $a: [So5AppearanceInput!]!) { so5 { so5Leaderboard(slug: $slug) {
  previewSo5Lineup(appearances: $a) { rewardMultiplier feedbackRules { ruleName state message } } } } }"""


def bench(slug, rng=None, pos=None):
    out, after = [], None
    for _ in range(80):  # (29/11) sense tallar el banc (al Set es tallava a 15 pàgines de 25)
        d = gql(BENCH, {"slug": slug, "r": rng, "after": after, "pos": pos}, token=token())["so5"]["so5Leaderboard"]["myBench"]
        out += [n for n in d["nodes"] if n]
        if not d["pageInfo"]["hasNextPage"]:
            break
        after = d["pageInfo"]["endCursor"]
    return out


GLISTS = {}  # (28/11) llistes per a les Arenes manuals del Girona: rar → (Girona, altres)
SKIP_EXTRA = set()  # (jornada en joc) cartes ja posades a competicions tancades d'aquella jornada


# (1/1/2027, el David: «Gazzaniga està sancionat i Krapyvtsov jugarà aquesta jornada i la que ve; has de reservar les
# cartes per Arenes») el porter del Girona reservat per a les Arenes manuals; per jornada, `gk_reserve` a config/sorare_gw.json
RES = ["gazzaniga"]


def set_res(gw):
    RES[0] = (gw_cfg(gw).get("gk_reserve") or "gazzaniga").lower()


GAZZA_KEEP = 2  # Gazzaniga Limited reservats per a l'Arena manual del David (0 amb config/sorare_gw.json girona)


def classic(l):
    """Competició Classic de 7 jugadors; les especials European Contenders tenen com a format el nom de la raresa (24/11)."""
    return l["format"]["title"] == "Classic" or any(k in (l.get("slug") or "") for k in ("european-contenders", "european-champions"))


FORCE = []  # noms (minúscules) forçats per jornada: config/sorare_gw.json «force»


def cards(lb, floor=8000, rarities=None, skip=()):
    """Cartes de la competició (de la seva raresa) amb ≥80% (o ≥ floor), una per jugador (la de més XP), en ordre de la
    llista. Amb floor < 8000 (All Star Rare quan no n'hi ha prou; decisió del David, 3/11) cada carta porta «tier»:
    0 = ≥80%, 1 = 70%, 2 = 60%…, i els de més % van primer."""
    # la llista sense filtre és la de la posició Extra (jugadors de camp); els porters van a part
    # franges: 90%+ i 80% (tier 0), 70% (tier 1), 60%…; el % es mostra a les imatges (decisió del David, 12/11)
    tier, pct = {}, {}
    for lo in [9000] + list(range(8000, floor - 1, -1000)):
        rng = {"min": lo} if lo == 9000 else {"min": lo, "max": lo + 999}
        for n in bench(lb["slug"], rng) + bench(lb["slug"], rng, ["Goalkeeper"]):
            tier.setdefault(n["anyCard"]["slug"], max(0, (8000 - lo) // 1000))
            pct.setdefault(n["anyCard"]["slug"], lo // 100)
    ok = set(tier)
    allc = bench(lb["slug"]) + bench(lb["slug"], None, ["Goalkeeper"])
    if floor < 8000 and FORCE:  # (24/11) jugadors sense % que el David vol posar igualment (Kaminski, GW733)
        for n in allc:
            nm = (n["anyPlayer"]["displayName"] + " " + n["anyPlayer"]["slug"]).lower()
            if n["anyCard"]["slug"] not in ok and any(f in nm for f in FORCE):
                ok.add(n["anyCard"]["slug"]); tier[n["anyCard"]["slug"]] = 0
    LOG.append(f"{lb['displayName']}: {len(allc)} cartes, {len(ok)} amb ≥80%")
    seen, copies, gazza = {}, {}, []
    # (3/12, el David: «si d'un jugador del Girona tinc 3 cartes o més, poden entrar; només en necessito 2 per a les
    # Arenes») còpies de cada jugador del Girona en les rareses d'aquesta competició (també les ja alineades o <80%)
    gcopies = {}
    for n in allc:
        c, p = n["anyCard"], n["anyPlayer"]
        if "girona" in ((p.get("activeClub") or {}).get("name") or "").lower() and RES[0] not in p["slug"] and \
                (c["rarityTyped"].lower() in rarities if rarities else c["rarityTyped"].lower() == (lb["mainRarityType"] or "").lower()):
            gcopies[p["slug"]] = gcopies.get(p["slug"], 0) + 1
    for i, n in enumerate(allc):
        c, p = n["anyCard"], n["anyPlayer"]
        if (c["rarityTyped"].lower() not in rarities if rarities else c["rarityTyped"].lower() != (lb["mainRarityType"] or "").lower()) or c["slug"] not in ok \
                or c["slug"] in skip or c["slug"] in SKIP_EXTRA:  # cartes ja alineades: es tria la millor de les lliures (6/11: ter Stegen Rare ocupat, Limited lliure)
            continue
        g = (n.get("eligiblePlayerGameScores") or [{}])[0] or {}
        game = g.get("anyGame") or {}
        club = (p.get("activeClub") or {}).get("name") or ""
        teams = [(game.get("homeTeam") or {}).get("name"), (game.get("awayTeam") or {}).get("name")]
        q = {"card": c["slug"], "xp": c["xp"] or 0, "pic": c.get("pictureUrl"), "name": p["displayName"], "player": p["slug"], "club": club,
             "pos": n.get("position") or p.get("position"), "poss": [n.get("position") or p.get("position")],  # la posició de la carta "age": p.get("age"),
             "avg": n.get("avg10") or 0, "avg15": n.get("avg15") or 0, "idx": i,
             "grade": ((g.get("projection") or {}).get("grade")), "proj": (g.get("projection") or {}).get("score"),
             "game": game.get("id"), "gobj": game, "date": game.get("date"), "rival": next((t for t in teams if t and t != club), None),
             "girona": "girona" in club.lower(), "gazza": RES[0] in p["slug"], "tier": tier.get(c["slug"], 0), "pct": pct.get(c["slug"])}
        q["imp"] = GRADE.get(q["grade"], -1)
        copies[q["player"]] = copies.get(q["player"], 0) + 1
        if q["gazza"]:
            if c["rarityTyped"].lower() != "limited" and GAZZA_KEEP:
                continue  # (6/11) a l'Arena (amb rareses superiors), el Gazzaniga Rare no compta: es reserva per a l'Arena del David
            gazza.append(q)
        if q["player"] not in seen or q["xp"] > seen[q["player"]]["xp"]:
            seen[q["player"]] = q
    for q in seen.values():
        q["copies"] = copies[q["player"]]
        # Girona amb ≥3 cartes: en sobra alguna després de reservar-ne 2 per a les Arenes → pot entrar (un cop)
        q["gspare"] = bool(q["girona"] and not q["gazza"] and GAZZA_KEEP and gcopies.get(q["player"], 0) >= 3)
    if gazza and (lb["mainRarityType"] or "").lower() == "limited":
        # Gazzaniga Limited: es reserven 2 per a l'Arena del David; la resta es poden fer servir (encara que sigui
        # repetir jugador), cada còpia en una alineació diferent i sempre les últimes (la segona després de la primera)
        for q in list(seen.values()):
            if q["gazza"]:
                del seen[q["player"]]
        gazza.sort(key=lambda q: -q["xp"])
        for k, q in enumerate(gazza[:max(0, len(gazza) - GAZZA_KEEP)]):
            seen[f"{q['player']}#{k}"] = dict(q, player=f"{q['player']}#{k}", gazza=k + 1)
    out = sorted(seen.values(), key=lambda q: q["idx"])
    LOG.append(f"   porters ≥80%: {', '.join(q['name'] + (' #' + str(q['gazza']) if q['gazza'] else '') for q in out if q['pos'] == 'Goalkeeper') or 'cap'}")
    return out


# (11/12, el David: «que vagi revisant la millor arena que pugui fer i quan hi ha un titular la faci») a les Arenes
# automàtiques (late_arenas) un titular confirmat ja no passa davant d'un del 80–90%: mana l'impacte; només cal que el
# jugador del primer partit sigui titular confirmat (ready). Abans (8/11) s'omplien primer amb titulars confirmats i
# entraven defenses D (Gmeiner) davant de B o C.
FLAT = [False]
ARENA_FULL = False  # (antic) cerca completa només a les Arenes automàtiques (12/12–13/12)
FULL = True  # (20/12) cerca completa a totes les alineacions


def _tier(q):
    t = q.get("tier", 0)
    return 0 if FLAT[0] and t in (0, 1) else t


def order(pool):
    # gk_arena posa «tier» (0 = titular confirmat, 1 = 80–90%): primer els confirmats
    # a igualtat de lletra, els punts previstos de Sorare (el número d'on surt la lletra) i després la mitjana L15, com
    # al Set de futbol (decisió del David, 4/11)
    return sorted(pool, key=lambda q: (_tier(q), bool(q.get("dup")), q["gazza"] is not True and q["gazza"] >= 2, -q["imp"], -(q.get("proj") or 0), -(q.get("avg15") or q.get("avg") or 0), q["idx"]))


# Norma de rivals (decisió del David, 4/11): "all" = cap jugador amb un del rival; si no surt cap alineació, "back" =
# cap porter ni defensa amb un rival (migcampistes i davanters rivals sí); si tampoc, "none" = sense norma.
RIVALS = ["all"]
BACK = ("Goalkeeper", "Defender")


def faces(a, b):
    if RIVALS[0] == "none" or not (a["game"] and a["game"] == b["game"] and a["club"] != b["club"]):
        return False
    return RIVALS[0] == "all" or a["pos"] in BACK or b["pos"] in BACK


def fits(q, slot):
    if slot == "Extra":
        return q["pos"] != "Goalkeeper"
    return slot == q["pos"] or slot in q["poss"]


def build(pool, slots, cap=CAP, avg="avg", hard=False):
    """Sense rivals; si així no surt cap alineació, amb rivals (es marquen amb «rivals» a cada jugador)."""
    pick = None
    try:
        for lvl in ("all", "back", "none"):
            RIVALS[0] = lvl
            pick = _build(pool, slots, cap, avg, hard)
            if pick is not None:
                if lvl != "all":
                    pick = [dict(q, rivals=lvl) for q in pick]
                break
    finally:
        RIVALS[0] = "all"
    return pick


def _build(pool, slots, cap=CAP, avg="avg", hard=False):
    """Alineació (llista de jugadors per casella, en l'ordre de `slots`) o None. Ordre: impacte i llista; sense rivals.
    Cada jugador va a la casella de la seva posició; si està plena, a una altra de les seves posicions i, si no, a Extra.
    Després quadra la bonificació (màx. 2 per club i suma de mitjanes ≤ cap). Amb hard=True, el límit és obligatori."""
    pick = [None] * len(slots)
    for q in order(pool):
        if any(o and faces(q, o) for o in pick):
            continue
        free = [k for k, s_ in enumerate(slots) if pick[k] is None and s_ != "Extra" and fits(q, s_)]
        free.sort(key=lambda k: slots[k] != q["pos"])
        if not free and q["pos"] != "Goalkeeper":
            free = [k for k, s_ in enumerate(slots) if pick[k] is None and s_ == "Extra"]
        if free:
            pick[free[0]] = q
        if all(pick):
            break
    if not all(pick):
        return None
    pick = fit_bonus(pick, pool, slots, cap, avg, hard)
    # (20/12, el David: «activa-ho per tot») cerca completa a totes les alineacions (Classic, Arenes, Jersey): la
    # combinació de més impacte → punts previstos → mitjana que compleix el límit (i màx. 2 per club a les Classic).
    # Abans (13/12–19/12) només canvis d'un en un o de dos en dos (fit_bonus), que no sempre trobaven la millor.
    if FULL and not any(q.get("tier", 0) < 0 for q in pool):
        ex = _best(pool, slots, cap, avg, hard, seed=pick)
        if ex and (not pick or bonus_bad(pick, cap, avg, hard) or _akey(ex) > _akey(pick)):
            pick = ex
    return pick


def _akey(pick):
    # (20/12) primer, els menys jugadors de franja baixa (com order: tier), després impacte → punts previstos → mitjana
    tl = [max(_tier(q), 0) for q in pick]
    return (-sum(1 for t in tl if t), -sum(tl), sum(q["imp"] for q in pick),
            -sum(bool(q.get("dup")) or (q["gazza"] is not True and q["gazza"] >= 2) for q in pick),
            sum(q.get("proj") or 0 for q in pick), sum(q.get("avg15") or q.get("avg") or 0 for q in pick))


def _best(pool, slots, cap, avg, hard, seed=None, limit=3.0):
    """Cerca completa (amb poda) de l'alineació de més impacte → punts previstos → mitjana que compleix el límit de la
    suma de mitjanes (i, a les Classic, màx. 2 per club), sense rivals (segons RIVALS) ni jugadors repetits.
    (20/12, el David, Jersey Lovers: Gross + Solís D a 235/240 quan hi havia Tresoldi + De Cuyper A + Moncayola a 240;
    els canvis d'un en un de fit_bonus no sempre troben la millor). None si no n'hi ha cap o si triga massa."""
    import time as _t
    t0 = _t.time()
    order_k = sorted(range(len(slots)), key=lambda k: slots[k] == "Extra")  # l'Extra l'última
    sl_ = [slots[k] for k in order_k]
    cands = [[q for q in order(pool) if fits(q, s_) and (s_ != "Extra" or q["pos"] != "Goalkeeper")][:45] for s_ in sl_]
    if not all(cands):
        return None
    clubcap = None if hard else 2
    n = len(sl_)
    zero = lambda q: max(_tier(q), 0)
    # cota superior per casella (per podar): cada component del key, el millor possible
    ub = [(max(-(1 if zero(q) else 0) for q in c), max(-zero(q) for q in c), max(q["imp"] for q in c), 0,
           max(q.get("proj") or 0 for q in c), max(q.get("avg15") or q.get("avg") or 0 for q in c)) for c in cands]
    rest = [tuple(sum(u[i] for u in ub[k:]) for i in range(6)) for k in range(n + 1)]
    # cota de l'impacte amb el pressupost que queda (motxilla per caselles, sense rivals ni repetits): poda forta
    import math as _m
    B = int(_m.floor(cap)) + 1
    U = [[0] * (B + 1) for _ in range(n + 1)]
    for k in range(n - 1, -1, -1):
        opts = {}
        for q in cands[k]:
            c_ = max(0, int(_m.floor(q[avg])))
            opts[c_] = max(opts.get(c_, -1), q["imp"])
        for b_ in range(B + 1):
            v = -10 ** 6
            for c_, im in opts.items():
                if c_ <= b_ and U[k + 1][b_ - c_] > -10 ** 6:
                    v = max(v, im + U[k + 1][b_ - c_])
            U[k][b_] = v
    minavg = [min(q[avg] for q in c) for c in cands]
    restavg = [sum(minavg[k:]) for k in range(n + 1)]
    best = [None, None]
    if seed and all(seed) and not bonus_bad(seed, cap, avg, hard):
        best[0], best[1] = _akey(seed), list(seed)
    cur, part, clubs = [], [0, 0, 0, 0, 0, 0], {}
    cnt = [0]

    def dfs(k, tot):
        cnt[0] += 1
        if cnt[0] % 2000 == 0 and _t.time() - t0 > limit:
            raise TimeoutError
        if k == n:
            key = _akey(cur)
            if best[0] is None or key > best[0]:
                best[0], best[1] = key, list(cur)
            return
        bi = U[k][max(0, min(B, int(_m.floor(cap - tot))))]
        if bi < -10 ** 5:
            return
        if best[0] is not None:
            bnd = [part[i] + rest[k][i] for i in range(6)]
            bnd[2] = part[2] + min(bi, rest[k][2])
            if tuple(bnd) <= best[0]:
                return
        prev = cands[k - 1].index(cur[-1]) if k and sl_[k - 1] == sl_[k] and sl_[k] != "Extra" else -1
        for i, q in enumerate(cands[k]):
            if i <= prev:
                continue  # dues caselles iguals (2 DEF, 2 MIG): cada parella una sola vegada
            if tot + q[avg] + restavg[k + 1] > cap:
                continue
            if clubcap and clubs.get(q["club"], 0) >= clubcap:
                continue
            if any(o["player"] == q["player"] or faces(q, o) for o in cur):
                continue
            z = zero(q)
            d = (-(1 if z else 0), -z, q["imp"], 0, q.get("proj") or 0, q.get("avg15") or q.get("avg") or 0)
            for j in range(6):
                part[j] += d[j]
            cur.append(q)
            clubs[q["club"]] = clubs.get(q["club"], 0) + 1
            dfs(k + 1, tot + q[avg])
            clubs[q["club"]] -= 1
            cur.pop()
            for j in range(6):
                part[j] -= d[j]
    try:
        dfs(0, 0)
    except TimeoutError:
        print(f"::warning title=alineació::cerca completa massa llarga ({len(slots)} caselles); em quedo la de canvis d'un en un")
        return None
    if best[1] is None:
        return None
    out = [None] * len(slots)
    for j, k in enumerate(order_k):
        out[k] = best[1][j]
    return out


_best_arena = lambda pool, slots, cap, avg, limit=4.0: _best(pool, slots, cap, avg, True, limit=limit)


def bonus_bad(pick, cap, avg, hard):
    from collections import Counter
    clubs = Counter(q["club"] for q in pick)
    over = max(0, sum(q[avg] for q in pick) - cap)
    return over if hard else sum(max(0, v - 2) for v in clubs.values()) * 1000 + over


def fit_bonus(pick, pool, slots, cap, avg, hard):
    """Canvis fins a complir la bonificació (o el límit obligatori), perdent el mínim d'impacte.
    Primer un sol canvi; si cap canvi sol no hi arriba, parelles de canvis (error del 5/11: amb 10 canvis petits
    d'un en un, All Star Limited #1 i #2 es quedaven a 401 i 408/370)."""
    bad = bonus_bad(pick, cap, avg, hard)
    if not bad:
        return pick
    used = {q["player"] for q in pick}

    def options(cur_pick, k, extra_used=()):
        for c in pool:
            if c["player"] in used or c["player"] in extra_used or not fits(c, slots[k]):
                continue
            # (8/12) si l'alineació ja té rivals (norma relaxada), el canvi no pot afegir-ne cap de nou, però sí
            # mantenir els que tenia el jugador que surt (abans no hi havia cap candidat: All Star Rare a 376/370)
            nf = sum(faces(c, o) for j, o in enumerate(cur_pick) if j != k)
            if nf and nf > sum(faces(cur_pick[k], o) for j, o in enumerate(cur_pick) if j != k):
                continue
            yield c

    def loss(old, new):
        # primer, no canviar titulars confirmats per jugadors del 80–90% (Arenes, decisió del David, 8/11: «que es
        # prioritzi posar jugadors titulars»; tier 0/-1 = confirmat o aprovat, 1 = 80–90%); després l'impacte perdut,
        # els Gazzaniga repetits al final i l'ordre de la llista
        # (13/12, el David: «fes-ho com tu creguis») a igualtat de lletra perduda, el canvi que perd menys punts previstos
        # (l'alineació que en queda té més punts previstos), després el que treu el de pitjor lletra
        return (sum(max(_tier(n), 0) - max(_tier(o), 0) for o, n in zip(old, new)),
                sum(o["imp"] - n["imp"] for o, n in zip(old, new)),
                round(sum((o.get("proj") or 0) - (n.get("proj") or 0) for o, n in zip(old, new)), 1),
                sum(o["imp"] for o in old),
                sum(n["gazza"] is not True and n["gazza"] >= 2 for n in new), sum(n["idx"] for n in new))

    best = None
    for k, cur in enumerate(pick):
        for c in options(pick, k):
            new = pick[:k] + [c] + pick[k + 1:]
            if not bonus_bad(new, cap, avg, hard):
                key = loss([cur], [c])
                if best is None or key < best[0]:
                    best = (key, new)
    # parelles de canvis: només els candidats que baixen la mitjana (els 12 de més impacte per casella)
    cands = {}
    for k, cur in enumerate(pick):
        cs = [c for c in options(pick, k) if c[avg] < cur[avg]]
        cs.sort(key=lambda c: (max(_tier(c), 0), -c["imp"], c["idx"]))
        cands[k] = cs[:12]
    for k1 in range(len(pick)):
        for k2 in range(k1 + 1, len(pick)):
            for c1 in cands[k1]:
                for c2 in cands[k2]:
                    if c1["player"] == c2["player"] or faces(c1, c2):
                        continue
                    new = list(pick)
                    new[k1], new[k2] = c1, c2
                    if any(faces(new[k], o) for k in (k1, k2) for j, o in enumerate(new) if j != k):
                        continue
                    if not bonus_bad(new, cap, avg, hard):
                        key = loss([pick[k1], pick[k2]], [c1, c2])
                        if best is None or key < best[0]:
                            best = (key, new)
    if best:
        return best[1]
    # si ni així, canvis d'un en un (el que més baixi per impacte perdut), com abans
    for _ in range(20):
        bad = bonus_bad(pick, cap, avg, hard)
        if not bad:
            return pick
        used = {q["player"] for q in pick}
        step = None
        for k, cur in enumerate(pick):
            for c in options(pick, k):
                new = pick[:k] + [c] + pick[k + 1:]
                nb = bonus_bad(new, cap, avg, hard)
                if nb >= bad:
                    continue
                key = (max(_tier(c), 0) - max(_tier(cur), 0), cur["imp"] - c["imp"], nb, c["idx"])
                if step is None or key < step[0]:
                    step = (key, new)
        if not step:
            break
        pick = step[1]
    return None if hard and bonus_bad(pick, cap, avg, hard) else pick


def clean_level(pick):
    """Norma de rivals més estricta que compleix l'alineació: 0 = cap rival, 1 = només migcampistes/davanters, 2 = cap."""
    try:
        for i, lvl in enumerate(("all", "back")):
            RIVALS[0] = lvl
            if not any(faces(a, b) for x, a in enumerate(pick) for b in pick[x + 1:]):
                return i
        return 2
    finally:
        RIVALS[0] = "all"


def swap_rivals(pick, others, slots=CLASSIC, cap=CAP, avg="avg"):
    """(6/11, el David: Mbeumo ↔ Félix Correia) Si una alineació només surt amb rivals, prova d'intercanviar un jugador
    amb una alineació anterior de la mateixa competició: els mateixos jugadors, però repartits sense rivals.
    Només si l'altra alineació no empitjora (rivals i bonificació). Retorna (pick, índex de l'altra, altra nova) o None."""
    lvl0 = clean_level(pick)
    if lvl0 == 0:
        return None
    best = None
    for oi, other in enumerate(others):
        ol0, ob0 = clean_level(other), bonus_bad(other, cap, avg, False)
        pb0 = bonus_bad(pick, cap, avg, False)
        for k, a in enumerate(pick):
            for j, b in enumerate(other):
                if not (fits(b, slots[k]) and fits(a, slots[j])):
                    continue
                np_ = pick[:k] + [b] + pick[k + 1:]
                no_ = other[:j] + [a] + other[j + 1:]
                l1, l2 = clean_level(np_), clean_level(no_)
                if l1 >= lvl0 or l2 > ol0 or bonus_bad(np_, cap, avg, False) > pb0 or bonus_bad(no_, cap, avg, False) > ob0:
                    continue
                key = (l1, l2, abs(a["imp"] - b["imp"]))
                if best is None or key < best[0]:
                    best = (key, np_, oi, no_)
    return best and best[1:]


def captain(pick):
    return min(pick, key=lambda q: (-q["imp"], q["pos"] == "Goalkeeper", q["idx"]))


def preview(lb, pick, cap):
    a = [{"cardSlug": q["card"], "captain": q is cap, "index": i} for i, q in enumerate(pick)]
    try:
        d = gql(PREVIEW, {"slug": lb["slug"], "a": a}, token=token())["so5"]["so5Leaderboard"]["previewSo5Lineup"]
        bad = [f"{r['ruleName']}: {r['message'] or r['state']}" for r in (d.get("feedbackRules") or []) if r["state"] == "INVALID"]
        return f"×{d['rewardMultiplier']}" + (" | ❗ " + "; ".join(bad) if bad else "")
    except Exception as e:
        return f"(sense previsualització: {str(e)[:120]})"


def describe(pick, cap, slots=CLASSIC):
    from collections import Counter
    clubs = Counter(q["club"] for q in pick)
    total = sum(q["avg"] for q in pick)
    s = ", ".join(f"{SHORT[sl]} {q['name']}{' ©' if q is cap else ''} ({q['grade'] or '?'}, {q['avg']:.0f})" for sl, q in zip(slots, pick))
    flags = ("✅" if max(clubs.values()) <= 2 else "⚠️ >2 d'un club") + " · " + (f"✅ {total:.0f}/370" if total <= CAP else f"⚠️ {total:.0f}/370")
    lv = next((q.get("rivals") for q in pick if q.get("rivals")), None)
    if lv == "back":
        flags += " · ⚠️ amb migcampistes/davanters d'equips que s'enfronten (sense rivals no sortia)"
    elif lv:
        flags += " · ⚠️ amb jugadors d'equips que s'enfronten, també porter/defensa (no sortia d'una altra manera)"
    return s + " · " + flags


def _when_txt(q):
    import datetime as dt
    from zoneinfo import ZoneInfo
    try:
        d = dt.datetime.fromisoformat(str(q.get("date")).replace("Z", "+00:00")).astimezone(ZoneInfo("Europe/Madrid"))
        return ["dl", "dt", "dc", "dj", "dv", "ds", "dg"][d.weekday()] + f" {d:%H:%M}"
    except Exception:
        return ""


def img_card(title, pick, cap, slots=CLASSIC, subtitle="", footer="", tag="", tag_col="#2563eb", gw="", num="", starters=True):
    """Targeta per a la imatge de Telegram (bot/tgimg.py)."""
    from bot.tgimg import card, player
    ps = []
    for sl, q in zip(slots, pick):
        sub = " · ".join(x for x in ((q.get("club") or "")[:17], _when_txt(q)) if x)
        # marc taronja només als que s'enfronten de debò amb un altre de l'alineació (mateix partit, club diferent)
        riv = any(o is not q and q.get("game") and o.get("game") == q.get("game") and o.get("club") != q.get("club") for o in pick)
        # (18/12) a Jersey Lovers (també 5 caselles) el tier 0 és ≥80%, no titular confirmat: starters=False
        conf = starters and q.get("tier") == 0 and slots == ARENA
        # l'Extra es dibuixa a la línia de la seva posició (decisió del David, 11/11: «porter, dos defenses, 3 mitjos i un davanter»)
        # (17/12, el David: «el PS al costat de la lletra d'impacte, com als Set») lletra + punts previstos de Sorare
        badge = (q.get("grade") or "?") + (f" {q['proj']:.0f}" if q.get("proj") else "")
        ps.append(player(q.get("pos") or sl if sl == "Extra" else sl, q["name"] + (" ✓" if conf else ""), sub, badge, cap=q is cap, warn=riv,
                         pic=q.get("pic"), pct="100%" if conf else (f"{q['pct']}%" if q.get("pct") else "")))
    c = card(title, ps, subtitle=subtitle, footer=footer, tag=tag, tag_col=tag_col)
    c.update(gw=gw, num=num, cap_name=(cap or {}).get("name", ""), cap_club=(cap or {}).get("club", ""),
             score=sum((q.get("proj") or 0) for q in pick) or None)
    return c


def save_lineup(lb, pick, cap, entry=None):
    inp = {"so5LeaderboardId": lb["id"], "so5Appearances": [{"cardSlug": q["card"], "captain": q is cap, "index": i} for i, q in enumerate(pick)]}
    if entry:
        inp["entryItemId"] = entry
    d = gql(SAVE, {"input": inp}, token=token())["createOrUpdateSo5Lineup"]
    if d.get("errors"):
        raise RuntimeError("; ".join(e["message"] for e in d["errors"]))
    return d["so5Lineup"]["id"]


def delete_lineup(lid):
    d = gql(DELETE, {"input": {"so5LineupId": lid}}, token=token())["deleteSo5Lineup"]
    if d.get("errors"):
        raise RuntimeError("; ".join(e["message"] for e in d["errors"]))


def sync(fx, plan, rep, only=None, live=False):
    """Deixa a Sorare exactament les alineacions Classic del pla: es queden les que ja són iguals (mateixes cartes i
    capità), s'esborren les altres i es creen les que falten (primer esborrar, perquè les cartes quedin lliures)."""
    have = [l for l in fx.get("mySo5Lineups") or [] if not l["so5Leaderboard"]["isArena"] and classic(l["so5Leaderboard"])
            and (only is None or l["so5Leaderboard"]["slug"] in only)]  # (jornada en joc) mai tocar les ja tancades
    def sig_have(l):
        return (l["so5Leaderboard"]["slug"], frozenset(a["anyCard"]["slug"] for a in l["so5Appearances"]),
                next((a["anyCard"]["slug"] for a in l["so5Appearances"] if a["captain"]), None))
    def sig_plan(lb, pick, cap):
        return (lb["slug"], frozenset(q["card"] for q in pick), cap["card"])
    keep, todo = set(), []
    hs = {l["id"]: sig_have(l) for l in have}
    for lb, pick, cap in plan:
        sp = sig_plan(lb, pick, cap)
        match = next((lid for lid, sh in hs.items() if sh == sp and lid not in keep), None)
        if match:
            keep.add(match)
        else:
            todo.append((lb, pick, cap))
    errs, deleted, created = [], 0, 0
    for l in have:
        if l["id"] not in keep:
            try:
                delete_lineup(l["id"]); deleted += 1
            except Exception as e:
                errs.append(f"esborrar {l['so5Leaderboard']['displayName']}: {str(e)[:150]}")
    for lb, pick, cap in todo:
        try:
            save_lineup(lb, pick, cap); created += 1
        except Exception as e:
            errs.append(f"{lb['displayName']} ({', '.join(q['name'] for q in pick[:3])}…): {str(e)[:200]}")
    after = gql(FIXTURE_LIVE if live else FIXTURE, token=token())["so5"]["so5Fixture"]["mySo5Lineups"]
    n_ok = sum(1 for l in after if not l["so5Leaderboard"]["isArena"] and classic(l["so5Leaderboard"])
               and (only is None or l["so5Leaderboard"]["slug"] in only))
    rep.append(f"{'✅' if not errs and n_ok == len(plan) else '⚠️'} Sorare: {len(keep)} sense canvis, {deleted} esborrades, {created} noves → ara n'hi ha {n_ok} de {len(plan)}"
               + ("" if not errs else " | ❗ " + " | ".join(errs)))


def gk_watch(fx, rep):
    set_res(fx.get("gameWeek"))
    """Porters Limited amb 20–70% de ser titulars (més del 10% i menys del 80%): es desen (state/sorare_gkwatch.json) perquè el planificador avisi
    1 h 15 min abans del seu partit i comprovi si són titulars (onze oficial de Sorare)."""
    from bot.web import save_json
    arena = next((l for l in fx["so5Leaderboards"] if l["isArena"] and "beginner" in l["slug"]), None)
    if not arena:
        return
    out = {}
    # (12/12, el David: Ali Yanar va jugar perquè el titular estava malalt; «hauríem de vigilar tots els porters,
    # inclosos els de 0%») de 0 a 70%; els de 0–10% només fan soroll si surten titulars (quiet)
    for lo in range(0, 8000, 1000):
        hi, label = lo + 999, f"{lo // 100}%"
        after = None
        for _ in range(10):
            d = gql(GKS, {"slug": arena["slug"], "r": {"min": lo, "max": hi}, "after": after}, token=token())["so5"]["so5Leaderboard"]["myBench"]
            for n in d["nodes"]:
                if not n or n["anyCard"]["rarityTyped"].lower() != "limited":
                    continue
                g = ((n.get("eligiblePlayerGameScores") or [{}])[0] or {}).get("anyGame") or {}
                if not g.get("id"):
                    continue
                p = n["anyPlayer"]
                if RES[0] in p["slug"]:  # (1/1/2027) el porter reservat per a les Arenes manuals del David: cap Arena automàtica
                    continue
                out[p["slug"]] = {"name": p["displayName"], "slug": p["slug"], "club": (p.get("activeClub") or {}).get("name"), "pct": label, "quiet": lo < 2000,
                                  "game": g["id"], "date": g["date"], "home": (g.get("homeTeam") or {}).get("name"), "away": (g.get("awayTeam") or {}).get("name")}
            if not d["pageInfo"]["hasNextPage"]:
                break
            after = d["pageInfo"]["endCursor"]
    import datetime as _dt
    from bot.web import load_json
    for g in out.values():
        g["fixture"] = fx["slug"]
    old = load_json("sorare_gkwatch.json", {})
    now = _dt.datetime.now(_dt.timezone.utc)
    for g in old.get("gks", []):  # els porters de la jornada en joc (després del tancament) es mantenen fins al seu partit
        g.setdefault("fixture", old.get("fixture"))
        if g["slug"] not in out and _dt.datetime.fromisoformat(g["date"].replace("Z", "+00:00")) > now and g["fixture"] != fx["slug"]:
            out[g["slug"] + "|" + g["game"]] = g
    save_json("sorare_gkwatch.json", {"fixture": fx["slug"], "gks": sorted(out.values(), key=lambda g: g["date"])})
    if out:
        from zoneinfo import ZoneInfo
        import datetime as dt
        M = ZoneInfo("Europe/Madrid")
        nq = sum(1 for g in out.values() if g.get("quiet"))
        rep.append("🧤 Porters a vigilar (et l'aviso 1 h 15 min abans i miro si són titulars): " + ", ".join(
            f"{g['name']} ({g['pct']}, {dt.datetime.fromisoformat(g['date'].replace('Z', '+00:00')).astimezone(M):%a %H:%M})" for g in sorted(out.values(), key=lambda g: g["date"]) if not g.get("quiet"))
            + (f" · i {nq} porters de 0–10% (només t'aviso si surten titulars)" if nq else ""))


GAME = """query($id: ID!) { football { game(id: $id) { date homeTeam { name } awayTeam { name }
  homeFormation { startingLineupAvailable startingLineup { slug } bench { slug } }
  awayFormation { startingLineupAvailable startingLineup { slug } bench { slug } } } } }"""


def gk_check(gid, mins):
    """Avís i comprovació d'un partit amb porters vigilats: a 75 min avisa; a cada comprovació, si l'onze oficial
    ja és a Sorare, diu si cada porter és titular (i ja no es torna a comprovar)."""
    import datetime as dt
    from zoneinfo import ZoneInfo
    from bot.web import load_json, save_json
    gks = [g for g in load_json("sorare_gkwatch.json", {}).get("gks", []) if g["game"] == gid]
    done = load_json("sorare_gkdone.json", {})
    if not gks or done.get(gid):
        return
    g0 = gks[0]
    hhmm = dt.datetime.fromisoformat(g0["date"].replace("Z", "+00:00")).astimezone(ZoneInfo("Europe/Madrid")).strftime("%H:%M")
    who = ", ".join(f"{g['name']} ({g['pct']})" for g in gks if not g.get("quiet"))
    lines = []
    xi = lineup_status({"id": gid, "date": g0["date"], "home": g0["home"], "away": g0["away"]}, {})
    if xi:
        for g in gks:
            ok = starts(xi, g["slug"], g["name"])
            if g.get("quiet") and not ok:
                continue  # (12/12) porter de 0–10% que no juga: no cal dir-ho
            lines.append(f"{'✅' if ok else '❌'} {g['name']} ({g['club']}) {'és TITULAR' if ok else 'NO és titular'} (onze de {'Sorare' if xi[0] == 'sorare' else 'FotMob'})")
        done[gid] = True
        save_json("sorare_gkdone.json", done)
        st = load_json("sorare_gkarena.json", {})
        for g in gks:
            if not starts(xi, g["slug"], g["name"]):
                continue
            g = dict(g, fixture=g.get("fixture") or load_json("sorare_gkwatch.json", {}).get("fixture"))
            try:  # (21/11) límit d'Arenes de la jornada: ni es proposa ni s'anuncia
                fx_r = gql(FIXTURE_SLUG, {"s": g["fixture"]}, token=token())["so5"]["so5Fixture"] if g.get("fixture") else None
                if fx_r and arena_room(fx_r) <= 0:
                    lines.append(f"🏟️ {g['name']} és titular, però aquesta jornada no faig cap Arena més (límit d'Arenes / essència).")
                    continue
            except Exception as e:
                print("::warning title=sorare arena porter::" + str(e)[:200])
            try:
                res = gk_arena(g)
            except Exception as e:
                res = None
                print("::warning title=sorare arena porter::" + str(e)[:300])
            if res:
                lb, pick, cap, entry = res
                import time as _t
                first = min(q["date"] for q in pick)
                sub = first - dt.timedelta(minutes=5)
                key = g["slug"] + "|" + gid
                st[key] = {"game": gid, "gk": g, "at": int(_t.time()), "status": "proposed", "submit_at": sub.isoformat()}
                M = ZoneInfo("Europe/Madrid")
                lines.append(f"🏟️ {'Arena' if arenas_auto() else 'Proposta d’Arena'} (100 d'essència): {arena_text(pick, cap)}\n"
                             + ("La faré (sense confirmació)." if arenas_auto() else "La faig? Respon «sí».")
                             + f" L'envio a les {sub.astimezone(M):%H:%M} (5 min abans del primer partit, {first.astimezone(M):%H:%M}), "
                             f"amb els titulars confirmats en aquell moment.")
                from bot.web import add_dyn  # acció dinàmica dins de la mateixa execució
                add_dyn([{"key": f"sorarearena:{key}", "at": sub.isoformat(), "do": "sorarearena", "comp": key, "deadline": first.isoformat()}])
            else:
                lines.append(f"🏟️ Amb {g['name']} no surt cap Arena vàlida (falten jugadors titulars o del 80–90%).")
        save_json("sorare_gkarena.json", st)
    head = f"🧤 {g0['home']} – {g0['away']} ({hhmm})"
    if lines:
        telegram(head + " · onze oficial:\n" + "\n".join(lines))
    elif mins >= 75 and who:
        telegram(f"{head}: porter a vigilar per a l'Arena: {who}. Quan surti l'onze oficial et dic si juga.")
    elif mins <= 12 and who and not xi:
        telegram(f"{head}: encara no hi ha onze oficial (ni a Sorare ni a FotMob) per a {who}. Mira-ho a X.")
    print(f"::notice title=sorare porters::{head} · {mins} min · " + ("; ".join(lines) or "sense onze oficial encara"))


# jornada ja començada amb competicions que tanquen més tard (11/11: l'All Star de la GW729, de seleccions, tancava dijous a les 16:00)
FIXTURE_LIVE = FIXTURE.replace("type: UPCOMING", "type: LIVE").replace("isArena format", "isArena cutOffDate canCompose { value } format")


def live_open(save=True):
    """Competicions Classic de la jornada en joc que encara es poden fer (tancament propi en el futur)."""
    import datetime as dt
    from bot.web import save_json
    try:
        fx = gql(FIXTURE_LIVE, token=token())["so5"]["so5Fixture"]
        set_res(fx.get("gameWeek"))
    except Exception as e:
        print("::warning title=sorare jornada en joc::" + str(e)[:200])
        return None, []
    now = dt.datetime.now(dt.timezone.utc)
    lbs = [l for l in (fx or {}).get("so5Leaderboards") or [] if not l["isArena"] and classic(l)
           and (l.get("canCompose") or {}).get("value") and l.get("cutOffDate")
           and dt.datetime.fromisoformat(l["cutOffDate"].replace("Z", "+00:00")) > now + dt.timedelta(minutes=2)
           and any(k in l["slug"] for _, k in COMPS)]  # només les que fa el bot (24/11: EFL/MLS avançaven el tancament)
    if save:
        save_json("sorare_live.json", {"slug": fx["slug"], "gw": fx["gameWeek"],
                                       "cutoff": min((l["cutOffDate"] for l in lbs), default=None)} if lbs else {})
    return fx, lbs


FIXTURE_SLUG = FIXTURE.replace("query {", "query($s: String!) {").replace("so5Fixture(sport: FOOTBALL, type: UPCOMING, eventType: CLASSIC)", "so5Fixture(slug: $s)")
YES = r"s[ií]\W*|yes\W*|ok\W*|endavant\W*|fes-la\W*|fes-les\W*"


def lineup_status(game, cache):
    """Onze oficial d'un partit: primer Sorare; si encara no hi és, FotMob (sovint surt abans, quan el club el publica).
    Retorna None si encara no se sap, o ("sorare", slugs) / ("fotmob", noms)."""
    import datetime as dt
    from bot import fotmob
    gid = game["id"]
    if gid not in cache:
        cache[gid] = None
        try:
            gm = gql(GAME, {"id": gid.split(":", 1)[-1]}, token=token())["football"]["game"]
            if all((gm.get(side) or {}).get("startingLineupAvailable") for side in ("homeFormation", "awayFormation")):
                cache[gid] = ("sorare", {p["slug"] for side in ("homeFormation", "awayFormation") for row in gm[side]["startingLineup"] for p in row})
        except Exception:
            pass
        if cache[gid] is None:
            try:
                names = fotmob.starters((game.get("homeTeam") or {}).get("name") or game.get("home") or "", (game.get("awayTeam") or {}).get("name") or game.get("away") or "",
                                        dt.datetime.fromisoformat(game["date"].replace("Z", "+00:00")))
                if names:
                    cache[gid] = ("fotmob", names)
            except Exception:
                pass
    return cache[gid]


def starts(st, slug, name):
    from bot import fotmob
    if st[0] == "sorare":
        return slug in st[1]
    return any(fotmob.same_player(name, n) for n in st[1])


def gk_arena(gk, final=False):
    FLAT[0] = True  # (11/12, el David: «com que vigila el porter, si és titular ja hi ha un jugador titular») la millor per impacte
    try:
        return _gk_arena(gk, final)
    finally:
        FLAT[0] = False


def _gk_arena(gk, final=False):
    """Arena Beginner amb un porter vigilat que és titular. Els altres 4: primer els titulars confirmats (per impacte),
    i si d'una posició no n'hi ha, els del 80–90% (com el Pro). Poden jugar abans o després del porter, però l'Arena es
    tanca quan comença el primer partit de qualsevol jugador: s'envia 5 min abans d'aquest primer partit (submit_at).
    Amb final=True (en enviar-la), els d'un partit que ja hauria de tenir onze i encara no se sap si juguen, fora.
    Retorna (lb, pick, cap, entry) o None."""
    import datetime as dt
    fx = gql(FIXTURE_SLUG, {"s": gk["fixture"]}, token=token())["so5"]["so5Fixture"]
    set_res(fx.get("gameWeek"))
    arena = next((l for l in fx["so5Leaderboards"] if l["isArena"] and "beginner" in l["slug"]), None)
    if not arena:
        return None
    now = dt.datetime.now(dt.timezone.utc)
    lus = fx.get("mySo5Lineups") or []
    busy = {a["anyCard"]["slug"] for l in lus for a in l["so5Appearances"]}
    # sense repetir jugadors: només els de les alineacions Limited i les Arenes (un jugador pot anar a Rare i a Limited;
    # 7/11: Murić, «no surt cap Arena» perquè també es descartaven els de les alineacions Rare)
    busy_p = {a["anyPlayer"].get("slug") for l in lus for a in l["so5Appearances"]
              if l["so5Leaderboard"].get("isArena") or (l["so5Leaderboard"].get("mainRarityType") or "").lower() == "limited"}
    hi = {n["anyCard"]["slug"] for n in bench(arena["slug"], {"min": 8000})}
    hi9 = {n["anyCard"]["slug"] for n in bench(arena["slug"], {"min": 9000})}
    cache, pool, gkq = {}, [], None
    for i, n in enumerate(bench(arena["slug"]) + bench(arena["slug"], None, ["Goalkeeper"])):
        c, p = n["anyCard"], n["anyPlayer"]
        # Arena Limited: també hi van cartes de raresa superior (Rare, Super Rare, Unique; el David, 4/11: Rrahmani)
        if c["rarityTyped"].lower() not in ("limited", "rare", "super_rare", "unique") or c["slug"] in busy or (p["slug"] in busy_p and p["slug"] != gk["slug"]):
            continue
        g = (n.get("eligiblePlayerGameScores") or [{}])[0] or {}
        game = g.get("anyGame") or {}
        if not game.get("id"):
            continue
        D = dt.datetime.fromisoformat(game["date"].replace("Z", "+00:00"))
        club = (p.get("activeClub") or {}).get("name") or ""
        pos = n.get("position") or p.get("position")
        q = {"card": c["slug"], "xp": c["xp"] or 0, "pic": c.get("pictureUrl"), "name": p["displayName"], "player": p["slug"], "club": club, "pos": pos, "poss": [pos],
             "avg": n.get("avg10") or 0, "idx": i, "grade": (g.get("projection") or {}).get("grade"), "proj": (g.get("projection") or {}).get("score"), "game": game["id"], "date": D,
             "girona": "girona" in club.lower(), "gazza": False, "pct": 90 if c["slug"] in hi9 else 80 if c["slug"] in hi else None}
        q["imp"] = GRADE.get(q["grade"], -1)
        if p["slug"] == gk["slug"]:
            if not gkq or q["xp"] > gkq["xp"]:
                gkq = q
            continue
        if pos == "Goalkeeper" or D < now + dt.timedelta(minutes=10 if not final else 3) or q["girona"] or RES[0] in p["slug"]:
            continue  # el porter és el vigilat; partits ja començats (o a punt) fora; Girona i Gazzaniga: Arena manual del David
        xi = lineup_status(game, cache)
        if xi is not None:
            if not starts(xi, p["slug"], p["displayName"]):
                continue
            q["tier"] = 0  # titular confirmat
            q["src"] = xi[0]
        elif c["slug"] in hi and not (final and D - now < dt.timedelta(minutes=50)):
            q["tier"] = 1  # encara sense onze: 80–90%
        else:
            continue
        pool.append(q)
    if not gkq:
        return None
    # un jugador per carta (la de més XP); ordre: confirmats, després 80–90%; dins de cada grup, impacte i llista
    best = {}
    for q in pool:
        if q["player"] not in best or q["xp"] > best[q["player"]]["xp"]:
            best[q["player"]] = q
    pool = list(best.values())
    pick = build([gkq] + pool, ARENA, ARENA_CAP, "avg", hard=True)
    from collections import Counter
    print(f"::notice title=sorare arena porter::{gkq['name']} (mitj. {gkq['avg']:.0f}) · candidats: "
          + ", ".join(f"{k} {v}" for k, v in Counter(q["pos"] for q in pool).items())
          + " · " + ("arena: " + ", ".join(q["name"] for q in pick) if pick else "cap alineació"))
    if not pick or pick[0] is not gkq:
        return None
    return arena, pick, captain(pick), (arena["format"].get("entryItem") or {}).get("myEntryItemId")


def arena_text(pick, cap):
    return ", ".join(f"{SHORT[sl]} {q['name']}{' ©' if q is cap else ''} ({q['grade'] or '?'}{', titular' if q.get('tier') == 0 else ', 80–90%' if q.get('tier') == 1 else ''})"
                     for sl, q in zip(ARENA, pick)) + f" · {sum(q['avg'] for q in pick):.0f}/260"


def yes_after(ts):
    """Hi ha un «sí» al xat de Telegram després de `ts` (segons)? Mira els missatges encara no llegits pel planificador
    i els «sí» que el planificador ja ha desat (state/sorare_yes.json)."""
    import os
    import re
    import requests
    from bot.web import load_json
    if any(t >= ts for t in load_json("sorare_yes.json", [])):
        return True
    tok, chat = os.getenv("TELEGRAM_BOT_TOKEN"), os.getenv("TELEGRAM_CHAT_ID")
    try:
        r = requests.get(f"https://api.telegram.org/bot{tok}/getUpdates", params={"timeout": 0}, timeout=20).json()
    except Exception:
        return False
    for u in r.get("result", []):
        m = u.get("message") or {}
        if str((m.get("chat") or {}).get("id")) == str(chat) and m.get("date", 0) >= ts and re.fullmatch(YES, (m.get("text") or "").strip().lower()):
            return True
    return False


def gk_retry(wait=True):
    """Manual (sorare.yml cmd=gkretry): torna a mirar els porters vigilats dels partits que encara no han començat (com si
    l'onze acabés de sortir) i, si en surt una Arena, la proposa; amb wait, espera fins a l'hora d'enviar-la i l'envia si
    el David ha dit «sí» (7/11: Murić, quan la proposta havia fallat)."""
    import datetime as dt
    import time as _t
    from bot.web import load_json, save_json
    now = dt.datetime.now(dt.timezone.utc)
    games = sorted({(g["game"], g["date"]) for g in load_json("sorare_gkwatch.json", {}).get("gks", [])
                    if dt.datetime.fromisoformat(g["date"].replace("Z", "+00:00")) > now}, key=lambda x: x[1])
    done = load_json("sorare_gkdone.json", {})
    for gid, d in games:
        done.pop(gid, None)
    save_json("sorare_gkdone.json", done)
    for gid, d in games:
        gk_check(gid, int((dt.datetime.fromisoformat(d.replace("Z", "+00:00")) - now).total_seconds() // 60))
    if not wait:
        return
    st = load_json("sorare_gkarena.json", {})
    for key, v in sorted(st.items(), key=lambda kv: kv[1].get("submit_at", "")):
        if v.get("status") != "proposed":
            continue
        S = dt.datetime.fromisoformat(v["submit_at"])
        w = (S - dt.datetime.now(dt.timezone.utc)).total_seconds()
        if 0 < w < 100 * 60:
            _t.sleep(w)
        if w > -300:
            gk_arena_final(key)


def gk_arena_final(key):
    """5 min abans del primer partit de l'Arena proposada: si el David ha dit «sí», es refà amb les dades del moment
    (titulars confirmats) i s'envia."""
    from bot.web import load_json, save_json
    st = load_json("sorare_gkarena.json", {})
    pend = [(k, v) for k, v in st.items() if k == key and v.get("status") == "proposed"]
    for k, v in pend:
        if not arenas_auto() and not yes_after(v["at"]):
            v["status"] = "no"
            telegram(f"🏟️ Arena amb {v['gk']['name']}: no l'he feta (no he rebut el «sí»).")
            continue
        res = gk_arena(v["gk"], final=True)
        if not res:
            v["status"] = "error"
            telegram(f"⚠️ Arena amb {v['gk']['name']}: ara no surt cap alineació vàlida; no l'he feta.")
            continue
        lb, pick, cap, entry = res
        fx_ = gql(FIXTURE_SLUG, {"s": v["gk"]["fixture"]}, token=token())["so5"]["so5Fixture"]
        set_res(fx_.get("gameWeek"))
        if arena_room(fx_) <= 0:
            v["status"] = "skip"
            telegram(f"🏟️ Arena amb {v['gk']['name']}: no l'envio, ja tens les {gw_cfg(fx_.get('gameWeek')).get('arenas_max')} Arenes de la jornada.")
            continue
        try:
            save_lineup(lb, pick, cap, entry=entry)
            v["status"] = "done"
            telegram(f"✅ Arena feta (100 d'essència): {arena_text(pick, cap)}")
        except Exception as e:
            v["status"] = "error"
            telegram(f"❌ Arena amb {v['gk']['name']}: {str(e)[:300]}")
    save_json("sorare_gkarena.json", st)


def wait_yes(since, until):
    """Espera fins a `until` (UTC) una resposta «sí»/«no» al xat de Telegram (missatges posteriors a `since`)."""
    import datetime as dt
    import os
    import re
    import time
    import requests
    tok, chat = os.getenv("TELEGRAM_BOT_TOKEN"), os.getenv("TELEGRAM_CHAT_ID")
    base = f"https://api.telegram.org/bot{tok}"
    offset = 0
    while dt.datetime.now(dt.timezone.utc) < until:
        r = requests.get(f"{base}/getUpdates", params={"offset": offset, "timeout": 25}, timeout=40).json()
        for u in r.get("result", []):
            offset = u["update_id"] + 1
            m = u.get("message") or {}
            if str((m.get("chat") or {}).get("id")) != str(chat) or m.get("date", 0) < since:
                continue
            t = (m.get("text") or "").strip().lower()
            if re.fullmatch(r"s[ií]\W*|yes\W*|ok\W*|endavant\W*|fes-les\W*", t):
                return True
            if re.fullmatch(r"no\W*", t):
                return False
    return None


# ── Arenes fins a l'últim moment (decisió del David, 6/11) ─────────────────────────────────────────────────────────
# L'Arena es tanca quan comença el primer partit dels seus 5 jugadors. El bot proposa les Arenes possibles a la
# revisió final i abans de cada hora de partits (també amb la Gameweek ja començada), el David diu «sí» (= fins a N
# Arenes) i el bot no les envia fins 6 min abans del primer partit de cada una, refetes amb les dades del moment
# (titulars confirmats; si el del primer partit no és titular, es canvia). Les ja enviades no es toquen.
ARSTATE = "sorare_arenas.json"
ARENA_RAR = ("limited", "rare", "super_rare", "unique")  # a l'Arena Limited hi van també rareses superiors (el David, 4/11)
# (8/12) i a les Rare, també Super Rare i Unique (Rrahmani Super Rare no entrava a l'All Star Rare, que va quedar a 376/370)
RARE_UP = ("rare", "super_rare", "unique")


def _when(q):
    import datetime as dt
    return dt.datetime.fromisoformat(q["date"].replace("Z", "+00:00"))


def arena_props(fx, final=False, approved=(), rar="limited"):
    """Arenes Beginner possibles ara amb les cartes lliures. Retorna (arena, fetes_aprovades, props, dates dels candidats).
    approved: Arenes que el David ja ha aprovat ({"gk", "players"}): es refan primer, amb el mateix porter i, si poden,
    els mateixos jugadors (si un ja no és titular, el bot el canvia). fetes_aprovades = [(pick, cap) o None, ask]."""
    import datetime as dt
    # (21/11) l'Arena Beginner de la raresa: limited (100 d'essència Limited) o rare (100 d'essència Rare)
    arena = next((l for l in fx["so5Leaderboards"] if l["isArena"] and "beginner" in l["slug"]
                  and (l.get("mainRarityType") or "limited").lower() == rar), None)
    if not arena:
        return None, [], [], [], []
    now = dt.datetime.now(dt.timezone.utc)
    lus = fx.get("mySo5Lineups") or []
    busy = {a["anyCard"]["slug"] for l in lus for a in l["so5Appearances"]}
    # jugadors ja alineats: només compten els de les alineacions Limited i les Arenes (un jugador pot anar a Rare i a
    # Limited; 6/11: ter Stegen era a All Star Rare i el bot no el posava a cap Arena)
    busy_p = {a["anyPlayer"].get("slug") for l in lus for a in l["so5Appearances"]
              if (l["so5Leaderboard"].get("isArena") and (l["so5Leaderboard"].get("mainRarityType") or "limited").lower() == rar)
              or (l["so5Leaderboard"].get("mainRarityType") or "").lower() == rar}
    print("::notice title=sorare arenes ocupats::" + ", ".join(sorted(a["anyPlayer"]["displayName"] for l in lus for a in l["so5Appearances"]
                                                                       if a["anyPlayer"].get("slug") in busy_p))[:1500])
    cache, pool = {}, []
    nG = int(gw_cfg(fx.get("gameWeek")).get("girona_arenas" if rar == "limited" else "girona_arenas_rare") or 0)  # Arenes del Girona amb confirmació (20/11)
    global GAZZA_KEEP
    keep_ = GAZZA_KEEP
    if nG:  # els Gazzaniga reservats són precisament per a les Arenes del Girona
        GAZZA_KEEP = 0
    try:
        allq = cards(arena, floor=2000, rarities=ARENA_RAR if rar == "limited" else ("rare", "super_rare", "unique"), skip=busy)
    finally:
        GAZZA_KEEP = keep_
    print("::notice title=sorare arenes porters::" + ", ".join(f"{q['name']} (tier {q['tier']}, {q.get('date')}, carta {'ocupada' if q['card'] in busy else 'lliure'})"
                                                                 for q in allq if q["pos"] == "Goalkeeper")[:1500])
    for q in allq:
        base_p = q["player"].split("#")[0]
        if q["card"] in busy or (base_p in busy_p and not q["gazza"]) or not q.get("date") or (q["girona"] and not q["gazza"] and not nG):
            continue
        D = _when(q)
        if D < now + dt.timedelta(minutes=3 if final else 10):
            continue  # partit començat o a punt
        g = dict(q.get("gobj") or {}, id=q["game"])
        xi = lineup_status(g, cache)
        if xi is not None:
            if not starts(xi, base_p, q["name"]):
                continue  # onze oficial publicat i no hi és
            q = dict(q, tier=0, src=xi[0], xi=True)  # titular confirmat
        elif q["tier"] == 0 and not (final and D - now < dt.timedelta(minutes=50)):
            q = dict(q, tier=1)  # ≥80%, encara sense onze
        else:
            continue  # <80% sense onze, o partit que ja hauria de tenir onze i no se sap
        pool.append(q)
    # (20/11) Arenes del Girona: amb jugadors del Girona (primer) i la resta de partits que comencen a la mateixa hora
    # o més tard (l'Arena es tanca amb el primer partit); les altres Arenes ja no fan servir cap jugador del Girona
    gpool = []
    if nG:
        gir = [q for q in pool if q["girona"]]
        if gir:
            G = min(_when(q) for q in gir)
            # (28/11, el David: «vull tots els jugadors del Girona») només jugadors del Girona
            gpool = [dict(q, tier=-1) for q in pool if q["girona"]]
            GLISTS[rar] = (sorted([q for q in pool if q["girona"]], key=lambda q: -(q.get("proj") or 0)),
                           sorted([q for q in pool if not q["girona"] and _when(q) >= G],
                                  key=lambda q: (q["tier"], -(q.get("proj") or 0), -(q.get("avg15") or q.get("avg") or 0))))
            print(f"::notice title=sorare arena girona {rar}::" + ", ".join(f"{q['name']} ({q['pos'][:3]}, {q.get('grade') or '?'} {q.get('proj') or 0:.1f} prev., mitj. {q['avg']:.0f}{', titular' if q.get('xi') else ''})" for q in GLISTS[rar][0]))
        pool = [q for q in pool if not q["girona"]]
    dates = sorted({_when(q) for q in pool + gpool})
    done_ap = []

    def _drop(got):
        nonlocal pool, gpool
        pool = [q for q in pool if q["player"] not in got]
        gpool = [q for q in gpool if q["player"] not in got]
    for ap in approved:
        src = gpool if ap.get("girona") else pool
        gkq = next((q for q in src if q["player"] == ap["gk"]), None)
        pick = None
        if gkq:
            sub = [gkq] + [dict(q, tier=-2 if q["player"] in ap["players"] else q["tier"]) for q in src if q["pos"] != "Goalkeeper"]
            pick = build(sub, ARENA, ARENA_CAP, "avg", hard=True)
            if pick and pick[0]["player"] != gkq["player"]:
                pick = None
        if pick:
            _drop({q["player"] for q in pick})
            done_ap.append(((pick, captain(pick)), ap))
        else:
            done_ap.append((None, ap))
    gprops = []
    for _ in range(0):  # (28/11) les Arenes del Girona les fa el David a mà amb la llista
        pick = build(gpool, ARENA, ARENA_CAP, "avg", hard=True)
        if not pick:
            break
        gprops.append((pick, captain(pick)))
        _drop({q["player"] for q in pick})
    props = []
    while rar == "limited":  # a Rare només les del Girona (21/11)
        pick = build(pool, ARENA, ARENA_CAP, "avg", hard=True)
        if not pick:
            break
        props.append((pick, captain(pick)))
        _drop({q["player"] for q in pick})
    return arena, done_ap, props, dates, gprops


def _arena_line(i, pick, cap):
    from zoneinfo import ZoneInfo
    first = min(_when(q) for q in pick)
    return (f"   Arena {i} (l'envio a les {(first - __import__('datetime').timedelta(minutes=6)).astimezone(ZoneInfo('Europe/Madrid')):%a %H:%M}): "
            + arena_text(pick, cap))


def _tg_send(text):
    """Envia un missatge per Telegram i en retorna l'id (per saber a quina proposta respon el «sí»)."""
    import os
    import requests
    tok, chat = os.getenv("TELEGRAM_BOT_TOKEN"), os.getenv("TELEGRAM_CHAT_ID")
    try:
        r = requests.post(f"https://api.telegram.org/bot{tok}/sendMessage", json={"chat_id": chat, "text": text[:3900]}, timeout=20).json()
        return (r.get("result") or {}).get("message_id")
    except Exception as e:
        print("::warning title=telegram::" + str(e)[:200])
        return None


def _yes_events():
    """«Sí» rebuts: [(data, id del missatge al qual respon o None)]. Els desats pel planificador i els encara no llegits."""
    import os
    import re
    import requests
    from bot.web import load_json
    ev = [(e["d"], e.get("r")) for e in load_json("sorare_yes2.json", [])]
    ev += [(d, None) for d in load_json("sorare_yes.json", []) if not any(x[0] == d for x in ev)]
    tok, chat = os.getenv("TELEGRAM_BOT_TOKEN"), os.getenv("TELEGRAM_CHAT_ID")
    try:
        for u in requests.get(f"https://api.telegram.org/bot{tok}/getUpdates", params={"timeout": 0}, timeout=20).json().get("result", []):
            m = u.get("message") or {}
            if str((m.get("chat") or {}).get("id")) == str(chat) and re.fullmatch(YES, (m.get("text") or "").strip().lower()):
                ev.append((m.get("date", 0), (m.get("reply_to_message") or {}).get("message_id")))
    except Exception:
        pass
    return ev


def ack_yes():
    """Respon cada «sí» nou amb quina Arena s'enviarà i a quina hora (decisió del David, 7/11). No consumeix els
    missatges (el planificador continua llegint-los); els ja confirmats es desen a state/sorare_yes_ack.json."""
    import datetime as dt
    import os
    import re
    import requests
    from zoneinfo import ZoneInfo
    from bot.web import STATE_LOCK, load_json, save_json
    M = ZoneInfo("Europe/Madrid")
    tok, chat = os.getenv("TELEGRAM_BOT_TOKEN"), os.getenv("TELEGRAM_CHAT_ID")
    ev = {e["m"]: (e["d"], e.get("r")) for e in load_json("sorare_yes2.json", []) if e.get("m")}
    try:
        for u in requests.get(f"https://api.telegram.org/bot{tok}/getUpdates", params={"timeout": 0}, timeout=20).json().get("result", []):
            m = u.get("message") or {}
            if str((m.get("chat") or {}).get("id")) == str(chat) and re.fullmatch(YES, (m.get("text") or "").strip().lower()):
                ev[m["message_id"]] = (m.get("date", 0), (m.get("reply_to_message") or {}).get("message_id"))
    except Exception:
        pass
    with STATE_LOCK:
        acked = set(load_json("sorare_yes_ack.json", []))
        new = {k: v for k, v in ev.items() if k not in acked and v[0] > dt.datetime.now().timestamp() - 20 * 60}  # només els recents (no els d'abans d'això)
        if not new:
            return
        asks = list((load_json(ARSTATE, {}).get("asks") or {}).values())
        gks = list(load_json("sorare_gkarena.json", {}).values())
        for mid, (d, r) in sorted(new.items(), key=lambda kv: kv[1][0]):
            txt = None
            hit = next((a for a in asks if r and a.get("id") == r), None)
            if not hit:  # «sí» sense respondre: la darrera proposta d'abans
                prev = [a for a in asks if a.get("at", 0) <= d and a.get("status") in ("asked", "approved")]
                hit = max(prev, key=lambda a: a["at"], default=None)
                gprev = [g for g in gks if g.get("at", 0) <= d and g.get("status") == "proposed"]
                g = max(gprev, key=lambda g: g["at"], default=None)
                if g and (not hit or g["at"] > hit["at"]):
                    S = dt.datetime.fromisoformat(g["submit_at"]).astimezone(M)
                    txt = f"👍 Rebut el «sí»: l'Arena amb {g['gk']['name']} s'enviarà a les {S:%H:%M} (amb els titulars d'aquell moment)."
                    hit = None
            if hit:
                F = dt.datetime.fromisoformat(hit["first"]).astimezone(M) - dt.timedelta(minutes=6)
                txt = f"👍 Rebut el «sí»: l'Arena amb {hit.get('gk_name') or hit['gk']} s'enviarà a les {F:%H:%M} (amb els titulars d'aquell moment)."
            if not txt:
                txt = "👍 He rebut el «sí», però no trobo cap Arena pendent a la qual correspongui."
            try:
                requests.post(f"https://api.telegram.org/bot{tok}/sendMessage", json={"chat_id": chat, "text": txt, "reply_to_message_id": mid}, timeout=20)
            except Exception:
                pass
            acked.add(mid)
        save_json("sorare_yes_ack.json", sorted(acked)[-100:])


def arenas_go_wait(max_wait_min=50):
    """Manual (sorare.yml cmd=arenasgo): espera fins a 6 min abans del primer partit de les Arenes proposades o
    aprovades i les envia (late_arenas "go"). Per quan l'execució automàtica no hi arriba."""
    import datetime as dt
    import time as _t
    from bot.web import load_json
    st = load_json(ARSTATE, {})
    firsts = sorted({a["first"] for a in (st.get("asks") or {}).values() if a.get("status") in ("asked", "approved") and a.get("first")})
    now = dt.datetime.now(dt.timezone.utc)
    firsts = [f for f in firsts if dt.datetime.fromisoformat(f) > now]
    if not firsts:
        print("::notice title=sorare arenes::cap Arena pendent")
        return
    F = dt.datetime.fromisoformat(firsts[0])
    wait = (F - dt.timedelta(minutes=6) - now).total_seconds()
    if wait > max_wait_min * 60:
        print(f"::notice title=sorare arenes::massa aviat ({F})")
        return
    if wait > 0:
        _t.sleep(wait)
    late_arenas("go", F.isoformat())


def gw_cfg(gw):
    """Excepcions per jornada (config/sorare_gw.json; decisió del David, 13/11)."""
    import json
    try:
        return json.load(open("config/sorare_gw.json")).get(str(gw)) or {}
    except Exception:
        return {}


def arena_room(fx, extra=0):
    """Quantes Arenes més es poden fer aquesta jornada (arenas_max de config/sorare_gw.json menys les ja enviades i
    `extra` compromeses); 99 si no hi ha límit."""
    mx = gw_cfg(fx.get("gameWeek")).get("arenas_max")
    if mx is None:
        return 99
    done = len({l["id"] for l in fx.get("mySo5Lineups") or [] if l["so5Leaderboard"].get("isArena")})
    from bot.web import load_json as _lj
    gdone = sum(1 for a in (_lj(ARSTATE, {}).get("asks") or {}).values() if a.get("girona") and a.get("status") == "done")
    return mx - (done - gdone) - extra


def arenas_auto():
    """Arenes sense confirmació (decisió del David, 7/11: «que faci les arenes sense confirmació meva»).
    config/arenas.json {"auto": true}; amb false es torna a demanar el «sí»."""
    import json
    try:
        return bool(json.load(open("config/arenas.json")).get("auto"))
    except Exception:
        return False


def _ask_arena(text):
    """Missatge de proposta d'Arena amb els botons «Sí, fes-la» / «No» (20/11); torna l'id del missatge."""
    import os
    import secrets
    import requests
    from bot.notify import ask
    from bot.web import STATE_LOCK, load_json, save_json
    mid = ask(text, [])
    if not mid:
        return None
    try:  # l'ordre va dins del botó (20/11: les execucions no veien els botons creats per una altra)
        requests.post(f"https://api.telegram.org/bot{os.getenv('TELEGRAM_BOT_TOKEN')}/editMessageReplyMarkup",
                      json={"chat_id": os.getenv("TELEGRAM_CHAT_ID"), "message_id": mid, "reply_markup": {"inline_keyboard": [[
                          {"text": "✅ Sí, fes-la", "callback_data": f"c:sí@{mid}"}, {"text": "❌ No", "callback_data": f"c:/arenano {mid}"}]]}}, timeout=20)
    except Exception as e:
        print("::warning title=telegram botons::" + str(e)[:200])
    return mid


def late_arenas(kind="prop", at=None):
    FLAT[0] = True  # (11/12) la millor Arena per impacte; només cal un titular confirmat al primer partit
    try:
        return _late_arenas(kind, at)
    finally:
        FLAT[0] = False


def _late_arenas(kind="prop", at=None):
    """Arenes fins a l'últim moment, una a una (decisió del David, 6/11: «només la que em pregunti»).
    kind="prop": per a cada Arena possible amb el jugador del primer partit titular confirmat, un missatge propi; el
    «sí» (en resposta a aquell missatge, o el «sí» que arriba just després de l'última proposta) aprova NOMÉS aquella.
    kind="go": 6 min abans del partit `at`, envia les Arenes aprovades que comencen aleshores, refetes amb el mateix
    porter i els mateixos jugadors si encara poden (si un no és titular, es canvia)."""
    import datetime as dt
    import time
    from bot.web import load_json, save_json
    from zoneinfo import ZoneInfo
    M = ZoneInfo("Europe/Madrid")
    st = load_json(ARSTATE, {})
    slug = st.get("fx") or load_json("sorare_fixture.json", {}).get("slug")
    if not slug:
        return
    fx = gql(FIXTURE_SLUG, {"s": slug}, token=token())["so5"]["so5Fixture"]
    set_res(fx.get("gameWeek"))
    if st.get("fx") != fx["slug"] or "asks" not in st:
        st = {"fx": fx["slug"], "asks": {}}
    asks = st["asks"]
    ev = _yes_events()
    nos = set(load_json("sorare_no.json", []))
    for a in asks.values():  # botó «No» (20/11)
        if a.get("status") == "asked" and a.get("id") in nos:
            a["status"] = "rejected"
    asked = sorted([a for a in asks.values() if a.get("status") == "asked"], key=lambda a: a["at"])
    for a in asked:
        later = [b["at"] for b in asked if b["at"] > a["at"]]
        nxt = min(later) if later else 10 ** 12
        if any(r == a.get("id") for d, r in ev if r) or any(r is None and a["at"] <= d < nxt for d, r in ev):
            a["status"] = "approved"
    approved = [a for a in asks.values() if a.get("status") == "approved"]
    arena, built, props, dates, gprops = arena_props(fx, final=kind == "go", approved=[a for a in approved if a.get("rar", "limited") == "limited"])
    ess = (arena or {}).get("format", {}).get("entryItem") or {}
    # (21/11) Arenes Rare del Girona (Beginner Rare, 100 d'essència Rare): girona_arenas_rare a config/sorare_gw.json
    arena_r, built_r, gprops_r, dates_r = None, [], [], []
    if gw_cfg(fx.get("gameWeek")).get("girona_arenas_rare"):
        arena_r, built_r, _, dates_r, gprops_r = arena_props(fx, final=kind == "go", approved=[a for a in approved if a.get("rar") == "rare"], rar="rare")
    ess_r = (arena_r or {}).get("format", {}).get("entryItem") or {}
    st["kicks"] = sorted({d.isoformat() for d in dates + dates_r} | {a["first"] for a in approved if a.get("first")})
    if kind == "go":
        T = dt.datetime.fromisoformat(at) if at else dt.datetime.now(dt.timezone.utc) + dt.timedelta(minutes=6)
        gone = 0
        for res, ap, arena, ess in [(r_, a_, arena, ess) for r_, a_ in built] + [(r_, a_, arena_r, ess_r) for r_, a_ in built_r]:
            if ap.get("girona"):  # (28/11) les Arenes del Girona les fa el David a mà
                ap["status"] = "skip"
                continue
            first = dt.datetime.fromisoformat(ap["first"])
            if res:
                first = min(first, min(_when(q) for q in res[0]))
            if first > T + dt.timedelta(minutes=2):
                continue
            if not res:
                ap["status"] = "error"
                telegram(f"⚠️ Arena amb {ap.get('gk_name') or ap['gk']}: ara no surt cap alineació vàlida; no l'he feta.")
                continue
            pick, cap = res
            if not ap.get("girona") and arena_room(fx, gone) <= 0:  # límit d'Arenes de la jornada (essència; el David, 13/11)
                ap["status"] = "skip"
                telegram(f"🏟️ Arena amb {ap.get('gk_name') or ap['gk']}: no l'envio, ja tens les {gw_cfg(fx.get('gameWeek')).get('arenas_max')} Arenes de la jornada.")
                continue
            try:
                save_lineup(arena, pick, cap, entry=ess.get("myEntryItemId"))
                gone += 0 if ap.get("girona") else 1
                ap["status"] = "done"
                changed = sorted(set(ap["players"]) ^ {q["player"] for q in pick})
                telegram(f"✅ Arena enviada ({ess.get('quantity') or 100} d'essència): {arena_text(pick, cap)}"
                         + (" · he canviat algun jugador respecte de la proposta (no era titular o n'hi havia un de millor)" if changed else ""))
            except Exception as e:
                ap["status"] = "error"
                telegram(f"❌ Arena amb {ap.get('gk_name') or ap['gk']}: {str(e)[:300]}")
        save_json(ARSTATE, st)
        print(f"::notice title=sorare arenes::go {at}: aprovades {len(approved)}")
        return

    def ready(p):
        f = min(_when(q) for q in p)
        return all(q.get("tier") == 0 for q in p if _when(q) == f)
    sent = 0
    pend_ap = sum(1 for a in asks.values() if a.get("status") == "approved" and not a.get("girona"))
    # (28/11, el David: «millor que enviï la llista de jugadors del Girona ordenats per PS… les faré jo manualment»)
    # quan surt l'onze del Girona: llista dels del Girona (per punts previstos) i dels altres (per si no en pot completar
    # alguna), amb fotos; el bot ja no fa ni pregunta les Arenes del Girona
    from bot.tgimg import card as _tcard, player as _tpl, send_cards as _tsend
    for rar_ in ("limited", "rare"):
        if rar_ not in GLISTS:
            continue
        gir, oth = GLISTS[rar_]
        if not gir or not any(q.get("xi") for q in gir):
            continue  # encara no hi ha l'onze oficial del Girona
        sig = ",".join(q["player"] for q in gir) + "|" + ",".join(q["player"] for q in oth[:16])
        key = "glist:" + rar_
        if st.get(key) == sig:
            continue
        st[key] = sig

        def _row(q):
            conf = q.get("xi")
            sub = " · ".join(x for x in ((q.get("club") or "")[:17], _when_txt(q), f"mitj. {q['avg']:.0f}") if x)
            return _tpl(q["pos"], q["name"] + (" ✓" if conf else ""), sub, f"{q.get('proj') or 0:.0f}" if q.get("proj") else (q.get("grade") or "?"),
                        pic=q.get("pic"), pct="100%" if conf else (f"{q['pct']}%" if q.get("pct") else ""))
        R = "Rare" if rar_ == "rare" else "Limited"
        cards_ = [_tcard(f"Girona · {R}", [_row(q) for q in gir], subtitle="per punts previstos · ✓ = titular confirmat",
                         tag="Girona", tag_col="#dc2626")]
        for i in range(0, min(len(oth), 16), 8):
            cards_.append(_tcard(f"Altres · {R}" + (f" ({i // 8 + 1})" if len(oth) > 8 else ""), [_row(q) for q in oth[i:i + 8]],
                                 subtitle="partits a la mateixa hora o més tard", tag="Reserva", tag_col="#64748b"))
        txt = (f"🏟️ Arenes del Girona ({R}) · l'onze del Girona ja ha sortit. Límit 260.\n"
               + "Girona: " + ", ".join(f"{q['name']} ({q['pos'][:3]}, {q.get('proj') or 0:.0f} prev., mitj. {q['avg']:.0f}{', ✓' if q.get('xi') else ''})" for q in gir)
               + "\nAltres: " + ", ".join(f"{q['name']} ({q['pos'][:3]}, {q.get('club') or ''}, {q.get('proj') or 0:.0f} prev., mitj. {q['avg']:.0f}{', ✓' if q.get('xi') else ''})" for q in oth[:16]))
        if not _tsend(f"Arenes del Girona · {R}", cards_, caption=txt[:1000]):
            _tg_send(txt)
    for pick, cap in props:
        if not ready(pick):
            continue
        if arena_room(fx, pend_ap + sent) <= 0:  # ja hi ha prou Arenes per a l'essència d'aquesta jornada (13/11)
            break
        gk = pick[0]["player"]
        sig = ",".join(sorted(q["player"] for q in pick))
        a = asks.get(gk)
        if a and (a["status"] in ("approved", "done") or (a["status"] == "asked" and a.get("sig") == sig)):
            continue
        first = min(_when(q) for q in pick)
        auto = arenas_auto()
        msg = (f"🏟️ Arena Beginner ({ess.get('quantity') or 100} d'essència) amb {pick[0]['name']}:\n{arena_text(pick, cap)}\n"
               f"El jugador del primer partit ({first.astimezone(M):%a %H:%M}) ja és titular confirmat. "
               + ("La faré (sense confirmació)." if auto else "La faig?")
               + f" L'envio a les {(first - dt.timedelta(minutes=6)).astimezone(M):%H:%M}, refeta amb els titulars del moment.")
        from bot.tgimg import send_lineups
        hhmm = (first - dt.timedelta(minutes=6)).astimezone(M).strftime("%H:%M")
        mid = send_lineups([img_card("Arena Beginner", pick, cap, ARENA, gw=fx.get("gameWeek", ""), num=f"ENVIO {hhmm}",
                                                         subtitle=f"l'envio a les {hhmm} · {sum(q['avg'] for q in pick):.0f}/260",
                                                         footer="✓ = titular confirmat · la resta, 80–90%", tag="Arena", tag_col="#9333ea")],
                         caption=("La faré a les " if auto else "L'envio a les ") + hhmm
                         + f" ({ess.get('quantity') or 100} d'essència), refeta amb els titulars del moment.")
        if not auto:  # (20/11) confirmació amb botons
            mid = _ask_arena(msg)
        elif mid is True or not mid:
            mid = _tg_send(msg) if not mid else None
        asks[gk] = {"id": mid, "at": int(time.time()) - 2, "gk": gk, "gk_name": pick[0]["name"], "players": [q["player"] for q in pick],
                    "first": first.isoformat(), "sig": sig, "status": "approved" if auto else "asked"}
        sent += 1
    save_json(ARSTATE, st)
    print(f"::notice title=sorare arenes::prop: {sent} propostes noves; {len(props)} possibles; aprovades {len(approved)} · "
          + " | ".join(arena_text(p, c) + " · primer partit " + min(_when(q) for q in p).astimezone(M).strftime("%a %d %H:%M")
                       + " (" + ", ".join(q["name"] for q in p if _when(q) == min(_when(x) for x in p)) + ")" for p, c in props)[:2500])


def run(mode="dry", live=False):
    """mode: dry (només proposta), fill (omple/actualitza les alineacions Classic), final (com fill + Arena amb el «sí»).
    live=True: les competicions de la jornada JA COMENÇADA que encara no han tancat (p. ex. l'All Star de seleccions)."""
    import datetime as dt
    import time
    from bot.web import save_json
    dry = mode == "dry"
    LOG.clear()
    if live:
        fx, lbs = live_open()
        if not lbs:
            print("::notice title=sorare jornada en joc::cap competició oberta")
            return []
        fx = dict(fx, cutOffDate=min(l["cutOffDate"] for l in lbs))
        openslugs = {l["slug"] for l in lbs}
        SKIP_EXTRA.clear()
        SKIP_EXTRA.update(a["anyCard"]["slug"] for l in fx.get("mySo5Lineups") or [] if l["so5Leaderboard"]["slug"] not in openslugs
                          for a in l["so5Appearances"])
    else:
        SKIP_EXTRA.clear()
        # (20/11) prioritat: primer el tauler Pro, després In Season i després les Classic (el David: «no ha de preguntar»)
        ins_rep = []
        # (16/12, el David: «Jersey Lovers… vull que sigui la primera a fer-se») especial Jersey Lovers abans de tot
        try:
            from bot import sorarejersey
            j_used, j_rep = sorarejersey.play(dry=dry)
            SKIP_EXTRA.update(j_used)
            ins_rep += j_rep
        except Exception as e:
            ins_rep.append(f"⚠️ Jersey Lovers: {type(e).__name__}: {str(e)[:200]}")
        try:
            from bot import sorareinseason
            sorareinseason.TAKEN = set(SKIP_EXTRA)
            ins_used, ins_rep2 = sorareinseason.play(dry=dry)
            ins_rep += ins_rep2
            SKIP_EXTRA.update(ins_used)
        except Exception as e:
            ins_rep.append(f"⚠️ Pro / In Season: {type(e).__name__}: {str(e)[:200]}")
        fx = gql(FIXTURE, token=token())["so5"]["so5Fixture"]
        set_res(fx.get("gameWeek"))
        save_json("sorare_fixture.json", {"slug": fx["slug"], "gw": fx["gameWeek"], "cutoff": fx["cutOffDate"]})
        lbs = [l for l in fx["so5Leaderboards"] if not l["isArena"] and classic(l)]
        if not dry:
            live_open()  # perquè el planificador sàpiga si hi ha competicions de la jornada en joc encara obertes
    essence = {}
    try:
        for c in gql(ESSENCE, token=token())["currentUser"]["cardShardsChests"]:
            essence[c["rarity"].lower()] = essence.get(c["rarity"].lower(), 0) + c["cardShardsCount"]
    except Exception as e:
        print("::warning title=sorare essència::" + str(e)[:300])
    rare_ess = essence.get("rare")
    gcfg = gw_cfg(fx.get("gameWeek"))
    set_res(fx.get("gameWeek"))
    rare_max = bool(gcfg.get("rare_max"))  # 13/11: «All Star Rare el màxim d'alineacions, no tinc essència per a Arenes»
    lim_max = bool(gcfg.get("limited_max"))  # 13/11: «les màximes alineacions possibles a les dues rareses»
    gir_ok = bool(gcfg.get("girona"))  # 13/11: «es permeten jugadors del Girona, no faré cap Arena»
    floor_min = int(gcfg.get("floor", 2000))
    global FORCE
    FORCE = [f.lower() for f in gcfg.get("force", [])]
    lim_n = int(gcfg.get("limited_n", 4))  # (24/11) nombre d'alineacions d'All Star Limited amb limited_max
    global GAZZA_KEEP
    GAZZA_KEEP = 0 if gir_ok else 2
    girona_rare_allstar = ((rare_ess is not None and rare_ess < 100) or rare_max) and not gcfg.get("girona_keep")
    from zoneinfo import ZoneInfo
    cut = dt.datetime.fromisoformat(fx["cutOffDate"].replace("Z", "+00:00"))
    rep = [f"Sorare · GW{fx['gameWeek']} · tanca {cut.astimezone(ZoneInfo('Europe/Madrid')):%a %d %H:%M}"
           + {"dry": " (PROVA: no envio res)", "fill": "", "final": " · revisió final"}[mode],
           f"Essència: Rare {rare_ess if rare_ess is not None else '?'} · Limited {essence.get('limited', '?')}"
           + (" → Girona permès a All Star Rare" if girona_rare_allstar else "")]
    if not live and ins_rep:
        rep += ins_rep
    used = {"rare": set(), "limited": set()}  # sense repetir jugadors dins de cada raresa (un jugador pot anar a Rare i a Limited)
    plan = []
    # Rare: tantes com pugui (fins a 4 per competició) amb jugadors del ≥80% (el David, 17/11; abans només 1)
    for rarity, total in (("rare", None), ("limited", None)):  # Rare: 1 alineació a la primera competició possible; Limited: fins a 4 per competició
        made = 0
        for name, key in COMPS:
            if total and made >= total:
                break
            if rarity == "rare" and rare_max and name != "All Star":  # tot el Rare a All Star (13/11)
                continue
            lb = next((l for l in lbs if key in l["slug"] and (l["mainRarityType"] or "").lower() == rarity), None)
            if not lb:
                continue
            allstar = name == "All Star"
            # (17/11) a les competicions Limited també hi poden anar cartes de raresa superior (com a les Arenes);
            # una carta ja posada en una altra alineació no es repeteix
            rar_ok = ARENA_RAR if rarity == "limited" else RARE_UP if rarity == "rare" else None
            taken_c = {q["card"] for _, p_, _ in plan for q in p_}
            keep_ = GAZZA_KEEP
            if rarity == "rare" and allstar and girona_rare_allstar:  # (21/11) amb el Girona a All Star Rare, també el Gazzaniga Rare
                GAZZA_KEEP = 0
            try:
                pool = [q for q in cards(lb, rarities=rar_ok, skip=taken_c) if q["player"] not in used[rarity]]
            finally:
                GAZZA_KEEP = keep_
            if allstar and not gir_ok and not (rarity == "rare" and girona_rare_allstar):  # Girona fora (els Gazzaniga Limited que sobren sí)
                pool = [q for q in pool if not q["girona"] or (rarity == "limited" and q["gazza"]) or q.get("gspare")]  # (3/12) ≥3 cartes
            if rarity == "rare" and not allstar:  # el Rare de Gazzaniga es reserva si no va a All Star Rare
                pool = [q for q in pool if not q["gazza"]]
            if name == "U23" and not any(q["pos"] == "Goalkeeper" for q in pool):
                rep.append(f"{lb['displayName']}: no hi ha porter U23 titular (≥80%) → no la faig")
                continue
            n = 0
            while n < (total or 4) - (made if total else 0):
                pick = build(pool, CLASSIC)
                if not pick:
                    break
                same = [i for i, (l_, _, _) in enumerate(plan) if l_ is lb]
                sw = swap_rivals(pick, [plan[i][1] for i in same]) if same else None
                if sw:  # repartir els jugadors entre aquesta alineació i una d'anterior perquè cap tingui rivals
                    pick, oi, newo = sw
                    lvl = ("all", "back", "none")[clean_level(pick)]
                    pick = [dict({k: v for k, v in q.items() if k != "rivals"}, **({"rivals": lvl} if lvl != "all" else {})) for q in pick]
                    newo = [{k: v for k, v in q.items() if k != "rivals"} for q in newo]
                    pi = same[oi]
                    ocap = captain(newo)
                    plan[pi] = (lb, newo, ocap)
                    rep.append(f"🔄 {lb['displayName']}: he intercanviat jugadors amb una alineació anterior per evitar rivals → {describe(newo, ocap)} · {preview(lb, newo, ocap)}")
                cap = captain(pick)
                n += 1; made += 1
                used[rarity] |= {q["player"] for q in pick}
                pool = [q for q in pool if q["player"] not in used[rarity]]
                plan.append((lb, pick, cap))
                rep.append(f"🃏 {lb['displayName']} #{n}: {describe(pick, cap)} · {preview(lb, pick, cap)}")
            # (11/11) jornada en joc (All Star de seleccions): si no surt amb ≥80%, també amb menys i amb rivals ("Endavant")
            maxed = (rare_max and rarity == "rare") or (lim_max and rarity == "limited")
            one = rarity == "limited" and bool(gcfg.get("limited_min"))  # 17/11: «vull completar mínim una» (All Star Limited)
            # (18/12, el David: «per 1 jugador que ens falta no la deixarem de fer») All Star Rare: després de la primera, se
            # n'hi fan més (fins a 4) si només hi falta 1 jugador del ≥80%: aquella casella, amb el de més % que hi hagi
            one_short = rarity == "rare" and allstar and not maxed
            while (n == 0 or (maxed and n < (lim_n if rarity == "limited" else 4)) or (one_short and n < 4)) and allstar and (rarity == "rare" or live or maxed or one):
                # All Star Rare: si no hi ha prou jugadors amb ≥80%, s'agafen els de més % (70%, 60%…), per impacte (el David, 3/11);
                # amb rare_max (13/11), així fins a 4 alineacions
                n0 = n
                # (1/12, el David: «el bot pot repetir jugadors, si és necessari») abans de baixar de franja, un jugador
                # del ≥80% ja alineat pot repetir amb una altra carta seva (mai la mateixa carta)
                # a cada franja també els repetits: un repetit del 80–90% (Kim Min-Su, 1/12) passa davant d'un del 70%
                tries = [(8000, True)] + [(f, True) for f in range(7000, (floor_min if (maxed or one) else 2000) - 1, -1000)]
                for floor, rp_ in tries:
                    pool2 = [dict(q, dup=q["player"] in used[rarity]) for q in cards(lb, floor, rarities=rar_ok, skip={q["card"] for _, p_, _ in plan for q in p_})
                             if rp_ or q["player"] not in used[rarity]]
                    if not (girona_rare_allstar if rarity == "rare" else gir_ok):
                        pool2 = [q for q in pool2 if not q["girona"] or q.get("gspare")]  # (3/12) Girona amb ≥3 cartes
                    if one_short and n0 >= 1 and floor < 8000:
                        # (18/12) les extres d'All Star Rare: els de menys del 80% només a la posició on no n'hi ha prou del
                        # ≥80% (p. ex. un migcampista del 40%); la resta, tots del ≥80%
                        hi_ = [q for q in pool2 if not q.get("tier")]
                        need = {"Goalkeeper": 1, "Defender": 2, "Midfielder": 2, "Forward": 1}
                        short = {ps for ps, k in need.items() if sum(1 for q in hi_ if q["pos"] == ps) < k}
                        pool2 = hi_ + [q for q in pool2 if q.get("tier") and q["pos"] in short]
                    pick = build(pool2, CLASSIC)
                    if pick and one_short and n0 >= 1 and sum(1 for q in pick if q.get("tier")) > 1:
                        pick = None  # com a molt 1 jugador de menys del 80%
                        continue
                    if pick:
                        dup_ = {q["player"] for q in pick} & used[rarity]
                        cap = captain(pick)
                        n += 1; made += 1
                        used[rarity] |= {q["player"] for q in pick}
                        plan.append((lb, pick, cap))
                        low = [q["name"] + f" ({80 - 10 * q['tier']}%)" for q in pick if q.get("tier")]
                        low += [q["name"] + " 🔁" for q in pick if q["player"] in dup_]
                        rep.append(f"🃏 {lb['displayName']} #{n} ({'amb jugadors de menys del 80% o repetits' if low else 'extra'}: {', '.join(low)}): {describe(pick, cap)} · {preview(lb, pick, cap)}")
                        break
                if n == n0:
                    try:
                        rest = [q for q in cards(lb, 2000) if q["player"] not in used[rarity]]
                        from collections import Counter
                        LOG.append(f"   {lb['displayName']}: no surt cap més alineació; queden (≥20%): "
                                   + ", ".join(f"{q['name']} ({q['pos'][:3]}, {80 - 10 * q.get('tier', 0)}%{', Girona' if q['girona'] else ''})" for q in rest)
                                   + " · " + str(dict(Counter(q["pos"] for q in rest))))
                    except Exception:
                        pass
                    break
            # (29/12, el David: «dos alineacions més de Sorare Pro amb els dos Nicky Hogarth que tinc») gk_extra a
            # config/sorare_gw.json: All Star Limited, una alineació extra per cada carta lliure d'aquell porter (forçat a
            # porteria, encara que tingui poc %); la resta, com limited_max (baixant de franja fins a qualsevol %)
            gx = gcfg.get("gk_extra") or {}
            if gx and allstar and rarity == "limited" and not live:
                for _k in range(int(gx.get("n", 1))):
                    pick = None
                    for floor in range(8000, -1, -1000):
                        busy_ = {q["card"] for _, p_, _ in plan for q in p_}
                        pool2 = [q for q in cards(lb, floor, rarities=rar_ok, skip=busy_)
                                 if (q["player"] not in used[rarity] or gx["player"] in q["player"])]
                        if not gir_ok:
                            pool2 = [q for q in pool2 if not q["girona"] or q.get("gspare")]
                        gk_ = [q for q in pool2 if q["pos"] == "Goalkeeper" and gx["player"] in q["player"]]
                        if not gk_:
                            continue
                        pool2 = [q for q in pool2 if q["pos"] != "Goalkeeper"] + gk_[:1]
                        pick = build(pool2, CLASSIC)
                        if pick:
                            break
                    if not pick:
                        rep.append(f"{lb['displayName']}: no surt l'alineació extra amb el porter {gx['player']}")
                        break
                    cap = captain(pick)
                    n += 1; made += 1
                    used[rarity] |= {q["player"] for q in pick if gx["player"] not in q["player"]}
                    plan.append((lb, pick, cap))
                    low = [q["name"] + f" ({80 - 10 * q['tier']}%)" for q in pick if q.get("tier")]
                    rep.append(f"🃏 {lb['displayName']} #{n} (extra amb {gk_[0]['name']}{': ' + ', '.join(low) if low else ''}): {describe(pick, cap)} · {preview(lb, pick, cap)}")
            if n == 0:
                rep.append(f"{lb['displayName']}: no hi ha prou jugadors amb ≥80% per a una alineació")
            elif n < 4 and not total:
                rep.append(f"{lb['displayName']}: {n} alineacions (no queden jugadors per a més)")
    # (27/11, el David: «és impossible fer algun canvi per evitar que juguin junts?») una alineació que encara té
    # rivals prova d'intercanviar un jugador amb una alineació d'una ALTRA competició de la mateixa raresa (p. ex.
    # Champion Limited ↔ All Star Limited), si les dues cartes valen a totes dues competicions i l'altra no empitjora
    try:
        elig = {}

        def ok_in(lb_, card):
            if lb_["slug"] not in elig:
                elig[lb_["slug"]] = {n["anyCard"]["slug"] for n in bench(lb_["slug"]) + bench(lb_["slug"], None, ["Goalkeeper"])}
            return card in elig[lb_["slug"]]
        # (27/11, el David: «i si fa més d'un canvi? no cal que siguin directes») cerca en feix: fins a 3
        # intercanvis encadenats entre totes les alineacions de la mateixa raresa (qualsevol competició);
        # s'accepta si hi ha menys rivals en total i cap alineació empitjora la bonificació respecte de l'inici
        for rar_ in sorted({(o[0]["mainRarityType"] or "").lower() for o in plan}):
            idx = [j for j, o in enumerate(plan) if (o[0]["mainRarityType"] or "").lower() == rar_
                   and "23" not in o[0]["slug"]]
            if not any(clean_level(plan[j][1]) for j in idx) or len(idx) < 2:
                continue
            base = {j: plan[j][1] for j in idx}
            b0 = {j: bonus_bad(base[j], CAP, "avg", False) for j in idx}
            imp0 = sum(q["imp"] for j in idx for q in base[j])

            memo = {}

            def cl(pk):
                key_ = tuple(q["card"] for q in pk)
                if key_ not in memo:
                    memo[key_] = clean_level(pk)
                return memo[key_]

            def score(st):
                return (sum(cl(st[j]) for j in idx),
                        sum(max(0, bonus_bad(st[j], CAP, "avg", False) - b0[j]) for j in idx),
                        imp0 - sum(q["imp"] for j in idx for q in st[j]))

            def moves(st):
                for x in range(len(idx)):
                    for y in range(x + 1, len(idx)):
                        i1, i2 = idx[x], idx[y]
                        p1, p2 = st[i1], st[i2]
                        for k, a in enumerate(p1):
                            if a.get("girona") or a.get("gazza"):
                                continue
                            for m, b_ in enumerate(p2):
                                if b_.get("girona") or b_.get("gazza") or a["player"] == b_["player"]:
                                    continue
                                if not (fits(b_, CLASSIC[k]) and fits(a, CLASSIC[m])):
                                    continue
                                if any(q["player"] == b_["player"] for q in p1) or any(q["player"] == a["player"] for q in p2):
                                    continue
                                if not (ok_in(plan[i1][0], b_["card"]) and ok_in(plan[i2][0], a["card"])):
                                    continue
                                n = dict(st)
                                n[i1] = p1[:k] + [b_] + p1[k + 1:]
                                n[i2] = p2[:m] + [a] + p2[m + 1:]
                                yield n, (plan[i1][0]["displayName"], plan[i2][0]["displayName"], a["name"], b_["name"])
            s0 = score(base)
            beam, best_ = [(s0, base, [])], None
            for depth in range(3):
                nxt = []
                for sc, st, hist in beam:
                    for n, mv in moves(st):
                        nsc = score(n)
                        nxt.append((nsc, n, hist + [mv]))
                        if nsc[0] < s0[0] and nsc[1] == 0 and (best_ is None or (nsc, len(hist)) < (best_[0], len(best_[2]) - 1)):
                            best_ = (nsc, n, hist + [mv])
                nxt.sort(key=lambda t: (t[0][1], t[0][0], t[0][2]))
                beam = nxt[:25]
                if best_ and best_[0][0] == 0:
                    break
            if not best_:
                print("::notice title=rivals sense intercanvi::" + " ; ".join(
                    f"{plan[j][0]['displayName']}: " + ", ".join(f"{q['name']} ({q['pos'][:3]}, {q['club']}, {q['avg']:.0f})" for q in plan[j][1])
                    + f" [{sum(q['avg'] for q in plan[j][1]):.0f}]" for j in idx))
                continue
            strip = lambda L: [{k_: v_ for k_, v_ in q.items() if k_ != "rivals"} for q in L]
            for j in idx:
                if best_[1][j] is not plan[j][1]:
                    np_ = strip(best_[1][j])
                    plan[j] = (plan[j][0], np_, captain(np_))
            rep.append("🔄 Intercanvis per evitar rivals: " + "; ".join(f"{a} ↔ {b} ({c1} ↔ {c2})" for c1, c2, a, b in best_[2]))
            for j in idx:
                if best_[1][j] is not base[j]:
                    rep.append(f"   {plan[j][0]['displayName']}: {describe(plan[j][1], plan[j][2])} · {preview(plan[j][0], plan[j][1], plan[j][2])}")
        # (27/11) si els intercanvis no ho arreglen, canviar un jugador amb rivals per una carta lliure del ≥80% (queden
        # molts jugadors de camp sense alineació: el que limita són els porters). Després dels intercanvis, perquè
        # així no es treu un jugador bo (el David: «Lejeune és més bo que molts i ha quedat fora»)
        for i, (lb_, pick_, cap_) in enumerate(plan):
            lv = clean_level(pick_)
            if lv == 0:
                continue
            r_ = (lb_["mainRarityType"] or "").lower()
            inpl = {q["player"] for l2, p2, _ in plan if (l2["mainRarityType"] or "").lower() == r_ for q in p2}
            incard = {q["card"] for _, p2, _ in plan for q in p2}
            free = [q for q in cards(lb_, rarities=(ARENA_RAR if r_ == "limited" else RARE_UP if r_ == "rare" else None), skip=incard)
                    if q["player"] not in inpl and not q.get("girona") and not q.get("gazza")]
            b0_ = bonus_bad(pick_, CAP, "avg", False)
            best_ = None
            for k, a in enumerate(pick_):
                for c in free:
                    if not fits(c, CLASSIC[k]):
                        continue
                    np_ = pick_[:k] + [c] + pick_[k + 1:]
                    l1 = clean_level(np_)
                    if l1 >= lv or bonus_bad(np_, CAP, "avg", False) > b0_:
                        continue
                    key = (l1, a["imp"] - c["imp"], -(c.get("proj") or 0), -(c.get("avg15") or c.get("avg") or 0), c["idx"])
                    if best_ is None or key < best_[0]:
                        best_ = (key, np_, a, c)
            if best_:
                _, np_, a, c = best_
                np_ = [{k_: v_ for k_, v_ in q.items() if k_ != "rivals"} for q in np_]
                plan[i] = (lb_, np_, captain(np_))
                rep.append(f"🔄 {lb_['displayName']}: {a['name']} → {c['name']} (lliure) per evitar rivals → "
                           f"{describe(np_, plan[i][2])} · {preview(lb_, np_, plan[i][2])}")
                # el jugador que surt torna a entrar en una altra alineació de la mateixa raresa si hi millora algú
                bst = None
                for j, (lb2, p2, _) in enumerate(plan):
                    if j == i or (lb2["mainRarityType"] or "").lower() != r_ or "23" in lb2["slug"] or not ok_in(lb2, a["card"]):
                        continue
                    for m, x in enumerate(p2):
                        if x["imp"] >= a["imp"] or x.get("gazza") or not fits(a, CLASSIC[m]):
                            continue
                        n2 = p2[:m] + [a] + p2[m + 1:]
                        if clean_level(n2) > clean_level(p2) or bonus_bad(n2, CAP, "avg", False) > bonus_bad(p2, CAP, "avg", False):
                            continue
                        if bst is None or a["imp"] - x["imp"] > bst[0]:
                            bst = (a["imp"] - x["imp"], j, n2, x)
                if bst:
                    _, j, n2, x = bst
                    n2 = [{k_: v_ for k_, v_ in q.items() if k_ != "rivals"} for q in n2]
                    plan[j] = (plan[j][0], n2, captain(n2))
                    rep.append(f"🔄 {plan[j][0]['displayName']}: {x['name']} → {a['name']} → "
                               f"{describe(n2, plan[j][2])} · {preview(plan[j][0], n2, plan[j][2])}")
    except Exception as e:
        print(f"::warning title=sorare intercanvi entre competicions::{type(e).__name__}: {str(e)[:200]}")
    # (27/11, el David: «quants jugadors queden de 80-90%?») cartes del ≥80% que no han entrat a cap alineació
    try:
        seen_ = set()
        for lb_, _, _ in plan:
            r_ = (lb_["mainRarityType"] or "").lower()
            if r_ in seen_ or not lb_["displayName"].startswith("All Star"):
                continue
            seen_.add(r_)
            inplan = {q["player"] for l2, p2, _ in plan if (l2["mainRarityType"] or "").lower() == r_ for q in p2}
            left = [q for q in cards(lb_, rarities=(ARENA_RAR if r_ == "limited" else RARE_UP if r_ == "rare" else None)) if q["player"] not in inplan]
            print(f"::notice title=sobrants {r_}::{len(left)} jugadors ≥80% sense alineació: "
                  + ", ".join(f"{q['name']} ({q['pos'][:3]}, {q['club']}{', Girona' if q.get('girona') else ''}{', Gazzaniga' if q.get('gazza') else ''}, {q['avg']:.0f})" for q in left))
    except Exception as e:
        print(f"::warning title=sobrants::{type(e).__name__}: {str(e)[:200]}")
    graded = any(q["grade"] for _, pick, _ in plan for q in pick)
    cards_img, nums = [], {}
    for lb_, pick_, cap_ in plan:
        tot = sum(q["avg"] for q in pick_)
        nums[lb_["slug"]] = nums.get(lb_["slug"], 0) + 1
        cards_img.append(img_card(lb_["displayName"], pick_, cap_, subtitle=f"mitjanes {tot:.0f}/370",
                                  tag=(lb_.get("mainRarityType") or "").capitalize(),
                                  tag_col="#ef4444" if (lb_.get("mainRarityType") or "").lower() == "rare" else "#eab308",
                                  gw=fx["gameWeek"], num=f"ALINEACIÓ #{nums[lb_['slug']]:02d}"))
    if not live:  # (17/12) la imatge de Jersey Lovers, la primera
        try:
            from bot import sorarejersey
            cards_img = list(sorarejersey.IMG) + cards_img
        except Exception:
            pass
    if not plan:
        rep.append("No surt cap alineació.")
    elif not graded:
        rep.append("⏸️ L'impacte previst encara no s'ha publicat: no envio res.")
    elif not dry:
        sync(fx, plan, rep, only={l["slug"] for l in lbs} if live else None, live=live)
        if mode == "final" and not live:  # (8/12) pujar de nivell les cartes de les alineacions amb l'XP de la reserva
            try:
                from bot import sorarexp
                rep.extend(sorarexp.run(go=True))
            except Exception as e:
                rep.append(f"⚠️ XP: {type(e).__name__}: {str(e)[:150]}")
    if live:  # sense Arenes ni porters: només les alineacions d'aquestes competicions
        print("::notice title=sorare::" + " ¶ ".join(rep + LOG)[:60000])
        _send_rep(rep, cards_img)
        return plan
    # Arena Beginner (5 jugadors, límit 260): proposta amb els sobrants Limited (≥80%; sense Girona, excepte els Gazzaniga que sobren dels 2 reservats)
    arena = next((l for l in fx["so5Leaderboards"] if l["isArena"] and "beginner" in l["slug"]), None)
    if arena:
        busy = {a["anyCard"]["slug"] for l in fx.get("mySo5Lineups") or [] if l["so5Leaderboard"]["isArena"] for a in l["so5Appearances"]}
        pool = [q for q in cards(arena) if q["player"] not in used["limited"] and (not q["girona"] or q["gazza"]) and q["card"] not in busy]
        props = []
        while True:
            pick = build(pool, ARENA, ARENA_CAP, "avg", hard=True)
            if not pick:
                break
            props.append((pick, captain(pick)))
            got = {q["player"] for q in pick}
            pool = [q for q in pool if q["player"] not in got]
        lines = [f"   Arena {i}: " + ", ".join(f"{SHORT[sl]} {q['name']}{' ©' if q is cap else ''} ({q['grade'] or '?'})" for sl, q in zip(ARENA, pick))
                 + f" · {sum(q['avg'] for q in pick):.0f}/260 · {preview(arena, pick, cap)}" for i, (pick, cap) in enumerate(props, 1)]
        if mode == "final":
            print("::notice title=sorare::" + " ¶ ".join(rep + LOG)[:60000])
            _send_rep(rep, cards_img)
            gk_watch(fx, [])
            from bot.web import load_json as _lj, save_json as _sj
            if _lj(ARSTATE, {}).get("fx") != fx["slug"]:
                _sj(ARSTATE, {"fx": fx["slug"], "asks": {}})
            late_arenas("prop")  # (6/11) ja no s'espera el «sí» aquí: s'envien 6 min abans del primer partit de cada Arena
            return plan
        if props:
            rep.append(f"🏟️ Arenes possibles: {len(props)} ({len(props) * 100} d'essència). Te les proposaré a la revisió final i abans de cada partit, i només les faré si dius «sí»:")
            rep += lines
        else:
            rep.append("🏟️ Arena: no queden prou jugadors amb ≥80% per a cap Arena")
    gk_watch(fx, rep)
    print("::notice title=sorare::" + " ¶ ".join(rep + LOG)[:60000])
    _send_rep(rep, cards_img)
    return plan


def _send_rep(rep, cards_img):
    """Imatge amb les alineacions i, a sota, només les línies importants (decisió del David, 11/11: menys text).
    Si la imatge falla, el text sencer de sempre."""
    from bot.tgimg import send_lineups
    keep = [l for l in rep[2:] if not l.startswith("🃏") and not l.startswith("   Arena")]
    cap_txt = "\n".join(rep[:2] + keep)
    short = len(cap_txt) <= 1000
    if cards_img and send_lineups(cards_img, caption=cap_txt if short else "\n".join(rep[:2])):
        if not short:
            telegram("\n".join(keep))
        return
    telegram("\n".join(rep))


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("mode", nargs="?", default="dry", choices=["dry", "fill", "final"])
    run(ap.parse_args().mode)
