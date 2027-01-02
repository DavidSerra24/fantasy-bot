"""Fonts extra de titularitat per al Mister.

- FutbolFantasy (LaLiga): probabilitat de titularitat de cada jugador a les alineacions probables de la jornada
  (la mateixa dada que "Mis equipos" amb el filtre de forma i probabilitat).
- Jornada Perfecta (LaLiga Hypermotion): onzes probables, per als equips que SorareInside encara no té.
"""
import re

from bot.ff import name_score, norm
from bot.web import load_json

JP = "https://www.jornadaperfecta.com/segunda/onces-posibles/"


def best_name(full, names):
    """Nom de la llista que correspon a `full` (nom complet del Mister). Exigeix nom complet, o cognom igual
    amb la mateixa inicial, o un sol mot (p. ex. "Villar") que coincideixi amb el cognom."""
    nf = norm(full)
    best, bs = None, 0
    for n in names:
        sc = name_score(full, n)
        nn = norm(n)
        if sc == 60 and not (nn and nf and nn[-1] == nf[-1] and nn[0][0] == nf[0][0]):
            sc = 0
        # sobrenom d'un sol mot que és l'inici del nom de pila («Rober» = Roberto González): el filtre d'equip evita confusions
        if not sc and len(nn) == 1 and len(nn[0]) >= 4 and nf and nf[0].startswith(nn[0]):
            sc = 60
        if sc > bs:
            best, bs = n, sc
    return best if bs >= 60 else None


def first_ok(a, b):
    """(19/12, Tommy Fernández ≠ Víctor Fernández) noms de pila compatibles: mateixa inicial (Kike = Quique compta)."""
    def fn(x):
        t = norm(x)
        return (t[0] if len(t) >= 2 else "").replace("qu", "k").replace("c", "k")
    fa, fb = fn(a), fn(b)
    return not fa or not fb or fa[0] == fb[0]


def same_name(a, b):
    """Mateix nom sense dubte: idèntic sense accents, o inicial + cognom igual («R. Jureskin» = Roko Jureskin)."""
    ta, tb = norm(a), norm(b)
    if ta == tb:
        return True
    for x, y in ((ta, tb), (tb, ta)):
        if len(x) >= 2 and len(y) >= 2 and x[-1] == y[-1] and all(len(t) == 1 for t in x[:-1]) and x[0] == y[0][0]:
            return True
    return False


def ff_probs(page):
    """Entrades {name, key (URL del partit), pct} de les alineacions probables de FutbolFantasy (LaLiga)."""
    from bot.extras import match_pages
    ps = [p for p in match_pages(page, None) if p.get("name")]
    # Un partit ja jugat (o encara sense alineació probable) surt amb tots els jugadors a 0%: no és una dada, i
    # aquells equips es queden SENSE % (no a 0%). Error del 2/11: el dilluns de la jornada 11 la pàgina encara la
    # mostrava amb tots els partits jugats a 0% i el bot va vendre Soria, Dimitrievski, Suazo i Davinchi.
    live = {p["url"] for p in ps if (p.get("pct") or 0) > 0}
    ps = [p for p in ps if p["url"] in live]
    # Un jugador pot sortir a dues jornades (p. ex. dilluns: el partit d'avui de la J11 i el de la J12): es queda el de
    # la jornada més alta, que és la que compta per a la propera alineació.
    # La jornada es llegeix del text de la pàgina i de vegades no hi surt (j = None): llavors la J12 ja jugada guanyava
    # la J13 (11/11: Sergio Gómez a 0%, de suplent a la J12, quan a la J13 tenia un 70% i es va vendre). Ara s'ordena
    # pel número del partit de l'URL (els de la jornada següent sempre són més alts) i, si es pot, per la jornada.
    import re as _re
    mid = lambda p: int((_re.search(r"/partidos/(\d+)", p.get("url") or "") or [0, 0])[1])
    rank = lambda p: (mid(p), p.get("j") or 0)
    best = {}
    for p in ps:
        k = p["name"]
        if k not in best or rank(p) > rank(best[k]):
            best[k] = p
    return [{"name": p["name"], "key": p["url"], "pct": p.get("pct") or 0, "ps": None} for p in best.values()]


