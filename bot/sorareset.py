"""Sorare · Set (mode gratuït, cartes comunes) per l'API: taulers «Career» (personal) i «Squad» (d'equip).

NBA (decisió del David, 30/10): per punts previstos de Sorare (RotoWire) per al partit del pas, només els que juguen
(projecció > 0 i sense lesió). 5 jugadors (posició de cada casella segons la regla «Appearances»), límit d'estrelles
(regla «AverageScores», p. ex. 16 estrelles), sense repetir jugadors entre alineacions del mateix tauler, fins a les
alineacions que permeti el pas (Career: remainingLineupsCount; Squad: fins que Sorare no en deixi més, màx. 4).
Quan: el planificador mira cada dia a les 9:35 quin és el primer partit amb jugadors (scan) i fa les alineacions
12 min abans d'aquell partit (per tenir les lesions i previsions del dia).
Només es fan alineacions noves: les que ja hi ha (fetes pel David o pel bot) no es toquen.
Seguretat: només upsertStepLineup (alineacions del Set). Res de comprar sobres ni reclamar res.
Ús: python -m bot.sorareset [--dry] [--sport NBA]
"""
import argparse
import datetime as dt
import itertools
import json

from bot.notify import telegram
from bot.sorare import gql, token
from bot.web import load_json, save_json

STEP = """query($sp: Sport!, $m: BoardMode!) { currentUser { setBoard(mode: $m, sport: $sp) { id title
  myCurrentStep { __typename id level state target
    ... on CareerStep { title maxLineupsCount remainingLineupsCount pendingLineupsCount }
    ... on SquadStep { totalLineups totalScore minimumLineupsToStartStep }
    myLineups { ... on TaskLineup { id aasmState score taskAppearances { ... on TaskAppearanceInterface { score anyPlayer { slug displayName } anyCard { slug pictureUrl } game { id date } } } } }
    displayedTypedRules { key ... on So5AverageScoresRule { averageType max }
      ... on So5AppearancesRule { appearances { name positions sub } } } } } } }"""

def gql_step(v):
    """STEP i, de passada, anota les alineacions (punts) per al resum del matí (bot/digest.py, 12/11)."""
    d = gql(STEP, v, token=token())
    try:
        from bot import digest
        b = d["currentUser"]["setBoard"] or {}
        st = b.get("myCurrentStep") or {}
        digest.set_lineups(v.get("sp", "NBA"), b, st, st.get("myLineups"))
    except Exception as e:
        print(f"::warning title=resum::{str(e)[:120]}")
    return d

BENCH = """query($st: String!, $after: String, $f: BenchFilterInput!) { currentUser { step(id: $st) { myFilteredBench(filters: $f, first: 100, after: $after) {
  pageInfo { hasNextPage endCursor }
  nodes { ... on ComposeTeamBenchCard { position positions bonus anyCard { slug xp }
    anyPlayer { displayName slug ... on NBAPlayer { gameplayTierStars activeInjuries { id } activeClub { slug } } }
    eligiblePlayerGameScores(stepId: $st) { anyGame { id date } projectedScore } } } } } } }"""
CLAIM = """mutation($input: acknowledgeStepInput!) { acknowledgeStep(input: $input) { errors { message } } }"""  # claimStep està obsolet
RESTART = """mutation($input: restartTasksTrackInput!) { restartTasksTrack(input: $input) { errors { message } newTask { ... on TaskInterface { id } } } }"""
CLAIMTASK = """mutation($t: ID!) { claimTask(input: {taskId: $t}) { errors { message } } }"""


SQRANK = """query($st: String!) { currentUser { step(id: $st) { ... on SquadStep { level target totalScore
  squadLeaderboardLineups(top: 20) { ranking lineup { ... on TaskLineup { score user { nickname }
    taskAppearances { ... on TaskAppearanceInterface { score anyPlayer { displayName } anyCard { pictureUrl } } } } } } } } } }"""


def send_squad_rank(b, st, sport="NBA", note="", verb="PERDUT"):
    """Classificació del tauler d'equip quan es perd (abans de reiniciar-lo; decisió del David, 12/11: «puc rebre la
    classificació per veure com queda?»): cada alineació de la squad amb la posició, el mànager, els punts i les cartes;
    les 3 primeres (les que compten) en verd."""
    try:
        from bot.tgimg import send_digest
        s_ = gql(SQRANK, {"st": st["id"]}, token=token())["currentUser"]["step"] or {}
        rows = sorted(s_.get("squadLeaderboardLineups") or [], key=lambda r: r["ranking"])
        if not rows:
            return False
        blocks = []
        for r in rows:
            l = r.get("lineup") or {}
            blocks.append({"kind": "set", "title": f"#{r['ranking']} · {(l.get('user') or {}).get('nickname', '?')}",
                           "score": l.get("score"), "target": None, "won": True if r["ranking"] <= 3 else None,
                           "res": f"{(l.get('score') or 0):.0f} punts",
                           "players": [{"name": a["anyPlayer"]["displayName"], "pic": (a.get("anyCard") or {}).get("pictureUrl"),
                                        "badge": "" if a.get("score") is None else f"{a['score']:.0f}"}
                                       for a in l.get("taskAppearances") or [] if a]})
        top3 = sum((r.get("lineup") or {}).get("score") or 0 for r in rows[:3])
        title = f"{'🏀' if sport == 'NBA' else '⚽'} {b.get('title') or 'Equip'} · nivell {(st.get('level') or 0) + 1} {verb}"
        cap = (f"{title}\n3 millors: {top3:.0f} / {st.get('target')} punts (en faltaven {max(0, (st.get('target') or 0) - top3):.0f})"
               + (f"\n{note}" if note else ""))
        return send_digest(title, blocks, caption=cap[:1000])
    except Exception as e:
        print(f"::warning title=classificació squad::{str(e)[:200]}")
        return False


