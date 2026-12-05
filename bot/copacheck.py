"""Diagnosi (5/12): queden partits avui? (setmode.more_games)"""
import datetime as dt
from bot.setmode import more_games
now = dt.datetime.now(dt.timezone.utc)
print("MG FOOTBALL", more_games("FOOTBALL", now), "NBA", more_games("NBA", now))
