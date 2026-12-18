"""Quiniela de Predicted11.

Ús:  python -m bot.quiniela laliga                       → llista els partits i el que hi ha posat
     python -m bot.quiniela laliga "Barcelona 2-1 Real Madrid; Sevilla 1-0 Osasuna"
Formats acceptats per partit: "Local 2-1 Visitant" o "Local - Visitant 2-1". Separats per ';' o salts de línia.
"""
import re
import sys


from bot.notify import telegram

BASE = "https://www.predicted11.com/es/"


def parse(text):
    picks = []
    for part in re.split(r"[;\n]+", text):
        part = part.strip()
        if not part:
            continue
        m = re.match(r"^(.+?)\s+(\d+)\s*-\s*(\d+)\s+(.+)$", part) or None
        if m:
            picks.append([m.group(1).strip(), m.group(4).strip(), int(m.group(2)), int(m.group(3))])
            continue
        m = re.match(r"^(.+?)\s*[-–]\s*(.+?)\s+(\d+)\s*-\s*(\d+)$", part)
        if m:
            picks.append([m.group(1).strip(), m.group(2).strip(), int(m.group(3)), int(m.group(4))])
    return picks


def state(page):
    return page.evaluate("""() => [...document.querySelectorAll('.partido-quiniela')].map(b => {
        const ins = [...b.querySelectorAll('.stepper-container input')];
        return b.querySelector('.equipo-local .equipo-nombre').textContent.trim() + ' ' + ins.map(i => i.value).join('-') + ' '
             + b.querySelector('.equipo-visitante .equipo-nombre').textContent.trim() + (ins.some(i => i.disabled) ? ' 🔒' : ''); })""")


NAMES = {"laliga": "LaLiga", "laliga2": "LaLiga 2", "premier-league": "Premier", "serie-a": "Serie A", "champions": "Champions"}
ALIASES = {"laliga": "laliga", "liga": "laliga", "laliga2": "laliga2", "laliga 2": "laliga2", "segunda": "laliga2", "hypermotion": "laliga2",
           "premier": "premier-league", "premier-league": "premier-league", "seriea": "serie-a", "serie-a": "serie-a", "serie a": "serie-a",
           "champions": "champions", "ucl": "champions"}


HEADERS = [(r"hypermotion|laliga\s*2|segunda", "laliga2"), (r"laliga|la liga|primera", "laliga"), (r"premier", "premier-league"),
           (r"serie\s*a", "serie-a"), (r"champions", "champions")]
# «Torino – Monza 1 2-0» i també amb guionet normal «Sevilla - Alavés | 1 | 2-0» (5/11)
GROK = re.compile(r"(?:previst|\n|\t|^|(?<=\d-\d))\s*([^\n\t–]+?)\s+[–-]\s+([^\n\t]+?)\s*([12X])\s*(\d{1,2})\s*-\s*(\d{1,2})(?!\d)")


def parse_grok(text, default=None):
    """Taula del Grok enganxada («Torino – Monza12-0…», amb capçaleres «🇮🇹 Serie A – Jornada 8»).
    Retorna {competició: [[local, visitant, gols local, gols visitant], ...]}. El pronòstic 1/X/2 es descarta."""
    out, comp = {}, default
    text = re.sub(r"\*+", "", text).replace("|", " ")  # taula en Markdown: «| **Torino – Monza** | **1** | **2-0** |»
    for line in text.splitlines():
        if re.search(r"\d{1,2}-\d{1,2}\s+d[’']", line) or line.strip().startswith(("Aquí", "Resum")):
            continue  # «(23-26 d’octubre)», resum 1·X·2
        bare = re.sub(r"\([^)]*\)", "", line)  # «(3-4 de novembre 2026)» no és cap resultat
        if "–" in bare and not re.search(r"\d-\d", bare) and len(bare) < 100:  # capçalera de competició
            for rx, c in HEADERS:
                if re.search(rx, line, re.I):
                    comp = c
                    break
            continue
        for m in GROK.finditer(line):
            if comp:
                home = re.sub(r"^.*(Resultado previsto|previsto|previst)\s*", "", m.group(1).strip()).strip()
                out.setdefault(comp, []).append([home, m.group(2).strip(), int(m.group(4)), int(m.group(5))])
    return out


