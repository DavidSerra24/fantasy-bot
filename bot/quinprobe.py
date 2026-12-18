"""Diagnosi (18/12): selector de jornada de la quiniela de Predicted11."""
import sys
from playwright.sync_api import sync_playwright
from bot.web import login_predicted11, new_context
from bot.quiniela import BASE
comp = sys.argv[1] if len(sys.argv) > 1 else "laliga"
with sync_playwright() as p:
    b = p.chromium.launch(); ctx = new_context(b, "predicted11"); pg = ctx.new_page()
    login_predicted11(pg)
    pg.goto(f"{BASE}{comp}/quiniela", wait_until="domcontentloaded"); pg.wait_for_timeout(3000)
    print("URL", pg.url)
    print("LINKS", pg.evaluate("() => [...new Set([...document.querySelectorAll('a[href]')].map(a => a.getAttribute('href')).filter(h => /quiniela|jornada/i.test(h)))].slice(0,80)"))
    print("SEL", pg.evaluate("() => [...document.querySelectorAll('select, [class*=jornada], [data-jornada], [class*=selector]')].slice(0,15).map(e => e.tagName + ' ' + e.className + ' ' + JSON.stringify(e.dataset) + ' | ' + e.outerHTML.replace(/\\s+/g,' ').slice(0,300))"))
    print("TXT", pg.evaluate("() => document.body.innerText.replace(/\\n+/g,' ¶ ').slice(0,1500)"))
    b.close()
