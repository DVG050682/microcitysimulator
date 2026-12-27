"""Zone growth for classic cities: a port of the C++ zone.cpp (doZone and friends).

Every zone centre tile is visited once per scan (see ``grow_zones_in_columns``).
Random numbers follow the C++ calls: ``getRandom(n)`` returns 0 to n, both included,
``getRandom16()`` is ``randrange(65536)`` and ``getRandom16Signed()`` is a
signed 16-bit value. C integer division truncates toward zero, so the helpers
``_cdiv`` and ``_cmod`` reproduce it for the negative tile offsets the original uses.
"""

from __future__ import annotations

# Tile masks and bits (tool.h, micropolis.h).
LOMASK = 0x03FF
ZONEBIT = 0x0400
ANIMBIT = 0x0800
BULLBIT = 0x1000
BURNBIT = 0x2000
CONDBIT = 0x4000
PWRBIT = 0x8000
BLBNCNBIT = BULLBIT | BURNBIT | CONDBIT
BNCNBIT = BURNBIT | CONDBIT
ASCBIT = ANIMBIT | CONDBIT | BURNBIT
REGBIT = CONDBIT | BURNBIT

# Tile numbers.
DIRT = 0
FLOOD = 48
ROADBASE = 64
LASTROAD = 206
RESBASE = 240
FREEZ = 244
LHTHR = 249
HHTHR = 260
RZB = 265
HOSPITAL = 409
CHURCH0 = 418
COMBASE = 423
COMCLR = 427
CZB = 436
INDBASE = 612
INDCLR = 616
IND1 = 621
IZB = 625
IND2, IND3, IND4, IND5 = 641, 644, 649, 650
IND6, IND7, IND8, IND9 = 676, 677, 686, 689
PORTBASE = 693
POWERPLANT = 750
NUCLEAR = 816
SMOKEBASE = 852
CHURCH1BASE = 956
CHURCHES = (CHURCH0, 960, 969, 978, 987, 996, 1005, 1014)
CHURCH7LAST = 1018

# Residential tile arrangement shared by doResOut and buildHouse.
_BRDR = (0, 3, 6, 1, 4, 7, 2, 5, 8)
_HOUSE_DX = (0, -1, 0, 1, -1, 1, -1, 0, 1)
_HOUSE_DY = (0, -1, -1, -1, 0, 0, 1, 1, 1)
_ZONE_DX = (-1, 0, 1, -1, 0, 1, -1, 0, 1)
_ZONE_DY = (-1, -1, -1, 0, 0, 0, 1, 1, 1)
_SIDES = ((0, -1), (1, 0), (0, 1), (-1, 0))


def _cdiv(a: int, b: int) -> int:
    """C integer division (truncates toward zero)."""
    q = abs(a) // abs(b)
    return q if (a >= 0) == (b >= 0) else -q


def _cmod(a: int, b: int) -> int:
    """C remainder (the result takes the sign of the dividend)."""
    return a - b * _cdiv(a, b)


def _rnd(city, n: int) -> int:
    """C getRandom: 0 to n, both included."""
    return city.random.randrange(n + 1)


def _rnd16(city) -> int:
    return city.random.randrange(65536)


def _rnd16s(city) -> int:
    return city.random.randrange(-32768, 32768)


def _inside(city, x: int, y: int) -> bool:
    return city.in_bounds(x, y)


