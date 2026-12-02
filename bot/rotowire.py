"""RotoWire (nba-lineups.php): quintets inicials de l'NBA. «Confirmed Lineup» = quintet oficial; «Expected» = previst.
Es fa servir al Set NBA (decisió del David, 2/12): un jugador amb lesió marcada (GTD o baixa) només entra si surt al
quintet **confirmat** de RotoWire."""
import re
import time
import unicodedata

import requests

H = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/129.0 Safari/537.36"}
_cache = {}


def key(name):
    s = unicodedata.normalize("NFKD", name or "").encode("ascii", "ignore").decode().lower()
    w = [x for x in re.sub(r"[^a-z0-9 ]+", " ", s).split() if x not in ("jr", "sr", "ii", "iii", "iv")]
    return " ".join(w)


def confirmed_starters():
    """Noms (clau normalitzada) dels titulars dels quintets ja confirmats a RotoWire."""
    if "c" in _cache and time.time() - _cache["t"] < 180:  # l'execució dura fins a 110 min: es refà cada 3 min
        return _cache["c"]
    out = set()
    try:
        t = requests.get("https://www.rotowire.com/basketball/nba-lineups.php", headers=H, timeout=30).text
        for blk in t.split('class="lineup__list')[1:]:
            blk = blk.split("MAY NOT PLAY")[0]
            st = re.search(r'lineup__status ([^"]*)"', blk)
            if not st or "is-confirmed" not in st.group(1):
                continue
            for nm in re.findall(r'class="lineup__player[^"]*"[^>]*>.*?<a title="([^"]+)"', blk, re.S):
                out.add(key(nm))
    except Exception as e:
        print(f"::warning title=RotoWire::{str(e)[:150]}")
    _cache["c"], _cache["t"] = out, time.time()
    return out


def ok_injured(name):
    """Un jugador amb lesió marcada pot entrar només si és titular d'un quintet confirmat."""
    return key(name) in confirmed_starters()


if __name__ == "__main__":
    print(sorted(confirmed_starters()))
