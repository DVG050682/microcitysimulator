"""Derived Micropolis overlays at their original map resolutions."""

from __future__ import annotations

from typing import TYPE_CHECKING

from .classic_city import (
    MAP_HEIGHT,
    MAP_WIDTH,
    ROAD_FIRST,
    TILE_MASK,
    ZONE_BIT,
)

from .classic_zones import (
    COMBASE, FREEZ, INDBASE, PORTBASE, com_zone_pop, free_pop, ind_zone_pop, res_zone_pop,
)

if TYPE_CHECKING:
    from .classic_city import ClassicCity


MAP2_WIDTH, MAP2_HEIGHT = (MAP_WIDTH + 1) // 2, (MAP_HEIGHT + 1) // 2
MAP4_WIDTH, MAP4_HEIGHT = (MAP_WIDTH + 3) // 4, (MAP_HEIGHT + 3) // 4
MAP8_WIDTH, MAP8_HEIGHT = (MAP_WIDTH + 7) // 8, (MAP_HEIGHT + 7) // 8

MapGrid = list[list[int]]


def _filled(width: int, height: int) -> MapGrid:
    return [[0] * width for _ in range(height)]


class ClassicCityMaps:
    """Derived simulation maps; the native CTY file stores only the tile map."""

    def __init__(self) -> None:
        self.population = _filled(MAP2_WIDTH, MAP2_HEIGHT)
        self.traffic = _filled(MAP2_WIDTH, MAP2_HEIGHT)
        self.pollution = _filled(MAP2_WIDTH, MAP2_HEIGHT)
        self.land_value = _filled(MAP2_WIDTH, MAP2_HEIGHT)
        self.crime = _filled(MAP2_WIDTH, MAP2_HEIGHT)
        self.terrain = _filled(MAP4_WIDTH, MAP4_HEIGHT)
        self.commercial_rate = _filled(MAP8_WIDTH, MAP8_HEIGHT)
        self.fire_coverage = _filled(MAP8_WIDTH, MAP8_HEIGHT)
        self.police_coverage = _filled(MAP8_WIDTH, MAP8_HEIGHT)
        self.fire_station = _filled(MAP8_WIDTH, MAP8_HEIGHT)
        self.police_station = _filled(MAP8_WIDTH, MAP8_HEIGHT)
        self.rate_of_growth = _filled(MAP8_WIDTH, MAP8_HEIGHT)
        self.city_center = (MAP_WIDTH // 2, MAP_HEIGHT // 2)
        self.pollution_average = 0
        self.pollution_max: tuple[int, int] | None = None  # C++ pollutionMaxX/Y, in tiles
        self.land_value_average = 0
        self.crime_average = 0

    def initialize(self, city: ClassicCity) -> None:
        self.population_density_scan(city)
        self.pollution_terrain_land_value_scan(city)
        self.crime_scan()
        self.population_density_scan(city)
        self.fire_analysis()

    def value_at_world(self, layer: str, x: int, y: int) -> int:
        grid = getattr(self, layer)
        block_size = 4 if layer == "terrain" else 8 if layer in {
            "rate_of_growth", "commercial_rate", "fire_coverage", "police_coverage"
        } else 2
        map_x, map_y = x // block_size, y // block_size
        if map_y >= len(grid) or map_x >= len(grid[map_y]):
            return 0
        return grid[map_y][map_x]

    @staticmethod
    def pollution_value(tile_id: int) -> int:
        if tile_id < 208:
            if tile_id >= 144:
                return 75
            if tile_id >= 80:
                return 50
            if tile_id < 64:
                if tile_id > 56:
                    return 90
                if tile_id >= 52:
                    return 255
            return 0
        if tile_id <= 620:
            return 0
        if tile_id < 693:
            return 50
        if tile_id <= 760:
            return 100
        return 0

    def population_density_scan(self, city: ClassicCity) -> None:
        source = _filled(MAP2_WIDTH, MAP2_HEIGHT)
        center_x = center_y = zone_count = 0

        for y, row in enumerate(city.grid):
            for x, value in enumerate(row):
                if not value & ZONE_BIT:
                    continue
                center_x += x
                center_y += y
                zone_count += 1
                population = self._zone_density(city, x, y, value & TILE_MASK)
                source[y // 2][x // 2] = min(254, population * 8)

        if zone_count:
            self.city_center = center_x // zone_count, center_y // zone_count
        else:
            self.city_center = MAP_WIDTH // 2, MAP_HEIGHT // 2

        source = self._smooth(source)
        source = self._smooth(source)
        source = self._smooth(source)
        self.population = [[min(255, value * 2) for value in row] for row in source]
        self._compute_commercial_rate()

    @staticmethod
    def _zone_density(city: ClassicCity, x: int, y: int, tile_id: int) -> int:
        """C getPopulationDensity: hospitals and churches count as residential zones."""
        if tile_id == FREEZ:
            return free_pop(city, x, y)
        if tile_id < COMBASE:
            return res_zone_pop(tile_id)
        if tile_id < INDBASE:
            return com_zone_pop(tile_id) * 8
        if tile_id < PORTBASE:
            return ind_zone_pop(tile_id) * 8
        return 0

    @staticmethod
    def _pollution_peak(pollution) -> tuple[int, int] | None:
        """Tile position of the most polluted 2x2 block (C++ pollutionMaxX/Y), or None if clean."""
        best, peak = 0, None
        for map_y, row in enumerate(pollution):
            for map_x, value in enumerate(row):
                if value > best:
                    best, peak = value, (map_x * 2, map_y * 2)
        return peak

    def pollution_terrain_land_value_scan(self, city: ClassicCity) -> None:
        raw_pollution = _filled(MAP2_WIDTH, MAP2_HEIGHT)
        terrain_work = _filled(MAP4_WIDTH, MAP4_HEIGHT)
        land_values = _filled(MAP2_WIDTH, MAP2_HEIGHT)
        land_value_total = land_value_count = 0

        for map_y in range(MAP2_HEIGHT):
            for map_x in range(MAP2_WIDTH):
                world_x, world_y = map_x * 2, map_y * 2
                pollution = 0
                has_development = False
                for tile_y in range(world_y, min(world_y + 2, MAP_HEIGHT)):
                    for tile_x in range(world_x, min(world_x + 2, MAP_WIDTH)):
                        tile_id = city.tile_id(city.grid[tile_y][tile_x])
                        if tile_id == 0:
                            continue
                        if tile_id < 44:
                            terrain_y, terrain_x = tile_y // 4, tile_x // 4
                            terrain_work[terrain_y][terrain_x] = min(
                                255, terrain_work[terrain_y][terrain_x] + 15
                            )
                            continue
                        pollution += self.pollution_value(tile_id)
                        if tile_id >= ROAD_FIRST:
                            has_development = True

                raw_pollution[map_y][map_x] = min(255, pollution)
                if not has_development:
                    continue

                distance = min(
                    abs(world_x - self.city_center[0]) + abs(world_y - self.city_center[1]),
                    64,
                )
                value = (34 - distance // 2) << 2
                value += self.terrain[world_y // 4][world_x // 4]
                value -= self.pollution[map_y][map_x]
                if self.crime[map_y][map_x] > 190:
                    value -= 20
                value = min(250, max(1, value))
                land_values[map_y][map_x] = value
                land_value_total += value
                land_value_count += 1

        smoothed_pollution = self._smooth(self._smooth(raw_pollution))
        self.pollution = smoothed_pollution
        self.land_value = land_values
        self.pollution_average = self._nonzero_average(smoothed_pollution)
        self.pollution_max = self._pollution_peak(smoothed_pollution)
        self.land_value_average = land_value_total // land_value_count if land_value_count else 0
        self.terrain = self._smooth_terrain(terrain_work)

    def station_get(self, layer: str, x: int, y: int) -> int:
        if not (0 <= x < MAP_WIDTH and 0 <= y < MAP_HEIGHT):
            return 0
        return getattr(self, layer)[y // 8][x // 8]

    def station_set(self, layer: str, x: int, y: int, value: int) -> None:
        if 0 <= x < MAP_WIDTH and 0 <= y < MAP_HEIGHT:
            getattr(self, layer)[y // 8][x // 8] = value

    def rate_get(self, x: int, y: int) -> int:
        if not (0 <= x < MAP_WIDTH and 0 <= y < MAP_HEIGHT):
            return 0
        return self.rate_of_growth[y // 8][x // 8]

    def rate_add(self, x: int, y: int, delta: int) -> None:
        if not (0 <= x < MAP_WIDTH and 0 <= y < MAP_HEIGHT):
            return
        value = max(-200, min(200, self.rate_of_growth[y // 8][x // 8] + delta))
        self.rate_of_growth[y // 8][x // 8] = value

    def dec_rate_of_growth(self) -> None:
        """Port of decRateOfGrowthMap: decay every cell toward zero."""
        for row in self.rate_of_growth:
            for index, value in enumerate(row):
                if value == 0:
                    continue
                row[index] = max(-200, min(200, value - 1 if value > 0 else value + 1))

    def clear_station_maps(self) -> None:
        self.fire_station = _filled(MAP8_WIDTH, MAP8_HEIGHT)
        self.police_station = _filled(MAP8_WIDTH, MAP8_HEIGHT)

    def fire_analysis(self) -> None:
        for _ in range(3):
            self.fire_station = self._smooth_station(self.fire_station)
        self.fire_coverage = [row[:] for row in self.fire_station]

    @staticmethod
    def _smooth_station(source: MapGrid) -> MapGrid:
        height, width = len(source), len(source[0])
        result = _filled(width, height)
        for y in range(height):
            for x in range(width):
                edge = 0
                if x > 0:
                    edge += source[y][x - 1]
                if x + 1 < width:
                    edge += source[y][x + 1]
                if y > 0:
                    edge += source[y - 1][x]
                if y + 1 < height:
                    edge += source[y + 1][x]
                result[y][x] = (source[y][x] + edge // 4) // 2
        return result

    def crime_scan(self) -> None:
        for _ in range(3):
            self.police_station = self._smooth_station(self.police_station)
        self.police_coverage = [row[:] for row in self.police_station]
        crime = _filled(MAP2_WIDTH, MAP2_HEIGHT)
        total = count = 0
        for y in range(MAP2_HEIGHT):
            for x in range(MAP2_WIDTH):
                land_value = self.land_value[y][x]
                if land_value <= 0:
                    continue
                value = min(300, 128 - land_value + self.population[y][x])
                value = max(0, min(250, value - self.police_station[y // 4][x // 4]))
                crime[y][x] = value
                total += value
                count += 1
        self.crime = crime
        self.crime_average = total // count if count else 0

    def add_traffic(self, city: ClassicCity, route: list[tuple[int, int]]) -> None:
        # C addToTrafficDensityMap: +50 per road tile (capped at 240); heavy traffic may
        # send the helicopter (control == -1) to that road tile, with a 1 in 5 chance.
        for x, y in route:
            if not 64 <= city.tile_id(city.grid[y][x]) < 208:
                continue
            map_x, map_y = x // 2, y // 2
            traffic = min(240, self.traffic[map_y][map_x] + 50)
            self.traffic[map_y][map_x] = traffic
            if traffic >= 240 and city.get_random(5) == 0:
                city.sprites.direct_copter_to(x, y)

    def decay_traffic(self) -> None:
        for row in self.traffic:
            for x, value in enumerate(row):
                if value == 0:
                    continue
                if value <= 24:
                    row[x] = 0
                elif value > 200:
                    row[x] = value - 34
                else:
                    row[x] = value - 24

    def _compute_commercial_rate(self) -> None:
        center_x, center_y = self.city_center
        for y, row in enumerate(self.commercial_rate):
            for x in range(len(row)):
                distance = min(abs(x * 8 - center_x) + abs(y * 8 - center_y), 64)
                row[x] = 64 - (distance // 2) * 4

    @staticmethod
    def _smooth(source: MapGrid) -> MapGrid:
        height, width = len(source), len(source[0])
        result = _filled(width, height)
        for y in range(height):
            for x in range(width):
                total = source[y][x]
                if x > 0:
                    total += source[y][x - 1]
                if x + 1 < width:
                    total += source[y][x + 1]
                if y > 0:
                    total += source[y - 1][x]
                if y + 1 < height:
                    total += source[y + 1][x]
                result[y][x] = min(255, total >> 2)
        return result

    @staticmethod
    def _smooth_terrain(source: MapGrid) -> MapGrid:
        height, width = len(source), len(source[0])
        result = _filled(width, height)
        for y in range(height):
            for x in range(width):
                neighbors = 0
                if x > 0:
                    neighbors += source[y][x - 1]
                if x + 1 < width:
                    neighbors += source[y][x + 1]
                if y > 0:
                    neighbors += source[y - 1][x]
                if y + 1 < height:
                    neighbors += source[y + 1][x]
                mixed = (neighbors // 4 + source[y][x]) & 0xFF
                result[y][x] = mixed // 2
        return result

    @staticmethod
    def _nonzero_average(grid: MapGrid) -> int:
        values = [value for row in grid for value in row if value]
        return sum(values) // len(values) if values else 0