def si_entries(sidata):
    """Entrades {name, key (equip), pct, ps} de SorareInside (titulars i suplents)."""
    out = []
    for t in sidata.get("_order", []):
        rows = sidata.get(t)
        if not isinstance(rows, list):
            continue
        for i, r in enumerate(rows):
            line = "G" if i == 0 else "X"  # la primera fila de SorareInside és la del porter
            for q in r:
                out.append({"name": q.get("name") or "", "key": t, "pct": q.get("pct"), "ps": q.get("ps"), "ps_x": q.get("ps_x"), "line": line, "starter": True, "est": bool(q.get("ps_est"))})
                for sub in q.get("subs") or []:
                    out.append({"name": sub.get("name") or "", "key": t, "pct": sub.get("pct"), "ps": None, "line": line, "starter": False})
        # «Bench Players» i «DNP Players» de l'expert (6/11): el jugador hi és, amb un 0% de ser titular
        seen = {e["name"] for e in out if e["key"] == t}
        for kind in ("_bench", "_dnp"):
            for n in (sidata.get(kind) or {}).get(t) or []:
                if n and n not in seen:
                    out.append({"name": n, "key": t, "pct": 0, "ps": None, "line": "X", "starter": False, kind[1:]: True})
                    seen.add(n)
    return out


STOP = {"real", "club", "deportivo", "sporting", "union", "athletic", "atletico", "cd", "cf", "ud", "sd", "fc", "rcd", "ca"}


# Slug de l'equip al Mister → nom curt a les URL de partit de FutbolFantasy (quan el nom és una paraula «genèrica»)
URL_TEAM = {"deportivo-da-coruna": "deportivo", "deportivo": "deportivo", "athletic-club": "athletic", "athletic": "athletic",
            "atletico-madrid": "atletico", "atletico": "atletico", "real-madrid": "madrid", "real-sociedad": "sociedad",
            "real-betis": "betis", "real-oviedo": "oviedo", "real-zaragoza": "zaragoza", "real-valladolid": "valladolid",
            "real-racing-club": "racing", "racing-santander": "racing"}


def team_ok(slug, key):
    """L'equip del Mister (slug, p. ex. 'real-valladolid') correspon a la clau de la font?
    La clau és el nom de l'equip (SorareInside) o l'URL del partit (Jornada Perfecta / FutbolFantasy)."""
    from bot.ff import team_score
    if not slug or not key:
        return False
    if "/" in key:  # URL del partit: el slug ha d'aparèixer a l'últim tros
        last = key.rstrip("/").split("/")[-1]
        short = URL_TEAM.get(slug)
        if short:
            return short in last.split("-")
        toks = [t for t in slug.split("-") if len(t) >= 4 and t not in STOP] or [t for t in slug.split("-") if len(t) >= 3]
        return any(t in last.split("-") for t in toks)
    return team_score(key, slug.replace("-", " ")) > 0


