"""City advice, growth news and the query texts: a port of message.cpp and doZoneStatus."""

from __future__ import annotations

from .classic_evaluate import CITY_CLASSES, city_class_for, get_population

# C checkGrowth: what is announced when the city reaches each class.
_GROWTH_NEWS = {
    "town": "Population has reached 2,000.",
    "city": "Population has reached 10,000.",
    "capital": "Population has reached 50,000.",
    "metropolis": "Population has reached 100,000.",
    "megalopolis": "Population has reached 500,000.",
}

# Names of the tile groups (stri.219), by the first tile of each group (tool.cpp idArray).
_TILE_GROUPS = (
    (0, "Clear"), (2, "Water"), (21, "Trees"), (44, "Rubble"), (48, "Flood"),
    (52, "Radioactive Waste"), (56, "Fire"), (64, "Road"), (208, "Power"), (224, "Rail"),
    (240, "Residential"), (405, "Hospital"), (414, "Church"), (423, "Commercial"),
    (612, "Industrial"), (693, "Seaport"), (709, "Airport"), (745, "Coal Power"),
    (761, "Fire Department"), (770, "Police Department"), (779, "Stadium"),
    (811, "Nuclear Power"), (828, "Draw Bridge"), (832, "Radar Dish"), (840, "Fountain"),
    (844, "Industrial"), (860, "Rubble"), (884, "Industrial"), (916, "Coal Power"),
    (932, "Stadium"), (948, "Draw Bridge"), (952, "Nuclear Power"), (956, "Church"),
)


def tile_group_name(tile_id: int) -> str:
    name = _TILE_GROUPS[0][1]
    for first, label in _TILE_GROUPS:
        if tile_id < first:
            break
        name = label
    return name


def zone_status(city, x: int, y: int) -> list[tuple[str, str]]:
    """C doZoneStatus + getDensity: the five ratings of the place under the query tool."""
    maps = city.maps
    density = maps.value_at_world("population", x, y)
    land = maps.value_at_world("land_value", x, y)
    crime = maps.value_at_world("crime", x, y)
    pollution = maps.value_at_world("pollution", x, y)
    growth = maps.rate_get(x, y)
    return [
        ("Density", ("Low", "Medium", "High", "Very High")[density >> 6 & 3]),
        ("Value", "Slum" if land < 30 else "Lower Class" if land < 80
         else "Middle Class" if land < 150 else "High"),
        ("Crime", ("Safe", "Light", "Moderate", "Dangerous")[crime >> 6 & 3]),
        ("Pollution", "Moderate" if 0 < pollution < 64
         else ("None", "Moderate", "Heavy", "Very Heavy")[pollution >> 6 & 3]),
        ("Growth", "Declining" if growth < 0 else "Stable" if growth == 0
         else "Fast Growth" if growth > 100 else "Slow Growth"),
    ]


def send_advice(city) -> None:
    """C sendMessages: each subject has its own turn in a 64-tick round."""
    turn = city.city_time & 63
    zones = city.zone_counts
    total_zones = sum(zones.values())
    census = city._census_work
    message = None
    if turn == 1 and total_zones // 4 >= zones["residential"]:
        message = "More residential zones needed."
    elif turn == 5 and total_zones // 8 >= zones["commercial"]:
        message = "More commercial zones needed."
    elif turn == 10 and total_zones // 8 >= zones["industrial"]:
        message = "More industrial zones needed."
    elif turn == 14 and total_zones > 10 and total_zones * 2 > city.count_networks()[0]:
        message = "More roads required."
    elif turn == 18 and total_zones > 50 and total_zones > city.count_networks()[1]:
        message = "Inadequate rail system."
    elif turn == 22 and total_zones > 10 and not city.coal_power_pop + city.nuclear_power_pop:
        message = "Build a Power Plant."
    elif turn == 26 and census["residential"] > 500 and not city.stadium_pop:
        message = "Residents demand a Stadium."
    elif turn == 28 and census["industrial"] > 70 and not city.seaport_pop:
        message = "Industry requires a Sea Port."
    elif turn == 30 and census["commercial"] > 100 and not city.airport_pop:
        message = "Commerce requires an Airport."
    elif turn == 32:
        powered, unpowered = city.powered_zone_count, city.unpowered_zone_count
        if powered + unpowered and powered / (powered + unpowered) < 0.7:
            message = "Blackouts reported. Check power map."
    elif turn == 35 and city.maps.pollution_average > 60:
        message = "Pollution very high."
    elif turn == 42 and city.maps.crime_average > 100:
        message = "Crime very high."
    elif turn == 45 and city.total_pop > 60 and not city.fire_station_pop:
        message = "Citizens demand a Fire Department."
    elif turn == 48 and city.total_pop > 60 and not city.police_station_pop:
        message = "Citizens demand a Police Department."
    elif turn == 51 and city.tax_rate > 12:
        message = "Citizens upset. The tax rate is too high."
    elif turn == 54 and city.road_effect < 20 and city.count_networks()[0] > 30:
        message = "Roads deteriorating, due to lack of funds."
    elif turn == 57 and city.fire_effect < 700 and city.total_pop > 20:
        message = "Fire departments need funding."
    elif turn == 60 and city.police_effect < 700 and city.total_pop > 20:
        message = "Police departments need funding."
    elif turn == 63 and city.traffic_average > 60:
        message = "Frequent traffic jams reported."
        for sound in ("HonkHonkMed", "HonkHonkLow", "HonkHonkHigh"):
            if city.get_random(5) == 1:
                city.make_sound(sound)
                break
    if message:
        if message == "Crime very high.":
            city.make_sound("Siren")
        city._report(message)


def check_growth(city) -> None:
    """C checkGrowth: tell the player when the city moves up to a new class.

    The C++ version also sends the text when a city shrinks to a smaller class, which
    reads as good news; only growth is announced here.
    """
    if city.city_time & 3:
        return
    census = city._census_work
    population = get_population(census["residential"], census["commercial"], census["industrial"])
    if city.last_growth_pop > 0:
        old = CITY_CLASSES.index(city_class_for(city.last_growth_pop))
        new = CITY_CLASSES.index(city_class_for(population))
        news = _GROWTH_NEWS.get(CITY_CLASSES[new])
        if new > old and news and news != city.last_growth_news:
            city._report(news)
            city.last_growth_news = news
    city.last_growth_pop = population
