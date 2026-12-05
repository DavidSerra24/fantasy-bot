"""Mode del tauler personal del Set (decisió del David, 2/12): el primer mes, «primer els que juguen abans»; des de
`personal_like_squad_from` (config/sorare_set.json, dimarts 8/12), com el tauler d'equip: per impacte / punts previstos
sense mirar l'hora, i al futbol, si s'acaben els del 80–90%, els del 70%, 60%…"""
import datetime as dt
import json
import os

_CFG = os.path.join(os.path.dirname(__file__), "..", "config", "sorare_set.json")


def like_squad(when):
    """True si les alineacions amb partits a partir de `when` (datetime amb zona) es fan com el tauler d'equip."""
    try:
        frm = json.load(open(_CFG)).get("personal_like_squad_from")
        return bool(frm) and when >= dt.datetime.fromisoformat(frm)
    except Exception:
        return False


def more_games(sport, now):
    """Queden partits que encara no han començat avui (hora de Madrid; l'NBA, la nit fins a les 8:00)?"""
    from zoneinfo import ZoneInfo
    import requests
    MAD = ZoneInfo("Europe/Madrid")
    loc = now.astimezone(MAD)
    try:
        if sport == "NBA":
            end = loc.replace(hour=8, minute=0, second=0, microsecond=0)
            if end <= loc:
                end += dt.timedelta(days=1)
            for d in {loc.date(), (loc - dt.timedelta(hours=12)).date(), end.date()}:
                js = requests.get(f"https://site.api.espn.com/apis/site/v2/sports/basketball/nba/scoreboard?dates={d:%Y%m%d}", timeout=20).json()
                for e in js.get("events", []):
                    t = dt.datetime.fromisoformat(e["date"].replace("Z", "+00:00"))
                    if now + dt.timedelta(minutes=10) < t < end.astimezone(dt.timezone.utc):
                        return True
            return False
        from bot import fotmob
        end = (loc.replace(hour=0, minute=0, second=0, microsecond=0) + dt.timedelta(days=1)).astimezone(dt.timezone.utc)
        for d in {now.date(), end.date()}:
            for lg in fotmob.day_leagues(dt.datetime.combine(d, dt.time(12), dt.timezone.utc)):
                if lg.get("ccode") not in fotmob.TOPC | {"POR", "NED", "BRA", "USA", "SCO", "BEL", "TUR", "ARG"}:
                    continue
                if fotmob.YOUTH.search(lg.get("name") or "") or "women" in (lg.get("name") or "").lower():
                    continue
                for m in lg.get("matches", []):
                    st = m.get("status") or {}
                    t = st.get("utcTime")
                    if t and not st.get("started") and not st.get("cancelled") and \
                            now + dt.timedelta(minutes=10) < dt.datetime.fromisoformat(t.replace("Z", "+00:00")) < end:
                        return True
        return False
    except Exception as e:
        print(f"::warning title=Set partits pendents::{str(e)[:150]}")
        return False


def restart_hold(sport, mode, st, now=None):
    """(5/12, el David) un tauler perdut (FAILED) no es reinicia fins a les 8:00 (hora de Madrid) després dels seus partits:
    les puntuacions encara es poden revisar i el nivell es pot acabar podent reclamar. Torna True si s'ha d'esperar
    (i ho desa a state/set_hold.json perquè el planificador hi faci comprovacions fins aleshores)."""
    from zoneinfo import ZoneInfo
    from bot.web import load_json, save_json
    MAD = ZoneInfo("Europe/Madrid")
    now = now or dt.datetime.now(dt.timezone.utc)
    ds = [dt.datetime.fromisoformat(a["game"]["date"].replace("Z", "+00:00")) for l in (st.get("myLineups") or []) if l
          for a in (l.get("taskAppearances") or []) if a and a.get("game")]
    key = f"{sport}:{mode}"
    hold = load_json("set_hold.json", {}) or {}
    if not ds:
        return False
    # (5/12, el David) si aquell dia encara queden partits, es reinicia de seguida (per fer alineacions amb aquells
    # partits); només quan ja no en queden s'espera fins a les 8:00 per si es revisen les puntuacions
    if more_games(sport, now):
        if key in hold:
            hold.pop(key)
            save_json("set_hold.json", hold)
        return False
    end = max(max(ds) + dt.timedelta(hours=2), now).astimezone(MAD)
    rel = end.replace(hour=8, minute=0, second=0, microsecond=0)
    if rel <= end:
        rel += dt.timedelta(days=1)
    rel = rel.astimezone(dt.timezone.utc)
    if now < rel:
        if hold.get(key) != rel.isoformat():
            hold[key] = rel.isoformat()
            save_json("set_hold.json", hold)
            print(f"::notice title=Set {key}::tauler perdut; espero fins a {rel.astimezone(MAD):%d/%m %H:%M} per si es revisen les puntuacions")
        return True
    if key in hold:
        hold.pop(key)
        save_json("set_hold.json", hold)
    return False