def restart_squad(b, st, sport="NBA"):
    """Tauler d'equip perdut (FAILED): es torna a començar (decisió del David, 8/11: «si es perd sí»; el sobre d'un
    nivell guanyat l'obre ell). Primer acknowledgeStep (passar el pas perdut), si no restartTasksTrack. Retorna None si
    ha anat bé, o el missatge d'error. Abans, envia la classificació de la squad (12/11)."""
    send_squad_rank(b, st, sport)
    err = ""
    for q, var, key in ((CLAIM, {"input": {"stepId": st["id"]}}, "acknowledgeStep"),
                        (RESTART, {"input": {"taskId": b["id"]}}, "restartTasksTrack")):
        try:
            d = gql(q, var, token=token())[key]
            if not d.get("errors"):
                return None
            err = "; ".join(e["message"] for e in d["errors"])
        except Exception as e:
            err = str(e)[:200]
    return err


def claim_step(st, mode):
    """Reclama la recompensa d'un nivell superat. Tauler d'equip: acknowledgeStep. Tauler personal: el pas és una «Task»
    i Sorare diu «Acknowledging a career step is not supported» (3/11) → claimTask amb el seu id."""
    if mode == "CAREER":
        err = ""
        for tid in (st["id"].split(":")[-1], st["id"]):
            try:
                d = gql(CLAIMTASK, {"t": tid}, token=token())["claimTask"]
                if not d.get("errors"):
                    return
                err = "; ".join(e["message"] for e in d["errors"])
            except Exception as e:
                err = str(e)[:200]
        raise RuntimeError(err)
    d = gql(CLAIM, {"input": {"stepId": st["id"]}}, token=token())["acknowledgeStep"]
    if d.get("errors"):
        raise RuntimeError("; ".join(e["message"] for e in d["errors"]))


UPSERT = """mutation($input: upsertStepLineupInput!) { upsertStepLineup(input: $input) { errors { message } lineup { id } } }"""


def bench(step_id, used=False):
    out, after = [], None
    for _ in range(80):  # (29/11) el banc pot tenir moltes pàgines
        d = gql(BENCH, {"st": step_id, "after": after, "f": {"includeUsed": True} if used else {}}, token=token())["currentUser"]["step"]["myFilteredBench"]
        out += [n for n in d["nodes"] if n]
        if not d["pageInfo"]["hasNextPage"]:
            break
        after = d["pageInfo"]["endCursor"]
    return out


def inj_proj(c, g, now):
    """Punts previstos a la revisió (29/11, el David: «si un jugador lesionat té punts projectats…»): un jugador amb
    lesió marcada (GTD o baixa) compta amb la previsió de RotoWire només si surt al quintet confirmat de RotoWire; si no,
    compta 0 i es canvia (2/12)."""
    # (3/12, el David) punts previstos amb el % de la carta (multiplicador 1,00–1,20), que és el que compta per a l'objectiu
    pr = (g.get("projectedScore") or 0) * (c.get("bonus") or 1)
    if not c.get("inj"):
        return pr
    # (2/12, el David: «evitar posar jugadors GTD o que són baixa, a no ser que les alineacions oficials els posin com a
    # titular») només si és al quintet confirmat de RotoWire
    from bot.rotowire import ok_injured
    return pr if ok_injured(c.get("name")) else 0


def no_rivals(players):
    """Cap parell de jugadors del mateix partit i d'equips diferents (decisió del David, 4/11)."""
    seen = {}
    for c in players:
        g = (c.get("game") or {}).get("id")
        if not g or not c.get("team"):
            continue
        if any(t != c["team"] for t in seen.get(g, ())):
            return False
        seen.setdefault(g, set()).add(c["team"])
    return True


def best(cands, slots, cap):
    """Sense rivals; només si així no surt cap alineació, amb rivals."""
    return _best(cands, slots, cap, True) or _best(cands, slots, cap, False)


def _best(cands, slots, cap, strict):
    """Millor alineació (suma de punts previstos) amb una carta per casella (posició permesa) i estrelles ≤ cap."""
    top = sorted(cands, key=lambda c: -c["proj"])[:18]
    bestv = None
    for combo in itertools.combinations(top, len(slots)):
        if cap is not None and sum(c["stars"] for c in combo) > cap:
            continue
        if len({c["player"] for c in combo}) < len(combo):
            continue
        if strict and not no_rivals(combo):
            continue
        # assignació a les caselles (5! = 120 com a màxim)
        for perm in itertools.permutations(combo):
            if all(not s["positions"] or set(c["positions"]) & set(s["positions"]) for c, s in zip(perm, slots)):
                v = sum(c["proj"] for c in combo)
                if bestv is None or v > bestv[0]:
                    bestv = (v, perm)
                break
    return bestv


