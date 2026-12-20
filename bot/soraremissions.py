"""Sorare · missions diàries: Decisive Picker (per l'API oficial).

Criteri (com SorareBuddy, decisió del David 29/10): «opcions» = probabilitat de titular × forma.
- Titular: 100% si l'onze oficial ja és publicat i hi surt (Sorare o FotMob), 0% si no hi surt; si encara no hi ha
  onze, el % de SorareInside (filtre del banc de Sorare): només entren els del 80–90%. Els de menys del 80% es
  miren igualment i només entren si surten titulars a l'onze oficial (revisió 15 min abans de cada partit).
- Diverses missions (caps de setmana, Champions): essència → pistes de crafteig → crèdits de mercat → experiència;
  una carta triada en una missió no es fa servir en una altra. Les places que queden buides s'omplen igualment amb
  les cartes que sobren (primer a les d'acció decisiva, després per prioritat).
- Forma: partits amb acció decisiva positiva dels últims 20 (desempat: últims 10 i últims 5); a les missions
  d'estadística («3+ tackles», «2+ shots on target»), partits en què va arribar a la xifra.
Es trien els N millors (N = places de la missió, normalment 3), un per jugador. Els picks d'un partit ja començat
no es toquen. Es revisa al matí i abans de cada partit (amb els onzes oficials) i es canvia un pick si n'hi ha un de
millor (p. ex. el triat no és titular).
Seguretat: només llegeix i posa els picks de la missió (upsertTaskAppearances). Res de comprar, vendre ni diners.
Ús: python -m bot.soraremissions [--dry]
"""
import argparse
import datetime as dt
import json

from bot.notify import telegram
from bot.sorare import gql, token
from bot.web import load_json, save_json

TASKS = """query($r: Rarity!, $sp: Sport!) { currentUser { featuredTasks(rarity: $r, sport: $sp) { __typename id title description
  rewardConfigs { __typename ... on InGameCurrencyRewardConfig { currency amount } ... on CardShardRewardConfig { quantity rarity } } } } }"""
FIX = """query($t: So5State) { so5 { so5Fixture(sport: FOOTBALL, type: $t, eventType: CLASSIC) { slug so5Leaderboards { slug isArena mainRarityType } } } }"""
ODDS = """query($s: String!, $r: RangeInput, $after: String, $pos: [Position!]) { so5 { so5Leaderboard(slug: $s) {
  myBench(first: 50, after: $after, includeUsed: true, starterOddsBasisPointsRange: $r, positions: $pos) { pageInfo { hasNextPage endCursor }
    nodes { ... on ComposeTeamBenchCard { anyPlayer { slug } } } } } } }"""


def si_odds():
    """% de titularitat de SorareInside (el que fa servir Sorare) per jugador: 0.9 (≥90%) o 0.8 (80–89%).
    L'API no el dona directament; es treu amb el filtre del banc d'All Star de la jornada en joc i de la propera."""
    out = {}
    for st in ("LIVE", "UPCOMING"):
        try:
            fx = gql(FIX, {"t": st}, token=token())["so5"]["so5Fixture"]
        except Exception:
            continue
        for lb in (fx or {}).get("so5Leaderboards") or []:
            if lb["isArena"] or "all_star" not in lb["slug"] or lb["mainRarityType"] not in ("limited", "rare", "super_rare", "unique"):
                continue
            for rng, v in (({"min": 8000, "max": 8999}, 0.8), ({"min": 9000}, 0.9)):
                for pos in (None, ["Goalkeeper"]):
                    after = None
                    for _ in range(80):
                        d = gql(ODDS, {"s": lb["slug"], "r": rng, "after": after, "pos": pos}, token=token())["so5"]["so5Leaderboard"]["myBench"]
                        for n in d["nodes"]:
                            if n:
                                out[n["anyPlayer"]["slug"]] = max(out.get(n["anyPlayer"]["slug"], 0), v)
                        if not d["pageInfo"]["hasNextPage"]:
                            break
                        after = d["pageInfo"]["endCursor"]
    # cartes comunes (Set): el mateix filtre al banc dels taulers del Set de futbol (personal i d'equip)
    for mode in ("CAREER", "SQUAD"):
        try:
            sid = gql("""query($m: BoardMode!) { currentUser { setBoard(mode: $m, sport: FOOTBALL) { myCurrentStep { id } } } }""", {"m": mode}, token=token())
            sid = ((sid["currentUser"]["setBoard"] or {}).get("myCurrentStep") or {}).get("id")
        except Exception:
            sid = None
        if not sid:
            continue
        for rng, v in (({"min": 8000, "max": 8999}, 0.8), ({"min": 9000}, 0.9)):
            after = None
            for _ in range(80):
                try:
                    d = gql(SETODDS, {"st": sid, "after": after, "f": {"starterOddsBasisPointsRange": rng}}, token=token())["currentUser"]["step"]["myFilteredBench"]
                except Exception:
                    break
                for n in d["nodes"]:
                    if n:
                        out[n["anyPlayer"]["slug"]] = max(out.get(n["anyPlayer"]["slug"], 0), v)
                if not d["pageInfo"]["hasNextPage"]:
                    break
                after = d["pageInfo"]["endCursor"]
    return out


SETODDS = """query($st: String!, $after: String, $f: BenchFilterInput!) { currentUser { step(id: $st) { myFilteredBench(filters: $f, first: 100, after: $after) {
  pageInfo { hasNextPage endCursor } nodes { ... on ComposeTeamBenchCard { anyPlayer { slug } } } } } } }"""


