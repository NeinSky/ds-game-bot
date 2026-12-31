import unittest

import dice


class RollExpressionTest(unittest.TestCase):
    def test_standard_and_cyrillic(self):
        for expression in ("2d6+3", "2к6+3", " 2D6+3 "):
            values = iter((0, 5))
            self.assertEqual(dice.roll_expression(expression, lambda _: next(values)), ([1, 6], 10, False, 3))
        self.assertEqual(dice.roll_expression("1d20-2", lambda _: 0), ([1], -1, False, -2))
        self.assertEqual(dice.roll_expression("1d6", lambda _: 2), ([3], 3, False, 0))

    def test_vitruviy_successes(self):
        values = iter((0, 3, 5))
        self.assertEqual(dice.roll_expression("3v", lambda _: next(values)), ([1, 4, 6], 3, True, 0))

    def test_invalid_and_limits(self):
        for expression in ("0d6", "101d6", "1d1", "1d1000001", "1d6+1000000001", "0v", "101v", "3v+1", "d6", "2d6+", "9" * 100):
            with self.subTest(expression=expression), self.assertRaises(ValueError):
                dice.roll_expression(expression)


if __name__ == "__main__":
    unittest.main()