def run(dry=False, sports=("NBA",), scan=False):
    """scan=True: no fa res, només desa l'hora del primer partit amb jugadors (state/sorare_set.json) per al planificador."""
    now = dt.datetime.now(dt.timezone.utc)
    rep, firsts, games_used = [], [], []
    for sp in sports:
        for mode in ("CAREER", "SQUAD"):
            label = f"{'🏀' if sp == 'NBA' else '⚽'} Set {sp} · {'personal' if mode == 'CAREER' else 'equip'}"
            try:
                b = gql_step({"sp": sp, "m": mode})["currentUser"]["setBoard"]
            except Exception as e:
                rep.append(f"⚠️ {label}: {str(e)[:200]}")
                continue
            st = (b or {}).get("myCurrentStep")
            if not st:
                rep.append(f"ℹ️ {label}: cap pas actiu")
                continue
            if st["state"] == "CLAIMABLE" and mode == "SQUAD":  # el sobre del tauler d'equip l'obre el David (3/11)
                _seen = load_json("sorare_squad_notified.json", [])
                if st["id"] not in _seen:  # només un avís per nivell
                    rep.append(f"🎁 {label}: nivell {st['level'] + 1} superat! Reclama tu el sobre quan vulguis (jo no el toco)")
                    save_json("sorare_squad_notified.json", (_seen + [st["id"]])[-50:])
            elif st["state"] == "CLAIMABLE" and sp == "NBA" and not dry:
                # pas superat: es reclama la recompensa i es passa al pas següent (decisió del David, 31/10: a la nit ell dorm)
                try:
                    claim_step(st, mode)
                    rep.append(f"🎁 {label}: nivell {st['level'] + 1} superat, recompensa reclamada")
                    if mode == "CAREER":
                        from bot.setmode import release_on_claim
                        release_on_claim(sp, st)
                    b = gql_step({"sp": sp, "m": mode})["currentUser"]["setBoard"]
                    st = (b or {}).get("myCurrentStep") or st
                except Exception as e:
                    rep.append(f"⚠️ {label}: no he pogut reclamar la recompensa ({str(e)[:150]})")
            from bot.setmode import restart_hold
            if st["state"] == "FAILED" and restart_hold(sp, mode, st):  # (5/12) espera fins a les 8:00 per si es revisen els punts
                rep.append(f"⏳ {label}: nivell {st['level'] + 1} perdut de moment; espero fins a les 8:00 per si es revisen les puntuacions")
                continue
            if st["state"] == "FAILED" and mode == "SQUAD" and not dry:
                err = restart_squad(b, st, sp)
                rep.append(f"🔄 {label}: nivell {st['level'] + 1} perdut; he tornat a començar el tauler d'equip" if not err
                           else f"⚠️ {label}: nivell {st['level'] + 1} perdut i no l'he pogut reiniciar ({err[:150]}). Reinicia'l tu des del joc.")
                if not err:
                    b = gql_step({"sp": sp, "m": mode})["currentUser"]["setBoard"]
                    st = (b or {}).get("myCurrentStep") or st
            if st["state"] == "FAILED" and mode == "CAREER" and sp == "NBA" and not dry:
                # nivell perdut (cap alineació arriba a l'objectiu): es reinicia el tauler (gratuït, com el botó de la web;
                # decisió del David, 2/11) i es fan les alineacions del nivell 1 amb els partits que toquin
                try:
                    d = gql(RESTART, {"input": {"taskId": b["id"]}}, token=token())["restartTasksTrack"]  # id del tauler = el «track»
                    if d.get("errors"):
                        raise RuntimeError("; ".join(e["message"] for e in d["errors"]))
                    rep.append(f"🔄 {label}: nivell {st['level'] + 1} perdut; he reiniciat el tauler ({b.get('title')})")
                    b = gql_step({"sp": sp, "m": mode})["currentUser"]["setBoard"]
                    st = (b or {}).get("myCurrentStep") or st
                except Exception as e:
                    rep.append(f"⚠️ {label}: nivell perdut i no he pogut reiniciar el tauler ({str(e)[:150]})")
            head = f"{label} ({b.get('title')}, nivell {st['level'] + 1}, objectiu {st['target']}, estat {st['state']})"
            if st["state"] not in ("PLAYABLE", "LINEUP_SET"):
                rep.append(f"ℹ️ {head}: no es pot jugar ara")
                continue
            existing = [l for l in st.get("myLineups") or [] if l]
            if mode == "CAREER":
                room = st.get("remainingLineupsCount") or 0
            else:
                room = max(0, 1 - len(existing))  # tauler d'equip: 1 alineació per membre («cantidad máxima de alineaciones»)
            if room <= 0:
                rep.append(f"✅ {head}: ja té {len(existing)} alineacions")
                continue
            rules = {r["key"]: r for r in st.get("displayedTypedRules") or []}
            slots = [a for a in (rules.get("Appearances") or {}).get("appearances") or [] if not a.get("sub")]
            cap = (rules.get("AverageScores") or {}).get("max") if (rules.get("AverageScores") or {}).get("averageType") == "STARS" else None
            used = {a["anyPlayer"]["slug"] for l in existing for a in l.get("taskAppearances") or [] if a and a.get("anyPlayer")}
            cands = []
            # tauler d'equip: qualsevol carta, encara que ja sigui en una alineació del personal (decisió del David, 4/11)
            for n in bench(st["id"], used=(mode == "SQUAD")):
                p = n["anyPlayer"]
                # (29/11) els GTD (dubte, «game-time decision») amb punts previstos sí que poden entrar: RotoWire els posa
                # a 0 quan queden descartats; a les revisions, si encara no se sap res, es canvien (vegeu inj_proj)
                if p["slug"] in used:
                    continue
                if p.get("activeInjuries"):  # (2/12) GTD o baixa: només si és al quintet confirmat de RotoWire
                    from bot.rotowire import ok_injured
                    if not ok_injured(p["displayName"]):
                        continue
                games = [g for g in n.get("eligiblePlayerGameScores") or [] if g and g.get("anyGame")
                         and dt.datetime.fromisoformat(g["anyGame"]["date"].replace("Z", "+00:00")) > now + dt.timedelta(minutes=5)]
                for g in games:  # també els de previsió 0: només omplen les alineacions que sobren (decisió del David, 30/10)
                    if True:
                        cands.append({"card": n["anyCard"]["slug"], "xp": n["anyCard"].get("xp") or 0, "bonus": n.get("bonus") or 0, "player": p["slug"], "name": p["displayName"],
                                      "team": (p.get("activeClub") or {}).get("slug"),
                                      "stars": p.get("gameplayTierStars") or 0, "positions": n.get("positions") or [n.get("position")],
                                      "proj": (g.get("projectedScore") or 0) * (n.get("bonus") or 1), "game": g["anyGame"]})  # (3/12) amb el % de la carta
            # només els partits del mateix dia (decisió del David, 30/10): la jornada del primer partit (12 h des de l'inici)
            if cands:
                start = min(dt.datetime.fromisoformat(c["game"]["date"].replace("Z", "+00:00")) for c in cands)
                cands = [c for c in cands if dt.datetime.fromisoformat(c["game"]["date"].replace("Z", "+00:00")) < start + dt.timedelta(hours=12)]
                one = {}
                for c in cands:  # un partit per carta (el de més punts previstos dins del dia)
                    if c["card"] not in one or c["proj"] > one[c["card"]]["proj"]:
                        one[c["card"]] = c
                cands = list(one.values())
            if cands:
                firsts.append(min(c["game"]["date"] for c in cands))
            if scan:
                continue
            # una carta per jugador: la de més bonificació (%), després la de més XP (decisió del David, 30/10)
            byp = {}
            for c in cands:
                if c["player"] not in byp or (c["bonus"], c["xp"]) > (byp[c["player"]]["bonus"], byp[c["player"]]["xp"]):
                    byp[c["player"]] = c
            pool = list(byp.values())
            nproj = sum(1 for c in pool if c["proj"] > 0)
            lines = [head + f" · {len(pool)} jugadors amb partit ({nproj} amb previsió > 0; 🔸 = previsió 0, només per omplir)" + (f" · límit {cap} estrelles" if cap else "")]
            made = 0
            gd = None
            if mode == "CAREER" and cands:  # (13/12) com a molt 4 alineacions noves al dia (setmode.DAILY_MAX)
                from bot.setmode import gday, quota_left
                gd = gday(start)
                ex = sum(1 for l in existing if any(a and a.get("game") and gday(dt.datetime.fromisoformat(a["game"]["date"].replace("Z", "+00:00"))) == gd
                                                     for a in l.get("taskAppearances") or []))
                qn = quota_left("NBA", gd, st["id"], ex)
                if qn < room:
                    lines.append(f"   ja he fet el nivell del dia ({gd}); de noves, {qn} (un nivell i màx. 4 alineacions al dia)")
                    room = qn
            for k in range(room):
                r = None
                from bot.setmode import like_squad
                if mode == "CAREER" and not (cands and like_squad(start)):  # (2/12) des del 8/12, com el tauler d'equip
                    # personal: primer els que juguen abans, com al futbol (decisió del David, 15/11): l'alineació que acaba
                    # més aviat (hora del seu últim partit) i, dins d'aquesta hora, la de més punts previstos
                    # sense rivals a qualsevol hora abans que amb rivals (28/11: a les 23:00 només hi havia Orlando–
                    # Washington i va sortir Ayton amb 4 d'Orlando, quan amb el partit següent es podia fer sense rivals)
                    times = sorted({c["game"]["date"] for c in pool if c["proj"] > 0})
                    for strict in (True, False):
                        for T in times:
                            r = _best([c for c in pool if c["proj"] > 0 and c["game"]["date"] <= T], slots, cap, strict)
                            if r:
                                break
                        if r:
                            break
                # com el tauler d'equip: els que juguen (previsió > 0) per punts previstos, sense mirar l'hora
                r = r or best([c for c in pool if c["proj"] > 0], slots, cap) or best(pool, slots, cap)
                if not r:
                    lines.append("   no queden jugadors per a una altra alineació")
                    break
                v, perm = r
                apps = [{"index": i, "cardSlug": c["card"], "gameId": c["game"]["id"].split(":")[-1]} for i, c in enumerate(perm)]
                txt = ", ".join(f"{'🔸' if not c['proj'] else ''}{c['name']} ({c['proj']:.0f}, {c['stars']}★, {c['game']['date'][5:16].replace('T', ' ')}Z)" for c in perm)
                if dry:
                    lines.append(f"   (prova) alineació {k + 1}: {txt} · {v:.0f} previstos · {sum(c['stars'] for c in perm)}★")
                else:
                    try:
                        d = gql(UPSERT, {"input": {"stepId": st["id"], "appearances": apps}}, token=token())["upsertStepLineup"]
                        if d.get("errors"):
                            raise RuntimeError("; ".join(e["message"] for e in d["errors"]))
                        lines.append(f"   ✅ alineació {k + 1}: {txt} · {v:.0f} previstos · {sum(c['stars'] for c in perm)}★")
                        made += 1
                        if gd:
                            from bot.setmode import note_new
                            note_new("NBA", gd, st["id"], 1)
                    except Exception as e:
                        lines.append(f"   ❌ alineació {k + 1}: {str(e)[:200]}")
                        break
                games_used.extend(c["game"]["date"] for c in perm)
                chosen = {c["player"] for c in perm}
                pool = [c for c in pool if c["player"] not in chosen]
            rep.append("\n".join(lines))
    stt = load_json("sorare_set.json", {})
    # hores dels partits de les alineacions (també els ja començats, 8 h): per mirar si el nivell s'ha superat o perdut
    _cut = (now - dt.timedelta(hours=8)).isoformat()[:19]
    stt["recent"] = sorted({g for g in stt.get("recent", []) + stt.get("games", []) + games_used if g > _cut})
    if games_used:
        stt["games"] = sorted(set(games_used) | {g for g in stt.get("games", []) if g > now.isoformat()[:19]})
    if firsts:
        stt["first"] = min(firsts)
    stt["at"] = now.isoformat()
    save_json("sorare_set.json", stt)
    if scan:  # també les hores dels partits de les alineacions ja fetes (per a les revisions del planificador)
        for sp in sports:
            for mode in ("CAREER", "SQUAD"):
                try:
                    st = gql(LINEUPS, {"sp": sp, "m": mode}, token=token())["currentUser"]["setBoard"]["myCurrentStep"]
                except Exception:
                    continue
                for l in (st or {}).get("myLineups") or []:
                    for a in (l or {}).get("taskAppearances") or []:
                        if a and a.get("game") and a["game"]["date"] > now.isoformat()[:19]:
                            games_used.append(a["game"]["date"])
        stt["games"] = sorted(set(games_used) | {g for g in stt.get("games", []) if g > now.isoformat()[:19]})
        save_json("sorare_set.json", stt)
        # revisions dins de la mateixa execució (accions dinàmiques), sense esperar la propera execució del planificador
        dyn, done = [], set(load_json("done.json", []))
        for gd in stt["games"]:
            G = dt.datetime.fromisoformat(gd.replace("Z", "+00:00"))
            for mins in (20, 8, 2):
                k = f"soraresetrev:{gd}:{mins}"
                at = G - dt.timedelta(minutes=mins)
                if k not in done and now < G - dt.timedelta(seconds=45) and at < now + dt.timedelta(minutes=95) and not any(d["key"] == k for d in dyn):
                    dyn.append({"key": k, "at": max(at, now).isoformat(), "do": "soraresetrev", "comp": f"{gd}:{mins}", "deadline": (G - dt.timedelta(seconds=45)).isoformat()})
        fs = stt.get("first")  # pas nou després de reclamar (o alineacions pendents): alineacions 12 min abans del primer partit
        if fs and firsts:
            F = dt.datetime.fromisoformat(fs.replace("Z", "+00:00"))
            k = f"soraresetgo:{fs}"
            at = F - dt.timedelta(minutes=12)
            if k not in done and now < F - dt.timedelta(minutes=2) and at < now + dt.timedelta(minutes=95) and not any(d["key"] == k for d in dyn):
                dyn.append({"key": k, "at": max(at, now).isoformat(), "do": "soraresetgo", "comp": fs, "deadline": (F - dt.timedelta(minutes=2)).isoformat()})
        from bot.web import add_dyn
        add_dyn(dyn)
        print(f"::notice title=set::primer partit amb jugadors del Set: {stt.get('first')} · partits de les alineacions: {', '.join(stt['games'])}")
        if any("🎁" in r or "🔄" in r for r in rep):
            from bot import digest
            for r in rep:
                if "🎁" in r or "🔄" in r:
                    digest.event(r.strip())
            telegram("Sorare · Set\n" + "\n".join(r for r in rep if "🎁" in r or "🔄" in r or "⚠️" in r)
                     + (f"\nFaré les alineacions del nivell següent 12 min abans del primer partit ({fs[11:16]} UTC)." if fs and firsts else ""))
        return
    msg = "Sorare · Set" + (" (prova)" if dry else "") + "\n" + "\n".join(rep)
    if not dry:  # nivells superats/perduts per al resum del matí (12/11)
        from bot import digest
        for r in rep:
            for ln in r.split("\n"):
                if "🎁" in ln or "🔄" in ln:
                    digest.event(ln.strip())
    for k, r in enumerate(rep):
        print(f"::notice title=set {k + 1}::" + r.replace("\n", " ¶ ")[:3900])
    if dry:
        telegram(msg)
    elif any("✅ alineació" in r or "❌" in r for r in rep):
        # imatge de les alineacions (12/11) i, a sota, només els avisos (errors, nivells)
        extra = [ln.strip() for r in rep for ln in r.split("\n") if any(x in ln for x in ("❌", "⚠️", "🎁", "🔄"))]
        if not send_images("🏀 Sorare · Set NBA" + ("\n" + "\n".join(extra) if extra else "")):
            telegram(msg)



