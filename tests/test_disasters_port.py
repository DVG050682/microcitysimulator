"""Tests for the disaster and monster behaviour ported from the C++ engine."""
import unittest

from mysimcity.classic_city import DIRT, MAP_HEIGHT, MAP_WIDTH, ClassicCity
from mysimcity.classic_sprites import MONSTER, ClassicSpriteManager


def _blank_city(seed: int = 1) -> ClassicCity:
    city = ClassicCity.generate_new(seed=seed)
    for row in city.grid:
        row[:] = [DIRT] * MAP_WIDTH
    return city


class GetDirTests(unittest.TestCase):
    def test_matches_c_getdir_buckets(self) -> None:
        manager = ClassicSpriteManager()
        # Expected values worked out by hand from Micropolis::getDir (sprite.cpp).
        cases = {
            (100, 0): 4,      # due east
            (0, -100): 1,     # due north, dispX*2 < dispY bumps the bucket
            (-100, -100): 8,  # north-west diagonal
            (-10, -100): 1,   # mostly north with a little west
        }
        for (dx, dy), expected in cases.items():
            direction, _ = manager._get_dir(0, 0, dx, dy)
            self.assertEqual(direction, expected, (dx, dy))

    def test_abs_distance_is_manhattan(self) -> None:
        _, distance = ClassicSpriteManager()._get_dir(10, 20, 13, 4)
        self.assertEqual(distance, 3 + 16)


class MonsterTests(unittest.TestCase):
    def test_monster_can_stand_still_in_frames_13_to_16(self) -> None:
        city = _blank_city()
        city.sprites.generate_monster(city, 50, 40)
        monster = next(s for s in city.sprites.sprites if s.kind == MONSTER)
        monster.frame = 13
        monster.dest_x, monster.dest_y = 60 * 16.0, 50 * 16.0
        city.sprites.step(city)
        # Standing frames must not kill the monster (the old port set frame 0 here).
        self.assertIn(monster.frame, range(1, 17))
        self.assertGreater(monster.frame, 0)

    def test_new_monster_is_not_killed_on_its_first_step(self) -> None:
        city = _blank_city()
        # A single north-south river at x=10; land everywhere else.
        for y in range(MAP_HEIGHT):
            city.grid[y][10] = 2  # RIVER
        for seed in range(20):
            city.random.seed(seed)
            city.sprites.sprites.clear()
            city.sprites.generate_monster(city)
            monster = city.sprites.sprites[-1]
            city.sprites.step(city)
            self.assertGreater(monster.frame, 0, f"seed {seed} died on first step")

    def test_spawn_is_on_land_near_river_and_its_first_check_is_not_water(self) -> None:
        city = _blank_city()
        # Two river columns. A monster starts on dirt or trees near a river, and its
        # first-step check tile (x+5, y+1) must not be water (C++ makeMonster @todo).
        for y in range(MAP_HEIGHT):
            city.grid[y][10] = 2
        for y in range(0, 30):
            city.grid[y][15] = 2
        for seed in range(10):
            city.random.seed(seed)
            city.sprites.sprites.clear()
            city.sprites.generate_monster(city)
            monster = city.sprites.sprites[-1]
            tx, ty = int((monster.x - 48) // 16), int(monster.y // 16)
            self.assertEqual(city.tile_id(city.grid[ty][tx]), 0, f"seed {seed} not on dirt")
            self.assertNotEqual(city.tile_id(city.grid[ty + 1][tx + 5]), 2, f"seed {seed}")
            self.assertTrue(
                any(city.tile_id(city.grid[ty + dy][tx + dx]) == 2
                    for dx in range(-3, 4) for dy in range(-3, 4)
                    if 0 <= ty + dy < MAP_HEIGHT and 0 <= tx + dx < MAP_WIDTH),
                f"seed {seed} not near river",
            )


class DisasterDispatchTests(unittest.TestCase):
    def test_monster_disaster_eventually_fires_when_polluted(self) -> None:
        city = _blank_city()
        for y in range(MAP_HEIGHT):
            city.grid[y][10] = 2
        city.game_level = 2  # harshest level: DISASTER_CHANCE = 60
        city.maps.pollution_average = 100
        city.random.seed(3)
        for _ in range(20000):
            city._do_disasters()
            if any(s.kind == MONSTER for s in city.sprites.sprites):
                break
        self.assertTrue(any(s.kind == MONSTER for s in city.sprites.sprites))

    def test_no_monster_when_clean(self) -> None:
        city = _blank_city()
        city.game_level = 2
        city.maps.pollution_average = 10
        city.random.seed(3)
        for _ in range(20000):
            city._do_disasters()
        self.assertFalse(any(s.kind == MONSTER for s in city.sprites.sprites))

    def test_disasters_can_be_disabled(self) -> None:
        city = _blank_city()
        city.enable_disasters = False
        city.game_level = 2
        city.maps.pollution_average = 100
        city.random.seed(3)
        for _ in range(5000):
            city._do_disasters()
        self.assertEqual(city.sprites.sprites, [])
        self.assertEqual(city.pending_messages, [])

    def test_advance_tick_runs_disasters_in_phase_15(self) -> None:
        city = _blank_city()
        city.game_level = 2
        city.maps.pollution_average = 100
        city.random.seed(3)
        calls: list[int] = []
        original = city._do_disasters
        city._do_disasters = lambda: (calls.append(1), original())
        for _ in range(16 * 3):
            city.advance_tick()
        self.assertEqual(len(calls), 3)


class FloodTests(unittest.TestCase):
    def test_flood_dries_out_when_flood_count_is_zero(self) -> None:
        city = _blank_city()
        city.grid[50][50] = 48  # FLOOD tile
        city.flood_count = 0
        city.random.seed(11)
        for _ in range(2000):
            if city.grid[50][50] == DIRT:
                break
            city._do_flood(50, 50)
        self.assertEqual(city.grid[50][50], DIRT)

    def test_active_flood_spreads_to_dirt(self) -> None:
        city = _blank_city()
        city.grid[50][50] = 48
        city.flood_count = 30
        city.random.seed(5)
        for _ in range(200):
            city._do_flood(50, 50)
        spread = [
            (x, y) for y in range(49, 52) for x in range(49, 52)
            if (x, y) != (50, 50) and city.tile_id(city.grid[y][x]) in (48, 49)
        ]
        self.assertTrue(spread)


if __name__ == "__main__":
    unittest.main()
