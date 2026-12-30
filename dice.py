"""Подсчёт пула шестигранных кубиков."""

import re
import secrets

STAT_NAMES = {
    "BODY": "Телосложение", "MOV": "Движение", "ATT": "Внимание",
    "THI": "Мышление", "INF": "Влияние", "WILL": "Воля",
}
MAX_DICE = 100


def skill_pool(profile, skill):
    item = profile["Знания и навыки"].get(skill)
    rule = item.get("правило") if isinstance(item, dict) else None
    if not isinstance(rule, str) or not re.fullmatch(r"(?:BODY|MOV|ATT|THI|INF|WILL)(?:\+[0-9]+)?", rule):
        raise ValueError("Для этого навыка не задано корректное правило броска.")
    code, _, modifier = rule.partition("+")
    stat = STAT_NAMES[code]
    return stat, int(profile["Статы"][stat]), int(modifier or 0), rule


def roll_pool(size, randbelow=secrets.randbelow):
    if not 1 <= size <= MAX_DICE:
        raise ValueError(f"Для броска нужно от 1 до {MAX_DICE} кубиков. Проверьте значение стата и модификатор.")
    results = [randbelow(6) + 1 for _ in range(size)]
    successes = sum(2 if die == 6 else 1 if die >= 4 else 0 for die in results)
    return results, successes
