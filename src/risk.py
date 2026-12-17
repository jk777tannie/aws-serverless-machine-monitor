"""Rule-based risk flags for one machine reading.

The thresholds are the ones used in the "Risk Factor Summary" table of the
R-Shiny predictive maintenance app. The overall level (how many flags make a
machine moderate or high risk) is a simple rule chosen for this project; it is
not a trained model.
"""

FLAG_RULES = {
    "high_temperature": lambda r: r["temperature_c"] > 85,
    "high_vibration": lambda r: r["vibration_mms"] > 18,
    "maintenance_overdue": lambda r: r["last_maintenance_days_ago"] > 300,
    "elevated_error_codes": lambda r: r["error_codes_last_30_days"] > 5,
    "low_remaining_life": lambda r: r["remaining_useful_life_days"] < 100,
}


def assess(reading: dict) -> dict:
    """Return the triggered flags and an overall level: low, moderate or high."""
    flags = [name for name, rule in FLAG_RULES.items() if rule(reading)]
    if len(flags) >= 3:
        level = "high"
    elif flags:
        level = "moderate"
    else:
        level = "low"
    return {"flags": flags, "risk_level": level}
