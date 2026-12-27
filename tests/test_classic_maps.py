from pathlib import Path
import unittest

from mysimcity.classic_city import MAP_HEIGHT, MAP_WIDTH, ZONE_BIT, ClassicCity
from mysimcity.classic_maps import (
    MAP2_HEIGHT,
    MAP2_WIDTH,
    MAP4_HEIGHT,
    MAP4_WIDTH,
    MAP8_HEIGHT,
    MAP8_WIDTH,
)


PROJECT_ROOT = Path(__file__).resolve().parents[1]
CITY_ASSETS = PROJECT_ROOT / "assets" / "cities"


class ClassicCityMapTests(unittest.TestCase):
    def test_map_layers_keep_original_block_scales(self) -> None:
        city = ClassicCity.load(CITY_ASSETS / "scenario_dullsville.cty")

        for layer in (city.maps.population, city.maps.traffic, city.maps.pollution, city.maps.land_value, city.maps.crime):
            self.assertEqual((len(layer[0]), len(layer)), (MAP2_WIDTH, MAP2_HEIGHT))
        self.assertEqual((len(city.maps.terrain[0]), len(city.maps.terrain)), (MAP4_WIDTH, MAP4_HEIGHT))
        self.assertEqual((len(city.maps.commercial_rate[0]), len(city.maps.commercial_rate)), (MAP8_WIDTH, MAP8_HEIGHT))
        self.assertEqual((MAP_WIDTH, MAP_HEIGHT), (120, 100))

    def test_pollution_land_value_terrain_and_crime_scan(self) -> None:
        city = ClassicCity.load(CITY_ASSETS / "scenario_dullsville.cty")
        city.grid = [[0] * MAP_WIDTH for _ in range(MAP_HEIGHT)]
        city.grid[20][20] = 621
        city.grid[20][21] = 21

        city.maps.pollution_terrain_land_value_scan(city)
        city.maps.crime_scan()

        self.assertGreater(city.maps.pollution[10][10], 0)
        self.assertGreater(city.maps.land_value[10][10], 0)
        self.assertGreater(city.maps.terrain[5][5], 0)
        self.assertGreater(city.maps.crime[10][10], 0)

    def test_population_scan_smooths_center_population_and_updates_city_center(self) -> None:
        city = ClassicCity.load(CITY_ASSETS / "scenario_dullsville.cty")
        city.grid = [[0] * MAP_WIDTH for _ in range(MAP_HEIGHT)]
        city.grid[50][60] = 292 | ZONE_BIT

        city.maps.population_density_scan(city)

        self.assertEqual(city.maps.city_center, (60, 50))
        self.assertGreater(city.maps.population[25][30], 0)
        self.assertLessEqual(city.maps.population[25][30], 255)

    def test_simulation_phases_recompute_pollution_crime_and_density_maps(self) -> None:
        city = ClassicCity.load(CITY_ASSETS / "scenario_dullsville.cty")
        city.grid = [[0] * MAP_WIDTH for _ in range(MAP_HEIGHT)]
        city.grid[50][60] = 292 | ZONE_BIT
        city.grid[50][61] = 621
        city.maps.initialize(city)
        city.phase = 12

        city.advance_tick()
        self.assertGreater(city.maps.pollution[25][30], 0)
        city.advance_tick()
        self.assertEqual(len(city.maps.crime), MAP2_HEIGHT)
        city.advance_tick()
        self.assertGreater(city.maps.population[25][30], 0)

    def test_traffic_density_decays_on_phase_ten(self) -> None:
        city = ClassicCity.load(CITY_ASSETS / "scenario_dullsville.cty")
        city.maps.traffic[0][:3] = [200, 220, 24]
        city.phase = 10

        city.advance_tick()

        self.assertEqual(city.maps.traffic[0][:3], [176, 186, 0])


if __name__ == "__main__":
    unittest.main()