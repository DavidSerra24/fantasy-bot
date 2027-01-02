"""Planificador (cada 30 minuts, molt lleuger: sense navegador).

Mira els tancaments i decideix què cal fer en els propers 30 minuts:
  - Matí (9 h, hora de Madrid), cada dia: Predicted11 de totes les jornades obertes i FutbolFantasy dels jocs buits
    (els extres de LaLiga, només el dia que tanquen).
  - Predicted11: última revisió 50 min abans del tancament (que és 2 h abans del primer partit).
  - FutbolFantasy: revisió final 50 min abans del primer partit (amb els onzes oficials si ja hi són).
Escriu state/actions.json: [{"at": ISO UTC, "do": "p11"|"ff"|"fffinal", "comp": ...}]
"""
import datetime as dt
import json
import os
import re
import time

import requests
from zoneinfo import ZoneInfo

from bot.web import STATE, load_json

MADRID = ZoneInfo("Europe/Madrid")
UTC = dt.timezone.utc
P11 = ["laliga", "laliga2", "premier-league", "serie-a", "champions"]
FF_LABEL = {"laliga": "LaLiga ·", "laliga2": "LaLiga 2 ·", "premier-league": "Premier League ·",
            "serie-a": "Serie A ·", "champions": "Champions ·", "europa-league": "Europa League ·"}
LEAD = dt.timedelta(minutes=50)       # FutbolFantasy: revisió final (onzes oficials)
LEAD_P11 = dt.timedelta(minutes=50)   # Predicted11: última revisió (si GitHub comença tard, no passa res)
WINDOW = dt.timedelta(minutes=90)  # s'agafa l'acció si toca dins els propers 90 min (GitHub arrenca ~1 cop per hora i tard) i s'espera fins a l'hora exacta


def p11_deadline(comp):
    h = requests.get(f"https://www.predicted11.com/es/{comp}", headers={"User-Agent": "Mozilla/5.0"}, timeout=30).text
    m = re.search(r'data-countdown-end="(\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d)', h)
    return dt.datetime.fromisoformat(m.group(1)).replace(tzinfo=UTC) if m else None


def ff_deadline(comp, ffd):
    pref = FF_LABEL[comp]
    for label, end in ffd.items():
        if label.startswith(pref) and not (comp == "laliga" and label.startswith("LaLiga 2")):
            return dt.datetime.strptime(end, "%Y-%m-%d %H:%M:%S").replace(tzinfo=MADRID).astimezone(UTC)
    return None


# Carril ràpid (decisió del David, 6/11): accions curtes i amb hora justa (Sorare, Collectibol) que no han d'esperar
# les llargues (Fantasy, Predicted11, Mister amb el navegador). bot/execute.py les fa en paral·lel.
FAST = {"digest", "sorare", "sorarefset", "sorarearenas", "sorarearena", "sorarexi", "soraremission", "soraresetscan",
        "soraresetgo", "soraresetrev", "collectibol", "sorarefclaim", "soraresetclaim", "sorareinseason"}


def is_fast(a):
    return a.get("do") in FAST


KICK = {}  # competició → primer partit de la propera jornada (es desa a state/mister_kickoffs.json)


def missed_arenas(now):
    """Avís si una Arena proposada (porter vigilat o «fins a l'últim moment») s'havia d'enviar i ja ha passat l'hora sense
    que cap execució l'hagi feta (7/11: Murić, la feina manual es va tallar). Així el David ho sap de seguida."""
    from bot.notify import telegram
    from bot.web import STATE_LOCK, save_json
    with STATE_LOCK:
        st = load_json("sorare_gkarena.json", {})
        ch = False
        for key_, v in st.items():
            if v.get("status") == "proposed" and v.get("submit_at") and dt.datetime.fromisoformat(v["submit_at"]) + dt.timedelta(minutes=6) < now:
                v["status"] = "missed"; ch = True
                telegram(f"⚠️ L'Arena amb {v['gk']['name']} no s'ha enviat a l'hora (cap execució hi ha arribat). Si hi havies dit «sí», ja no es pot fer.")
        if ch:
            save_json("sorare_gkarena.json", st)
        ar = load_json("sorare_arenas.json", {})
        ch = False
        for a in (ar.get("asks") or {}).values():
            if a.get("status") == "approved" and a.get("first") and dt.datetime.fromisoformat(a["first"]) < now:
                a["status"] = "missed"; ch = True
                telegram(f"⚠️ L'Arena amb {a.get('gk_name') or a.get('gk')} que havies aprovat no s'ha enviat a l'hora (cap execució hi ha arribat).")
        if ch:
            save_json("sorare_arenas.json", ar)


