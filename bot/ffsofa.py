"""Diagnosi (14/12): notes Sofascore dels jugadors de la jornada en curs de LaLiga 2 a futbolfantasy.com
(«Puntuaciones» de cada partit). Ús: python -m bot.ffsofa Nom1,Nom2,…"""
import re
import json
import sys

from playwright.sync_api import sync_playwright

from bot.web import login_futbolfantasy, new_context

NAMES = [n.strip() for n in (sys.argv[1] if len(sys.argv) > 1 else "").split(",") if n.strip()]
JS_LINKS = """() => { const h = [...document.querySelectorAll('*')].find(e => e.children.length === 0 && /Posibles onces jornada/.test(e.textContent));
  const box = h ? h.closest('div, section, aside') : document; let b = box; for (let i = 0; i < 4 && b && b.querySelectorAll('a[href*="/partidos/"]').length < 5; i++) b = b.parentElement;
  return [...(b || document).querySelectorAll('a[href*="/partidos/"]')].map(a => a.href); }"""
JS_SEL = """() => { const out = []; document.querySelectorAll('select').forEach((s, i) => { const o = [...s.options].map(o => o.value);
  if (o.some(v => /sofascore/i.test(v))) out.push({i, cls: s.className, opts: o, cur: s.value, html: s.outerHTML.slice(0, 300)}); }); return out; }"""
JS_SET = """(v) => { let n = 0; document.querySelectorAll('select').forEach(s => { if ([...s.options].some(o => o.value === v) && s.closest('[class*="puntuac"], .puntuaciones, #puntuaciones, section, div')) {
  s.value = v; s.dispatchEvent(new Event('change', {bubbles: true})); n++; } }); return n; }"""
JS_ROWS = r"""() => { const h = [...document.querySelectorAll('h1,h2,h3,h4,div,span')].find(e => e.children.length === 0 && /^Puntuaciones /.test(e.textContent.trim()));
  let b = h; for (let i = 0; i < 6 && b && !/Suplentes/.test(b.textContent); i++) b = b.parentElement; if (!b) return [];
  for (let i = 0; i < 3 && b.parentElement && (b.textContent.match(/Suplentes/g) || []).length < 2; i++) b = b.parentElement;
  return b.textContent.replace(/[\t ]+/g, ' ').split(/\n+/).map(x => x.trim()).filter(Boolean); }"""
with sync_playwright() as p:
    b = p.chromium.launch()
    pg = new_context(b, "futbolfantasy").new_page(); login_futbolfantasy(pg)
    pg.goto("https://www.futbolfantasy.com/partidos/23312-r-sociedad-b-almeria", wait_until="domcontentloaded", timeout=60000); pg.wait_for_timeout(3000)
    links = list(dict.fromkeys(pg.evaluate(JS_LINKS)))
    print("LINKS", links)
    print("SELS", json.dumps(pg.evaluate(JS_SEL), ensure_ascii=False)[:3000])
    want = [w.strip().lower() for w in " ".join(a for a in sys.argv[1:] if not a.startswith(("ids=", "prev="))).split(",") if w.strip()]
    rng = next((a for a in sys.argv[1:] if a.startswith("ids=")), None)
    if rng:
        a_, b_ = map(int, rng[4:].split("-"))
        links = []
        for i in range(a_, b_ + 1):
            try:
                pg.goto(f"https://www.futbolfantasy.com/partidos/{i}", wait_until="domcontentloaded", timeout=60000)
                print("URL", i, pg.url, pg.title()[:80]); links.append(pg.url)
            except Exception as e:
                print("ERRURL", i, str(e)[:120])
    prev = next((a for a in sys.argv[1:] if a.startswith("prev=")), None)
    if prev:
        lo, hi = map(int, prev[5:].split("-"))
        found = set()
        for u in list(links):
            try:
                pg.goto(u, wait_until="domcontentloaded", timeout=60000); pg.wait_for_timeout(1500)
                for h in pg.evaluate("() => [...document.querySelectorAll('a[href*=\"/partidos/\"]')].map(a => a.href)"):
                    m = re.search(r"/partidos/(\d+)-", h)
                    if m and lo <= int(m.group(1)) <= hi:
                        found.add(h.split("#")[0].split("?")[0])
            except Exception as e:
                print("ERRPREV", u, str(e)[:100])
        links = sorted(found)
        print("PREV", links)
    for u in links:
        try:
            pg.goto(u, wait_until="domcontentloaded", timeout=60000); pg.wait_for_timeout(2500)
            sels = pg.evaluate(JS_SEL)
            vals = sorted({o for s_ in sels for o in s_["opts"] if "sofascore" in o.lower()})
            for v in vals:
                print("SET", v, pg.evaluate(JS_SET, v))
                pg.wait_for_timeout(2500)
            rows = pg.evaluate(JS_ROWS)
            team = None
            for k, x in enumerate(rows):
                if x.startswith("Puntos Sofascore del "):
                    team = x[len("Puntos Sofascore del "):]
                if k + 4 < len(rows) and rows[k + 1:k + 4] == ["SC", "SC", "-"] or (k + 5 < len(rows) and re.fullmatch(r"\d+'", rows[k + 1] or "") and rows[k + 2:k + 5] == ["SC", "SC", "-"]):
                    off = 4 if rows[k + 1] == "SC" else 5
                    print("ROW", u.split("/")[-1], "|", team, "|", x, "|", rows[k + 1] if off == 5 else "", "|", rows[k + off])
                    if any(w == 'all' or w in x.lower() for w in want):
                        det = []
                        for y in rows[k + off + 1:k + off + 40]:
                            if y == "Ver la ficha del jugador" and det and det[-1] == y:
                                break
                            det.append(y)
                        print("DET", x, "|", " ; ".join(d for d in det if d != "Ver la ficha del jugador"))
        except Exception as e:
            print("ERR", u, str(e)[:200])
    b.close()
