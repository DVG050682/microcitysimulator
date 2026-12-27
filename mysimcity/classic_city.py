"""Classic Micropolis map data and editing tools, in native tile IDs."""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path
import random
import struct

from .classic_evaluate import CITY_CLASSES, city_class_for, city_evaluation


MAP_WIDTH = 120
MAP_HEIGHT = 100
TILE_MASK = 0x03FF
POWER_BIT = 0x8000
ZONE_BIT = 0x0400
BULLDOZE_BIT = 0x1000
BURN_BIT = 0x2000
CONDUCTIVE_BIT = 0x4000
ANIMATION_BIT = 0x0800
BUILDING_BIT = BURN_BIT | CONDUCTIVE_BIT

HISTORY_BYTES = 6 * 480
MISC_HISTORY_BYTES = 240
MAP_OFFSET = HISTORY_BYTES + MISC_HISTORY_BYTES
MAP_BYTES = MAP_WIDTH * MAP_HEIGHT * 2
CLASSIC_CITY_BYTES = MAP_OFFSET + MAP_BYTES
CLASSIC_CITY_MOP_BYTES = CLASSIC_CITY_BYTES + MAP_BYTES

DIRT = 0
RIVER = 2
WATER_HIGH_TILE = 20
TREE_FIRST = 21
TREE_LAST = 43
ROAD_FIRST = 64
C_POWER_BASE = 208  # C POWERBASE (HPOWER): road tiles are 64..207
HTRF_BASE = 144  # C HTRFBASE: first high-traffic road tile
RAIL_FIRST = 224  # C RAILBASE (HRAIL)
RAIL_LAST = 238  # C LASTRAIL
ROAD_LAST = 206
ROAD_TILE = 66
POWER_FIRST = 208
POWER_LAST = 222
HORIZONTAL_POWER = 210
VERTICAL_POWER = 211
HORIZONTAL_ROAD_POWER = 77
VERTICAL_ROAD_POWER = 78
HORIZONTAL_BRIDGE = 64
VERTICAL_BRIDGE = 65
HORIZONTAL_RAIL_BRIDGE = 224
VERTICAL_RAIL_BRIDGE = 225
LAND_RAIL_FIRST = 226
LAND_RAIL_LAST = 236
HORIZONTAL_RAIL_ROAD = 237
VERTICAL_RAIL_ROAD = 238
RAIL_CONNECTION_TILES = (
    226, 227, 226, 228,
    227, 227, 229, 233,
    226, 231, 226, 232,
    230, 235, 234, 236,
)
RAIL_DIRECTION_MASKS = {
    221: 0b1010, 222: 0b0101, 224: 0b1010, 225: 0b0101,
    226: 0b1010, 227: 0b0101, 228: 0b0011, 229: 0b0110,
    230: 0b1100, 231: 0b1001, 232: 0b1011, 233: 0b0111,
    234: 0b1110, 235: 0b1101, 236: 0b1111,
    237: 0b1010, 238: 0b0101,
}
ROAD_DIRECTION_MASKS = {
    64: 0b1010, 65: 0b0101, 66: 0b1010, 67: 0b0101,
    68: 0b0011, 69: 0b0110, 70: 0b1100, 71: 0b1001,
    72: 0b1011, 73: 0b0111, 74: 0b1110, 75: 0b1101,
    76: 0b1111, 77: 0b1010, 78: 0b0101,
    237: 0b0101, 238: 0b1010,
}

RESIDENTIAL_EMPTY = 240
COMMERCIAL_EMPTY = 423
INDUSTRIAL_EMPTY = 612

TREEBASE = 21
ROADBASE = 64
LASTROAD = 206
RZB = 265
TINYEXP = 860
SOMETINYEXP = 864  # C: from here on, debris that has finished exploding
LASTTINYEXP = 867
BULLBIT = 0x1000
ANIMBIT = 0x0800
BRWH = 79  # open drawbridge over a horizontal road
BRWV = 95  # open drawbridge over a vertical road
HBRDG = (828, 829, 830, 831)  # raised pieces of the horizontal drawbridge
VBRDG = (948, 949, 950, 951)
FOUNTAIN = 840
HPOWER = 208
VPOWER = 209
HRAIL = 224
VRAIL = 225

RESIDENTIAL_DEVELOPED = 265
COMMERCIAL_DEVELOPED = 436
INDUSTRIAL_DEVELOPED = 621
COAL_BASE = 745
COAL_CENTER = 750
NUCLEAR_CENTER = 816
RESIDENTIAL_CENTER = 265
COMMERCIAL_CLEAR = 427
COMMERCIAL_CENTER = 436
INDUSTRIAL_CLEAR = 616
INDUSTRIAL_CENTER = 625
MAX_TRAFFIC_DISTANCE = 30

RUBBLE_FIRST = 44
FLOOD_FIRST = 48
RADIOACTIVE_FIRST = 52
FIRE_FIRST = 56
FIRE_LAST = 63
INDUSTRIAL_CENTER_LIMIT = 625
PORT_BASE = 693
SEAPORT_TILE = 698
AIRPORT_TILE = 716
RADAR_TILE = 711
RADAR_ANIM_FIRST = 832
POWER_PLANT_TILE = 750
NUCLEAR_PLANT_TILE = 816
FIRE_STATION_TILE = 765
POLICE_STATION_TILE = 774
STADIUM_TILE = 784
FULL_STADIUM_TILE = 800
CHURCH1_BASE = 956
COAL_SMOKE_TILES = (916, 920, 924, 928)
COAL_SMOKE_OFFSETS = ((1, -1), (2, -1), (1, 0), (2, 0))
MELTDOWN_TABLE = (30_000, 20_000, 10_000)
# C++ constants used by disasters.cpp / sprite.cpp.
CHANNEL = 4
WATER_HIGH = 20          # LASTRIVEDGE
WOODS5 = 43
RESBASE = 240            # first empty residential tile
HOUSE = 249              # LHTHR: first house tile
LASTZONE = 826
DISASTER_CHANCE = (10 * 48, 5 * 48, 60)  # doDisasters DisChance, per game level
GAME_LEVELS = ("easy", "medium", "hard")
START_FUNDS = (20_000, 10_000, 5_000)  # setGameLevelFunds
TRAFFIC_TILES = (64, 80, 144)  # first road tile without, with light and with heavy traffic

# C doBridge: (dx, dy, open tile, closed tile) for the seven tiles of a drawbridge.
HORIZONTAL_DRAWBRIDGE = (
    (-2, -1, HBRDG[1] | BULLBIT, RIVER), (2, -1, HBRDG[3] | BULLBIT, RIVER),
    (-2, 0, HBRDG[0] | BULLBIT, 64 | BULLBIT), (-1, 0, RIVER, 64 | BULLBIT),
    (0, 0, BRWH | BULLBIT, 64 | BULLBIT), (1, 0, RIVER, 64 | BULLBIT),
    (2, 0, HBRDG[2] | BULLBIT, 64 | BULLBIT),
)
VERTICAL_DRAWBRIDGE = (
    (0, -2, VBRDG[0] | BULLBIT, 65 | BULLBIT), (1, -2, VBRDG[1] | BULLBIT, RIVER),
    (0, -1, RIVER, 65 | BULLBIT), (0, 0, BRWV | BULLBIT, 65 | BULLBIT),
    (0, 1, RIVER, 65 | BULLBIT), (0, 2, VBRDG[2] | BULLBIT, 65 | BULLBIT),
    (1, 2, VBRDG[3] | BULLBIT, RIVER),
)

# Scenarios (C++ enum Scenario). A scenario city is recognised by its file name.
SC_NONE, SC_DULLSVILLE, SC_SAN_FRANCISCO, SC_HAMBURG = 0, 1, 2, 3
# C simulate.cpp scoreWaitTable: ticks to wait before the scenario is judged
SCENARIO_SCORE_WAIT = (0, 30 * 48, 5 * 48, 5 * 48, 10 * 48, 5 * 48, 10 * 48, 5 * 48, 10 * 48)
SC_BERN, SC_TOKYO, SC_DETROIT, SC_BOSTON, SC_RIO = 4, 5, 6, 7, 8
SCENARIO_FILES = {
    "scenario_dullsville": SC_DULLSVILLE, "scenario_san_francisco": SC_SAN_FRANCISCO,
    "scenario_hamburg": SC_HAMBURG, "scenario_bern": SC_BERN, "scenario_tokyo": SC_TOKYO,
    "scenario_detroit": SC_DETROIT, "scenario_boston": SC_BOSTON,
    "scenario_rio_de_janeiro": SC_RIO,
}
# (disaster countdown, start year, start funds) from simLoadInit and loadScenario.
SCENARIO_SETUP = {
    SC_DULLSVILLE: (2, 1900, 5_000),
    SC_SAN_FRANCISCO: (10, 1906, 20_000),
    SC_HAMBURG: (4 * 10, 1944, 20_000),
    SC_BERN: (20, 1965, 20_000),
    SC_TOKYO: (3, 1957, 20_000),
    SC_DETROIT: (5, 1972, 20_000),
    SC_BOSTON: (5, 2010, 20_000),
    SC_RIO: (2 * 48, 2047, 20_000),
}
FOOTBALL_TILES = (932, 940)

ROAD_CONNECTION_TILES = (
    66, 67, 66, 68,
    67, 67, 69, 73,
    66, 71, 66, 72,
    70, 75, 74, 76,
)
POWER_CONNECTION_TILES = (
    210, 211, 210, 212,
    211, 211, 213, 217,
    210, 215, 210, 216,
    214, 219, 218, 220,
)


class CityTool(StrEnum):
    RESIDENTIAL = "residential"
    COMMERCIAL = "commercial"
    INDUSTRIAL = "industrial"
    FIRE = "fire"
    POLICE = "police"
    QUERY = "query"
    WIRE = "wire"
    BULLDOZER = "bulldozer"
    RAIL = "rail"
    ROAD = "road"
    STADIUM = "stadium"
    PARK = "park"
    SEAPORT = "seaport"
    COAL = "coal"
    NUCLEAR = "nuclear"
    AIRPORT = "airport"


@dataclass(frozen=True, slots=True)
class ToolSpec:
    label: str
    icon: str
    cost: int
    size: int = 1
    base_tile: int | None = None


TOOL_SPECS: dict[CityTool, ToolSpec] = {
    CityTool.RESIDENTIAL: ToolSpec("Residential", "icres.png", 100, 3, 240),
    CityTool.COMMERCIAL: ToolSpec("Commercial", "iccom.png", 100, 3, 423),
    CityTool.INDUSTRIAL: ToolSpec("Industrial", "icind.png", 100, 3, 612),
    CityTool.FIRE: ToolSpec("Fire department", "icfire.png", 500, 3, 761),
    CityTool.POLICE: ToolSpec("Police department", "icpol.png", 500, 3, 770),
    CityTool.QUERY: ToolSpec("Query", "icqry.png", 0),
    CityTool.WIRE: ToolSpec("Power line", "icwire.png", 5),
    CityTool.BULLDOZER: ToolSpec("Bulldozer", "icdozr.png", 1),
    CityTool.RAIL: ToolSpec("Rail", "icrail.png", 20),
    CityTool.ROAD: ToolSpec("Road", "icroad.png", 10),
    CityTool.STADIUM: ToolSpec("Stadium", "icstad.png", 5_000, 4, 779),
    CityTool.PARK: ToolSpec("Park", "icpark.png", 10),
    CityTool.SEAPORT: ToolSpec("Seaport", "icseap.png", 3_000, 4, 693),
    CityTool.COAL: ToolSpec("Coal power", "iccoal.png", 3_000, 4, COAL_BASE),
    CityTool.NUCLEAR: ToolSpec("Nuclear power", "icnuc.png", 5_000, 4, 811),
    CityTool.AIRPORT: ToolSpec("Airport", "icairp.png", 10_000, 6, 709),
}


@dataclass(frozen=True, slots=True)
class ToolResult:
    success: bool
    message: str
    cost: int = 0


