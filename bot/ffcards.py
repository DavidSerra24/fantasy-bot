"""Diagnosi (2/1/2027): llista dels jocs actius de futbolfantasy.com (nom, tancament, ids) i el text de cada joc."""
from playwright.sync_api import sync_playwright
from bot import ff
from bot.web import login_futbolfantasy, new_context
with sync_playwright() as p:
    b = p.chromium.launch()
    pg = new_context(b, "futbolfantasy").new_page()
    login_futbolfantasy(pg)
    cs = ff.cards(pg)
    for c in cs:
        print("::notice title=joc::" + str({k: c.get(k) for k in ("name", "title", "comp", "end", "ids", "hours")})[:400])
    for c in cs:
        for jid in c["ids"]:
            t = pg.evaluate("(id) => { const j = document.querySelector('#juego-' + id); return j ? j.innerText.replace(/\\s+/g,' ').slice(0, 900) : '' }", jid)
            print(f"::notice title=text {jid}::" + t)
