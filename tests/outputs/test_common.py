"""Test the saturation table readers shared by the EQ3 and EQ6 output parsers, `eq36.outputs.common`."""

from __future__ import annotations

import re

import numpy as np
import pytest

from eq36.outputs.common import read_saturation_table, read_saturation_table_block
from eq36.outputs.exceptions import ParserError
from eq36.outputs.models import PhaseSaturation, SaturationState
from tests.outputs.helpers import (
    section_of,
)

## A saturation table as EQ3/6 writes it, preceded by its column header, followed by a blank line and a line that is
## not read
SATURATION_TABLE = [
    "       Phase                      Log Q/K    Affinity, kcal\n",
    "\n",
    "     Albite                      -1.23456     -1.68420\n",
    "     Calcite                      0.00012      0.00016     SATD\n",
    "     Quartz                       0.52731      0.71933     SSATD\n",
    "     antigorite                 -757.80781   **********\n",
    "     Fe(OH)3 (ppd)                3.10000      4.22000     SSATD\n",
    "\n",
    "     ignored                      1.0          2.0\n",
]


def test_read_saturation_table_block() -> None:
    """
    Ensure that `read_saturation_table_block` reads named rows of floats with saturation states, up to a blank line.

    A row without a status is undersaturated, an overflowed value is NaN, and names may contain spaces.
    """
    table = read_saturation_table_block(section_of(SATURATION_TABLE), 2)
    assert [(entry.name, entry.saturation_state) for entry in table] == [
        ("Albite", SaturationState.UNDERSATURATED),
        ("Calcite", SaturationState.SATURATED),
        ("Quartz", SaturationState.SUPERSATURATED),
        ("antigorite", SaturationState.UNDERSATURATED),
        ("Fe(OH)3 (ppd)", SaturationState.SUPERSATURATED),
    ]
    assert (table[1].log_qk, table[1].affinity) == (pytest.approx(0.00012), pytest.approx(0.00016))
    assert table[3].log_qk == pytest.approx(-757.80781)
    assert np.isnan(table[3].affinity)
    assert all(type(value) is float for entry in table for value in (entry.log_qk, entry.affinity))


@pytest.mark.parametrize(
    ("stop", "count"),
    [(3, 1), (4, 2), (7, 5), (9, 5), (len(SATURATION_TABLE) + 1, 5)],
    ids=["first-row", "within", "at-block-end", "past-block-end", "past-section-end"],
)
def test_read_saturation_table_block_with_stop(stop: int, count: int) -> None:
    """
    Ensure that `read_saturation_table_block` reads up to, but not including, `stop` or the first blank line.

    @param stop  The limit on the index one past the last row to read
    @param count The expected number of rows read
    """
    table = read_saturation_table_block(section_of(SATURATION_TABLE), 2, stop=stop)
    assert len(table) == count


@pytest.mark.parametrize(
    ("start", "stop"),
    [(1, None), (2, 2), (len(SATURATION_TABLE), None)],
    ids=["at-blank-line", "stop-at-start", "at-section-end"],
)
def test_read_saturation_table_block_rejects_empty_block(start: int, stop: int | None) -> None:
    """
    Ensure that `read_saturation_table_block` raises a `ParserError`, located at the section's first line, without rows.

    @param start The index at which the table starts
    @param stop  The limit on the index one past the last row to read, or `None`
    """
    with pytest.raises(ParserError, match=re.escape("no saturation states found at line 101")):
        _ = read_saturation_table_block(section_of(SATURATION_TABLE), start, stop=stop)


@pytest.mark.parametrize(
    "line",
    ["     None\n", "        Phases with affinities less than -10 kcal are not listed.\n"],
    ids=["none", "cut-off-note"],
)
def test_read_saturation_table_block_of_empty_sentinel(line: str) -> None:
    """
    Ensure that `read_saturation_table_block` reads no rows if the table starts with `None` or the cut-off note.

    @param line The first line of the table
    """
    lines = [*SATURATION_TABLE[:2], line, "\n"]
    assert read_saturation_table_block(section_of(lines), 2) == []


def test_read_saturation_table_block_with_empty_sentinels() -> None:
    """
    Ensure that `read_saturation_table_block` reads no rows only for the given `empty_sentinels`.

    With other sentinels, `None` is read as a row, and rejected for having no values.
    """
    lines = [*SATURATION_TABLE[:2], "     Nothing to see\n", "\n"]
    assert read_saturation_table_block(section_of(lines), 2, empty_sentinels=("Nothing",)) == []
    lines = [*SATURATION_TABLE[:2], "     None\n", "\n"]
    with pytest.raises(ParserError, match=re.escape("expected 2 columns, got 0 at line 103")):
        _ = read_saturation_table_block(section_of(lines), 2, empty_sentinels=("Nothing",))


@pytest.mark.parametrize(
    ("line", "message"),
    [
        ("     Albite                      -1.23456\n", "expected 2 columns, got 1 at line 103"),
        ("     Calcite                      0.00016     SATD\n", "expected 2 columns, got 1 at line 103"),
        ("     Calcite\n", "expected 2 columns, got 0 at line 103"),
        ("     Calcite     0.00012      0.00016     XSATD\n", "failed to read 'XSATD' as float"),
    ],
    ids=["short-row", "short-row-with-status", "name-only", "unknown-status"],
)
def test_read_saturation_table_block_rejects_rows(line: str, message: str) -> None:
    """
    Ensure that `read_saturation_table_block` raises a `ParserError` for a row with too few values or an unknown status.

    A short row is located at its line, not counting the status as a column. An unknown status is read as a value.

    @param line    The row
    @param message The expected error message
    """
    lines = [*SATURATION_TABLE[:2], line, "\n"]
    with pytest.raises(ParserError, match=re.escape(message)):
        _ = read_saturation_table_block(section_of(lines), 2)


## `SATURATION_TABLE` after a line that is not part of the table
HEADED_SATURATION_TABLE = [" Some text.\n", *SATURATION_TABLE]


def test_read_saturation_table() -> None:
    """Ensure that `read_saturation_table` reads the table of log Q/K and affinity after its `Affinity, kcal` header."""
    table = read_saturation_table(section_of(HEADED_SATURATION_TABLE))
    assert [entry.name for entry in table] == ["Albite", "Calcite", "Quartz", "antigorite", "Fe(OH)3 (ppd)"]
    assert all(isinstance(entry, PhaseSaturation) for entry in table)


@pytest.mark.parametrize(
    "line",
    ["     None\n", "        Phases with affinities less than -10 kcal are not listed.\n"],
    ids=["none", "cut-off-note"],
)
def test_read_saturation_table_of_empty_sentinel(line: str) -> None:
    """
    Ensure that `read_saturation_table` reads no rows if the table is `None` or the cut-off note.

    @param line The first line of the table
    """
    assert read_saturation_table(section_of([*HEADED_SATURATION_TABLE[:3], line, "\n"])) == []


@pytest.mark.parametrize(
    "lines",
    [[" Some text.\n"], HEADED_SATURATION_TABLE[:2], [*HEADED_SATURATION_TABLE[:3], "\n"]],
    ids=["no-column-header", "ends-at-column-header", "blank-lines-only"],
)
def test_read_saturation_table_rejects_missing_table(lines: list[str]) -> None:
    """
    Ensure that `read_saturation_table` raises a `ParserError`, located at the section's first line, without a table.

    @param lines The lines of the section
    """
    with pytest.raises(ParserError, match=re.escape("no saturation states found at line 101")):
        _ = read_saturation_table(section_of(lines))
