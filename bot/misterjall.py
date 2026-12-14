"""Diagnosi (14/12): alineació i punts de tots els mànagers de Quique a una jornada passada (Taula → mànager)."""
import json
import sys
from playwright.sync_api import sync_playwright
from bot.mister import U, login, new_context

J = sys.argv[1] if len(sys.argv) > 1 else "17"
JS = """() => { const box = [...document.querySelectorAll('a[href*="players/"]')];
  return box.map(a => { const li = a.closest('li, .player, div'); return {h: a.getAttribute('href'), t: a.innerText.replace(/\\s+/g, ' ').trim(),
    cls: a.className, pcls: a.parentElement ? a.parentElement.className + '#' + [...a.parentElement.parentElement.children].indexOf(a.parentElement) + '/' + a.parentElement.parentElement.children.length : '', ds: JSON.stringify(a.dataset), pds: a.parentElement ? JSON.stringify(a.parentElement.dataset) : '',
    html: a.outerHTML.replace(/\\s+/g, ' ').slice(0, 400)}; }); }"""
with sync_playwright() as p:
    b = p.chromium.launch()
    pg = new_context(b).new_page()
    login(pg)
    pg.goto(f"{U}/action/change?id_community=2499621", wait_until="domcontentloaded"); pg.wait_for_timeout(2500)
    pg.goto(U + "/standings", wait_until="domcontentloaded"); pg.wait_for_timeout(2500)
    h = pg.evaluate("(j) => { const a = [...document.querySelectorAll('.gameweek-selector-inline a')].find(a => a.textContent.trim() === 'J' + j); return a && a.href; }", J)
    pg.goto(h, wait_until="domcontentloaded"); pg.wait_for_timeout(3000)
    users = pg.evaluate("() => [...new Set([...document.querySelectorAll('a[href*=\"users/\"]')].map(a => a.getAttribute('href')))]")
    print("USERS", users)
    first = True
    for u in users:
        try:
            pg.goto(h, wait_until="domcontentloaded"); pg.wait_for_timeout(2000)
            row = pg.locator(f"a[href='{u}']").last
            rt = row.inner_text().replace("\n", " ¶ ")
            row.click(); pg.wait_for_timeout(3500)
            items = pg.evaluate(JS)
            if first:
                print("SAMPLE", json.dumps(items[:3], ensure_ascii=False)); first = False
            print("USER", u, "|", rt, "|", json.dumps([[x["h"].split("/")[1], x["h"].split("/")[2], x["t"], x["pcls"], x["ds"]] for x in items[:30]], ensure_ascii=False))
        except Exception as e:
            print("ERRU", u, str(e)[:150])
    b.close()
