"""Functional tests for Micropolis game mechanics."""
import os
import unittest
from pathlib import Path

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
import pygame
pygame.init()

from mysimcity.classic_city import (
    ClassicCity, CityTool, TOOL_SPECS,
    BURN_BIT, BULLDOZE_BIT, CONDUCTIVE_BIT, ZONE_BIT,
    DIRT, RIVER, HORIZONTAL_BRIDGE, VERTICAL_BRIDGE,
    HORIZONTAL_RAIL_BRIDGE, VERTICAL_RAIL_BRIDGE,
    HPOWER, VPOWER, HORIZONTAL_POWER,
    LAND_RAIL_FIRST,
    MAP_WIDTH, MAP_HEIGHT, TINYEXP, ANIMATION_BIT,
)
from mysimcity.classic_sprites import TORNADO, MONSTER


class FunctionalTests(unittest.TestCase):
    """Tests for core game mechanics that were recently fixed."""

    def setUp(self) -> None:
        self.city = ClassicCity.generate_new(seed=1234)
        self.city.funds = 100000

    def _clear_map(self) -> None:
        """Clear the map to DIRT."""
        for y in range(MAP_HEIGHT):
            for x in range(MAP_WIDTH):
                self.city.grid[y][x] = DIRT

    def _make_water(self, x1: int, y1: int, x2: int, y2: int, tile: int = 4) -> None:
        """Create a water area."""
        for y in range(y1, y2 + 1):
            for x in range(x1, x2 + 1):
                self.city.grid[y][x] = tile

    def _place_road(self, x: int, y: int, tile: int = 66) -> None:
        """Place a road tile."""
        self.city.grid[y][x] = tile | BURN_BIT | BULLDOZE_BIT

    def _place_rail(self, x: int, y: int, tile: int = LAND_RAIL_FIRST) -> None:
        """Place a rail tile."""
        self.city.grid[y][x] = tile | BURN_BIT | BULLDOZE_BIT

    def _place_wire(self, x: int, y: int, tile: int = HORIZONTAL_POWER) -> None:
        """Place a wire tile."""
        self.city.grid[y][x] = tile | CONDUCTIVE_BIT | BURN_BIT | BULLDOZE_BIT

    # ==================== BRIDGE TESTS ====================

    def test_road_bridge_over_water(self) -> None:
        """Test that road bridges can be built over water."""
        self._clear_map()
        self._make_water(50, 40, 70, 60)
        
        # Place roads on both sides
        for y in range(45, 55):
            self._place_road(49, y)
            self._place_road(70, y)
        
        # Build bridge at edge of water
        result = self.city.place_tool(CityTool.ROAD, 50, 50)
        self.assertTrue(result.success)
        self.assertEqual(self.city.tile_id(self.city.grid[50][50]), HORIZONTAL_BRIDGE)

    def test_rail_bridge_over_water(self) -> None:
        """Test that rail bridges can be built over water."""
        self._clear_map()
        self._make_water(50, 40, 70, 60)
        
        # Place rails on both sides
        for y in range(45, 55):
            self._place_rail(49, y)
            self._place_rail(70, y)
        
        # Build bridge at edge of water
        result = self.city.place_tool(CityTool.RAIL, 50, 50)
        self.assertTrue(result.success)
        self.assertEqual(self.city.tile_id(self.city.grid[50][50]), HORIZONTAL_RAIL_BRIDGE)

    def test_wire_over_water(self) -> None:
        """Test that wires can be laid over water."""
        self._clear_map()
        self._make_water(50, 40, 70, 60)
        
        # Place wires on both sides
        for y in range(45, 55):
            self._place_wire(49, y)
            self._place_wire(70, y)
        
        # Lay wire at edge of water
        result = self.city.place_tool(CityTool.WIRE, 50, 50)
        self.assertTrue(result.success)
        # Should be either HPOWER or VPOWER
        tile_id = self.city.tile_id(self.city.grid[50][50])
        self.assertIn(tile_id, (HPOWER, VPOWER))

    def test_road_bridge_vertical(self) -> None:
        """Test vertical road bridge over water."""
        self._clear_map()
        self._make_water(40, 50, 60, 70)
        
        # Place roads above and below
        for x in range(45, 55):
            self._place_road(x, 49)
            self._place_road(x, 70)
        
        # Build bridge
        result = self.city.place_tool(CityTool.ROAD, 50, 50)
        self.assertTrue(result.success)
        self.assertEqual(self.city.tile_id(self.city.grid[50][50]), VERTICAL_BRIDGE)

    def test_rail_bridge_vertical(self) -> None:
        """Test vertical rail bridge over water."""
        self._clear_map()
        self._make_water(40, 50, 60, 70)
        
        # Place rails above and below
        for x in range(45, 55):
            self._place_rail(x, 49)
            self._place_rail(x, 70)
        
        # Build bridge
        result = self.city.place_tool(CityTool.RAIL, 50, 50)
        self.assertTrue(result.success)
        self.assertEqual(self.city.tile_id(self.city.grid[50][50]), VERTICAL_RAIL_BRIDGE)

    # ==================== WATER EDGE TILES ====================

    def test_bridge_on_river_edge_tiles(self) -> None:
        """Test that bridges work on all water edge tiles (5-20)."""
        for water_tile in range(5, 21):
            with self.subTest(water_tile=water_tile):
                self._clear_map()
                self._make_water(50, 40, 70, 60, tile=water_tile)
                
                for y in range(45, 55):
                    self._place_road(49, y)
                    self._place_road(70, y)
                
                result = self.city.place_tool(CityTool.ROAD, 50, 50)
                self.assertTrue(result.success)

    def test_wire_on_river_edge_tiles(self) -> None:
        """Test that wires work on all water edge tiles (5-20)."""
        for water_tile in range(5, 21):
            with self.subTest(water_tile=water_tile):
                self._clear_map()
                self._make_water(50, 40, 70, 60, tile=water_tile)
                
                for y in range(45, 55):
                    self._place_wire(49, y)
                    self._place_wire(70, y)
                
                result = self.city.place_tool(CityTool.WIRE, 50, 50)
                self.assertTrue(result.success)

    # ==================== VEGETATION TESTS ====================

    def test_build_on_vegetation(self) -> None:
        """Test that buildings can be constructed over vegetation."""
        self._clear_map()
        # Place vegetation tiles (21-43)
        for y in range(40, 50):
            for x in range(40, 50):
                self.city.grid[y][x] = 21 + (x + y) % 23  # Tree tiles
        
        # Try to build road over vegetation
        result = self.city.place_tool(CityTool.ROAD, 45, 45)
        self.assertTrue(result.success)

    def test_zone_on_vegetation(self) -> None:
        """Test that zones can be placed over vegetation."""
        self._clear_map()
        # Place vegetation patch
        for y in range(40, 43):
            for x in range(40, 43):
                self.city.grid[y][x] = 21 + (x + y) % 23
        
        # Try to place residential zone
        result = self.city.place_tool(CityTool.RESIDENTIAL, 41, 41)
        self.assertTrue(result.success)

    # ==================== TRAIN TESTS ====================

    def test_train_horizontal_orientation(self) -> None:
        """Test that train appears horizontal on horizontal rails."""
        self._clear_map()
        # Place horizontal rails
        for x in range(40, 50):
            self._place_rail(x, 50)
        
        # Generate train
        self.city.sprites.generate_train(45, 50, self.city)
        train = self.city.sprites.sprites[0]
        for _ in range(4):  # C doTrainSprite picks a direction every fourth step
            self.city.sprites.step(self.city)

        self.assertEqual(train.frame, 2)  # C frame for east-west track
        self.assertIn(train.direction, (1, 3))

    def test_train_vertical_orientation(self) -> None:
        """Test that train appears vertical on vertical rails."""
        self._clear_map()
        # Place vertical rails
        for y in range(40, 50):
            self._place_rail(50, y)
        
        # Generate train
        self.city.sprites.generate_train(50, 45, self.city)
        train = self.city.sprites.sprites[0]
        for _ in range(4):
            self.city.sprites.step(self.city)
        
        # Should be vertical (frame 1) and direction 0 (north) or 2 (south)
        self.assertEqual(train.frame, 1)
        self.assertIn(train.direction, (0, 2))

    def test_train_moves_on_rails(self) -> None:
        """Test that train moves correctly on rails."""
        self._clear_map()
        # Place horizontal rails
        for x in range(40, 60):
            self._place_rail(x, 50)
        
        # Generate train
        self.city.sprites.generate_train(45, 50, self.city)
        original_x = self.city.sprites.sprites[0].x
        
        # Simulate movement
        for _ in range(10):
            self.city.sprites.step(self.city)
        
        train = self.city.sprites.sprites[0]
        self.assertNotEqual(train.x, original_x)  # east or west, at random
        self.assertEqual(train.y, 50 * 16 + 6)

    # ==================== DISASTER TESTS ====================

    def test_monster_generation(self) -> None:
        """Test that monster can be generated."""
        self._clear_map()
        # Place water for monster to spawn
        self._make_water(50, 40, 70, 60, tile=RIVER)
        
        # Generate monster
        self.city.sprites.generate_monster(self.city)
        
        # Should have a monster sprite
        monsters = [s for s in self.city.sprites.sprites if s.kind == MONSTER]
        self.assertEqual(len(monsters), 1)
        self.assertGreater(monsters[0].frame, 0)

    def test_tornado_generation(self) -> None:
        """Test that tornado can be generated."""
        self.city.sprites.generate_tornado(self.city)
        
        # Should have a tornado sprite
        tornadoes = [s for s in self.city.sprites.sprites if s.kind == TORNADO]
        self.assertEqual(len(tornadoes), 1)
        self.assertGreater(tornadoes[0].frame, 0)
        self.assertEqual(tornadoes[0].count, 200)

    def test_earthquake(self) -> None:
        """Earthquakes damage zone tiles (C++ vulnerable()) but leave roads alone."""
        self._clear_map()
        # Every tile is an empty residential zone tile (vulnerable), except one road row.
        for row in self.city.grid:
            row[:] = [240] * len(row)
        for x in range(50, 55):
            self.city.grid[40][x] = 66 | BURN_BIT | BULLDOZE_BIT  # road: not vulnerable

        self.city.random.seed(7)
        self.city._make_earthquake()

        damaged = sum(
            1 for y, row in enumerate(self.city.grid) if y != 40
            for v in row if self.city.tile_id(v) != 240
        )
        roads = sum(1 for x in range(50, 55) if self.city.tile_id(self.city.grid[40][x]) == 66)
        self.assertGreater(damaged, 0)
        self.assertEqual(roads, 5)

    def test_fire(self) -> None:
        """Test that fire can be started."""
        self._clear_map()
        # Place some non-zone tiles (roads can catch fire)
        # Use a specific tile that make_fire targets: tile_id > 43 and < 240
        for y in range(40, 45):
            for x in range(40, 45):
                self.city.grid[y][x] = 100 | BURN_BIT | BULLDOZE_BIT  # Some building tile
        
        # Set seed for deterministic random
        self.city.random.seed(42)
        
        # Try to start fire at a specific location
        # make_fire picks random location, so we need to call it many times
        # or directly test _random_fire
        fire_tile = self.city._random_fire()
        self.assertGreaterEqual(self.city.tile_id(fire_tile), 56)
        self.assertLessEqual(self.city.tile_id(fire_tile), 63)

    def test_flood(self) -> None:
        """Test that flood can occur."""
        self._clear_map()
        # Place river edge tiles (5-20) near land
        for y in range(45, 55):
            for x in range(45, 55):
                self.city.grid[y][x] = 5  # River edge tile
        # Place land tiles adjacent
        for y in range(40, 44):
            for x in range(40, 60):
                if self.city.grid[y][x] == DIRT:
                    self.city.grid[y][x] = 66 | BURN_BIT | BULLDOZE_BIT  # Road
        
        # Try multiple times since it's random
        for _ in range(100):
            self.city._make_flood()
        
        # Should have flood tiles (48-51)
        flood_count = sum(
            1 for row in self.city.grid for v in row 
            if 48 <= self.city.tile_id(v) <= 51
        )
        self.assertGreater(flood_count, 0)

    def test_meltdown(self) -> None:
        """Test that meltdown can occur."""
        self._clear_map()
        # Place nuclear power plant
        # NUCLEAR_CENTER is around tile 716 or similar
        # For now, just verify the method exists and doesn't crash
        try:
            self.city._make_meltdown()
        except Exception as e:
            self.fail(f"_make_meltdown raised exception: {e}")

    # ==================== POWER TESTS ====================

    def test_power_recomputation(self) -> None:
        """Test that power grid is computed correctly."""
        self._clear_map()
        # Place power plant
        # This is a simplified test - real power plants have specific tiles
        self.city.recompute_power()
        
        # Should have power_grid attribute
        self.assertIsInstance(self.city.power_grid, set)
        self.assertIsInstance(self.city.power_shortage, bool)

    def test_unpowered_zones(self) -> None:
        """Test that unpowered zones are detected."""
        self._clear_map()
        # Place a zone without power
        for y in range(40, 43):
            for x in range(40, 43):
                self.city.grid[y][x] = 240 | ZONE_BIT | BURN_BIT  # Residential without POWER_BIT
        
        self.city.recompute_power()
        
        # Should have unpowered zones
        self.assertGreater(self.city.unpowered_zone_count, 0)

    # ==================== BUDGET TESTS ====================

    def test_funds_deduction(self) -> None:
        """Test that funds are deducted correctly."""
        self._clear_map()
        initial_funds = self.city.funds
        
        # Build a road
        result = self.city.place_tool(CityTool.ROAD, 50, 50)
        
        self.assertTrue(result.success)
        self.assertLess(self.city.funds, initial_funds)
        self.assertEqual(result.cost, TOOL_SPECS[CityTool.ROAD].cost)

    def test_insufficient_funds(self) -> None:
        """Test that building fails with insufficient funds."""
        self._clear_map()
        self.city.funds = 0
        
        result = self.city.place_tool(CityTool.ROAD, 50, 50)
        
        self.assertFalse(result.success)
        self.assertIn("funds", result.message.lower())

    # ==================== CITY LOADING TESTS ====================

    def test_load_tokyo(self) -> None:
        """Test that Tokyo scenario loads and runs."""
        city_path = Path("assets/cities/scenario_tokyo.cty")
        if not city_path.exists():
            self.skipTest("Tokyo scenario not found")
        
        city = ClassicCity.load(city_path)
        self.assertIsNotNone(city)
        self.assertGreater(city.population_estimate, 0)
        
        # Run some ticks
        for _ in range(10):
            city.advance_tick()

    def test_damaged_large_building_can_be_bulldozed_from_footprint_edge(self) -> None:
        """A large building whose center tile was destroyed must still be
        removable via checkBigZone (C++ tool.cpp), like the original."""
        self._clear_map()
        city = self.city

        result = city.place_tool(CityTool.STADIUM, 50, 50)
        self.assertTrue(result.success)

        # Simulate damage: center tile becomes animated rubble (loses ZONEBIT).
        city.grid[50][50] = 861 | ANIMATION_BIT | BULLDOZE_BIT

        # Tile 785 (right of center) identifies the stadium via checkBigZone.
        result = city.place_tool(CityTool.BULLDOZER, 51, 50)
        self.assertTrue(result.success, result.message)

        # The whole 4x4 footprint becomes animated rubble tiles.
        rubble_ids = {TINYEXP, TINYEXP + 1, TINYEXP + 2}
        for dy in range(-1, 3):
            for dx in range(-1, 3):
                self.assertIn(
                    city.tile_id(city.grid[50 + dy][50 + dx]),
                    rubble_ids | {44, 45, 46, 47},
                    f"tile at {50 + dx},{50 + dy} was not cleared",
                )

    def test_small_building_can_be_bulldozed_from_any_footprint_tile(self) -> None:
        """3x3 buildings/zones must be removable from any footprint tile,
        not only the ZONEBIT center (implicit center detection)."""
        self._clear_map()
        city = self.city

        result = city.place_tool(CityTool.FIRE, 50, 50)
        self.assertTrue(result.success)

        # Corner tile of the 3x3 footprint (not the center).
        result = city.place_tool(CityTool.BULLDOZER, 49, 49)
        self.assertTrue(result.success, result.message)

        rubble_ids = {TINYEXP, TINYEXP + 1, TINYEXP + 2, 44, 45, 46, 47}
        for dy in range(-1, 2):
            for dx in range(-1, 2):
                self.assertIn(
                    city.tile_id(city.grid[50 + dy][50 + dx]),
                    rubble_ids,
                    f"tile at {50 + dx},{50 + dy} was not cleared",
                )

    def test_load_all_scenarios(self) -> None:
        """Test that all scenario files load without errors."""
        cities_dir = Path("assets/cities")
        if not cities_dir.exists():
            self.skipTest("Cities directory not found")
        
        for city_file in cities_dir.glob("scenario_*.cty"):
            with self.subTest(city=city_file.name):
                try:
                    city = ClassicCity.load(city_file)
                    # Run a few ticks
                    for _ in range(5):
                        city.advance_tick()
                except Exception as e:
                    self.fail(f"Failed to load {city_file.name}: {e}")


if __name__ == "__main__":
    unittest.main()
