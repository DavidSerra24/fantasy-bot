"""Pujar de nivell les cartes de les alineacions del Sorare Pro amb l'XP de la reserva (decisió del David, 8/12).

- Quan: a la revisió final (40 min abans del tancament, les alineacions ja estan fetes).
- Quines: les del tauler Pro, les In Season i les Classic (no les Arenes).
- Ordre: de la millor alineació a la pitjor (Pro → In Season → especials europees → U23 → Champion → All Star, i dins
  de cada competició l'ordre de les alineacions, #1 primer) i, dins de cada alineació, de la carta que necessita menys
  XP per pujar de nivell a la que en necessita més. Es fa servir tota la reserva que es pugui (cada raresa té la seva).
- Un nivell per carta i passada: després de pujar, Sorare hi posa un temps d'espera (`nextLevelUpAvailableAt`).
Mutació `levelUpCardWithXpCurrency` {cardSlug, xpNeeded}; xpNeeded = xpNeededForNextGrade − xp.
Prova: python -m bot.sorarexp (no puja res, només diu què faria); --go per pujar-les.
"""
import datetime as dt
import sys

from bot.sorare import gql, token

XPF = "slug rarityTyped grade xp xpNeededForNextGrade nextLevelUpAvailableAt anyPlayer { displayName }"
Q_FIX = """query { so5 { so5Fixture(sport: FOOTBALL, type: %s, eventType: CLASSIC) { gameWeek
  mySo5Lineups { id so5Leaderboard { slug displayName isArena format { title } } so5Appearances { anyCard { %s } } } } } }"""
Q_BOARDS = """query { currentUser { boards(mode: CAREER, sport: FOOTBALL) { title myCurrentStep { ... on CareerProStep { id
  myLineups { ... on TaskLineup { taskAppearances { anyCard { %s } } } } } } } } }""" % XPF
Q_BAL = """query { currentUser { inGameCurrencyBalances(sport: FOOTBALL, inGameCurrencies: [LIMITED_XP, RARE_XP, SUPER_RARE_XP, UNIQUE_XP]) { amount currency } } }"""
LEVEL = """mutation($input: levelUpCardWithXpCurrencyInput!) { levelUpCardWithXpCurrency(input: $input) {
  card { slug grade } errors { message code } } }"""
ORDER = ["european-champions", "european-contenders", "under", "champion", "all-star", "all_star"]  # prioritat de competicions (com les alineacions)
MAXG = 10


def _prio(slug):
    s = slug.lower()
    return next((i for i, k in enumerate(ORDER) if k in s), len(ORDER))


def lineups(tk, kinds=("UPCOMING",)):
    """Llista d'alineacions (nom, [cartes]) de millor a pitjor."""
    out = []
    try:
        for b in gql(Q_BOARDS, token=tk)["currentUser"]["boards"] or []:
            st = b.get("myCurrentStep") or {}
            for l in st.get("myLineups") or []:
                cs = [a["anyCard"] for a in l.get("taskAppearances") or []]
                if cs:
                    out.append((f"Pro {b['title']}", cs))
    except Exception as e:
        print(f"::warning title=xp::taulers Pro: {str(e)[:200]}")
    seen = set()
    for kind in kinds:  # (la jornada en joc no: les alineacions ja estan tancades; LIVE només per provar)
        try:
            fx = gql(Q_FIX % (kind, XPF), token=tk)["so5"]["so5Fixture"]
        except Exception:
            continue
        ls = [l for l in fx.get("mySo5Lineups") or [] if not l["so5Leaderboard"]["isArena"] and l["id"] not in seen]
        seen |= {l["id"] for l in ls}
        ins = [l for l in ls if "season" in (l["so5Leaderboard"]["format"]["title"] or "").lower()]
        cla = [l for l in ls if l not in ins]
        cla.sort(key=lambda l: _prio(l["so5Leaderboard"]["slug"]))  # sort estable: es manté l'ordre #1, #2…
        for l in ins + cla:
            out.append((l["so5Leaderboard"]["displayName"], [a["anyCard"] for a in l["so5Appearances"]]))
    return out


def run(go=False, kinds=("UPCOMING",)):
    tk = token()
    now = dt.datetime.now(dt.timezone.utc)
    bal = {b["currency"].replace("_XP", "").lower(): b["amount"] for b in gql(Q_BAL, token=tk)["currentUser"]["inGameCurrencyBalances"]}
    start = dict(bal)
    done, rep, seen = [], [], set()
    lus = lineups(tk, kinds)
    if not go:
        print("::notice title=xp alineacions::" + " | ".join(f"{n}: " + ", ".join(f"{c['anyPlayer']['displayName']} {c.get('rarityTyped')} n{c.get('grade')} {c.get('xp')}/{c.get('xpNeededForNextGrade')} {c.get('nextLevelUpAvailableAt') or ''}" for c in cs) for n, cs in lus)[:6000])
    for name, cs in lus:
        cands = []
        for c in cs:
            if c["slug"] in seen:
                continue
            seen.add(c["slug"])
            need = (c.get("xpNeededForNextGrade") or 0) - (c.get("xp") or 0)
            nxt = c.get("nextLevelUpAvailableAt")
            if need <= 0 or (c.get("grade") or 0) >= MAXG:
                continue
            if nxt and dt.datetime.fromisoformat(nxt.replace("Z", "+00:00")) > now:
                continue
            cands.append((need, c))
        for need, c in sorted(cands, key=lambda x: x[0]):
            r = (c.get("rarityTyped") or "").lower()
            if need > bal.get(r, 0):
                continue
            who = f"{c['anyPlayer']['displayName']} ({r}, nivell {c.get('grade') or 0}→{(c.get('grade') or 0) + 1}, {need} XP; {name})"
            if go:
                try:
                    d = gql(LEVEL, {"input": {"levelUpCard": {"cardSlug": c["slug"], "xpNeeded": need}}}, token=tk)["levelUpCardWithXpCurrency"]
                    if d.get("errors"):
                        raise RuntimeError("; ".join(e["message"] for e in d["errors"]))
                except Exception as e:
                    rep.append(f"❌ XP {who}: {str(e)[:150]}")
                    continue
            bal[r] -= need
            done.append(who)
    if done:
        rep.insert(0, ("⬆️ Cartes pujades de nivell" if go else "⬆️ (prova) Pujaria de nivell") + ":\n" + "\n".join("· " + w for w in done)
                   + "\nXP que queda: " + ", ".join(f"{k.replace('_', ' ').title()} {v}" for k, v in bal.items() if start.get(k)))
    for l in rep:
        print("::notice title=xp::" + l.replace("\n", " | "))
    return rep


if __name__ == "__main__":
    out = run(go="--go" in sys.argv, kinds=("LIVE",) if "--live" in sys.argv else ("UPCOMING",))
    if "--tg" in sys.argv and out:
        from bot.notify import telegram
        telegram("\n".join(out))
