"""Компактные текстовые таблицы для сообщений Discord."""

import textwrap


def cells(value, width):
    # Разрываем последовательности обратных кавычек, чтобы данные не закрыли блок кода.
    text = str(value).replace("```", "`\u200b``")
    lines = []
    for line in text.split("\n"):
        lines.extend(textwrap.wrap(line, width=width, replace_whitespace=False, drop_whitespace=True) or [""])
    return lines


def format_section(profile, section, total, is_total=None):
    is_skill = section == "Знания и навыки"
    widths = (18, 30, 8) if is_skill else (20, 40)
    headers = ("Навык", "Описание", "Бросок") if is_skill else ("Параметр", "Значение")

    def row(values):
        columns = [cells(value, width) for value, width in zip(values, widths)]
        for index in range(max(map(len, columns))):
            yield " | ".join((column[index] if index < len(column) else "").ljust(width) for column, width in zip(columns, widths)).rstrip()

    heading = list(row(headers))[0]
    separator = "-+-".join("-" * width for width in widths)
    body = []
    if is_total if is_total is not None else section == "Доходы / расходы":
        body.extend(row(("итог", total)))
    entries = profile[section]
    for key, value in entries.items():
        if is_skill:
            if isinstance(value, dict):
                values = (key, value.get("описание", ""), value.get("правило") or "—")
            else:
                values = (key, value, "—")
        else:
            values = (key, value)
        body.extend(row(values))
    if not body:
        body.append("Нет записей")

    # Каждый фрагмент — самостоятельный блок с заголовками, ниже лимита Discord.
    pages, current = [], []
    for line in body:
        candidate = "\n".join([heading, separator, *current, line])
        if len(candidate) > 1800 and current:
            pages.append("\n".join([heading, separator, *current]))
            current = []
        current.append(line)
    pages.append("\n".join([heading, separator, *current]))
    return pages
