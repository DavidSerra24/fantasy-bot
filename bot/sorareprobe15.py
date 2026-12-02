"""Prova (2/12): el Set amb el mode nou (personal com el tauler d'equip, franges 70%…, GTD amb RotoWire), sense
canviar res ni enviar res per Telegram."""
import bot.notify as _n
_n.telegram = lambda *a, **k: print("TG:", str(a[0])[:3000].replace("\n", " ¶ ") if a else "")
from bot import setmode, sorarefset, sorareset, rotowire
setmode.like_squad = lambda when: True
sorarefset.telegram = sorareset.telegram = _n.telegram
print("ROTOWIRE confirmats:", sorted(rotowire.confirmed_starters())[:60])
for f, a in ((sorarefset.run, {"dry": True}), (sorareset.run, {"dry": True}), (sorareset.review, {"dry": True})):
    try:
        f(**a)
    except Exception as e:
        import traceback
        print("ERR", f.__name__, traceback.format_exc()[-1500:])