NBA_FORM = """query($s: String!) { anyPlayer(slug: $s) { displayName ... on NBAPlayer { gameplayTierStars activeInjuries { id }
  l10: averageScore(type: LAST_TEN_PLAYED_SO5_AVERAGE_SCORE) nextDailyFixtureProjectedScore nextClassicFixtureProjectedScore
  anyFutureGameStats(first: 1) { ... on PlayerGameStatsBasketball { anyGame { id date } projectedMinsPlayed projectedPoints projectedRebounds
    projectedAssists projectedSteals projectedBlocks projectedThreePointsMade } } } } }"""
NBA_STAT = {"rebounds": "projectedRebounds", "points": "projectedPoints", "assists": "projectedAssists", "steals": "projectedSteals",
            "blocks": "projectedBlocks", "three": "projectedThreePointsMade", "threes": "projectedThreePointsMade",
            "three_points_made": "projectedThreePointsMade"}


_NBA = {}


_GPROJ = {}


def game_proj(slug, game_id):
    """Punts previstos de Sorare per a un partit concret (NBAPlayer.playerGameScore(gameId).projectedScore)."""
    if not game_id:
        return None
    k = (slug, game_id)
    if k not in _GPROJ:
        _GPROJ[k] = None
        for gid in dict.fromkeys([str(game_id).split(":")[-1], str(game_id)]):
            try:
                d = gql("""query($s: String!, $g: ID!) { anyPlayer(slug: $s) { ... on NBAPlayer { playerGameScore(gameId: $g) { projectedScore } } } }""",
                        {"s": slug, "g": gid}, token=token())
                v = ((d.get("anyPlayer") or {}).get("playerGameScore") or {}).get("projectedScore")
                if v is not None:
                    _GPROJ[k] = v
                    break
            except Exception as e:
                print(f"::warning title=nba proj {slug}::{str(e)[:200]}")
    return _GPROJ[k]


def nba_score(slug, task, game_id=None):
    """NBA: amb les previsions de RotoWire que dona Sorare (no hi ha % de titularitat).
    Retorna (juga, valor, detall): juga = 1 si té minuts previstos i no està lesionat.
    - Daily Picker (mode SCORE: superar la L10 en 7 i fer ≥ 20): valor = punts previstos − max(20, L10 + 7)
      (com més marge, més opcions; si és negatiu, poques).
    - Missions d'estadística («N+ rebounds»…, «X Stars or less»): valor = previsió de l'estadística − N;
      els jugadors amb més estrelles de les permeses, fora."""
    import re
    try:
        if slug not in _NBA:
            _NBA[slug] = gql(NBA_FORM, {"s": slug}, token=token())["anyPlayer"]
        p = _NBA[slug]
    except Exception as e:
        print(f"::warning title=nba {slug}::{str(e)[:300]}")
        return 0, -99, "sense dades"
    fut = next((g for g in p.get("anyFutureGameStats") or [] if g), {}) or {}
    mins = fut.get("projectedMinsPlayed") or 0
    # sense % de titularitat: si RotoWire li preveu punts, juga (com més punts, més minuts)
    plays = 0 if p.get("activeInjuries") or not ((fut.get("projectedPoints") or 0) > 0 or mins > 0) else 1
    desc = task.get("description") or ""
    m = re.search(r"([\d.]+)\s*Stars? or less", desc, re.I)
    if m and (p.get("gameplayTierStars") or 0) > float(m.group(1)):
        return 0, -99, f"{p.get('gameplayTierStars')}★ (massa estrelles)"
    if task.get("mode") == "SCORE":
        l10 = p.get("l10") or 0
        # punts previstos d'AQUEST partit (4/11: «nextClassicFixtureProjectedScore» és el de tota la jornada Classic i
        # donava 36 a Day'Ron Sharpe quan per al partit d'avui Sorare en preveu 23)
        proj = game_proj(slug, game_id)
        if proj is None:
            proj = p.get("nextDailyFixtureProjectedScore") or p.get("nextClassicFixtureProjectedScore") or 0
        thr = max(20, l10 + 7)
        return plays, proj - thr, f"previsió {fut.get('projectedPoints') or 0:.0f} punts reals · {proj:.0f} punts Sorare, cal {thr:.0f} (L10 {l10:.0f})"
    if re.search(r"double[- ]double", desc, re.I) or "double_double" in [a.lower() for a in task.get("decisiveActions") or []]:
        v = sorted([(fut.get("projectedPoints") or 0), (fut.get("projectedRebounds") or 0), (fut.get("projectedAssists") or 0)], reverse=True)
        return plays, v[1] - 10, f"previsió {fut.get('projectedPoints') or 0:.0f} pts / {fut.get('projectedRebounds') or 0:.0f} reb / {fut.get('projectedAssists') or 0:.0f} ast (doble-doble: 2 de 3 ≥10)"
    acts = [a.lower() for a in task.get("decisiveActions") or []]
    key = next((NBA_STAT[a] for a in acts if a in NBA_STAT), None)
    n = re.search(r"(\d+)\+", desc)
    if not key or not n:
        return plays, -99, "missió no reconeguda"
    v = fut.get(key) or 0
    return plays, v - int(n.group(1)), f"previsió {v:.1f} ({key[9:].lower()}), cal {n.group(1)}"


def priority(t):
    """Essència (0) → pistes de crafteig (1) → crèdits de mercat (2) → experiència (3) → altres (4) (decisió del David, 30/10).
    Si la missió no diu les recompenses, es miren a la descripció («Essence», «Clue», «Market credit», «XP»)."""
    d = (t.get("description") or "").lower()
    best = 0 if "essence" in d else 1 if "clue" in d else 2 if "credit" in d else 3 if " xp" in d else 4
    for r in t.get("rewardConfigs") or []:
        cur = (r.get("currency") or "").upper()
        tn = r["__typename"]
        if tn == "CardShardRewardConfig" or "SHARD" in cur or "ESSENCE" in cur:
            best = min(best, 0)
        elif "CLUE" in cur:
            best = min(best, 1)
        elif "CREDIT" in cur or "Credit" in tn or "MARKET" in cur:
            best = min(best, 2)
        elif tn == "ExperienceRewardConfig" or cur.endswith("_XP") or cur == "XP":
            best = min(best, 3)
    return best


