"""The budget panel must show the whole city at any moment, not a count in progress."""
import unittest
from pathlib import Path

from mysimcity.classic_city import ClassicCity

CITIES = Path(__file__).resolve().parents[1] / "assets" / "cities"


class BudgetDisplayTests(unittest.TestCase):
    def setUp(self) -> None:
        self.city = ClassicCity.load(CITIES / "scenario_tokyo.cty")
        self.city.enable_disasters = False
        self.city.disaster_event = 0

    def funds(self) -> tuple[int, int, int]:
        self.city.recalculate_budget_funds()
        return self.city.tax_fund, self.city.fire_fund, self.city.police_fund

    def test_a_city_just_loaded_already_has_a_budget(self) -> None:
        tax, fire, police = self.funds()
        self.assertGreater(tax, 2_000)
        self.assertEqual((fire, police), (400, 1_400))

    def test_funds_are_complete_in_every_phase_of_a_cycle(self) -> None:
        for _ in range(32):
            tax, fire, police = self.funds()
            self.assertGreater(tax, 2_000, self.city.phase)
            self.assertEqual((fire, police), (400, 1_400), self.city.phase)
            self.city.advance_tick()

    def test_a_year_changes_the_cash_by_taxes_minus_expenses(self) -> None:
        city = self.city
        city.city_time += 47 - city.city_time % 48  # the next cycle collects the taxes
        before = city.funds
        for _ in range(16):
            city.advance_tick()
        self.assertEqual(
            city.funds - before,
            city.tax_fund - city.road_fund - city.fire_fund - city.police_fund,
        )
        self.assertNotEqual(city.funds, before)


if __name__ == "__main__":
    unittest.main()
