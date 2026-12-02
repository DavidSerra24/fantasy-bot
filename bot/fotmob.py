"""Onzes oficials i calendari de partits. Abans de FotMob; des de l'1/12 FotMob respon 401 (cal una signatura) i
les dades surten de LiveScore (API pública, sense navegador), convertides al mateix format que donava FotMob.

FotMob: onze oficial d'un partit (sovint surt abans que a Sorare, quan el club el publica).

FotMob dona també onzes previstos («predicted») i l'onze del partit anterior («lastStarting11»): només compta
lineupType «standard» (onze oficial), amb 11 titulars per equip i com a molt 3 h abans del partit.
Sense navegador (només requests), perquè es pugui fer servir des de qualsevol workflow.
"""
import datetime as dt
import re
import unicodedata

import requests

H = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/129.0 Safari/537.36"}
STOP = {"fc", "cf", "ac", "sc", "afc", "cd", "ud", "rc", "ss", "us", "calcio", "club", "de", "real", "sk", "fk", "kv", "spor",
        "kulubu", "d", "sv", "vfb", "vfl", "tsg", "1", "as", "ogc", "losc", "rcd", "sd", "ca", "sporting", "fussball", "football"}
_days = {}
LS = "https://prod-cdn-public-api.livescore.com/v1/api/app"
CC = {"spain": "ESP", "england": "ENG", "italy": "ITA", "germany": "GER", "france": "FRA", "argentina": "ARG",
      "paraguay": "PRY", "portugal": "POR", "netherlands": "NED", "brazil": "BRA", "usa": "USA", "scotland": "SCO",
      "belgium": "BEL", "turkey": "TUR"}
_lg = {}
_EV = {}


def _status(ev):
    eps = (ev.get("Eps") or "").strip()
    e = eps.lower()
    canc = e.startswith(("postp", "canc", "aband", "susp", "awd")) or e in ("pp", "can")
    fin = e in ("ft", "aet", "ap", "aw", "awarded", "fin")
    st = {"utcTime": None, "started": bool(eps) and e not in ("ns", "") and not canc, "finished": fin, "cancelled": canc,
          "reason": {"long": ("Postponed" if e.startswith("postp") else eps)}}
    try:
        st["utcTime"] = dt.datetime.strptime(str(ev.get("Esd")), "%Y%m%d%H%M%S").replace(tzinfo=dt.timezone.utc) \
            .isoformat().replace("+00:00", "Z")
    except Exception:
        pass
    if ev.get("Trp1") not in (None, "") and ev.get("Trp2") not in (None, ""):
        st["reason"]["penalties"] = [int(ev["Trp1"]), int(ev["Trp2"])]
    if ev.get("Tr1") not in (None, ""):
        st["scoreStr"] = f"{ev.get('Tr1')} - {ev.get('Tr2')}"
    return st


def day_leagues(day):
    """Lligues i partits d'un dia (UTC) de LiveScore, amb el format de FotMob (`leagues[].matches[]`)."""
    k = day.strftime("%Y%m%d")
    if k in _lg:
        return _lg[k]
    out = []
    try:
        js = requests.get(f"{LS}/date/soccer/{k}/0?MD=1", headers=H, timeout=20).json()
    except Exception as e:
        print(f"::warning title=LiveScore::{k}: {str(e)[:150]}")
        js = {}
    for stg in js.get("Stages", []):
        ccd = (stg.get("Ccd") or "").lower()
        lg = {"name": stg.get("Snm") or stg.get("CompN") or "", "ccode": CC.get(ccd, "INT" if not ccd or "champ" in ccd
              or "europa" in ccd or "conference" in ccd or "international" in ccd or "world" in ccd else ccd[:3].upper()),
              "matches": []}
        for ev in stg.get("Events", []):
            try:
                t1, t2 = ev["T1"][0], ev["T2"][0]
            except Exception:
                continue

            def side(t, sc):
                try:
                    sc = int(sc)
                except Exception:
                    sc = None
                return {"name": t.get("Nm"), "longName": t.get("Nm"), "id": t.get("ID"), "score": sc}
            m = {"id": ev.get("Eid"), "home": side(t1, ev.get("Tr1")), "away": side(t2, ev.get("Tr2")), "status": _status(ev)}
            _EV[str(m["id"])] = m
            lg["matches"].append(m)
        out.append(lg)
    _lg[k] = out
    return out


