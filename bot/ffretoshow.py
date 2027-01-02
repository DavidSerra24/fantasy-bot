from playwright.sync_api import sync_playwright
from bot import ff
from bot.web import login_futbolfantasy, new_context, inject
with sync_playwright() as p:
    b = p.chromium.launch()
    pg = new_context(b, "futbolfantasy").new_page()
    login_futbolfantasy(pg)
    cs = ff.cards(pg); inject(pg, "ff")
    print("::notice title=card::" + str(next((c for c in cs if c["id"] == "1115"), None)))
    print("::notice title=slots::" + str(pg.evaluate("(id) => __ff.slots(id)", "1115")))
    print("::notice title=text::" + pg.evaluate("() => document.getElementById('juego-1115').innerText.replace(/\\s+/g,' ')")[:1500])
