import unittest

from mysimcity.core import City, TileKind


class CityCoreTests(unittest.TestCase):
    def test_building_a_zone_charges_once_for_its_footprint(self) -> None:
        city = City(seed=1)
        initial_funds = city.funds

        built, message = city.place(TileKind.RESIDENTIAL, 12, 12)

        self.assertTrue(built, message)
        self.assertEqual(city.funds, initial_funds - 100)
        self.assertEqual(city.zone_counts[TileKind.RESIDENTIAL], 9)

    def test_unpowered_zone_does_not_grow(self) -> None:
        city = City(seed=1)
        city.place(TileKind.RESIDENTIAL, 12, 12)
        city.place(TileKind.ROAD, 11, 13)

        for _ in range(24):
            city.step()

        self.assertEqual(city.population, 0)

    def test_powered_roadside_zone_grows(self) -> None:
        city = City(seed=1)
        self.assertTrue(city.place(TileKind.COAL, 4, 4)[0])
        city.place(TileKind.WIRE, 8, 5)
        city.place(TileKind.WIRE, 9, 5)
        city.place(TileKind.WIRE, 10, 5)
        city.place(TileKind.WIRE, 11, 5)
        city.place(TileKind.WIRE, 12, 5)
        city.place(TileKind.RESIDENTIAL, 12, 6)
        city.place(TileKind.ROAD, 11, 6)

        for _ in range(120):
            city.step()

        self.assertGreater(city.population, 0)
        self.assertGreater(city.powered_tiles, 0)

    def test_insufficient_funds_does_not_modify_the_map(self) -> None:
        city = City(funds=50)

        built, message = city.place(TileKind.RESIDENTIAL, 12, 12)

        self.assertFalse(built)
        self.assertEqual(city.funds, 50)
        self.assertEqual(city.zone_counts[TileKind.RESIDENTIAL], 0)

    def test_yearly_tax_advances_the_calendar(self) -> None:
        city = City(funds=0)
        city.step()
        self.assertEqual((city.month, city.year), (2, 1900))
        for _ in range(11):
            city.step()
        self.assertEqual((city.month, city.year), (1, 1901))


if __name__ == "__main__":
    unittest.main()