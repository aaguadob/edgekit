import os

from hypothesis import HealthCheck, settings

# Shared CI runners are slow, so no per-example deadline; in CI the examples are fixed
# (derandomize) and not remembered between runs, so a red run is reproducible.
settings.register_profile("default", deadline=None)
settings.register_profile(
    "ci",
    deadline=None,
    derandomize=True,
    database=None,
    suppress_health_check=[HealthCheck.too_slow],
)
settings.load_profile("ci" if os.environ.get("CI") else "default")
