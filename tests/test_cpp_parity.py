"""Behaviour ported from the C++ engine: simulate.cpp, message.cpp, sprite.cpp, tool.cpp, generate.cpp."""
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from mysimcity.classic_city import (
    ANIMATION_BIT, BULLDOZE_BIT, BURN_BIT, CHANNEL, CONDUCTIVE_BIT, DIRT, FOUNTAIN, MAP_HEIGHT,
    MAP_WIDTH, POWER_BIT, RIVER, ZONE_BIT, CityTool, ClassicCity,
)
from mysimcity.classic_generate import generate_map
from mysimcity.classic_messages import check_growth, send_advice
from mysimcity.classic_sprites import COPTER, MONSTER, PLANE, SHIP, TRAIN, ClassicSprite

CITIES = Path(__file__).resolve().parents[1] / "assets" / "cities"
ROAD = 66 | BURN_BIT | BULLDOZE_BIT


def empty_city() -> ClassicCity:
    city = ClassicCity.generate_new(seed=1)
    city.grid = [[DIRT] * MAP_WIDTH for _ in range(MAP_HEIGHT)]
    city.funds = 100_000
    return city


class RandomTests(unittest.TestCase):
    def test_get_random_includes_its_limit(self) -> None:
        city = empty_city()
        self.assertEqual({city.get_random(4) for _ in range(300)}, {0, 1, 2, 3, 4})


class TerrainTests(unittest.TestCase):
    def test_maps_have_shores_woods_and_a_channel_that_reaches_the_edge(self) -> None:
        for seed in range(6):
            with self.subTest(seed=seed):
                grid = generate_map(MAP_WIDTH, MAP_HEIGHT, seed)
                tiles = {value & 0x3FF for row in grid for value in row}
                self.assertNotIn(3, tiles)  # every raw shore tile has got its drawing
                self.assertTrue(tiles & set(range(5, 21)))
                self.assertTrue(tiles & set(range(21, 40)))
                self.assertIn(CHANNEL, tiles)

    def test_level_sets_the_starting_funds(self) -> None:
        self.assertEqual([ClassicCity.generate_new(1, level=n).funds for n in range(3)], [20_000, 10_000, 5_000])


class RoadTests(unittest.TestCase):
    def test_cars_follow_the_traffic_and_leave_when_it_ends(self) -> None:
        city = empty_city()
        city.grid[20][20] = ROAD
        for traffic, tile in ((0, 66), (100, 82), (240, 146), (0, 66)):
            city.maps.traffic[10][10] = traffic
            city._do_road(20, 20, city.grid[20][20])
            self.assertEqual(city.tile_id(city.grid[20][20]), tile)
            self.assertEqual(bool(city.grid[20][20] & ANIMATION_BIT), tile != 66)

    def test_roads_and_rails_only_wear_out_without_funds(self) -> None:
        for effect, survives in ((32, True), (0, False)):
            city = empty_city()
            city.road_effect = effect
            city.grid[20][20], city.grid[30][20] = ROAD, 226 | BURN_BIT | BULLDOZE_BIT
            with patch.object(city.random, "randrange", side_effect=lambda n: 0 if n == 512 else n - 1):
                city._do_road(20, 20, city.grid[20][20])
                city._do_rail(20, 30, city.grid[30][20])
            self.assertEqual(city.tile_id(city.grid[20][20]) == 66, survives)
            self.assertEqual(city.tile_id(city.grid[30][20]) == 226, survives)

    def test_drawbridge_opens_for_a_ship_and_closes_afterwards(self) -> None:
        city = empty_city()
        for y in range(30, 41):
            city.grid[y] = [CHANNEL] * MAP_WIDTH
        for y in range(28, 43):
            city.grid[y][50] = (65 if 30 <= y < 41 else 67 | BURN_BIT) | BULLDOZE_BIT
        before = [row[50] for row in city.grid]
        city.sprites.sprites.append(ClassicSprite(SHIP, 45 * 16, 35 * 16, 3))

        city._do_road(50, 35, city.grid[35][50])
        self.assertEqual(city.tile_id(city.grid[35][50]), 95)
        self.assertEqual(city.grid[34][50], RIVER)

        city.sprites.reset()
        with patch.object(city.random, "randrange", return_value=0):
            city._do_road(50, 35, city.grid[35][50])
        self.assertEqual([row[50] for row in city.grid], before)

    def test_tools_work_on_a_road_with_traffic(self) -> None:
        city = empty_city()
        busy = 146 | BURN_BIT | BULLDOZE_BIT | ANIMATION_BIT
        city.grid[20][20] = city.grid[30][20] = busy
        self.assertTrue(city.place_tool(CityTool.WIRE, 20, 20).success)
        self.assertEqual(city.tile_id(city.grid[20][20]), 77)
        self.assertTrue(city.place_tool(CityTool.RAIL, 20, 30).success)
        self.assertEqual(city.tile_id(city.grid[30][20]), 238)


