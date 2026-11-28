"""Test the utility functions used by the EQ3/6 output parsers, `eq36.parsers.utils`."""

from __future__ import annotations

import re
import warnings

import numpy as np
import pytest

from eq36.parsers.exceptions import ParserError
from eq36.parsers.utils import capture_header_pattern, field_as_float, header_pattern, require_phase_field, safe_log10


@pytest.mark.parametrize(
    ("field", "expected"),
    [
        ("1.5", 1.5),
        ("  -2.25  ", -2.25),
        ("1.0E+03", 1.0e3),
        ("-4.5e-02", -4.5e-2),
        ("3.90882-146", 3.90882e-146),
        ("8.20043-123", 8.20043e-123),
        ("1.2+100", 1.2e100),
        ("+1.5+02", 1.5e2),
        ("-1-3", -1.0e-3),
        ("12.5%", 12.5),
    ],
)
def test_field_as_float(field: str, expected: float) -> None:
    """
    Ensure that `field_as_float` reads plain, Fortran-style and suffixed floating-point fields.

    Fortran drops the `E` from exponents with three digits, e.g. `3.90882-146`.

    @param field    The field to read
    @param expected The expected value
    """
    value = field_as_float(field)
    assert isinstance(value, np.float64)
    assert value == pytest.approx(expected, rel=1e-12)


@pytest.mark.parametrize(
    "field",
    ["**********", "*", "  *********  ", "1.0*", "N/A", "    N/A   "],
    ids=["overflow", "one-asterisk", "padded-overflow", "partial-overflow", "unavailable", "padded-unavailable"],
)
def test_field_as_float_reads_unavailable_values_as_nan(field: str) -> None:
    """
    Ensure that `field_as_float` reads a field with an asterisk, or `N/A`, as NaN.

    Fortran fills a field with asterisks when a value overflows its format, and EQ3/6 writes `N/A` for some values
    that cannot be computed.

    @param field The field to read
    """
    value = field_as_float(field)
    assert isinstance(value, np.float64)
    assert np.isnan(value)


@pytest.mark.parametrize("field", ["", "abc", "n/a", "NA", "1.2.3"])
def test_field_as_float_rejects_non_numeric_fields(field: str) -> None:
    """
    Ensure that `field_as_float` raises a `ParserError` for fields that are not numbers.

    @param field The field to read
    """
    with pytest.raises(ParserError, match=re.escape(f"failed to read {field!r} as float")):
        _ = field_as_float(field)


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        (100.0, 2.0),
        (1.0, 0.0),
        (1e-3, -3.0),
    ],
)
def test_safe_log10_of_positive_values(value: float, expected: float) -> None:
    """
    Ensure that `safe_log10` computes the base-10 logarithm of positive values.

    @param value    The value
    @param expected The expected logarithm
    """
    assert safe_log10(np.float64(value)) == pytest.approx(expected)


@pytest.mark.parametrize(
    ("value", "is_expected"),
    [
        (0.0, np.isneginf),
        (-1.0, np.isnan),
        (np.nan, np.isnan),
    ],
)
def test_safe_log10_of_ill_defined_values(value: float, is_expected: np.ufunc) -> None:
    """
    Ensure that `safe_log10` returns `-inf` for zero and `nan` otherwise, without warning.

    @param value       The value
    @param is_expected A predicate satisfied by the expected logarithm
    """
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        result = safe_log10(np.float64(value))
    assert is_expected(result)


@pytest.mark.parametrize(
    "line",
    [
        "--- Fugacities ---",
        "                     --- Fugacities ---\n",
        " --- Fugacities ---   \n",
    ],
)
def test_header_pattern_matches_header(line: str) -> None:
    """
    Ensure that `header_pattern` matches the header line, regardless of surrounding whitespace.

    @param line The header line
    """
    assert re.match(header_pattern("Fugacities"), line) is not None


@pytest.mark.parametrize(
    "line",
    [
        "Fugacities",
        " --- Fugacities",
        " --- Table of Fugacities ---",
        " --- Fugacities of Gases ---",
        " Gas  --- Fugacities ---  Fugacity",
    ],
)
def test_header_pattern_rejects_other_lines(line: str) -> None:
    """
    Ensure that `header_pattern` only matches lines consisting of the header alone.

    @param line The line
    """
    assert re.match(header_pattern("Fugacities"), line) is None


def test_header_pattern_accepts_regular_expressions() -> None:
    """Ensure that the header passed to `header_pattern` is interpreted as a regular expression."""
    line = "  --- Summary of Solid Phases (ES) ---\n"
    assert re.match(header_pattern(r"Summary of Solid Phases \(ES\)"), line) is not None
    assert re.match(header_pattern(".*"), line) is not None


@pytest.mark.parametrize(
    ("line", "header"),
    [
        ("           --- Saturation States of Pure Solids ---\n", "Saturation States of Pure Solids"),
        ("                --- serpentine-ss ---\n", "serpentine-ss"),
    ],
)
def test_capture_header_pattern_captures_header(line: str, header: str) -> None:
    """
    Ensure that `capture_header_pattern` captures the text of a header.

    @param line   The header line
    @param header The expected header
    """
    match = re.match(capture_header_pattern(), line)
    assert match is not None
    assert match[1] == header


def test_capture_header_pattern_rejects_non_headers() -> None:
    """Ensure that `capture_header_pattern` does not match lines which are not headers."""
    assert re.match(capture_header_pattern(), " - - - - - - - - - -\n") is None
    assert re.match(capture_header_pattern(), " Normal exit\n") is None


def test_require_phase_field_returns_value() -> None:
    """Ensure that `require_phase_field` returns the value when it is provided."""
    assert require_phase_field(np.float64(1.5), "log_qk", "pure solid calcite") == np.float64(1.5)


def test_require_phase_field_rejects_missing_value() -> None:
    """Ensure that `require_phase_field` raises a `ParserError` naming the field and phase when the value is missing."""
    with pytest.raises(ParserError, match="missing log_qk for pure solid calcite"):
        _ = require_phase_field(None, "log_qk", "pure solid calcite")
