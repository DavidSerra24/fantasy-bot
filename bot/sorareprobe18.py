"""Prova (8/12): reserva d'XP i camps de nivell de les cartes (per pujar-les de nivell)."""
from bot.sorare import gql, token

Q = """{ currentUser { inGameCurrencyBalances(sport: FOOTBALL, inGameCurrencies: [LIMITED_XP, RARE_XP, SUPER_RARE_XP, UNIQUE_XP]) { amount currency cap }
  cards(rarities: [limited, rare], first: 4) { nodes { slug rarityTyped grade xp xpNeededForNextGrade xpNeededForCurrentGrade nextLevelUpAvailableAt lastLeveledUpAt } } } }"""
for q in (Q,):
    try:
        print("PROBE", gql(q, token=token()))
    except Exception as e:
        print("PROBE ERR", str(e)[:1500])
