"""Building over vegetation and rubble without the bulldozer (C tally / connectTile)."""
import unittest

from mysimcity.classic_city import DIRT, TOOL_SPECS, CityTool, ClassicCity

VEGETATION = (21, 37, 43)
RUBBLE = (44, 45, 46, 47)
DEBRIS = (860, 867)
NETWORKS = (CityTool.ROAD, CityTool.RAIL, CityTool.WIRE)
BUILDINGS = [
    tool for tool, spec in TOOL_SPECS.items()
    if spec.base_tile is not None and tool not in (*NETWORKS, CityTool.PARK, CityTool.BULLDOZER, CityTool.QUERY)
]


CITY = ClassicCity.generate_new(seed=1)  # shared: every use starts from a new grid and funds


def city_filled_with(tile: int) -> ClassicCity:
    city = CITY
    city.grid = [[tile] * len(row) for row in city.grid]
    city.funds = 100_000
    return city


class AutoBulldozeTests(unittest.TestCase):
    def test_buildings_and_networks_clear_the_ground_for_one_dollar_a_tile(self) -> None:
        self.assertIn(CityTool.RESIDENTIAL, BUILDINGS)
        for tile in (DIRT, *VEGETATION, *RUBBLE, *DEBRIS):
            for tool in (*NETWORKS, *BUILDINGS):
                with self.subTest(tile=tile, tool=tool):
                    city = city_filled_with(tile)
                    spec = TOOL_SPECS[tool]
                    tiles = 1 if tool in NETWORKS else spec.size ** 2

                    result = city.place_tool(tool, 50, 50)

                    expected = spec.cost + (0 if tile == DIRT else tiles)
                    self.assertTrue(result.success, result.message)
                    self.assertEqual((result.cost, city.funds), (expected, 100_000 - expected))
                    self.assertNotEqual(city.tile_id(city.tile(50, 50)), tile)

    def test_fire_flood_radiation_and_water_still_block_zones(self) -> None:
        for tile in (2, 48, 52, 56):
            with self.subTest(tile=tile):
                city = city_filled_with(tile)
                self.assertFalse(city.place_tool(CityTool.RESIDENTIAL, 50, 50).success)
                self.assertEqual(city.funds, 100_000)

    def test_clearing_cost_is_part_of_the_funds_check(self) -> None:
        city = city_filled_with(44)
        city.funds = TOOL_SPECS[CityTool.RESIDENTIAL].cost + 8  # nine tiles to clear
        self.assertFalse(city.place_tool(CityTool.RESIDENTIAL, 50, 50).success)
        self.assertEqual(city.tile_id(city.tile(50, 50)), 44)


if __name__ == "__main__":
    unittest.main()
