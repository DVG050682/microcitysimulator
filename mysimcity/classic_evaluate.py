"""City evaluation for classic cities: a port of the C++ evaluate.cpp.

Runs with the tax collection every 48 ticks (C simulate.cpp, phase 9). It computes the
city population and class, the assessed value, the top complaints (problem voting), the
city score and the approval percentage shown to the player.
"""

from __future__ import annotations

# C CityVotingProblems
PROBLEM_CRIME, PROBLEM_POLLUTION, PROBLEM_HOUSING, PROBLEM_TAXES = 0, 1, 2, 3
PROBLEM_TRAFFIC, PROBLEM_UNEMPLOYMENT, PROBLEM_FIRE = 4, 5, 6
NUM_PROBLEMS = 7  # CVP_NUMPROBLEMS: the problems that get votes
PROBLEM_COMPLAINTS = 4  # CVP_PROBLEM_COMPLAINTS: how many complaints are shown
PROBNUM = 10  # C PROBNUM (the vote loop runs over PROBNUM + 1 slots, see voteProblems)
PROBLEM_NONE = NUM_PROBLEMS  # C CVP_NUMPROBLEMS: "no problem" marker

# English labels from content/micropolis/data/strings_en-US.xml
PROBLEM_NAMES = ("Crime", "Pollution", "Housing", "Taxes", "Traffic", "Unemployment", "Fire")

# C CityClass; the thresholds are C getCityClass
CITY_CLASSES = ("village", "town", "city", "capital", "metropolis", "megalopolis")
_CLASS_LIMITS = (2_000, 10_000, 50_000, 100_000, 500_000)

MAX_ROAD_EFFECT = 32
MAX_POLICE_STATION_EFFECT = 1_000
MAX_FIRE_STATION_EFFECT = 1_000


def _cdiv(a: int, b: int) -> int:
    """C integer division (truncates toward zero)."""
    q = abs(a) // abs(b)
    return q if (a >= 0) == (b >= 0) else -q


def _clamp(value: int, low: int, high: int) -> int:
    return max(low, min(high, value))


def city_class_for(population: int) -> str:
    """C getCityClass."""
    index = 0
    for limit in _CLASS_LIMITS:
        if population > limit:
            index += 1
    return CITY_CLASSES[index]


def get_population(res_pop: int, com_pop: int, ind_pop: int) -> int:
    """C getPopulation: residents plus eight workers per commercial/industrial unit, times 20."""
    return (res_pop + (com_pop + ind_pop) * 8) * 20


def get_assessed_value(city) -> int:
    """C getAssessedValue (in dollars)."""
    z = city.road_total * 5
    z += city.rail_total * 10
    z += city.police_station_pop * 1000
    z += city.fire_station_pop * 1000
    z += city.hospital_pop * 400
    z += city.stadium_pop * 3000
    z += city.seaport_pop * 5000
    z += city.airport_pop * 10000
    z += city.coal_power_pop * 3000
    z += city.nuclear_power_pop * 6000
    return z * 1000


def _traffic_average(city) -> int:
    """C getTrafficAverage: mean traffic over the land cells (land value > 0), times 2.4."""
    total = 0
    count = 1
    for y, row in enumerate(city.maps.land_value):
        for x, land_value in enumerate(row):
            if land_value > 0:
                total += city.maps.traffic[y][x]
                count += 1
    return int(_cdiv(total, count) * 2.4)


def _unemployment(c: dict) -> int:
    """C getUnemployment: the share of residents without a job, 0..255."""
    b = (c["commercial"] + c["industrial"]) * 8
    if b == 0:
        return 0
    r = c["residential"] / b
    return min(int((r - 1) * 255), 255)


def _fire_severity(city) -> int:
    """C getFireSeverity."""
    return min(city.fire_pop * 5, 255)


def _vote_problems(city, table: list[int]) -> None:
    """C voteProblems: 100 votes cast at random over the problems, weighted by their severity."""
    votes = [0] * (PROBNUM + 1)
    # The C loop steps 0..PROBNUM and its test `problem > PROBNUM` lets index PROBNUM through;
    # that slot has no problem, so it has severity 0 here (C reads past the array there).
    padded = list(table) + [0]
    problem = 0
    vote_count = 0
    loop_count = 0
    while vote_count < 100 and loop_count < 600:
        if city.random.randrange(300) < padded[problem]:
            votes[problem] += 1
            vote_count += 1
        problem += 1
        if problem > PROBNUM:
            problem = 0
        loop_count += 1
    city.problem_votes = votes[:NUM_PROBLEMS]


