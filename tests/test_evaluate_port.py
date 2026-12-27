"""Tests for the classic_evaluate port of C evaluate.cpp."""
import unittest
from pathlib import Path

from mysimcity.classic_city import MAP_HEIGHT, MAP_WIDTH, ClassicCity
from mysimcity.classic_city import SC_TOKYO
from mysimcity.classic_evaluate import (
    CITY_CLASSES,
    PROBLEM_CRIME,
    city_class_for,
    city_evaluation,
    get_population,
)

CITY_ASSETS = Path(__file__).resolve().parents[1] / "assets" / "cities"


class _Random:
    """Deterministic stand-in: every draw returns the same value, clipped to the range."""

    def __init__(self, value: int) -> None:
        self.value = value

    def randrange(self, start: int, stop: int | None = None) -> int:
        if stop is None:
            return min(self.value, start - 1)
        return min(max(self.value, start), stop - 1)


class EvaluationTests(unittest.TestCase):
    def _city(self) -> ClassicCity:
        city = ClassicCity.load(CITY_ASSETS / "scenario_dullsville.cty")
        city.grid = [[0] * MAP_WIDTH for _ in range(MAP_HEIGHT)]
        city.random = _Random(0)  # every draw is 0, so each vote lands on any problem with severity > 0
        return city

    def test_empty_city_resets_to_neutral_score_and_fifty_percent_approval(self) -> None:
        city = self._city()
        city.city_score = 123
        city._census_work = {"residential": 0, "commercial": 0, "industrial": 0}

        city_evaluation(city)

        self.assertEqual((city.city_score, city.city_yes), (500, 50))
        self.assertEqual(city.problem_order, [7, 7, 7, 7])

    def test_population_is_census_based_and_sets_the_city_class(self) -> None:
        self.assertEqual(get_population(40, 3, 4), (40 + 8 * 7) * 20)
        self.assertEqual(city_class_for(2_000), "village")
        self.assertEqual(city_class_for(2_001), "town")
        self.assertEqual(city_class_for(600_000), "megalopolis")
        self.assertEqual(CITY_CLASSES[0], "village")

    def test_worst_problem_is_complained_about_first(self) -> None:
        city = self._city()
        city._census_work = {"residential": 400, "commercial": 10, "industrial": 10}
        city.maps.crime_average = 250
        city.maps.pollution_average = 0
        city.maps.land_value_average = 0
        city.tax_rate = 0
        city.res_valve = city.com_valve = city.ind_valve = 0
        city.road_effect = 32
        city.police_effect = city.fire_effect = 1000

        city_evaluation(city)

        self.assertEqual(city.problem_order[0], PROBLEM_CRIME)
        self.assertEqual(city.city_pop, get_population(400, 10, 10))
        self.assertEqual(city.city_class, "city")  # 11,200 residents: above 10,000 (C getCityClass)

    def test_score_moves_halfway_toward_the_new_value(self) -> None:
        city = self._city()
        city._census_work = {"residential": 80, "commercial": 0, "industrial": 0}
        city.city_score = 500
        city.city_pop_delta = 0
        city.random = _Random(0)

        city_evaluation(city)

        self.assertEqual(city.city_score_delta, city.city_score - 500)
        self.assertGreaterEqual(city.city_score, 0)
        self.assertLessEqual(city.city_score, 1000)


class ScenarioJudgementTests(unittest.TestCase):
    def _scenario_city(self, scenario: int) -> ClassicCity:
        city = ClassicCity.load(CITY_ASSETS / "scenario_dullsville.cty")
        city._start_scenario(scenario)
        city.score_wait = 1  # judge on the next cycle
        return city

    def test_scenario_is_judged_when_the_wait_runs_out(self) -> None:
        city = self._scenario_city(SC_TOKYO)
        city.city_score = 600

        city._send_messages()

        self.assertEqual(city.score_wait, 0)
        self.assertEqual(city.scenario_result, "won")
        self.assertIn("You won the scenario!", city.pending_messages)

    def test_losing_scenario_ends_the_game(self) -> None:
        city = self._scenario_city(SC_TOKYO)
        city.city_score = 400

        city._send_messages()

        self.assertEqual(city.scenario_result, "lost")
        self.assertIn("You lose the scenario.", city.pending_messages)

    def test_no_judgement_without_a_scenario(self) -> None:
        city = ClassicCity.load(CITY_ASSETS / "scenario_dullsville.cty")
        city.scenario = 0
        city.score_type = 0
        city.score_wait = 1

        city._send_messages()

        self.assertIsNone(city.scenario_result)
        self.assertEqual(city.pending_messages, [])


if __name__ == "__main__":
    unittest.main()