class ClassicCity:
    """One 120x100 Micropolis city using the engine's raw 16-bit cells."""

    def __init__(self, path: Path, data: bytes, grid: list[list[int]]) -> None:
        self.source_path = path
        self.name = path.stem.replace("_", " ").title()
        self._file_data = bytearray(data)
        self._history_arrays = [
            list(struct.unpack_from(">240h", data, index * 480))
            for index in range(6)
        ]
        self.grid = grid
        self._infrastructure_underlay: dict[tuple[int, int], int] = {}
        self.mop_grid = [[0] * MAP_WIDTH for _ in range(MAP_HEIGHT)]
        self._has_mop = len(data) == CLASSIC_CITY_MOP_BYTES
        if self._has_mop:
            mop_words = struct.unpack_from(f">{MAP_WIDTH * MAP_HEIGHT}H", data, CLASSIC_CITY_BYTES)
            self.mop_grid = [
                [mop_words[x * MAP_HEIGHT + y] for x in range(MAP_WIDTH)]
                for y in range(MAP_HEIGHT)
            ]
        self.city_time = struct.unpack_from(">I", data, HISTORY_BYTES + 16)[0]
        self.funds = struct.unpack_from(">I", data, HISTORY_BYTES + 100)[0]
        self.tax_rate = struct.unpack_from(">h", data, HISTORY_BYTES + 112)[0]
        if not 0 <= self.tax_rate <= 20:
            self.tax_rate = 7
        self.auto_budget = bool(struct.unpack_from(">h", data, HISTORY_BYTES + 106)[0])
        self.police_percent = self._read_funding_percent(data, 58)
        self.fire_percent = self._read_funding_percent(data, 60)
        self.road_percent = self._read_funding_percent(data, 62)
        self.road_fund = self.police_fund = self.fire_fund = 0
        self.tax_fund = 0
        self.road_spend = self.police_spend = self.fire_spend = 0
        self.road_effect = 32
        self.police_effect = self.fire_effect = 1_000
        self.cash_flow = 0
        self.res_valve = struct.unpack_from(">h", data, HISTORY_BYTES + 10)[0]
        self.com_valve = struct.unpack_from(">h", data, HISTORY_BYTES + 12)[0]
        self.ind_valve = struct.unpack_from(">h", data, HISTORY_BYTES + 14)[0]
        self.game_level = struct.unpack_from(">h", data, HISTORY_BYTES + 30)[0]
        if not 0 <= self.game_level <= 2:  # C simLoadInit: anything else means easy
            self.game_level = 0
        self.crime_ramp = struct.unpack_from(">h", data, HISTORY_BYTES + 20)[0]
        self.pollution_ramp = struct.unpack_from(">h", data, HISTORY_BYTES + 22)[0]
        self.auto_bulldoze = True  # C options, set by the interface and written to the file
        self.auto_goto = True
        self.enable_sound = True
        self.phase = 0
        self.sim_cycle = 0
        self._census_work = {"residential": 0, "commercial": 0, "industrial": 0}
        self.last_census = self._census_work.copy()
        self.last_tax_income = 0
        self.power_grid: set[tuple[int, int]] = set()
        self.power_capacity = 0
        self.power_used = 0
        self.power_shortage = False
        # C evaluate.cpp state; cityEvaluation runs at each tax period (see classic_evaluate).
        self.problem_order: list[int] = [7] * 4  # 7 = no problem (CVP_NUMPROBLEMS)
        self.problem_votes: list[int] = [0] * 7
        self.city_score = struct.unpack_from(">h", data, HISTORY_BYTES + 34)[0]
        if not 1 <= self.city_score <= 999:
            self.city_score = 500
        self.city_score_delta = 0
        self.city_yes = 50
        self._initial_evaluation = True  # C doInitialEval
        self.city_pop = 0
        self.city_pop_delta = 0
        self.assessed_value = 0
        self.powered_zone_count = 0
        self.unpowered_zone_count = 0
        self.road_total = 0
        self.rail_total = 0
        self.total_pop = 1  # C totalPop, refreshed with the valves
        self.zone_counts = {"residential": 0, "commercial": 0, "industrial": 0}
        self.last_growth_pop = 0  # C cityPopLast
        self.last_growth_news = ""  # C categoryLast
        self.pending_messages: list[str] = []
        self.minor_messages: list[str] = []  # shown only when nothing else is on screen
        self.pending_sounds: list[str] = []
        self.traffic_random_state = 1989
        self.random = random.Random(1989)
        self.enable_disasters = True
        self.flood_count = 0
        self.hospital_pop = 0
        self.church_pop = 0
        self.need_hospital = 0
        self.need_church = 0
        self.res_cap = self.com_cap = self.ind_cap = False
        self.scenario = SC_NONE
        self.disaster_event = SC_NONE
        self.disaster_wait = 0
        self.score_type = SC_NONE  # scenario being judged (C scoreType)
        self.score_wait = 0  # ticks left before the judgement (C scoreWait)
        self.scenario_result: str | None = None  # 'won' or 'lost' once judged
        self.traffic_average = 0
        self.focus_request: tuple[int, int] | None = None  # tile the view should jump to
        self.fire_pop = 0
        self.coal_power_pop = 0
        self.nuclear_power_pop = 0
        self.fire_station_pop = 0
        self.police_station_pop = 0
        self.stadium_pop = 0
        self.airport_pop = 0
        self.seaport_pop = 0
        from .classic_sprites import ClassicSpriteManager
        self.sprites = ClassicSpriteManager()
        self.last_message = f"Loaded {self.name}"
        self.recompute_power()
        from .classic_maps import ClassicCityMaps

        self.maps = ClassicCityMaps()
        self._place_station_effects()
        self.maps.initialize(self)
        self._estimate_budget_census()
        self.recalculate_budget_funds()

    @classmethod
    def load(cls, path: Path) -> ClassicCity:
        data = path.read_bytes()
        if len(data) not in (CLASSIC_CITY_BYTES, CLASSIC_CITY_MOP_BYTES):
            raise ValueError(f"Unsupported city file size: {len(data)} bytes")

        words = struct.unpack_from(f">{MAP_WIDTH * MAP_HEIGHT}H", data, MAP_OFFSET)
        grid = [
            [words[x * MAP_HEIGHT + y] for x in range(MAP_WIDTH)]
            for y in range(MAP_HEIGHT)
        ]
        city = cls(path, data, grid)
        scenario = SCENARIO_FILES.get(path.stem.lower(), SC_NONE)
        if scenario != SC_NONE:
            city._start_scenario(scenario)
        return city

    def _start_scenario(self, scenario: int) -> None:
        """C++ loadScenario + simLoadInit: easy level, start year and funds, disaster countdown."""
        wait, year, funds = SCENARIO_SETUP[scenario]
        self.scenario = scenario
        self.disaster_event = scenario
        self.disaster_wait = wait
        self.score_type = scenario
        self.score_wait = SCENARIO_SCORE_WAIT[scenario]
        self.game_level = 0
        self.tax_rate = 7
        self.funds = funds
        self.city_time = (year - 1900) * 48 + 2

    @classmethod
    def load_default(cls, cities_dir: Path) -> ClassicCity:
        for name in ("happisle.cty", "haight.cty", "scenario_dullsville.cty"):
            path = cities_dir / name
            if path.exists():
                return cls.load(path)
        raise FileNotFoundError(f"No Micropolis .cty maps found in {cities_dir}")

    @classmethod
    def generate_new(cls, seed: int | None = None, name: str = "New City", level: int = 0) -> ClassicCity:
        """Create an untouched city: generated terrain, and the funds of the chosen level."""
        from .classic_generate import generate_map

        if seed is None:
            seed = random.SystemRandom().getrandbits(32)
        grid = generate_map(MAP_WIDTH, MAP_HEIGHT, seed)
        data = bytearray(CLASSIC_CITY_BYTES)
        struct.pack_into(">240h", data, 5 * 480, *[128] * 240)  # C initSimMemory: cash history at zero
        struct.pack_into(">h", data, HISTORY_BYTES + 30, level)
        struct.pack_into(">h", data, HISTORY_BYTES + 112, 7)
        for index in (58, 60, 62):
            struct.pack_into(">I", data, HISTORY_BYTES + index * 2, 65_536)

        city = cls(Path(f"{name.lower().replace(' ', '_')}.cty"), bytes(data), grid)
        city.name = name
        city.city_time = 0
        city.funds = START_FUNDS[level]
        city.tax_rate = 7
        city.road_percent = city.fire_percent = city.police_percent = 1.0
        city.auto_budget = True
        city.random.seed(seed)
        city.traffic_random_state = seed & 0xFFFFFFFF
        city.maps.initialize(city)
        city._estimate_budget_census()
        city.recalculate_budget_funds()
        return city

    @property
    def year(self) -> int:
        return 1900 + self.city_time // 48

    @property
    def month(self) -> int:
        return (self.city_time // 4) % 12 + 1

    @property
    def population_estimate(self) -> int:
        population = self.zone_population
        return (population["residential"] + 8 * (population["commercial"] + population["industrial"])) * 20

    @property
    def city_class(self) -> str:
        return city_class_for(self.city_pop)

    @property
    def zone_population(self) -> dict[str, int]:
        population = {"residential": 0, "commercial": 0, "industrial": 0}
        for y, row in enumerate(self.grid):
            for x, value in enumerate(row):
                if not value & ZONE_BIT:
                    continue
                decoded = self._decode_zone_population(self.tile_id(value))
                if decoded == ("residential", 0):  # an empty lot can have single houses
                    decoded = "residential", self._count_houses(x, y)
                if decoded is not None:
                    kind, residents = decoded
                    population[kind] += residents
        return population

    @staticmethod
    def _decode_zone_population(tile_id: int) -> tuple[str, int] | None:
        if tile_id == 244:
            return "residential", 0
        if 265 <= tile_id <= 404:
            density = ((tile_id - 265) // 9) % 4
            return "residential", density * 8 + 16
        if tile_id == 427:
            return "commercial", 0
        if 436 <= tile_id <= 609:
            density = ((tile_id - 436) // 9) % 5 + 1
            return "commercial", density
        if tile_id == 616:
            return "industrial", 0
        if 625 <= tile_id <= 692:
            density = ((tile_id - 625) // 9) % 4 + 1
            return "industrial", density
        return None

    def _count_houses(self, x: int, y: int) -> int:
        from .classic_zones import free_pop
        return free_pop(self, x, y)

    @property
    def tool_order(self) -> tuple[CityTool, ...]:
        return (
            CityTool.BULLDOZER, CityTool.PARK,
            CityTool.RESIDENTIAL, CityTool.COMMERCIAL,
            CityTool.INDUSTRIAL, CityTool.FIRE,
            CityTool.POLICE, CityTool.QUERY,
            CityTool.RAIL, CityTool.ROAD,
            CityTool.WIRE, CityTool.COAL,
            CityTool.STADIUM, CityTool.AIRPORT,
            CityTool.SEAPORT, CityTool.NUCLEAR,
        )

    def tile(self, x: int, y: int) -> int:
        if not self.in_bounds(x, y):
            return DIRT
        return self.grid[y][x]

    @staticmethod
    def tile_id(value: int) -> int:
        return value & TILE_MASK

    @staticmethod
    def _neutralize_road(tile_id: int) -> int:
        """C neutralizeRoad: the same piece of road without its traffic."""
        if 64 <= tile_id <= 207:
            return (tile_id & 0x000F) + 64
        return tile_id

    @staticmethod
    def in_bounds(x: int, y: int) -> bool:
        return 0 <= x < MAP_WIDTH and 0 <= y < MAP_HEIGHT

    def save(self, path: Path) -> None:
        data = bytearray(self._file_data[:CLASSIC_CITY_BYTES])
        for index, history in enumerate(self._history_arrays):
            struct.pack_into(">240h", data, index * 480, *history)
        struct.pack_into(">I", data, HISTORY_BYTES + 16, self.city_time)
        struct.pack_into(">I", data, HISTORY_BYTES + 100, self.funds)
        struct.pack_into(">h", data, HISTORY_BYTES + 112, self.tax_rate)
        struct.pack_into(">h", data, HISTORY_BYTES + 10, self.res_valve)
        struct.pack_into(">h", data, HISTORY_BYTES + 12, self.com_valve)
        struct.pack_into(">h", data, HISTORY_BYTES + 14, self.ind_valve)
        for index, value in (
            (2, self._census_work["residential"]), (3, self._census_work["commercial"]),
            (4, self._census_work["industrial"]), (10, self.crime_ramp), (11, self.pollution_ramp),
            (12, self.maps.land_value_average), (13, self.maps.crime_average),
            (14, self.maps.pollution_average), (15, self.game_level),
            (16, CITY_CLASSES.index(self.city_class)), (17, self.city_score),
            (52, int(self.auto_bulldoze)), (53, int(self.auto_budget)),
            (54, int(self.auto_goto)), (55, int(self.enable_sound)),
        ):
            struct.pack_into(">h", data, HISTORY_BYTES + index * 2, max(-32_768, min(32_767, value)))
        self._write_funding_percent(data, 58, self.police_percent)
        self._write_funding_percent(data, 60, self.fire_percent)
        self._write_funding_percent(data, 62, self.road_percent)
        values = [self.grid[y][x] for x in range(MAP_WIDTH) for y in range(MAP_HEIGHT)]
        struct.pack_into(f">{len(values)}H", data, MAP_OFFSET, *values)
        if self._has_mop:
            mop_values = [self.mop_grid[y][x] for x in range(MAP_WIDTH) for y in range(MAP_HEIGHT)]
            data.extend(struct.pack(f">{len(mop_values)}H", *mop_values))
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)

    def advance_tick(self) -> None:
        """Advance one engine phase; a full city cycle contains 16 phases."""
        phase = self.phase
        self.sprites.step(self)

        if phase == 0:
            self.sim_cycle = (self.sim_cycle + 1) & 1023
            self.city_time += 1
            if self.sim_cycle % 2 == 0:
                self._set_rci_valves()
            # C clearCensus: every per-cycle count starts again from zero.
            self._census_work = {"residential": 0, "commercial": 0, "industrial": 0}
            self.fire_pop = self.coal_power_pop = self.nuclear_power_pop = 0
            self.zone_counts = {"residential": 0, "commercial": 0, "industrial": 0}
            self.fire_station_pop = self.police_station_pop = 0
            self.stadium_pop = self.airport_pop = self.seaport_pop = 0
            self.hospital_pop = self.church_pop = 0
            self.maps.clear_station_maps()
        elif 1 <= phase <= 8:
            start_x = (phase - 1) * (MAP_WIDTH // 8)
            end_x = phase * (MAP_WIDTH // 8)
            self._scan_map_columns(start_x, end_x)
            self.sprites.scan_columns(self, start_x, end_x)
            self._grow_zones(start_x, end_x)
        elif phase == 9:
            self._take_budget_census()
            if self.city_time % 4 == 0:
                self.last_census = self._census_work.copy()
                self._record_monthly_history()
                from .classic_zones import update_needs
                update_needs(self)
            if self.city_time % 48 == 0:
                self._collect_tax()
                city_evaluation(self)
            elif self._initial_evaluation:
                # C runs it on the first tick; here the first complete count is needed.
                self.recalculate_budget_funds()
                city_evaluation(self)
            self._initial_evaluation = False
        elif phase == 11:
            self.recompute_power()
        elif phase == 10:
            if self.sim_cycle % 5 == 0:
                self.maps.dec_rate_of_growth()
            self.maps.decay_traffic()
            from .classic_zones import update_caps
            update_caps(self)
            self._send_messages()
        elif phase == 12:
            self.maps.pollution_terrain_land_value_scan(self)
        elif phase == 13:
            self.maps.crime_scan()
        elif phase == 14:
            self.maps.population_density_scan(self)
        elif phase == 15:
            self.maps.fire_analysis()
            self._do_disasters()

        self.phase = (phase + 1) & 15

    def _scan_map_columns(self, start_x: int, end_x: int) -> None:
        for x in range(start_x, end_x):
            for y, row in enumerate(self.grid):
                value = row[x]
                if not value & ZONE_BIT:
                    tile_id = self.tile_id(value)
                    if FLOOD_FIRST <= tile_id < RADIOACTIVE_FIRST:
                        self._do_flood(x, y)
                    elif RADIOACTIVE_FIRST <= tile_id < FIRE_FIRST:
                        if self.random.randrange(4096) == 0:
                            row[x] = DIRT
                    elif FIRE_FIRST <= tile_id <= FIRE_LAST:
                        self.fire_pop += 1
                        if self.random.randrange(4) == 0:
                            self._do_fire(x, y)
                    elif ROAD_FIRST <= tile_id < C_POWER_BASE:
                        self._do_road(x, y, value)
                    elif RAIL_FIRST <= tile_id < RESBASE:
                        self._do_rail(x, y, value)
                    elif SOMETINYEXP <= tile_id <= LASTTINYEXP:
                        # The explosion drawing has ended: the debris becomes rubble.
                        row[x] = self._random_rubble()
                    continue
                # Zone census is taken while zones grow (classic_zones.do_zone), as in C.

    def _wears_out(self, value: int) -> bool:
        """C doRoad / doRail: a road or rail that is not funded breaks up now and then."""
        return (
            self.road_effect < 30
            and self.random.randrange(512) == 0
            and not value & CONDUCTIVE_BIT
            and self.road_effect < self.random.randrange(32)
        )

    def _do_rail(self, x: int, y: int, value: int) -> None:
        """C doRail: wear (the trains are created in classic_sprites.scan_columns)."""
        if self._wears_out(value):
            self._infrastructure_underlay.pop((x, y), None)
            over_water = self.tile_id(value) < LAND_RAIL_FIRST
            self.grid[y][x] = RIVER if over_water else self._random_rubble()

    def _do_road(self, x: int, y: int, value: int) -> None:
        """C doRoad: wear, drawbridges, and cars drawn according to the traffic."""
        tile_id = self.tile_id(value)
        if self._wears_out(value):
            self._infrastructure_underlay.pop((x, y), None)
            over_water = tile_id & 15 < 2 or tile_id & 15 == 15
            self.grid[y][x] = RIVER if over_water else self._random_rubble()
            return
        if not value & BURN_BIT and self._do_bridge(x, y, tile_id):
            return
        current = 0 if tile_id < TRAFFIC_TILES[1] else 1 if tile_id < HTRF_BASE else 2
        density = self.maps.value_at_world("traffic", x, y) >> 6
        density = density - 1 if density > 1 else density
        if density != current:
            flags = value & ~TILE_MASK & ~ANIMATION_BIT
            if density:
                flags |= ANIMATION_BIT
            self.grid[y][x] = (tile_id & 15) + TRAFFIC_TILES[density] | flags

    def _do_bridge(self, x: int, y: int, tile_id: int) -> bool:
        """C doBridge: open for a ship that comes near, close when it is far away."""
        if tile_id in (BRWV, BRWH):
            if self.random.randrange(4) == 0 and self.sprites.ship_distance(x, y) > 340:
                pieces = VERTICAL_DRAWBRIDGE if tile_id == BRWV else HORIZONTAL_DRAWBRIDGE
                for dx, dy, opened, closed in pieces:
                    xx, yy = x + dx, y + dy
                    if self.in_bounds(xx, yy) and self.tile_id(self.grid[yy][xx]) == self.tile_id(opened):
                        self.grid[yy][xx] = closed
            return True

        if self.sprites.ship_distance(x, y) >= 300 and self.random.randrange(8) != 0:
            return False
        if tile_id & 1:
            pieces, side = VERTICAL_DRAWBRIDGE, (x + 1, y)
        else:
            pieces, side = HORIZONTAL_DRAWBRIDGE, (x, y - 1)
        if not self.in_bounds(*side) or self.grid[side[1]][side[0]] != CHANNEL:
            return False
        for dx, dy, opened, closed in pieces:
            xx, yy = x + dx, y + dy
            if self.in_bounds(xx, yy):
                value = self.grid[yy][xx]
                if value == CHANNEL or value & 15 == closed & 15:
                    self.grid[yy][xx] = opened
        return True

    def _take_budget_census(self) -> None:
        """Keep the finished counts of this cycle: the live ones restart from zero every cycle."""
        self._budget_census = {
            **self._census_work,
            "fire_stations": self.fire_station_pop,
            "police_stations": self.police_station_pop,
        }

    def _estimate_budget_census(self) -> None:
        """Count straight from the map, for a city whose first cycle has not run yet."""
        self._budget_census = {
            **self.zone_population,
            "fire_stations": self._count_zone_centers(FIRE_STATION_TILE, FIRE_STATION_TILE),
            "police_stations": self._count_zone_centers(POLICE_STATION_TILE, POLICE_STATION_TILE),
        }

    def recalculate_budget_funds(self) -> None:
        # C collectTax: funds come from the census counters (resPop/comPop/indPop, station pops),
        # as they stood at the end of the last complete count.
        population = self._budget_census
        residential_units = population["residential"] // 8
        total_pop = residential_units + population["commercial"] + population["industrial"]
        self.budget_population_units = total_pop
        self.road_total, self.rail_total = road_total, rail_total = self.count_networks()
        self.police_fund = population["police_stations"] * 100
        self.fire_fund = population["fire_stations"] * 100
        road_level = (0.7, 0.9, 1.2)[self.game_level]
        tax_level = (1.4, 1.2, 0.8)[self.game_level]
        self.road_fund = int((road_total + rail_total * 2) * road_level)
        self.tax_fund = int(((total_pop * self.maps.land_value_average) // 120) * self.tax_rate * tax_level)
        self.last_tax_income = self.tax_fund

    def count_networks(self) -> tuple[int, int]:
        """C roadTotal and railTotal: every road tile counts 1, a bridge (no BURN bit) counts
        4 more and heavy traffic 1 more; rail tiles count 1."""
        road_total = 0
        rail_total = 0
        for row in self.grid:
            for value in row:
                tile = self.tile_id(value)
                if ROAD_FIRST <= tile <= C_POWER_BASE - 1:
                    road_total += 1
                    if not value & BURN_BIT:
                        road_total += 4
                    if tile >= HTRF_BASE:
                        road_total += 1
                elif RAIL_FIRST <= tile <= RAIL_LAST:
                    rail_total += 1
        return road_total, rail_total

    def _collect_tax(self) -> None:
        self._take_budget_census()
        self.recalculate_budget_funds()
        total_pop = self.budget_population_units

        if total_pop <= 0:
            self.cash_flow = 0
            self.road_spend = self.police_spend = self.fire_spend = 0
            self.road_effect = 32
            self.police_effect = self.fire_effect = 1_000
            return

        requested_road = self.road_fund if self.auto_budget else int(self.road_fund * self.road_percent)
        requested_fire = self.fire_fund if self.auto_budget else int(self.fire_fund * self.fire_percent)
        requested_police = self.police_fund if self.auto_budget else int(self.police_fund * self.police_percent)
        available = max(0, self.funds + self.tax_fund)
        requested_total = requested_road + requested_fire + requested_police

        if available > requested_total:
            # C doBudgetNow: enough money to fully fund roads, fire and police.
            self.road_spend = requested_road
            self.fire_spend = requested_fire
            self.police_spend = requested_police
        elif requested_total > 0:
            # C doBudgetNow: roads first, then fire, then police; a cut item gets its
            # percentage rescaled to what it received (0 when nothing was left).
            self.auto_budget = False
            self.road_spend = min(available, requested_road)
            available -= self.road_spend
            self.fire_spend = min(available, requested_fire)
            available -= self.fire_spend
            self.police_spend = min(available, requested_police)
            if self.road_spend < requested_road:
                self.road_percent = self.road_spend / self.road_fund if self.road_fund else 0.0
            if self.fire_spend < requested_fire:
                self.fire_percent = self.fire_spend / self.fire_fund if self.fire_fund else 0.0
            if self.police_spend < requested_police:
                self.police_percent = self.police_spend / self.police_fund if self.police_fund else 0.0
        else:
            # C doBudgetNow: zero funding, so no values but full percentages.
            self.road_spend = self.fire_spend = self.police_spend = 0
            self.road_percent = self.fire_percent = self.police_percent = 1.0

        expenses = self.road_spend + self.fire_spend + self.police_spend
        self.cash_flow = self.tax_fund - expenses
        self.funds += self.cash_flow
        self.road_effect = int(32 * self.road_spend / self.road_fund) if self.road_fund else 32
        self.police_effect = int(1_000 * self.police_spend / self.police_fund) if self.police_fund else 1_000
        self.fire_effect = int(1_000 * self.fire_spend / self.fire_fund) if self.fire_fund else 1_000

    def set_service_budget(self, service: str, percent: float) -> None:
        if service not in ("road", "fire", "police"):
            raise ValueError(f"Unknown service budget: {service}")
        setattr(self, f"{service}_percent", min(1.0, max(0.0, float(percent))))
        self.auto_budget = False

    @staticmethod
    def _read_funding_percent(data: bytes, misc_index: int) -> float:
        value = struct.unpack_from(">I", data, HISTORY_BYTES + misc_index * 2)[0] / 65_536
        return min(1.0, max(0.0, value))

    @staticmethod
    def _write_funding_percent(data: bytearray, misc_index: int, percent: float) -> None:
        value = int(min(1.0, max(0.0, percent)) * 65_536)
        struct.pack_into(">I", data, HISTORY_BYTES + misc_index * 2, value)

    def _set_rci_valves(self) -> None:
        # C setValves reads the census counters (resPop/comPop/indPop).
        population = self._census_work
        residential = population["residential"]
        commercial = population["commercial"]
        industrial = population["industrial"]
        normalized_residential = residential / 8.0
        self.total_pop = int(normalized_residential + commercial + industrial)

        residential_history = self._history_value(0, 1)
        commercial_history = self._history_value(1, 1)
        industrial_history = self._history_value(2, 1)
        employment_history = commercial_history + industrial_history

        employment = employment_history / normalized_residential if normalized_residential else 1.0
        projected_residential = normalized_residential + normalized_residential * (employment - 1.0) + normalized_residential * 0.02
        labor_base = residential_history / employment_history if employment_history else 1.0
        labor_base = min(1.3, max(0.0, labor_base))
        internal_market = (normalized_residential + commercial + industrial) / 3.7
        projected_commercial = internal_market * labor_base
        external_market = (1.2, 1.1, 0.98)[self.game_level]
        projected_industrial = max(industrial * labor_base * external_market, 5.0)

        residential_ratio = projected_residential / normalized_residential if normalized_residential else 1.3
        commercial_ratio = projected_commercial / commercial if commercial else projected_commercial
        industrial_ratio = projected_industrial / industrial if industrial else projected_industrial
        residential_ratio = min(residential_ratio, 2.0)
        commercial_ratio = min(commercial_ratio, 2.0)
        industrial_ratio = min(industrial_ratio, 2.0)

        tax_table = (200, 150, 120, 100, 80, 50, 30, 0, -10, -40, -100, -150, -200, -250, -300, -350, -400, -450, -500, -550, -600)
        tax_index = min(self.tax_rate + self.game_level, 20)
        tax_effect = tax_table[tax_index]
        self.res_valve = self._clamp_valve(self.res_valve + int((residential_ratio - 1) * 600 + tax_effect), 2_000)
        self.com_valve = self._clamp_valve(self.com_valve + int((commercial_ratio - 1) * 600 + tax_effect), 1_500)
        self.ind_valve = self._clamp_valve(self.ind_valve + int((industrial_ratio - 1) * 600 + tax_effect), 1_500)
        # C setValves: a missing stadium, airport or seaport stops growth of that zone.
        if self.res_cap and self.res_valve > 0:
            self.res_valve = 0
        if self.com_cap and self.com_valve > 0:
            self.com_valve = 0
        if self.ind_cap and self.ind_valve > 0:
            self.ind_valve = 0

    def _history_value(self, history_index: int, entry: int) -> int:
        return self._history_arrays[history_index][entry]

    def _record_monthly_history(self) -> None:
        for history in self._history_arrays:
            for index in range(118, -1, -1):
                history[index + 1] = history[index]
        population = self.last_census  # C records the census counters at the snapshot
        residential_units = population["residential"] // 8
        self._history_arrays[0][0] = residential_units
        self._history_arrays[1][0] = population["commercial"]
        self._history_arrays[2][0] = population["industrial"]
        # C take10Census: the crime and pollution graphs follow the average a quarter at a time.
        self.crime_ramp += int((self.maps.crime_average - self.crime_ramp) / 4)
        self.pollution_ramp += int((self.maps.pollution_average - self.pollution_ramp) / 4)
        self._history_arrays[3][0] = min(255, self.crime_ramp)
        self._history_arrays[4][0] = min(255, self.pollution_ramp)
        self._history_arrays[5][0] = min(255, max(0, 128 + int(self.cash_flow / 20)))

        if self.city_time % 48 == 0:
            for history_index in range(6):
                for index in range(238, 119, -1):
                    self._history_arrays[history_index][index + 1] = self._history_arrays[history_index][index]
                self._history_arrays[history_index][120] = self._history_arrays[history_index][0]

    def history_series(self, name: str, long_term: bool = False) -> list[int]:
        names = ("residential", "commercial", "industrial", "crime", "pollution", "cash")
        if name not in names:
            raise ValueError(f"Unknown history name: {name}")
        history_index = names.index(name)
        if long_term:
            return self._history_arrays[history_index][120:240].copy()
        return self._history_arrays[history_index][0:120].copy()

    @property
    def station_counts(self) -> dict[str, int]:
        return {
            "fire": self._count_zone_centers(765, 765),
            "police": self._count_zone_centers(774, 774),
            "stadium": self._count_zone_centers(784, 784),
            "seaport": self._count_zone_centers(698, 698),
            "coal": self._count_zone_centers(750, 750),
            "nuclear": self._count_zone_centers(816, 816),
            "airport": self._count_zone_centers(716, 716),
        }

    @staticmethod
    def _clamp_valve(value: int, limit: int) -> int:
        return min(limit, max(-limit, value))

    def place_tool(self, tool: CityTool, x: int, y: int, axis: str | None = None) -> ToolResult:
        if not self.in_bounds(x, y):
            return ToolResult(False, "Outside the city map.")
        if tool == CityTool.QUERY:
            return self.query(x, y)
        if tool == CityTool.BULLDOZER:
            result = self._bulldoze(x, y)
        elif tool == CityTool.ROAD:
            result = self._lay_road(x, y, axis)
        elif tool == CityTool.WIRE:
            result = self._lay_wire(x, y)
        elif tool == CityTool.RAIL:
            result = self._lay_rail(x, y, axis)
        elif tool == CityTool.PARK:
            result = self._lay_park(x, y)
        else:
            spec = TOOL_SPECS[tool]
            if spec.base_tile is None:
                return ToolResult(False, "This tool is not implemented.")
            result = self._build(tool, x, y, spec)

        if result.success:
            self.recompute_power()
            self.recalculate_budget_funds()
        return result

    def query(self, x: int, y: int) -> ToolResult:
        """C queryTool: the kind of tile; zone_status gives the ratings of the place."""
        from .classic_messages import tile_group_name

        tile_id = self.tile_id(self.tile(x, y))
        return ToolResult(True, f"{tile_group_name(tile_id)} | Tile {tile_id} at {x},{y}")

    def zone_status(self, x: int, y: int) -> list[tuple[str, str]]:
        from .classic_messages import zone_status
        return zone_status(self, x, y)

    def _build(self, tool: CityTool, x: int, y: int, spec: ToolSpec) -> ToolResult:
        left, top = x - 1, y - 1
        if left < 0 or top < 0 or left + spec.size > MAP_WIDTH or top + spec.size > MAP_HEIGHT:
            return ToolResult(False, "Building footprint is outside the map.")
        footprint = [
            self.grid[row][column]
            for row in range(top, top + spec.size)
            for column in range(left, left + spec.size)
        ]
        if any(value & TILE_MASK != DIRT and not self._clears_for_building(self.tile_id(value)) for value in footprint):
            return ToolResult(False, "Clear the site first with the bulldozer.")
        # C prepareBuildingSite: every tile the auto-bulldozer clears costs $1 more.
        cost = spec.cost + sum(
            TOOL_SPECS[CityTool.BULLDOZER].cost
            for value in footprint
            if self.tile_id(value) != DIRT
        )
        if self.funds < cost:
            return ToolResult(False, "Not enough funds.")

        for dy in range(spec.size):
            for dx in range(spec.size):
                value = spec.base_tile + dy * spec.size + dx
                value |= BUILDING_BIT
                if dx == 1 and dy == 1:
                    value |= ZONE_BIT
                if tool == CityTool.NUCLEAR and dx == 1 and dy == 2:
                    value |= ANIMATION_BIT
                self.grid[top + dy][left + dx] = value
                self.mop_grid[top + dy][left + dx] = 0
                self._infrastructure_underlay.pop((left + dx, top + dy), None)
        self._refresh_border(left, top, spec.size)
        self.funds -= cost
        self.last_message = f"{spec.label} built for ${cost:,}"
        return ToolResult(True, self.last_message, cost)

    def _lay_road(self, x: int, y: int, axis: str | None = None) -> ToolResult:
        current_value = self.tile(x, y)
        current_id = self.tile_id(current_value)
        cost = TOOL_SPECS[CityTool.ROAD].cost
        crossing_id = None
        if self._is_network_ground(current_value):
            if current_id != DIRT:
                cost += TOOL_SPECS[CityTool.BULLDOZER].cost  # C connectTile auto-bulldoze
        elif RIVER <= current_id <= WATER_HIGH_TILE:
            neighbors = self._connection_mask(x, y, self._is_road)
            if neighbors & 0b1010:
                current = HORIZONTAL_BRIDGE
            elif neighbors & 0b0101:
                current = VERTICAL_BRIDGE
            else:
                return ToolResult(False, "A bridge needs a road on the opposite bank.")
            cost = 50
            if self.funds < cost:
                return ToolResult(False, "Not enough funds.")
            self._infrastructure_underlay[(x, y)] = current_value
            self.grid[y][x] = current | BULLDOZE_BIT
            self.funds -= cost
            self._refresh_roads(x, y)
            return ToolResult(True, f"Bridge built for ${cost}.", cost)
        elif self._is_road(current_id):
            return ToolResult(False, "There is already a road here.")
        elif current_id in (LAND_RAIL_FIRST, LAND_RAIL_FIRST + 1):
            expected_road = 0b0101 if current_id == LAND_RAIL_FIRST else 0b1010
            expected_axis = "vertical" if current_id == LAND_RAIL_FIRST else "horizontal"
            if axis is not None and axis != expected_axis:
                return ToolResult(False, "Road crossing would change the existing road direction.")
            road_mask = self._neighbor_connection_mask(x, y, ROAD_DIRECTION_MASKS)
            if road_mask & ~expected_road:
                return ToolResult(False, "Road crossing would change the existing road direction.")
            crossing_id = HORIZONTAL_RAIL_ROAD if current_id == LAND_RAIL_FIRST else VERTICAL_RAIL_ROAD
        elif POWER_FIRST <= current_id <= POWER_LAST:
            if self.funds < cost:
                return ToolResult(False, "Not enough funds.")
            # C layRoad: the road crosses the line at a right angle.
            crossing = HORIZONTAL_ROAD_POWER if current_id == VERTICAL_POWER else VERTICAL_ROAD_POWER
            self.grid[y][x] = crossing | CONDUCTIVE_BIT | BURN_BIT | BULLDOZE_BIT
            self.funds -= cost
            self._refresh_roads(x, y)
            self._refresh_wires(x, y)
            return ToolResult(True, f"Road laid for ${cost}.", cost)
        else:
            return ToolResult(False, "That tile cannot be replaced by a road.")

        if self.funds < cost:
            return ToolResult(False, "Not enough funds.")
        if crossing_id is not None:
            self._infrastructure_underlay[(x, y)] = current_value
            self.grid[y][x] = crossing_id | BURN_BIT | BULLDOZE_BIT
            self.funds -= cost
            self._refresh_rails(x, y)
            self._refresh_roads(x, y)
            return ToolResult(True, f"Road laid across rail for ${cost}.", cost)
        road_tile = 67 if axis == "vertical" else ROAD_TILE
        self.grid[y][x] = road_tile | BURN_BIT | BULLDOZE_BIT
        self.funds -= cost
        self._refresh_roads(x, y)
        return ToolResult(True, f"Road laid for ${cost}.", cost)

    def _lay_wire(self, x: int, y: int) -> ToolResult:
        current_value = self.tile(x, y)
        current_id = self.tile_id(current_value)
        cost = TOOL_SPECS[CityTool.WIRE].cost
        if POWER_FIRST <= current_id <= POWER_LAST:
            return ToolResult(False, "There is already a power line here.")
        road_id = self._neutralize_road(current_id)
        if road_id in (ROAD_TILE, ROAD_TILE + 1):
            if self.funds < cost:
                return ToolResult(False, "Not enough funds.")
            tile_id = HORIZONTAL_ROAD_POWER if road_id == ROAD_TILE else VERTICAL_ROAD_POWER
            self.grid[y][x] = tile_id | CONDUCTIVE_BIT | BURN_BIT | BULLDOZE_BIT
            self.funds -= cost
            self._refresh_wires(x, y)
            return ToolResult(True, f"Power line laid for ${cost}.", cost)
        if current_id == LAND_RAIL_FIRST:
            crossing_id = 221
        elif current_id == LAND_RAIL_FIRST + 1:
            crossing_id = 222
        else:
            crossing_id = None
        if crossing_id is not None:
            if self.funds < cost:
                return ToolResult(False, "Not enough funds.")
            crossing_value = crossing_id | CONDUCTIVE_BIT | BURN_BIT | BULLDOZE_BIT
            self._infrastructure_underlay[(x, y)] = current_value
            self.grid[y][x] = crossing_value
            self.funds -= cost
            self._refresh_wires(x, y)
            return ToolResult(True, f"Power line laid across rail for ${cost}.", cost)

        # Water tiles (RIVER=2, REDGE=3, CHANNEL=4, and edge tiles 5-20)
        if RIVER <= current_id <= WATER_HIGH_TILE and not self._is_network_ground(current_value):
            cost = 25
            if self.funds < cost:
                return ToolResult(False, "Not enough funds.")

            # Check horizontal neighbors (east/west)
            for nx, ny in ((x + 1, y), (x - 1, y)):
                if self.in_bounds(nx, ny):
                    neighbor_value = self.grid[ny][nx]
                    if neighbor_value & CONDUCTIVE_BIT:
                        neighbor_id = self.tile_id(neighbor_value)
                        neighbor_id = self._neutralize_road(neighbor_id)
                        if neighbor_id != HORIZONTAL_ROAD_POWER and neighbor_id != 221 and neighbor_id != HPOWER:
                            self.grid[y][x] = VPOWER | CONDUCTIVE_BIT | BULLDOZE_BIT
                            self.funds -= cost
                            self._refresh_wires(x, y)
                            return ToolResult(True, f"Power line laid over water for ${cost}.", cost)

            # Check vertical neighbors (south/north)
            for nx, ny in ((x, y + 1), (x, y - 1)):
                if self.in_bounds(nx, ny):
                    neighbor_value = self.grid[ny][nx]
                    if neighbor_value & CONDUCTIVE_BIT:
                        neighbor_id = self.tile_id(neighbor_value)
                        neighbor_id = self._neutralize_road(neighbor_id)
                        if neighbor_id != VERTICAL_ROAD_POWER and neighbor_id != 222 and neighbor_id != VPOWER:
                            self.grid[y][x] = HPOWER | CONDUCTIVE_BIT | BULLDOZE_BIT
                            self.funds -= cost
                            self._refresh_wires(x, y)
                            return ToolResult(True, f"Power line laid over water for ${cost}.", cost)

            return ToolResult(False, "Power line over water needs a connected power line on one bank.")

        if not self._is_network_ground(current_value):
            return ToolResult(False, "Power lines need a clear tile.")
        if current_id != DIRT:
            cost += TOOL_SPECS[CityTool.BULLDOZER].cost  # C connectTile auto-bulldoze
        if self.funds < cost:
            return ToolResult(False, "Not enough funds.")
        self.grid[y][x] = HORIZONTAL_POWER | CONDUCTIVE_BIT | BURN_BIT | BULLDOZE_BIT
        self.funds -= cost
        self._refresh_wires(x, y)
        return ToolResult(True, f"Power line laid for ${cost}.", cost)

    def _lay_rail(self, x: int, y: int, axis: str | None = None) -> ToolResult:
        current_value = self.tile(x, y)
        current_id = self.tile_id(current_value)
        cost = TOOL_SPECS[CityTool.RAIL].cost
        flags = BURN_BIT | BULLDOZE_BIT

        road_id = self._neutralize_road(current_id)
        if self._is_network_ground(current_value):
            tile_id = LAND_RAIL_FIRST + 1 if axis == "vertical" else LAND_RAIL_FIRST
            if current_id != DIRT:
                cost += TOOL_SPECS[CityTool.BULLDOZER].cost  # C connectTile auto-bulldoze
        elif RIVER <= current_id <= WATER_HIGH_TILE:
            cost = 100
            horizontal_neighbors = (self.tile_id(self.tile(x + 1, y)), self.tile_id(self.tile(x - 1, y)))
            vertical_neighbors = (self.tile_id(self.tile(x, y + 1)), self.tile_id(self.tile(x, y - 1)))
            if any(tile_id in (221, HORIZONTAL_RAIL_BRIDGE) or LAND_RAIL_FIRST <= tile_id <= HORIZONTAL_RAIL_ROAD - 1 for tile_id in horizontal_neighbors):
                tile_id = HORIZONTAL_RAIL_BRIDGE
                flags = BULLDOZE_BIT
            elif any(tile_id in (222, VERTICAL_RAIL_BRIDGE, VERTICAL_RAIL_ROAD) or LAND_RAIL_FIRST <= tile_id <= LAND_RAIL_LAST for tile_id in vertical_neighbors):
                tile_id = VERTICAL_RAIL_BRIDGE
                flags = BULLDOZE_BIT
            else:
                return ToolResult(False, "Rail bridge needs a connected rail on one bank.")
        elif current_id == HORIZONTAL_POWER:
            tile_id = 222
            flags |= CONDUCTIVE_BIT
        elif current_id == VERTICAL_POWER:
            tile_id = 221
            flags |= CONDUCTIVE_BIT
        elif road_id in (66, 67):
            expected_rail = 0b0101 if road_id == 66 else 0b1010
            expected_axis = "vertical" if road_id == 66 else "horizontal"
            if axis is not None and axis != expected_axis:
                return ToolResult(False, "Rail crossing would change the existing rail direction.")
            rail_mask = self._neighbor_connection_mask(x, y, RAIL_DIRECTION_MASKS)
            if rail_mask & ~expected_rail:
                return ToolResult(False, "Rail crossing would change the existing rail direction.")
            if road_id == 66:
                tile_id = VERTICAL_RAIL_ROAD
            else:
                tile_id = HORIZONTAL_RAIL_ROAD
        else:
            return ToolResult(False, "Rail needs clear land, water beside a rail, or a straight road crossing.")

        if self.funds < cost:
            return ToolResult(False, "Not enough funds.")
        if tile_id in (HORIZONTAL_RAIL_ROAD, VERTICAL_RAIL_ROAD, 221, 222, HORIZONTAL_RAIL_BRIDGE, VERTICAL_RAIL_BRIDGE):
            self._infrastructure_underlay[(x, y)] = current_value
        self.grid[y][x] = tile_id | flags
        self.funds -= cost
        self._refresh_rails(x, y)
        if tile_id in (HORIZONTAL_RAIL_ROAD, VERTICAL_RAIL_ROAD):
            self._refresh_roads(x, y)
        self.last_message = f"Rail laid for ${cost}" if cost < 100 else f"Rail bridge built for ${cost}"
        return ToolResult(True, self.last_message, cost)

    def _lay_park(self, x: int, y: int) -> ToolResult:
        if self.tile_id(self.tile(x, y)) != DIRT:
            return ToolResult(False, "A park needs a clear tile.")
        cost = TOOL_SPECS[CityTool.PARK].cost
        if self.funds < cost:
            return ToolResult(False, "Not enough funds.")
        choice = self.get_random(4)  # C putDownPark: one park in five is a fountain
        tile_id = FOUNTAIN | ANIMATION_BIT if choice == 4 else 40 + choice
        self.grid[y][x] = tile_id | BURN_BIT | BULLDOZE_BIT
        self.funds -= cost
        return ToolResult(True, f"Park planted for ${cost}.", cost)

    def _bulldoze(self, x: int, y: int) -> ToolResult:
        value = self.tile(x, y)
        tile_id = self.tile_id(value)
        # A working building is found by its zone centre; one that lost its centre
        # by the pieces left around the tile. Anything smaller is a loose piece.
        size = 0
        center_x, center_y = x, y
        is_building = self._is_building_tile(tile_id)
        if value & ZONE_BIT or is_building:
            found = self._find_zone_owner(x, y)
            if found is None and is_building:
                found = self._find_implicit_center(x, y)
            if found is not None:
                center_x, center_y, size = found
        cost = TOOL_SPECS[CityTool.BULLDOZER].cost
        if self.funds < cost:
            return ToolResult(False, "Not enough funds.")

        if size:
            # C++ putRubble: creates animated rubble that becomes debris
            self._put_rubble(center_x - 1, center_y - 1, size, do_animation=True)
            for sound, sizes in (("ExplosionHigh", (3, 6)), ("ExplosionLow", (4, 6))):
                if size in sizes:
                    self.make_sound(sound)
        elif value & BULLDOZE_BIT:
            underlay = self._infrastructure_underlay.pop((x, y), None)
            piece = self._neutralize_road(tile_id)  # a bridge keeps its number under the traffic
            if underlay is not None and self._covers_something(piece):
                self.grid[y][x] = underlay
            elif tile_id == HORIZONTAL_RAIL_ROAD:
                self.grid[y][x] = LAND_RAIL_FIRST | BURN_BIT | BULLDOZE_BIT
            elif tile_id == VERTICAL_RAIL_ROAD:
                self.grid[y][x] = LAND_RAIL_FIRST + 1 | BURN_BIT | BULLDOZE_BIT
            elif tile_id == 221:
                self.grid[y][x] = LAND_RAIL_FIRST | BURN_BIT | BULLDOZE_BIT
            elif tile_id == 222:
                self.grid[y][x] = LAND_RAIL_FIRST + 1 | BURN_BIT | BULLDOZE_BIT
            elif piece in (
                HORIZONTAL_BRIDGE, VERTICAL_BRIDGE, BRWH, *HBRDG, *VBRDG, HPOWER, VPOWER,
                HORIZONTAL_RAIL_BRIDGE, VERTICAL_RAIL_BRIDGE,
            ):
                self.grid[y][x] = RIVER
            else:  # C layDoze: everything else becomes land, the shore too
                if RIVER <= tile_id <= CHANNEL:
                    cost += 5
                self.grid[y][x] = DIRT
        elif is_building:
            # Loose piece of a building that is gone. C refuses it (no BULLBIT), which
            # leaves it on the map for ever; here it is cleared like any other tile.
            self._infrastructure_underlay.pop((x, y), None)
            self.grid[y][x] = DIRT
        else:
            return ToolResult(False, "That tile cannot be bulldozed.")

        self._refresh_roads(x, y)
        self._refresh_rails(x, y)
        self._refresh_wires(x, y)
        self.funds -= cost
        self.last_message = f"Tile cleared for ${cost}"
        return ToolResult(True, self.last_message, cost)

    @staticmethod
    def _covers_something(piece: int) -> bool:
        """Bridges and crossings: the tiles that were laid over something worth restoring."""
        return (
            piece in (HORIZONTAL_BRIDGE, VERTICAL_BRIDGE, BRWH, *HBRDG, *VBRDG)
            or piece in (221, 222, HORIZONTAL_RAIL_BRIDGE, VERTICAL_RAIL_BRIDGE)
            or piece in (HORIZONTAL_RAIL_ROAD, VERTICAL_RAIL_ROAD)
        )

    def _grow_zones(self, start_x: int = 0, end_x: int = MAP_WIDTH) -> None:
        """Zone growth for the given columns: see classic_zones.py (port of zone.cpp)."""
        from .classic_zones import grow_zones_in_columns
        self.recompute_power()
        grow_zones_in_columns(self, start_x, end_x)

    def _do_fire(self, x: int, y: int) -> None:
        """Spread fire to burnable neighbours, then maybe extinguish self."""
        for dx, dy in ((-1, 0), (0, -1), (1, 0), (0, 1)):
            if self.random.randrange(8) != 0:
                continue
            nx, ny = x + dx, y + dy
            if not self.in_bounds(nx, ny):
                continue
            neighbor = self.grid[ny][nx]
            if not neighbor & BURN_BIT:
                continue
            if neighbor & ZONE_BIT:
                self._fire_zone(nx, ny, neighbor)
                if (neighbor & TILE_MASK) > INDUSTRIAL_CENTER_LIMIT:
                    self.sprites.generate_explosion(nx, ny)
            self.grid[ny][nx] = self._random_fire()

        rate = 10
        coverage = self.maps.station_get("fire_coverage", x, y)
        if coverage > 0:
            rate = 3
            if coverage > 20:
                rate = 2
            if coverage > 100:
                rate = 1
        if self.get_random(rate) == 0:
            self.grid[y][x] = self._random_rubble()

    def _fire_zone(self, x: int, y: int, value: int) -> None:
        """Mark a burning zone's footprint bulldozable and hurt its growth."""
        self.maps.rate_add(x, y, -20)
        tile_id = self.tile_id(value)
        if tile_id < PORT_BASE:
            reach = 2
        elif tile_id == AIRPORT_TILE:
            reach = 5
        else:
            reach = 4
        for dy in range(-1, reach):
            for dx in range(-1, reach):
                nx, ny = x + dx, y + dy
                if not self.in_bounds(nx, ny):
                    continue
                if self.tile_id(self.grid[ny][nx]) >= ROAD_FIRST:
                    self.grid[ny][nx] |= BULLDOZE_BIT

    def get_random(self, limit: int) -> int:
        """C getRandom: a random number from 0 to limit, both included."""
        return self.random.randrange(limit + 1)

    def _random_fire(self) -> int:
        return (FIRE_FIRST + self.random.randrange(8)) | ANIMATION_BIT

    def _random_rubble(self) -> int:
        return (RUBBLE_FIRST + self.random.randrange(4)) | BULLDOZE_BIT

    def _put_rubble(self, x: int, y: int, size: int, do_animation: bool = True) -> None:
        """Create a size-by-size square of rubble tiles (C++ putRubble)."""
        for xx in range(x, x + size):
            for yy in range(y, y + size):
                if not self.in_bounds(xx, yy):
                    continue
                tile_id = self.tile_id(self.grid[yy][xx])
                if tile_id != RADIOACTIVE_FIRST and tile_id != DIRT:
                    # C++: doAnimation ? (TINYEXP + getRandom(2)) : SOMETINYEXP
                    if do_animation:
                        tile = TINYEXP + self.get_random(2)  # 860-862
                        flags = ANIMBIT | BULLDOZE_BIT
                    else:
                        tile = 864  # SOMETINYEXP
                        flags = ANIMBIT | BULLDOZE_BIT
                    self.grid[yy][xx] = tile | flags

    def _repair_zone(self, x: int, y: int, center_tile: int, size: int) -> None:
        """Restore a special building's tiles after fire damage."""
        tile = center_tile - 2 - size
        for dy in range(-1, size - 1):
            for dx in range(-1, size - 1):
                tile += 1
                xx, yy = x + dx, y + dy
                if not self.in_bounds(xx, yy):
                    continue
                value = self.grid[yy][xx]
                if value & ZONE_BIT or value & ANIMATION_BIT:
                    continue
                map_tile = self.tile_id(value)
                if map_tile < RUBBLE_FIRST or map_tile >= ROAD_FIRST:
                    self.grid[yy][xx] = tile | CONDUCTIVE_BIT | BURN_BIT

    def _draw_stadium(self, x: int, y: int, base: int) -> None:
        tile = base - 5
        for dy in range(-1, 3):
            for dx in range(-1, 3):
                xx, yy = x + dx, y + dy
                if self.in_bounds(xx, yy):
                    self.grid[yy][xx] = tile | BURN_BIT | CONDUCTIVE_BIT
                tile += 1
        self.grid[y][x] |= ZONE_BIT | POWER_BIT

    def _do_airport(self, x: int, y: int) -> None:
        if self.get_random(5) == 0:
            self.sprites.generate_plane(self, x, y)
            return
        if self.get_random(12) == 0:
            self.sprites.generate_copter(self, x, y)

    def _coal_smoke(self, x: int, y: int) -> None:
        for tile_id, (dx, dy) in zip(COAL_SMOKE_TILES, COAL_SMOKE_OFFSETS):
            nx, ny = x + dx, y + dy
            if self.in_bounds(nx, ny):
                self.grid[ny][nx] = (
                    tile_id | ANIMATION_BIT | CONDUCTIVE_BIT | POWER_BIT | BURN_BIT
                )

    def _do_meltdown(self, x: int, y: int) -> None:
        for ex, ey in ((x - 1, y - 1), (x - 1, y + 2), (x + 2, y - 1), (x + 2, y + 2)):
            if self.in_bounds(ex, ey):
                self.sprites.generate_explosion(ex, ey)
        for mx in range(x - 1, x + 3):
            for my in range(y - 1, y + 3):
                if self.in_bounds(mx, my):
                    self.grid[my][mx] = self._random_fire()
        for _ in range(200):
            rx = x - 20 + self.get_random(40)
            ry = y - 15 + self.get_random(30)
            if not self.in_bounds(rx, ry):
                continue
            value = self.grid[ry][rx]
            if value & ZONE_BIT:
                continue
            if (value & BURN_BIT) or value == DIRT:
                self.grid[ry][rx] = RADIOACTIVE_FIRST
        self._report("Nuclear meltdown!", x, y)
        for sound in ("ExplosionHigh", "ExplosionLow", "Siren"):
            self.make_sound(sound)

    def _do_special_zone(self, x: int, y: int, value: int) -> None:
        """Per-tick behaviour of powered buildings (stations, plants, venues)."""
        tile_id = self.tile_id(value)
        power_on = bool(value & POWER_BIT)

        if tile_id == POWER_PLANT_TILE:
            self.coal_power_pop += 1
            if (self.city_time & 7) == 0:
                self._repair_zone(x, y, POWER_PLANT_TILE, 4)
            self._coal_smoke(x, y)
        elif tile_id == NUCLEAR_PLANT_TILE:
            if self.enable_disasters and self.get_random(
                MELTDOWN_TABLE[self.game_level]
            ) == 0:
                self._do_meltdown(x, y)
                return
            self.nuclear_power_pop += 1
            if (self.city_time & 7) == 0:
                self._repair_zone(x, y, NUCLEAR_PLANT_TILE, 4)
        elif tile_id == FIRE_STATION_TILE:
            self.fire_station_pop += 1
            if (self.city_time & 7) == 0:
                self._repair_zone(x, y, FIRE_STATION_TILE, 3)
            self._add_station_effect("fire_station", x, y, self.fire_effect, power_on)
        elif tile_id == POLICE_STATION_TILE:
            self.police_station_pop += 1
            if (self.city_time & 7) == 0:
                self._repair_zone(x, y, POLICE_STATION_TILE, 3)
            self._add_station_effect("police_station", x, y, self.police_effect, power_on)
        elif tile_id == STADIUM_TILE:
            self.stadium_pop += 1
            if (self.city_time & 15) == 0:
                self._repair_zone(x, y, STADIUM_TILE, 4)
            if power_on and ((self.city_time + x + y) & 31) == 0:
                self._draw_stadium(x, y, FULL_STADIUM_TILE)
                if self.in_bounds(x + 1, y):
                    self.grid[y][x + 1] = FOOTBALL_TILES[0] | ANIMATION_BIT
                if self.in_bounds(x + 1, y + 1):
                    self.grid[y + 1][x + 1] = FOOTBALL_TILES[1] | ANIMATION_BIT
        elif tile_id == FULL_STADIUM_TILE:
            self.stadium_pop += 1
            if ((self.city_time + x + y) & 7) == 0:
                self._draw_stadium(x, y, STADIUM_TILE)
        elif tile_id == AIRPORT_TILE:
            self.airport_pop += 1
            if (self.city_time & 7) == 0:
                self._repair_zone(x, y, AIRPORT_TILE, 6)
            if self.in_bounds(x + 1, y - 1):
                radar = self.grid[y - 1][x + 1]
                if power_on and self.tile_id(radar) == RADAR_TILE:
                    self.grid[y - 1][x + 1] = (
                        RADAR_ANIM_FIRST | ANIMATION_BIT | CONDUCTIVE_BIT | BURN_BIT
                    )
                elif not power_on:
                    self.grid[y - 1][x + 1] = RADAR_TILE | CONDUCTIVE_BIT | BURN_BIT
            if power_on:
                self._do_airport(x, y)
        elif tile_id == SEAPORT_TILE:
            self.seaport_pop += 1
            if (self.city_time & 15) == 0:
                self._repair_zone(x, y, SEAPORT_TILE, 4)
            if power_on and not self.sprites._has("ship"):
                self.sprites.generate_ship(self)

    def _add_station_effect(self, layer: str, x: int, y: int, effect: int, power_on: bool) -> None:
        """C doSpecialZone: a station works at half strength without power, and again without road."""
        if not power_on:
            effect //= 2
        road = self._find_perimeter_road(x, y)
        if road is None:
            effect //= 2
            road = (x, y)
        self.maps.station_set(layer, *road, self.maps.station_get(layer, *road) + effect)

    def _place_station_effects(self) -> None:
        """C doSimInit: a city that has just been loaded already has its police and firemen."""
        self.maps.clear_station_maps()
        for y, row in enumerate(self.grid):
            for x, value in enumerate(row):
                if not value & ZONE_BIT:
                    continue
                tile_id = self.tile_id(value)
                power_on = bool(value & POWER_BIT)
                if tile_id == FIRE_STATION_TILE:
                    self._add_station_effect("fire_station", x, y, self.fire_effect, power_on)
                elif tile_id == POLICE_STATION_TILE:
                    self._add_station_effect("police_station", x, y, self.police_effect, power_on)

    def _make_meltdown(self) -> None:
        for x in range(MAP_WIDTH - 1):
            for y in range(MAP_HEIGHT - 1):
                if self.tile_id(self.grid[y][x]) == NUCLEAR_CENTER:
                    self._do_meltdown(x, y)
                    return

    def _send_messages(self) -> None:
        """C sendMessages: the scenario's judgement, growth news and advice."""
        from .classic_messages import check_growth, send_advice

        if self.scenario != SC_NONE and self.score_type != SC_NONE and self.score_wait > 0:
            self.score_wait -= 1
            if self.score_wait == 0:
                self._score_scenario(self.score_type)
        check_growth(self)
        send_advice(self)

    def _score_scenario(self, scenario: int) -> None:
        """C doScenarioScore: the win condition of each scenario; a loss ends the game."""
        if scenario in (SC_DULLSVILLE, SC_SAN_FRANCISCO, SC_HAMBURG):
            won = CITY_CLASSES.index(self.city_class) >= CITY_CLASSES.index("metropolis")
        elif scenario == SC_BERN:
            won = self.traffic_average < 80
        elif scenario == SC_DETROIT:
            won = self.maps.crime_average < 60
        else:  # Tokyo, Boston, Rio
            won = self.city_score > 500
        if won:
            self._report("You won the scenario!")
        else:
            self._report("You lose the scenario.")
            self.scenario_result = "lost"
            return
        self.scenario_result = "won"

    def _report(self, message: str, x: int | None = None, y: int | None = None) -> None:
        """Show a message in the UI (C++ sendMessage), optionally at a tile."""
        self.last_message = message
        self.pending_messages.append(message)
        if x is not None and y is not None:
            self.focus_request = (x, y)

    def make_sound(self, name: str) -> None:
        """C makeSound: queue one of assets/sounds for the interface to play."""
        self.pending_sounds.append(name)

    def sight_monster(self) -> None:
        """C++ makeMonster + MESSAGE_MONSTER_SIGHTED: the view jumps to the monster."""
        monster = self.sprites.generate_monster(self)
        x, y = int(monster.x // 16), int(monster.y // 16)
        self._report("Monster sighted.", x + 5, y)
        self.make_sound("Monster")

    def sight_tornado(self) -> None:
        """C++ makeTornado + MESSAGE_TORNADO_SIGHTED."""
        tornado = self.sprites.generate_tornado(self)
        self._report("Tornado sighted.", int(tornado.x // 16) + 3, int(tornado.y // 16) + 2)
        self.make_sound("Siren")

    def _do_disasters(self) -> None:
        """Port of Micropolis::doDisasters, run once per city cycle (phase 15)."""
        if self.flood_count:
            self.flood_count -= 1
        if self.disaster_event != SC_NONE:
            self._scenario_disaster()
        if not self.enable_disasters:
            return
        # C++ getRandom(DisChance[level]) == 0 means "a disaster happens this cycle".
        if self.get_random(DISASTER_CHANCE[self.game_level]) != 0:
            return
        roll = self.get_random(8)
        if roll in (0, 1):
            self._set_fire()
        elif roll in (2, 3):
            self._make_flood()
        elif roll == 4:
            pass  # nothing happens (the airplane crash was removed by EA)
        elif roll == 5:
            self.sight_tornado()
        elif roll == 6:
            self._make_earthquake()
        elif roll in (7, 8) and self.maps.pollution_average > 60:
            self.sight_monster()

    def _scenario_disaster(self) -> None:
        """Port of Micropolis::scenarioDisaster: the scripted disaster of a scenario city."""
        event, wait = self.disaster_event, self.disaster_wait
        if event == SC_SAN_FRANCISCO and wait == 1:
            self._make_earthquake()
        elif event == SC_HAMBURG and wait % 10 == 0:
            self._make_fire_bombs()
        elif event == SC_TOKYO and wait == 1:
            self.sight_monster()
        elif event == SC_BOSTON and wait == 1:
            self._make_meltdown()
        elif event == SC_RIO and wait % 24 == 0:
            self._make_flood()
        if self.disaster_wait > 0:
            self.disaster_wait -= 1
        else:
            self.disaster_event = SC_NONE

    def _make_fire_bombs(self) -> None:
        """C++ makeFireBombs: two or three bombs at random places."""
        for _ in range(2 + self.random.randrange(2)):
            x = self.get_random(MAP_WIDTH - 1)
            y = self.get_random(MAP_HEIGHT - 1)
            self.sprites.generate_explosion(x, y)
            self._report("Firebombing reported.", x, y)
            self.make_sound("ExplosionLow")
            self.make_sound("Siren")

    def _set_fire(self) -> None:
        """Port of Micropolis::setFire: ignite one random non-zone building tile."""
        x = self.get_random(MAP_WIDTH - 1)
        y = self.get_random(MAP_HEIGHT - 1)
        value = self.grid[y][x]
        if value & ZONE_BIT:
            return
        if HOUSE < (value & TILE_MASK) < LASTZONE:
            self.grid[y][x] = self._random_fire()
            self._report("Fire reported.", x, y)
            self.make_sound("Siren")

    @staticmethod
    def _vulnerable(value: int) -> bool:
        """Port of Micropolis::vulnerable: residential, commercial and industrial zones."""
        tile = value & TILE_MASK
        return RESBASE <= tile <= LASTZONE and not (value & ZONE_BIT)

    def _make_earthquake(self) -> None:
        strength = self.get_random(700) + 300
        for z in range(strength):
            x = self.get_random(MAP_WIDTH - 1)
            y = self.get_random(MAP_HEIGHT - 1)
            if self._vulnerable(self.grid[y][x]):
                # 3 of 4 hits leave rubble, 1 of 4 starts a fire (C++ uses z & 3).
                if (z & 3) != 0:
                    self.grid[y][x] = self._random_rubble()
                else:
                    self.grid[y][x] = self._random_fire()
        self._report("Earthquake!", *self.maps.city_center)
        self.make_sound("Siren")

    def _make_flood(self) -> None:
        """Port of Micropolis::makeFlood: start a flood on dirt next to a river edge."""
        dxs = (0, 1, 0, -1)
        dys = (-1, 0, 1, 0)
        for _ in range(300):
            x = self.get_random(MAP_WIDTH - 1)
            y = self.get_random(MAP_HEIGHT - 1)
            if CHANNEL < self.tile_id(self.grid[y][x]) <= WATER_HIGH:  # river edge
                for dx, dy in zip(dxs, dys):
                    xx, yy = x + dx, y + dy
                    if self.in_bounds(xx, yy):
                        value = self.grid[yy][xx]
                        if value == DIRT or (value & (BULLDOZE_BIT | BURN_BIT)) == (BULLDOZE_BIT | BURN_BIT):
                            self.grid[yy][xx] = FLOOD_FIRST
                            self.flood_count = 30
                            self._report("Flooding reported.", xx, yy)
                            return

    def _do_flood(self, x: int, y: int) -> None:
        """Port of Micropolis::doFlood for a flood tile at (x, y): spread or recede."""
        dxs = (0, 1, 0, -1)
        dys = (-1, 0, 1, 0)
        if self.flood_count > 0:
            for dx, dy in zip(dxs, dys):
                if self.random.randrange(8) != 0:  # 12.5% chance per side
                    continue
                xx, yy = x + dx, y + dy
                if not self.in_bounds(xx, yy):
                    continue
                value = self.grid[yy][xx]
                tile = value & TILE_MASK
                if (value & BURN_BIT) == BURN_BIT or value == DIRT or WOODS5 <= tile < FLOOD_FIRST:
                    if value & ZONE_BIT:
                        self._fire_zone(xx, yy, value)
                    self.grid[yy][xx] = FLOOD_FIRST + self.get_random(2)
        elif self.random.randrange(16) == 0:  # flood over: 1/16 chance to dry out
            self.grid[y][x] = DIRT

    def make_fire(self) -> None:
        """Port of Micropolis::makeFire (menu action): try 40 random burnable tiles."""
        for _ in range(40):
            x = self.get_random(MAP_WIDTH - 1)
            y = self.get_random(MAP_HEIGHT - 1)
            value = self.grid[y][x]
            if (value & ZONE_BIT) or not (value & BURN_BIT):
                continue
            if 21 < (value & TILE_MASK) < LASTZONE:
                self.grid[y][x] = self._random_fire()
                self._report("Fire reported.", x, y)
                self.make_sound("Siren")
                return

    def recompute_power(self) -> set[tuple[int, int]]:
        # Power sources are the plant centres, pushed in map-scan order (x, then y), as C++ doSpecialZone does.
        sources: list[tuple[int, int]] = []
        coal = nuclear = 0
        for x in range(MAP_WIDTH):
            for y in range(MAP_HEIGHT):
                tile_id = self.tile_id(self.grid[y][x])
                if tile_id == COAL_CENTER:
                    coal += 1
                    sources.append((x, y))
                elif tile_id == NUCLEAR_CENTER:
                    nuclear += 1
                    sources.append((x, y))

        # Port of Micropolis::doPowerScan: a stack walk that powers at most the plants' capacity.
        max_power = coal * 700 + nuclear * 2_000
        self.power_capacity = max_power
        powered: set[tuple[int, int]] = set()
        stack = list(sources)
        used = 0
        shortage = False
        while stack and not shortage:
            x, y = stack.pop()
            any_dir: str | None = None
            while True:
                used += 1
                if used > max_power:
                    shortage = True
                    break
                if any_dir is not None:
                    x, y = self._step(x, y, any_dir)
                powered.add((x, y))
                con_num = 0
                for direction in ("N", "E", "S", "W"):
                    if con_num >= 2:
                        break
                    if self._test_for_conductive(x, y, direction, powered):
                        con_num += 1
                        any_dir = direction
                if con_num > 1:
                    stack.append((x, y))
                if con_num == 0:
                    break

        self.power_grid = powered
        self.power_used = len(powered)
        self.power_shortage = shortage

        # Count powered and unpowered zones
        self.powered_zone_count = 0
        self.unpowered_zone_count = 0
        for y, row in enumerate(self.grid):
            for x, value in enumerate(row):
                if value & ZONE_BIT:
                    if (x, y) in powered:
                        self.powered_zone_count += 1
                        row[x] = value | POWER_BIT
                    else:
                        self.unpowered_zone_count += 1
                        row[x] = value & ~POWER_BIT
                elif value & CONDUCTIVE_BIT:
                    if (x, y) in powered:
                        row[x] = value | POWER_BIT
                    else:
                        row[x] = value & ~POWER_BIT
        return self.power_grid

    @staticmethod
    def _step(x: int, y: int, direction: str) -> tuple[int, int]:
        dx, dy = {"N": (0, -1), "E": (1, 0), "S": (0, 1), "W": (-1, 0)}[direction]
        return x + dx, y + dy

    def _test_for_conductive(self, x: int, y: int, direction: str, powered: set[tuple[int, int]]) -> bool:
        """C++ testForConductive: a neighbour is conductive and not powered yet."""
        nx, ny = self._step(x, y, direction)
        if not self.in_bounds(nx, ny):
            return False
        return bool(self.grid[ny][nx] & CONDUCTIVE_BIT) and (nx, ny) not in powered

    def _powered_wire_network(self) -> set[tuple[int, int]]:
        return self.recompute_power()

    def _zone_has_road(self, x: int, y: int) -> bool:
        for ny in range(max(0, y - 3), min(MAP_HEIGHT, y + 4)):
            for nx in range(max(0, x - 3), min(MAP_WIDTH, x + 4)):
                if self._is_road(self.tile_id(self.grid[ny][nx])) and abs(nx - x) + abs(ny - y) <= 4:
                    return True
        return False

    def make_traffic(self, x: int, y: int, destination: str) -> int:
        """Try a Micropolis-style trip; return -1 (no road), 0 (failed), 1 (arrived)."""
        start = self._find_perimeter_road(x, y)
        if start is None:
            return -1

        traffic_stack = self._try_drive(start, destination)
        if traffic_stack is None:
            return 0
        self.maps.add_traffic(self, traffic_stack)
        return 1

    def _find_perimeter_road(self, x: int, y: int) -> tuple[int, int] | None:
        perimeter = (
            (-1, -2), (0, -2), (1, -2), (2, -1), (2, 0), (2, 1),
            (1, 2), (0, 2), (-1, 2), (-2, 1), (-2, 0), (-2, -1),
        )
        for dx, dy in perimeter:
            candidate = x + dx, y + dy
            if self.in_bounds(*candidate) and self._is_driveable(
                self.tile_id(self.grid[candidate[1]][candidate[0]])
            ):
                return candidate
        return None

    def _try_drive(
        self,
        start: tuple[int, int],
        destination: str,
    ) -> list[tuple[int, int]] | None:
        target_ranges = {
            "commercial": (423, 816),
            "industrial": (249, 693),
            "residential": (249, 423),
        }
        if destination not in target_ranges:
            raise ValueError(f"Unknown traffic destination: {destination}")
        low, high = target_ranges[destination]

        drive_x, drive_y = start
        last_direction: int | None = None
        traffic_stack: list[tuple[int, int]] = []
        distance = 0
        while distance < MAX_TRAFFIC_DISTANCE:
            direction = self._try_go(drive_x, drive_y, last_direction)
            if direction is not None:
                dx, dy = ((0, -1), (1, 0), (0, 1), (-1, 0))[direction]
                drive_x += dx
                drive_y += dy
                last_direction = (direction + 2) & 3

                if distance & 1:
                    traffic_stack.append((drive_x, drive_y))
                if self._traffic_destination_adjacent((drive_x, drive_y), low, high):
                    return traffic_stack
            elif traffic_stack:
                # The original engine pops its density stack but leaves drivePos
                # and dirLast untouched; preserve that behavior for parity.
                traffic_stack.pop()
                distance += 3
            else:
                return None
            distance += 1
        return None

    def _try_go(self, x: int, y: int, last_direction: int | None) -> int | None:
        directions = ((0, -1), (1, 0), (0, 1), (-1, 0))
        available: list[int] = []
        for direction, (dx, dy) in enumerate(directions):
            nx, ny = x + dx, y + dy
            if direction == last_direction or not self.in_bounds(nx, ny):
                continue
            if self._is_driveable(self.tile_id(self.grid[ny][nx])):
                available.append(direction)

        if not available:
            return None
        if len(available) == 1:
            return available[0]

        direction = self._get_traffic_random16() & 3
        while direction not in available:
            direction = (direction + 1) & 3
        return direction

    def _get_traffic_random16(self) -> int:
        self.traffic_random_state = (
            self.traffic_random_state * 1_103_515_245 + 12_345
        ) & 0xFFFFFFFF
        return (self.traffic_random_state & 0x00FFFF00) >> 8

    def _traffic_destination_adjacent(
        self,
        point: tuple[int, int],
        low: int,
        high: int,
    ) -> bool:
        x, y = point
        return any(
            low <= self.tile_id(self.grid[ny][nx]) <= high
            for nx, ny in self._neighbors(x, y)
        )

    @staticmethod
    def _is_driveable(tile_id: int) -> bool:
        return 64 <= tile_id <= 238 and not (208 <= tile_id < 222)

    @staticmethod
    def _zone_family(tile_id: int) -> tuple[int, int] | None:
        if tile_id == RESIDENTIAL_EMPTY + 4:
            return RESIDENTIAL_DEVELOPED, 14
        if tile_id == COMMERCIAL_EMPTY + 4:
            return COMMERCIAL_DEVELOPED, 18
        if tile_id == INDUSTRIAL_EMPTY + 4:
            return INDUSTRIAL_DEVELOPED, 7
        if RESIDENTIAL_DEVELOPED + 4 <= tile_id <= 404:
            return RESIDENTIAL_DEVELOPED, 14
        if COMMERCIAL_DEVELOPED + 4 <= tile_id <= 609:
            return COMMERCIAL_DEVELOPED, 18
        if INDUSTRIAL_DEVELOPED + 4 <= tile_id <= 692:
            return INDUSTRIAL_DEVELOPED, 7
        return None

    @staticmethod
    def _is_building_tile(tile_id: int) -> bool:
        """Zone and building tiles, with their animations (radar, smoke, football, reactor)."""
        return (
            ClassicCity._bulldoze_group(tile_id) is not None
            or 832 <= tile_id <= 839
            or 844 <= tile_id <= 859
            or 884 <= tile_id <= 947
            or 952 <= tile_id <= 955
        )

    def _find_zone_owner(self, x: int, y: int) -> tuple[int, int, int] | None:
        """Return (centre x, centre y, size) of the working building that covers a tile."""
        # A block of size n covers centre-1..centre+n-2; the largest building is 6x6.
        for cy in range(y - 4, y + 2):
            for cx in range(x - 4, x + 2):
                if not self.in_bounds(cx, cy):
                    continue
                value = self.grid[cy][cx]
                size = self._zone_size(self.tile_id(value), value)
                if size and x <= cx + size - 2 and y <= cy + size - 2:
                    return cx, cy, size
        return None

    @staticmethod
    def _bulldoze_group(tile_id: int) -> tuple[object, int] | None:
        """Return (group key, footprint size) for zone/building tiles so a
        damaged building can be found from any of its footprint tiles."""
        family = ClassicCity._zone_family(tile_id)
        if family is not None:
            return (family[0], 3)
        if 240 <= tile_id <= 422:
            return (265, 3)
        if 423 <= tile_id <= 611:
            return (436, 3)
        if 612 <= tile_id <= 692:
            return (621, 3)
        if 761 <= tile_id <= 769:
            return ("fire", 3)
        if 770 <= tile_id <= 778:
            return ("police", 3)
        if 956 <= tile_id <= 1018:
            return (("church", (tile_id - 956) // 9), 3)
        if 693 <= tile_id <= 708:
            return ("port", 4)
        if 745 <= tile_id <= 760:
            return ("coal", 4)
        if 779 <= tile_id <= 810:
            return ("stadium", 4)
        if 811 <= tile_id <= 826:
            return ("nuclear", 4)
        if 709 <= tile_id <= 744:
            return ("airport", 6)
        return None

    def _find_implicit_center(self, x: int, y: int) -> tuple[int, int, int] | None:
        """Locate the center of a zone/building footprint from any member tile,
        even when the center lost ZONEBIT to damage."""
        group = self._bulldoze_group(self.tile_id(self.tile(x, y)))
        if group is None:
            return None
        key, size = group
        best: tuple[int, int] | None = None
        best_count = 0
        # The block centered at (cx, cy) covers cx-1..cx+size-2, so the
        # clicked tile constrains cx to [x-size+2, x+1].
        for cy in range(y - size + 2, y + 2):
            for cx in range(x - size + 2, x + 2):
                if not self.in_bounds(cx - 1, cy - 1) or not self.in_bounds(cx + size - 2, cy + size - 2):
                    continue
                count = 0
                for by in range(cy - 1, cy + size - 1):
                    for bx in range(cx - 1, cx + size - 1):
                        member = self._bulldoze_group(self.tile_id(self.tile(bx, by)))
                        if member is not None and member[0] == key and self._find_zone_owner(bx, by) is None:
                            count += 1
                if count > best_count:
                    best_count = count
                    best = (cx, cy)
        if best is not None and best_count * 2 >= size * size:
            return best[0], best[1], size
        return None

    @staticmethod
    def _zone_size(tile_id: int, value: int) -> int:
        if not (value & ZONE_BIT):
            return 0
        # checkSize ranges from tool.cpp
        if 239 <= tile_id <= 692 or 761 <= tile_id <= 778 or 956 <= tile_id <= 1018:
            return 3
        if 693 <= tile_id <= 708 or 745 <= tile_id <= 760 or 779 <= tile_id <= 826:
            return 4
        if tile_id in (716, 744):
            return 6
        return 0

    def _count_zone_centers(self, low: int, high: int) -> int:
        return sum(
            bool(value & ZONE_BIT) and low <= self.tile_id(value) <= high
            for row in self.grid
            for value in row
        )

    def _neighbor_connection_mask(self, x: int, y: int, direction_masks: dict[int, int]) -> int:
        mask = 0
        opposites = {1: 4, 2: 8, 4: 1, 8: 2}
        for bit, (dx, dy) in zip((1, 2, 4, 8), ((0, -1), (1, 0), (0, 1), (-1, 0))):
            nx, ny = x + dx, y + dy
            if not self.in_bounds(nx, ny):
                continue
            neighbor = self._neutralize_road(self.tile_id(self.grid[ny][nx]))
            if direction_masks.get(neighbor, 0) & opposites[bit]:
                mask |= bit
        return mask

    def _refresh_roads(self, x: int, y: int) -> None:
        for ny in range(max(0, y - 1), min(MAP_HEIGHT, y + 2)):
            for nx in range(max(0, x - 1), min(MAP_WIDTH, x + 2)):
                value = self.grid[ny][nx]
                tile_id = self._neutralize_road(self.tile_id(value))
                if not ROAD_TILE <= tile_id <= 76:  # C fixSingle: ROADS to INTERSECTION
                    continue
                mask = 0
                for bit, (dx, dy) in zip((1, 2, 4, 8), ((0, -1), (1, 0), (0, 1), (-1, 0))):
                    ax, ay = nx + dx, ny + dy
                    if not self.in_bounds(ax, ay):
                        continue
                    if self._connects_road(self.tile_id(self.grid[ay][ax]), bit):
                        mask |= bit
                self.grid[ny][nx] = (value & ~TILE_MASK & ~ANIMATION_BIT) | ROAD_CONNECTION_TILES[mask]

    @staticmethod
    def _connects_road(tile_id: int, direction: int) -> bool:
        tile_id = ClassicCity._neutralize_road(tile_id)
        if tile_id == HORIZONTAL_RAIL_ROAD:
            return direction in (1, 4)
        if tile_id == VERTICAL_RAIL_ROAD:
            return direction in (2, 8)
        if tile_id == HORIZONTAL_ROAD_POWER:
            return direction in (2, 8)
        if tile_id == VERTICAL_ROAD_POWER:
            return direction in (1, 4)
        if tile_id == HORIZONTAL_BRIDGE:
            return direction in (2, 8)
        if tile_id == VERTICAL_BRIDGE:
            return direction in (1, 4)
        return ROAD_FIRST <= tile_id < BRWH  # an open drawbridge connects to nothing

    def _refresh_wires(self, x: int, y: int) -> None:
        for ny in range(max(0, y - 1), min(MAP_HEIGHT, y + 2)):
            for nx in range(max(0, x - 1), min(MAP_WIDTH, x + 2)):
                value = self.grid[ny][nx]
                tile_id = self.tile_id(value)
                if not HORIZONTAL_POWER <= tile_id < 221:  # C fixSingle: LHPOWER to LVPOWER10
                    continue
                mask = 0
                for bit, (dx, dy) in zip((1, 2, 4, 8), ((0, -1), (1, 0), (0, 1), (-1, 0))):
                    ax, ay = nx + dx, ny + dy
                    if not self.in_bounds(ax, ay):
                        continue
                    # Anything that carries power joins the line, buildings too, except the
                    # lines that run the other way.
                    neighbor = self.grid[ay][ax]
                    adjacent = self._neutralize_road(self.tile_id(neighbor))
                    crosswise = (
                        (VPOWER, VERTICAL_ROAD_POWER, 222) if bit in (1, 4)
                        else (HPOWER, HORIZONTAL_ROAD_POWER, 221)
                    )
                    if neighbor & CONDUCTIVE_BIT and adjacent not in crosswise:
                        mask |= bit
                self.grid[ny][nx] = (value & ~TILE_MASK) | POWER_CONNECTION_TILES[mask]

    def _refresh_border(self, left: int, top: int, size: int) -> None:
        """C checkBorder: redraw the roads, rails and lines that touch a new building."""
        for step in range(size):
            for x, y in (
                (left + step, top - 1), (left + step, top + size),
                (left - 1, top + step), (left + size, top + step),
            ):
                if self.in_bounds(x, y):
                    self._refresh_roads(x, y)
                    self._refresh_rails(x, y)
                    self._refresh_wires(x, y)

    def _refresh_rails(self, x: int, y: int) -> None:
        for ny in range(max(0, y - 1), min(MAP_HEIGHT, y + 2)):
            for nx in range(max(0, x - 1), min(MAP_WIDTH, x + 2)):
                value = self.grid[ny][nx]
                tile_id = self.tile_id(value)
                if not LAND_RAIL_FIRST <= tile_id <= LAND_RAIL_LAST:
                    continue

                mask = 0
                for bit, (dx, dy) in zip((1, 2, 4, 8), ((0, -1), (1, 0), (0, 1), (-1, 0))):
                    ax, ay = nx + dx, ny + dy
                    if not self.in_bounds(ax, ay):
                        continue
                    adjacent = self.tile_id(self.grid[ay][ax])
                    rail_mask = RAIL_DIRECTION_MASKS.get(adjacent)
                    opposite_bit = {1: 4, 2: 8, 4: 1, 8: 2}[bit]
                    if (LAND_RAIL_FIRST <= adjacent <= LAND_RAIL_LAST
                            or rail_mask is not None and rail_mask & opposite_bit):
                        mask |= bit
                self.grid[ny][nx] = (value & ~TILE_MASK) | RAIL_CONNECTION_TILES[mask]

    def _connection_mask(self, x: int, y: int, predicate) -> int:
        mask = 0
        for bit, (dx, dy) in zip((1, 2, 4, 8), ((0, -1), (1, 0), (0, 1), (-1, 0))):
            nx, ny = x + dx, y + dy
            if self.in_bounds(nx, ny) and predicate(self.tile_id(self.grid[ny][nx])):
                mask |= bit
        return mask

    @staticmethod
    def _is_vegetation(tile_id: int) -> bool:
        """Check if tile is vegetation (trees, parks)."""
        return 21 <= tile_id <= 43

    def _clears_for_building(self, tile_id: int) -> bool:
        """C tally: shore, vegetation, rubble, debris and plain power lines give way to a
        building, for $1 a tile, while the auto-bulldoze option is on."""
        return self.auto_bulldoze and (
            WATER_HIGH_TILE >= tile_id > CHANNEL
            or self._is_vegetation(tile_id)
            or RUBBLE_FIRST <= tile_id < FLOOD_FIRST
            or HORIZONTAL_POWER <= tile_id <= 220
            or TINYEXP <= tile_id <= LASTTINYEXP + 2
        )

    def _is_network_ground(self, value: int) -> bool:
        """C connectTile: where a road, rail or line can start on land. Bare ground, or what
        the auto-bulldozer clears; a shore only when it can be bulldozed."""
        tile_id = self.tile_id(value)
        if tile_id == DIRT:
            return True
        return self.auto_bulldoze and (
            WATER_HIGH_TILE >= tile_id > CHANNEL and bool(value & BULLDOZE_BIT)
            or self._is_vegetation(tile_id)
            or RUBBLE_FIRST <= tile_id < FLOOD_FIRST
            or TINYEXP <= tile_id <= LASTTINYEXP + 2
        )

    @staticmethod
    def _is_road(tile_id: int) -> bool:
        return ROAD_FIRST <= tile_id <= ROAD_LAST

    @staticmethod
    def _neighbors(x: int, y: int, size: int = 1) -> list[tuple[int, int]]:
        if size == 1:
            return [
                (nx, ny)
                for nx, ny in ((x - 1, y), (x + 1, y), (x, y - 1), (x, y + 1))
                if ClassicCity.in_bounds(nx, ny)
            ]
        return [
            (nx, ny)
            for ny in range(y - 1, y + size + 1)
            for nx in range(x - 1, x + size + 1)
            if ClassicCity.in_bounds(nx, ny) and (nx, ny) != (x, y)
        ]