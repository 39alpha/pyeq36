"""Utility function used by the parsers."""

import re
from typing import cast

import numpy as np

from eq36.parsers.exceptions import ParserError

_FORTRAN_FLOAT_RE: re.Pattern[str] = re.compile(r"([-\+]?\d+(\.\d+)?)([-\+]\d+)")
_NUMERIC_FALLBACK_RE: re.Pattern[str] = re.compile(r"[0-9Ee\+\.-]+")


def field_as_float(field: str) -> np.float64:
    """Parse a string from an EQ3/6 output file as a `float`."""
    field = field.strip()
    if field == "N/A" or "*" in field:
        return np.float64(np.nan)

    try:
        return np.float64(field)
    except ValueError:
        pass

    match = _FORTRAN_FLOAT_RE.match(field)
    if match:
        return np.float64(match[1] + "e" + match[3])

    fallback = _NUMERIC_FALLBACK_RE.search(field)
    if fallback is not None:
        try:
            return np.float64(fallback[0])
        except ValueError:
            pass

    msg = f"failed to read {field!r} as float"
    raise ParserError(msg)


def safe_log10(value: np.float64) -> np.float64:
    """Compute the base-10 logarithm of a value, returning exceptional values for ill-defined cases."""
    if value > 0:
        return cast("np.float64", np.log10(value))
    if value == 0:
        return -np.float64(np.inf)
    return np.float64(np.nan)


def header_pattern(header: str) -> str:
    """Build a regex for an EQ3/6 header pattern."""
    return rf"^\s*---\s+{header}\s+---\s*$"


def capture_header_pattern() -> str:
    """Build a regex for an EQ3/6 header pattern with capturing."""
    return r"^\s*---\s+(.*)\s+---\s*$"


def require_phase_field(value: np.float64 | None, field: str, phase: str) -> np.float64:
    """Require that a value be provided, reporting the field and phase if it is missing."""
    if value is None:
        msg = f"missing {field} for {phase}"
        raise ParserError(msg)
    return value


__all__ = [
    "capture_header_pattern",
    "field_as_float",
    "header_pattern",
    "require_phase_field",
    "safe_log10",
]
