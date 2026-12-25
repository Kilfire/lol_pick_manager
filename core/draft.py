"""
Логика драфта: порядок пиков и анализ состава (чего не хватает команде).
Модуль не зависит от Qt, поэтому его можно тестировать отдельно.
"""
from typing import Iterable

from core.models import Champion

BLUE = "blue"
RED = "red"

# Порядок пиков как в лиге: 1 синяя, 2 красные, 2 синие, 1 красная,
# 1 красная, 2 синие, 1 красная (в сумме 10 пиков).
DRAFT_ORDER = [BLUE, RED, RED, BLUE, BLUE, RED, RED, BLUE, BLUE, RED]

# Потребности состава в порядке отображения: Пил, АД, АП, Хил, Энгейдж, Танк.
NEEDS = ["peel", "ad", "ap", "heal", "engage", "tank"]

NEED_TR_KEYS = {
    "peel":   "need_peel",
    "ad":     "need_ad",
    "ap":     "need_ap",
    "heal":   "need_heal",
    "engage": "need_engage",
    "tank":   "need_tank",
}


def champion_needs(champ: Champion) -> set[str]:
    """Какие потребности закрывает чемпион.

    Определяется по классу урона и «подробному типу» из карточки:
      АД / АП / Танк       — по классу урона;
      Гибрид               — закрывает и АД, и АП (кроме «True Damage»);
      Peeler               — Пил;
      Хилер/Щит           — Хил;
      Engage               — Энгейдж (у танка или утилити).
    """
    cls = champ.damage_class
    dtype = champ.damage_type
    result: set[str] = set()

    if cls == "АД":
        result.add("ad")
    elif cls == "АП":
        result.add("ap")
    elif cls == "Танк":
        result.add("tank")
    elif cls == "Гибрид" and dtype != "True Damage":
        result.update({"ad", "ap"})

    if dtype == "Peeler":
        result.add("peel")
    if dtype == "Хилер/Щит":
        result.add("heal")
    if dtype == "Engage":
        result.add("engage")

    return result


def team_coverage(champs: Iterable[Champion]) -> dict[str, int]:
    """Сколько чемпионов в команде закрывает каждую потребность."""
    coverage = {need: 0 for need in NEEDS}
    for champ in champs:
        for need in champion_needs(champ):
            coverage[need] += 1
    return coverage


def missing_needs(champs: Iterable[Champion]) -> list[str]:
    """Потребности, которые команда ещё не закрыла (в порядке NEEDS)."""
    coverage = team_coverage(champs)
    return [need for need in NEEDS if coverage[need] == 0]


def covers_missing(champ: Champion, missing: Iterable[str]) -> list[str]:
    """Какие из недостающих потребностей закрыл бы этот чемпион."""
    needs = champion_needs(champ)
    return [need for need in missing if need in needs]
