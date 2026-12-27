"""Simulation rules and city tools, kept independent from the display layer."""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum
import random


class TileKind(StrEnum):
    GRASS = "grass"
    WATER = "water"
    TREE = "tree"
    ROAD = "road"
    WIRE = "wire"
    PARK = "park"
    RESIDENTIAL = "residential"
    COMMERCIAL = "commercial"
    INDUSTRIAL = "industrial"
    COAL = "coal"
    BULLDOZER = "bulldozer"


TOOL_COSTS: dict[TileKind, int] = {
    TileKind.ROAD: 10,
    TileKind.WIRE: 5,
    TileKind.PARK: 10,
    TileKind.RESIDENTIAL: 100,
    TileKind.COMMERCIAL: 100,
    TileKind.INDUSTRIAL: 100,
    TileKind.COAL: 3000,
    TileKind.BULLDOZER: 1,
}

ZONE_KINDS = {
    TileKind.RESIDENTIAL,
    TileKind.COMMERCIAL,
    TileKind.INDUSTRIAL,
}
BUILDING_SIZES = {
    TileKind.RESIDENTIAL: 3,
    TileKind.COMMERCIAL: 3,
    TileKind.INDUSTRIAL: 3,
    TileKind.COAL: 4,
}


@dataclass(slots=True)
class Tile:
    kind: TileKind = TileKind.GRASS
    population: int = 0
    powered: bool = False


