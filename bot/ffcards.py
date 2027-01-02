"""Diagnosi (2/1/2027): jocs actius de futbolfantasy.com sense títol conegut: text, caselles i regles."""
from playwright.sync_api import sync_playwright
from bot import ff
from bot.web import login_futbolfantasy, new_context, inject
with sync_playwright() as p:
    b = p.chromium.launch()
    pg = new_context(b, "futbolfantasy").new_page()
    login_futbolfantasy(pg)
    cs = ff.cards(pg)
    for c in cs:
        if c.get("title"):
            continue
        print("::notice title=joc " + str(c.get("id")) + "::" + str(c)[:600])
        t = pg.evaluate("(id) => document.getElementById('juego-' + id).innerText.replace(/\\s+/g,' ')", c["id"])
        print("::notice title=text::" + t[:1500])
        h = pg.evaluate("(id) => document.getElementById('juego-' + id).outerHTML", c["id"])
        import re
        print("::notice title=links::" + " ".join(sorted(set(re.findall(r'(?:href|data-[a-z-]+)="([^"]{1,120})"', h))))[:2000])
        # regles
        try:
            pg.locator(f"#juego-{c['id']} :text-matches('Reglas|REGLAS|Normas', 'i')").first.click(timeout=5000)
            pg.wait_for_timeout(1500)
            r = pg.evaluate("() => { const m = document.querySelector('.modal.show'); return m ? m.innerText.replace(/\\s+/g,' ') : '' }") or ""
            for k in range(2300, len(r), 1800):
                print("::notice title=regles " + str(k) + "::" + r[k:k + 1800])
            pg.keyboard.press("Escape"); pg.wait_for_timeout(800)
            pg.locator(f"#juego-{c['id']} a.fantasy-add").first.click(timeout=8000)
            pg.wait_for_timeout(2500)
            m = pg.evaluate("() => { const m = document.querySelector('.modal.show'); return m ? m.innerText.replace(/\\s+/g,' ') : '' }") or ""
            print("::notice title=selector::" + m[:1800])
            print("::notice title=selhtml::" + (pg.evaluate("() => { const e = document.querySelector('.modal.show .sel-item'); return e ? e.outerHTML : '' }") or "")[:1800])
        except Exception as e:
            print("::notice title=regles::no " + str(e)[:150])
