"""Bulldozing leftover building pieces, and zones that touch each other."""
import unittest

from mysimcity.classic_city import DIRT, ZONE_BIT, CityTool, ClassicCity


def empty_city() -> ClassicCity:
    city = ClassicCity.generate_new(seed=1)
    city.grid = [[DIRT] * len(row) for row in city.grid]
    city.funds = 100_000
    return city


def place(city: ClassicCity, tool: CityTool, x: int, y: int) -> None:
    result = city.place_tool(tool, x, y)
    assert result.success, result.message


def built(city: ClassicCity) -> set[tuple[int, int]]:
    """Positions still holding a building tile (not ground, rubble or explosion debris)."""
    return {
        (x, y)
        for y, row in enumerate(city.grid)
        for x, value in enumerate(row)
        if city._bulldoze_group(city.tile_id(value)) is not None
    }


def block(x: int, y: int, size: int = 3) -> set[tuple[int, int]]:
    return {(xx, yy) for xx in range(x - 1, x + size - 1) for yy in range(y - 1, y + size - 1)}


class BulldozeFragmentTests(unittest.TestCase):
    def test_loose_pieces_of_any_building_can_be_cleared(self) -> None:
        # Industry, its smoke, houses, shops, coal, airport, stadium, police, fire, radar, church.
        for tile in (612, 625, 660, 884, 250, 300, 440, 751, 916, 717, 785, 770, 761, 832, 960):
            with self.subTest(tile=tile):
                city = empty_city()
                city.grid[50][50] = tile | 0x6000
                city.grid[50][51] = 66 | 0x3000  # a road beside it must survive

                result = city.place_tool(CityTool.BULLDOZER, 50, 50)

                self.assertTrue(result.success, result.message)
                self.assertEqual(city.tile_id(city.tile(50, 50)), DIRT)
                self.assertTrue(city._is_road(city.tile_id(city.tile(51, 50))))
                self.assertEqual(city.funds, 99_999)

    def test_piece_beside_a_working_zone_leaves_the_zone_alone(self) -> None:
        for dx in (-2, 2):
            with self.subTest(dx=dx):
                city = empty_city()
                place(city, CityTool.INDUSTRIAL, 50, 50)
                city.grid[50][50 + dx] = 620 | 0x6000

                self.assertTrue(city.place_tool(CityTool.BULLDOZER, 50 + dx, 50).success)

                self.assertEqual(built(city), block(50, 50))
                self.assertTrue(city.tile(50, 50) & ZONE_BIT)

    def test_only_the_clicked_zone_goes_when_equal_zones_touch(self) -> None:
        for clicked in sorted(block(53, 50)):
            with self.subTest(clicked=clicked):
                city = empty_city()
                for x in (50, 53, 56):
                    place(city, CityTool.INDUSTRIAL, x, 50)

                self.assertTrue(city.place_tool(CityTool.BULLDOZER, *clicked).success)

                self.assertEqual(built(city), block(50, 50) | block(56, 50))

    def test_smoke_of_a_working_factory_demolishes_the_whole_factory(self) -> None:
        city = empty_city()
        place(city, CityTool.INDUSTRIAL, 50, 50)
        city.grid[49][49] = 884 | 0x6800

        self.assertTrue(city.place_tool(CityTool.BULLDOZER, 49, 49).success)

        self.assertEqual(built(city), set())

    def test_water_fire_and_radiation_still_resist(self) -> None:
        for tile in (2, 4, 52, 56, 828, 948):
            with self.subTest(tile=tile):
                city = empty_city()
                city.grid[50][50] = tile
                self.assertFalse(city.place_tool(CityTool.BULLDOZER, 50, 50).success)


if __name__ == "__main__":
    unittest.main()
