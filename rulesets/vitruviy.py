"""Профиль и игровая механика рулсета «Витрувий»."""

import dice
import profiles

HEALTH_STATES = (
    "Здоров", "Лёгкая травма", "Средняя травма", "Тяжелая травма",
    "Критическое состояние", "При смерти", "Без сознания",
)


class Vitruviy:
    id = "vitruviy"
    name = "Витрувий"
    sections = (
        ("Статы", "stats"), ("Ресурсы", "text"), ("Инвентарь", "text"),
        ("Знания и навыки", "skills"), ("Записи", "journal"),
        ("Контакты", "text"), ("Доходы / расходы", "total"),
    )
    actions = (("Проверка навыка", "skill"), ("Бросок стата", "stat"))
    valid_roll_rule = staticmethod(profiles.valid_roll_rule)
    normalize_roll_rule = staticmethod(lambda rule: rule.strip().upper())

    def create(self, name):
        return profiles.create(name, [0] * 6, "Не указано")

    def normalize_profile(self, profile):
        profile["Статы"].setdefault("Здоровье", 0)
        return profile

    def validate_stat(self, name, value):
        if name == "Здоровье" and not 0 <= value <= 6:
            raise ValueError("Здоровье должно быть целым числом от 0 до 6.")

    def display_section(self, section, entries):
        displayed = dict(entries)
        if section == "Статы" and "Здоровье" in displayed:
            health = displayed["Здоровье"]
            displayed["Здоровье"] = HEALTH_STATES[health] if type(health) is int and 0 <= health <= 6 else "Неизвестное состояние"
        return displayed

    def roll_choices(self, profile, action):
        return list(profile["Знания и навыки"]) if action == "skill" else list(profiles.STATS)

    def roll(self, profile, action, name):
        if action == "skill":
            stat, base, modifier, rule = dice.skill_pool(profile, name)
            description = f"{stat}: {base} + модификатор: {modifier} ({rule})"
            label = f"проверка навыка «{name}»"
        elif action == "stat":
            if name not in profiles.STATS:
                raise ValueError("Для этого параметра бросок не предусмотрен.")
            base, modifier = int(profile["Статы"][name]), 0
            description = f"{name}: {base}"
            label = f"бросок стата «{name}»"
        else:
            raise ValueError("Неизвестное действие.")
        results, successes = dice.roll_pool(base + modifier)
        return f"{label}\n{description}\nВыпало: **{', '.join(map(str, results))}**\nУспехов: **{successes}**"


RULESET = Vitruviy()
