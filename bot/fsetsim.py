"""Simulació (30/11): quines alineacions del Set de futbol hauria fet el bot amb els onzes oficials, i quants punts."""
import datetime as dt
from bot.sorare import gql, token
from bot import sorarefset as F

D = F.D
M = F.MAD
CUT = dt.datetime(2026, 11, 30, 12, 50, tzinfo=dt.timezone.utc)
DAY = dt.date(2026, 11, 30)
SLOTS = ["Goalkeeper", "Defender", "Midfielder", "Forward", "Extra"]

def fits(pos, s):
    return (s == "Extra" and "Goalkeeper" not in pos) or s in pos

def lineups(m):
    st = F.gql_step({"m": m})["currentUser"]["setBoard"]["myCurrentStep"]
    out = []
    for l in st.get("myLineups") or []:
        if not l:
            continue
        aps = [a for a in l["taskAppearances"] if a]
        out.append({"score": l.get("score"), "players": [(a["anyPlayer"]["displayName"], a["anyPlayer"]["slug"], a.get("score"), a["game"]["date"]) for a in aps],
                    "first": min(D(a["game"]["date"]) for a in aps)})
    return out

def cards():
    Q = """query($after: String) { currentUser { cards(first: 100, after: $after, sport: FOOTBALL, rarities: [common]) {
      pageInfo { hasNextPage endCursor } nodes { slug anyPositions anyPlayer { slug displayName ... on Player { activeClub { slug } } } } } } }"""
    out, after = {}, None
    while True:
        d = gql(Q, {"after": after}, token=token())["currentUser"]["cards"]
        for c in d["nodes"]:
            if c and c.get("anyPlayer"):
                out.setdefault(c["anyPlayer"]["slug"], {"name": c["anyPlayer"]["displayName"], "pos": c.get("anyPositions") or [],
                                                        "team": (c["anyPlayer"].get("activeClub") or {}).get("slug")})
        if not d["pageInfo"]["hasNextPage"]:
            return out
        after = d["pageInfo"]["endCursor"]

G = {"A": 0, "B": 1, "C": 2, "D": 3, "E": 4, "F": 5}
def games(players):
    Q = """query($s: String!) { anyPlayer(slug: $s) { ... on Player { allPlayerGameScores(first: 1) { nodes { score anyGame { id date ... on Game { homeTeam { slug } awayTeam { slug } } }
      ... on PlayerGameScore { projection { grade score } anyPlayerGameStats { ... on PlayerGameStats { minsPlayed gameStarted } } } } } } } }"""
    res = {}
    for s, p in players.items():
        try:
            n = ((gql(Q, {"s": s}, token=token())["anyPlayer"] or {}).get("allPlayerGameScores") or {}).get("nodes") or []
        except Exception:
            continue
        if not n:
            continue
        n = n[0]
        g = n["anyGame"]
        if D(g["date"]).astimezone(M).date() != DAY:
            continue
        st = n.get("anyPlayerGameStats") or {}
        res[s] = dict(p, slug=s, score=n.get("score") or 0, game=g["id"], date=D(g["date"]), grade=(n.get("projection") or {}).get("grade") or "?",
                      proj=(n.get("projection") or {}).get("score") or 0, started=bool(st.get("gameStarted")))
    return res

def build(cands, n, soon=True):
    cands = sorted(cands, key=lambda q: ((q["date"],) if soon else ()) + (G.get(q["grade"], 6), -q["proj"]))
    used, out = set(), []
    for _ in range(n):
        pick = [None] * 5
        for q in cands:
            if q["slug"] in used:
                continue
            if any(p and p["game"] == q["game"] and p["team"] != q["team"] for p in pick):
                continue
            for i, s in enumerate(SLOTS):
                if pick[i] is None and fits(q["pos"], s):
                    pick[i] = q
                    break
        if None in pick:
            break
        used |= {q["slug"] for q in pick}
        out.append(pick)
    return out

def run():
    pl, sq = lineups("CAREER"), lineups("SQUAD")
    allc = cards()
    gm = games(allc)
    starters = [q for q in gm.values() if q["started"]]
    print(f"::notice title=sim::{len(allc)} jugadors amb carta comuna, {len(gm)} jugaven avui, {len(starters)} titulars")
    for name, ls, soon in (("PERSONAL", pl, True), ("EQUIP", sq, False)):
        keep = [l for l in ls if l["first"] < CUT]
        redo = [l for l in ls if l["first"] >= CUT]
        print(f"SIM {name}: alineacions fetes")
        for l in ls:
            print(f"SIM   {'(ja començada a les 13:50) ' if l in keep else ''}{l['score']}: " + ", ".join(f"{a[0]} {a[2]}" for a in l["players"]))
        taken = {a[1] for l in keep for a in l["players"]} if soon else set()
        cands = [q for q in starters if q["slug"] not in taken and q["date"] >= CUT]
        sims = build(cands, len(redo), soon)
        print(f"SIM {name}: el bot n'hauria fet (amb els onzes oficials)")
        for p in sims:
            print(f"SIM   {sum(q['score'] for q in p):.1f}: " + ", ".join(f"{q['name']} ({q['grade']}, {q['date'].astimezone(M):%H:%M}) {q['score']}" for q in p))