class ToolTests(unittest.TestCase):
    def test_shore_and_power_lines_give_way_to_a_building(self) -> None:
        city = empty_city()
        city.grid[19][19] = 9 | BULLDOZE_BIT
        city.grid[21][21] = 210 | CONDUCTIVE_BIT | BURN_BIT | BULLDOZE_BIT
        self.assertEqual(city.place_tool(CityTool.RESIDENTIAL, 20, 20).cost, 102)

    def test_auto_bulldoze_can_be_turned_off(self) -> None:
        city = empty_city()
        city.auto_bulldoze = False
        city.grid[20][20] = 37 | BURN_BIT | BULLDOZE_BIT
        self.assertFalse(city.place_tool(CityTool.RESIDENTIAL, 20, 20).success)
        self.assertFalse(city.place_tool(CityTool.ROAD, 20, 20).success)

    def test_bulldozed_shore_becomes_land_and_a_bridge_water(self) -> None:
        city = empty_city()
        city.grid[20][20] = 9 | BULLDOZE_BIT
        city.grid[20][30] = 64 | BULLDOZE_BIT
        city.place_tool(CityTool.BULLDOZER, 20, 20)
        city.place_tool(CityTool.BULLDOZER, 30, 20)
        self.assertEqual((city.grid[20][20], city.grid[20][30]), (DIRT, RIVER))

    def test_a_power_line_is_drawn_joined_to_a_new_building(self) -> None:
        city = empty_city()
        city.place_tool(CityTool.WIRE, 20, 17)
        city.place_tool(CityTool.WIRE, 21, 17)
        city.place_tool(CityTool.RESIDENTIAL, 20, 19)
        self.assertNotEqual(city.tile_id(city.grid[17][20]), 210)

    def test_one_park_in_five_is_a_fountain(self) -> None:
        city = empty_city()
        with patch.object(city.random, "randrange", return_value=4):
            city.place_tool(CityTool.PARK, 20, 20)
        self.assertEqual(city.tile_id(city.grid[20][20]), FOUNTAIN)
        self.assertTrue(city.grid[20][20] & ANIMATION_BIT)

    def test_query_rates_the_place(self) -> None:
        city = empty_city()
        city.grid[20][20] = 244 | ZONE_BIT
        city.maps.land_value[10][10] = 100
        city.maps.crime[10][10] = 200
        city.maps.rate_add(20, 20, 150)
        self.assertIn("Residential", city.query(20, 20).message)
        self.assertEqual(dict(city.zone_status(20, 20)), {
            "Density": "Low", "Value": "Middle Class", "Crime": "Dangerous",
            "Pollution": "None", "Growth": "Fast Growth",
        })


class CycleTests(unittest.TestCase):
    def test_station_cover_does_not_pile_up_and_growth_rate_fades(self) -> None:
        city = empty_city()
        city.grid[20][20] = 774 | ZONE_BIT | BURN_BIT | CONDUCTIVE_BIT
        city.maps.rate_add(80, 80, 100)
        peaks = []
        for _ in range(10):
            for _ in range(16):
                city.advance_tick()
            peaks.append(max(map(max, city.maps.police_coverage)))
        self.assertGreater(peaks[0], 0)
        self.assertEqual(len(set(peaks)), 1)
        self.assertEqual(city.maps.rate_get(80, 80), 98)  # one step every five cycles

    def test_a_loaded_city_is_evaluated_in_its_first_cycle(self) -> None:
        city = ClassicCity.load(CITIES / "scenario_dullsville.cty")
        for _ in range(16):
            city.advance_tick()
        self.assertGreater(city.city_pop, 0)

    def test_level_and_score_survive_saving(self) -> None:
        city = ClassicCity.generate_new(1, level=2)
        city.city_score, city.crime_ramp = 321, 45
        with tempfile.TemporaryDirectory() as folder:
            city.save(Path(folder) / "city.cty")
            loaded = ClassicCity.load(Path(folder) / "city.cty")
        self.assertEqual((loaded.game_level, loaded.city_score, loaded.crime_ramp), (2, 321, 45))


