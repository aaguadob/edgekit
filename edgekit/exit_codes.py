"""Exit codes shared by every command (see SPEC.md, Architecture)."""

from enum import IntEnum


class ExitCode(IntEnum):
    SUCCESS = 0  # success
    FAILED = 1  # ran, but a check or constraint failed (the report says which)
    CANNOT_RUN = 2  # could not run (wrong device, missing input, missing container)
