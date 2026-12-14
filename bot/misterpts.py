"""Diagnosi (14/12): punts de cada jugador de l'alineació de Quique a una jornada (per defecte la 17) i el que surt a
la fitxa del jugador d'aquella jornada (nota Sofascore, si n'hi ha)."""
import re
import sys
import time

from playwright.sync_api import sync_playwright

from bot.mister import U, login, new_context

JS_H = """() => Object.fromEntries([...document.querySelectorAll('a[href*="players/"]')].map(a => [a.getAttribute('href').replace(/^\\//, '').split('/')[1], a.getAttribute('href')]))"""
J = int(sys.argv[1]) if len(sys.argv) > 1 else 17
with sync_playwright() as p:
    b = p.chromium.launch()
    pg = new_context(b).new_page()
    login(pg)
    pg.goto(f"{U}/action/change?id_community=2499621", wait_until="domcontentloaded"); pg.wait_for_timeout(2500)
    pg.goto(U + "/team", wait_until="domcontentloaded"); pg.wait_for_timeout(2500)
    links = pg.evaluate("() => [...document.querySelectorAll('a[href*=\"gameweek\"], [data-gameweek], option')].map(a => (a.getAttribute('href')||'') + ' | ' + (a.dataset.gameweek||'') + ' | ' + a.textContent.trim().slice(0,40)).slice(0, 60)")
    print("LINKS", links)
    html = pg.content()
    print("GW", sorted(set(re.findall(r"gameweek=(\d+)", html)))[:80])
    # la jornada J: buscar un enllaç amb el text «Jornada 17» / «J17»
    gw = None
    for l in links:
        if re.search(rf"(Jornada|J)\s*{J}\b", l):
            m = re.search(r"gameweek=(\d+)", l)
            gw = m and m.group(1)
            break
    print("GWJ", gw)
    gw = gw or str(J)
    if gw:
        pg.goto(f"{U}/team?gameweek={gw}", wait_until="domcontentloaded"); pg.wait_for_timeout(3000)
    txt = pg.evaluate("() => document.body.innerText")
    print("TEAMTXT", txt[:3000].replace("\n", " ¶ "))
    pl = pg.evaluate("() => [...document.querySelectorAll('button.lineup-player')].map(b => ({id: b.dataset.id_player, slot: b.dataset.slot, t: b.innerText.replace(/\\n/g,' | ')}))")
    print("SLOTS", pl)
    hrefs = pg.evaluate(JS_H)
    for x in pl[:11]:
        h = hrefs.get(x.get("id"))
        if not h:
            print("NOHREF", x); continue
        pg.goto(f"{U}/{h}", wait_until="domcontentloaded"); pg.wait_for_timeout(2500)
        t = pg.evaluate("() => document.querySelector('main, .content, #content') ? document.querySelector('main, .content, #content').innerText : document.body.innerText")
        k = t.find("Jornada")
        print("PLAYER", x["id"], x["t"], "|||", t[:2500].replace("\n", " ¶ "))
    b.close()
