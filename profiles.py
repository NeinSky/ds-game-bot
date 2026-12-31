"""Хранение профилей игроков; изменения записываются атомарно."""

import json
import os
import re
import tempfile
import uuid
from pathlib import Path

ROOT = Path(__file__).with_name("profiles")
STATS = ("Телосложение", "Движение", "Внимание", "Мышление", "Влияние", "Воля")
SECTIONS = ("Ресурсы", "Инвентарь", "Знания и навыки", "Записи", "Контакты", "Доходы / расходы")
ROLL_RULE = re.compile(r"(?:BODY|MOV|ATT|THI|INF|WILL)(?:\+[0-9]+)?\Z")


def valid_roll_rule(rule):
    return len(rule) <= 40 and ROLL_RULE.fullmatch(rule) is not None


def path_for(guild_id, user_id):
    return ROOT / str(int(guild_id)) / f"{int(user_id)}.json"


def player_dir(guild_id, user_id):
    return ROOT / str(int(guild_id)) / str(int(user_id))


def profile_path(guild_id, user_id, profile_id):
    if profile_id == "legacy":
        return path_for(guild_id, user_id)
    if not re.fullmatch(r"[0-9a-f]{32}", profile_id):
        raise ValueError("Неверный идентификатор профиля")
    return player_dir(guild_id, user_id) / f"{profile_id}.json"


def list_profiles(guild_id, user_id):
    paths = []
    old = path_for(guild_id, user_id)
    if old.exists():
        paths.append(("legacy", old))
    directory = player_dir(guild_id, user_id)
    if directory.exists():
        paths.extend((p.stem, p) for p in sorted(directory.glob("*.json")) if re.fullmatch(r"[0-9a-f]{32}", p.stem))
    result = []
    for profile_id, path in paths:
        with path.open(encoding="utf-8") as file:
            profile = json.load(file)
        result.append((profile_id, profile))
    return result


def ruleset_id(profile):
    return profile.get("рулсет", "vitruviy")


def selected_id(guild_id, user_id):
    entries = list_profiles(guild_id, user_id)
    if not entries:
        return None
    path = player_dir(guild_id, user_id) / "selection.json"
    try:
        with path.open(encoding="utf-8") as file:
            selected = json.load(file).get("profile_id")
    except FileNotFoundError:
        selected = None
    ids = [profile_id for profile_id, _ in entries]
    return selected if selected in ids else ids[0]


def select_profile(guild_id, user_id, profile_id):
    if profile_id not in {item[0] for item in list_profiles(guild_id, user_id)}:
        raise ValueError("Профиль не найден")
    _write_json(player_dir(guild_id, user_id) / "selection.json", {"profile_id": profile_id})


def create_profile(guild_id, user_id, ruleset_id, profile):
    profile_id = uuid.uuid4().hex
    profile = dict(profile, рулсет=ruleset_id)
    _write_json(profile_path(guild_id, user_id, profile_id), profile)
    return profile_id


def load(guild_id, user_id, profile_id=None):
    profile_id = profile_id or selected_id(guild_id, user_id)
    if profile_id is None:
        return None
    path = profile_path(guild_id, user_id, profile_id)
    if not path.exists():
        return None
    with path.open(encoding="utf-8") as file:
        profile = json.load(file)
    import rulesets
    try:
        ruleset = rulesets.get(ruleset_id(profile))
    except ValueError:
        return profile
    normalize = getattr(ruleset, "normalize_profile", None)
    return normalize(profile) if normalize else profile


def save(guild_id, user_id, profile, profile_id=None):
    profile_id = profile_id or selected_id(guild_id, user_id) or "legacy"
    _write_json(profile_path(guild_id, user_id, profile_id), profile)


def _write_json(path, profile):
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
    attributes = dict(zip(STATS, stats))
    attributes["Здоровье"] = 0
    return {"имя": name, "Статы": attributes, "Ресурсы": {},
            "Инвентарь": {}, "Знания и навыки": {}, "Записи": {"сегодня": today},
            "Контакты": {}, "Доходы / расходы": {}}


def total(profile):
    return sum(profile["Доходы / расходы"].values())
