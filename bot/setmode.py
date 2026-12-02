"""Mode del tauler personal del Set (decisió del David, 2/12): el primer mes, «primer els que juguen abans»; des de
`personal_like_squad_from` (config/sorare_set.json, dimarts 8/12), com el tauler d'equip: per impacte / punts previstos
sense mirar l'hora, i al futbol, si s'acaben els del 80–90%, els del 70%, 60%…"""
import datetime as dt
import json
import os

_CFG = os.path.join(os.path.dirname(__file__), "..", "config", "sorare_set.json")


def like_squad(when):
    """True si les alineacions amb partits a partir de `when` (datetime amb zona) es fan com el tauler d'equip."""
    try:
        frm = json.load(open(_CFG)).get("personal_like_squad_from")
        return bool(frm) and when >= dt.datetime.fromisoformat(frm)
    except Exception:
        return False