def _do_problems(city, table: list[int]) -> None:
    """C doProblems: fill the severity table, vote, and pick the top complaints."""
    c = city._census_work
    table[PROBLEM_CRIME] = city.maps.crime_average
    table[PROBLEM_POLLUTION] = city.maps.pollution_average
    table[PROBLEM_HOUSING] = city.maps.land_value_average * 7 // 10
    table[PROBLEM_TAXES] = city.tax_rate * 10
    city.traffic_average = _traffic_average(city)
    table[PROBLEM_TRAFFIC] = city.traffic_average
    table[PROBLEM_UNEMPLOYMENT] = _unemployment(c)
    table[PROBLEM_FIRE] = _fire_severity(city)
    _vote_problems(city, table)

    taken = [False] * NUM_PROBLEMS
    order = [PROBLEM_NONE] * PROBLEM_COMPLAINTS
    for z in range(PROBLEM_COMPLAINTS):
        max_votes = 0
        best = PROBLEM_NONE
        for i in range(NUM_PROBLEMS):
            if city.problem_votes[i] > max_votes and not taken[i]:
                best = i
                max_votes = city.problem_votes[i]
        order[z] = best
        if best < NUM_PROBLEMS:
            taken[best] = True
    city.problem_order = order


def _get_score(city, table: list[int]) -> None:
    """C getScore: move the city score toward this evaluation's value."""
    last = city.city_score
    x = sum(table[:NUM_PROBLEMS])
    x = _cdiv(x, 3)
    x = min(x, 256)
    z = _clamp((256 - x) * 4, 0, 1000)
    if city.res_cap:
        z = int(z * 0.85)
    if city.com_cap:
        z = int(z * 0.85)
    if city.ind_cap:
        z = int(z * 0.85)
    if city.road_effect < MAX_ROAD_EFFECT:
        z -= MAX_ROAD_EFFECT - city.road_effect
    if city.police_effect < MAX_POLICE_STATION_EFFECT:
        z = int(z * (0.9 + city.police_effect / (10.0001 * MAX_POLICE_STATION_EFFECT)))
    if city.fire_effect < MAX_FIRE_STATION_EFFECT:
        z = int(z * (0.9 + city.fire_effect / (10.0001 * MAX_FIRE_STATION_EFFECT)))
    if city.res_valve < -1000:
        z = int(z * 0.85)
    if city.com_valve < -1000:
        z = int(z * 0.85)
    if city.ind_valve < -1000:
        z = int(z * 0.85)

    pop = city.city_pop
    delta = city.city_pop_delta
    sm = 1.0
    if pop == 0 or delta == 0:
        sm = 1.0  # nobody, or no migration
    elif delta == pop:
        sm = 1.0  # the city sprang into existence or doubled
    elif delta > 0:
        sm = delta / pop + 1.0
    elif delta < 0:
        sm = 0.95 + delta / (pop - delta)
    z = int(z * sm)

    z = z - _fire_severity(city) - city.tax_rate  # fires and taxes lower the score

    tm = city.unpowered_zone_count + city.powered_zone_count  # unpowered zones lower the score
    if tm > 0:
        z = int(z * (city.powered_zone_count / tm))
    z = _clamp(z, 0, 1000)
    city.city_score = _cdiv(city.city_score + z, 2)
    city.city_score_delta = city.city_score - last


def _do_votes(city) -> None:
    """C doVotes: 100 residents vote; each votes yes with probability score/1000."""
    city.city_yes = 0
    for _ in range(100):
        if city.random.randrange(1000) < city.city_score:
            city.city_yes += 1


def _eval_init(city) -> None:
    """C evalInit: a city with nobody in it starts again at score 500."""
    city.city_yes = 0
    city.city_pop = 0
    city.city_pop_delta = 0
    city.assessed_value = 0
    city.city_score = 500
    city.city_score_delta = 0
    city.problem_votes = [0] * NUM_PROBLEMS
    city.problem_order = [PROBLEM_NONE] * PROBLEM_COMPLAINTS


def city_evaluation(city) -> None:
    """C cityEvaluation, run once per tax period on the census of this cycle."""
    c = city._census_work
    total_pop = c["residential"] // 8 + c["commercial"] + c["industrial"]  # C totalPop
    if total_pop <= 0:
        _eval_init(city)
        city.city_yes = 50  # no population: no voting, so 50/50
        return

    table = [0] * PROBNUM
    city.assessed_value = get_assessed_value(city)
    old_pop = city.city_pop
    city.city_pop = get_population(c["residential"], c["commercial"], c["industrial"])
    city.city_pop_delta = city.city_pop - old_pop
    _do_problems(city, table)
    _get_score(city, table)
    _do_votes(city)