def send_images(caption=""):
    """Imatges de les alineacions del Set NBA (personal i d'equip) amb les cartes, els punts previstos i les estrelles
    (decisió del David, 12/11: «no veig imatges del Set NBA»). Retorna True si s'han enviat."""
    from bot.tgimg import card, player, send_lineups
    from zoneinfo import ZoneInfo
    M = ZoneInfo("Europe/Madrid")
    cards = []
    for mode in ("CAREER", "SQUAD"):
        b = (gql_step({"sp": "NBA", "m": mode})["currentUser"]["setBoard"] or {})
        st = b.get("myCurrentStep") or {}
        lus = [l for l in st.get("myLineups") or [] if l and l.get("taskAppearances")]
        if not lus:
            continue
        info = {}
        try:
            for n in bench(st["id"], used=True):
                gs = [g for g in n.get("eligiblePlayerGameScores") or [] if g and g.get("anyGame")]
                info[n["anyCard"]["slug"]] = ({g["anyGame"]["id"]: g.get("projectedScore") or 0 for g in gs},
                                              (n["anyPlayer"].get("gameplayTierStars") or 0))
        except Exception as e:
            print(f"::warning title=set imatge::{str(e)[:120]}")
        for k, l in enumerate(lus, 1):
            ps, tot, stars = [], 0, 0
            apps = [a for a in l["taskAppearances"] if a]
            for i, a in enumerate(apps):
                pj, sr = info.get(a["anyCard"]["slug"], ({}, 0))
                proj = pj.get((a.get("game") or {}).get("id"), 0)
                tot += proj; stars += sr
                when = ""
                if a.get("game"):
                    D = dt.datetime.fromisoformat(a["game"]["date"].replace("Z", "+00:00")).astimezone(M)
                    when = ["dl", "dt", "dc", "dj", "dv", "ds", "dg"][D.weekday()] + f" {D:%H:%M}"
                sc = a.get("score")
                if a.get("game") and D > dt.datetime.now(M):
                    sc = None  # encara no ha començat: Sorare dona 0, es mostra la previsió
                ps.append(player("M" if i < 3 else "F", a["anyPlayer"]["displayName"], f"{sr}★ · {when}",
                                 f"{proj:.0f}" if sc is None else f"{sc:.0f} pts", badge_col="#334155" if sc is None else "#16a34a",
                                 pic=(a.get("anyCard") or {}).get("pictureUrl")))
            c = card(b.get("title") or "Set NBA", ps, tag="Personal" if mode == "CAREER" else "Equip",
                     tag_col="#22d3ee" if mode == "CAREER" else "#a78bfa")
            c.update(court=True, gw=f"Set NBA · nivell {(st.get('level') or 0) + 1}", num=f"ALINEACIÓ #{k:02d}" if mode == "CAREER" else "EQUIP",
                     form=f"objectiu {st.get('target')} · {stars}★", left=("🎯 OBJECTIU", f"{st.get('target')} punts", f"{stars} estrelles"),
                     score=round(tot))
            cards.append(c)
    return bool(cards) and send_lineups(cards, caption=caption[:1000])


