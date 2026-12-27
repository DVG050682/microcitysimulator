from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from mysimcity.classic_city import (
    ANIMATION_BIT,
    BUILDING_BIT,
    BULLDOZE_BIT,
    BURN_BIT,
    CLASSIC_CITY_BYTES,
    CLASSIC_CITY_MOP_BYTES,
    CONDUCTIVE_BIT,
    MAP_HEIGHT,
    MAP_WIDTH,
    POWER_BIT,
    TILE_MASK,
    ZONE_BIT,
    CityTool,
    ClassicCity,
)


PROJECT_ROOT = Path(__file__).resolve().parents[1]
CITY_ASSETS = PROJECT_ROOT / "assets" / "cities"


class ScriptedRandom:
    def __init__(self, signed_roll: int, rnd16: int = 0) -> None:
        self.signed_roll = signed_roll
        self.rnd16 = rnd16

    def randrange(self, start: int, stop: int | None = None) -> int:
        if stop is None and start == 8:
            return 0
        if stop is None and start in (6, 36):  # C getRandom(5) and getRandom(35)
            return start - 1
        if stop is None and start == 3:  # C getRandom(2)
            return 0
        if stop is None and start == 65_536:
            # C getRandom16(): a zone grows only when the low three bits are zero.
            return self.rnd16
        if start == -32_768 and stop == 32_768:
            return self.signed_roll
        raise AssertionError(f"Unexpected random range: {start}, {stop}")


