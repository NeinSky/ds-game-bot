import tempfile
from pathlib import Path
import unittest

import dice
import profiles
import rulesets


class ProfilesAndRulesetsTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.old_root = profiles.ROOT
        self.addCleanup(setattr, profiles, "ROOT", self.old_root)
        profiles.ROOT = Path(self.tmp.name)
        self.original = profiles.create("Первый", [1, 2, 3, 4, 5, 6], "2000-06-15")
        self.original["Ресурсы"]["Ци"] = "3"
        profiles.save(1, 2, self.original)

    def test_legacy_profile_stays_unchanged_and_is_vitruviy(self):
        raw = profiles.path_for(1, 2).read_bytes()
        entries = profiles.list_profiles(1, 2)
        self.assertEqual(entries[0][0], "legacy")
        self.assertEqual(profiles.ruleset_id(entries[0][1]), "vitruviy")
        self.assertEqual(profiles.load(1, 2), self.original)
        self.assertEqual(profiles.path_for(1, 2).read_bytes(), raw)
        self.assertEqual(rulesets.get("vitruviy").name, "Витрувий")

    def test_multiple_profiles_selection_and_isolation(self):
        second = profiles.create_profile(1, 2, "vitruviy", profiles.create("Второй", [2] * 6, "Завтра"))
        third = profiles.create_profile(1, 2, "different", {"имя": "Третий", "Признаки": {"Сила": 4}})
        self.assertEqual(len(profiles.list_profiles(1, 2)), 3)
        self.assertEqual(profiles.selected_id(1, 2), "legacy")
        profiles.select_profile(1, 2, second)
        self.assertEqual(profiles.load(1, 2)["имя"], "Второй")
        self.assertEqual(profiles.selected_id(1, 2), second)
        self.assertEqual(profiles.ruleset_id(profiles.load(1, 2, third)), "different")
        self.assertIsNone(profiles.selected_id(1, 3))
        self.assertEqual(profiles.load(1, 2, "legacy"), self.original)
        with self.assertRaises(ValueError):
            profiles.select_profile(1, 2, "not-a-profile")

    def test_ruleset_roll_and_scoring(self):
        self.original["Знания и навыки"]["Захват"] = {"описание": "", "правило": "MOV+1"}
        self.assertEqual(dice.skill_pool(self.original, "Захват"), ("Движение", 2, 1, "MOV+1"))
        rolls = iter([0, 1, 2, 3, 4, 5])
        self.assertEqual(dice.roll_pool(6, lambda _: next(rolls)), ([1, 2, 3, 4, 5, 6], 4))

    def test_health_display_and_validation(self):
        ruleset = rulesets.get("vitruviy")
        states = ("Здоров", "Лёгкая травма", "Средняя травма", "Тяжелая травма", "Критическое состояние", "При смерти", "Без сознания")
        for value, text in enumerate(states):
            ruleset.validate_stat("Здоровье", value)
            self.assertEqual(ruleset.display_section("Статы", {"Здоровье": value})["Здоровье"], text)
        for value in (-1, 7):
            with self.assertRaises(ValueError):
                ruleset.validate_stat("Здоровье", value)
        self.assertNotIn("Здоровье", ruleset.roll_choices(self.original, "stat"))

    def test_old_profile_gets_default_health_without_rewriting_file(self):
        path = profiles.path_for(1, 2)
        old = dict(self.original)
        old["Статы"] = dict(old["Статы"])
        del old["Статы"]["Здоровье"]
        profiles._write_json(path, old)
        before = path.read_bytes()
        self.assertEqual(profiles.load(1, 2)["Статы"]["Здоровье"], 0)
        self.assertEqual(path.read_bytes(), before)


if __name__ == "__main__":
    unittest.main()
