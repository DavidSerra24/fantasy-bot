"""(2/1/2027, el David: «el joc especial de LaLiga, tanca avui») Repte «Anhelos Regionales 2» de futbolfantasy.com:
11 jugadors espanyols (Primera i Segona), sense tàctica. Es trien els 11 de més PS de SorareInside (≥80%; LaLiga amb
el % de futbolfantasy.com ≥70%) que surten al selector del repte (només hi surten els espanyols), sense rivals.
Ús: python -m bot.ffreto [--go] [--joc 1115]"""
import sys
import datetime as dt
from playwright.sync_api import sync_playwright
from bot import ff, si
from bot.web import login_futbolfantasy, login_sorareinside, new_context, inject

go = "--go" in sys.argv
jid = sys.argv[sys.argv.index("--joc") + 1] if "--joc" in sys.argv else "1115"
with sync_playwright() as p:
    b = p.chromium.launch()
    spg = new_context(b, "sorareinside").new_page()
    login_sorareinside(spg)
    today = dt.datetime.now(ff.MADRID).date()
    cands = []
    pg = new_context(b, "futbolfantasy").new_page()
    login_futbolfantasy(pg)
    for slug in ("laliga", "laliga2"):
        label, _, (country, league) = next(c for c in ff.COMPS if c[1] == slug)
        sidata = si.extract_league(spg, country, league, today, use_cache=False)
        ffp = None
        if slug == "laliga":
            try:
                from bot.sources import ff_probs; ffp = ff_probs(pg)
            except Exception as e:
                print("::warning::ff_probs " + str(e)[:120])
        cc = ff.candidates(sidata, None, ffp)
        for c in cc:
            c["comp"] = slug
        print(f"::notice title={slug}::{len(cc)} candidats ≥80% · " + ", ".join(f"{c['si']} {c['ps']}" for c in cc[:15]))
        cands += cc
    cands.sort(key=lambda c: -c["ps"])
    ff.cards(pg)
    inject(pg, "ff")
    found, missing = ff.lookup(pg, jid, cands, limit=120)
    print("::notice title=al selector::" + ", ".join(f"{c['ff']} ({c['team']}, {c['ps']})" for c in found[:30]))
    pick = []
    for c in found:
        if any(c["opp"] == o["team"] for o in pick) or any(o["ffid"] == c["ffid"] for o in pick):
            continue
        pick.append(c)
        if len(pick) == 11:
            break
    txt = ", ".join(f"{c['ff']} ({c['pos']}, {c['team']}, {c['ps']})" for c in pick)
    print(f"::notice title=onze ({sum(c['ps'] for c in pick):.0f} PS)::{txt}")
    if go and len(pick) == 11:
        import re as _re
        for k, c in enumerate(pick):
            ff.open_picker(pg, jid)
            pg.evaluate("(q) => __ff.search(q)", c["ff"])
            pg.locator(".modal.show .sel-item:visible").filter(has=pg.locator(".sel-nombre", has_text=c["ff"])).first.click()
            pg.wait_for_timeout(1800)
            if pg.locator(".modal.show").count():
                t = pg.evaluate("() => document.querySelector('.modal.show').innerText.replace(/\\s+/g,' ')")
                btns = pg.evaluate("() => [...document.querySelectorAll('.modal.show button, .modal.show a.btn')].filter(e=>e.offsetParent!==null).map(e=>e.innerText.trim()).filter(Boolean)")
                print(f"::notice title=modal {k}::" + t[:700] + " || botons: " + " | ".join(btns))
                b_ = pg.locator(".modal.show button:visible, .modal.show a.btn:visible").filter(has_text=_re.compile("Seleccion|Confirm|Añadir|Elegir|Aceptar|Guardar|Fichar", _re.I)).first
                if b_.count():
                    b_.click(); pg.wait_for_timeout(1500)
                if pg.locator(".modal.show").count():
                    ff.close_modal(pg)
            pg.wait_for_timeout(600)
        ff.cards(pg)
        inject(pg, "ff")
        print("::notice title=desat::" + str(pg.evaluate("(id) => __ff.slots(id)", jid)))
        from bot.notify import telegram
        telegram(f"🏆 Repte «Anhelos Regionales 2» (episodi I) fet: {txt}")
