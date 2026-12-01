"""Diagnosi: jocs de FutbolFantasy sense competició reconeguda (jocs especials)."""
from playwright.sync_api import sync_playwright
from bot import ff
from bot.web import login_futbolfantasy, new_context
with sync_playwright() as p:
    b = p.chromium.launch()
    ctx = new_context(b, "futbolfantasy")
    pg = ctx.new_page()
    login_futbolfantasy(pg)
    allc = ff.cards(pg)
    for c in allc:
        known = any(c["label"].startswith(x[0] + " ·") for x in ff.COMPS)
        print("CARD", c["id"], repr(c["label"]), repr(c["title"]), c.get("end"), "empty" if c.get("empty") else "", "" if known else "<-- ESPECIAL")
        if not known and c.get("hours") and c["hours"] > 0:
            html = pg.evaluate("(id) => { const e = document.querySelector('#juego-' + id); return e ? e.outerHTML : ''; }", c["id"])
            print("HTML", c["id"], html[:4000].replace("\n", " "))