def split_comp(text):
    """«serie a Bologna 2-1 Monza; ...» → ('serie-a', 'Bologna 2-1 Monza; ...'). Sense competició → (None, text)."""
    t = text.strip()
    for k in sorted(ALIASES, key=len, reverse=True):
        if t.lower().startswith(k) and (len(t) == len(k) or not t[len(k)].isalnum()):
            return ALIASES[k], t[len(k):].strip(" :\n")
    return None, t


def _set_jornada(pg, j):
    """(18/12) la quiniela de Predicted11 obre la darrera jornada (p. ex. la 24 de LaLiga); les altres es trien al selector
    `#jornada-select` (TomSelect)."""
    pg.evaluate("""(j) => { const s = document.getElementById('jornada-select'); if (!s) return;
        if (s.tomselect) s.tomselect.setValue(String(j)); else { s.value = String(j); s.dispatchEvent(new Event('change', {bubbles: true})); } }""", j)
    pg.wait_for_timeout(3500)


def pick_jornada(pg, picks):
    """Jornada del selector on encaixen més partits (només si a la que s'obre no hi encaixen tots). Torna el número o None."""
    from bot.web import inject
    inject(pg, "p11")
    n0 = len(pg.evaluate("(p) => __p11.quiniela(p, true, true)", picks))
    if n0 >= len(picks):
        return None
    opts = pg.evaluate("() => [...document.querySelectorAll('#jornada-select option')].map(o => o.value)")
    best, last = (n0, None), None
    for j in opts:
        try:
            _set_jornada(pg, j)
            inject(pg, "p11")
            n = len(pg.evaluate("(p) => __p11.quiniela(p, true, true)", picks))
        except Exception:
            n = 0
        if n > best[0]:
            best = (n, j)
        last = j
        if n >= len(picks):
            break
    if best[1] and best[1] != last:
        _set_jornada(pg, best[1])
    if best[1]:
        print(f"::notice title=quiniela::jornada {best[1]} ({best[0]}/{len(picks)} partits)")
    return best[1]


