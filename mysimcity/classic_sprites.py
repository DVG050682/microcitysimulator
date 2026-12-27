"""Moving objects and short-lived effects for classic Micropolis cities."""

from __future__ import annotations

from dataclasses import dataclass
import math


TRAIN = "train"
COPTER = "copter"
PLANE = "plane"
SHIP = "ship"
MONSTER = "monster"
TORNADO = "tornado"
EXPLOSION = "explosion"

_CHANNEL = 4  # deep water, the way of the ships
_RIVER = 2  # C++ RIVER tile: a monster dies on it while its count lasts.
_TILE_MASK = 0x03FF
_ZONE_BIT = 0x0400
_BURN_BIT = 0x2000


@dataclass(slots=True)
class ClassicSprite:
    kind: str
    x: float
    y: float
    frame: int = 0
    direction: int = 0
    dest_x: float = 0.0
    dest_y: float = 0.0
    orig_x: float = 0.0
    orig_y: float = 0.0
    count: int = 0
    control: int = -1
    new_direction: int = 0
    step: int = 0
    flag: int = 0
    move_count: int = 0
    sound_count: int = 0


class ClassicSpriteManager:
    """Generate and advance classic sprites in 16-pixel world coordinates."""

    def __init__(self) -> None:
        self.sprites: list[ClassicSprite] = []
        self.cycle = 0

    def reset(self) -> None:
        self.sprites.clear()

    def _tile_value(self, city, x: int, y: int) -> int:
        if not city.in_bounds(x, y):
            return -1
        return city.tile(x, y)

    def _tile(self, city, x: int, y: int) -> int:
        value = self._tile_value(city, x, y)
        return city.tile_id(value) if value >= 0 else -1

    def _random(self, city, stop: int) -> int:
        """A number from 0 to stop - 1; city.get_random is the C getRandom, which includes its limit."""
        return city.random.randrange(stop)

    def direct_copter_to(self, x: int, y: int) -> None:
        """C addToTrafficDensityMap: aim the first helicopter on business-as-usual at a tile."""
        for sprite in self.sprites:
            if sprite.kind == COPTER:
                if sprite.control == -1:
                    sprite.dest_x = x * 16
                    sprite.dest_y = y * 16
                return

    def _has(self, kind: str) -> bool:
        return any(sprite.kind == kind and sprite.frame > 0 for sprite in self.sprites)

    def ship_distance(self, x: int, y: int) -> int:
        """C getBoatDistance: pixels from a tile to the nearest ship."""
        hot_x, hot_y = self._HOT[SHIP]
        return min((
            int(abs(sprite.x + hot_x - (x * 16 + 8)) + abs(sprite.y + hot_y - (y * 16 + 8)))
            for sprite in self.sprites
            if sprite.kind == SHIP and sprite.frame > 0
        ), default=99_999)

    def scan_columns(self, city, start_x: int, end_x: int) -> None:
        """C doRail: a rail tile may put a train on the map (planes, helicopters and ships
        come from their buildings, see ClassicCity._do_special_zone)."""
        if city.total_pop <= 20 or self._has(TRAIN):
            return
        for x in range(start_x, end_x):
            for y in range(len(city.grid)):
                if 224 <= self._tile(city, x, y) < 240 and city.get_random(25) == 0:
                    self.generate_train(x, y, city)
                    return

    def step(self, city) -> None:
        self.cycle += 1

        for sprite in tuple(self.sprites):
            if sprite.frame <= 0:
                continue
            if sprite.kind == TRAIN:
                self._move_train(city, sprite)
            elif sprite.kind == COPTER:
                self._move_copter(city, sprite)
            elif sprite.kind == PLANE:
                self._move_plane(city, sprite)
            elif sprite.kind == SHIP:
                self._move_ship(city, sprite)
            elif sprite.kind == MONSTER:
                self._move_monster(city, sprite)
            elif sprite.kind == TORNADO:
                self._move_tornado(city, sprite)
            elif sprite.kind == EXPLOSION:
                if self.cycle & 1 == 0:
                    if sprite.frame == 1:
                        city.make_sound("ExplosionHigh")
                        city.minor_messages.append("Explosion detected!")
                    sprite.frame += 1
                if sprite.frame > 6:
                    # C++ doExplosionSprite: when the blast ends it may start fires around it.
                    sprite.frame = 0
                    px, py = sprite.x + 48, sprite.y
                    for fx, fy in ((px - 8, py + 16), (px - 24, py), (px + 8, py),
                                   (px - 24, py + 32), (px + 8, py + 32)):
                        self._start_fire(city, fx, fy)
        self.sprites[:] = [sprite for sprite in self.sprites if sprite.frame > 0]

    def generate_train(self, x: int, y: int, city) -> None:
        """C generateTrain: it starts standing still (direction 4) and then picks a way."""
        self.sprites.append(ClassicSprite(TRAIN, x * 16.0 - 39, y * 16.0 + 6, 1, 4))

    def generate_ship(self, city) -> None:
        if self._has(SHIP):
            return
        width, height = len(city.grid[0]), len(city.grid)
        edges = (
            [(x, 0) for x in range(4, width - 2)],
            [(0, y) for y in range(1, height - 2)],
            [(x, height - 1) for x in range(4, width - 2)],
            [(width - 1, y) for y in range(1, height - 2)],
        )
        for edge in edges:
            if self._random(city, 4) != 0:
                continue
            for x, y in edge:
                if self._tile(city, x, y) == 4:
                    self._make_ship(x, y, width, height)
                    return

    def _make_ship(self, x: int, y: int, width: int, height: int) -> None:
        if x < 4:
            frame = 3
        elif x >= width - 4:
            frame = 7
        elif y < 4:
            frame = 5
        elif y >= height - 4:
            frame = 1
        else:
            frame = 3
        self.sprites.append(ClassicSprite(
            SHIP, x * 16.0 - 47, y * 16.0, frame, 10,
            new_direction=frame, count=1,
        ))

    def generate_plane(self, city, x: int, y: int) -> None:
        if self._has(PLANE):
            return
        px, py = x * 16.0 + 48, y * 16.0 + 12
        if x > len(city.grid[0]) - 20:
            px -= 148
            direction, dest_x = 7, px - 200
        else:
            direction, dest_x = 11, px + 200
        self.sprites.append(ClassicSprite(PLANE, px, py, direction, direction,
                                          dest_x=dest_x, dest_y=py))

    def generate_copter(self, city, x: int, y: int) -> None:
        if self._has(COPTER):
            return
        px, py = x * 16.0, y * 16.0 + 30
        self.sprites.append(ClassicSprite(
            COPTER, px, py, 5, 5,
            dest_x=self._random(city, len(city.grid[0]) * 16),
            dest_y=self._random(city, len(city.grid) * 16),
            orig_x=px - 30, orig_y=py, count=1500,
        ))

    def generate_explosion(self, x: int, y: int) -> None:
        """C++ makeExplosion(x, y): tile coordinates, centred on the tile."""
        self.generate_explosion_at(x * 16.0 + 8, y * 16.0 + 8)

    def generate_explosion_at(self, px: float, py: float) -> None:
        """C++ makeExplosionAt: pixel coordinates of the blast centre."""
        self.sprites.append(ClassicSprite(EXPLOSION, px - 40, py - 16, 1))

    @staticmethod
    def _start_fire(city, px: float, py: float) -> None:
        """C++ startFire: set one pixel position on fire if it is burnable and not zoned."""
        x, y = math.floor(px / 16), math.floor(py / 16)
        if not city.in_bounds(x, y):
            return
        value = city.grid[y][x]
        if not (value & _BURN_BIT) and (value & _TILE_MASK) != 0:
            return
        if value & _ZONE_BIT:
            return
        city.grid[y][x] = city._random_fire()

    def generate_tornado(self, city) -> ClassicSprite:
        current = next((sprite for sprite in self.sprites if sprite.kind == TORNADO and sprite.frame > 0), None)
        if current:
            current.count = 200
            return current
        width, height = len(city.grid[0]) * 16, len(city.grid) * 16
        x = city.get_random(width - 800) + 400
        y = city.get_random(height - 200) + 100
        sprite = ClassicSprite(TORNADO, x, y, 1, count=200)
        self.sprites.append(sprite)
        return sprite

    def generate_monster(self, city, x: int | None = None, y: int | None = None) -> ClassicSprite:
        current = next((sprite for sprite in self.sprites if sprite.kind == MONSTER and sprite.frame > 0), None)
        if current:
            current.count = 1000
            current.sound_count = 1
            current.dest_x, current.dest_y = self._monster_target(city)
            return current
        if x is None or y is None:
            spot = self._monster_spawn_spot(city)
            x, y = spot if spot is not None else (60, 50)
        px, py = x * 16.0 + 48, y * 16.0
        # C++ makeSprite SPRITE_MONSTER: initial frame faces map center.
        half_w = len(city.grid[0]) * 16 / 2
        half_h = len(city.grid) * 16 / 2
        if px > half_w:
            frame = 10 if py > half_h else 7
        else:
            frame = 1 if py > half_h else 4
        dest_x, dest_y = self._monster_target(city)
        sprite = ClassicSprite(
            MONSTER, px, py, frame, count=1000,
            dest_x=dest_x, dest_y=dest_y,
            orig_x=px, orig_y=py,
        )
        self.sprites.append(sprite)
        return sprite

    @staticmethod
    def _monster_target(city) -> tuple[float, float]:
        """C++ monsters walk to the most polluted block (pollutionMaxX/Y << 4)."""
        peak = city.maps.pollution_max
        if peak is None:  # a clean city has no peak; fall back to the centre
            peak = city.maps.city_center
        return peak[0] * 16.0, peak[1] * 16.0

    def _monster_spawn_spot(self, city) -> tuple[int, int] | None:
        """Pick where a new monster starts.

        C++ makeMonster (@todo: "Make monster over land, because it disappears if
        it's made over water") starts on a river tile, and its first step reads the
        tile at (x+5, y+1); when that is water the monster dies at once. This port
        starts it on dirt or trees within 3 tiles of a river, where that check reads
        land, falling back to the river tile itself when no such spot exists.
        """
        width, height = len(city.grid[0]), len(city.grid)
        river = [
            (tx, ty)
            for ty, row in enumerate(city.grid)
            for tx, value in enumerate(row)
            if city.tile_id(value) == _RIVER
        ]
        if not river:
            return None
        near: set[tuple[int, int]] = set()
        for rx, ry in river:
            for dy in range(-3, 4):
                for dx in range(-3, 4):
                    near.add((rx + dx, ry + dy))
        land = [
            (tx, ty)
            for tx, ty in sorted(near)
            if 0 <= tx < width and 0 <= ty < height
            and (city.tile_id(city.grid[ty][tx]) == 0 or 21 <= city.tile_id(city.grid[ty][tx]) <= 43)
            and self._tile(city, tx + 5, ty + 1) != _RIVER
        ]
        pool = land or [
            (tx, ty) for tx, ty in river if self._tile(city, tx + 5, ty + 1) != _RIVER
        ] or river
        return pool[self._random(city, len(pool))]

    def _move_train(self, city, sprite: ClassicSprite) -> None:
        """Port of doTrainSprite. Frames: 1 north-south, 2 east-west, 3 and 4 curves, 5 under water."""
        straight = (1, 2, 1, 2, 5)
        if sprite.frame in (3, 4):
            sprite.frame = straight[sprite.direction]
        sprite.x += (0, 4, 0, -4, 0)[sprite.direction]
        sprite.y += (-4, 0, 4, 0, 0)[sprite.direction]
        if self.cycle & 3:
            return
        first = self._random(city, 4)
        for direction in ((first + turn) & 3 for turn in range(4)):
            if sprite.direction != 4 and direction == (sprite.direction + 2) & 3:
                continue  # it does not turn back
            dx, dy = ((0, -16), (16, 0), (0, 16), (-16, 0))[direction]
            tile = self._tile(city, math.floor((sprite.x + dx + 48) / 16), math.floor((sprite.y + dy) / 16))
            if not (224 <= tile <= 238 or tile in (221, 222)):
                continue
            if sprite.direction not in (direction, 4):
                sprite.frame = 3 if sprite.direction + direction == 3 else 4
            else:
                sprite.frame = straight[direction]
            if tile in (224, 225):
                sprite.frame = 5
            sprite.direction = direction
            return
        if sprite.direction == 4:
            sprite.frame = 0
        sprite.direction = 4

    def _move_copter(self, city, sprite: ClassicSprite) -> None:
        """Port of doCopterSprite; it steers with the exact direction instead of C getDir."""
        if sprite.sound_count > 0:
            sprite.sound_count -= 1
        if sprite.control < 0:
            sprite.count = max(0, sprite.count - 1)
            if sprite.count == 0:
                # Time is up: it goes to see the monster, else the tornado, else back home.
                target = self._find(MONSTER) or self._find(TORNADO)
                sprite.dest_x, sprite.dest_y = (
                    (target.x, target.y) if target else (sprite.orig_x, sprite.orig_y)
                )
                if self._distance(sprite.x, sprite.y, sprite.orig_x, sprite.orig_y) < 30:
                    sprite.frame = 0
                    return
        elif self._distance(sprite.x, sprite.y, sprite.dest_x, sprite.dest_y) < 16:
            sprite.dest_x, sprite.dest_y = sprite.orig_x, sprite.orig_y
            sprite.control = -1

        if sprite.sound_count == 0:
            x, y = math.floor((sprite.x + 48) / 16), math.floor(sprite.y / 16)
            if (
                city.in_bounds(x, y)
                and city.maps.value_at_world("traffic", x, y) > 170
                and self._random(city, 8) == 0
            ):
                city._report("Heavy traffic reported.")
                city.make_sound("HeavyTraffic")
                sprite.sound_count = 200

        if self.cycle & 3 == 0:
            sprite.frame = self._turn_to(sprite.frame, self._direction8(sprite.x, sprite.y, sprite.dest_x, sprite.dest_y))
        velocities = ((0, 0), (0, -5), (3, -3), (5, 0), (3, 3), (0, 5), (-3, 3), (-5, 0), (-3, -3))
        dx, dy = velocities[sprite.frame]
        sprite.x += dx
        sprite.y += dy

    def _move_plane(self, city, sprite: ClassicSprite) -> None:
        """Port of doAirplaneSprite: take off, fly around, and crash if it meets a helicopter."""
        if self.cycle % 5 == 0:
            if sprite.frame > 8:
                sprite.frame -= 1
                if sprite.frame < 9:
                    sprite.frame = 3
            else:
                sprite.frame = self._turn_to(sprite.frame, self._direction8(sprite.x, sprite.y, sprite.dest_x, sprite.dest_y))
        heading = sprite.frame
        if self._distance(sprite.x, sprite.y, sprite.dest_x, sprite.dest_y) < 50:
            sprite.dest_x = city.get_random(len(city.grid[0]) * 16 + 100) - 50
            sprite.dest_y = city.get_random(len(city.grid) * 16 + 100) - 50
        if city.enable_disasters and self._collide(city, sprite, (COPTER, PLANE)):
            self._explode(city, sprite)
        velocities = ((0, 0), (0, -8), (6, -6), (8, 0), (6, 6), (0, 8), (-6, 6), (-8, 0), (-6, -6), (8, 0), (8, 0), (8, 0))
        dx, dy = velocities[heading]
        sprite.x += dx
        sprite.y += dy
        if self._out_of_map(city, sprite):
            sprite.frame = 0

    # C BtClrTab: river, channel, lines and rails over water, open drawbridges.
    _SHIP_WATER = (_RIVER, _CHANNEL, 208, 209, 224, 225, 79, 95)

    def _move_ship(self, city, sprite: ClassicSprite) -> None:
        """Port of doShipSprite: it follows the channel, and is wrecked where there is no water."""
        tile = _RIVER
        if sprite.sound_count > 0:
            sprite.sound_count -= 1
        if sprite.sound_count == 0:
            if self._random(city, 4) == 1:
                san_francisco = city.scenario == 2
                city.make_sound("FogHornLow" if san_francisco and city.get_random(10) < 5 else "HonkHonkLow")
            sprite.sound_count = 200

        sprite.count = max(0, sprite.count - 1)
        if sprite.count == 0:
            sprite.count = 9
            if sprite.frame != sprite.new_direction:
                sprite.frame = self._turn_to(sprite.frame, sprite.new_direction)
                return
            tx, ty = math.floor((sprite.x + 47) / 16), math.floor(sprite.y / 16)
            first = self._random(city, 8)
            for heading in ((first + turn) % 8 + 1 for turn in range(8)):
                if heading == sprite.direction:  # where it comes from
                    continue
                dx, dy = self._direction_delta(heading)
                if not city.in_bounds(tx + dx, ty + dy):
                    continue
                tile = self._tile(city, tx + dx, ty + dy)
                # C tryOther: lines and rails over the water are crossed straight ahead only.
                straight = heading == (sprite.direction + 3) % 8 + 1
                if tile in (_CHANNEL, 79, 95) or tile in (208, 209, 224, 225) and straight:
                    sprite.new_direction = heading
                    sprite.frame = self._turn_to(sprite.frame, heading)
                    sprite.direction = (heading + 3) % 8 + 1
                    break
            else:
                sprite.direction = 10
                sprite.new_direction = self._random(city, 8) + 1
        elif sprite.frame == sprite.new_direction:
            dx, dy = self._direction_delta(sprite.frame)
            sprite.x += dx * 2
            sprite.y += dy * 2
        if self._out_of_map(city, sprite):
            sprite.frame = 0
            return
        if tile not in self._SHIP_WATER:
            self._explode(city, sprite)
            self._destroy_tile(city, sprite.x + 48, sprite.y)

    # C++ getDir() bucket table: index -> direction 0..8.
    _GDTAB = (0, 3, 2, 1, 3, 4, 5, 7, 6, 5, 7, 8, 1)

    # C++ doMonsterSprite tables. Index 4 means "stand still" (frames 13-16).
    _MONSTER_GX = (2, 2, -2, -2, 0)
    _MONSTER_GY = (-2, 2, 2, -2, 0)
    _MONSTER_ND1 = (0, 1, 2, 3)
    _MONSTER_ND2 = (1, 2, 3, 0)
    _MONSTER_NN1 = (2, 5, 8, 11)
    _MONSTER_NN2 = (11, 2, 5, 8)

    def _get_dir(self, org_x: float, org_y: float, des_x: float, des_y: float) -> tuple[int, int]:
        """Port of Micropolis::getDir: return (direction 0-8, Manhattan distance)."""
        disp_x = int(des_x) - int(org_x)
        disp_y = int(des_y) - int(org_y)
        if disp_x < 0:
            z = 11 if disp_y < 0 else 8
        else:
            z = 2 if disp_y < 0 else 5
        disp_x, disp_y = abs(disp_x), abs(disp_y)
        abs_dist = disp_x + disp_y
        if disp_x * 2 < disp_y:
            z += 1
        # The original's second test (dispY * 2 < dispY) can never hold, so it is not ported.
        return self._GDTAB[z], abs_dist

    def _move_monster(self, city, sprite: ClassicSprite) -> None:
        """Port of Micropolis::doMonsterSprite, the control == -1 ("business as usual") path."""
        if sprite.sound_count > 0:
            sprite.sound_count -= 1

        d = (sprite.frame - 1) // 3
        if d < 4:  # walking frames 1-12: direction d, animation step z
            z = (sprite.frame - 1) % 3
            if z == 2:
                sprite.step = 0
            if z == 0:
                sprite.step = 1
            z += 1 if sprite.step else -1

            _, abs_dist = self._get_dir(sprite.x, sprite.y, sprite.dest_x, sprite.dest_y)
            if abs_dist < 60:
                if sprite.flag == 0:
                    sprite.flag = 1
                    sprite.dest_x, sprite.dest_y = sprite.orig_x, sprite.orig_y
                else:
                    sprite.frame = 0
                    return

            c, _ = self._get_dir(sprite.x, sprite.y, sprite.dest_x, sprite.dest_y)
            c = int((c - 1) / 2)  # C integer division truncates toward zero
            if c != d and city.get_random(10) == 0:
                z = self._MONSTER_ND1[d] if self._random(city, 2) else self._MONSTER_ND2[d]
                d = 4  # turn: next tick it stands still in frames 13-16
                if not sprite.sound_count:
                    city.make_sound("Monster")
                    sprite.sound_count = 50 + city.get_random(100)
        else:  # standing frames 13-16 after a turn
            d = 4
            z = (sprite.frame - 13) & 3
            if self._random(city, 4) == 0:
                z = self._MONSTER_NN1[z] if self._random(city, 2) else self._MONSTER_NN2[z]
                d = (z - 1) // 3
                z = (z - 1) % 3

        sprite.frame = min(d * 3 + z + 1, 16)
        sprite.x += self._MONSTER_GX[d]
        sprite.y += self._MONSTER_GY[d]

        if sprite.count > 0:
            sprite.count -= 1

        # getChar(x + xHot, y + yHot): off-map kills; river kills while count lasts.
        tile = self._tile(city, math.floor((sprite.x + 40) / 16), math.floor((sprite.y + 16) / 16))
        if tile == -1 or (tile == _RIVER and sprite.count != 0 and sprite.control == -1):
            sprite.frame = 0
        if sprite.frame:
            self._collide(city, sprite, (TRAIN, SHIP, PLANE, COPTER))
        # C++ destroyMapTile(x + 48, y + 16) runs even if the monster just died.
        self._destroy_tile(city, sprite.x + 48, sprite.y + 16)

    def _move_tornado(self, city, sprite: ClassicSprite) -> None:
        # C++ animation: cycles between frames 1, 2, 3 using flag
        if sprite.frame == 2:
            sprite.frame = 3 if sprite.flag else 1
        else:
            sprite.flag = 1 if sprite.frame == 1 else 0
            sprite.frame = 2

        if sprite.count > 0:
            sprite.count -= 1

        self._collide(city, sprite, (TRAIN, SHIP, PLANE, COPTER))

        # C++ movement: random from 6 options (CDx, CDy)
        z = city.get_random(5)
        sprite.x += (2, 3, 2, 0, -2, -3)[z]
        sprite.y += (-2, 0, 2, 3, 2, 0)[z]
        if self._out_of_map(city, sprite):
            sprite.frame = 0
        if sprite.count != 0 and city.get_random(500) == 0:
            sprite.frame = 0
        self._destroy_tile(city, sprite.x + 48, sprite.y + 40)

    def _destroy_tile(self, city, px: float, py: float) -> None:
        """Port of destroyMapTile: what a monster, a tornado or a wreck does to the tile at a pixel."""
        from .classic_city import BURN_BIT, RIVER, ZONE_BIT, TREEBASE, ROADBASE, LASTROAD, RZB, TINYEXP
        from .classic_city import HPOWER, VPOWER, HRAIL, VRAIL, BRWH, BRWV, BULLBIT, ANIMBIT

        x, y = math.floor(px / 16), math.floor(py / 16)
        if not city.in_bounds(x, y):
            return
        value = city.grid[y][x]
        tile = city.tile_id(value)
        if tile < TREEBASE:
            return
        if not value & BURN_BIT:
            if ROADBASE <= tile <= LASTROAD:
                city.grid[y][x] = RIVER
            return
        if value & ZONE_BIT:
            city._fire_zone(x, y, value)
            if tile > RZB:
                self.generate_explosion_at(px, py)
        if tile in (HPOWER, VPOWER, HRAIL, VRAIL, BRWH, BRWV):
            city.grid[y][x] = RIVER
        else:
            city.grid[y][x] = TINYEXP | BULLBIT | ANIMBIT

    # C++ makeSprite xHot/yHot: collision point offsets in pixels.
    _HOT = {
        TRAIN: (40, -8), SHIP: (48, 0), MONSTER: (40, 16), COPTER: (40, -8),
        PLANE: (48, 16), TORNADO: (40, 36), EXPLOSION: (40, 16),
    }

    _CRASHES = {
        PLANE: "A plane has crashed!", SHIP: "Shipwreck reported!",
        TRAIN: "A train crashed!", COPTER: "A helicopter crashed!",
    }

    def _find(self, kind: str) -> ClassicSprite | None:
        return next((sprite for sprite in self.sprites if sprite.kind == kind and sprite.frame > 0), None)

    def _out_of_map(self, city, sprite: ClassicSprite) -> bool:
        """C spriteNotInBounds."""
        hx, hy = self._HOT[sprite.kind]
        return not city.in_bounds(math.floor((sprite.x + hx) / 16), math.floor((sprite.y + hy) / 16))

    def _explode(self, city, sprite: ClassicSprite) -> None:
        """C explodeSprite: a blast at the collision point, and the news of the crash."""
        hx, hy = self._HOT[sprite.kind]
        px, py = sprite.x + hx, sprite.y + hy
        sprite.frame = 0
        self.generate_explosion_at(px, py)
        city._report(self._CRASHES[sprite.kind], math.floor(px / 16), math.floor(py / 16))
        city.make_sound("ExplosionHigh")
        city.make_sound("Siren")

    def _collide(self, city, sprite: ClassicSprite, kinds: tuple[str, ...]) -> bool:
        """Port of checkSpriteCollision: Manhattan distance < 30 between collision points."""
        if sprite.frame <= 0:
            return False
        hx, hy = self._HOT[sprite.kind]
        px, py = sprite.x + hx, sprite.y + hy
        crashed = False
        for other in tuple(self.sprites):
            if other is sprite or other.kind not in kinds or other.frame <= 0:
                continue
            ox, oy = self._HOT[other.kind]
            if abs(px - (other.x + ox)) + abs(py - (other.y + oy)) < 30:
                self._explode(city, other)
                crashed = True
        return crashed

    @staticmethod
    def _distance(x1: float, y1: float, x2: float, y2: float) -> float:
        """C getDistance: steps across plus steps down."""
        return abs(x2 - x1) + abs(y2 - y1)

    @staticmethod
    def _direction_delta(direction: int) -> tuple[int, int]:
        return ((0, -1), (1, -1), (1, 0), (1, 1), (0, 1), (-1, 1), (-1, 0), (-1, -1))[direction - 1]

    @staticmethod
    def _direction8(x: float, y: float, dest_x: float, dest_y: float) -> int:
        dx, dy = dest_x - x, dest_y - y
        if not dx and not dy:
            return 1
        angle = math.atan2(dx, -dy) % (2 * math.pi)
        return int(round(angle / (math.pi / 4))) % 8 + 1

    @staticmethod
    def _turn_to(current: int, target: int) -> int:
        """C turnTo: one step of eight toward the target, the short way round."""
        if current == target:
            return current
        if current < target:
            step = 1 if target - current < 4 else -1
        else:
            step = -1 if current - target < 4 else 1
        return (current + step - 1) % 8 + 1