def _land_value(city, x: int, y: int) -> int:
    return city.maps.land_value[y // 2][x // 2]


def _pollution_density(city, x: int, y: int) -> int:
    return city.maps.pollution[y // 2][x // 2]


def _population_density(city, x: int, y: int) -> int:
    return city.maps.population[y // 2][x // 2]


def _inc_rate(city, x: int, y: int, amount: int) -> None:
    """C incRateOfGrowth: rate changes in steps of four, clamped by rate_add."""
    city.maps.rate_add(x, y, amount * 4)


def _land_pollution_value(city, x: int, y: int) -> int:
    land = _land_value(city, x, y) - _pollution_density(city, x, y)
    if land < 30:
        return 0
    if land < 80:
        return 1
    if land < 150:
        return 2
    return 3


def set_zone_power(city, x: int, y: int) -> bool:
    """C setZonePower: copy the power grid into the PWRBIT of a zone centre."""
    value = city.grid[y][x]
    tile = value & LOMASK
    if tile in (NUCLEAR, POWERPLANT) or (x, y) in city.power_grid:
        city.grid[y][x] = value | PWRBIT
        return True
    city.grid[y][x] = value & ~PWRBIT
    return False


def zone_plop(city, x: int, y: int, base: int) -> bool:
    """C zonePlop: lay a 3x3 zone around (x, y); refused if a fire or flood is next to it."""
    for dx, dy in zip(_ZONE_DX, _ZONE_DY):
        xx, yy = x + dx, y + dy
        if _inside(city, xx, yy):
            tile = city.grid[yy][xx] & LOMASK
            if FLOOD <= tile < ROADBASE:
                return False
    for index, (dx, dy) in enumerate(zip(_ZONE_DX, _ZONE_DY)):
        xx, yy = x + dx, y + dy
        if _inside(city, xx, yy):
            city.grid[yy][xx] = base + index + BNCNBIT
    set_zone_power(city, x, y)
    city.grid[y][x] |= ZONEBIT | BULLBIT
    return True


def _res_plop(city, x: int, y: int, den: int, value: int) -> None:
    zone_plop(city, x, y, ((value * 4 + den) * 9) + RZB - 4)


def _com_plop(city, x: int, y: int, den: int, value: int) -> None:
    zone_plop(city, x, y, ((value * 5) + den) * 9 + CZB - 4)


def _ind_plop(city, x: int, y: int, den: int, value: int) -> None:
    zone_plop(city, x, y, ((value * 4) + den) * 9 + IND1)


# Population of a tile, as doResidential / doCommercial / doIndustrial read it.
def res_zone_pop(tile: int) -> int:
    return _cmod(_cdiv(tile - RZB, 9), 4) * 8 + 16


def com_zone_pop(tile: int) -> int:
    if tile == COMCLR:
        return 0
    return _cmod(_cdiv(tile - CZB, 9), 5) + 1


def ind_zone_pop(tile: int) -> int:
    if tile == INDCLR:
        return 0
    return _cmod(_cdiv(tile - IZB, 9), 4) + 1


def free_pop(city, x: int, y: int) -> int:
    """C doFreePop: count house tiles in the 3x3 around an empty residential lot."""
    count = 0
    for xx in range(x - 1, x + 2):
        for yy in range(y - 1, y + 2):
            if _inside(city, xx, yy) and LHTHR <= (city.grid[yy][xx] & LOMASK) <= HHTHR:
                count += 1
    return count


def _eval_lot(city, x: int, y: int) -> int:
    z = city.grid[y][x] & LOMASK
    if z and (z < RESBASE or z > RESBASE + 8):
        return -1
    score = 1
    for dx, dy in _SIDES:
        xx, yy = x + dx, y + dy
        if _inside(city, xx, yy) and city.grid[yy][xx] != DIRT and (city.grid[yy][xx] & LOMASK) <= LASTROAD:
            score += 1
    return score


def _build_house(city, x: int, y: int, value: int) -> None:
    """C buildHouse: put a house on the best of the eight lots around a free centre."""
    best = 0
    hscore = 0
    for z in range(1, 9):
        xx, yy = x + _HOUSE_DX[z], y + _HOUSE_DY[z]
        if _inside(city, xx, yy):
            score = _eval_lot(city, xx, yy)
            if score != 0:
                if score > hscore:
                    hscore = score
                    best = z
                if score == hscore and (_rnd16(city) & 7) == 0:
                    best = z
    if best:
        xx, yy = x + _HOUSE_DX[best], y + _HOUSE_DY[best]
        if _inside(city, xx, yy):
            city.grid[yy][xx] = 249 + BLBNCNBIT + _rnd(city, 2) + value * 3  # HOUSE = 249


def _eval_res(city, x: int, y: int, traffic: int) -> int:
    if traffic < 0:
        return -3000
    value = _land_value(city, x, y) - _pollution_density(city, x, y)
    value = 0 if value < 0 else min(value * 32, 6000)
    return value - 3000


def _eval_com(city, x: int, y: int, traffic: int) -> int:
    if traffic < 0:
        return -3000
    return city.maps.commercial_rate[y // 8][x // 8]


def _eval_ind(traffic: int) -> int:
    return -1000 if traffic < 0 else 0


def _res_out(city, x: int, y: int, pop: int, value: int) -> None:
    if pop == 0:
        return
    if pop > 16:
        _res_plop(city, x, y, _cdiv(pop - 24, 8), value)
        _inc_rate(city, x, y, -8)
        return
    if pop == 16:
        _inc_rate(city, x, y, -8)
        city.grid[y][x] = FREEZ | BLBNCNBIT | ZONEBIT
        for xx in range(x - 1, x + 2):
            for yy in range(y - 1, y + 2):
                if _inside(city, xx, yy) and (city.grid[yy][xx] & LOMASK) != FREEZ:
                    city.grid[yy][xx] = LHTHR + value + _rnd(city, 2) + BLBNCNBIT
        return
    _inc_rate(city, x, y, -1)
    z = 0
    for xx in range(x - 1, x + 2):
        for yy in range(y - 1, y + 2):
            if _inside(city, xx, yy):
                if LHTHR <= (city.grid[yy][xx] & LOMASK) <= HHTHR:
                    city.grid[yy][xx] = _BRDR[z] + BLBNCNBIT + FREEZ - 4
                    return
            z += 1


def _res_in(city, x: int, y: int, pop: int, value: int) -> None:
    if _pollution_density(city, x, y) > 128:
        return
    if (city.grid[y][x] & LOMASK) == FREEZ:
        if pop < 8:
            _build_house(city, x, y, value)
            _inc_rate(city, x, y, 1)
            return
        if _population_density(city, x, y) > 64:
            _res_plop(city, x, y, 0, value)
            _inc_rate(city, x, y, 8)
        return
    if pop < 40:
        _res_plop(city, x, y, pop // 8 - 1, value)
        _inc_rate(city, x, y, 8)


def _com_in(city, x: int, y: int, pop: int, value: int) -> None:
    if pop > (_land_value(city, x, y) >> 5):
        return
    if pop < 5:
        _com_plop(city, x, y, pop, value)
        _inc_rate(city, x, y, 8)


def _com_out(city, x: int, y: int, pop: int, value: int) -> None:
    if pop > 1:
        _com_plop(city, x, y, pop - 2, value)
        _inc_rate(city, x, y, -8)
        return
    if pop == 1:
        zone_plop(city, x, y, COMBASE)
        _inc_rate(city, x, y, -8)


def _ind_in(city, x: int, y: int, pop: int, value: int) -> None:
    if pop < 4:
        _ind_plop(city, x, y, pop, value)
        _inc_rate(city, x, y, 8)


def _ind_out(city, x: int, y: int, pop: int, value: int) -> None:
    if pop > 1:
        _ind_plop(city, x, y, pop - 2, value)
        _inc_rate(city, x, y, -8)
        return
    if pop == 1:
        zone_plop(city, x, y, INDBASE)
        _inc_rate(city, x, y, -8)


def make_hospital(city, x: int, y: int) -> None:
    """C makeHospital: build the hospital or church that the city currently lacks."""
    if city.need_hospital > 0:
        zone_plop(city, x, y, HOSPITAL - 4)
        city.need_hospital = 0
        return
    if city.need_church > 0:
        church_type = _rnd(city, 7)  # eight kinds, 0 to 7
        tile = CHURCH0 if church_type == 0 else CHURCHES[1] + (church_type - 1) * 9
        zone_plop(city, x, y, tile - 4)
        city.need_church = 0


def _set_smoke(city, x: int, y: int, zone_power: bool) -> None:
    """C setSmoke: animate the smoke tile of an industrial building."""
    ani_this = (True, False, True, True, False, False, True, True)
    dx1 = (-1, 0, 1, 0, 0, 0, 0, 1)
    dy1 = (-1, 0, -1, -1, 0, 0, -1, -1)
    ani_a = (0, 0, 32, 40, 0, 0, 48, 56)
    ani_b = (0, 0, 36, 44, 0, 0, 52, 60)
    ani_c = (IND1, 0, IND2, IND4, 0, 0, IND6, IND8)
    ani_d = (IND1, 0, IND3, IND5, 0, 0, IND7, IND9)
    tile = city.grid[y][x] & LOMASK
    if tile < IZB:
        return
    z = ((tile - IZB) >> 3) & 7
    if not ani_this[z]:
        return
    xx, yy = x + dx1[z], y + dy1[z]
    if not _inside(city, xx, yy):
        return
    if zone_power:
        if (city.grid[yy][xx] & LOMASK) == ani_c[z]:
            # The original assigns twice (C zone.cpp setSmoke); the second value (table B) is the one kept.
            city.grid[yy][xx] = ASCBIT | (SMOKEBASE + ani_a[z])
            city.grid[yy][xx] = ASCBIT | (SMOKEBASE + ani_b[z])
    elif (city.grid[yy][xx] & LOMASK) > ani_c[z]:
        city.grid[yy][xx] = REGBIT | ani_d[z]


def _do_residential(city, x: int, y: int, zone_power: bool) -> None:
    tile = city.grid[y][x] & LOMASK
    tpop = free_pop(city, x, y) if tile == FREEZ else res_zone_pop(tile)
    city._census_work["residential"] += tpop
    city.zone_counts["residential"] += 1
    traffic = city.make_traffic(x, y, "commercial") if tpop > _rnd(city, 35) else 1
    if traffic == -1:
        _res_out(city, x, y, tpop, _land_pollution_value(city, x, y))
        return
    if tile == FREEZ or (_rnd16(city) & 7) == 0:
        zscore = city.res_valve + _eval_res(city, x, y, traffic)
        if not zone_power:
            zscore = -500
        if zscore > -350 and zscore - 26380 > _rnd16s(city):
            if tpop == 0 and (_rnd16(city) & 3) == 0:
                make_hospital(city, x, y)
                return
            _res_in(city, x, y, tpop, _land_pollution_value(city, x, y))
            return
        if zscore < 350 and zscore + 26380 < _rnd16s(city):
            _res_out(city, x, y, tpop, _land_pollution_value(city, x, y))


def _do_commercial(city, x: int, y: int, zone_power: bool) -> None:
    tile = city.grid[y][x] & LOMASK
    tpop = com_zone_pop(tile)
    city._census_work["commercial"] += tpop
    city.zone_counts["commercial"] += 1
    traffic = city.make_traffic(x, y, "industrial") if tpop > _rnd(city, 5) else 1
    if traffic == -1:
        _com_out(city, x, y, tpop, _land_pollution_value(city, x, y))
        return
    if (_rnd16(city) & 7) == 0:
        zscore = city.com_valve + _eval_com(city, x, y, traffic)
        if not zone_power:
            zscore = -500
        if traffic and zscore > -350 and zscore - 26380 > _rnd16s(city):
            _com_in(city, x, y, tpop, _land_pollution_value(city, x, y))
            return
        if zscore < 350 and zscore + 26380 < _rnd16s(city):
            _com_out(city, x, y, tpop, _land_pollution_value(city, x, y))


def _do_industrial(city, x: int, y: int, zone_power: bool) -> None:
    _set_smoke(city, x, y, zone_power)
    tile = city.grid[y][x] & LOMASK
    tpop = ind_zone_pop(tile)
    city._census_work["industrial"] += tpop
    city.zone_counts["industrial"] += 1
    traffic = city.make_traffic(x, y, "residential") if tpop > _rnd(city, 5) else 1
    if traffic == -1:
        _ind_out(city, x, y, tpop, _rnd16(city) & 1)
        return
    if (_rnd16(city) & 7) == 0:
        zscore = city.ind_valve + _eval_ind(traffic)
        if not zone_power:
            zscore = -500
        if zscore > -350 and zscore - 26380 > _rnd16s(city):
            _ind_in(city, x, y, tpop, _rnd16(city) & 1)
            return
        if zscore < 350 and zscore + 26380 < _rnd16s(city):
            _ind_out(city, x, y, tpop, _rnd16(city) & 1)


def _do_hospital_church(city, x: int, y: int) -> None:
    tile = city.grid[y][x] & LOMASK
    if tile == HOSPITAL:
        city.hospital_pop += 1
        if (city.city_time & 15) == 0:
            city._repair_zone(x, y, HOSPITAL, 3)
        if city.need_hospital == -1 and _rnd(city, 20) == 0:
            zone_plop(city, x, y, RESBASE)  # too many hospitals: remove this one
    elif tile in CHURCHES:
        city.church_pop += 1
        if (city.city_time & 15) == 0:
            city._repair_zone(x, y, tile, 3)
        if city.need_church == -1 and _rnd(city, 20) == 0:
            zone_plop(city, x, y, RESBASE)  # too many churches: remove this one


def do_zone(city, x: int, y: int) -> None:
    """C doZone: dispatch one zone centre tile to its handler."""
    zone_power = set_zone_power(city, x, y)  # recompute_power has counted it already
    value = city.grid[y][x]
    tile = value & LOMASK
    if PORTBASE < tile < CHURCH1BASE:
        city._do_special_zone(x, y, value)
    elif tile < HOSPITAL:
        _do_residential(city, x, y, zone_power)
    elif tile < COMBASE or CHURCH1BASE <= tile <= CHURCH7LAST:
        _do_hospital_church(city, x, y)
    elif tile < INDBASE:
        _do_commercial(city, x, y, zone_power)
    elif tile < CHURCH1BASE:
        _do_industrial(city, x, y, zone_power)


def update_needs(city) -> None:
    """C take10Census: hospitals and churches are needed in proportion to the population."""
    res_scaled = city._census_work["residential"] >> 8
    if city.hospital_pop < res_scaled:
        city.need_hospital = 1
    elif city.hospital_pop > res_scaled:
        city.need_hospital = -1
    else:
        city.need_hospital = 0
    faithful = res_scaled  # C faith is 0 in this engine, so the target is the same
    if city.church_pop < faithful:
        city.need_church = 1
    elif city.church_pop > faithful:
        city.need_church = -1
    else:
        city.need_church = 0


def update_caps(city) -> None:
    """C sendMessages' resCap/comCap/indCap: stop valves that need a stadium, airport or seaport."""
    census = city._census_work
    city.res_cap = census["residential"] > 500 and city.stadium_pop == 0
    city.ind_cap = census["industrial"] > 70 and city.seaport_pop == 0
    city.com_cap = census["commercial"] > 100 and city.airport_pop == 0


def grow_zones_in_columns(city, start_x: int, end_x: int) -> None:
    """Visit every zone centre in the given columns, as the C mapScan does."""
    for x in range(max(0, start_x), min(len(city.grid[0]), end_x)):
        for y in range(len(city.grid)):
            if city.grid[y][x] & ZONEBIT:
                do_zone(city, x, y)