class City:
    """Mutable city state and deterministic, month-by-month simulation."""

    def __init__(
        self,
        width: int = 48,
        height: int = 32,
        funds: int = 20_000,
        seed: int = 7,
    ) -> None:
        if width < 12 or height < 12:
            raise ValueError("A city map must be at least 12 by 12 tiles.")
        self.width = width
        self.height = height
        self.funds = funds
        self.month = 1
        self.year = 1900
        self.tax_rate = 7
        self.tiles = [[Tile() for _ in range(width)] for _ in range(height)]
        self._random = random.Random(seed)
        self._growth_cycle = 0

        for x in range(width):
            self.tiles[0][x].kind = TileKind.WATER
            self.tiles[height - 1][x].kind = TileKind.WATER
        for y in range(height):
            self.tiles[y][0].kind = TileKind.WATER
            self.tiles[y][width - 1].kind = TileKind.WATER

        for x, y in ((8, 8), (9, 8), (8, 9), (width - 9, height - 8)):
            if 0 < x < width - 1 and 0 < y < height - 1:
                self.tiles[y][x].kind = TileKind.TREE

    def tile_at(self, x: int, y: int) -> Tile:
        if not self.in_bounds(x, y):
            raise IndexError("Tile coordinates are outside the city map.")
        return self.tiles[y][x]

    def in_bounds(self, x: int, y: int) -> bool:
        return 0 <= x < self.width and 0 <= y < self.height

    def place(self, kind: TileKind, x: int, y: int) -> tuple[bool, str]:
        """Place one tool footprint, charging once for a zone or building."""
        if kind == TileKind.BULLDOZER:
            return self.bulldoze(x, y)
        if kind not in TOOL_COSTS:
            return False, "That tool cannot be placed."

        size = BUILDING_SIZES.get(kind, 1)
        if x < 0 or y < 0 or x + size > self.width or y + size > self.height:
            return False, "That footprint does not fit on the map."

        footprint = [
            self.tiles[row][column]
            for row in range(y, y + size)
            for column in range(x, x + size)
        ]
        if any(tile.kind not in (TileKind.GRASS, TileKind.TREE) for tile in footprint):
            return False, "Clear land is needed for that footprint."

        cost = TOOL_COSTS[kind]
        if self.funds < cost:
            return False, "Not enough funds."

        self.funds -= cost
        for tile in footprint:
            tile.kind = kind
            tile.population = 0
            tile.powered = False
        return True, f"Built {kind.value} for ${cost:,}."

    def bulldoze(self, x: int, y: int) -> tuple[bool, str]:
        if not self.in_bounds(x, y):
            return False, "That tile is outside the map."
        tile = self.tiles[y][x]
        if tile.kind in (TileKind.WATER, TileKind.GRASS):
            return False, "There is nothing to clear there."
        if self.funds < TOOL_COSTS[TileKind.BULLDOZER]:
            return False, "Not enough funds."
        self.funds -= TOOL_COSTS[TileKind.BULLDOZER]
        tile.kind = TileKind.GRASS
        tile.population = 0
        tile.powered = False
        return True, "Tile cleared."

    def step(self) -> None:
        """Advance one month, update power, grow zones, and collect yearly tax."""
        self._growth_cycle += 1
        self._update_power()
        self._grow_zones()

        self.month += 1
        if self.month > 12:
            self.month = 1
            self.year += 1
            self._collect_tax()

    @property
    def population(self) -> int:
        return sum(
            tile.population
            for row in self.tiles
            for tile in row
            if tile.kind == TileKind.RESIDENTIAL
        ) * 100

    @property
    def zone_counts(self) -> dict[TileKind, int]:
        return {
            kind: sum(tile.kind == kind for row in self.tiles for tile in row)
            for kind in ZONE_KINDS
        }

    @property
    def powered_tiles(self) -> int:
        return sum(tile.powered for row in self.tiles for tile in row)

    def _update_power(self) -> None:
        powered_wires: set[tuple[int, int]] = set()
        frontier: list[tuple[int, int]] = []

        for y, row in enumerate(self.tiles):
            for x, tile in enumerate(row):
                tile.powered = False
                if tile.kind == TileKind.COAL:
                    for nx, ny in self._neighbors(x, y):
                        if self.tiles[ny][nx].kind == TileKind.WIRE:
                            point = (nx, ny)
                            if point not in powered_wires:
                                powered_wires.add(point)
                                frontier.append(point)

        while frontier:
            x, y = frontier.pop()
            for nx, ny in self._neighbors(x, y):
                point = (nx, ny)
                if self.tiles[ny][nx].kind == TileKind.WIRE and point not in powered_wires:
                    powered_wires.add(point)
                    frontier.append(point)

        for x, y in powered_wires:
            self.tiles[y][x].powered = True
            for nx, ny in self._neighbors(x, y):
                if self.tiles[ny][nx].kind in ZONE_KINDS:
                    self.tiles[ny][nx].powered = True

        for row in self.tiles:
            for tile in row:
                if tile.kind == TileKind.COAL:
                    tile.powered = True

    def _grow_zones(self) -> None:
        for y, row in enumerate(self.tiles):
            for x, tile in enumerate(row):
                if tile.kind not in ZONE_KINDS:
                    continue
                capacity = 12 if tile.kind == TileKind.RESIDENTIAL else 8
                if tile.population >= capacity or not tile.powered:
                    continue
                if not self._has_nearby_road(x, y):
                    continue
                if self._random.random() < 0.22:
                    tile.population += 1

    def _has_nearby_road(self, x: int, y: int) -> bool:
        for row in range(max(0, y - 3), min(self.height, y + 4)):
            for column in range(max(0, x - 3), min(self.width, x + 4)):
                if (
                    self.tiles[row][column].kind == TileKind.ROAD
                    and abs(column - x) + abs(row - y) <= 4
                ):
                    return True
        return False

    def _collect_tax(self) -> None:
        residential = self.population // 100
        commercial = sum(
            tile.population
            for row in self.tiles
            for tile in row
            if tile.kind == TileKind.COMMERCIAL
        )
        industrial = sum(
            tile.population
            for row in self.tiles
            for tile in row
            if tile.kind == TileKind.INDUSTRIAL
        )
        income = (residential + commercial + industrial) * self.tax_rate
        maintenance = sum(
            tile.kind == TileKind.ROAD for row in self.tiles for tile in row
        ) * 2
        self.funds += income - maintenance

    def _neighbors(self, x: int, y: int) -> list[tuple[int, int]]:
        return [
            (nx, ny)
            for nx, ny in ((x - 1, y), (x + 1, y), (x, y - 1), (x, y + 1))
            if self.in_bounds(nx, ny)
        ]