def lineup(mid):
    """[{'name': equip, 'starters': [noms], 'subs': [noms]}, …] de LiveScore, o [] si encara no hi ha onze."""
    try:
        # (2/12) LiveScore també publica l'onze **previst** (LuC 0): només compta l'oficial (marcador `LuC` = 1). Error
        # del 2/12: Pedro Neto i Elvedi (partits de les 20:30) sortien «titulars» a les 18:40 amb l'onze previst
        sb = requests.get(f"{LS}/scoreboard/soccer/{mid}?MD=1", headers=H, timeout=20).json()
        if str(sb.get("LuC")) != "1":
            return []
        js = requests.get(f"{LS}/lineups/soccer/{mid}?MD=1", headers=H, timeout=20).json()
    except Exception:
        return []
    m = _EV.get(str(mid)) or {}
    out = []
    for t in sorted(js.get("Lu") or [], key=lambda x: x.get("Tnb", 0)):
        def nm(p):
            return p.get("Snm") or f"{p.get('Fn') or ''} {p.get('Ln') or ''}".strip()
        ps = t.get("Ps") or []
        team = ((m.get("home") if t.get("Tnb") == 1 else m.get("away")) or {}).get("name") or ""
        out.append({"name": team, "starters": [nm(p) for p in ps if p.get("Fp") or (p.get("Pos") or 9) < 5],
                    "subs": [nm(p) for p in ps if not (p.get("Fp") or (p.get("Pos") or 9) < 5)]})
    return out


def norm(s):
    s = unicodedata.normalize("NFKD", s or "").encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9 ]+", " ", s).split()


def team_score(a, b):
    ta, tb = set(norm(a)) - STOP, set(norm(b)) - STOP
    return len(ta & tb) + (1 if any(len(x) >= 4 and (x.startswith(y) or y.startswith(x)) for x in ta for y in tb if len(y) >= 4) else 0)


def same_player(a, b):
    """Sorare i FotMob escriuen els noms diferent: igual, o mateix cognom (última paraula) i inicial compatible."""
    ta, tb = norm(a), norm(b)
    if not ta or not tb:
        return False
    if ta == tb or set(ta) <= set(tb) or set(tb) <= set(ta):
        return True
    return ta[-1] == tb[-1] and (len(ta) == 1 or len(tb) == 1 or ta[0][0] == tb[0][0])


def matches(day):
    k = day.strftime("%Y%m%d")
    if k not in _days:
        _days[k] = [m for lg in day_leagues(day) for m in lg.get("matches", [])]
    return _days[k]


YOUTH = re.compile(r"\b(u\d\d|ii|b|women|w|femenino|feminine|reserves?|youth|juvenil)\b", re.I)


def find(home, away, when):
    """id del partit de FotMob: mateixos equips (local i visitant) i mateixa hora (±20 min). FotMob agrupa per dia
    local: es miren el dia d'abans, el mateix i el de després. Els equips filials, juvenils o femenins no compten
    (llevat que el nom de Sorare també ho sigui)."""
    best, bs = None, 0
    youth = bool(YOUTH.search(home) or YOUTH.search(away))
    for d in (when - dt.timedelta(days=1), when, when + dt.timedelta(days=1)):
        for m in matches(d):
            hn, an = m["home"].get("longName") or m["home"]["name"], m["away"].get("longName") or m["away"]["name"]
            if not youth and (YOUTH.search(hn) or YOUTH.search(an)):
                continue
            t = (m.get("status") or {}).get("utcTime")
            try:
                if not t or abs((dt.datetime.fromisoformat(t.replace("Z", "+00:00")) - when).total_seconds()) > 20 * 60:
                    continue
            except ValueError:
                continue
            sc = min(team_score(home, hn), team_score(away, an))
            if sc > bs:
                best, bs = m["id"], sc
    return best if bs > 0 else None


