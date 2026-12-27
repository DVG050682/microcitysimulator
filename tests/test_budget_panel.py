"""The budget panel changes the tax rate and services and shows the new result at once."""
import os
import unittest
from pathlib import Path

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")

from mysimcity.classic_city import ClassicCity
from mysimcity.classic_ui import BUDGET_DONE, ClassicGame

CITIES = Path(__file__).resolve().parents[1] / "assets" / "cities"


class BudgetPanelTests(unittest.TestCase):
    def setUp(self) -> None:
        self.game = ClassicGame()
        self.game._enter_city(ClassicCity.load(CITIES / "scenario_tokyo.cty"))
        self.city = self.game.city
        self.game._toggle_budget()

    def click(self, row: int, plus: bool) -> None:
        self.game._click_budget(self.game._budget_buttons(row)[plus].center)

    def test_tax_buttons_recalculate_without_closing_the_panel(self) -> None:
        rate, income, cash = self.city.tax_rate, self.city.tax_fund, self.city.funds
        self.click(0, plus=True)
        self.assertEqual(self.city.tax_rate, rate + 1)
        self.assertGreater(self.city.tax_fund, income)
        self.click(0, plus=False)
        self.assertEqual((self.city.tax_rate, self.city.tax_fund), (rate, income))
        self.assertEqual(self.city.funds, cash)
        self.assertTrue(self.game.budget_open)
        self.game.draw()

    def test_tax_rate_stays_between_0_and_20(self) -> None:
        for plus, limit in ((True, 20), (False, 0)):
            for _ in range(25):
                self.click(0, plus)
            self.assertEqual(self.city.tax_rate, limit)

    def test_each_service_button_changes_only_its_service(self) -> None:
        services = ("road_percent", "fire_percent", "police_percent")
        for row, name in enumerate(services, start=1):
            before = {s: getattr(self.city, s) for s in services}
            self.click(row, plus=False)
            self.assertAlmostEqual(getattr(self.city, name), before.pop(name) - 0.1)
            for other, value in before.items():
                self.assertEqual(getattr(self.city, other), value)

    def test_done_closes_the_panel(self) -> None:
        self.game._click_budget(BUDGET_DONE.center)
        self.assertFalse(self.game.budget_open)


if __name__ == "__main__":
    unittest.main()
