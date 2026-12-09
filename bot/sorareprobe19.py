"""Prova (9/12): competicions de la jornada (slug, format, raresa, tancament)."""
from bot import sorarelineup as sl
from bot.sorare import gql, token
for q in (sl.FIXTURE, sl.FIXTURE_LIVE):
    try:
        fx = gql(q, token=token())["so5"]["so5Fixture"]
    except Exception as e:
        print("PROBE ERR", e); continue
    print("PROBE GW", fx["gameWeek"], fx.get("cutOffDate"))
    for l in fx["so5Leaderboards"]:
        if l["isArena"]:
            continue
        print("PROBE", l["slug"], "|", l["displayName"], "|", l["format"]["title"], "|", l.get("mainRarityType"), "|", l.get("cutOffDate"), (l.get("canCompose") or {}).get("value"))