LINEUPS = """query($sp: Sport!, $m: BoardMode!) { currentUser { setBoard(mode: $m, sport: $sp) { title
  myCurrentStep { id state
    myLineups { ... on TaskLineup { id aasmState taskAppearances { ... on TaskAppearanceInterface { index anyCard { slug } anyPlayer { slug displayName } game { id date } } } } }
    displayedTypedRules { key ... on So5AverageScoresRule { averageType max } ... on So5AppearancesRule { appearances { name positions sub } } } } } } }"""


def best_fill(pool, slots, cap, fixed):
    """Sense rivals (també amb els bloquejats); només si així no es pot, amb rivals."""
    return _best_fill(pool, slots, cap, fixed, True) or _best_fill(pool, slots, cap, fixed, False)


def _best_fill(pool, slots, cap, fixed, strict):
    """Millor manera d'omplir les caselles lliures (les de `fixed` ja estan bloquejades: partit començat)."""
    free_idx = [i for i in range(len(slots)) if i not in fixed]
    if not free_idx:
        return 0, {}
    fstars = sum(c["stars"] for c in fixed.values())
    fplayers = {c["player"] for c in fixed.values()}
    top = sorted([c for c in pool if c["player"] not in fplayers], key=lambda c: -c["proj"])[:18]
    bestv = None
    for combo in itertools.combinations(top, len(free_idx)):
        if cap is not None and fstars + sum(c["stars"] for c in combo) > cap:
            continue
        if len({c["player"] for c in combo}) < len(combo):
            continue
        if strict and not no_rivals(list(combo) + list(fixed.values())):
            continue
        v = sum(c["proj"] for c in combo)
        if bestv is not None and v <= bestv[0]:
            continue
        for perm in itertools.permutations(combo):
            if all(not slots[i]["positions"] or set(c["positions"]) & set(slots[i]["positions"]) for c, i in zip(perm, free_idx)):
                bestv = (v, dict(zip(free_idx, perm)))
                break
    return bestv


