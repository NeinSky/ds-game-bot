"""Проверка файлов, которые нельзя публиковать в репозитории."""

import json
from pathlib import Path, PurePosixPath
import subprocess
import sys

ROOT = Path(__file__).resolve().parent.parent


def check(root, tracked):
    errors = []
    for filename in tracked:
        path = PurePosixPath(filename)
        if path.name.lower() == "config.json":
            errors.append(f"Личный конфиг не должен отслеживаться: {filename}")
        if path.parts and path.parts[0] == "profiles" and filename != "profiles/.gitkeep":
            errors.append(f"Профили игроков не должны отслеживаться: {filename}")
        if path.parts and path.parts[0] == "logs" and filename != "logs/.gitkeep":
            errors.append(f"Журналы не должны отслеживаться: {filename}")

    example = root / "example_config.json"
    try:
        data = json.loads(example.read_text(encoding="utf-8"))
        if not isinstance(data, dict) or data.get("bot_token") != "":
            errors.append("В example_config.json поле bot_token должно быть пустой строкой.")
    except (OSError, ValueError):
        errors.append("Не удалось прочитать example_config.json как JSON.")
    return errors


def main():
    result = subprocess.run(["git", "ls-files", "-z"], cwd=ROOT, check=True, stdout=subprocess.PIPE)
    tracked = result.stdout.decode("utf-8").split("\0")
    errors = check(ROOT, filter(None, tracked))
    if errors:
        print("\n".join(errors), file=sys.stderr)
        return 1
    print("Проверка конфига и личных файлов пройдена.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
