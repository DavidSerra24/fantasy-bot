from playwright.sync_api import sync_playwright
from bot import ff
from bot.web import login_futbolfantasy, new_context, inject
with sync_playwright() as p:
    b = p.chromium.launch()
    ctx = new_context(b, "futbolfantasy")
    pg = ctx.new_page()
    login_futbolfantasy(pg)
    ff.cards(pg)
    inject(pg, "ff")
    print("SLOTS", [x.get("name") for x in pg.evaluate("(id) => __ff.slots(id)", "1089") or []])
