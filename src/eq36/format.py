"""The format of EQ3/6 input and PICKUP files."""

from enum import Enum


class InputFormat(str, Enum):
    """The format of an input or PICKUP file."""

    ## Menu ("D") format
    MENU = "D"
    ## Compact ("W") format
    COMPACT = "W"


__all__ = ["InputFormat"]
