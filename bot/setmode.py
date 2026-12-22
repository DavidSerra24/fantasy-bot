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
    """(5/12, el David) un tauler perdut (FAILED) no es reinicia fins a les 7:30 (13/12; abans 8:00) (hora de Madrid) després dels seus partits:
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
    # (13/12, el David: amb 4 alineacions com a molt al dia, «pot esperar a reiniciar fins a les 7:30 del matí, per si
    # hi ha revisions») sempre s'espera fins a les 7:30 següents a l'últim partit (abans, si quedaven partits aquell dia,
    # es reiniciava de seguida, i si no, a les 8:00)
    # (17/12) error: abans era max(últim partit, ara) i, passades les 7:30, l'espera es movia sempre a l'endemà (el Set NBA
    # perdut el 16/12 no es va reiniciar mai i no es van fer els partits de la matinada del 17/12). Ara: les 7:30
    # següents al final de l'últim partit (inici + 3 h)
    # (22/12) error: l'últim partit de l'NBA era a les 4:30 (Madrid); inici + 3 h = 7:30 just i l'espera passava a les 7:30
    # de l'endemà (es perdia un dia sencer). Ara: les 7:30 que tanquen el dia de partits (gday) de l'últim partit; si el
    # partit encara no s'ha acabat (inici + 3 h), fins aleshores
    end = (max(ds) + dt.timedelta(hours=3)).astimezone(MAD)
    d0 = dt.date.fromisoformat(gday(max(ds))) + dt.timedelta(days=1)
    rel = dt.datetime(d0.year, d0.month, d0.day, 7, 30, tzinfo=MAD)
    rel = max(rel, end).astimezone(dt.timezone.utc)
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


# (13/12, el David: «el bot al tauler personal NBA i futbol només farà 4 alineacions al dia» i «diguem que pot fer un
# intent de nivell al dia»: es va passar el nivell 4 i va fer les del nivell 5, el que val 100 €, amb els dos o tres
# partits que quedaven) cada dia de partits (de les 7:30 a les 7:30, Madrid; la nit de l'NBA és del dia anterior) el
# tauler personal fa alineacions noves d'un sol nivell, com a molt 4: si un nivell ve de l'altre dia amb 2 vides, avui
# se'n fan 2 i, si es reclama, el nivell següent ja és per a l'endemà
DAILY_MAX = 4


def gday(when):
    from zoneinfo import ZoneInfo
    return (when.astimezone(ZoneInfo("Europe/Madrid")) - dt.timedelta(hours=7, minutes=30)).date().isoformat()


def quota_left(sport, day, step_id, existing=0):
    """Alineacions noves que encara es poden fer aquell dia per al nivell `step_id` (`existing`: les del nivell actual
    d'aquell dia, per si no estaven apuntades)."""
    from bot.web import load_json, save_json
    d = load_json("set_daily.json", {}) or {}
    rec = d.get(sport, {}).get(day)
    if not isinstance(rec, dict) and existing:  # alineacions d'avui encara no apuntades: el dia queda lligat a aquest nivell
        rec = {"step": step_id, "n": max(rec or 0, existing)}
        d.setdefault(sport, {})[day] = rec
        save_json("set_daily.json", d)
    if isinstance(rec, dict):
        if rec.get("step") and rec["step"] != step_id:
            return 0  # avui ja s'ha jugat un altre nivell
        done = rec.get("n", 0)
    else:
        done = rec or 0
    return max(0, DAILY_MAX - max(done, existing))


def note_new(sport, day, step_id, n=1):
    from bot.web import load_json, save_json
    if not n:
        return
    d = load_json("set_daily.json", {}) or {}
    s_ = d.setdefault(sport, {})
    rec = s_.get(day)
    if not isinstance(rec, dict):
        rec = {"step": step_id, "n": rec or 0}
    rec.setdefault("step", step_id)
    rec["n"] = max(0, rec.get("n", 0) + n)
    s_[day] = rec
    for k in sorted(s_)[:-7]:
        s_.pop(k)
    save_json("set_daily.json", d)


def release_on_claim(sport, st, now=None):
    """(17/12, error: el nivell 2 tenia una alineació per al 17/12, feta el 14/12, i es va reclamar abans que es jugués;
    el 17/12 va quedar lligat al nivell 2 i el nivell 3 no va poder fer cap alineació) en reclamar un nivell, els dies
    (d'avui en endavant) lligats a aquell nivell que encara no ha jugat cap partit queden lliures per al nivell següent."""
    from bot.web import load_json, save_json
    now = now or dt.datetime.now(dt.timezone.utc)
    d = load_json("set_daily.json", {}) or {}
    s_ = d.get(sport) or {}
    today = gday(now)
    starts = {}
    for l in st.get("myLineups") or []:
        ds = [dt.datetime.fromisoformat(a["game"]["date"].replace("Z", "+00:00")) for a in (l or {}).get("taskAppearances") or []
              if a and a.get("game")]
        if ds:
            starts.setdefault(gday(min(ds)), []).append(min(ds))
    changed = False
    for day in list(s_):
        rec = s_[day]
        if isinstance(rec, dict) and rec.get("step") == st["id"] and day >= today:
            if not any(t <= now for t in starts.get(day, [])):
                s_.pop(day); changed = True
                print(f"::notice title=Set {sport}::el dia {day} queda lliure per al nivell següent (el nivell reclamat no hi havia jugat)")
    if changed:
        save_json("set_daily.json", d)