def starters(home, away, when):
    """Llista de noms dels titulars oficials dels dos equips, o None si FotMob encara no té l'onze oficial."""
    mid = find(home, away, when)
    if not mid:
        return None
    # només l'onze oficial (LuC = 1, vegeu lineup); com abans, com a molt 3 h abans del partit
    if when - dt.datetime.now(dt.timezone.utc) > dt.timedelta(hours=3):
        return None
    sides = lineup(mid)
    if len(sides) != 2 or any(len(s["starters"]) < 11 for s in sides):
        return None
    return [n for s in sides for n in s["starters"]]


def starters_by_team(home, away, when):
    """{nom de l'equip a FotMob: [titulars]} dels dos equips, o None si encara no hi ha onze oficial."""
    mid = find(home, away, when)
    if not mid:
        return None
    if when - dt.datetime.now(dt.timezone.utc) > dt.timedelta(hours=3):
        return None
    sides = lineup(mid)
    if len(sides) != 2 or any(len(s["starters"]) < 11 for s in sides):
        return None
    return {s["name"]: s["starters"] for s in sides}


TOP = re.compile(r"laliga|la liga|segunda|primera division|premier league|serie a|bundesliga|ligue 1|champions league|europa league", re.I)


TOPC = {"ESP", "ENG", "ITA", "GER", "FRA", "INT"}
_SQ = {}


def postponed(days=6, ccode="ESP", top=False, squads=False):
    """Equips (nom de FotMob) amb un partit aplaçat o suspès en els propers `days` dies (lligues del país `ccode`).
    top=True: les lligues dels Fantasy de tots els països (LaLiga, Premier, Serie A, Champions…)."""
    import json as _json
    out = set()
    now = dt.datetime.now(dt.timezone.utc)
    man = _manual(now)
    pages = []
    for k in range(days + 1):
        d = now + dt.timedelta(days=k)
        pages.append(day_leagues(d))

    def leagues():
        for lgs in pages:
            for lg in lgs:
                if ccode and not top and lg.get("ccode") != ccode:
                    continue
                if top and lg.get("ccode") not in TOPC:
                    continue
                # només LaLiga i LaLiga 2 (no la femenina, la Primera RFEF ni la Copa); amb top, també les altres dels Fantasy
                lname = (lg.get("name") or "").lower()
                ok = TOP.search(lname) if top else re.search(r"laliga|la liga|segunda|primera division", lname)
                if not ok or re.search(r"women|femen|f$|rfef|federaci|copa|cup(?! )|u21|u19|youth", lname):
                    continue
                yield lg, lname
    if man and any(not e.get("date") for e in man.values()):  # primer partit de cada equip avisat a mà
        for lg, lname in leagues():
            for m in lg.get("matches", []):
                _man_hit(man, m, lname)
        _manual_save(man)
    for lg, lname in leagues():
        for m in lg.get("matches", []):
            st = m.get("status") or {}
            txt = _json.dumps(st).lower()
            mt = _man_hit(man, m, lname)
            # un aplaçament d'una hora ja passada no compta (8/11: la setmana vinent aquests equips tornen a jugar normal)
            ut = st.get("utcTime")
            past = bool(ut) and dt.datetime.fromisoformat(ut.replace("Z", "+00:00")) < now
            if not mt and past:
                continue
            if st.get("cancelled") or "postpon" in txt or '"pp"' in txt or "aplaz" in txt or mt:
                names = [m[side].get("longName") or m[side]["name"] for side in ("home", "away")]
                if any(YOUTH.search(x) for x in names):
                    continue
                print(f"::notice title=aplaçat::{lg.get('name')}: {' - '.join(names)} ({st.get('utcTime')}){' (avís del David)' if mt else ''} {txt[:200]}")
                out.update(names)
                for side, nm in zip(("home", "away"), names):
                    if m[side].get("id"):
                        _SQ.setdefault(nm, m[side]["id"])
    _manual_save(man)
    if squads:
        return {nm: squad(_SQ[nm]) if nm in _SQ else [] for nm in out}
    return out


