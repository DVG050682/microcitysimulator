from pathlib import Path
import tempfile
import unittest

from mysimcity.core import City, TileKind
from mysimcity.persistence import load_city, save_city


class PersistenceTests(unittest.TestCase):
    def test_save_and_load_round_trip_city_state(self) -> None:
        city = City(seed=1)
        city.place(TileKind.RESIDENTIAL, 12, 12)
        city.tile_at(12, 12).population = 4
        city.month = 8
        city.year = 1924
        city.tax_rate = 9

        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "city.json"
            save_city(city, path)
            restored = load_city(path)

        self.assertEqual(restored.funds, city.funds)
        self.assertEqual((restored.month, restored.year), (8, 1924))
        self.assertEqual(restored.tax_rate, 9)
        self.assertEqual(restored.tile_at(12, 12).kind, TileKind.RESIDENTIAL)
        self.assertEqual(restored.tile_at(12, 12).population, 4)


if __name__ == "__main__":
    unittest.main()