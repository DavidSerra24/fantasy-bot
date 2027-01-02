"""Diagnosi (2/1/2027): on surt el lloc/comunitat de naixement a futbolfantasy.com."""
import re
from playwright.sync_api import sync_playwright
from bot.web import login_futbolfantasy, new_context
with sync_playwright() as p:
    b = p.chromium.launch()
    pg = new_context(b, "futbolfantasy").new_page(); login_futbolfantasy(pg)
    for slug in ("lamine-yamal", "ivan-jaime", "alejandro-frances"):
        try:
            pg.goto(f"https://www.futbolfantasy.com/jugadores/{slug}", wait_until="domcontentloaded", timeout=45000)
            pg.wait_for_timeout(2500)
            txt = re.sub(r"\s+", " ", pg.inner_text("body"))
            print(f"::notice title={slug} url::" + pg.url)
            for m in list(re.finditer(r"naci|Nacimiento|Comunidad|Lugar|Catalu|Aragón|Andaluc", txt, re.I))[:5]:
                print(f"::notice title={slug}::" + txt[max(0, m.start() - 120):m.end() + 160])
        except Exception as e:
            print(f"::notice title={slug} err::" + str(e)[:150])
    # alineacions probables, vista nacionalitat
    pg.goto("https://www.futbolfantasy.com/laliga/posibles-alineaciones", wait_until="domcontentloaded", timeout=60000)
    pg.wait_for_timeout(3000)
    h = pg.content()
    print("::notice title=alineaciones::" + " | ".join(sorted(set(re.findall(r'data-(?:comunidad|region|nacimiento|provincia|ccaa)[a-z-]*="[^"]{0,40}"', h)))[:30])[:1500])
    print("::notice title=vistes::" + " | ".join(sorted(set(re.findall(r'data-vista="[^"]+"|vista-[a-z-]+', h)))[:40]))
