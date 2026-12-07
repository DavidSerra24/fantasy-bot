"""Diagnosi (7/12): llista els jugadors d'equips de Predicted11 (per trobar com es diu allà un jugador de SorareInside).
Ús: python -m bot.p11who laliga2 sporting real-oviedo real-sociedad-b"""
import sys
from playwright.sync_api import sync_playwright
from bot.p11 import BASE
from bot.web import login_predicted11, new_context, save_session

comp, slugs = sys.argv[1], sys.argv[2:]
with sync_playwright() as p:
    b = p.chromium.launch()
    ctx = new_context(b, "predicted11")
    pg = ctx.new_page()
    login_predicted11(pg)
    save_session(ctx, "predicted11")
    for s in slugs:
        pg.goto(f"{BASE}{comp}/equipo/{s}", wait_until="domcontentloaded")
        pg.wait_for_timeout(2500)
        its = pg.evaluate("() => [...document.querySelectorAll('#playerList .player-item')].map(e => [e.dataset.posicion, e.dataset.nombre, e.dataset.nombrecorto])")
        on = pg.evaluate("() => [...document.querySelectorAll('#campoAlineacion .player-on-field')].filter(e=>e.offsetParent!==null).map(e => e.dataset.id+' '+e.style.left+','+e.style.top+' '+e.style.transform)")
        print(f"::notice title={s} camp::tàctica {pg.evaluate('() => document.getElementById(\'tacticaSelector\')?.value')} · " + " | ".join(on))
        for pos in ("Portero", "Defensa", "Mediocampista", "Delantero"):
            l = [f"{n}" + (f" ({c})" if c and c != n else "") for q, n, c in its if q == pos]
            print(f"::notice title={s} {pos}::" + ", ".join(l))
    b.close()
