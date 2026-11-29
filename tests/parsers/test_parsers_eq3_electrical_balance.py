"""Test the electrical balance handlers of the section-based EQ3 output parser, `eq36.parsers.parsers`."""

from __future__ import annotations

import re
from dataclasses import fields
from typing import cast

import numpy as np
import pytest

from eq36.parsers.exceptions import ParserError
from eq36.parsers.parsers import (
    ElectricalBalanceTotals,
    Header,
    Section,
    parse_eq3,
    read_electrical_balance_totals,
)
from tests.parsers.test_parsers_eq3 import DATA_DIR, MULTIPLE_PROBLEMS, header_text, outputs, read_lines

## The header of the electrical balance totals
TOTALS_HEADER = "Electrical Balance Totals"

## The column header of the electrical balance totals, as `scripx` writes it (format 1250)
TOTALS_UNITS = ["\n", "                                  eq/kg.H2O\n", "\n"]

## The lines of the electrical balance totals, as `scripx` writes them (format 1260)
TOTALS_LINES = [
    "        Sigma(mz) cations=     5.6661639761E-03\n",
    "         Sigma(mz) anions=    -5.6661639063E-03\n",
    "             Total charge=     1.1332327882E-02\n",
    "              Mean charge=     5.6661639412E-03\n",
    "         Charge imbalance=     6.9722231461E-11\n",
]

## The lines that follow the electrical balance totals, as `scripx` writes them (format 1270)
IMBALANCE_LINES = [
    "\n",
    "\n",
    "         The electrical imbalance is:\n",
    "\n",
    "              0.0000 per cent of the total charge\n",
    "              0.0000 per cent of the mean charge\n",
    "\n",
]

## The electrical balance totals in `TOTALS_LINES`
TOTALS = ElectricalBalanceTotals(
    cations=np.float64(5.6661639761e-03),
    anions=np.float64(-5.6661639063e-03),
    total_charge=np.float64(1.1332327882e-02),
    mean_charge=np.float64(5.6661639412e-03),
    charge_imbalance=np.float64(6.9722231461e-11),
)


def totals_section(*lines: str) -> Section:
    """
    Build an electrical balance totals section, starting at index 100.

    @param lines The lines of the section after its header

    @return The section
    """
    return Section(Header(pattern=TOTALS_HEADER), 100, [header_text(TOTALS_HEADER), *lines], header_text=TOTALS_HEADER)


def assert_totals_match(totals: ElectricalBalanceTotals, expected: ElectricalBalanceTotals) -> None:
    """
    Assert that electrical balance totals match the expected totals, to a relative tolerance of `1e-12`.

    @param totals   The electrical balance totals
    @param expected The expected electrical balance totals
    """
    for field in fields(ElectricalBalanceTotals):
        value = getattr(totals, field.name)
        assert isinstance(value, np.float64), field.name
        assert value == pytest.approx(getattr(expected, field.name), rel=1e-12), field.name


@pytest.mark.parametrize(
    "trailing",
    [IMBALANCE_LINES, ["\n"], []],
    ids=["with-imbalance", "followed-by-blank", "at-section-end"],
)
def test_read_electrical_balance_totals(trailing: list[str]) -> None:
    """
    Ensure that `read_electrical_balance_totals` reads the totals, wherever the section ends after them.

    @param trailing The lines that follow the totals
    """
    output = read_electrical_balance_totals(totals_section(*TOTALS_UNITS, *TOTALS_LINES, *trailing))
    assert list(output) == ["electrical_balance_totals"]
    assert_totals_match(cast("ElectricalBalanceTotals", output.get("electrical_balance_totals")), TOTALS)


@pytest.mark.parametrize(
    "lines",
    [[], TOTALS_UNITS, [*TOTALS_UNITS, *IMBALANCE_LINES]],
    ids=["header-only", "units-only", "no-totals"],
)
def test_read_electrical_balance_totals_without_totals(lines: list[str]) -> None:
    """
    Ensure that `read_electrical_balance_totals` raises a `ParserError` at the section's header without totals.

    @param lines The lines of the section after its header
    """
    missing = "['anions', 'cations', 'charge_imbalance', 'mean_charge', 'total_charge']"
    with pytest.raises(
        ParserError, match=re.escape(f"failed to find electrical balance totals: {missing} at line 101")
    ):
        _ = read_electrical_balance_totals(totals_section(*lines))


