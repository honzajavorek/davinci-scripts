"""Hand-built analysis dicts for the Resolve tests"""

LEVEL_NAMES = ("beat", "bar", "half-phrase", "phrase")


def level(name, times, confidence=1.0, skipped=()):
    return {
        "level": name,
        "times": list(times),
        "skipped": [{"start": start, "end": end} for start, end in skipped],
        "confidence": confidence,
    }


def analysis(*levels):
    """An analysis with all four levels; the ones not given are empty"""
    given = {item["level"]: item for item in levels}
    full = [given.get(name, level(name, [])) for name in LEVEL_NAMES]
    return {"version": 1, "duration": 100.0, "meter": 4, "levels": full}