TASK = """query($id: ID!, $after: String) { currentUser { task(id: $id) { ... on DecisivePlayerPickerTask { id title description maxAppearancesCount mode rarity expired aasmState decisiveActions decisiveStats { name shortName }
  taskAppearances { id index status anyCard { slug pictureUrl } anyPlayer { displayName slug } game { id date } }
  pickableGames(first: 100, after: $after) { pageInfo { hasNextPage endCursor } nodes { game { id date homeTeam { name } awayTeam { name } } cards { slug xp rarityTyped pictureUrl anyPlayer { displayName slug } } } } } } } }"""
FORM = """query($s: String!) { anyPlayer(slug: $s) { displayName
  ... on Player { allPlayerGameScores(first: 20) { nodes { anyGame { date } ... on PlayerGameScore { positiveDecisiveStats { stat statValue } }
    anyPlayerGameStats { ... on PlayerGameStats { gameStarted minsPlayed %s } } } } } } }"""


def camel(stat):
    a = stat.split("_")
    return a[0] + "".join(x.title() for x in a[1:])


UPSERT = """mutation($input: upsertTaskAppearancesInput!) { upsertTaskAppearances(input: $input) { errors { message } } }"""


_FORM = {}
_DAVG = {}


def davg(slug):
    """Mitjana d'accions decisives dels últims 10 partits jugats (la que mostra Sorare a les missions del Set)."""
    if slug not in _DAVG:
        try:
            _DAVG[slug] = gql("""query($s: String!) { anyPlayer(slug: $s) { ... on Player { averageScore(type: LAST_TEN_PLAYED_AVERAGE_DECISIVE_SCORE) } } }""",
                              {"s": slug}, token=token())["anyPlayer"].get("averageScore") or 0
        except Exception as e:
            print(f"::warning title=davg {slug}::{str(e)[:200]}")
            _DAVG[slug] = 0
    return _DAVG[slug]


def form(slug, stat=None, need=1):
    k = (slug, stat, need)
    if k not in _FORM:  # la mateixa consulta no es repeteix dins d'una execució (límit de peticions de Sorare)
        _FORM[k] = _form(slug, stat, need)
    return _FORM[k]


def _form(slug, stat=None, need=1):
    """(l5, l10, l20, titular10): partits «encertats» als últims 5/10/20 i titularitats dels últims 10.
    Encertat = acció decisiva positiva (Decisive Picker) o, a les missions d'estadística («3+ tackles», «2+ shots on
    target»), haver arribat a la xifra (stat = nom de l'estadística de Sorare, p. ex. won_tackle)."""
    fld = camel(stat) if stat else ""
    try:
        nodes = gql(FORM % fld, {"s": slug}, token=token())["anyPlayer"]["allPlayerGameScores"]["nodes"]
    except Exception as e:
        print(f"::warning title=forma {slug}::{str(e)[:300]}")
        return 0, 0, 0, 0
    now = dt.datetime.now(dt.timezone.utc)
    past = [n for n in nodes if n.get("anyGame") and dt.datetime.fromisoformat(n["anyGame"]["date"].replace("Z", "+00:00")) < now]
    if stat:
        dec = [1 if ((n.get("anyPlayerGameStats") or {}).get(fld) or 0) >= need else 0 for n in past]
    else:
        dec = [1 if any((x.get("statValue") or 0) > 0 for x in n.get("positiveDecisiveStats") or []) else 0 for n in past]
    st = [1 if ((n.get("anyPlayerGameStats") or {}).get("gameStarted") or 0) > 0 else 0 for n in past[:10]]
    return sum(dec[:5]), sum(dec[:10]), sum(dec[:20]), (sum(st) / len(st) if st else 0)


PLAY = """query($r: Rarity, $sp: Sport!) { currentUser { taskGroup(slug: "play") { myTasks(rarity: $r, sport: $sp) { __typename
  ... on DecisivePlayerPickerTask { id title description rarity expired
    rewardConfigs { __typename ... on InGameCurrencyRewardConfig { currency amount } ... on CardShardRewardConfig { quantity rarity } } } } } } }"""


SETQ = """query($sp: Sport!) { currentUser { setPlayTasks(first: 10, sport: $sp) { __typename
  ... on DecisivePlayerPickerTask { id title description rarity expired
    rewardConfigs { __typename ... on InGameCurrencyRewardConfig { currency amount } ... on CardShardRewardConfig { quantity rarity } } } } } }"""


CLAIMQ = """query($sp: Sport!) { currentUser { taskGroup(slug: "play") { myTasks(sport: $sp) { __typename ... on TaskInterface { id title rarity aasmState rewardConfigs { __typename } } } }
  setPlayTasks(first: 20, sport: $sp) { __typename ... on TaskInterface { id title rarity aasmState rewardConfigs { __typename } } } } }"""
# (26/11) les recompenses que són sobres (CardPacksRewardConfig, p. ex. «The 100 Club», quan un jugador del Set fa 100
# punts) no es reclamen: les obre el David («no vull que el reclami perquè ho vull obrir jo»). SAFE_REWARDS: informatiu
SAFE_REWARDS = {"InGameCurrencyRewardConfig", "CardShardRewardConfig", "CardShardsRewardConfig", "CoinRewardConfig",
                "ConversionCreditRewardConfig", "AnyConversionCreditRewardConfig"}
CLAIM = """mutation($t: ID!) { claimTask(input: {taskId: $t}) { errors { message } task { ... on TaskInterface { aasmState } }
  rewards { __typename ... on CardShardsReward { quantity rarity } ... on InGameCurrencyReward { coinAmount config { ... on InGameCurrencyRewardConfig { currency amount } } }
    ... on CoinReward { coinAmount } ... on AnyConversionCreditReward { config { ... on ConversionCreditRewardConfig { percentageDiscount } } } } } }"""
