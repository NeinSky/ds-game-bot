"""Хранение профилей игроков; изменения записываются атомарно."""

import json
import os
import re
import tempfile
from pathlib import Path

ROOT = Path(__file__).with_name("profiles")
STATS = ("Телосложение", "Движение", "Внимание", "Мышление", "Влияние", "Воля")
SECTIONS = ("Ресурсы", "Инвентарь", "Знания и навыки", "Записи", "Контакты", "Доходы / расходы")
ROLL_RULE = re.compile(r"(?:BODY|MOV|ATT|THI|INF|WILL)(?:\+[0-9]+)?\Z")


def valid_roll_rule(rule):
    return len(rule) <= 40 and ROLL_RULE.fullmatch(rule) is not None


def path_for(guild_id, user_id):
    return ROOT / str(int(guild_id)) / f"{int(user_id)}.json"


def load(guild_id, user_id):
    path = path_for(guild_id, user_id)
    if not path.exists():
        return None
    with path.open(encoding="utf-8") as file:
        return json.load(file)


def save(guild_id, user_id, profile):
    path = path_for(guild_id, user_id)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp_name = None
    try:
        with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent, delete=False) as file:
            tmp_name = file.name
            json.dump(profile, file, ensure_ascii=False, indent=2)
            file.write("\n")
        os.replace(tmp_name, path)
    finally:
        if tmp_name and os.path.exists(tmp_name):
            os.unlink(tmp_name)


def create(name, stats, today):
    return {"имя": name, "Статы": dict(zip(STATS, stats)), "Ресурсы": {},
            "Инвентарь": {}, "Знания и навыки": {}, "Записи": {"сегодня": today},
            "Контакты": {}, "Доходы / расходы": {}}


def total(profile):
    return sum(profile["Доходы / расходы"].values())
