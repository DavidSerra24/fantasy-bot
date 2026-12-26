"""(26/12) Missió «Duels» del 19/12: duels guanyats i entrades guanyades dels jugadors triats aquell dia."""
from bot.sorare import gql, token
Q = """query($q: String!) { football { searchPlayers: allPlayers(first: 1, search: $q) { nodes { slug } } } }"""
F = """query($s: String!) { anyPlayer(slug: $s) { displayName ... on Player { allPlayerGameScores(first: 6) { nodes { anyGame { date }
  ... on PlayerGameScore { anyPlayerGameStats { ... on PlayerGameStats { minsPlayed duelWon wonTackle accuratePass } } } } } } } }"""
SL = ["christoph-klarer", "dani-de-wit", "bruno-unusic", "carles-perez-sayol", "ivan-martin-nunez", "jhon-jader-solis-cordoba"]
from bot import soraremissions as sm
for s in SL:
    try:
        d = gql(F, {"s": s}, token=token())["anyPlayer"]
    except Exception as e:
        print("PROBE", s, "ERR", str(e)[:120]); continue
    if not d:
        print("PROBE", s, "no trobat"); continue
    for n in d["allPlayerGameScores"]["nodes"]:
        if n["anyGame"]["date"][:10] in ("2026-12-19", "2026-12-20"):
            print("PROBE", d["displayName"], n["anyGame"]["date"], n.get("anyPlayerGameStats"))
