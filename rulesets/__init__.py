"""Загрузка установленных наборов правил из отдельных модулей."""

import importlib
import pkgutil


def available():
    result = {}
    for info in pkgutil.iter_modules(__path__):
        module = importlib.import_module(f"{__name__}.{info.name}")
        ruleset = module.RULESET
        if ruleset.id in result:
            raise ValueError(f"Повторный идентификатор рулсета: {ruleset.id}")
        result[ruleset.id] = ruleset
    return result


def get(ruleset_id):
    try:
        return available()[ruleset_id]
    except KeyError:
        raise ValueError(f"Неизвестный рулсет: {ruleset_id}") from None
