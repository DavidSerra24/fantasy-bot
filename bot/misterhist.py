"""Diagnosi (14/12): com veure l'alineació d'una jornada passada al Mister (Quique)."""
import sys
from playwright.sync_api import sync_playwright
from bot.mister import U, login, new_context

with sync_playwright() as p:
    b = p.chromium.launch()
    pg = new_context(b).new_page()
    login(pg)
    pg.goto(f"{U}/action/change?id_community=2499621", wait_until="domcontentloaded"); pg.wait_for_timeout(2500)
    pg.goto(U + "/team", wait_until="domcontentloaded"); pg.wait_for_timeout(2500)
    print("HIST", pg.evaluate("""() => [...document.querySelectorAll('a,button,[data-popup],[data-sw]')].filter(e => /hist|jornada|gameweek|prev|ant/i.test((e.textContent||'') + (e.getAttribute('href')||'') + (e.className||'') + (e.dataset.popup||'') + (e.dataset.sw||''))).map(e => e.tagName + ' ' + (e.getAttribute('href')||'') + ' ' + JSON.stringify(e.dataset) + ' ' + (e.className||'') + ' | ' + e.textContent.trim().replace(/\\s+/g,' ').slice(0,60)).slice(0,40)"""))
    print("NAV", pg.evaluate("() => [...document.querySelectorAll('a[href]')].map(a => a.getAttribute('href')).filter(h => h.startsWith('/') ).slice(0,80)"))
    for path in sys.argv[1:]:
        pg.goto(U + path, wait_until="domcontentloaded"); pg.wait_for_timeout(3000)
        print("LNK", path, pg.evaluate("() => [...document.querySelectorAll('a[href*=\"users/\"], a[href*=\"gameweek\"], [data-sw*=\"gameweek\"], [data-gameweek]')].map(a => (a.getAttribute('href')||'') + ' ' + JSON.stringify(a.dataset) + ' | ' + a.textContent.trim().replace(/\\s+/g,' ').slice(0,50)).slice(0,60)"))
        print("PATH", path, pg.url, "|", pg.evaluate("() => document.body.innerText").replace("\n", " ¶ ")[:2500])
    b.close()