class MessageTests(unittest.TestCase):
    def test_advice_comes_in_its_turn(self) -> None:
        city = empty_city()
        city.zone_counts = {"residential": 20, "commercial": 0, "industrial": 0}
        city.tax_rate = 15
        for turn, message in ((5, "More commercial zones needed."), (14, "More roads required."),
                              (22, "Build a Power Plant."), (51, "Citizens upset. The tax rate is too high.")):
            city.city_time = turn
            city.pending_messages.clear()
            send_advice(city)
            self.assertEqual(city.pending_messages, [message])

    def test_growth_is_announced_once(self) -> None:
        city = empty_city()
        city.city_time = 4
        for residents in (50, 200, 90, 200):  # 1,000 / 4,000 / 1,800 / 4,000 people
            city._census_work["residential"] = residents
            check_growth(city)
        self.assertEqual(city.pending_messages, ["Population has reached 2,000."])


class SpriteTests(unittest.TestCase):
    def test_plane_and_helicopter_crash_only_with_disasters_on(self) -> None:
        for disasters in (False, True):
            city = empty_city()
            city.enable_disasters = disasters
            city.sprites.sprites += [
                ClassicSprite(PLANE, 800, 800, 3, dest_x=1500, dest_y=800),
                ClassicSprite(COPTER, 810, 830, 3, dest_x=1500, dest_y=830, count=100),
            ]
            city.sprites.step(city)
            self.assertEqual("A plane has crashed!" in city.pending_messages, disasters)
            self.assertEqual("A helicopter crashed!" in city.pending_messages, disasters)

    def test_helicopter_reports_heavy_traffic(self) -> None:
        city = empty_city()
        city.maps.traffic = [[240] * len(row) for row in city.maps.traffic]
        city.sprites.generate_copter(city, 50, 50)
        for _ in range(100):
            city.sprites.step(city)
        self.assertEqual(city.pending_messages, ["Heavy traffic reported."])
        self.assertIn("HeavyTraffic", city.pending_sounds)

    def test_ship_without_water_is_wrecked(self) -> None:
        city = empty_city()
        city.sprites.sprites.append(ClassicSprite(SHIP, 800, 800, 3, 10, new_direction=3, count=1))
        city.sprites.step(city)
        self.assertIn("Shipwreck reported!", city.pending_messages)

    def test_train_follows_a_curve(self) -> None:
        city = empty_city()
        for x in range(40, 50):
            city.place_tool(CityTool.RAIL, x, 50)
        for y in range(51, 60):
            city.place_tool(CityTool.RAIL, 49, y)
        city.sprites.generate_train(40, 50, city)
        train, frames = city.sprites.sprites[0], set()
        for _ in range(60):
            city.sprites.step(city)
            frames.add(train.frame)
        self.assertEqual(train.kind, TRAIN)
        self.assertTrue({1, 2, 3} <= frames, frames)

    def test_monster_from_the_north_west_walks_south_east(self) -> None:
        city = empty_city()
        monster = city.sprites.generate_monster(city, 10, 10)
        self.assertEqual((monster.kind, monster.frame), (MONSTER, 4))

    def test_every_sound_used_has_a_file(self) -> None:
        folder = CITIES.parent / "sounds"
        for name in ("ExplosionHigh", "ExplosionLow", "FogHornLow", "HeavyTraffic", "HonkHonkHigh",
                     "HonkHonkLow", "HonkHonkMed", "Monster", "Siren"):
            self.assertTrue((folder / f"{name}.mp3").exists(), name)


class PowerFlagTests(unittest.TestCase):
    def test_zones_are_counted_once_a_cycle(self) -> None:
        city = empty_city()
        city.grid[20][20] = 244 | ZONE_BIT | CONDUCTIVE_BIT | POWER_BIT
        for _ in range(16):
            city.advance_tick()
        self.assertEqual((city.powered_zone_count, city.unpowered_zone_count), (0, 1))


if __name__ == "__main__":
    unittest.main()