def claim_check():
    """Comprovació curta (decisió del David, 8/11: «que el bot també reiniciï, per si pot fer alineacions a
    continuació»): si el tauler personal de l'NBA està superat (CLAIMABLE) o perdut (FAILED), escaneig (reclama o
    reinicia) i de seguida les alineacions del nivell nou amb els partits que quedin."""
    claim_missions()
    b = gql_step({"sp": "NBA", "m": "CAREER"})["currentUser"]["setBoard"]
    st = (b or {}).get("myCurrentStep") or {}
    bq = gql_step({"sp": "NBA", "m": "SQUAD"})["currentUser"]["setBoard"]
    sq = (bq or {}).get("myCurrentStep") or {}
    if st.get("state") in ("CLAIMABLE", "FAILED") or sq.get("state") in ("FAILED",) or \
            (sq.get("state") == "CLAIMABLE" and sq.get("id") not in load_json("sorare_squad_notified.json", [])):
        print(f"::notice title=set NBA::tauler personal {st['state']}: reclamo/reinicio i faig les alineacions")
        run(dry=False, scan=True)
        run(dry=False, scan=False)


def claim_missions():
    """Missions acabades (NBA i futbol): es reclamen de seguida, no només a les 9:05 (el David, 8/11)."""
    from bot.soraremissions import claim_done
    rep = []
    try:
        claim_done(rep)
    except Exception as e:
        rep.append(f"⚠️ reclamar missions: {str(e)[:150]}")
    if any(r.startswith(("🎁", "📦")) for r in rep):
        telegram("Sorare · missions reclamades\n" + "\n".join(rep))


