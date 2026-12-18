"""(18/12) Quiniela de LaLiga J17 que el David va passar al xat (el bot obria la J24)."""
from bot.quiniela import run, parse
T = """Sevilla 2-0 Racing
Valencia 1-0 Espanyol
Osasuna 1-1 Villarreal
Barcelona 3-0 Real Sociedad
Rayo 2-0 Málaga
Celta 0-2 Atlético
Getafe 1-0 Levante
Alavés 2-0 Elche
Deportivo 0-2 Real Madrid
Athletic 2-1 Betis"""
print("PARSE", parse(T))
print("RES", run("laliga", T))
