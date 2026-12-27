"""Terrain for a new city: a port of the C++ generate.cpp (generateMap and friends).

One map in ten is an island. The others get a wide river that crosses the map, a
narrower one that joins it, some lakes and woods. The middle of the wide river is
CHANNEL, the deep water that ships need.

Random numbers follow the C++ calls: ``getRandom(n)`` returns 0 to n, both included.
"""

from __future__ import annotations

import random

DIRT = 0
RIVER = 2
REDGE = 3
CHANNEL = 4
WOODS_LOW = 21
WOODS = 37
WOODS_HIGH = 39
LOMASK = 0x03FF
BULLBIT = 0x1000
BLBNBIT = BULLBIT | 0x2000

ISLAND_RADIUS = 18

# Direction2, clockwise from north.
_DIRECTIONS = ((0, -1), (1, -1), (1, 0), (1, 1), (0, 1), (-1, 1), (-1, 0), (-1, -1))
# Neighbours in the order of the bits of the two smoothing tables.
_SIDES = ((-1, 0), (0, 1), (1, 0), (0, -1))
_RIVER_EDGES = (13, 13, 17, 15, 5, 2, 19, 17, 9, 11, 2, 13, 7, 9, 5, 2)
_TREE_EDGES = (0, 0, 0, 34, 0, 0, 36, 35, 0, 32, 0, 33, 30, 31, 29, 37)


def _brush(*rows: str) -> tuple[tuple[int, int, int], ...]:
    """Turn a drawing into (dx, dy, tile): e = shore, r = river, c = channel."""
    tiles = {"e": REDGE, "r": RIVER, "c": CHANNEL}
    return tuple(
        (dx, dy, tiles[mark])
        for dy, row in enumerate(rows)
        for dx, mark in enumerate(row)
        if mark in tiles
    )


_BIG_RIVER = _brush(
    "...eee...",
    "..errre..",
    ".errrrre.",
    "errrrrrre",
    "errrcrrre",
    "errrrrrre",
    ".errrrre.",
    "..errre..",
    "...eee...",
)
_SMALL_RIVER = _brush("..ee..", ".erre.", "errrre", "errrre", ".erre.", "..ee..")