def run(comp, text="", remind=None, clear=None):
    """Omple (o només llegeix) la quiniela. remind = text del tancament: només avisa per Telegram si està buida."""
    from playwright.sync_api import sync_playwright  # aquí dins: el planificador importa aquest mòdul sense navegador
    from bot.web import inject, login_predicted11, new_context, save_session
    picks = clear or parse(text)
    with sync_playwright() as p:
        b = p.chromium.launch()
        ctx = new_context(b, "predicted11")
        pg = ctx.new_page()
        login_predicted11(pg)
        save_session(ctx, "predicted11")
        if comp == "auto":  # (11/12) taula sense capçalera: la competició on encaixen més partits
            best = (0, None)
            for oc in ("laliga", "laliga2", "premier-league", "serie-a", "champions"):
                try:
                    pg.goto(f"{BASE}{oc}/quiniela", wait_until="domcontentloaded"); pg.wait_for_timeout(2500)
                    inject(pg, "p11")
                    n = len(pg.evaluate("(p) => __p11.quiniela(p, true)", picks))
                except Exception:
                    n = 0
                if n > best[0]:
                    best = (n, oc)
            print(f"::notice title=quiniela::taula sense capçalera → {best[1]} ({best[0]}/{len(picks)} partits)")
            comp = best[1] or "laliga"
        url = f"{BASE}{comp}/quiniela"
        pg.goto(url, wait_until="domcontentloaded")
        pg.wait_for_timeout(2500)
        jor = pick_jornada(pg, picks) if picks and remind is None else None
        inject(pg, "p11")
        log = []
        if picks:
            log = pg.evaluate("(p) => __p11.quiniela(p)", picks)
            pg.wait_for_timeout(5000)
            pg.goto(url, wait_until="domcontentloaded")
            pg.wait_for_timeout(2500)
            if jor:
                _set_jornada(pg, jor)
        st = state(pg)
        # (7/12) partits d'una altra competició enviats junts (els aplaçats de LaLiga i LaLiga 2 amb la Champions): els que
        # no hi són es proven a les quinieles de les altres competicions
        extra = []
        left = [pk for pk in picks if f"NOMATCH {pk[0]}-{pk[1]}" in log]
        for oc in [c for c in ("laliga2", "laliga", "champions", "premier-league", "serie-a") if c != comp]:
            if not left or remind is not None:
                break
            try:
                ou = f"{BASE}{oc}/quiniela"
                pg.goto(ou, wait_until="domcontentloaded")
                pg.wait_for_timeout(2500)
                inject(pg, "p11")
                lg = pg.evaluate("(p) => __p11.quiniela(p, false, true)", left)  # (11/12) estricte: els dos equips
                ok_ = [x for x in lg if not x.startswith("NOMATCH")]
                if ok_:
                    pg.wait_for_timeout(5000)
                    pg.goto(ou, wait_until="domcontentloaded")
                    pg.wait_for_timeout(2500)
                    extra.append((oc, ok_))
                    left = [pk for pk in left if f"NOMATCH {pk[0]}-{pk[1]}" in lg]
            except Exception as ex:
                print(f"::warning title=quiniela {oc}::{type(ex).__name__} {str(ex)[:120]}")
        log = [x for x in log if not x.startswith("NOMATCH")] + [f"NOMATCH {pk[0]}-{pk[1]}" for pk in left]
        b.close()
    if remind is not None:
        empty = [l for l in st if "---" in l and "🔒" not in l]
        if empty:
            telegram(f"📝 Falta la Quiniela de {NAMES.get(comp, comp)} (tanca {remind}).\n\n"
                     + "\n".join(l.replace(" --- ", " - ") for l in empty)
                     + f"\n\nEnvia-me-la responent aquí, un partit per línia:\n/quiniela {comp}\n"
                     + "\n".join(l.replace(" --- ", " 1-0 ").replace(" 1-0 ", " 1-0 ", 1) for l in empty[:2]) + "\n...")
        print("::notice title=q::" + (" | ".join(empty) if empty else "quiniela ja feta"))
        return
    lines = [f"🎯 Quiniela {NAMES.get(comp, comp)}" + (" (desada, comprovat recarregant)" if picks else "") + ":"] + st
    for oc, ok_ in extra:
        lines.append(f"➕ A la Quiniela {NAMES.get(oc, oc)}: " + "; ".join(ok_))
    bad = [l for l in log if l.startswith("NOMATCH")]
    if bad:
        lines.append("⚠️ No he trobat: " + ", ".join(x.replace("NOMATCH ", "") for x in bad))
    if text and not picks:
        lines.append("⚠️ No he entès cap resultat. Format: «Local 2-1 Visitant; ...»")
    msg = "\n".join(lines)
    print(msg)
    print("::notice title=q::" + " | ".join(lines))
    telegram(msg)
    return comp


def main():
    if len(sys.argv) > 3 and sys.argv[2] == "--esborra":  # (11/12) buidar partits posats per error: «Local-Visitant; ...»
        return run(sys.argv[1], clear=[[x.split("-")[0].strip(), x.split("-")[1].strip(), -1, -1] for x in sys.argv[3].split(";") if "-" in x])
    if len(sys.argv) > 2 and sys.argv[2].startswith("--recorda"):
        return run(sys.argv[1], remind=(" ".join(sys.argv[2:])[len("--recorda"):].strip() or "aviat"))
    run(sys.argv[1], sys.argv[2] if len(sys.argv) > 2 else "")


if __name__ == "__main__":
    main()
