"""Подсчёт пула шестигранных кубиков."""

import re
import secrets

STAT_NAMES = {
    "BODY": "Телосложение", "MOV": "Движение", "ATT": "Внимание",
    "THI": "Мышление", "INF": "Влияние", "WILL": "Воля",
}
MAX_DICE = 100
MAX_SIDES = 1_000_000
MAX_MODIFIER = 1_000_000_000


def roll_expression(expression, randbelow=secrets.randbelow):
    text = expression.strip().lower()
    if len(text) > 40:
        raise ValueError("Слишком длинная запись броска.")
    pool = re.fullmatch(r"([0-9]+)v", text)
    if pool:
        count = int(pool.group(1))
        results, successes = roll_pool(count, randbelow)
        return results, successes, True, 0
    match = re.fullmatch(r"([0-9]+)[dк]([0-9]+)([+-][0-9]+)?", text)
    if not match:
        raise ValueError("Используйте, например, 2d6+3, 1к20-2 или 3v.")
    count, sides = int(match.group(1)), int(match.group(2))
    modifier = int(match.group(3) or 0)
    if not 1 <= count <= MAX_DICE or not 2 <= sides <= MAX_SIDES or abs(modifier) > MAX_MODIFIER:
        raise ValueError(f"Допустимо: 1–{MAX_DICE} костей, 2–{MAX_SIDES} граней, модификатор от -{MAX_MODIFIER} до +{MAX_MODIFIER}.")
    results = [randbelow(sides) + 1 for _ in range(count)]
    return results, sum(results) + modifier, False, modifier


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
