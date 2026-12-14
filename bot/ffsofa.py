"""Diagnosi (14/12): notes Sofascore dels jugadors d'una jornada de LaLiga 2 a futbolfantasy.com."""
import json
import re
import sys

from playwright.sync_api import sync_playwright

from bot.web import login_futbolfantasy, new_context

with sync_playwright() as p:
    b = p.chromium.launch()
    pg = new_context(b, "futbolfantasy").new_page(); login_futbolfantasy(pg)
    for u in ("https://www.futbolfantasy.com/laliga-2/calendario", "https://www.futbolfantasy.com/laliga-2"):
        pg.goto(u, wait_until="domcontentloaded", timeout=60000); pg.wait_for_timeout(3000)
        ls = pg.evaluate("() => [...document.querySelectorAll('a[href*=\"/partidos/\"]')].map(a => a.getAttribute('href') + ' | ' + a.innerText.replace(/\\s+/g,' ').slice(0,60))")
        print("CAL", u, len(ls), json.dumps(ls[:200], ensure_ascii=False)[:6000])
    pg.goto("https://www.futbolfantasy.com/partidos/23312-r-sociedad-b-almeria", wait_until="domcontentloaded", timeout=60000); pg.wait_for_timeout(3000)
    t = pg.evaluate("() => document.body.innerText")
    i = t.find("Puntuaciones")
    print("MATCH", t[i:i + 3000].replace("\n", " ¶ "))
    h = pg.content()
    k = h.find("Sofascore")
    print("HTML", h[k - 1500:k + 2500].replace("\n", " "))
    b.close()
