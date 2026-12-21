"""Pure decision rules for `deploy` and `clean`: data in, data out, no files, no network."""

# Limits and margins are decimal values such as 0.2 or 19.0, but 40.0 - 39.8 is
# 0.20000000000000284 in floating point. Every comparison against a limit or a margin
# goes through these two helpers, so a value exactly at the margin counts as exactly at it.
TOLERANCE = 1e-9


def exceeds(value: float, limit: float) -> bool:
    """value is above limit (a value exactly at the limit does not exceed it)."""
    return value > limit + TOLERANCE


def within(value: float, limit: float) -> bool:
    """value is at or below limit."""
    return value <= limit + TOLERANCE