def started(days_back=2, ccode="ESP"):
    """Equips de LaLiga / LaLiga 2 amb un partit començat o acabat avui o els últims `days_back` dies (7/11: mentre el
    Deportivo jugava, SorareInside només tenia l'onze del partit en joc i els suplents sortien com a 0%)."""
    out = set()
    now = dt.datetime.now(dt.timezone.utc)
    for k in range(days_back + 1):
        d = now - dt.timedelta(days=k)
        lgs = day_leagues(d)
        for lg in lgs:
            lname = (lg.get("name") or "").lower()
            if lg.get("ccode") != ccode or not re.search(r"laliga|la liga|segunda|primera division", lname) \
                    or re.search(r"women|femen|f$|rfef|federaci|copa|cup(?! )|u21|u19|youth", lname):
                continue
            for m in lg.get("matches", []):
                st = m.get("status") or {}
                if (st.get("started") or st.get("finished")) and not st.get("cancelled"):
                    out.update(m[side].get("longName") or m[side]["name"] for side in ("home", "away"))
    return out


# Aplaçaments que el David diu per Telegram («/aplaçat Castellón», 5/11) abans que FotMob ho marqui:
# state/postponed_manual.json {equip: {"added": ISO, "date": ISO del partit aplaçat o null}}. S'aplica només al primer
# partit de l'equip després de l'avís (el de la data desada) i s'esborra quan aquell dia ja ha passat.
def _manual(now):
    try:
        from bot.web import load_json
        man = load_json("postponed_manual.json", {})
    except Exception:
        return {}
    for t, e in list(man.items()):
        if e.get("date") and dt.datetime.fromisoformat(e["date"]) < now - dt.timedelta(hours=6):
            del man[t]
    return man


def add_manual(team):
    from bot.web import load_json, save_json
    man = load_json("postponed_manual.json", {})
    man[team] = {"added": dt.datetime.now(dt.timezone.utc).isoformat(), "date": None}
    save_json("postponed_manual.json", man)


def _man_hit(man, m, lname):
    if not man or not re.search(r"laliga|la liga|segunda|primera division|premier|serie a|champions|europa", lname):
        return None
    try:
        D = dt.datetime.fromisoformat(((m.get("status") or {}).get("utcTime") or "").replace("Z", "+00:00"))
    except Exception:
        return None
    for t, e in man.items():
        names = [m[side].get("longName") or m[side].get("name") or "" for side in ("home", "away")]
        if not any(team_score(t, n) > 0 for n in names) or any(YOUTH.search(n) for n in names):
            continue
        if e.get("date"):
            if abs((D - dt.datetime.fromisoformat(e["date"])).total_seconds()) < 3 * 3600:
                return t
        elif D > dt.datetime.fromisoformat(e["added"]) - dt.timedelta(hours=3):
            if not e.get("_cand") or D < dt.datetime.fromisoformat(e["_cand"]):
                e["_cand"] = D.isoformat()
    return None


def _manual_save(man):
    if not man:
        return
    changed = False
    for e in man.values():
        if not e.get("date") and e.get("_cand"):
            e["date"] = e.pop("_cand")
            changed = True
        e.pop("_cand", None)
    if changed:
        try:
            from bot.web import save_json
            save_json("postponed_manual.json", man)
        except Exception:
            pass


def squad(team_id):
    """Noms dels jugadors de la plantilla d'un equip de FotMob."""
    # (1/12) LiveScore no dona la plantilla per l'API pública: es fan servir els noms dels onzes dels últims partits
    # de l'equip que el bot ha vist (no n'hi ha cap si no ha mirat aquells dies) → normalment [] i es fa servir
    # state/ff_player_teams.json
    out = []
    for mid, m in list(_EV.items()):
        if str(team_id) in (str(m["home"].get("id")), str(m["away"].get("id"))) and (m.get("status") or {}).get("started"):
            sides = lineup(mid)
            i = 0 if str(team_id) == str(m["home"].get("id")) else 1
            if len(sides) == 2:
                out += sides[i]["starters"] + sides[i]["subs"]
    return sorted(set(out))



if __name__ == "__main__":
    import sys
    if len(sys.argv) > 2 and sys.argv[1] == "--aplaca":
        add_manual(" ".join(sys.argv[2:]))
    print("::notice title=aplaçats::" + ", ".join(sorted(postponed())))
    for t, ns in postponed(days=10, top=True, squads=True).items():
        print(f"::notice title=plantilla {t}::{len(ns)}: {', '.join(ns[:40])}")
