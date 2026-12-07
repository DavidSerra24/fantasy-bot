"""Diagnosi (7/12): llista els jugadors d'equips de Predicted11 (per trobar com es diu allà un jugador de SorareInside).
Ús: python -m bot.p11who laliga2 sporting real-oviedo real-sociedad-b"""
import sys
from playwright.sync_api import sync_playwright
from bot.p11 import BASE
from bot.web import login_predicted11, new_context, save_session

comp, slugs = sys.argv[1], [a for a in sys.argv[2:] if not a.startswith("--")]
with sync_playwright() as p:
    b = p.chromium.launch()
    ctx = new_context(b, "predicted11")
    pg = ctx.new_page()
    login_predicted11(pg)
    save_session(ctx, "predicted11")
    for s in slugs:
        pg.goto(f"{BASE}{comp}/equipo/{s}", wait_until="domcontentloaded")
        pg.wait_for_timeout(8000)
        its = pg.evaluate("() => [...document.querySelectorAll('#playerList .player-item')].map(e => [e.dataset.posicion, e.dataset.nombre, e.dataset.nombrecorto])")
        on = pg.evaluate("() => [...document.querySelectorAll('#campoAlineacion .player-on-field')].filter(e=>e.offsetParent!==null).map(e => e.dataset.id+' '+e.style.left+','+e.style.top+' '+e.style.transform)")
        print(f"::notice title={s} camp::tàctica {pg.evaluate('() => document.getElementById(\'tacticaSelector\')?.value')} · " + " | ".join(on))
        if "--reset" in sys.argv:
            r = pg.evaluate("""async () => { const rb=document.getElementById('resetFieldBtn'); const o=[]; o.push('rb '+(rb?rb.className+' vis='+(rb.offsetParent!==null):'-'));
              rb && rb.click(); await new Promise(r=>setTimeout(r,1500)); const pop=document.getElementById('resetConfirmPopup'); const cb=document.getElementById('confirmResetBtn');
              o.push('pop '+(pop?pop.style.display:'-')+' cb vis='+(cb?cb.offsetParent!==null:'-')); cb && cb.click(); await new Promise(r=>setTimeout(r,2500));
              o.push('on '+[...document.querySelectorAll('#campoAlineacion .player-on-field')].filter(e=>e.offsetParent!==null).length+' slots '+document.querySelectorAll('.choose-slot-btn[data-slot]').length);
              return o.join(' | ') }""")
            print(f"::notice title={s} reset::" + r)
        print(f"::notice title={s} jornada::" + pg.evaluate("() => JSON.stringify({act: window.jornadasActivas, jj: window.juegosJornadas, j: document.getElementById('jornada')?.value, dis: document.getElementById('tacticaSelector')?.tomselect?.isDisabled, tacHidden: document.querySelector('.tactica-selector-tom')?.className, user: window.API_USER_ID ? 'si' : 'no'}).slice(0,900)"))
        if "--tac" in sys.argv:
            pg.evaluate("() => document.getElementById('tacticaSelector').tomselect.setValue('4-4-2')")
            pg.wait_for_timeout(2500)
        sl = pg.evaluate("() => [...document.querySelectorAll('.choose-slot-btn[data-slot]')].map(b => b.dataset.slot+'@'+b.style.left+','+b.style.top)")
        print(f"::notice title={s} slots::" + " ".join(sl))
        if sl:
            pg.evaluate("() => [...document.querySelectorAll('.choose-slot-btn[data-slot]')].sort((a,b)=>parseFloat(b.style.top)-parseFloat(a.style.top))[0].click()")
            pg.wait_for_timeout(3000)
            r = pg.evaluate("() => { const its=[...document.querySelectorAll('#playerList .player-item')]; return its.length+' items: '+its.filter(e=>e.offsetParent!==null).slice(0,8).map(e=>e.dataset.nombre+'/'+e.dataset.posicion).join(', ')+'; visibles '+its.filter(e=>e.offsetParent!==null).length+'; pos '+[...new Set(its.map(e=>e.dataset.posicion))].join('/')+'; sel '+(document.getElementById('playerSelector')?.className||'-')+' '+(document.getElementById('playerSelector')?.innerText||'').slice(0,300).replace(/\\s+/g,' ') }")
            print(f"::notice title={s} clic::" + r)
        for pos in ("Portero", "Defensa", "Mediocampista", "Delantero"):
            l = [f"{n}" + (f" ({c})" if c and c != n else "") for q, n, c in its if q == pos]
            print(f"::notice title={s} {pos}::" + ", ".join(l))
    b.close()
