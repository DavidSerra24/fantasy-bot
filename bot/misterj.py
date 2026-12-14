"""Diagnosi (14/12): alineació i punts d'una jornada passada al Mister (Quique), des de la Taula."""
import sys
from playwright.sync_api import sync_playwright
from bot.mister import U, login, new_context

J = sys.argv[1] if len(sys.argv) > 1 else "17"
with sync_playwright() as p:
    b = p.chromium.launch()
    pg = new_context(b).new_page()
    login(pg)
    pg.goto(f"{U}/action/change?id_community=2499621", wait_until="domcontentloaded"); pg.wait_for_timeout(2500)
    pg.goto(U + "/standings", wait_until="domcontentloaded"); pg.wait_for_timeout(2500)
    print("TABS", pg.evaluate("() => [...document.querySelectorAll('*')].filter(e => e.children.length === 0 && /^J\\d+$/.test(e.textContent.trim())).slice(0,3).map(e => e.outerHTML.slice(0,200) + ' || ' + (e.parentElement ? e.parentElement.outerHTML.slice(0,200) : ''))"))
    h = pg.evaluate("(j) => { const a = [...document.querySelectorAll('.gameweek-selector-inline a')].find(a => a.textContent.trim() === 'J' + j); return a && a.href; }", J)
    print("HREF", h)
    pg.goto(h, wait_until="domcontentloaded"); pg.wait_for_timeout(3000)
    me = pg.locator("a[href*='users/15429862']").last
    print("ROWJ", me.inner_text().replace("\n", " ¶ "))
    me.click(); pg.wait_for_timeout(4000)
    print("URL", pg.url)
    print("TXT", pg.evaluate("() => document.body.innerText").replace("\n", " ¶ ")[:4000])
    print("PL", pg.evaluate("() => [...document.querySelectorAll('a[href*=\"players/\"]')].map(a => a.getAttribute('href') + ' | ' + a.innerText.replace(/\\n/g,' ')).slice(0,40)"))
    b.close()