@pytest.mark.parametrize(
    ("lines", "missing"),
    [
        (TOTALS_LINES[:1], "['anions', 'charge_imbalance', 'mean_charge', 'total_charge']"),
        (TOTALS_LINES[:4], "['charge_imbalance']"),
        (
            [*TOTALS_LINES[:2], "\n", "         The electrical imbalance is:\n", *TOTALS_LINES[2:]],
            "['charge_imbalance', 'mean_charge', 'total_charge']",
        ),
        ([*TOTALS_LINES[:2], *TOTALS_LINES[3:]], "['total_charge']"),
    ],
    ids=["cations-only", "truncated", "split-block", "missing-total-charge"],
)
def test_read_electrical_balance_totals_rejects_incomplete_totals(lines: list[str], missing: str) -> None:
    """
    Ensure that `read_electrical_balance_totals` raises a `ParserError` at the section's header for incomplete totals.

    The block of totals starts at `Sigma(mz) cations` and ends at the first line that is neither blank nor a total. The
    error names the missing totals, in order.

    @param lines   The lines of the totals
    @param missing The keys of the missing totals, as printed in the message
    """
    section = totals_section(*TOTALS_UNITS, *lines, *IMBALANCE_LINES)
    with pytest.raises(
        ParserError, match=re.escape(f"failed to find electrical balance totals: {missing} at line 101")
    ):
        _ = read_electrical_balance_totals(section)


def test_read_electrical_balance_totals_rejects_duplicate_total() -> None:
    """Ensure that `read_electrical_balance_totals` raises a `ParserError` at the line of a repeated total."""
    lines = [*TOTALS_LINES, TOTALS_LINES[2]]
    with pytest.raises(ParserError, match=re.escape("duplicate Total charge entry at line 110")):
        _ = read_electrical_balance_totals(totals_section(*TOTALS_UNITS, *lines, *IMBALANCE_LINES))


## The line of an EQ3 output giving an electrical balance total
TOTAL_LINE = re.compile(
    r"^\s+(Sigma\(mz\) cations|Sigma\(mz\) anions|Total charge|Mean charge|Charge imbalance)=\s+(\S+)$"
)

## The fields of `ElectricalBalanceTotals` by the name of the total
TOTAL_FIELDS = {
    "Sigma(mz) cations": "cations",
    "Sigma(mz) anions": "anions",
    "Total charge": "total_charge",
    "Mean charge": "mean_charge",
    "Charge imbalance": "charge_imbalance",
}


def read_totals(lines: list[str]) -> ElectricalBalanceTotals:
    """
    Read the electrical balance totals of an EQ3 output independently of the parser.

    @param lines The lines of the output

    @return The electrical balance totals
    """
    start = next(i for i, line in enumerate(lines) if line.strip() == header_text(TOTALS_HEADER).strip())
    values: dict[str, np.float64] = {}
    for line in lines[start + 1 : start + 4 + len(TOTAL_FIELDS)]:
        if match := TOTAL_LINE.match(line):
            values[TOTAL_FIELDS[match.group(1)]] = np.float64(match.group(2))
    return ElectricalBalanceTotals(**values)


@pytest.mark.parametrize("output", outputs((MULTIPLE_PROBLEMS, "multiple problems")))
def test_parse_eq3_reads_electrical_balance_totals(output: str) -> None:
    """
    Ensure that `parse_eq3` reads the electrical balance totals of an EQ3 output.

    @param output The path of the output file, relative to `DATA_DIR`
    """
    parsed = cast("dict[str, object]", parse_eq3(DATA_DIR / output))
    assert_totals_match(
        cast("ElectricalBalanceTotals", parsed["electrical_balance_totals"]), read_totals(read_lines(output))
    )