class TerrainGenerator:
    """Build one map as rows of raw tile values."""

    def __init__(self, width: int, height: int, seed: int) -> None:
        self.width, self.height = width, height
        self.random = random.Random(seed)
        self.grid = [[DIRT] * width for _ in range(height)]

    def generate(self) -> list[list[int]]:
        """C generateMap with every terrain level left at its default (random)."""
        if self._rnd(100) < 10:
            self._naked_island()
            self._smooth_river()
            self._trees()
            return self.grid
        self._rivers(40 + self._rnd(self.width - 80), 33 + self._rnd(self.height - 67))
        self._lakes()
        self._smooth_river()
        self._trees()
        return self.grid

    def _rnd(self, limit: int) -> int:
        return self.random.randrange(limit + 1)

    def _erandom(self, limit: int) -> int:
        """C getERandom: a random number that prefers small values."""
        return min(self._rnd(limit), self._rnd(limit))

    def _inside(self, x: int, y: int) -> bool:
        return 0 <= x < self.width and 0 <= y < self.height

    def _is_tree(self, x: int, y: int) -> bool:
        return WOODS_LOW <= (self.grid[y][x] & LOMASK) <= WOODS_HIGH

    def _plop(self, brush: tuple[tuple[int, int, int], ...], x: int, y: int) -> None:
        """C plopBRiver / plopSRiver + putOnMap: water is never turned back into shore."""
        for dx, dy, tile in brush:
            xx, yy = x + dx, y + dy
            if not self._inside(xx, yy):
                continue
            current = self.grid[yy][xx] & LOMASK
            if current == CHANNEL or (current == RIVER and tile != CHANNEL):
                continue
            self.grid[yy][xx] = tile

    def _naked_island(self) -> None:
        width, height = self.width, self.height
        for y in range(height):
            for x in range(width):
                if x < 5 or x >= width - 5 or y < 5 or y >= height - 5:
                    self.grid[y][x] = RIVER
        for x in range(0, width - 5, 2):
            self._plop(_BIG_RIVER, x, self._erandom(ISLAND_RADIUS))
            self._plop(_BIG_RIVER, x, height - 10 - self._erandom(ISLAND_RADIUS))
            self._plop(_SMALL_RIVER, x, 0)
            self._plop(_SMALL_RIVER, x, height - 6)
        for y in range(0, height - 5, 2):
            self._plop(_BIG_RIVER, self._erandom(ISLAND_RADIUS), y)
            self._plop(_BIG_RIVER, width - 10 - self._erandom(ISLAND_RADIUS), y)
            self._plop(_SMALL_RIVER, 0, y)
            self._plop(_SMALL_RIVER, width - 6, y)

    def _rivers(self, x: int, y: int) -> None:
        heading = self._rnd(3) * 2
        self._river(_BIG_RIVER, 4, x, y, heading, heading)
        heading = (heading + 4) & 7
        last = self._river(_BIG_RIVER, 4, x, y, heading, heading)
        self._river(_SMALL_RIVER, 3, x, y, self._rnd(3) * 2, last)

    def _river(self, brush, middle: int, x: int, y: int, heading: int, current: int) -> int:
        """C doBRiver / doSRiver: wander until the middle of the brush leaves the map.

        The C++ Position::move stops at the border, so a river that heads north or west
        slides along the edge; here it flows out of the map, as in the original game.
        """
        while self._inside(x + middle, y + middle):
            self._plop(brush, x, y)
            if self._rnd(100) < 10:
                current = heading
            else:
                if self._rnd(200) > 90:
                    current = (current + 1) & 7
                if self._rnd(200) > 90:
                    current = (current + 7) & 7
            dx, dy = _DIRECTIONS[current]
            x, y = x + dx, y + dy
        return current

    def _lakes(self) -> None:
        for _ in range(self._rnd(10)):
            x = self._rnd(self.width - 21) + 10
            y = self._rnd(self.height - 20) + 10
            for _ in range(self._rnd(12) + 2):
                px, py = x + self._rnd(12) - 6, y + self._rnd(12) - 6
                self._plop(_SMALL_RIVER if self._rnd(4) else _BIG_RIVER, px, py)

    def _smooth_river(self) -> None:
        """C smoothRiver: give every shore tile the drawing that fits its neighbours."""
        for x in range(self.width):
            for y in range(self.height):
                if self.grid[y][x] != REDGE:
                    continue
                index = 0
                for dx, dy in _SIDES:
                    xx, yy = x + dx, y + dy
                    water = (
                        self._inside(xx, yy)
                        and (self.grid[yy][xx] & LOMASK) != DIRT
                        and not self._is_tree(xx, yy)
                    )
                    index = index << 1 | water
                tile = _RIVER_EDGES[index]
                if tile != RIVER:
                    tile = (tile + self._rnd(1)) | BULLBIT
                self.grid[y][x] = tile

    def _trees(self) -> None:
        for _ in range(self._rnd(100) + 50):
            self._tree_splash(self._rnd(self.width - 1), self._rnd(self.height - 1))
        self._smooth_trees()
        self._smooth_trees()

    def _tree_splash(self, x: int, y: int) -> None:
        for _ in range(self._rnd(150) + 50):
            dx, dy = _DIRECTIONS[self._rnd(7)]
            x, y = x + dx, y + dy
            if not self._inside(x, y):
                return
            if self.grid[y][x] == DIRT:
                self.grid[y][x] = WOODS | BLBNBIT

    def _smooth_trees(self) -> None:
        """C smoothTrees: round the edges of the woods and drop lone trees."""
        for x in range(self.width):
            for y in range(self.height):
                if not self._is_tree(x, y):
                    continue
                index = 0
                for dx, dy in _SIDES:
                    xx, yy = x + dx, y + dy
                    index = index << 1 | (self._inside(xx, yy) and self._is_tree(xx, yy))
                tile = _TREE_EDGES[index]
                if tile and tile != WOODS and (x + y) & 1:
                    tile -= 8
                self.grid[y][x] = tile | BLBNBIT if tile else DIRT


def generate_map(width: int, height: int, seed: int) -> list[list[int]]:
    return TerrainGenerator(width, height, seed).generate()