CUR = {"XP": "XP", "CRAFT_CLUE": "pistes de crafteig", "GEM": "gemmes", "WHEEL_TICKET": "tiquets de ruleta", "ENERGY": "energia", "SHOP_COIN": "monedes"}


def reward_text(rs):
    """Recompenses reclamades → «150 d'essència Rare, 600 XP Limited»."""
    out = []
    for r in rs or []:
        t = r.get("__typename")
        if t == "CardShardsReward":
            out.append(f"{r['quantity']} d'essència {r['rarity'].replace('_', ' ').title()}")
        elif t == "InGameCurrencyReward":
            c = (r.get("config") or {}).get("currency") or ""
            n = r.get("coinAmount") or (r.get("config") or {}).get("amount")
            what = next((v for k, v in CUR.items() if k in c), c.lower().replace("_", " "))
            rar = next((x.title() for x in ("LIMITED", "RARE", "SUPER_RARE", "UNIQUE", "COMMON") if c.startswith(x)), "")
            out.append(f"{n} {what}{' ' + rar.replace('_', ' ') if rar else ''}")
        elif t == "CoinReward":
            out.append(f"{r['coinAmount']} monedes")
        elif t == "AnyConversionCreditReward":
            out.append(f"crèdit de mercat {((r.get('config') or {}).get('percentageDiscount') or 0) * 100:.0f}%")
        else:
            out.append(t.replace("Reward", "").lower())
    return ", ".join(out) or "sense recompensa (cap pick encertat)"


DSTAT = {"goals": "gol", "goal": "gol", "goal_assist": "assist.", "assist": "assist.", "assists": "assist.", "clean_sheet_60": "porteria 0",
         "clean_sheet": "porteria 0", "penalty_save": "penal aturat", "last_man_tackle": "últim home", "clearance_off_line": "salvada sota pals",
         "assist_penalty_won": "penal provocat", "penalty_won": "penal provocat"}


SNAME = {"accurate_pass": "passades bones", "was_fouled": "faltes rebudes", "duel_won": "duels guanyats", "goals": "gols",
         "won_tackle": "entrades guanyades", "ontarget_scoring_att": "xuts a porta", "total_scoring_att": "xuts", "goal_assist": "assistències",
         "big_chance_created": "ocasions creades", "interception_won": "intercepcions", "saves": "aturades", "fouls": "faltes"}


def pick_stats(sport, task, a):
    """(5/12, el David) què ha fet el jugador d'un pick d'una missió acabada: «2 gol», «57 passes», «34 pts»…"""
    slug, gid = (a.get("anyPlayer") or {}).get("slug"), ((a.get("game") or {}).get("id") or "").split(":")[-1]
    if not slug or not gid:
        return ""
    try:
        if sport == "NBA":
            d = gql("""query($s: String!, $g: ID!) { anyPlayer(slug: $s) { ... on NBAPlayer { playerGameScore(gameId: $g) { score } } } }""",
                    {"s": slug, "g": gid}, token=token())
            sc = ((d.get("anyPlayer") or {}).get("playerGameScore") or {}).get("score")
            return f"{sc:.0f} pts" if sc is not None else ""
        stats = task.get("decisiveStats") or []
        fields = " ".join(camel(x["name"]) for x in stats if x.get("name"))
        d = gql("""query($s: String!, $g: ID!) { anyPlayer(slug: $s) { ... on Player { playerGameScore(gameId: $g) { score
                  ... on PlayerGameScore { positiveDecisiveStats { stat statValue } anyPlayerGameStats { ... on PlayerGameStats { minsPlayed %s } } } } } } }""" % fields,
                {"s": slug, "g": gid}, token=token())
        g = (d.get("anyPlayer") or {}).get("playerGameScore") or {}
        st = g.get("anyPlayerGameStats") or {}
        if stats:  # missió d'estadística: el valor de l'estadística
            return ", ".join(f"{st.get(camel(x['name'])) or 0} {SNAME.get(x['name'], x.get('shortName') or x['name'])}" for x in stats if x.get("name"))
        pos = [f"{int(x['statValue'])} {DSTAT.get(x['stat'], x['stat'].replace('_', ' '))}" for x in g.get("positiveDecisiveStats") or [] if x.get("statValue")]
        if pos:
            return ", ".join(pos)
        if not st.get("minsPlayed"):
            return "no ha jugat"
        return "cap acció decisiva" + (f" · {g['score']:.0f} pts" if g.get("score") is not None else "")
    except Exception as e:
        print(f"::warning title=missió estadístiques::{slug}: {str(e)[:150]}")
        return ""