def plan(now=None, done=None, fast_only=False):
    """Retorna les accions pendents. Una acció és pendent si la seva hora ja ha arribat (o arriba
    en els propers 30 min), el joc encara no ha tancat i no s'ha fet abans (done).
    fast_only: només les accions ràpides (Sorare, Collectibol), sense llegir Predicted11 ni Telegram: les fa servir el
    carril ràpid de bot/execute.py mentre l'altre carril encara treballa (6/11)."""
    now = now or dt.datetime.now(UTC)
    done = set(done or [])
    local = now.astimezone(MADRID)
    ffd = load_json("deadlines_ff.json")
    acts, info = [], []

    def due(key, t, deadline):
        if key in done or deadline <= now:
            return False
        return t < now + WINDOW

    def add(key, t, do, comp, deadline):
        acts.append({"key": key, "at": max(t, now).isoformat(), "do": do, "comp": comp, "deadline": deadline.isoformat()})

    morning_t = local.replace(hour=9, minute=0, second=0, microsecond=0).astimezone(UTC)
    ff_today = None
    for comp in ([] if fast_only else P11 + ["europa-league"]):
        D = None
        if comp in P11:
            try:
                D = p11_deadline(comp)
            except Exception as e:
                info.append(f"{comp}: error llegint Predicted11 ({e})")
        K = ff_deadline(comp, ffd) or (D + dt.timedelta(hours=2) if D else None)
        if comp in ("laliga", "laliga2") and (D or K):
            # primer partit de la jornada (Mister). (1/12) primer el joc de jornada de FutbolFantasy («LaLiga · J15»):
            # Predicted11 tenia oberta la jornada dels partits avançats (2/12) i el bot creia que la jornada del Mister
            # començava el 2/12, i no pujava amb saldo negatiu («sense diners»)
            KICK[comp] = (K if K else D + dt.timedelta(hours=2)).isoformat()
        if D and D > now:
            info.append(f"{comp}: Predicted11 tanca {D.astimezone(MADRID):%a %d %H:%M}")
            # cada matí s'omple (o s'actualitza) tot el que és obert; la revisió final és sempre 50 min abans
            if True:
                k = f"p11-mati:{comp}:{local.date()}"
                if due(k, morning_t, D):
                    add(k, morning_t, "p11", comp, D)
            # Quiniela: recordatori per Telegram el dia abans i 5 h abans del tancament (només si està buida)
            for lead in (26, 5):
                k = f"quinrem:{comp}:{D.isoformat()}:{lead}"
                if due(k, D - dt.timedelta(hours=lead), D - dt.timedelta(hours=1)):
                    acts.append({"key": k, "at": max(D - dt.timedelta(hours=lead), now).isoformat(), "do": "quinrem", "comp": comp,
                                 "deadline": D.isoformat(), "text": f"{D.astimezone(MADRID):%a %d %H:%M}"})
            k = f"p11-final:{comp}:{D.isoformat()}"
            if due(k, D - LEAD_P11, D):
                add(k, D - LEAD_P11, "p11", comp, D)
        if K and K > now:
            info.append(f"{comp}: FutbolFantasy tanca {K.astimezone(MADRID):%a %d %H:%M}")
            if K.astimezone(MADRID).date() == local.date():
                ff_today = K if not ff_today else min(ff_today, K)
            k = f"ff-final:{comp}:{K.isoformat()}"
            if due(k, K - LEAD, K):
                add(k, K - LEAD, "fffinal", comp, K)
    # Quiniela (LAE) amb el mètode del David: proposta per Telegram 2 h abans que tanqui l'app (15 min abans del primer
    # partit; decisió del David, 7/11). Hores de la jornada de static.eduardolosilla.es, refetes cada 6 h.
    if not fast_only:
        try:
            from bot import losilla
            lst = load_json("losilla.json", {})
            if not lst.get("at") or now - dt.datetime.fromisoformat(lst["at"]) > dt.timedelta(hours=6) \
                    or (lst.get("kick") and dt.datetime.fromisoformat(lst["kick"]) < now):
                lst = dict(lst, **losilla.schedule())
            if lst.get("kick"):
                KQ = dt.datetime.fromisoformat(lst["kick"])
                CQ = KQ - losilla.CLOSE_BEFORE
                info.append(f"Quiniela J{lst['jornada']}: tanca {CQ.astimezone(MADRID):%a %d %H:%M}")
                k = f"losilla:{lst['temporada']}_{lst['jornada']}"
                if f"{lst['temporada']}_{lst['jornada']}" not in lst.get("sent", []) and due(k, CQ - dt.timedelta(hours=2), CQ):
                    add(k, CQ - dt.timedelta(hours=2), "losilla", f"{lst['temporada']}_{lst['jornada']}", CQ)
        except Exception as e:
            info.append(f"Quiniela (Eduardo Losilla): error ({type(e).__name__}: {str(e)[:150]})")
    # Resum del matí del Set i de les missions de les últimes 24 h, amb imatge (decisió del David, 12/11): a les 8:00
    dg_t = local.replace(hour=8, minute=0, second=0, microsecond=0).astimezone(UTC)
    k = f"digest:{local.date()}"
    if due(k, dg_t, dg_t + dt.timedelta(hours=3)):
        add(k, dg_t, "digest", None, dg_t + dt.timedelta(hours=3))
    # Mister: revisió abans de la resolució del mercat (5:00): retira pujes i ven els que han baixat de %
    pre_t = local.replace(hour=4, minute=15, second=0, microsecond=0).astimezone(UTC)
    k = f"mister-pre:{local.date()}"
    if due(k, pre_t, pre_t + dt.timedelta(minutes=40)):
        add(k, pre_t, "mister", "pre", pre_t + dt.timedelta(minutes=40))
    # Mister: pujes cada dia després de la renovació del mercat (5:00)
    mister_t = local.replace(hour=6, minute=0, second=0, microsecond=0).astimezone(UTC)
    k = f"mister:{local.date()}"
    if due(k, mister_t, mister_t + dt.timedelta(hours=12)):
        add(k, mister_t, "mister", None, mister_t + dt.timedelta(hours=12))
    # Mister: ofertes pels jugadors en venda (arriben a les 17:00 i a les 5:00)
    for hh in (5, 17):
        off_t = local.replace(hour=hh, minute=10, second=0, microsecond=0).astimezone(UTC)
        k = f"misteroff:{local.date()}:{hh}"
        # com a molt 4 h tard (11/11: les de les 17:10 es van fer a les 21:30 perquè les execucions anteriors fallaven)
        if due(k, off_t, off_t + dt.timedelta(hours=4)):
            add(k, off_t, "misteroff", None, off_t + dt.timedelta(hours=4))
    # Mister: alineació cada matí (6:40) i revisió final 45 min abans del primer partit de cada lliga
    xi_t = local.replace(hour=6, minute=40, second=0, microsecond=0).astimezone(UTC)
    k = f"misterxi:{local.date()}"
    if due(k, xi_t, xi_t + dt.timedelta(hours=12)):
        add(k, xi_t, "misterxi", None, xi_t + dt.timedelta(hours=12))
    for comp, iso in KICK.items():
        kt = dt.datetime.fromisoformat(iso)
        k = f"misterxi-final:{comp}:{iso}"
        if due(k, kt - dt.timedelta(minutes=45), kt):
            add(k, kt - dt.timedelta(minutes=45), "misterxi", comp, kt)
    # Extra de la Copa del Rey: revisió 40 min abans que tanqui (onzes oficials dels primers partits)
    if False and ffd.get("Extras"):  # (1/12) ara ho fa bot/ffspecial.py (revisió 50 min abans, amb l'id del joc)
        CT = dt.datetime.strptime(ffd["Extras"], "%Y-%m-%d %H:%M:%S").replace(tzinfo=MADRID).astimezone(UTC)
        k = f"copa-final:{CT.isoformat()}"
        if due(k, CT - dt.timedelta(minutes=40), CT):
            add(k, CT - dt.timedelta(minutes=40), "copa", None, CT)
    # Sorare Pro: omplir quan surt l'impacte previst (dimecres i diumenge 20:15), revisió 2 h abans i revisió final + Arena 40 min abans
    for wd in (2, 6):
        if local.weekday() == wd:
            t = local.replace(hour=20, minute=15, second=0, microsecond=0).astimezone(UTC)  # 20:15 (el David, 4/11)
            k = f"sorare-fill:{local.date()}"
            if due(k, t, t + dt.timedelta(hours=3)):
                add(k, t, "sorare", "fill", t + dt.timedelta(hours=3))
    sf = load_json("sorare_fixture.json", {})
    # (13/11) si l'estat no té la jornada que ve (fitxer vell: es va perdre en una cursa de la memòria cau entre
    # execucions), es demana a Sorare; si no, la GW730 es va quedar sense revisions del matí, de 2 h ni final
    if not sf.get("cutoff") or dt.datetime.fromisoformat(sf["cutoff"].replace("Z", "+00:00")) <= now:
        try:
            from bot.sorare import gql, token
            from bot.web import save_json
            f_ = gql("query { so5 { so5Fixture(sport: FOOTBALL, type: UPCOMING, eventType: CLASSIC) { slug gameWeek cutOffDate } } }",
                     token=token())["so5"]["so5Fixture"]
            if f_ and f_.get("cutOffDate"):
                sf = {"slug": f_["slug"], "gw": f_["gameWeek"], "cutoff": f_["cutOffDate"]}
                save_json("sorare_fixture.json", sf)
        except Exception as e:
            info.append(f"Sorare: no he pogut llegir la jornada ({type(e).__name__}: {str(e)[:100]})")
    if sf.get("cutoff"):
        C = dt.datetime.fromisoformat(sf["cutoff"].replace("Z", "+00:00"))
        if C > now:
            info.append(f"Sorare GW{sf.get('gw')}: tanca {C.astimezone(MADRID):%a %d %H:%M}")
        # revisió cada matí (9:30) els dies abans del tancament: dijous i divendres (tanca divendres), dilluns i dimarts (tanca dimarts)
        mt = local.replace(hour=9, minute=30, second=0, microsecond=0).astimezone(UTC)
        if mt < C - dt.timedelta(hours=2) and C - mt < dt.timedelta(hours=48):
            k = f"sorare-mati:{sf['slug']}:{local.date()}"
            if due(k, mt, C - dt.timedelta(hours=2)):
                add(k, mt, "sorare", "fill", C - dt.timedelta(hours=2))
        # (20/11) el tauler Pro i les In Season es fan dins de cada passada de Sorare Pro (sorareinseason.play)
        # (11/12, el David: «lo més ajustat possible») revisió final 12 min abans (dura ~1 min, només API); als 40 min
        # queda una revisió normal per si de cas
        for lead, mode in ((dt.timedelta(hours=2), "fill"), (dt.timedelta(minutes=40), "fill"), (dt.timedelta(minutes=12), "final")):
            k = f"sorare-{mode}:{sf['slug']}:{int(lead.total_seconds())}"
            if due(k, C - lead, C - dt.timedelta(minutes=3)):
                add(k, C - lead, "sorare", mode, C - dt.timedelta(minutes=3))
    # Sorare: competicions de la jornada JA COMENÇADA que tanquen més tard (11/11: All Star de la GW729 de seleccions,
    # tancava dijous a les 16:00): matí (9:30) del dia abans i del dia, 2 h abans i revisió final 40 min abans
    sl = load_json("sorare_live.json", {})
    if sl.get("cutoff"):
        C = dt.datetime.fromisoformat(sl["cutoff"].replace("Z", "+00:00"))
        if C > now:
            info.append(f"Sorare GW{sl.get('gw')} (jornada en joc): l'All Star tanca {C.astimezone(MADRID):%a %d %H:%M}")
            mt = local.replace(hour=9, minute=30, second=0, microsecond=0).astimezone(UTC)
            if mt < C - dt.timedelta(hours=2) and C - mt < dt.timedelta(hours=48):
                k = f"sorare-live-mati:{sl['slug']}:{local.date()}"
                if due(k, mt, C - dt.timedelta(hours=2)):
                    add(k, mt, "sorare", "livefill", C - dt.timedelta(hours=2))
            for lead, mode in ((dt.timedelta(hours=2), "livefill"), (dt.timedelta(minutes=40), "livefill"), (dt.timedelta(minutes=12), "livefinal")):
                k = f"sorare-{mode}:{sl['slug']}:{int(lead.total_seconds())}"
                if due(k, C - lead, C - dt.timedelta(minutes=3)):
                    add(k, C - lead, "sorare", mode, C - dt.timedelta(minutes=3))
    # Sorare: porters amb 10–79% → avís 1 h 15 min abans del partit i comprovació de l'onze oficial
    for g in load_json("sorare_gkwatch.json", {}).get("gks", []):
        G = dt.datetime.fromisoformat(g["date"].replace("Z", "+00:00"))
        for mins in (75, 55, 40, 25, 12):
            k = f"sorarexi:{g['game']}:{mins}"
            if due(k, G - dt.timedelta(minutes=mins), G):
                add(k, G - dt.timedelta(minutes=mins), "sorarexi", f"{g['game']}|{mins}", G)
    for key_, v in load_json("sorare_gkarena.json", {}).items():
        if v.get("status") == "proposed":
            S = dt.datetime.fromisoformat(v["submit_at"])
            k = f"sorarearena:{key_}"
            if due(k, S, S + dt.timedelta(minutes=5)):
                add(k, S, "sorarearena", key_, S + dt.timedelta(minutes=5))
    missed_arenas(now)
    try:  # confirmació per Telegram de cada «sí» (el David, 7/11: «no sé si m'ho farà o no»)
        from bot.sorarelineup import ack_yes
        ack_yes()
    except Exception as e:
        print(f"::warning title=sí::{str(e)[:200]}")
    # Sorare: Arenes fins a l'últim moment (6/11): proposta 50 min abans de cada hora de partits i enviament 6 min abans
    ar = load_json("sorare_arenas.json", {})
    for K_ in sorted(set(ar.get("kicks") or []))[:40]:
        K = dt.datetime.fromisoformat(K_)
        if K <= now:
            continue
        for m_ in (55, 45, 35, 25, 15):  # proposta quan ja hi ha l'onze del primer partit (surt ~1 h abans)
            k = f"sorarearenas-prop:{ar.get('fx')}:{K_}:{m_}"
            if due(k, K - dt.timedelta(minutes=m_), K - dt.timedelta(minutes=8)):
                add(k, K - dt.timedelta(minutes=m_), "sorarearenas", "prop", K - dt.timedelta(minutes=8))
        if any(a.get("status") in ("asked", "approved") for a in (ar.get("asks") or {}).values()):
            k = f"sorarearenas-go:{ar.get('fx')}:{K_}"
            if due(k, K - dt.timedelta(minutes=6), K - dt.timedelta(minutes=1)):
                add(k, K - dt.timedelta(minutes=6), "sorarearenas", "go|" + K_, K - dt.timedelta(minutes=1))
    # Sorare: Decisive Picker (les missions es renoven a les 9:00) a les 9:05 i 15 min abans de cada partit amb candidats
    t10 = local.replace(hour=9, minute=5, second=0, microsecond=0).astimezone(UTC)
    k = f"soraremission:{local.date()}"
    if due(k, t10, t10 + dt.timedelta(hours=12)):
        add(k, t10, "soraremission", "mati", t10 + dt.timedelta(hours=12))
    for gd in load_json("sorare_missions.json", {}).get("games", []):
        G = dt.datetime.fromisoformat(gd.replace("Z", "+00:00"))
        # els de <80% que juguen abans entren si surten titulars a l'onze oficial
        for mins in (50, 35, 25, 15, 8):  # l'onze surt ~1 h abans (de vegades més tard): es torna a mirar sovint
            k = f"soraremission:{gd}" + ("" if mins == 15 else f":{mins}")
            if due(k, G - dt.timedelta(minutes=mins), G):
                add(k, G - dt.timedelta(minutes=mins), "soraremission", gd, G)
    # Collectibol: avís quan un club amb llicència guanya (decisió del David, 1/11). Comprovacions del final del partit:
    # de 1 h 45 a 2 h 50 després de l'inici cada 4 min (pròrroga, afegit) i després cada 10 min fins a 4 h.
    try:
        from bot import collectibol
        for mid, g in collectibol.scan(now).items():
            if g.get("done") or not g.get("kick"):
                continue
            K = dt.datetime.fromisoformat(g["kick"].replace("Z", "+00:00"))
            for mins in list(range(105, 171, 4)) + list(range(180, 241, 10)):
                T = K + dt.timedelta(minutes=mins)
                k = f"collectibol:{mid}:{mins}"
                if due(k, T, T + dt.timedelta(minutes=30)):
                    add(k, T, "collectibol", f"{mid}|{mins}", T + dt.timedelta(minutes=30))
    except Exception as e:
        print(f"::warning title=collectibol::{str(e)[:200]}")
    # Mister: vigilància de cessions (Quique, 80–90%) cada hora fins a l'inici de la jornada de LaLiga 2
    try:
        # cada setmana fins que comença la jornada de LaLiga 2 (decisió del David, 4/11); abans, una data fixa
        kq = KICK.get("laliga2") or load_json("mister_kickoffs.json", {}).get("laliga2")
        if not kq:
            raise FileNotFoundError
        until = dt.datetime.fromisoformat(kq).astimezone(UTC)
        # només el dia que comença la jornada, de les 5:00 (ja resoltes les ofertes del mercat) fins a l'inici
        # (decisió del David, 4/11)
        start = until.astimezone(MADRID).replace(hour=5, minute=0, second=0, microsecond=0).astimezone(UTC)
        for h in range(0, 3):
            T = (now + dt.timedelta(hours=h)).replace(minute=10, second=0, microsecond=0)
            k = f"misterloan:{T.isoformat()}"
            if start <= T <= until and due(k, T, T + dt.timedelta(minutes=50)):
                add(k, T, "misterloan", None, T + dt.timedelta(minutes=50))
    except FileNotFoundError:
        pass
    # Sorare Set NBA (decisió del David, 30/10): escaneig a les 9:35 i alineacions 12 min abans del primer partit
    t935 = local.replace(hour=9, minute=35, second=0, microsecond=0).astimezone(UTC)
    k = f"soraresetscan:{local.date()}"
    if due(k, t935, t935 + dt.timedelta(hours=12)):
        add(k, t935, "soraresetscan", "9:35", t935 + dt.timedelta(hours=12))
    # alineacions també al matí (decisió del David, 2/11: així els companys del tauler d'equip ja la veuen); després les
    # revisions de 20, 8 i 2 min abans de cada partit les van millorant, i la de 12 min abans del primer fa les que faltin
    t940 = local.replace(hour=9, minute=40, second=0, microsecond=0).astimezone(UTC)
    k = f"soraresetgo:mati:{local.date()}"
    if due(k, t940, t940 + dt.timedelta(hours=12)):
        add(k, t940, "soraresetgo", f"mati:{local.date()}", t940 + dt.timedelta(hours=12))
    # Set de FUTBOL (decisió del David, 2/11): cada hora (reclamar/reiniciar com més aviat millor i omplir les 4
    # alineacions amb tots els partits possibles) i revisions 20, 8 i 2 min abans de cada partit de les alineacions
    T = now.replace(minute=5, second=0, microsecond=0)
    if T < now - dt.timedelta(minutes=50):
        T += dt.timedelta(hours=1)
    k = f"sorarefset:{T.isoformat()}"
    if due(k, T, T + dt.timedelta(minutes=55)):
        add(k, T, "sorarefset", T.isoformat(), T + dt.timedelta(minutes=55))
    # Reclamar com més aviat millor (decisió del David, 6/11): el nivell es pot superar abans que juguin els 5 jugadors,
    # així que es mira cada 10 min (a :02, :12…) des de 1 h 45 després del primer partit de cada alineació del tauler
    # personal fins a 3 h 30 després de l'inici de l'últim. Fora d'aquí no (la passada de cada hora també ho fa).
    spans = [(dt.datetime.fromisoformat(f.replace("Z", "+00:00")), dt.datetime.fromisoformat(l.replace("Z", "+00:00")))
             for f, l in load_json("sorare_fset.json", {}).get("spans", [])]
    # (10/12, el David: «estaria bé que arribés a temps») cada 5 min (abans 10) i, abans de cada hora de partits amb
    # candidats del tauler personal, també 12, 6 i 3 min abans: si el nivell es pot reclamar, alineacions noves a temps
    for i in range(20):
        T = now.replace(minute=(now.minute // 5) * 5, second=0, microsecond=0) + dt.timedelta(minutes=5 * i + 2)
        k = f"sorarefclaim:{T.isoformat()}"
        if any(F + dt.timedelta(minutes=105) <= T <= L + dt.timedelta(minutes=210) for F, L in spans) and due(k, T, T + dt.timedelta(minutes=4)):
            add(k, T, "sorarefclaim", T.isoformat(), T + dt.timedelta(minutes=4))
    if spans:
        for g in load_json("sorare_fset.json", {}).get("slots", []):
            G = dt.datetime.fromisoformat(g.replace("Z", "+00:00"))
            if not any(F <= G <= L + dt.timedelta(minutes=210) for F, L in spans):
                continue  # només mentre hi ha alineacions en joc (si no, no hi ha cap nivell a punt de superar-se)
            for mins in (12, 6, 3):
                T = G - dt.timedelta(minutes=mins)
                k = f"sorarefclaim:pre:{g}:{mins}"
                if due(k, T, G - dt.timedelta(minutes=1)):
                    add(k, T, "sorarefclaim", T.isoformat(), G - dt.timedelta(minutes=1))
    # (5/12, el David) tauler del Set perdut després dels partits: no es reinicia fins a les 8:00; mentrestant, una
    # comprovació cada hora (:02) per si les puntuacions es revisen i es pot reclamar, i una a l'hora de reiniciar
    for key, rel in (load_json("set_hold.json", {}) or {}).items():
        try:
            R_ = dt.datetime.fromisoformat(rel)
        except Exception:
            continue
        sp_ = key.split(":")[0]
        for i in range(3):
            T = min(now.replace(minute=2, second=0, microsecond=0) + dt.timedelta(hours=i), R_ + dt.timedelta(minutes=2))
            k = f"sethold:{key}:{T.isoformat()[:16]}"
            if T <= R_ + dt.timedelta(minutes=2) and due(k, T, T + dt.timedelta(minutes=50)):
                add(k, T, "soraresetclaim" if sp_ == "NBA" else "sorarefclaim", T.isoformat()[:16], T + dt.timedelta(minutes=50))
    for gd in load_json("sorare_fset.json", {}).get("games", []):
        G = dt.datetime.fromisoformat(gd.replace("Z", "+00:00"))
        for mins in (20, 8, 2):
            k = f"sorarefset:{gd}:{mins}"
            if due(k, G - dt.timedelta(minutes=mins), G - dt.timedelta(seconds=45)):
                add(k, G - dt.timedelta(minutes=mins), "sorarefset", f"{gd}:{mins}", G - dt.timedelta(seconds=45))
    # i cada hora de la tarda i la nit (partits d'NBA): desa les hores dels partits de les alineacions per a les revisions
    if local.hour >= 17 or local.hour < 5:
        T = now.replace(minute=0, second=0, microsecond=0)
        k = f"soraresetscan:{T.isoformat()}"
        if due(k, T, T + dt.timedelta(minutes=59)):
            add(k, T, "soraresetscan", T.isoformat(), T + dt.timedelta(minutes=59))
    fs = load_json("sorare_set.json", {}).get("first")
    if fs:
        F = dt.datetime.fromisoformat(fs.replace("Z", "+00:00"))
        k = f"soraresetgo:{fs}"
        # l'NBA es juga un cop al dia: s'apura fins a l'últim moment (previsions de RotoWire més fresques; decisió del David, 30/10)
        if due(k, F - dt.timedelta(minutes=12), F - dt.timedelta(minutes=2)):
            add(k, F - dt.timedelta(minutes=12), "soraresetgo", fs, F - dt.timedelta(minutes=2))
    # Set NBA: reclamar o reiniciar el tauler personal com més aviat millor (decisió del David, 8/11): cada 10 min des de
    # 2 h fins a 4 h després de l'inici de cada partit de les alineacions (un partit d'NBA dura ~2 h 15)
    for gd in load_json("sorare_set.json", {}).get("recent", []):
        G = dt.datetime.fromisoformat(gd.replace("Z", "+00:00"))
        for mins in range(120, 241, 10):
            T = G + dt.timedelta(minutes=mins)
            k = f"soraresetclaim:{T.isoformat()[:16]}"
            if due(k, T, T + dt.timedelta(minutes=9)):
                add(k, T, "soraresetclaim", T.isoformat()[:16], T + dt.timedelta(minutes=9))
    # Set NBA: revisió de les alineacions ja fetes abans de cada partit (si un jugador deixa de jugar, es canvia; decisió del David, 31/10)
    for gd in load_json("sorare_set.json", {}).get("games", []):
        G = dt.datetime.fromisoformat(gd.replace("Z", "+00:00"))
        for mins in (20, 8, 2):  # l'última, 2 min abans (fins a l'últim moment)
            k = f"soraresetrev:{gd}:{mins}"
            if due(k, G - dt.timedelta(minutes=mins), G - dt.timedelta(seconds=45)):
                add(k, G - dt.timedelta(minutes=mins), "soraresetrev", f"{gd}:{mins}", G - dt.timedelta(seconds=45))
    for jid, end in ({} if fast_only else load_json("ff_specials.json", {}) or {}).items():  # (26/11) especials de partit
        try:
            E = dt.datetime.strptime(end, "%Y-%m-%d %H:%M:%S").replace(tzinfo=MADRID).astimezone(UTC)
        except Exception:
            continue
        k = f"ffspecial:{jid}:{end}"
        if due(k, E - dt.timedelta(minutes=50), E - dt.timedelta(minutes=5)):
            add(k, E - dt.timedelta(minutes=50), "ffspecial", jid, E - dt.timedelta(minutes=5))
    rt = {} if fast_only else load_json("ff_reto.json", {}) or {}  # (2/1/2027) repte Anhelos Regionales: revisió 60 min abans
    if rt.get("end"):
        try:
            E = dt.datetime.strptime(rt["end"], "%Y-%m-%d %H:%M:%S").replace(tzinfo=MADRID).astimezone(UTC)
            k = f"ffreto:{rt['end']}"
            if due(k, E - dt.timedelta(minutes=60), E - dt.timedelta(minutes=8)):
                add(k, E - dt.timedelta(minutes=60), "ffreto", None, E - dt.timedelta(minutes=8))
        except Exception:
            pass
    k = f"ff-mati:{local.date()}"
    if due(k, morning_t, ff_today or now + dt.timedelta(days=1)):
        add(k, morning_t, "ff", None, ff_today or now + dt.timedelta(days=1))
    try:  # els missatges de Telegram mai han d'aturar el planificador
        # (20/11) també al carril ràpid (cada 3 min), perquè els botons responguin aviat; amb el bloqueig, els dos
        # carrils no llegeixen els mateixos missatges alhora. Les ordres lentes queden a tg_actions.json per al lent.
        from bot.web import STATE_LOCK as _L0
        with _L0:
            new_tg = telegram_commands(now)
        # (20/11) les ordres del David (quiniela, /ven…) es desen fins que es fan: el 20/11 les quinieles van arribar
        # quan l'execució s'acabava, van quedar «per a la següent» i es van perdre (el missatge ja estava llegit)
        from bot.web import STATE_LOCK as _L, save_json as _sj
        with _L:
            keep = [a for a in load_json("tg_actions.json", []) + new_tg
                    if a["key"] not in done and dt.datetime.fromisoformat(a["deadline"]) > now]
            _sj("tg_actions.json", list({a["key"]: a for a in keep}.values()))
        acts += [a for a in keep if a["key"] not in {x["key"] for x in acts}]
    except Exception as e:
        info.append(f"Telegram: error llegint missatges ({type(e).__name__}: {e})")
    if fast_only:
        return [a for a in acts if is_fast(a)], info
    return acts, info


def button_message(cq, token):
    """Converteix un botó premut en un missatge equivalent (bot/notify.ask): «sí» en resposta a la proposta d'Arena,
    «/ven Quique», «/nom A = B»… Treu els botons del missatge i hi afegeix què s'ha triat."""
    from bot.web import STATE_LOCK, save_json as _sj
    raw = cq.get("data") or ""
    msg = cq.get("message") or {}
    if raw.startswith("c:"):  # l'ordre va dins del botó; l'etiqueta és el text del botó premut
        label = next((b_.get("text") for row in ((msg.get("reply_markup") or {}).get("inline_keyboard") or [])
                      for b_ in row if b_.get("callback_data") == raw), raw[2:])
        info = {"cmd": raw[2:], "label": label}
    else:
        with STATE_LOCK:
            bt = load_json("tg_buttons.json", {})
            info = bt.pop(raw[2:], None)
            _sj("tg_buttons.json", bt)
    api = f"https://api.telegram.org/bot{token}"
    try:
        requests.post(f"{api}/answerCallbackQuery", json={"callback_query_id": cq["id"],
                      "text": ("👍 " + info["label"]) if info else "Aquest botó ja no és vàlid"}, timeout=20)
        if info and msg.get("message_id"):
            txt = (msg.get("text") or "") + f"\n\n→ {info['label']}"
            requests.post(f"{api}/editMessageText", json={"chat_id": msg["chat"]["id"], "message_id": msg["message_id"], "text": txt[:4000]}, timeout=20)
    except Exception as e:
        print("telegram botó:", e)
    if not info:
        return {}
    cmd, reply = info["cmd"], None
    mm = re.match(r"^sí@(\d+)$", cmd)
    if mm:  # «sí» a la proposta d'Arena amb aquest id de missatge
        cmd, reply = "sí", int(mm.group(1))
    return {"text": cmd, "chat": msg.get("chat") or {}, "date": int(time.time()), "message_id": msg.get("message_id"),
            "reply_to_message": {"message_id": reply} if reply else None}


def telegram_commands(now):
    """Llegeix els missatges nous del xat de Telegram. «/quiniela [competició] resultats» → acció immediata."""
    token, chat = os.getenv("TELEGRAM_BOT_TOKEN"), os.getenv("TELEGRAM_CHAT_ID")
    if not token or not chat:
        return []
    from bot.quiniela import split_comp
    st = load_json("tg_offset.json", {"offset": 0})
    try:
        r = requests.get(f"https://api.telegram.org/bot{token}/getUpdates", params={"offset": st["offset"], "timeout": 0}, timeout=20).json()
    except Exception as e:
        print("telegram getUpdates:", e)
        return []
    out = []
    for u in r.get("result", []):
        m = u.get("message") or {}
        if u.get("callback_query"):  # botó premut (20/11): es fa l'ordre desada com si el David l'hagués escrit
            m = button_message(u["callback_query"], token)
        # codi de 6 xifres recent (entrada de Sorare): no el consumim, és per a bot/sorare.py
        if re.fullmatch(r"\d{6}", re.sub(r"\s", "", m.get("text") or "")) and time.time() - m.get("date", 0) < 600:
            break
        st["offset"] = u["update_id"] + 1
        if str((m.get("chat") or {}).get("id")) != str(chat):
            continue  # només el xat del David
        t = (m.get("text") or "").strip()
        rt = ((m.get("reply_to_message") or {}).get("text") or "")
        if "NO en venc cap" in rt and not t.startswith("/") and re.search(r"(?i)\bs[ií]\b|\bven|\bok\b|endavant|fes-ho", t):
            # resposta a l'avís de la salvaguarda del Mister («sí», «ven-los»…; 18/11): com «/ven <lliga>»
            lgs = [k for k in ("Quique", "Fentaniños") if re.search(rf"⚠️ {k}:.*NO en venc cap", rt)]
            t = "/ven " + (lgs[0] if len(lgs) == 1 else "")
        if re.fullmatch(r"s[ií]\W*|yes\W*|ok\W*|endavant\W*|fes-la\W*|fes-les\W*", t.lower()):  # «sí» per a una Arena de Sorare
            from bot.web import save_json as _sj
            _sj("sorare_yes.json", (load_json("sorare_yes.json", []) + [m.get("date", 0)])[-20:])
            _sj("sorare_yes2.json", (load_json("sorare_yes2.json", []) + [{"d": m.get("date", 0), "r": (m.get("reply_to_message") or {}).get("message_id"), "m": m.get("message_id")}])[-30:])
            continue
        mn = re.match(r"(?i)/arenano\s+(\d+)$", t)
        if mn:  # botó «No» d'una proposta d'Arena (20/11)
            from bot.web import save_json as _sj
            _sj("sorare_no.json", (load_json("sorare_no.json", []) + [int(mn.group(1))])[-50:])
            continue
        ma = re.match(r"(?i)/apla[çc]a[tr]?\S*\s+(.+)$", t)
        if ma:  # «/aplaçat Castellón»: partit aplaçat que FotMob encara no marca (5/11)
            from bot import fotmob as _fm
            teams_ = [x.strip() for x in re.split(r",|\n| i ", ma.group(1)) if x.strip()]
            for x in teams_:
                _fm.add_manual(x)
            requests.post(f"https://api.telegram.org/bot{token}/sendMessage", json={"chat_id": chat, "text":
                          "⏸️ Entesos: el proper partit de " + ", ".join(teams_) + " compta com a aplaçat (Mister, FutbolFantasy i Predicted11)."}, timeout=20)
            continue
        mv = re.match(r"(?i)/ven(?:dre|\b)\s*(.*)$", t, re.S)
        if mv:  # «/ven Quique» (tots els que la salvaguarda no ha venut) o «/ven Nom, Nom»: vendre sí o sí (18/11)
            from bot.web import save_json as _sj
            arg = mv.group(1).strip()
            bl = load_json("mister_blocked.json", {})
            lg = next((k for k in ("Quique", "Fentaniños") if arg.lower().strip(" .!") in (k.lower(), k.lower().replace("ñ", "n"))), None) if arg else None
            if not arg:
                names = [n for v in bl.values() for n in v] or ["@Quique", "@Fentaniños"]
            elif lg:
                # tots els de la lliga per sota del mínim, encara que l'avís sigui d'abans de «/ven» (18/11)
                names = bl.get(lg) or [f"@{lg}"]
                if f"@{lg}" not in names:
                    names = names + [f"@{lg}"]
            else:
                names = [x.strip() for x in re.split(r",|\n| i ", arg) if x.strip()]
            if names:
                ff_ = load_json("mister_force.json", {})
                ff_[str(u["update_id"])] = names
                _sj("mister_force.json", ff_)
                out.append({"key": f"mister-ven:{u['update_id']}", "at": now.isoformat(), "do": "mister", "comp": None,
                            "deadline": (now + dt.timedelta(hours=6)).isoformat()})
                msg_ = "💸 Entesos: poso en venda " + ", ".join(("tots els de " + n[1:] + " per sota del mínim") if n.startswith("@") else n for n in names) + " ara mateix (si no deixen la plantilla sense onze)."
            else:
                msg_ = "⚠️ No sé quins vendre: escriu «/ven Quique» (els que t'he avisat) o «/ven Nom, Nom»."
            requests.post(f"https://api.telegram.org/bot{token}/sendMessage", json={"chat_id": chat, "text": msg_}, timeout=20)
            continue
        cmd_ = next((c for c in ("/nom", "/p11", "/mister") if t.lower().startswith(c)), None)
        if cmd_:  # equivalències de noms: /nom (FutbolFantasy), /p11 (Predicted11), /mister (Mister); «A = B» o «A = no»
            # un missatge pot portar diverses ordres barrejades, en línies o seguides (5/11): cada tros va al fitxer de
            # la seva ordre; un tros sense ordre és de l'última ordre vista
            from bot.web import save_json as _sj
            files = {"/nom": "ff_alias.json", "/p11": "p11_alias.json", "/mister": "mister_names.json"}
            confs, done_, bad_ = {}, [], []
            cur = cmd_
            for part in re.split(r"(?i)(?=/(?:nom|p11|mister)\b)|\n|;", t):
                part = part.strip()
                if not part:
                    continue
                mc = re.match(r"(?i)/(nom|p11|mister)\S*\s*(.*)$", part, re.S)
                if mc:
                    cur, part = "/" + mc.group(1).lower(), mc.group(2).strip()
                if not part:
                    continue
                mm = re.match(r"(.+?)\s*=\s*(.+?)\s*$", part)
                if not mm:
                    bad_.append(f"{cur} {part}")
                    continue
                conf = confs.setdefault(cur, load_json(files[cur], {}))
                conf[mm.group(1).strip()] = mm.group(2).strip()
                done_.append(f"{cur} {mm.group(1).strip()} = {mm.group(2).strip()}")
            for c, conf in confs.items():
                _sj(files[c], conf)
            msg = ("👍 Desat:\n" + "\n".join(done_)) if done_ else f"⚠️ Format: {cmd_} Nom = Nom (o = no)"
            if bad_:
                msg += "\n⚠️ Sense «=», no ho he desat: " + "; ".join(bad_)
            requests.post(f"https://api.telegram.org/bot{token}/sendMessage", json={"chat_id": chat, "text": msg}, timeout=20)
            continue
        from bot.quiniela import parse_grok
        grok = parse_grok(t)
        if grok:  # taula del Grok enganxada (amb o sense /quiniela): una acció per competició
            for c, picks in grok.items():
                out.append({"key": f"quiniela:{u['update_id']}:{c}", "at": now.isoformat(), "do": "quiniela", "comp": c,
                            "deadline": (now + dt.timedelta(hours=6)).isoformat(),
                            "text": "; ".join(f"{h} {a}-{b} {v}" for h, v, a, b in picks)})
            requests.post(f"https://api.telegram.org/bot{token}/sendMessage",
                          json={"chat_id": chat, "text": "👍 Rebudes: " + ", ".join(f"{c} ({len(p)} partits)" for c, p in grok.items()) + ". Les poso ara."}, timeout=20)
            continue
        if not t.lower().startswith("/quiniela"):
            continue
        comp, rest = split_comp(t[len("/quiniela"):].split("@", 1)[-1] if t[len("/quiniela"):].startswith("@") else t[len("/quiniela"):])
        # (11/12) diverses taules sense capçalera (LaLiga, Premier, Serie A i LaLiga 2 juntes): una acció per taula i la
        # competició de cada una es tria a Predicted11 (on encaixen més partits); abans anaven totes a la de l'últim recordatori
        blocks = [b_ for b_ in re.split(r"\n\s*\n", rest) if parse_grok(b_, default="x").get("x")]
        if not comp and len(blocks) > 1:
            for i, b_ in enumerate(blocks):
                tab_ = parse_grok(b_, default="x")["x"]
                out.append({"key": f"quiniela:{u['update_id']}:{i}", "at": now.isoformat(), "do": "quiniela", "comp": "auto",
                            "deadline": (now + dt.timedelta(hours=6)).isoformat(),
                            "text": "; ".join(f"{h} {a}-{b} {v}" for h, v, a, b in tab_)})
            requests.post(f"https://api.telegram.org/bot{token}/sendMessage",
                          json={"chat_id": chat, "text": f"👍 Rebudes {len(blocks)} taules. Busco la competició de cada una i les poso ara."}, timeout=20)
            continue
        comp = comp or load_json("quinrem_last.json", {}).get("comp")
        if not comp:
            requests.post(f"https://api.telegram.org/bot{token}/sendMessage", json={"chat_id": chat, "text": "⚠️ Digues la competició: /quiniela serie-a ..."}, timeout=20)
            continue
        tab = parse_grok(rest, default=comp).get(comp)  # taula en Markdown sense capçalera de competició
        if tab:
            rest = "; ".join(f"{h} {a}-{b} {v}" for h, v, a, b in tab)
        out.append({"key": f"quiniela:{u['update_id']}", "at": now.isoformat(), "do": "quiniela", "comp": comp,
                    "deadline": (now + dt.timedelta(hours=6)).isoformat(), "text": rest})
        requests.post(f"https://api.telegram.org/bot{token}/sendMessage",
                      json={"chat_id": chat, "text": f"👍 Rebuda la quiniela de {comp}. La poso ara."}, timeout=20)
    from bot.web import save_json
    save_json("tg_offset.json", st)
    return out


if __name__ == "__main__":
    done = load_json("done.json", [])
    acts, info = plan(done=done)
    (STATE / "actions.json").write_text(json.dumps(acts), encoding="utf-8")
    if KICK:
        (STATE / "mister_kickoffs.json").write_text(json.dumps(KICK), encoding="utf-8")
    print("\n".join(info))
    print("Accions:", acts)
    if os.getenv("GITHUB_OUTPUT"):
        with open(os.environ["GITHUB_OUTPUT"], "a") as f:
            f.write(f"has={'true' if acts else 'false'}\n")
    if acts:
        print("::notice title=plan::" + " | ".join(f"{a['do']} {a['comp'] or ''} {a['at'][11:16]}Z" for a in acts))