def review(sports=("NBA",), dry=False):
    """Abans de cada partit es tornen a calcular les alineacions **de zero, com si fos la primera vegada** (decisió del
    David, 31/10): els jugadors amb el partit ja començat es queden; la resta de caselles s'omplen amb el millor que hi
    ha ara (punts previstos actuals, lesions, límit d'estrelles, sense repetir jugadors). Si el resultat millora una
    alineació, es canvia."""
    now = dt.datetime.now(dt.timezone.utc)
    rep = []
    D = lambda x: dt.datetime.fromisoformat(x.replace("Z", "+00:00"))
    for sp in sports:
        for mode in ("CAREER", "SQUAD"):
            label = f"{'🏀' if sp == 'NBA' else '⚽'} Set {sp} · {'personal' if mode == 'CAREER' else 'equip'}"
            try:
                st = gql(LINEUPS, {"sp": sp, "m": mode}, token=token())["currentUser"]["setBoard"]["myCurrentStep"]
            except Exception as e:
                rep.append(f"⚠️ {label}: {str(e)[:200]}")
                continue
            lineups = [l for l in (st or {}).get("myLineups") or [] if l and l.get("taskAppearances")]
            if not lineups:
                continue
            rules = {r["key"]: r for r in st.get("displayedTypedRules") or []}
            slots = [a for a in (rules.get("Appearances") or {}).get("appearances") or [] if not a.get("sub")]
            cap = (rules.get("AverageScores") or {}).get("max") if (rules.get("AverageScores") or {}).get("averageType") == "STARS" else None
            info = {}
            for n in bench(st["id"], used=True):
                p = n["anyPlayer"]
                info[n["anyCard"]["slug"]] = {"card": n["anyCard"]["slug"], "player": p["slug"], "name": p["displayName"], "stars": p.get("gameplayTierStars") or 0,
                                              "team": (p.get("activeClub") or {}).get("slug"),
                                              "inj": bool(p.get("activeInjuries")), "positions": n.get("positions") or [n.get("position")],
                                              "bonus": n.get("bonus") or 0, "xp": n["anyCard"].get("xp") or 0,
                                              "games": [g for g in n.get("eligiblePlayerGameScores") or [] if g and g.get("anyGame")]}
            dates = [D(a["game"]["date"]) for l in lineups for a in l["taskAppearances"] if a and a.get("game")]
            if not dates:
                continue
            start = min(dates)
            # cartes lliures ara (no posades en cap alineació, tampoc d'altres taulers com «Hot Streaks») + les d'aquest tauler
            free_cards = {n["anyCard"]["slug"] for n in bench(st["id"], used=False)}
            # Una alineació queda **bloquejada sencera** quan comença el primer partit de qualsevol dels seus jugadors
            # (Sorare: «La alineación está bloqueada»; 1/11): llavors no es toca i els seus jugadors no es mouen.
            locked_l = {l["id"] for l in lineups if any(a and a.get("game") and D(a["game"]["date"]) <= now + dt.timedelta(seconds=40)
                                                        for a in l["taskAppearances"])}
            # caselles bloquejades i punts previstos actuals de cada alineació
            fixed_all, cur_val, dead = {}, {}, set()
            for l in lineups:
                fx, val = {}, 0
                for a in l["taskAppearances"]:
                    if not a:
                        continue
                    c = info.get(a["anyCard"]["slug"]) or {"card": a["anyCard"]["slug"], "player": a["anyPlayer"]["slug"], "name": a["anyPlayer"]["displayName"], "stars": 0, "positions": [], "games": []}
                    g = next((g for g in c["games"] if a.get("game") and g["anyGame"]["id"] == a["game"]["id"]), {})
                    proj = inj_proj(c, g, now)
                    val += proj
                    if proj <= 0 and l["id"] not in locked_l:
                        dead.add(l["id"])  # (29/11) hi ha un jugador que no jugarà (Davis, 0 punts)
                    if l["id"] in locked_l or not a.get("game") or D(a["game"]["date"]) <= now + dt.timedelta(seconds=40):
                        fx[a["index"]] = dict(c, proj=proj, game=a["game"])
                fixed_all[l["id"]], cur_val[l["id"]] = fx, val
            locked_players = {c["player"] for fx in fixed_all.values() for c in fx.values()}
            # tots els jugadors disponibles ara (partit del dia no començat), una carta per jugador (més bonificació, després XP)
            mine = {a["anyCard"]["slug"] for l in lineups if l["id"] not in locked_l for a in l["taskAppearances"] if a}
            pool = {}
            for c in info.values():
                if c["player"] in locked_players or (mode != "SQUAD" and c["card"] not in free_cards and c["card"] not in mine):
                    continue
                if c.get("inj"):  # (2/12) GTD o baixa: només si és al quintet confirmat de RotoWire
                    from bot.rotowire import ok_injured
                    if not ok_injured(c["name"]):
                        continue
                for g in c["games"]:
                    d = D(g["anyGame"]["date"])
                    if now + dt.timedelta(seconds=40) < d < start + dt.timedelta(hours=12):
                        cand = dict(c, proj=inj_proj(c, g, now), game=g["anyGame"])
                        cur = pool.get(c["player"])
                        if not cur or (cand["bonus"], cand["xp"], cand["proj"]) > (cur["bonus"], cur["xp"], cur["proj"]):
                            pool[c["player"]] = cand
            pool = list(pool.values())
            lines, plan, derival = [], [], set()
            rebuilt = False
            from bot.setmode import like_squad
            sq_like = mode == "CAREER" and like_squad(start)  # (2/12) des del 8/12, el personal com el tauler d'equip
            if mode == "CAREER":
                # (29/11, el David: «s'ha de fer com al futbol») les alineacions que encara no han començat es refan de
                # zero a cada revisió, igual que en fer-les: primer la que acaba més aviat, per punts previstos, sense
                # rivals (afegint partits hora a hora) i només amb jugadors que juguen; si no surt, com abans
                open_l = sorted([l for l in lineups if l["id"] not in locked_l],
                                key=lambda l: min((a["game"]["date"] for a in l["taskAppearances"] if a and a.get("game")), default="9"))
                left = list(pool)
                picks = []
                for _ in open_l:
                    live_p = [c for c in left if c["proj"] > 0]
                    times = [] if sq_like else sorted({c["game"]["date"] for c in live_p})
                    r = None
                    for strict in (True, False):
                        for T in times:
                            r = _best([c for c in live_p if c["game"]["date"] <= T], slots, cap, strict)
                            if r:
                                break
                        if r:
                            break
                    r = r or best(live_p, slots, cap) or best(left, slots, cap)
                    if not r:
                        break
                    picks.append(r)
                    used_ = {c["player"] for c in r[1]}
                    left = [c for c in left if c["player"] not in used_]
                if len(picks) == len(open_l):
                    rebuilt = True
                    for l in lineups:
                        if l["id"] in locked_l:
                            plan.append((l, None, cur_val[l["id"]]))
                    # cada alineació nova va a l'alineació actual amb més jugadors en comú (menys canvis)
                    cur_p = {l["id"]: {a["anyPlayer"]["slug"] for a in l["taskAppearances"] if a} for l in open_l}
                    pairs, free_l = [], list(open_l)
                    for v, perm in sorted(picks, key=lambda r: -max(len(cur_p[l["id"]] & {c["player"] for c in r[1]}) for l in open_l)):
                        l = max(free_l, key=lambda l: len(cur_p[l["id"]] & {c["player"] for c in perm}))
                        free_l.remove(l)
                        pairs.append((l, (v, perm)))
                    for l, (v, perm) in pairs:
                        plan.append((l, dict(enumerate(perm)), v))
                        if l["id"] in dead:
                            derival.add(l["id"])
                        cc = [dict(info[a["anyCard"]["slug"]], game=a["game"]) for a in l["taskAppearances"]
                              if a and a.get("game") and a["anyCard"]["slug"] in info]
                        if not no_rivals(cc):
                            derival.add(l["id"])
            for l in ([] if rebuilt else sorted(lineups, key=lambda l: -cur_val[l["id"]])):  # primer la millor (la que ha d'arribar a l'objectiu)
                if l["id"] in locked_l:
                    plan.append((l, None, cur_val[l["id"]]))
                    continue
                fx = fixed_all[l["id"]]
                pool_l = pool
                if mode == "CAREER" and not sq_like:  # personal: el canvi no pot fer que l'alineació acabi més tard (15/11, «playing soon»)
                    last = max((a["game"]["date"] for a in l["taskAppearances"] if a and a.get("game")), default=None)
                    if last:
                        pool_l = [c for c in pool if c["game"]["date"] <= last]
                # (28/11) una alineació amb rivals: primer sense rivals (també amb partits més tard), encara que prevegi menys
                cur_cards = [dict(info[a["anyCard"]["slug"]], game=a["game"]) for a in l["taskAppearances"]
                             if a and a.get("game") and a["anyCard"]["slug"] in info]
                # també si hi ha un jugador que no jugarà i amb els partits de la mateixa hora no es pot substituir
                if not no_rivals(cur_cards) or l["id"] in dead:
                    # al personal, hora a hora: primer amb els partits fins a l'hora d'ara, després afegint el següent…
                    r = None
                    # (29/11) només jugadors que juguen (previsió > 0): el 28/11 va treure Bane, Suggs i Ayton per
                    # Vučević, Castleton i Richardson (previsió 0) en lloc de passar al partit següent
                    live_p = [c for c in pool if c["proj"] > 0]
                    for T in ([None] if mode != "CAREER" or sq_like else sorted({c["game"]["date"] for c in live_p})):
                        r = _best_fill(live_p if T is None else [c for c in live_p if c["game"]["date"] <= T], slots, cap, fx, True)
                        if r:
                            break
                    if r:
                        v, fill = r
                        pool = [c for c in pool if c["player"] not in {c_["player"] for c_ in fill.values()}]
                        plan.append((l, fill, v + sum(c["proj"] for c in fx.values())))
                        derival.add(l["id"])
                        continue
                r = best_fill(pool_l, slots, cap, fx)
                if not r:
                    plan.append((l, None, cur_val[l["id"]]))
                    continue
                v, fill = r
                pool = [c for c in pool if c["player"] not in {c_["player"] for c_ in fill.values()}]
                plan.append((l, fill, v + sum(c["proj"] for c in fx.values())))
            old_total = sum(cur_val[l["id"]] for l in lineups)
            new_total = sum(nv if f is not None else cur_val[l["id"]] for l, f, nv in plan)
            if new_total <= old_total + 0.5 and not derival:
                continue  # el que hi ha ja és (pràcticament) el millor
            todo = []
            for l, fill, nv in plan:
                if fill is None:
                    continue
                old = {a["index"]: a for a in l["taskAppearances"] if a}
                if all(old.get(i_) and old[i_]["anyCard"]["slug"] == c["card"] for i_, c in fill.items()):
                    continue
                fx = fixed_all[l["id"]]
                apps = [{"index": i_, "cardSlug": c["card"], "gameId": c["game"]["id"].split(":")[-1]} for i_, c in sorted({**fx, **fill}.items())]
                newp = {c["player"] for c in fill.values()}
                oldp = {old[i_]["anyPlayer"]["slug"] for i_ in fill if old.get(i_)}
                outs = [old[i_]["anyPlayer"]["displayName"] for i_ in fill if old.get(i_) and old[i_]["anyPlayer"]["slug"] not in newp]
                ins = [f"{c['name']} ({c['proj']:.0f})" for c in fill.values() if c["player"] not in oldp]
                if not ins and not outs:
                    continue  # els mateixos jugadors (només canvien de casella)
                todo.append({"l": l, "apps": apps, "txt": f"{cur_val[l['id']]:.0f} → {nv:.0f} previstos · surten {', '.join(outs)} · entren {', '.join(ins)}"})
            if dry:
                lines += ["   (prova) " + t["txt"] for t in todo]
            else:
                for _ in range(len(todo) + 2):  # una carta no pot ser a dues alineacions: es repeteix fins que tot entra
                    prog = False
                    for t in [t for t in todo if not t.get("done")]:
                        try:
                            inp = {"stepId": st["id"], "appearances": t["apps"]}
                            if not t.get("new"):
                                inp["lineupId"] = t["l"]["id"]
                            d = gql(UPSERT, {"input": inp}, token=token())["upsertStepLineup"]
                            if d.get("errors"):
                                raise RuntimeError("; ".join(e["message"] for e in d["errors"]))
                            t["done"] = prog = True
                        except Exception as e:
                            t["err"] = str(e)[:200]
                    if all(t.get("done") for t in todo):
                        break
                    if not prog:  # (29/11, com al futbol) intercanvi encallat: s'esborra una alineació (no començada) i es refà
                        t = next((t for t in todo if not t.get("done") and not t.get("new") and "used in a lineup" in t.get("err", "")), None)
                        if not t:
                            break
                        try:
                            DTL = """mutation($input: deleteTaskLineupInput!) { deleteTaskLineup(input: $input) { errors { message } } }"""
                            gql(DTL, {"input": {"taskLineupId": t["l"]["id"]}}, token=token())
                            t["new"] = True
                        except Exception as e:
                            t["err"] = f"no he pogut esborrar-la per refer-la: {str(e)[:150]}"
                            break
                lines += [("   🔁 " if t.get("done") else "   ❌ ") + t["txt"] + ("" if t.get("done") else f": {t.get('err')}") for t in todo]
                if not any(t.get("done") for t in todo):  # res fet: només a les anotacions, sense Telegram
                    print(f"::warning title=set revisió::{label}: " + " | ".join(lines)[:3000])
                    lines = []
            if lines:
                lines = [l_ for l_ in lines if not l_.startswith("   ❌")] or lines
                lines.insert(0, f"   total {old_total:.0f} → {new_total:.0f} previstos")
            if lines:
                rep.append(label + "\n" + "\n".join(lines))
    for k, r in enumerate(rep):
        print(f"::notice title=set revisió {k + 1}::" + r.replace("\n", " ¶ ")[:3900])
    if rep and not dry and send_images("🏀 Sorare · Set NBA · revisió\n" + "\n".join(ln.strip() for r in rep for ln in r.split("\n")[1:])):
        pass
    elif rep:
        telegram("Sorare · Set · revisió" + (" (prova)" if dry else "") + "\n" + "\n".join(rep))
    else:
        print("::notice title=set revisió::cap alineació millorable; sense canvis")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry", action="store_true")
    ap.add_argument("--sport", nargs="*", default=["NBA"])
    ap.add_argument("--scan", action="store_true")
    ap.add_argument("--review", action="store_true")
    a = ap.parse_args()
    if a.review:
        review(tuple(a.sport), a.dry)
    else:
        run(a.dry, tuple(a.sport), a.scan)
