"""Weather risk rules from the assessment brief.

Levels are integers so they can be compared and averaged:
0 Low, 1 Moderate, 2 High, 3 Severe, 4 No Travel.

Boundary handling (the brief's ranges touch, so we pick one reading):
a value equal to a lower bound belongs to the higher level, except the
"No Travel" rain/snow limits which are strict (> 1.00 in/hr, > 3.0 in/hr),
matching the table. Wind >= 55 mph is No Travel.
"""

LOW, MODERATE, HIGH, SEVERE, NO_TRAVEL = range(5)
LEVEL_NAMES = ["Low", "Moderate", "High", "Severe", "No Travel"]

# (lower bound of Moderate, High, Severe, No Travel, no_travel_is_strict)
WIND_BOUNDS = (25.0, 35.0, 45.0, 55.0, False)
RAIN_BOUNDS = (0.10, 0.25, 0.50, 1.00, True)
SNOW_BOUNDS = (0.5, 1.0, 2.0, 3.0, True)


def _classify(value, bounds):
    moderate, high, severe, no_travel, strict = bounds
    if (value > no_travel) if strict else (value >= no_travel):
        return NO_TRAVEL
    if value >= severe:
        return SEVERE
    if value >= high:
        return HIGH
    if value >= moderate:
        return MODERATE
    return LOW


def wind_level(mph):
    return _classify(mph, WIND_BOUNDS)


def rain_level(inches_per_hour):
    return _classify(inches_per_hour, RAIN_BOUNDS)


def snow_level(inches_per_hour):
    return _classify(inches_per_hour, SNOW_BOUNDS)


def apply_load_rules(level, wind_mph, load_lb):
    """Raise the wind-driven level for heavy loads."""
    if wind_mph >= 55:
        return NO_TRAVEL
    if 45 <= wind_mph < 55 and load_lb > 30000:
        return NO_TRAVEL
    if 35 <= wind_mph < 45 and load_lb > 40000:
        return max(level, SEVERE)
    return level


def checkpoint_risk(wind_mph, rain_in_hr, snow_in_hr, load_lb):
    """Return (overall_level, per_condition_levels dict)."""
    wind = apply_load_rules(wind_level(wind_mph), wind_mph, load_lb)
    rain = rain_level(rain_in_hr)
    snow = snow_level(snow_in_hr)
    return max(wind, rain, snow), {"wind": wind, "rain": rain, "snow": snow}