def assign(players, entries, field="src"):
    """Relaciona cada jugador del Mister (name, team = slug de l'equip al Mister) amb una entrada de la font,
    només dins del seu equip. Així no es confon David López (Girona) amb el del Mallorca.
    Si no se sap l'equip, només s'accepta un nom exacte i únic."""
    for p in players:
        slug = p.get("team")
        pool = [e for e in entries if team_ok(slug, e["key"])] if slug else entries
        # porter només amb porter (no confondre Higinio Marín, davanter, amb el porter suplent «Marín»)
        if p.get("P") in ("G", "D", "M", "F"):
            pool = [e for e in pool if "line" not in e or (e["line"] == "G") == (p["P"] == "G")]
        pool = sorted(pool, key=lambda e: not e.get("starter", True))  # a igualtat de nom, primer el titular
        n = best_name(p["name"], [e["name"] for e in pool])
        # confirmats: pel buscador del Mister (state/mister_alias.json, id → nom) o pel David (/mister A = B)
        conf = load_json("mister_names.json", {}).get(p["name"])
        byid = load_json("mister_alias.json", {}).get(str(p.get("pid")))
        if byid and not first_ok(p["name"], byid):  # àlies del buscador amb un altre jugador (es treu a resolve_by_search)
            byid = None
        if conf and conf.lower() == "no":
            n = None
        elif conf or byid:
            n = next((e["name"] for e in pool if norm(e["name"]) == norm(conf or byid)), n)
        cand = [e for e in pool if e["name"] == n] if n else []
        if not slug and not (len(cand) == 1 and name_score(p["name"], n) == 100):
            cand = []
        # nom semblant però no idèntic (decisió del David, 4/11): no es fa servir fins que el buscador del Mister o el
        # David el confirmen; mentrestant el jugador queda sense % (no es ven ni es compra per aquest motiu)
        # la font posa només el cognom («Bellerín», «Catena») i a l'equip no n'hi ha cap altre amb aquell cognom: és ell
        # (8/11: Bellerín sense PS a Fentaniños i el bot preguntava per «Catena»)
        if cand and len(norm(n)) == 1 and norm(n)[0] == (norm(p["name"]) or [""])[-1] \
                and sum(1 for e in pool if norm(e["name"])[-1:] == norm(n)) == 1:
            conf = conf or n
        # (11/12, Mateu Morey = «Mateu Morey Bauza» a SorareInside) el nom del Mister (2 mots o més) és el començament del de
        # la font, i a l'equip no n'hi ha cap altre que comenci igual: és ell (el segon cognom no hi és)
        mt = norm(p["name"])
        if cand and len(mt) >= 2 and norm(n)[:len(mt)] == mt \
                and sum(1 for e in pool if norm(e["name"])[:len(mt)] == mt and e["name"] != n) == 0:
            conf = conf or n
        if cand and not same_name(p["name"], n) and not (conf or byid):
            p["doubt"] = n
            cand = []
        p[field] = cand[0] if cand else None
    return players


def jp_starters(page, log=print):
    """Noms dels onzes probables de LaLiga Hypermotion a Jornada Perfecta (propera jornada sense jugar)."""
    page.goto(JP, wait_until="domcontentloaded", timeout=45000)
    page.wait_for_timeout(3000)
    txt = page.inner_text("body")
    if txt.count("Finalizado") >= 8:  # la pàgina encara mostra la jornada jugada: passar a la següent
        m = re.search(r"Jornada (\d+)", txt)
        if m:
            nxt = str(int(m.group(1)) + 1)
            try:
                page.select_option("select", nxt)
                page.wait_for_timeout(3500)
            except Exception:
                page.goto(f"{JP}?jornada={nxt}", wait_until="domcontentloaded"); page.wait_for_timeout(3000)
    links = page.evaluate("() => [...new Set([...document.querySelectorAll('a.jp-ui-fixture-card__link')].map(a => a.href))]")
    names = []
    for url in links[:11]:
        page.goto(url, wait_until="domcontentloaded", timeout=45000)
        page.wait_for_timeout(2000)
        cols = page.evaluate("""() => { const cs = [...document.querySelectorAll('.column-mobile.x2 > div')];
            const groups = cs.length >= 2 ? cs : [document.body];
            return groups.map(g => [...g.querySelectorAll('a[href*="/segunda/jugador/"]')].map(a => a.innerText.trim()).filter(Boolean)); }""")
        for c in cols[:2]:
            names += [{"name": n, "key": url, "pct": 70, "ps": None} for n in c[:11]]
    log(f"Jornada Perfecta: {len(links)} partits, {len(names)} titulars")
    return names