def claim_done(rep):
    """Reclama les recompenses de les missions acabades (COMPLETED): mentre no es reclamen, Sorare no dona les noves
    (p. ex. el «Decisive Picker» de l'1/11 no va sortir fins que el David va reclamar les d'ahir)."""
    n = 0
    for sport in ("FOOTBALL", "NBA"):
        try:
            d = gql(CLAIMQ, {"sp": sport}, token=token())["currentUser"]
        except Exception as e:
            rep.append(f"⚠️ reclamar {sport}: {str(e)[:150]}")
            continue
        seen_ = set()  # (20/12) la mateixa missió pot sortir a myTasks i a setPlayTasks: es reclamava dues vegades
        for t in (d["taskGroup"]["myTasks"] or []) + (d["setPlayTasks"] or []):
            if t.get("aasmState") != "COMPLETED" or not t.get("id"):
                continue
            tid_ = t["id"].split(":")[-1]
            if tid_ in seen_:
                continue
            seen_.add(tid_)
            kinds = {r.get("__typename") for r in t.get("rewardConfigs") or []}
            if any("Pack" in k for k in kinds):  # sobre («The 100 Club», CardPacksRewardConfig): l'obre el David (26/11)
                left = load_json("sorare_left_rewards.json", []) or []
                if t["id"] not in left:
                    rep.append(f"📦 {t.get('title')}: recompensa per obrir tu (no la reclamo) — {', '.join(sorted(kinds)) or '?'}")
                    save_json("sorare_left_rewards.json", (left + [t["id"]])[-200:])
                continue
            tk = None
            try:  # abans de reclamar, l'estat final dels picks per al resum del matí (12/11)
                from bot import digest
                tk = gql(TASK, {"id": t["id"].split(":")[-1]}, token=token())["currentUser"]["task"]
                if tk:
                    digest.mission(tk, sport, (t.get("rarity") or "set").lower(), tk.get("taskAppearances") or [])
            except Exception as e:
                print(f"::warning title=resum::{str(e)[:120]}")
            ok, err, got = False, "", ""
            for tid in (t["id"].split(":")[-1], t["id"]):
                try:
                    r = gql(CLAIM, {"t": tid}, token=token())["claimTask"]
                    if not r["errors"]:
                        ok, got = True, reward_text(r.get("rewards"))
                        break
                    err = r["errors"][0]["message"]
                except Exception as e:
                    err = str(e)[:150]
            if ok:
                n += 1
                rep.append(f"🎁 {t.get('title')} ({(t.get('rarity') or 'Set').replace('_', ' ')}{', NBA' if sport == 'NBA' else ''}): {got}")
                try:  # (5/12, el David) qui l'ha completada i què ha fet, també en imatge
                    from bot.digest import _ok
                    pl = []
                    for a in sorted((tk or {}).get("taskAppearances") or [], key=lambda a: a.get("index", 0)):
                        if not a:
                            continue
                        b_ = pick_stats(sport, tk, a)
                        pl.append({"name": a["anyPlayer"]["displayName"], "pic": (a.get("anyCard") or {}).get("pictureUrl"),
                                   "ok": _ok(a.get("status")), "badge": b_, "status": a.get("status")})
                    if pl:
                        DONE_IMG.append({"kind": "mission", "title": t.get("title") or "Missió", "tag": (t.get("rarity") or "Set") + (" · NBA" if sport == "NBA" else ""),
                                         "won": True, "res": "RECLAMADA", "desc": f"{(tk or {}).get('description') or ''} · {got}".strip(" ·"), "players": pl})
                        who = ", ".join(f"{p_['name']}{' (' + p_['badge'] + ')' if p_['badge'] else ''}" for p_ in pl if p_["ok"]) \
                            or ", ".join(f"{p_['name']}{' (' + p_['badge'] + ')' if p_['badge'] else ''}" for p_ in pl)
                        rep[-1] += f" · {who}"
                except Exception as e:
                    print(f"::warning title=missió reclamada::{str(e)[:150]}")
                try:
                    from bot import digest
                    digest.event(rep[-1])
                except Exception:
                    pass
            else:
                rep.append(f"⚠️ no he pogut reclamar {t.get('title')}: {err[:150]}")
    if DONE_IMG:  # (5/12) imatge de les missions reclamades: qui ha encertat (✅) i què ha fet
        try:
            from bot.tgimg import send_digest
            send_digest("🎁 Missions reclamades", list(DONE_IMG), caption="\n".join(r for r in rep if r.startswith("🎁"))[:1000])
        except Exception as e:
            print(f"::warning title=missions imatge::{str(e)[:150]}")
        DONE_IMG.clear()
    return n


DONE_IMG = []


def list_tasks(rep):
    """Totes les missions de la pestanya «Play» (featuredTasks només en dona algunes: p. ex. no hi surt «Shot» Limited)."""
    out, seen = [], set()
    for sport in ("FOOTBALL", "NBA"):  # MLB: fora de temporada (es pot afegir quan torni)
        for rarity in ("limited", "rare", "super_rare", "unique"):
            found = []
            for q, path in ((PLAY, ("taskGroup", "myTasks")), (TASKS, ("featuredTasks",))):
                try:
                    d = gql(q, {"r": rarity, "sp": sport}, token=token())["currentUser"]
                    for k in path:
                        d = d[k]
                    found += [t for t in d if t.get("__typename") == "DecisivePlayerPickerTask" and t.get("id") and not t.get("expired")]
                except Exception as e:
                    rep.append(f"⚠️ {sport} {rarity}: {str(e)[:150]}")
            if rarity == "limited":  # missions diàries del Set (cartes comunes; decisió del David, 30/10)
                try:
                    d = gql(SETQ, {"sp": sport}, token=token())["currentUser"]["setPlayTasks"]
                    found += [dict(t, rarity="common", setmission=True) for t in d
                              if t.get("__typename") == "DecisivePlayerPickerTask" and t.get("id") and not t.get("expired")]
                except Exception as e:
                    rep.append(f"⚠️ {sport} Set: {str(e)[:150]}")
            for t in found:
                if t["id"] not in seen:
                    seen.add(t["id"])
                    out.append((priority(t), "common (Set)" if t.get("setmission") else rarity, dict(t, sport=sport)))
    out.sort(key=lambda x: x[0])  # essència → pistes → crèdits de mercat → experiència
    return out