class ClassicCityTests(unittest.TestCase):
    def test_classic_train_moves_over_rail(self) -> None:
        from mysimcity.classic_sprites import TRAIN

        city = ClassicCity.generate_new(seed=1234)
        city.grid = [[0] * MAP_WIDTH for _ in range(MAP_HEIGHT)]
        city.grid[20][20] = 226
        city.grid[20][21] = 226
        city.grid[20][22] = 226
        city.sprites.generate_train(20, 20, city)
        original_x = city.sprites.sprites[0].x

        for _ in range(5):
            city.sprites.step(city)

        train = city.sprites.sprites[0]
        self.assertEqual(train.kind, TRAIN)
        self.assertGreater(train.x, original_x)
        self.assertEqual(train.y, 20 * 16 + 6)

    def test_rail_tool_uses_land_tracks_and_builds_connected_water_bridges(self) -> None:
        city = ClassicCity.generate_new(seed=1234)
        city.grid = [[0] * MAP_WIDTH for _ in range(MAP_HEIGHT)]
        city.funds = 1_000
        city.grid[20][11] = 4
        city.grid[20][12] = 4

        land_start = city.place_tool(CityTool.RAIL, 10, 20)
        bridge_one = city.place_tool(CityTool.RAIL, 11, 20)
        bridge_two = city.place_tool(CityTool.RAIL, 12, 20)
        land_end = city.place_tool(CityTool.RAIL, 13, 20)

        self.assertTrue(land_start.success)
        self.assertTrue(bridge_one.success)
        self.assertTrue(bridge_two.success)
        self.assertTrue(land_end.success)
        self.assertEqual(city.tile_id(city.tile(10, 20)), 226)
        self.assertEqual(city.tile_id(city.tile(11, 20)), 224)
        self.assertEqual(city.tile_id(city.tile(12, 20)), 224)
        self.assertEqual(city.tile_id(city.tile(13, 20)), 226)
        self.assertEqual((land_start.cost, bridge_one.cost, bridge_two.cost, land_end.cost), (20, 100, 100, 20))

    def test_rail_bridge_cannot_be_started_without_connected_track(self) -> None:
        city = ClassicCity.generate_new(seed=1234)
        city.grid = [[0] * MAP_WIDTH for _ in range(MAP_HEIGHT)]
        city.grid[20][20] = 4
        funds = city.funds

        result = city.place_tool(CityTool.RAIL, 20, 20)

        self.assertFalse(result.success)
        self.assertEqual(city.funds, funds)
        self.assertEqual(city.tile_id(city.tile(20, 20)), 4)

    def test_rail_crosses_horizontal_road_but_road_cannot_replace_the_crossing(self) -> None:
        city = ClassicCity.generate_new(seed=1234)
        city.grid = [[0] * MAP_WIDTH for _ in range(MAP_HEIGHT)]
        city.funds = 1_000
        for x in range(10, 13):
            self.assertTrue(city.place_tool(CityTool.ROAD, x, 20).success)

        crossing = city.place_tool(CityTool.RAIL, 11, 20)
        road_over_track = city.place_tool(CityTool.ROAD, 11, 20)

        self.assertTrue(crossing.success)
        self.assertEqual(city.tile_id(city.tile(11, 20)), 238)
        self.assertFalse(road_over_track.success)
        self.assertEqual(city.tile_id(city.tile(10, 20)), 66)
        self.assertEqual(city.tile_id(city.tile(12, 20)), 66)

    def test_rail_on_horizontal_road_preserves_road_orientation(self) -> None:
        city = ClassicCity.generate_new(seed=1234)
        city.grid = [[0] * MAP_WIDTH for _ in range(MAP_HEIGHT)]
        city.funds = 1_000
        for x in range(19, 22):
            self.assertTrue(city.place_tool(CityTool.ROAD, x, 11).success)
        for y in (10, 12):
            self.assertTrue(city.place_tool(CityTool.RAIL, 20, y).success)

        crossing = city.place_tool(CityTool.RAIL, 20, 11)

        self.assertTrue(crossing.success)
        self.assertEqual(city.tile_id(city.tile(20, 11)), 238)
        self.assertEqual(city.tile_id(city.tile(19, 11)), 66)
        self.assertEqual(city.tile_id(city.tile(21, 11)), 66)
        self.assertEqual(city.tile_id(city.tile(20, 10)), 227)
        self.assertEqual(city.tile_id(city.tile(20, 12)), 227)

    def test_road_over_existing_rail_creates_combined_crossing(self) -> None:
        city = ClassicCity.generate_new(seed=1234)
        city.grid = [[0] * MAP_WIDTH for _ in range(MAP_HEIGHT)]
        city.funds = 1_000
        self.assertTrue(city.place_tool(CityTool.RAIL, 20, 20).success)
        funds = city.funds

        result = city.place_tool(CityTool.ROAD, 20, 20)

        self.assertTrue(result.success)
        self.assertEqual(city.tile_id(city.tile(20, 20)), 237)
        self.assertEqual(city.funds, funds - 10)

    def test_road_crosses_horizontal_rail_and_keeps_both_networks_connected(self) -> None:
        city = ClassicCity.generate_new(seed=1234)
        city.grid = [[0] * MAP_WIDTH for _ in range(MAP_HEIGHT)]
        city.funds = 1_000
        for y in (19, 20, 21):
            self.assertTrue(city.place_tool(CityTool.ROAD, 11, y).success)
        for x in (10, 12):
            self.assertTrue(city.place_tool(CityTool.RAIL, x, 20).success)

        crossing = city.place_tool(CityTool.RAIL, 11, 20)

        self.assertTrue(crossing.success)
        self.assertEqual(city.tile_id(city.tile(11, 20)), 237)
        self.assertEqual(city.tile_id(city.tile(10, 20)), 226)
        self.assertEqual(city.tile_id(city.tile(12, 20)), 226)
        self.assertEqual(city.tile_id(city.tile(11, 19)), 67)
        self.assertEqual(city.tile_id(city.tile(11, 21)), 67)

    def test_road_crosses_vertical_rail_with_horizontal_road(self) -> None:
        city = ClassicCity.generate_new(seed=1234)
        city.grid = [[0] * MAP_WIDTH for _ in range(MAP_HEIGHT)]
        city.funds = 1_000
        for y in range(10, 13):
            self.assertTrue(city.place_tool(CityTool.RAIL, 20, y).success)

        crossing = city.place_tool(CityTool.ROAD, 20, 11)

        self.assertTrue(crossing.success)
        self.assertEqual(city.tile_id(city.tile(20, 11)), 238)
        self.assertEqual(city.tile_id(city.tile(20, 10)), 227)
        self.assertEqual(city.tile_id(city.tile(20, 12)), 227)

    def test_power_lines_cross_horizontal_and_vertical_rail(self) -> None:
        city = ClassicCity.generate_new(seed=1234)
        city.grid = [[0] * MAP_WIDTH for _ in range(MAP_HEIGHT)]
        city.funds = 1_000
        for x in range(10, 13):
            self.assertTrue(city.place_tool(CityTool.RAIL, x, 20).success)
        for y in range(30, 33):
            self.assertTrue(city.place_tool(CityTool.RAIL, 30, y).success)
        self.assertTrue(city.place_tool(CityTool.WIRE, 11, 19).success)
        self.assertTrue(city.place_tool(CityTool.WIRE, 11, 21).success)
        self.assertTrue(city.place_tool(CityTool.WIRE, 29, 31).success)
        self.assertTrue(city.place_tool(CityTool.WIRE, 31, 31).success)

        horizontal_crossing = city.place_tool(CityTool.WIRE, 11, 20)
        vertical_crossing = city.place_tool(CityTool.WIRE, 30, 31)

        self.assertTrue(horizontal_crossing.success)
        self.assertTrue(vertical_crossing.success)
        self.assertEqual(city.tile_id(city.tile(11, 20)), 221)
        self.assertEqual(city.tile_id(city.tile(30, 31)), 222)
        self.assertTrue(city.tile(11, 20) & CONDUCTIVE_BIT)
        self.assertTrue(city.tile(30, 31) & CONDUCTIVE_BIT)
        self.assertEqual(city.tile_id(city.tile(11, 19)), 211)
        self.assertEqual(city.tile_id(city.tile(11, 21)), 211)
        self.assertEqual(city.tile_id(city.tile(29, 31)), 210)
        self.assertEqual(city.tile_id(city.tile(31, 31)), 210)

    def test_power_line_keeps_existing_road_orientation_with_neighboring_wires(self) -> None:
        city = ClassicCity.generate_new(seed=1234)
        city.grid = [[0] * MAP_WIDTH for _ in range(MAP_HEIGHT)]
        city.funds = 1_000
        city.grid[50][50] = 67 | BURN_BIT | BULLDOZE_BIT
        city.grid[49][50] = 211 | CONDUCTIVE_BIT | BULLDOZE_BIT
        city.grid[51][50] = 211 | CONDUCTIVE_BIT | BULLDOZE_BIT
        city.grid[60][60] = 66 | BURN_BIT | BULLDOZE_BIT
        city.grid[60][59] = 210 | CONDUCTIVE_BIT | BULLDOZE_BIT
        city.grid[60][61] = 210 | CONDUCTIVE_BIT | BULLDOZE_BIT

        vertical_result = city.place_tool(CityTool.WIRE, 50, 50)
        horizontal_result = city.place_tool(CityTool.WIRE, 60, 60)

        self.assertTrue(vertical_result.success)
        self.assertTrue(horizontal_result.success)
        self.assertEqual(city.tile_id(city.tile(50, 50)), 78)
        self.assertEqual(city.tile_id(city.tile(60, 60)), 77)

    def test_crossing_rejects_a_road_direction_change(self) -> None:
        city = ClassicCity.generate_new(seed=1234)
        city.grid = [[0] * MAP_WIDTH for _ in range(MAP_HEIGHT)]
        city.grid[40][40] = 226
        city.grid[40][39] = 66
        city.grid[40][41] = 66
        funds = city.funds
        before = [row[:] for row in city.grid]

        result = city.place_tool(CityTool.ROAD, 40, 40)

        self.assertFalse(result.success)
        self.assertEqual(city.grid, before)
        self.assertEqual(city.funds, funds)

    def test_crossing_rejects_a_rail_direction_change(self) -> None:
        city = ClassicCity.generate_new(seed=1234)
        city.grid = [[0] * MAP_WIDTH for _ in range(MAP_HEIGHT)]
        city.grid[40][40] = 66
        city.grid[40][39] = 226
        city.grid[40][41] = 226
        funds = city.funds
        before = [row[:] for row in city.grid]

        result = city.place_tool(CityTool.RAIL, 40, 40)

        self.assertFalse(result.success)
        self.assertEqual(city.grid, before)
        self.assertEqual(city.funds, funds)

    def test_bulldozing_road_over_rail_restores_the_original_rail(self) -> None:
        city = ClassicCity.generate_new(seed=1234)
        city.grid = [[0] * MAP_WIDTH for _ in range(MAP_HEIGHT)]
        city.funds = 1_000
        self.assertTrue(city.place_tool(CityTool.RAIL, 40, 40).success)
        original_rail = city.tile(40, 40)
        self.assertTrue(city.place_tool(CityTool.ROAD, 40, 40).success)
        self.assertEqual(city.tile_id(city.tile(40, 40)), 237)

        result = city.place_tool(CityTool.BULLDOZER, 40, 40)

        self.assertTrue(result.success)
        self.assertEqual(city.tile(40, 40), original_rail)

    def test_bulldozing_rail_over_road_restores_the_original_road(self) -> None:
        city = ClassicCity.generate_new(seed=1234)
        city.grid = [[0] * MAP_WIDTH for _ in range(MAP_HEIGHT)]
        city.funds = 1_000
        self.assertTrue(city.place_tool(CityTool.ROAD, 40, 40).success)
        original_road = city.tile(40, 40)
        self.assertTrue(city.place_tool(CityTool.RAIL, 40, 40).success)
        self.assertEqual(city.tile_id(city.tile(40, 40)), 238)

        result = city.place_tool(CityTool.BULLDOZER, 40, 40)

        self.assertTrue(result.success)
        self.assertEqual(city.tile(40, 40), original_road)

    def test_bulldozing_ordinary_road_clears_its_tile(self) -> None:
        city = ClassicCity.generate_new(seed=1234)
        city.grid = [[0] * MAP_WIDTH for _ in range(MAP_HEIGHT)]
        city.funds = 1_000
        self.assertTrue(city.place_tool(CityTool.ROAD, 40, 40).success)

        result = city.place_tool(CityTool.BULLDOZER, 40, 40)

        self.assertTrue(result.success)
        self.assertEqual(city.tile(40, 40), 0)

    def test_powered_airport_and_port_generate_plane_and_ship(self) -> None:
        from mysimcity.classic_sprites import PLANE, SHIP

        city = ClassicCity.generate_new(seed=1234)
        city.grid = [[0] * MAP_WIDTH for _ in range(MAP_HEIGHT)]
        city.grid[0][4] = 4
        city.grid[20][20] = 224
        city.total_pop = 21
        city.city_time = 1

        with patch.object(city.random, "randrange", return_value=0):
            city._do_special_zone(40, 40, 716 | POWER_BIT)
            city._do_special_zone(60, 60, 698 | POWER_BIT)
            city.sprites.scan_columns(city, 0, MAP_WIDTH)

        kinds = {sprite.kind for sprite in city.sprites.sprites}
        self.assertIn(PLANE, kinds)
        self.assertIn(SHIP, kinds)
        self.assertIn("train", kinds)

        city.sprites.reset()
        with patch.object(city.random, "randrange", side_effect=[1, 0, 0, 0]):
            city._do_special_zone(40, 40, 716 | POWER_BIT)
        self.assertIn("copter", {sprite.kind for sprite in city.sprites.sprites})

    def test_helicopter_and_disaster_sprites_have_native_frames_and_expire(self) -> None:
        from mysimcity.classic_sprites import COPTER, EXPLOSION, MONSTER, TORNADO

        city = ClassicCity.generate_new(seed=1234)
        city.sprites.generate_copter(city, 60, 50)
        city.sprites.generate_monster(city, 50, 40)
        city.sprites.generate_tornado(city)
        city.sprites.generate_explosion(60, 50)

        by_kind = {sprite.kind: sprite for sprite in city.sprites.sprites}
        self.assertEqual(by_kind[COPTER].frame, 5)
        self.assertGreaterEqual(by_kind[MONSTER].frame, 1)
        self.assertEqual(by_kind[TORNADO].frame, 1)
        self.assertEqual(by_kind[EXPLOSION].frame, 1)

        for _ in range(12):
            city.sprites.step(city)
        self.assertNotIn(EXPLOSION, {sprite.kind for sprite in city.sprites.sprites})

    def test_ship_advances_only_along_connected_channel(self) -> None:
        from mysimcity.classic_sprites import SHIP

        city = ClassicCity.generate_new(seed=1234)
        city.grid = [[0] * MAP_WIDTH for _ in range(MAP_HEIGHT)]
        city.grid[30] = [4] * MAP_WIDTH
        city.sprites._make_ship(30, 30, MAP_WIDTH, MAP_HEIGHT)
        start_x = city.sprites.sprites[0].x

        for _ in range(10):
            city.sprites.step(city)

        ship = city.sprites.sprites[0]
        self.assertEqual(ship.kind, SHIP)
        self.assertGreater(ship.x, start_x)
        self.assertEqual(ship.y, 30 * 16)

    def test_load_original_city_keeps_120_by_100_tile_map(self) -> None:
        city = ClassicCity.load_default(CITY_ASSETS)

        self.assertEqual((len(city.grid[0]), len(city.grid)), (MAP_WIDTH, MAP_HEIGHT))
        self.assertGreater(sum(value & TILE_MASK != 0 for row in city.grid for value in row), 100)
        self.assertGreaterEqual(city.funds, 0)

    def test_new_city_generates_reproducible_terrain_and_starting_funds(self) -> None:
        first = ClassicCity.generate_new(seed=1234)
        second = ClassicCity.generate_new(seed=1234)

        self.assertEqual((len(first.grid[0]), len(first.grid)), (MAP_WIDTH, MAP_HEIGHT))
        self.assertEqual(first.grid, second.grid)
        self.assertEqual(first.funds, 20_000)
        self.assertEqual(first.city_time, 0)
        self.assertGreater(sum(value & TILE_MASK == 2 for row in first.grid for value in row), 100)
        self.assertGreater(sum(first.tile_id(value) == 37 for row in first.grid for value in row), 100)

    def test_zone_uses_original_tile_ids_flags_and_cost(self) -> None:
        city = ClassicCity.load(CITY_ASSETS / "scenario_dullsville.cty")
        city.grid[10:13] = [[0] * MAP_WIDTH for _ in range(3)]
        city.funds = 1_000

        result = city.place_tool(CityTool.RESIDENTIAL, 11, 11)

        self.assertTrue(result.success)
        self.assertEqual(result.cost, 100)
        self.assertEqual(city.tile(10, 10) & TILE_MASK, 240)
        self.assertEqual(city.tile(11, 11) & TILE_MASK, 244)
        self.assertTrue(city.tile(11, 11) & (BUILDING_BIT | ZONE_BIT))
        self.assertEqual(city.tile(10, 10) & BUILDING_BIT, BUILDING_BIT)
        self.assertEqual(city.funds, 900)

    def test_original_city_census_reads_real_zone_center_flag(self) -> None:
        city = ClassicCity.load(CITY_ASSETS / "happisle.cty")

        self.assertGreater(city.population_estimate, 0)

    def test_rci_population_matches_original_center_tile_rules(self) -> None:
        city = ClassicCity.load(CITY_ASSETS / "scenario_dullsville.cty")
        city.grid = [[0] * MAP_WIDTH for _ in range(MAP_HEIGHT)]
        city.grid[10][10] = 244 | ZONE_BIT
        city.grid[20][20] = 292 | ZONE_BIT
        city.grid[30][30] = 454 | ZONE_BIT
        city.grid[40][40] = 652 | ZONE_BIT

        self.assertEqual(
            city.zone_population,
            {"residential": 40, "commercial": 3, "industrial": 4},
        )
        self.assertEqual(city.population_estimate, (40 + 8 * (3 + 4)) * 20)

    def test_residential_zone_grows_with_positive_valve_power_and_road(self) -> None:
        city = ClassicCity.load(CITY_ASSETS / "scenario_dullsville.cty")
        city.grid = [[0] * MAP_WIDTH for _ in range(MAP_HEIGHT)]
        city.grid[10][10] = 244 | ZONE_BIT | CONDUCTIVE_BIT
        city.grid[10][9] = 66
        city.grid[10][11] = 210 | CONDUCTIVE_BIT
        city.grid[10][12] = 750 | ZONE_BIT | CONDUCTIVE_BIT
        city.res_valve = 2_000
        # C evalRes: an empty lot needs land value (zscore = valve + value*32 - 3000 > -350).
        city.maps.land_value[5][5] = 50
        city.maps.pollution[5][5] = 0
        # rnd16 = 1: C skips makeHospital (getRandom16() & 3 != 0) and the house tie-break.
        city.random = ScriptedRandom(-32_768, rnd16=1)

        city._grow_zones(10, 11)

        # C doResIn on an empty lot: buildHouse puts a house on a neighbouring lot; the centre stays empty.
        houses = [
            city.tile(10 + dx, 10 + dy) & TILE_MASK
            for dx in (-1, 0, 1)
            for dy in (-1, 0, 1)
            if (dx, dy) != (0, 0)
        ]
        self.assertTrue(any(249 <= tile <= 260 for tile in houses), houses)
        self.assertEqual(city.tile(10, 10) & TILE_MASK, 244)

    def test_residential_zone_declines_with_negative_valve(self) -> None:
        city = ClassicCity.load(CITY_ASSETS / "scenario_dullsville.cty")
        city.grid = [[0] * MAP_WIDTH for _ in range(MAP_HEIGHT)]
        city.grid[10][10] = 310 | ZONE_BIT | CONDUCTIVE_BIT
        city.grid[10][9] = 66
        city.grid[10][11] = 210 | CONDUCTIVE_BIT
        city.grid[10][12] = 750 | ZONE_BIT | CONDUCTIVE_BIT
        city.res_valve = -2_000
        city.random = ScriptedRandom(32_767)

        city._grow_zones(10, 11)

        # C doResOut at population 24: resPlop(0) gives the RZB centre, population 16.
        self.assertEqual(city.tile(10, 10) & TILE_MASK, 265)
        self.assertEqual(city.zone_population["residential"], 16)

    def test_commercial_zone_grows_to_original_commercial_tile(self) -> None:
        city = ClassicCity.load(CITY_ASSETS / "scenario_dullsville.cty")
        city.grid = [[0] * MAP_WIDTH for _ in range(MAP_HEIGHT)]
        city.grid[10][10] = 427 | ZONE_BIT | CONDUCTIVE_BIT
        city.grid[10][9] = 66
        city.grid[10][11] = 210 | CONDUCTIVE_BIT
        city.grid[10][12] = 750 | ZONE_BIT | CONDUCTIVE_BIT
        city.com_valve = 1_500
        city.random = ScriptedRandom(-32_768)

        city._grow_zones(10, 11)

        self.assertEqual(city.tile(10, 10) & TILE_MASK, 436)  # C comPlop(0, 0): CZB centre, population 1
        self.assertEqual(city.zone_population["commercial"], 1)

    def test_industrial_zone_grows_to_original_industrial_tile(self) -> None:
        city = ClassicCity.load(CITY_ASSETS / "scenario_dullsville.cty")
        city.grid = [[0] * MAP_WIDTH for _ in range(MAP_HEIGHT)]
        city.grid[10][10] = 616 | ZONE_BIT | CONDUCTIVE_BIT
        city.grid[10][9] = 66
        city.grid[10][11] = 210 | CONDUCTIVE_BIT
        city.grid[10][12] = 750 | ZONE_BIT | CONDUCTIVE_BIT
        city.ind_valve = 1_500
        city.random = ScriptedRandom(-32_768)

        city._grow_zones(10, 11)

        self.assertEqual(city.tile(10, 10) & TILE_MASK, 625)  # C indPlop(0, 0): IZB centre, population 1
        self.assertEqual(city.zone_population["industrial"], 1)

    def test_connected_residential_to_commercial_route_adds_traffic_density(self) -> None:
        city = ClassicCity.load(CITY_ASSETS / "scenario_dullsville.cty")
        city.grid = [[0] * MAP_WIDTH for _ in range(MAP_HEIGHT)]
        city.grid[10][10] = 244 | ZONE_BIT
        for x in range(9, 25):
            city.grid[8][x] = 66
        for dy in range(3):
            for dx in range(3):
                city.grid[9 + dy][24 + dx] = 423 + dy * 3 + dx
        city.grid[10][25] |= ZONE_BIT

        result = city.make_traffic(10, 10, "commercial")

        self.assertEqual(result, 1)
        self.assertEqual(sum(sum(row) for row in city.maps.traffic), 350)
        self.assertEqual(sum(value > 0 for row in city.maps.traffic for value in row), 7)
        self.assertLessEqual(max(max(row) for row in city.maps.traffic), 240)

    def test_traffic_distinguishes_no_perimeter_road_from_failed_trip(self) -> None:
        city = ClassicCity.load(CITY_ASSETS / "scenario_dullsville.cty")
        city.grid = [[0] * MAP_WIDTH for _ in range(MAP_HEIGHT)]
        city.grid[10][10] = 244 | ZONE_BIT
        self.assertEqual(city.make_traffic(10, 10, "commercial"), -1)

        city.grid[8][9] = 66
        self.assertEqual(city.make_traffic(10, 10, "commercial"), 0)

    def test_traffic_random_generator_matches_original_lcg(self) -> None:
        city = ClassicCity.load(CITY_ASSETS / "scenario_dullsville.cty")
        expected_state = (1_989 * 1_103_515_245 + 12_345) & 0xFFFFFFFF
        expected_value = (expected_state & 0x00FFFF00) >> 8

        self.assertEqual(city._get_traffic_random16(), expected_value)
        self.assertEqual(city.traffic_random_state, expected_state)

    def test_try_drive_keeps_position_when_original_stack_backtracks(self) -> None:
        city = ClassicCity.load(CITY_ASSETS / "scenario_dullsville.cty")
        directions = iter((1, 0, None, 1))
        calls: list[tuple[int, int, int | None]] = []

        def scripted_try_go(x: int, y: int, last_direction: int | None) -> int | None:
            calls.append((x, y, last_direction))
            return next(directions)

        city._try_go = scripted_try_go
        city._traffic_destination_adjacent = lambda point, low, high: len(calls) == 4

        city._try_drive((9, 8), "commercial")

        self.assertEqual(
            calls,
            [(9, 8, None), (10, 8, 3), (10, 7, 2), (10, 7, 2)],
        )

    def test_nuclear_power_crosses_conductive_road_tile_and_sets_zone_bit(self) -> None:
        city = ClassicCity.load(CITY_ASSETS / "scenario_dullsville.cty")
        city.grid = [[0] * MAP_WIDTH for _ in range(MAP_HEIGHT)]
        city.grid[10][10] = 816 | ZONE_BIT | CONDUCTIVE_BIT
        city.grid[10][11] = 210 | CONDUCTIVE_BIT
        city.grid[10][12] = 77 | CONDUCTIVE_BIT
        city.grid[10][13] = 210 | CONDUCTIVE_BIT
        city.grid[10][14] = 244 | ZONE_BIT | CONDUCTIVE_BIT

        powered = city.recompute_power()

        self.assertEqual(city.power_capacity, 2_000)
        self.assertTrue(all((x, 10) in powered for x in range(10, 15)))
        self.assertTrue(city.tile(14, 10) & POWER_BIT)
        self.assertEqual(POWER_BIT, 0x8000)
        self.assertEqual(ANIMATION_BIT, 0x0800)

    def test_single_coal_source_stops_at_its_700_tile_capacity(self) -> None:
        city = ClassicCity.load(CITY_ASSETS / "scenario_dullsville.cty")
        city.grid = [[0] * MAP_WIDTH for _ in range(MAP_HEIGHT)]
        for y in range(1, 8):
            for x in range(1, 102):
                city.grid[y][x] = 210 | CONDUCTIVE_BIT
        city.grid[1][1] = 750 | ZONE_BIT | CONDUCTIVE_BIT

        city.recompute_power()

        self.assertEqual(city.power_capacity, 700)
        self.assertEqual(city.power_used, 700)
        self.assertTrue(city.power_shortage)

    def test_sixteen_phases_advance_one_city_time_unit(self) -> None:
        city = ClassicCity.load(CITY_ASSETS / "scenario_dullsville.cty")
        city.city_time = 100

        for _ in range(15):
            city.advance_tick()

        self.assertEqual(city.city_time, 101)
        self.assertEqual(city.phase, 15)
        city.advance_tick()
        self.assertEqual(city.city_time, 101)
        self.assertEqual(city.phase, 0)

    def test_phase_nine_records_census_and_collects_tax_yearly(self) -> None:
        city = ClassicCity.load(CITY_ASSETS / "scenario_dullsville.cty")
        city.grid = [[0] * MAP_WIDTH for _ in range(MAP_HEIGHT)]
        city.grid[10][10] = 292 | ZONE_BIT
        city.maps.land_value_average = 120
        city.city_time = 47
        city.funds = 0
        city.tax_rate = 20

        for _ in range(10):
            city.advance_tick()

        self.assertEqual(city.city_time, 48)
        self.assertEqual(city.last_census["residential"], 40)
        self.assertEqual(city.last_tax_income, 140)
        self.assertEqual(city.cash_flow, 140)
        self.assertEqual(city.funds, 140)
        self.assertEqual(city._history_arrays[0][0], 5)

        for _ in range(6):
            city.advance_tick()
        self.assertEqual(city.funds, 140)

    def test_service_budget_funds_road_fire_and_police_effects(self) -> None:
        city = ClassicCity.load(CITY_ASSETS / "scenario_dullsville.cty")
        city.grid = [[0] * MAP_WIDTH for _ in range(MAP_HEIGHT)]
        city.grid[10][10] = 292 | ZONE_BIT
        city.grid[20][20] = 765 | ZONE_BIT
        city.grid[30][30] = 774 | ZONE_BIT
        for x in range(40, 50):
            city.grid[40][x] = 66 | BURN_BIT
        # Tax reads the census counters (C resPop); tile 292 houses 40 residents.
        city._census_work = {"residential": 40, "commercial": 0, "industrial": 0}
        # Station funds come from the scan counters (C fireStationPop / policeStationPop).
        city.fire_station_pop = 1
        city.police_station_pop = 1
        city.tax_rate = 0
        city.funds = 500
        city.maps.land_value_average = 120
        city.set_service_budget("road", 0.5)
        city.set_service_budget("fire", 0.25)
        city.set_service_budget("police", 0.75)

        city._collect_tax()

        self.assertEqual((city.road_fund, city.fire_fund, city.police_fund), (7, 100, 100))
        self.assertEqual((city.road_spend, city.fire_spend, city.police_spend), (3, 25, 75))
        self.assertEqual((city.road_effect, city.fire_effect, city.police_effect), (13, 250, 750))
        self.assertEqual(city.funds, 397)

    def test_service_budget_shortage_prioritizes_roads_then_fire(self) -> None:
        city = ClassicCity.load(CITY_ASSETS / "scenario_dullsville.cty")
        city.grid = [[0] * MAP_WIDTH for _ in range(MAP_HEIGHT)]
        city.grid[10][10] = 292 | ZONE_BIT
        city.grid[20][20] = 765 | ZONE_BIT
        city.grid[30][30] = 774 | ZONE_BIT
        for x in range(40, 50):
            city.grid[40][x] = 66 | BURN_BIT
        # Tax reads the census counters (C resPop); tile 292 houses 40 residents.
        city._census_work = {"residential": 40, "commercial": 0, "industrial": 0}
        # Station funds come from the scan counters (C fireStationPop / policeStationPop).
        city.fire_station_pop = 1
        city.police_station_pop = 1
        city.tax_rate = 0
        city.funds = 50
        city.maps.land_value_average = 120

        city._collect_tax()

        self.assertEqual((city.road_spend, city.fire_spend, city.police_spend), (7, 43, 0))
        self.assertEqual((city.road_effect, city.fire_effect, city.police_effect), (32, 430, 0))
        self.assertEqual(city.funds, 0)
        self.assertAlmostEqual(city.fire_percent, 0.43)
        self.assertEqual(city.police_percent, 0)

    def test_heavy_traffic_sends_idle_helicopter_to_the_jam(self) -> None:
        from mysimcity.classic_sprites import COPTER

        class AlwaysZero(ScriptedRandom):
            def randrange(self, start: int, stop: int | None = None) -> int:
                if stop is None:
                    return 0  # every one-argument draw, including the copter's spawn spot
                return super().randrange(start, stop)

        city = ClassicCity.load(CITY_ASSETS / "scenario_dullsville.cty")
        city.grid = [[0] * MAP_WIDTH for _ in range(MAP_HEIGHT)]
        city.grid[20][30] = 66
        city.random = AlwaysZero(0)
        city.maps.traffic[10][15] = 190  # map cell of tile (30, 20): +50 reaches the 240 cap
        city.sprites.generate_copter(city, 5, 5)
        copter = next(s for s in city.sprites.sprites if s.kind == COPTER)

        city.maps.add_traffic(city, [(30, 20)])

        self.assertEqual((copter.dest_x, copter.dest_y), (30 * 16, 20 * 16))

    def test_budget_with_nothing_to_fund_restores_full_percentages(self) -> None:
        # C doBudgetNow else-branch: total requested 0 and no money -> percentages back to 1.0.
        city = ClassicCity.load(CITY_ASSETS / "scenario_dullsville.cty")
        city.grid = [[0] * MAP_WIDTH for _ in range(MAP_HEIGHT)]
        city.funds = 0
        city.tax_rate = 0
        city.auto_budget = False
        # C only calls doBudget when totalPop > 0, so the city needs residents.
        city._census_work = {"residential": 40, "commercial": 0, "industrial": 0}
        city.road_percent = 0.3
        city.fire_percent = 0.2
        city.police_percent = 0.1

        city._collect_tax()

        self.assertEqual((city.road_percent, city.fire_percent, city.police_percent), (1.0, 1.0, 1.0))
        self.assertEqual((city.road_spend, city.fire_spend, city.police_spend), (0, 0, 0))

    def test_failed_build_does_not_spend_funds(self) -> None:
        city = ClassicCity.load_default(CITY_ASSETS)
        city.funds = 10
        before = [row[:] for row in city.grid]

        result = city.place_tool(CityTool.AIRPORT, 50, 50)

        self.assertFalse(result.success)
        self.assertEqual(city.funds, 10)
        self.assertEqual(city.grid, before)

    def test_save_round_trip_preserves_original_city_and_edits(self) -> None:
        city = ClassicCity.load(CITY_ASSETS / "scenario_dullsville.cty")
        city.city_time += 17
        city.funds = 12_345
        city.tax_rate = 9
        city.set_service_budget("road", 0.5)
        city.set_service_budget("fire", 0.25)
        city.set_service_budget("police", 0.75)
        city.grid[50][60] = 66 | 0x1000

        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "saved.cty"
            city.save(path)
            restored = ClassicCity.load(path)

        self.assertEqual(restored.city_time, city.city_time)
        self.assertEqual(restored.funds, 12_345)
        self.assertEqual(restored.tax_rate, 9)
        self.assertAlmostEqual(restored.road_percent, 0.5)
        self.assertAlmostEqual(restored.fire_percent, 0.25)
        self.assertAlmostEqual(restored.police_percent, 0.75)
        self.assertEqual(restored.tile(60, 50), 66 | 0x1000)

    def test_special_building_tools_place_original_footprints_and_counts(self) -> None:
        city = ClassicCity.load(CITY_ASSETS / "scenario_dullsville.cty")
        city.grid = [[0] * MAP_WIDTH for _ in range(MAP_HEIGHT)]
        city.funds = 100_000

        placements = (
            (CityTool.FIRE, 10, 10, 765),
            (CityTool.POLICE, 20, 20, 774),
            (CityTool.STADIUM, 30, 30, 784),
            (CityTool.COAL, 40, 40, 750),
            (CityTool.NUCLEAR, 50, 50, 816),
            (CityTool.SEAPORT, 60, 60, 698),
            (CityTool.AIRPORT, 70, 70, 716),
        )
        for tool, x, y, center_tile in placements:
            result = city.place_tool(tool, x, y)
            self.assertTrue(result.success, (tool, result.message))
            self.assertEqual(city.tile_id(city.tile(x, y)), center_tile)

        counts = city.station_counts
        self.assertEqual(counts["fire"], 1)
        self.assertEqual(counts["police"], 1)
        self.assertEqual(counts["stadium"], 1)
        self.assertEqual(counts["coal"], 1)
        self.assertEqual(counts["nuclear"], 1)
        self.assertEqual(counts["seaport"], 1)
        self.assertEqual(counts["airport"], 1)

    def test_monthly_and_long_histories_keep_six_series(self) -> None:
        city = ClassicCity.load(CITY_ASSETS / "scenario_dullsville.cty")
        city.last_census = {"residential": 40, "commercial": 3, "industrial": 4}
        city.cash_flow = 420

        city.city_time = 48
        city._record_monthly_history()

        for name in ("residential", "commercial", "industrial", "crime", "pollution", "cash"):
            monthly = city.history_series(name, long_term=False)
            long_term = city.history_series(name, long_term=True)
            self.assertEqual(len(monthly), 120)
            self.assertEqual(len(long_term), 120)
        # History records the census (last_census = 40 residents -> 5 units), as C does.
        self.assertEqual(city.history_series("residential")[0], 5)
        self.assertEqual(city.history_series("residential", long_term=True)[0], 5)

    def test_all_original_cty_maps_round_trip_exactly(self) -> None:
        for source_path in sorted(CITY_ASSETS.glob("*.cty")):
            city = ClassicCity.load(source_path)
            original_map = [row[:] for row in city.grid]
            with tempfile.TemporaryDirectory() as directory:
                saved_path = Path(directory) / source_path.name
                city.save(saved_path)
                saved = saved_path.read_bytes()
                restored = ClassicCity.load(saved_path)

            self.assertEqual(len(saved), CLASSIC_CITY_BYTES, source_path.name)
            self.assertEqual(restored.grid, original_map, source_path.name)

    def test_save_load_supports_cty_and_cty_with_mop_map(self) -> None:
        city = ClassicCity.load(CITY_ASSETS / "scenario_dullsville.cty")
        with tempfile.TemporaryDirectory() as directory:
            cty_path = Path(directory) / "plain.cty"
            city._has_mop = False
            city.save(cty_path)
            plain = cty_path.read_bytes()
            self.assertEqual(len(plain), CLASSIC_CITY_BYTES)

            mop_path = Path(directory) / "with_mop.cty"
            city._has_mop = True
            city.mop_grid[50][60] = 0x1234
            city.save(mop_path)
            with_mop = mop_path.read_bytes()
            self.assertEqual(len(with_mop), CLASSIC_CITY_MOP_BYTES)

            restored = ClassicCity.load(mop_path)

        self.assertTrue(restored._has_mop)
        self.assertEqual(restored.mop_grid[50][60], 0x1234)


if __name__ == "__main__":
    unittest.main()