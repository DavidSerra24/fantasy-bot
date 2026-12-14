"""Diagnosi (14/12): notes Sofascore dels jugadors de la jornada en curs de LaLiga 2 a futbolfantasy.com
(«Puntuaciones» de cada partit). Ús: python -m bot.ffsofa Nom1,Nom2,…"""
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
with sync_playwright() as p:
    b = p.chromium.launch()
    pg = new_context(b, "futbolfantasy").new_page(); login_futbolfantasy(pg)
    pg.goto("https://www.futbolfantasy.com/partidos/23312-r-sociedad-b-almeria", wait_until="domcontentloaded", timeout=60000); pg.wait_for_timeout(3000)
    links = list(dict.fromkeys(pg.evaluate(JS_LINKS)))
    print("LINKS", links)
    print("SELS", json.dumps(pg.evaluate(JS_SEL), ensure_ascii=False)[:3000])
    for u in links[:12]:
        try:
            pg.goto(u, wait_until="domcontentloaded", timeout=60000); pg.wait_for_timeout(2500)
            sels = pg.evaluate(JS_SEL)
            vals = sorted({o for s_ in sels for o in s_["opts"] if "sofascore" in o.lower()})
            for v in vals:
                print("SET", v, pg.evaluate(JS_SET, v))
                pg.wait_for_timeout(2500)
            t = pg.evaluate("() => document.body.innerText")
            i = t.find("Puntuaciones"); j = t.find(": ¶", i)
            seg = t[i:i + 3500].replace("\n", " ¶ ")
            seg = seg[:seg.find(": ¶ Gol")] if ": ¶ Gol" in seg else seg
            print("MATCH", u.split("/")[-1], "|", seg)
        except Exception as e:
            print("ERR", u, str(e)[:200])
    b.close()