def run(dry=False):
    from bot.sorarelineup import lineup_status, starts
    import re as _re
    import zoneinfo
    MAD = zoneinfo.ZoneInfo("Europe/Madrid")
    now = dt.datetime.now(dt.timezone.utc)
    rep, games_seen = [], []
    if not dry:
        claim_done(rep)  # primer reclamar les acabades perquè surtin les noves
    all_tasks = list_tasks(rep)
    odds = si_odds() if all_tasks else {}
    used_cards = set()
    PRI = {0: "essència", 1: "pistes de crafteig", 2: "crèdits de mercat", 3: "experiència", 4: "altres"}
    plans = []
    for pri, rarity, t in all_tasks:
        tid = t["id"].split(":")[-1]
        task = gql(TASK, {"id": tid}, token=token())["currentUser"]["task"]
        # (29/11) totes les pàgines de partits (abans 60, sense passar pàgina; al Set es perdien cartes per una pàgina tallada)
        try:
            pg = (task or {}).get("pickableGames") or {}
            for _ in range(30):
                if not (pg.get("pageInfo") or {}).get("hasNextPage"):
                    break
                nxt = gql(TASK, {"id": tid, "after": pg["pageInfo"]["endCursor"]}, token=token())["currentUser"]["task"]["pickableGames"]
                task["pickableGames"]["nodes"] += nxt.get("nodes") or []
                pg = nxt
            print(f"::notice title=missions partits::{task.get('title')}: {len((task.get('pickableGames') or {}).get('nodes') or [])} partits, "
                  f"{sum(len(n.get('cards') or []) for n in (task.get('pickableGames') or {}).get('nodes') or [])} cartes")
        except Exception as e:
            print(f"::warning title=missions pàgines::{str(e)[:150]}")
        nba = t["sport"] == "NBA"
        if task and not dry:  # estat dels picks per al resum del matí (12/11)
            try:
                from bot import digest
                digest.mission(task, t["sport"], rarity, task.get("taskAppearances") or [])
            except Exception as e:
                print(f"::warning title=resum::{str(e)[:120]}")
        if task.get("expired"):
            continue  # caducada (la d'ahir)
        if task.get("mode") != "DECISIVE" and not nba:
            rep.append(f"ℹ️ {task['title']} ({rarity}): {task['description']} — mode {task.get('mode')}, no la toco")
            continue
        stat = (task.get("decisiveActions") or [None])[0] if not nba else None
        mneed = _re.search(r"(\d+)\+", task.get("description") or "")
        need = int(mneed.group(1)) if (stat and mneed) else 1
        n_max = task["maxAppearancesCount"]
        apps = {a["index"]: a for a in task["taskAppearances"]}

        def started(a):
            return dt.datetime.fromisoformat(a["game"]["date"].replace("Z", "+00:00")) <= now + dt.timedelta(minutes=2) or a["status"] != "READY"
        locked = {i: a for i, a in apps.items() if started(a)}
        used_cards |= {a["anyCard"]["slug"] for a in locked.values()}
        cache, cand = {}, {}
        for gnode in task["pickableGames"]["nodes"]:
            g = gnode["game"]
            D = dt.datetime.fromisoformat(g["date"].replace("Z", "+00:00"))
            if D <= now + dt.timedelta(minutes=2):
                continue
            if len(locked) < n_max:  # si totes les places ja estan en joc, no cal tornar-hi fins a les missions noves (el David, 6/11)
                games_seen.append(g["date"])
            for c in gnode["cards"]:
                p = c["anyPlayer"]
                if any(a["anyPlayer"]["slug"] == p["slug"] for a in locked.values()):
                    continue
                if p["slug"] not in cand or (c.get("xp") or 0) > cand[p["slug"]]["xp"]:
                    cand[p["slug"]] = {"slug": p["slug"], "name": p["displayName"], "card": c["slug"], "xp": c.get("xp") or 0, "game": g, "date": D}
        for q in (cand.values() if nba else []):
            plays, margin, info = nba_score(q["slug"], task, (q.get("game") or {}).get("id"))
            q.update(l5=0, l10=0, l20=0, tit=float(plays), confirmed=False, chance=margin if plays else -99, info=info, margin=margin)
        for q in (cand.values() if not nba else []):
            l5, l10, l20, st10 = form(q["slug"], stat, need)
            xi = lineup_status(q["game"], cache)
            # titular: amb l'onze oficial, 100% o 0%; si no, el % de SorareInside (només compten els del 80–90%)
            tit = (1.0 if starts(xi, q["slug"], q["name"]) else 0.0) if xi else odds.get(q["slug"], 0.0)
            q.update(l5=l5, l10=l10, l20=l20, tit=tit, confirmed=bool(xi), chance=tit * l20 / 20)
        ranked = sorted(cand.values(), key=lambda q: (-q["chance"], -(q.get("davg") or 0), -q["l10"], -q["l5"], q["date"]))
        free = [i for i in range(n_max) if i not in locked]
        want = []
        for q in ranked:  # 1a passada: només els que juguen (80–90% o titulars a l'onze oficial)
            if q["tit"] > 0 and q["card"] not in used_cards and len(want) < len(free):
                want.append(q)
                used_cards.add(q["card"])
        plans.append(dict(task=task, tid=tid, pri=pri, rarity=rarity, nba=nba, stat=stat, need=need, n_max=n_max, apps=apps, locked=locked,
                          free=free, ranked=ranked, want=want, extra=set()))
    # 2a passada (decisió del David, 30/10): les places que queden buides s'omplen igualment amb les cartes que sobren
    # («per si de cas», p. ex. suplents que poden entrar a la segona part). Primer a les missions d'acció decisiva
    # (un suplent té més opcions de fer una acció decisiva que no pas xuts o tackles), després per prioritat.
    # Una carta sobrant que ja és en una altra missió s'hi queda (si no, aquella missió no la deixa anar i aquesta
    # falla cada vegada amb «You can't pick a card used in a picker»; 1/11, Decisive Picker Super Rare).
    held_by = {}
    for pl in plans:
        for i in pl["free"]:
            if i in pl["apps"]:
                held_by[pl["apps"][i]["anyCard"]["slug"]] = pl["tid"]
    for pl in sorted(plans, key=lambda pl: (0 if (not pl["stat"] and not pl["nba"]) else 1, pl["pri"])):
        rest = sorted([q for q in pl["ranked"] if q["card"] not in used_cards and q not in pl["want"]
                       and held_by.get(q["card"], pl["tid"]) == pl["tid"]],
                      key=lambda q: (-(q.get("margin", 0) if pl["nba"] else 0), -(q.get("davg") or 0), -q["l20"], -q["l10"], -q["l5"], q["date"]))
        for q in rest:
            if len(pl["want"]) >= len(pl["free"]):
                break
            pl["want"].append(q)
            pl["extra"].add(q["slug"])
            used_cards.add(q["card"])
    pending = []
    for pl in sorted(plans, key=lambda pl: pl["pri"]):
        task, tid, nba, stat, need, apps, locked, free, want = (pl[k] for k in ("task", "tid", "nba", "stat", "need", "apps", "locked", "free", "want"))
        cur = {i: apps[i] for i in free if i in apps}
        cur_slugs = {a["anyPlayer"]["slug"] for a in cur.values()}
        want_slugs = {q["slug"] for q in want}
        line = [f"🎯 {'🏀 ' if nba else ''}{task['title']} ({pl['rarity']}, {pl['n_max']} places, recompensa: {PRI[pl['pri']]}): {task['description']}"]
        for i, a in sorted(locked.items()):
            line.append(f"   🔒 {a['anyPlayer']['displayName']} ({a['status'].lower()})")
        if cur:
            line.append("   ara triats: " + ", ".join(a["anyPlayer"]["displayName"] for a in cur.values()))
        shown = [q for q in pl["ranked"] if q["slug"] in want_slugs] + [q for q in pl["ranked"] if q["slug"] not in want_slugs][:3]
        for q in shown:
            M = q["date"].astimezone(MAD)
            mark = ("🔸" if q["slug"] in pl["extra"] else "✅") if q["slug"] in want_slugs else "·"
            if nba:
                line.append(f"   {mark} {q['name']} · {M:%H:%M} · {q['info']}{'' if q['tit'] else ' · no juga'}")
                continue
            line.append(f"   {mark} {q['name']} · {M:%H:%M} · titular {q['tit'] * 100:.0f}%{' (onze oficial)' if q['confirmed'] else ' (SorareInside)'}"
                        + (f" · mitjana decisiva (10) {q['davg']:.0f}" if q.get("davg") is not None else
                           f" · {(str(need) + '+ ' + stat) if stat else 'decisiu'} {q['l5']}/5 {q['l10']}/10 {q['l20']}/20 · opcions {q['chance'] * 100:.0f}%"))
        if pl["extra"]:
            line.append("   🔸 = carta que sobrava, posada per si de cas")
        if want_slugs != cur_slugs and want:
            keep = {i: a for i, a in cur.items() if a["anyPlayer"]["slug"] in want_slugs}
            new = [q for q in want if q["slug"] not in {a["anyPlayer"]["slug"] for a in keep.values()}]
            slots = [i for i in free if i not in keep]
            payload = [{"index": i, "cardSlug": q["card"], "gameId": q["game"]["id"].split(":")[-1]} for i, q in zip(slots, new)]
            payload += [{"index": i, "cardSlug": a["anyCard"]["slug"], "gameId": a["game"]["id"].split(":")[-1]} for i, a in keep.items()]  # id sense «Game:»
            if dry:
                line.append("   (prova) canviaria: " + ", ".join(q["name"] for q in new) + (" en lloc de " + ", ".join(a["anyPlayer"]["displayName"] for i, a in cur.items() if i not in keep) if len(cur) > len(keep) else ""))
            else:
                pending.append({"task": task, "tid": tid, "payload": payload, "line": line, "rarity": pl["rarity"], "pl": pl})
        else:
            if not want and not cur and not locked:
                continue  # cap carta d'aquesta raresa/esport: no cal dir res
            line.append("   sense canvis")
        rep.append(line)
    # Una carta només pot ser en una missió: si la que volem encara és en una altra, primer s'ha de canviar aquella.
    # Es repeteix fins que tot entra; si es queden encallades (intercanvi), s'alliberen les cartes posant només els
    # picks que no xoquen i es torna a provar.
    # Cartes que volem i que són a una altra missió que no té canvis pendents (p. ex. aquella missió ja no vol
    # ningú): primer es treuen d'allà, deixant-hi la resta dels seus picks (1/11: «You can't pick a card used in a picker»).
    wanted = {x["cardSlug"]: p_ for p_ in pending for x in p_["payload"]}
    pend_tids = {p_["tid"] for p_ in pending}
    for pl in plans:
        if pl["tid"] in pend_tids:
            continue
        cur = {i: pl["apps"][i] for i in pl["free"] if i in pl["apps"]}
        clash = [i for i, a in cur.items() if a["anyCard"]["slug"] in wanted]
        if clash and not dry:
            keep = [{"index": i, "cardSlug": a["anyCard"]["slug"], "gameId": a["game"]["id"].split(":")[-1]}
                    for i, a in cur.items() if i not in clash]  # com a la resta: només les places de partits no començats
            try:
                d = gql(UPSERT, {"input": {"taskId": pl["task"]["id"], "taskAppearances": keep}}, token=token())["upsertTaskAppearances"]
                print(f"::notice title=missions::alliberades {len(clash)} cartes de {pl['task']['title']} ({pl['rarity']})"
                      + (f" — {d['errors'][0]['message']}" if d.get("errors") else ""))
            except Exception as e:
                print(f"::warning title=missions::no he pogut alliberar cartes de {pl['task']['title']}: {str(e)[:150]}")

    def upsert(p_, payload):
        d = gql(UPSERT, {"input": {"taskId": p_["task"]["id"], "taskAppearances": payload}}, token=token())["upsertTaskAppearances"]
        if d.get("errors"):
            raise RuntimeError("; ".join(e["message"] for e in d["errors"]))
    for rnd in range(6):
        progress, errs = False, {}
        for p_ in [p_ for p_ in pending if not p_.get("done")]:
            try:
                upsert(p_, p_["payload"])
                p_["done"], progress = True, True
            except Exception as e:
                errs[id(p_)] = str(e)
                p_["err"] = str(e)[:200]
        if all(p_.get("done") for p_ in pending):
            break
        if not progress:
            for p_ in [p_ for p_ in pending if not p_.get("done")]:
                held = {a["anyCard"]["slug"] for a in gql(TASK, {"id": p_["tid"]}, token=token())["currentUser"]["task"]["taskAppearances"]}
                wanted_elsewhere = {x["cardSlug"] for o_ in pending if o_ is not p_ for x in o_["payload"]}
                if held & wanted_elsewhere:  # treu d'aquesta missió les cartes que una altra necessita
                    try:
                        upsert(p_, [x for x in p_["payload"] if x["cardSlug"] in held and x["cardSlug"] not in wanted_elsewhere]
                               or [x for x in p_["payload"] if x["cardSlug"] not in wanted_elsewhere][:1])
                    except Exception:
                        pass
    for p_ in pending:
        if p_.get("done"):
            after = gql(TASK, {"id": p_["tid"]}, token=token())["currentUser"]["task"]["taskAppearances"]
            p_["picks"] = [a["anyPlayer"]["displayName"] for a in sorted(after, key=lambda a: a["index"])]
            p_["after"] = sorted(after, key=lambda a: a["index"])
            p_["line"].append("   ✅ picks ara: " + ", ".join(p_["picks"]))
        else:
            p_["line"].append(f"   ❌ no he pogut posar els picks: {p_.get('err')}")
    rep[:] = ["\n".join(r) if isinstance(r, list) else r for r in rep]
    save_json("sorare_missions.json", {"games": sorted(set(games_seen)), "at": now.isoformat()})
    msg = "Sorare · missions" + (" (prova)" if dry else "") + "\n" + ("\n".join(rep) or "Cap missió de Decisive Picker avui.")
    for k, r in enumerate(rep):  # una anotació per missió (cada anotació es talla als ~4000 caràcters)
        print(f"::notice title=missió {k + 1}::" + r.replace("\n", " ¶ ")[:3900])
    if dry:
        telegram(msg)
        return
    # Telegram curt (el David rebia massa avisos, 1/11): només les missions on han canviat els jugadors respecte
    # de l'últim avís, les recompenses reclamades i els errors. El detall complet queda a les anotacions.
    sent = load_json("sorare_missions_sent.json", {})
    short = [r for r in rep if r.startswith("🎁")]
    blocks = []  # imatge (decisió del David, 11/11): una franja per missió amb les cartes triades
    for p_ in pending:
        if p_.get("done") and p_.get("picks") is not None:
            if sorted(sent.get(p_["tid"], [])) != sorted(p_["picks"]):
                short.append(f"🎯 {p_['task']['title']} ({p_.get('rarity')}): " + ", ".join(p_["picks"]))
                try:
                    blocks.append(_mission_block(p_, sent.get(p_["tid"]), now, MAD))
                except Exception as e:
                    print(f"::warning title=missions imatge::{str(e)[:150]}")
            sent[p_["tid"]] = p_["picks"]
        elif not p_.get("done"):  # el mateix error només s'avisa una vegada
            if sent.get("err:" + p_["tid"]) != p_.get("err"):
                short.append(f"❌ {p_['task']['title']} ({p_.get('rarity')}): no he pogut posar els picks ({str(p_.get('err'))[:120]})")
            sent["err:" + p_["tid"]] = p_.get("err")
    save_json("sorare_missions_sent.json", sent)
    if short:
        from bot.tgimg import send_missions
        rest = [l for l in short if not l.startswith("🎯")]
        if blocks and send_missions("Sorare · missions", blocks, caption="\n".join(rest)[:1000]):
            return
        telegram("Sorare · missions\n" + "\n".join(short))


def _mission_block(p_, prev, now, MAD):
    """Dades d'una missió per a la imatge: cartes triades (amb la imatge de la carta), hora i opcions; NOU = canvi."""
    pl = p_["pl"]
    info = {q["slug"]: q for q in pl["ranked"]}
    PRI = {0: "essència", 1: "pistes", 2: "crèdits", 3: "XP", 4: "altres"}
    ps = []
    for a in p_["after"]:
        q = info.get(a["anyPlayer"]["slug"], {})
        D = dt.datetime.fromisoformat(a["game"]["date"].replace("Z", "+00:00")).astimezone(MAD)
        when = ["dl", "dt", "dc", "dj", "dv", "ds", "dg"][D.weekday()] + f" {D:%H:%M}"
        if pl["nba"]:
            badge = f"{q.get('margin', 0):+.0f}" if q else ""
        else:
            badge = f"{q.get('chance', 0) * 100:.0f}%" if q else ""
        ps.append({"name": a["anyPlayer"]["displayName"], "pic": (a.get("anyCard") or {}).get("pictureUrl"), "sub": when,
                   "badge": badge, "locked": a["status"] != "READY" or D <= now, "extra": a["anyPlayer"]["slug"] in pl["extra"],
                   "new": prev is not None and a["anyPlayer"]["displayName"] not in prev})
    return {"title": ("🏀 " if pl["nba"] else "⚽ ") + p_["task"]["title"], "tag": p_.get("rarity") or "",
            "sub": f"{p_['task']['description']} · recompensa: {PRI.get(pl['pri'], '')}", "players": ps}

if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry", action="store_true")
    run(ap.parse_args().dry)
