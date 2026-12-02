"""
Test the section-based parsing machinery.

This covers `eq36.parsers.text`, `eq36.parsers.sections` and `eq36.parsers.parse`, along with the saturation table
readers shared by the EQ3 and EQ6 parsers in `eq36.parsers.common`.
"""

from __future__ import annotations

import io
import re
import string
from pathlib import Path
from typing import TYPE_CHECKING, Literal

import msgspec
import numpy as np
import pytest
from hypothesis import given
from hypothesis import strategies as st

from eq36.parsers.common import read_saturation_table, read_saturation_table_block
from eq36.parsers.exceptions import ParserError
from eq36.parsers.models import Output, PhaseSaturation, Problem, ReportedError, SaturationState
from eq36.parsers.parse import FileChunk, _location, parse, parse_step, split_sections
from eq36.parsers.sections import Header, Section
from eq36.parsers.text import (
    Property,
    Value,
    block_begin,
    block_end,
    field_as_float,
    indented_block_begin,
    indented_block_end,
    property_block_end,
    read_basic_table,
    read_indented_table_block,
    read_properties_block,
    read_table_block,
    read_value_list,
)
from tests.parsers.common import ERROR_LINES, ERROR_MESSAGE, XI_PREFIX, header_text, split

if TYPE_CHECKING:
    from collections.abc import Callable

    from eq36.parsers.eq3 import Eq3Data

SEPARATOR = " - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - -\n"


## Lines that are neither headers, separators, nor the lines that start a problem or a step.
FILLER = (
    st.text(alphabet=string.ascii_letters + string.digits + " .=()", max_size=40)
    .filter(lambda s: not s.startswith((" Reading problem", XI_PREFIX)))
    .map(lambda s: s + "\n")
)

## Fortran-style formats in which EQ3/6 writes floating-point values.
FLOAT_FORMATS = ["{:.5E}", "{:.6g}", "{:.4f}"]


def headers(*names: str, containers: tuple[str, ...] = ()) -> list[Header[Eq3Data]]:
    """
    Build a header list, with the `_problem_statement_` and `_problem_summary_` headers, for the given section names.

    @param names      The names of the sections, in order
    @param containers The names of the sections that may contain unknown subheaders

    @return The headers
    """
    return [
        Header(pattern="_problem_statement_"),
        *(Header(pattern=name, is_container=name in containers) for name in names),
        Header(pattern="_problem_summary_"),
    ]


def document(*sections: tuple[str | None, list[str]], summary: tuple[str, ...] = (" Normal exit\n",)) -> list[str]:
    """
    Build the lines of an output file from its sections, ending with a separator and a problem summary.

    @param sections The `(header, body)` of each section; the header of the problem statement is `None`
    @param summary  The lines that follow the closing separator

    @return The lines of the file
    """
    lines: list[str] = []
    for header, body in sections:
        if header is not None:
            lines.append(header_text(header))
        lines.extend(body)
    return [*lines, SEPARATOR, *summary]


def section_of(lines: list[str], start: int = 100) -> Section[Eq3Data]:
    """
    Build a section of the given lines.

    @param lines The lines of the section
    @param start The index of the section's first line in the file

    @return The section
    """
    return Section(Header(pattern="A"), start, lines, header_text="A", filename=None)


## A table as EQ3/6 writes it, preceded by its column header, followed by a blank line and a line that is not read
TABLE = [
    "   Name                          a            b\n",
    "\n",
    " H+                        1.00000E-03  2.00000E-03\n",
    " Fe+++                     2.58304E+03  3.90882-146\n",
    " Aqueous H2SO4, 0.1 N      1.00000E+00  2.00000E+00\n",
    "\n",
    " ignored                   1.0  2.0\n",
]


def test_read_table_block() -> None:
    """
    Ensure that `read_table_block` reads named rows of floats, from `start` up to the first blank line.

    It also returns the index one past the last row read.
    """
    stop, table = read_table_block(section_of(TABLE), 2, ["a", "b"])
    assert stop == 5
    assert [name for name, _ in table] == ["H+", "Fe+++", "Aqueous H2SO4, 0.1 N"]
    assert table[0][1] == {"a": pytest.approx(1e-3), "b": pytest.approx(2e-3)}
    assert table[1][1]["b"] == pytest.approx(3.90882e-146, rel=1e-12)
    assert all(type(value) is float for _, row in table for value in row.values())


def test_read_table_block_keeps_repeated_names() -> None:
    """Ensure that `read_table_block` keeps every row, in order, even if names repeat."""
    lines = [*TABLE[:3], " H+                        3.0  4.0\n", "\n"]
    _, table = read_table_block(section_of(lines), 2, ["a", "b"])
    assert table == [
        ("H+", {"a": pytest.approx(1e-3), "b": pytest.approx(2e-3)}),
        ("H+", {"a": pytest.approx(3.0), "b": pytest.approx(4.0)}),
    ]


@pytest.mark.parametrize(
    ("stop", "end", "rows"),
    [
        (3, 3, ["H+"]),
        (5, 5, ["H+", "Fe+++", "Aqueous H2SO4, 0.1 N"]),
        (7, 5, ["H+", "Fe+++", "Aqueous H2SO4, 0.1 N"]),
        (len(TABLE) + 1, 5, ["H+", "Fe+++", "Aqueous H2SO4, 0.1 N"]),
    ],
    ids=["within", "at-block-end", "past-block-end", "past-section-end"],
)
def test_read_table_block_with_stop(stop: int, end: int, rows: list[str]) -> None:
    """
    Ensure that `read_table_block` reads up to, but not including, `stop` or the first blank line, whichever is first.

    @param stop The limit on the index one past the last row to read
    @param end  The expected index one past the last row read
    @param rows The names of the rows expected to be read
    """
    read_end, table = read_table_block(section_of(TABLE), 2, ["a", "b"], stop=stop)
    assert read_end == end
    assert [name for name, _ in table] == rows


@pytest.mark.parametrize(
    ("start", "stop"),
    [(1, None), (len(TABLE), None), (2, 2)],
    ids=["at-blank", "at-end", "stop-at-start"],
)
def test_read_table_block_rejects_no_rows(start: int, stop: int | None) -> None:
    """
    Ensure that `read_table_block` raises a `ParserError`, located at the section's first line, if there are no rows.

    @param start The index at which the table starts
    @param stop  The limit on the index one past the last row to read, or `None`
    """
    with pytest.raises(ParserError, match=re.escape("no table entries found at line 101")):
        _ = read_table_block(section_of(TABLE), start, ["a", "b"], stop=stop)


@pytest.mark.parametrize(
    "line",
    [" None\n", " Species with molalities less than  1.000-100 are not listed.\n"],
    ids=["none", "note"],
)
def test_read_table_block_of_empty_sentinel(line: str) -> None:
    """
    Ensure that `read_table_block` returns an empty table, ending after the sentinel, if the first line is a sentinel.

    @param line The first line of the table
    """
    lines = [*TABLE[:2], line, "\n"]
    sentinels = ("None", "Species with molalities")
    assert read_table_block(section_of(lines), 2, ["a", "b"], empty_sentinels=sentinels) == (3, [])


def test_read_table_block_reads_sentinel_after_first_row() -> None:
    """Ensure that `read_table_block` only checks the first line for a sentinel, so a later one is read as a row."""
    lines = [*TABLE[:3], " None                      1.0  2.0\n", "\n"]
    _, table = read_table_block(section_of(lines), 2, ["a", "b"], empty_sentinels=("None",))
    assert [name for name, _ in table] == ["H+", "None"]


def test_read_table_block_without_sentinels_reads_none_as_row() -> None:
    """Ensure that `read_table_block`, without `empty_sentinels`, reads `None` as a row and rejects it."""
    lines = [*TABLE[:2], " None\n", "\n"]
    with pytest.raises(ParserError, match=re.escape("expected 2 columns, got 0 at line 103")):
        _ = read_table_block(section_of(lines), 2, ["a", "b"])


@pytest.mark.parametrize(
    ("start", "message"),
    [(2, "expected 3 columns, got 2 at line 103"), (6, "expected 3 columns, got 2 at line 107")],
    ids=["short-first-row", "short-later-row"],
)
def test_read_table_block_rejects_short_rows(start: int, message: str) -> None:
    """
    Ensure that `read_table_block` raises a `ParserError`, located at the row, if a row has too few values.

    @param start   The index at which the table starts, in a section that starts at index 100
    @param message The expected error message
    """
    lines = [*TABLE[:6], " short                     1.0  2.0\n"]
    with pytest.raises(ParserError, match=re.escape(message)):
        _ = read_table_block(section_of(lines), start, ["a", "b", "c"])


## Names of rows, which may contain single spaces, e.g. `Aqueous H2SO4, 0.1 N`
ROW_NAMES = st.lists(
    st.text(alphabet=string.ascii_letters + string.digits + "+-(),.", min_size=1, max_size=8),
    min_size=1,
    max_size=3,
).map(" ".join)


@given(
    st.lists(
        st.tuples(
            ROW_NAMES,
            st.lists(st.floats(allow_nan=False, allow_infinity=False, width=32), min_size=3, max_size=3),
        ),
        min_size=1,
        max_size=10,
    ),
    st.sampled_from(FLOAT_FORMATS),
)
def test_read_table_block_round_trips(rows: list[tuple[str, list[float]]], fmt: str) -> None:
    """
    Ensure that `read_table_block` recovers the rows, in order, from which a table was formatted.

    Names may contain spaces and may repeat.

    @param rows The name and values of each row
    @param fmt  The format of the values
    """
    texts = [(name, [fmt.format(v) for v in values]) for name, values in rows]
    lines = [f" {name:<24} {'  '.join(row)}\n" for name, row in texts]
    _, table = read_table_block(section_of([*lines, "\n"]), 0, ["a", "b", "c"])
    assert [name for name, _ in table] == [name for name, _ in rows]
    for (_, values), (_, row) in zip(table, texts, strict=True):
        assert [values[c] for c in "abc"] == pytest.approx([float(t) for t in row], rel=1e-12)


## `TABLE` after a line that is not part of the table, with its column header at index 1
HEADED_TABLE = [" Some text.\n", *TABLE]


def test_read_basic_table() -> None:
    """
    Ensure that `read_basic_table` reads the table after the first line ending in `header_suffix`.

    The blank lines after the column header are skipped, and it returns the index of the first row and the index one
    past the last row with the table.
    """
    start, stop, table = read_basic_table(section_of(HEADED_TABLE), header_suffix="b", columns=["a", "b"])
    assert start == 3
    assert stop == 6
    assert [name for name, _ in table] == ["H+", "Fe+++", "Aqueous H2SO4, 0.1 N"]


def test_read_basic_table_reads_first_table() -> None:
    """Ensure that `read_basic_table` reads only the table after the first matching column header."""
    lines = [*HEADED_TABLE[:6], "\n", HEADED_TABLE[1], "\n", " Na+                       5.0  6.0\n", "\n"]
    _, _, table = read_basic_table(section_of(lines), header_suffix="b", columns=["a", "b"])
    assert [name for name, _ in table] == ["H+", "Fe+++", "Aqueous H2SO4, 0.1 N"]


def test_read_basic_table_of_empty_sentinel() -> None:
    """Ensure that `read_basic_table` passes `empty_sentinels` on, returning an empty table ending past the sentinel."""
    lines = [*HEADED_TABLE[:3], " None\n", "\n"]
    assert read_basic_table(section_of(lines), header_suffix="b", columns=["a", "b"], empty_sentinels=("None",)) == (
        3,
        4,
        [],
    )


@pytest.mark.parametrize(
    "lines",
    [[" Some text.\n"], HEADED_TABLE[:2], [*HEADED_TABLE[:3], "\n"]],
    ids=["no-column-header", "ends-at-column-header", "blank-lines-only"],
)
def test_read_basic_table_rejects_missing_table(lines: list[str]) -> None:
    """
    Ensure that `read_basic_table` raises a `ParserError`, located at the section's first line, without a table.

    @param lines The lines of the section
    """
    with pytest.raises(ParserError, match=re.escape("no table entries found at line 101")):
        _ = read_basic_table(section_of(lines), header_suffix="b", columns=["a", "b"])


## Lines with blank and whitespace-only lines between blocks, for the `block_start` tests
BLOCKS = ["\n", "  \n", " a 1\n", " b 2\n", "\n", " c 3\n"]


@pytest.mark.parametrize(
    ("start", "stop", "begin"),
    [
        (0, None, 2),
        (1, None, 2),
        (2, None, 2),
        (3, None, 3),
        (4, None, 5),
        (6, None, 6),
        (0, 1, 1),
        (0, 2, 2),
        (4, 5, 5),
        (0, 10, 2),
        (3, 1, 3),
    ],
    ids=[
        "from-first-blank",
        "from-whitespace",
        "at-block",
        "inside-block",
        "to-next-block",
        "at-end",
        "stop-in-blanks",
        "stop-at-block",
        "stop-at-next-block",
        "stop-past-end",
        "stop-before-start",
    ],
)
def test_block_start(start: int, stop: int | None, begin: int) -> None:
    """
    Ensure that `block_start` skips blank lines from `start` to the first non-blank line, but no further than `stop`.

    A line of only whitespace is blank, a `stop` past the end is not an error, and a `stop` before `start` gives
    `start`.

    @param start The index at which to start
    @param stop  The limit on the start of the block, or `None`
    @param begin The expected index of the first non-blank line
    """
    assert block_begin(BLOCKS, start, stop=stop) == begin


@given(
    st.lists(st.sampled_from(["\n", "  \n", " row 1.0\n", " a= 1\n"])),
    st.integers(min_value=0, max_value=20),
    st.one_of(st.none(), st.integers(min_value=0, max_value=25)),
)
def test_block_start_stops_at_first_non_blank_line(lines: list[str], start: int, stop: int | None) -> None:
    """
    Ensure that `block_start` returns the first non-blank line at or after `start`, limited to `stop` and the end.

    @param lines The lines
    @param start The index at which to start
    @param stop  The limit on the start of the block, or `None`
    """
    start = min(start, len(lines))
    limit = len(lines) if stop is None else min(stop, len(lines))
    expected = next((i for i in range(start, limit) if lines[i].strip()), max(start, limit))
    assert block_begin(lines, start, stop=stop) == expected


@pytest.mark.parametrize(
    ("lines", "start", "stop"),
    [
        ([" a 1\n", " b 2\n", "\n", " c 3\n"], 0, 2),
        ([" a 1\n", " b 2\n", "\n", " c 3\n"], 1, 2),
        ([" a 1\n", " b 2\n", "\n", " c 3\n"], 2, 2),
        ([" a 1\n", " b 2\n", "\n", " c 3\n"], 3, 4),
        ([" a 1\n", "   \n"], 0, 1),
        ([" a 1\n"], 1, 1),
        ([], 0, 0),
    ],
    ids=["from-first", "from-second", "at-blank", "to-end", "whitespace-line", "at-end", "empty"],
)
def test_block_end(lines: list[str], start: int, stop: int) -> None:
    """
    Ensure that `block_end` finds the end of the run of non-blank lines starting at `start`.

    A line of only whitespace is blank.

    @param lines The lines
    @param start The index at which the block starts
    @param stop  The expected index one past the end of the block
    """
    assert block_end(lines, start) == stop


@pytest.mark.parametrize(
    ("start", "stop", "end"),
    [(0, 0, 0), (0, 1, 1), (0, 2, 2), (0, 3, 3), (0, 10, 3), (2, 1, 2), (3, 3, 3)],
    ids=["at-start", "within", "partway", "at-block-end", "past-end", "before-start", "at-end"],
)
def test_block_end_with_stop(start: int, stop: int, end: int) -> None:
    """
    Ensure that `block_end` finds the end of the block, but no further than `stop`, which may be past the end.

    A `stop` before `start` gives an empty block.

    @param start The index at which the block starts
    @param stop  The limit on the end of the block
    @param end   The expected index one past the end of the block
    """
    assert block_end([" a 1\n", " b 2\n", " c 3\n"], start, stop=stop) == end


@given(st.lists(st.sampled_from(["\n", "  \n", " row 1.0\n", " a= 1\n"])), st.integers(min_value=0, max_value=20))
def test_block_end_stops_at_first_blank_line(lines: list[str], start: int) -> None:
    """
    Ensure that `block_end` returns the index of the first blank line at or after `start`, or the end of the lines.

    @param lines The lines
    @param start The index at which the block starts
    """
    start = min(start, len(lines))
    expected = next((i for i in range(start, len(lines)) if not lines[i].strip()), len(lines))
    assert block_end(lines, start) == expected


@given(
    st.lists(st.sampled_from(["\n", "  \n", " row 1.0\n", " a= 1\n"])),
    st.integers(min_value=0, max_value=20),
    st.integers(min_value=0, max_value=25),
)
def test_block_end_never_passes_stop(lines: list[str], start: int, stop: int) -> None:
    """
    Ensure that `block_end` with `stop` is the end of the block without it, limited to `stop` but not before `start`.

    @param lines The lines
    @param start The index at which the block starts
    @param stop  The limit on the end of the block
    """
    start = min(start, len(lines))
    assert block_end(lines, start, stop=stop) == max(start, min(block_end(lines, start), stop))


@pytest.mark.parametrize(
    ("lines", "start", "stop"),
    [
        ([" a= 1\n", "\n", " b= 2 bars\n", " text\n", " c= 3\n"], 0, 3),
        ([" a= 1\n", "\n", " b= 2 bars\n", " text\n", " c= 3\n"], 1, 3),
        ([" a= 1\n", "\n", " b= 2 bars\n", " text\n", " c= 3\n"], 3, 3),
        ([" a= 1\n", "\n", " b= 2 bars\n", " text\n", " c= 3\n"], 4, 5),
        ([" a= 1\n", "   \n", "\n"], 0, 3),
        ([" a= 1\n"], 1, 1),
        ([], 0, 0),
    ],
    ids=["from-first", "from-blank", "at-text", "to-end", "trailing-blanks", "at-end", "empty"],
)
def test_property_block_end(lines: list[str], start: int, stop: int) -> None:
    """
    Ensure that `property_block_end` finds the end of the run of blank and `=` lines starting at `start`.

    @param lines The lines
    @param start The index at which the block starts
    @param stop  The expected index one past the end of the block
    """
    assert property_block_end(lines, start) == stop


@pytest.mark.parametrize(
    ("start", "stop", "end"),
    [(0, 0, 0), (0, 1, 1), (0, 2, 2), (0, 3, 3), (0, 10, 3), (2, 1, 2)],
    ids=["at-start", "within", "partway", "at-block-end", "past-end", "before-start"],
)
def test_property_block_end_with_stop(start: int, stop: int, end: int) -> None:
    """
    Ensure that `property_block_end` finds the end of the block, but no further than `stop`, which may be past the end.

    @param start The index at which the block starts
    @param stop  The limit on the end of the block
    @param end   The expected index one past the end of the block
    """
    lines = [" a= 1\n", "\n", " b= 2 bars\n", " text\n", " c= 3\n"]
    assert property_block_end(lines, start, stop=stop) == end


@pytest.mark.parametrize(
    ("lines", "separator", "stop"),
    [
        ([" a: 1\n", "\n", " b: 2 bars\n", " c= 3\n"], ":", 3),
        ([" a= 1\n", " b: 2\n"], ":", 0),
        (["     Input        7.0000\n", "\n", "     Adj         -0.9214\n", "text\n"], " ", 3),
    ],
    ids=["colon", "colon-not-equals", "space"],
)
def test_property_block_end_with_separator(lines: list[str], separator: str, stop: int) -> None:
    """
    Ensure that `property_block_end` finds the end of the run of blank lines and lines with `separator`.

    @param lines     The lines
    @param separator The separator of a property's name and value
    @param stop      The expected index one past the end of the block
    """
    assert property_block_end(lines, 0, separator=separator) == stop


## Kinds of line, for `test_property_block_end_stops_at_first_other_line`.
LINE_KINDS = {"property": " Activity of water= 0.98698\n", "blank": "\n", "other": " The above data have meaning.\n"}


@given(st.lists(st.sampled_from(list(LINE_KINDS))), st.integers(min_value=0, max_value=20))
def test_property_block_end_stops_at_first_other_line(kinds: list[str], start: int) -> None:
    """
    Ensure that `property_block_end` returns the first line at or after `start` that is neither blank nor has `=`.

    @param kinds The kind of each line
    @param start The index at which the block starts
    """
    start = min(start, len(kinds))
    expected = next((i for i in range(start, len(kinds)) if kinds[i] == "other"), len(kinds))
    assert property_block_end([LINE_KINDS[kind] for kind in kinds], start) == expected


@given(
    st.lists(st.sampled_from(list(LINE_KINDS))),
    st.integers(min_value=0, max_value=20),
    st.integers(min_value=0, max_value=25),
)
def test_property_block_end_never_passes_stop(kinds: list[str], start: int, stop: int) -> None:
    """
    Ensure that `property_block_end` with `stop` is the end without it, limited to `stop` but not before `start`.

    @param kinds The kind of each line
    @param start The index at which the block starts
    @param stop  The limit on the end of the block
    """
    lines = [LINE_KINDS[kind] for kind in kinds]
    start = min(start, len(lines))
    assert property_block_end(lines, start, stop=stop) == max(start, min(property_block_end(lines, start), stop))


## The conditions as `echox` writes them for `jpres3 = 2`, with a preceding line and a trailing table.
CONDITIONS = [
    " calculated using the B-dot equation.\n",
    " Temperature=  25.50 C\n",
    "\n",
    " jpres3=    2 (Pressure option switch)\n",
    "\n",
    "   Pressure=   500.00     bars (specified value)\n",
    "   Data file reference curve pressure=   1.0132     bars\n",
    "   Pressure difference=   498.99     bars\n",
    "\n",
    " Species       Molality\n",
    " Pressure=   1.0 bars\n",
]

PRESSURES = [
    Property("pressure", "Pressure", ["bar", "bars"]),
    Property("pressure_difference", "Pressure difference", ["bar", "bars"]),
    Property("temperature", "Temperature", ["c"]),
    Property("reference_curve_pressure", "Data file reference curve pressure", ["bar", "bars"]),
]


def test_read_properties_block() -> None:
    """
    Ensure that `read_properties_block` reads properties by name, in any order, up to the end of the block.

    It also returns the index one past the end of the block.
    """
    stop, output = read_properties_block(section_of(CONDITIONS), 1, PRESSURES)
    assert stop == 9
    assert output == {
        "temperature": pytest.approx(25.5),
        "pressure": pytest.approx(500.0),
        "reference_curve_pressure": pytest.approx(1.0132),
        "pressure_difference": pytest.approx(498.99),
    }
    assert all(type(value) is float for value in output.values())


def test_read_properties_block_omits_absent_properties() -> None:
    """Ensure that `read_properties_block` leaves out requested properties that are not in the block."""
    props = [*PRESSURES, Property("density", "Solution density", ["g/ml"])]
    _, output = read_properties_block(section_of(CONDITIONS), 1, props)
    assert "density" not in output
    assert "pressure" in output


def test_read_properties_block_ignores_lines_after_block() -> None:
    """Ensure that `read_properties_block` does not read a property that follows the end of the block."""
    stop, output = read_properties_block(section_of(CONDITIONS[:5] + CONDITIONS[9:]), 1, PRESSURES)
    assert stop == 5
    assert output == {"temperature": pytest.approx(25.5)}


## The keys of all of `PRESSURES`
ALL_PRESSURES = {"temperature", "pressure", "reference_curve_pressure", "pressure_difference"}


@pytest.mark.parametrize(
    ("stop", "end", "expected"),
    [
        (1, 1, set()),
        (5, 5, {"temperature"}),
        (7, 7, {"temperature", "pressure", "reference_curve_pressure"}),
        (9, 9, ALL_PRESSURES),
        (11, 9, ALL_PRESSURES),
        (len(CONDITIONS) + 1, 9, ALL_PRESSURES),
    ],
    ids=["at-start", "before-pressure", "partway", "at-block-end", "past-block-end", "past-section-end"],
)
def test_read_properties_block_with_stop(stop: int, end: int, expected: set[str]) -> None:
    """
    Ensure that `read_properties_block` reads up to, but not including, `stop` or the end of the block.

    A `stop` past the end of the block is clamped to it, so the stray `Pressure=` after the table is not read, and a
    `stop` past the end of the section is not an error. It returns the index one past the last line read.

    @param stop     The limit on the index one past the last line to read
    @param end      The expected index one past the last line read
    @param expected The keys expected to be read
    """
    read_stop, output = read_properties_block(section_of(CONDITIONS), 1, PRESSURES, stop=stop)
    assert read_stop == end
    assert set(output) == expected


def test_read_properties_block_with_separator() -> None:
    """
    Ensure that `read_properties_block` splits each line at `separator`, ending the block at a line without it.

    The block ends at the first line that is neither blank nor has `separator`, so the `=` line ends it.
    """
    lines = [" Temperature: 25.50 C\n", "\n", " Pressure: 500.00 bars\n", " Pressure difference= 498.99 bars\n"]
    lines.append(" Data file reference curve pressure: 1.0132 bars\n")
    stop, output = read_properties_block(section_of(lines), 0, PRESSURES, separator=":")
    assert stop == 3
    assert output == {"temperature": pytest.approx(25.5), "pressure": pytest.approx(500.0)}


def test_read_properties_block_with_space_separator() -> None:
    """Ensure that `read_properties_block` reads names and values separated by spaces, as in a table of rows."""
    lines = ["     Input        7.0000\n", "     Final        6.0786\n", "     Adj         -0.9214\n", "\n"]
    props = [Property("input", "Input"), Property("final", "Final"), Property("adjustment", "Adj")]
    assert read_properties_block(section_of(lines), 0, props, separator=" ") == (
        4,
        {"input": pytest.approx(7.0), "final": pytest.approx(6.0786), "adjustment": pytest.approx(-0.9214)},
    )


@pytest.mark.parametrize(
    ("line", "prop", "value"),
    [
        (" Temperature=  25.50 C\n", Property("t", "Temperature", ["c"]), 25.5),
        (
            "   Pressure=   1.0132     bars (data file reference curve value)\n",
            Property("p", "Pressure", ["bars"]),
            1.0132,
        ),
        ("         Abar = 0.5\n", Property("abar", "Abar"), 0.5),
        ("   Log oxygen fugacity= -36.584\n", Property("f", "Log oxygen fugacity"), -36.584),
        ("   Oxygen fugacity= 2.60827E-37 bars\n", Property("f", "Oxygen fugacity"), 2.60827e-37),
        ("   Oxygen fugacity= 2.60827-137 bars\n", Property("f", "Oxygen fugacity", ["bars"]), 2.60827e-137),
        ("   Solution density= 1.04760 g/mL\n", Property("d", "Solution density", ["g/ml"]), 1.0476),
    ],
    ids=["unit", "trailing-text", "space-before-equals", "no-unit", "unit-unchecked", "fortran-exponent", "mixed-case"],
)
def test_read_properties_block_reads_line(line: str, prop: Property, value: float) -> None:
    """
    Ensure that `read_properties_block` reads a property's value, matching its unit case-insensitively.

    @param line  The line of the property
    @param prop  The property
    @param value The expected value
    """
    _, output = read_properties_block(section_of([line]), 0, [prop])
    assert output == {prop.key: pytest.approx(value, rel=1e-12)}


def test_read_properties_block_distinguishes_units() -> None:
    """Ensure that `read_properties_block` tells apart properties with the same name by their units."""
    lines = ["                                TDS=  1000.0 mg/L\n", "                                TDS=  1.0 g/L\n"]
    props = [Property("tds_g", "TDS", ["g/l"]), Property("tds_mg", "TDS", ["mg/l"])]
    _, output = read_properties_block(section_of(lines), 0, props)
    assert output == {"tds_mg": pytest.approx(1000.0), "tds_g": pytest.approx(1.0)}


@pytest.mark.parametrize(
    ("lines", "props", "message"),
    [
        (
            [" Temperature=  25.50 K\n"],
            [Property("t", "Temperature", ["c"])],
            "expected Temperature in ['c'] at line 101",
        ),
        (
            [" Temperature=  25.50\n"],
            [Property("t", "Temperature", ["c"])],
            "expected Temperature in ['c'] at line 101",
        ),
        (
            ["\n", " TDS=  1.0 kg/L\n"],
            [Property("a", "TDS", ["mg/l", "g/l"]), Property("b", "TDS", ["g/l", "kg/m3"])],
            "expected TDS in ['mg/l', 'g/l', 'kg/m3'] at line 102",
        ),
        (
            [" Temperature=  25.50 C\n", "\n", " Temperature=  30.00 C\n"],
            [Property("t", "Temperature", ["c"])],
            "duplicate Temperature entry at line 103",
        ),
    ],
    ids=["wrong-unit", "missing-unit", "units-of-all-properties", "duplicate"],
)
def test_read_properties_block_rejects_lines(lines: list[str], props: list[Property], message: str) -> None:
    """
    Ensure that `read_properties_block` raises a `ParserError`, located by file line, for a wrong unit or a repeat.

    A wrong unit is reported with the accepted units of every property of that name, in order and without repeats.

    @param lines   The lines of the section, which starts at index 100
    @param props   The properties to read
    @param message The expected error message
    """
    with pytest.raises(ParserError, match=re.escape(message)):
        _ = read_properties_block(section_of(lines), 0, props)


## Properties for `test_read_properties_block_round_trips`.
ROUND_TRIP_PROPERTIES = [
    Property("t", "Temperature", ["c"]),
    Property("p", "Pressure", ["bars"]),
    Property("a", "Activity of water"),
    Property("i", "Ionic strength (I)", ["molal"]),
    Property("x", "Log activity coefficient of water"),
]


@given(
    st.permutations(ROUND_TRIP_PROPERTIES).flatmap(
        lambda props: st.tuples(
            st.just(props[: len(props) // 2 + 1]),
            st.lists(st.floats(allow_nan=False, allow_infinity=False, width=32), min_size=5, max_size=5),
            st.lists(st.integers(min_value=0, max_value=2), min_size=5, max_size=5),
        )
    ),
    st.sampled_from(FLOAT_FORMATS),
)
def test_read_properties_block_round_trips(
    case: tuple[list[Property], list[float], list[int]],
    fmt: str,
) -> None:
    """
    Ensure that `read_properties_block` recovers the values of properties written in any order, with blank lines.

    @param case The properties written, their values, and the number of blank lines after each
    @param fmt  The format of the values
    """
    props, values, blanks = case
    lines: list[str] = []
    expected: dict[str, float] = {}
    for prop, value, blank in zip(props, values, blanks, strict=False):
        text = fmt.format(value)
        unit = f" {prop.units[0]}" if prop.units else ""
        lines.extend([f"{' ' * 10}{prop.name}= {text}{unit}\n", *["\n"] * blank])
        expected[prop.key] = float(text)
    stop, output = read_properties_block(section_of(lines), 0, ROUND_TRIP_PROPERTIES)
    assert stop == len(lines)
    assert output == {key: pytest.approx(value, rel=1e-12) for key, value in expected.items()}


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


## A list of values, preceded by a line that is not read, followed by a blank line and a line that is not read
VALUES = [
    " Alkalinity\n",
    "                 2.00357E-13 eq/kg.H2O\n",
    "                  112.13     mg/kg.sol CaCO3\n",
    "                 3.90882-146 mg/kg.sol HCO3-\n",
    "\n",
    "                 1.0 eq/L\n",
]

## The values in `VALUES`
VALUE_ROWS = [
    Value("a", "eq/kg.H2O"),
    Value("b", "mg/kg.sol CaCO3"),
    Value("c", "mg/kg.sol HCO3-"),
]


def test_read_value_list() -> None:
    """
    Ensure that `read_value_list` reads one value per line, in order, from `start` up to the first blank line.

    It also returns the index one past the last value read.
    """
    stop, output = read_value_list(section_of(VALUES), 1, VALUE_ROWS)
    assert stop == 4
    assert output == {"a": pytest.approx(2.00357e-13), "b": pytest.approx(112.13), "c": pytest.approx(3.90882e-146)}
    assert all(type(value) is float for value in output.values())


def test_read_value_list_without_unit() -> None:
    """Ensure that `read_value_list` does not check the unit of a value whose unit is `None`."""
    _, output = read_value_list(section_of(VALUES), 1, [Value("a", None), Value("b", None), Value("c", None)])
    assert list(output) == ["a", "b", "c"]


@pytest.mark.parametrize(
    ("stop", "end"),
    [(3, 3), (4, 4), (6, 4), (len(VALUES) + 1, 4)],
    ids=["within", "at-block-end", "past-block-end", "past-section-end"],
)
def test_read_value_list_with_stop(stop: int, end: int) -> None:
    """
    Ensure that `read_value_list` reads up to, but not including, `stop` or the first blank line, whichever is first.

    @param stop The limit on the index one past the last value to read
    @param end  The expected index one past the last value read
    """
    read_end, output = read_value_list(section_of(VALUES), 1, VALUE_ROWS[: end - 1], stop=stop)
    assert read_end == end
    assert list(output) == [row.key for row in VALUE_ROWS[: end - 1]]


@pytest.mark.parametrize(
    ("start", "rows", "message"),
    [
        (1, VALUE_ROWS[:2], "expected 2 rows, got 3 at line 102"),
        (1, [*VALUE_ROWS, Value("d", "eq/L")], "expected 4 rows, got 3 at line 102"),
        (4, VALUE_ROWS[:1], "expected 1 rows, got 0 at line 105"),
        (1, [VALUE_ROWS[0], Value("b", "mg/L CaCO3"), VALUE_ROWS[2]], "got 'mg/kg.sol CaCO3' at line 103"),
        (5, [Value("d", "eq/l")], "expected value with units 'eq/l'; got 'eq/L' at line 106"),
    ],
    ids=["too-many-lines", "too-few-lines", "no-lines", "wrong-unit", "unit-case"],
)
def test_read_value_list_rejects_lines(start: int, rows: list[Value], message: str) -> None:
    """
    Ensure that `read_value_list` raises a `ParserError` for a miscounted list or a value in the wrong unit.

    A miscounted list is located at its first line, and a wrong unit at its line, numbering file lines from 1. Units
    are matched exactly.

    @param start   The index at which the list starts, in a section that starts at index 100
    @param rows    The values to read
    @param message The expected error message
    """
    with pytest.raises(ParserError, match=re.escape(message)):
        _ = read_value_list(section_of(VALUES), start, rows)


@pytest.mark.parametrize(
    ("pattern", "text", "matches"),
    [
        ("Fugacities", "Fugacities", True),
        ("Fugacities", "Fugacities of gases", False),
        ("Mean Ionic Properties", "Stoichiometric Mean Ionic Properties", False),
        (
            ["The pH on various pH scales", "The pH, Eh, pe-, and Ah on various pH scales"],
            "The pH on various pH scales",
            True,
        ),
        (["The pH on various pH scales", "The pH, Eh, pe-, and Ah on various pH scales"], "The pH", False),
        (re.compile(r"Electrical Balancing on (\S+)"), "Electrical Balancing on SO4--", True),
        (re.compile(r"Electrical Balancing on (\S+)"), "Electrical Balance Totals", False),
        (re.compile(r"(Major )?Species by Contribution"), "Major Species by Contribution", True),
        (re.compile(r"(Major )?Species by Contribution"), "Species by Contribution", True),
        ([re.compile("A+"), re.compile("B+")], "BB", True),
    ],
)
def test_header_match(
    pattern: str | re.Pattern[str] | list[str] | list[re.Pattern[str]],
    text: str,
    matches: bool,
) -> None:
    """
    Ensure that `Header.match` matches strings exactly, and regular expressions from the start of the text.

    @param pattern The pattern of the header
    @param text    The text of a header in the file
    @param matches Whether the header is expected to match
    """
    assert Header(pattern=pattern).match(text) is matches


@pytest.mark.parametrize(
    ("pattern", "key"),
    [
        ("Fugacities", "Fugacities"),
        (
            ["The pH, Eh, pe-, and Ah on various pH scales", "The pH on various pH scales"],
            "The pH, Eh, pe-, and Ah on various pH scales",
        ),
        (re.compile(r"Electrical Balancing on (\S+)"), r"Electrical Balancing on (\S+)"),
    ],
)
def test_header_key(pattern: str | re.Pattern[str] | list[str], key: str) -> None:
    """
    Ensure that `Header.key` is the header's first pattern, or the source of a regular expression.

    @param pattern The pattern of the header
    @param key     The expected key
    """
    assert Header(pattern=pattern).key == key


def test_section_parse_without_handler() -> None:
    """Ensure that `Section.parse` returns `None` if the header has no handler."""
    assert Section(Header(pattern="A"), 0, ["--- A ---\n"], header_text="A", filename=None).parse() is None


def test_section_parse_calls_handler() -> None:
    """Ensure that `Section.parse` returns the result of calling the header's handler on the section."""
    seen: list[Section[Eq3Data]] = []

    def handler(section: Section[Eq3Data]) -> Eq3Data:
        seen.append(section)
        return {"pch": 25.0}

    section = Section(Header(pattern="A", handler=handler), 3, ["--- A ---\n"], header_text="A", filename=None)
    assert section.parse() == {"pch": 25.0}
    assert seen == [section]


def section_summary(sections: list[Section[Eq3Data]]) -> list[tuple[str, int, int]]:
    """
    Summarize sections by their key, start and number of lines.

    @param sections The sections

    @return The `(key, start, length)` of each section
    """
    return [(s.header.key, s.start, len(s.lines)) for s in sections]


def test_split_sections() -> None:
    """Ensure that `split_sections` splits a file at known headers and its closing separator."""
    lines = document(
        (None, ["title\n", "\n"]),
        ("A", ["a\n"]),
        ("B", ["b\n", "b\n"]),
        summary=("\n", " Normal exit\n"),
    )
    sections = split(lines, headers("A", "B"))
    assert section_summary(sections) == [
        ("_problem_statement_", 0, 2),
        ("A", 2, 2),
        ("B", 4, 3),
        ("_problem_summary_", 7, 3),
    ]
    assert sections[-1].lines[0] == SEPARATOR
    assert [line for s in sections for line in s.lines] == lines


def test_split_sections_skips_absent_headers() -> None:
    """Ensure that `split_sections` allows known headers to be absent."""
    lines = document((None, []), ("A", []), ("C", []))
    assert [s.header.key for s in split(lines, headers("A", "B", "C"))] == [
        "_problem_statement_",
        "A",
        "C",
        "_problem_summary_",
    ]


def test_split_sections_matches_headers_without_spaces() -> None:
    """Ensure that `split_sections` recognizes headers without spaces inside the dashes."""
    lines = ["--- A---\n", "a\n", SEPARATOR, " Normal exit\n"]
    assert [s.header.key for s in split(lines, headers("A"))] == [
        "_problem_statement_",
        "A",
        "_problem_summary_",
    ]


def test_split_sections_absorbs_subheaders_of_containers() -> None:
    """Ensure that `split_sections` keeps unknown headers inside a container section."""
    lines = document((None, []), ("A", ["a\n"]), ("biotite-ss", ["x\n"]), ("garnet-ss", ["y\n"]), ("B", []))
    sections = split(lines, headers("A", "B", containers=("A",)))
    assert section_summary(sections)[:3] == [("_problem_statement_", 0, 0), ("A", 0, 6), ("B", 6, 1)]


def test_split_sections_splits_problem_summary_at_last_separator() -> None:
    """Ensure that `split_sections` starts the problem summary at the last separator in the final section."""
    lines = document((None, []), ("A", ["a\n", SEPARATOR, "subtotal\n"]))
    sections = split(lines, headers("A"))
    assert section_summary(sections) == [("_problem_statement_", 0, 0), ("A", 0, 4), ("_problem_summary_", 4, 2)]


def test_split_sections_records_header_text() -> None:
    """
    Ensure that `split_sections` records the text of each section's header, stripped of its dashes and spaces.

    The text is the whole header, not a group captured by its pattern. The problem statement and summary, which have no
    header line, take their pattern as their text, and a container keeps its own text after absorbing subheaders.
    """
    lines = document(
        (None, ["title\n"]),
        ("A", ["a\n"]),
        ("biotite-ss", ["x\n"]),
        ("Balancing on Na+", ["b\n"]),
    )
    lines.insert(4, "--- C---\n")
    header_list = [
        Header(pattern="_problem_statement_"),
        Header(pattern="A", is_container=True),
        Header(pattern="C"),
        Header(pattern=re.compile(r"Balancing on (.*)")),
        Header(pattern="_problem_summary_"),
    ]
    sections = split(lines, header_list)
    assert [(s.header.key, s.header_text) for s in sections] == [
        ("_problem_statement_", "_problem_statement_"),
        ("A", "A"),
        ("C", "C"),
        ("Balancing on (.*)", "Balancing on Na+"),
        ("_problem_summary_", "_problem_summary_"),
    ]


@pytest.mark.parametrize(
    ("lines", "message"),
    [
        (document((None, []), ("X", [])), "unexpected header 'X' at line 1"),
        (document((None, []), ("A", []), ("X", [])), "unexpected header 'X' at line 2"),
        (document((None, []), ("B", []), ("A", [])), "unexpected header 'A' at line 2"),
        (document((None, []), ("A", []), ("A", [])), "unexpected header 'A' at line 2"),
    ],
    ids=["unknown-in-problem-statement", "unknown-in-section", "out-of-order", "repeated"],
)
def test_split_sections_rejects_unexpected_headers(lines: list[str], message: str) -> None:
    """
    Ensure that `split_sections` raises a `ParserError` for unknown, out-of-order or repeated headers.

    @param lines   The lines of the file
    @param message The expected error message
    """
    with pytest.raises(ParserError, match=re.escape(message)):
        _ = split_sections(lines, headers("A", "B"))


@pytest.mark.parametrize(
    ("lines", "message"),
    [
        ([], 'the final section must be a "_problem_summary_", found "_problem_statement_"'),
        ([header_text("A"), "a\n", " Normal exit\n"], 'the final section must be a "_problem_summary_", found "A"'),
    ],
    ids=["empty", "no-separator"],
)
def test_split_sections_requires_problem_summary(lines: list[str], message: str) -> None:
    """
    Ensure that `split_sections` raises a `ParserError` if the file has no closing separator.

    @param lines   The lines of the file
    @param message The expected error message
    """
    with pytest.raises(ParserError, match=re.escape(message)):
        _ = split_sections(lines, headers("A"))


@pytest.mark.parametrize("filename", [None, "given.3o", Path("given.3o")], ids=["none", "str", "path"])
def test_split_sections_records_filename(filename: str | Path | None) -> None:
    """
    Ensure that `split_sections` records the file name, as given, on every section.

    @param filename The file name passed to `split_sections`
    """
    lines = document((None, ["title\n"]), ("A", ["a\n"]), summary=(" Normal exit\n",))
    sections = split(lines, headers("A"), filename=filename)
    assert [section.filename for section in sections] == [filename] * len(sections)


@pytest.mark.parametrize(
    ("lines", "header_list"),
    [
        (document((None, []), ("X", [])), headers("A")),
        ([], headers("A")),
        ([], headers("A")[1:]),
    ],
    ids=["unexpected-header", "no-problem-summary", "no-problem-statement-header"],
)
def test_split_sections_locates_errors_in_file(lines: list[str], header_list: list[Header[Eq3Data]]) -> None:
    """
    Ensure that the `ParserError`s raised by `split_sections` carry the file name.

    @param lines       The lines of the file
    @param header_list The headers
    """
    with pytest.raises(ParserError) as info:
        _ = split_sections(lines, header_list, filename="given.3o")
    assert info.value.filename == "given.3o"


@pytest.mark.parametrize(
    ("header_list", "message"),
    [
        ([], "headers must have _problem_statement_ and _problem_summary_ headers"),
        (headers("A")[1:], 'the first header of the headers list must be a "_problem_statement_"'),
        (headers("A")[:-1], 'the last header of the headers list must be a "_problem_summary_"'),
    ],
    ids=["empty", "no-problem-statement", "no-problem-summary"],
)
def test_split_sections_requires_problem_statement_and_problem_summary_headers(
    header_list: list[Header[Eq3Data]], message: str
) -> None:
    """
    Ensure that `split_sections` raises a `ParserError` unless the headers run from statement to summary.

    @param header_list The headers
    @param message     The expected error message
    """
    with pytest.raises(ParserError, match=re.escape(message)):
        _ = split_sections(document((None, [])), header_list)


NAMES = ["A", "B", "C", "D", "E"]


@st.composite
def documents(draw: st.DrawFn) -> tuple[list[str], list[str], list[int]]:
    """
    Generate an output file from a random subset of the sections `NAMES`, with containers holding subheaders.

    `B` and `D` are containers.

    @param draw The Hypothesis draw function

    @return The lines of the file, the names of its sections, and the line at which each section starts
    """
    names = [name for name in NAMES if draw(st.booleans())]
    lines = draw(st.lists(FILLER, max_size=5))
    starts = [0]
    for name in names:
        starts.append(len(lines))
        lines.append(header_text(name))
        lines.extend(draw(st.lists(FILLER, max_size=5)))
        if name in {"B", "D"}:
            for subheader in draw(st.lists(st.sampled_from(["biotite-ss", "Exchanger 1", "Site A"]), max_size=3)):
                lines.append(header_text(subheader))
                lines.extend(draw(st.lists(FILLER, max_size=3)))
    starts.append(len(lines))
    lines.append(SEPARATOR)
    lines.extend(draw(st.lists(FILLER, max_size=5)))
    return lines, ["_problem_statement_", *names, "_problem_summary_"], starts


@given(documents())
def test_split_sections_partitions_file(case: tuple[list[str], list[str], list[int]]) -> None:
    """
    Ensure that `split_sections` partitions a file into consecutive sections, one per header in the file.

    @param case The lines of the file, the names of its sections, and the line at which each section starts
    """
    lines, names, starts = case
    sections = split(lines, headers(*NAMES, containers=("B", "D")))
    assert [s.header.key for s in sections] == names
    assert [s.start for s in sections] == starts
    assert [line for s in sections for line in s.lines] == lines
    for section in sections[1:-1]:
        assert section.lines[0] == header_text(section.header.key)


def handler_returning(output: Eq3Data) -> Callable[[Section[Eq3Data]], Eq3Data]:
    """
    Build a handler that returns a fixed output.

    @param output The output

    @return The handler
    """
    return lambda _: output


def handler_raising(error: Exception) -> Callable[[Section[Eq3Data]], Eq3Data]:
    """
    Build a handler that raises an error.

    @param error The error to raise

    @return The handler
    """

    def handler(_: Section[Eq3Data]) -> Eq3Data:
        raise error

    return handler


def parse_headers(a: Callable[[Section[Eq3Data]], Eq3Data] | None = None) -> list[Header[Eq3Data]]:
    """
    Build headers for the file `LINES`, with handlers for the problem statement and `B`, and optionally for `A`.

    @param a The handler for section `A`

    @return The headers
    """
    return [
        Header(pattern="_problem_statement_", handler=handler_returning({"pch": 25.0})),
        Header(pattern="A", handler=a),
        Header(pattern="B", handler=handler_returning({"phcl": 1.0})),
        Header(pattern="C", handler=handler_returning({})),
        Header(pattern="_problem_summary_"),
    ]


LINES = document((None, ["title\n"]), ("A", ["a\n"]), ("B", ["b\n"]), ("C", ["c\n"]))


class StepOutput(msgspec.Struct, frozen=True, kw_only=True, tag=True):
    """The output of a step of the files in these tests, built from the outputs of the handlers of `parse_headers`."""

    ## The pcH
    pch: float | None = None
    ## The pHCl
    phcl: float | None = None


def single_step(*steps: StepOutput | ReportedError) -> Output[StepOutput]:
    """
    Build the output of a file whose problems each have a single step.

    @param steps The step of each problem, in order

    @return The output
    """
    return Output(problems=[Problem(steps=[step]) for step in steps])


SourceKind = Literal["lines", "stream", "str", "path"]


def source(kind: SourceKind, path: Path) -> str | Path | io.TextIOBase | list[str]:
    """
    Write `LINES` to a file and build a source of them that `parse` accepts.

    @param kind The kind of source
    @param path The path to which to write the file

    @return The source
    """
    _ = path.write_text("".join(LINES))
    if kind == "lines":
        return LINES
    if kind == "stream":
        return io.StringIO("".join(LINES))
    return str(path) if kind == "str" else path


@pytest.mark.parametrize("kind", ["lines", "stream", "str", "path"])
def test_parse_merges_handler_outputs(tmp_path: Path, kind: SourceKind) -> None:
    """
    Ensure that `parse` reads a file from any source and merges the outputs of the sections' handlers.

    A file without a `Reading problem` line is read as a single problem.

    @param tmp_path The pytest temporary directory
    @param kind     The kind of source
    """
    output = parse(source(kind, tmp_path / "problem.3o"), parse_headers(), StepOutput)
    assert output == single_step(StepOutput(pch=25.0, phcl=1.0))


@pytest.mark.parametrize("filename", [None, "given.3o"], ids=["no-filename", "explicit-filename"])
def test_parse_rejects_missing_file(tmp_path: Path, filename: str | None) -> None:
    """
    Ensure that `parse` raises a `ParserError`, caused by a `FileNotFoundError`, if the file does not exist.

    The error reports the path of the file that could not be opened, even if a file name is given.

    @param tmp_path The pytest temporary directory
    @param filename The file name passed to `parse`
    """
    path = tmp_path / "missing.3o"
    with pytest.raises(ParserError, match="failed to open") as info:
        _ = parse(path, parse_headers(), StepOutput, filename=filename)
    assert isinstance(info.value.__cause__, FileNotFoundError)
    assert info.value.filename == str(path)


@pytest.mark.parametrize(
    "error", [IndexError("list index out of range"), ValueError("bad value")], ids=["index", "value"]
)
@pytest.mark.parametrize(
    ("kind", "filename", "expected"),
    [
        ("lines", None, None),
        ("lines", "given.3o", "given.3o"),
        ("lines", Path("given.3o"), "given.3o"),
        ("path", None, "PATH"),
        ("str", "given.3o", "given.3o"),
    ],
    ids=["no-filename", "str-filename", "path-filename", "from-path", "explicit-over-path"],
)
def test_parse_locates_handler_errors(
    tmp_path: Path,
    error: Exception,
    kind: SourceKind,
    filename: str | Path | None,
    expected: str | None,
) -> None:
    """
    Ensure that `parse` wraps an `IndexError` or `ValueError` from a handler in a `ParserError` with its location.

    The location is the line of the section's header, numbered from 1, and the file name, which defaults to the path of
    the file.

    @param tmp_path The pytest temporary directory
    @param error    The error raised by the handler
    @param kind     The kind of source
    @param filename The file name passed to `parse`
    @param expected The expected file name of the error, with `"PATH"` standing for the path of the file
    """
    path = tmp_path / "problem.3o"
    with pytest.raises(ParserError, match=re.escape("failed to parse problem 1, step 1, section 'A'")) as info:
        _ = parse(source(kind, path), parse_headers(a=handler_raising(error)), StepOutput, filename=filename)
    assert info.value.linenum == LINES.index(header_text("A")) + 1
    assert info.value.filename == (str(path) if expected == "PATH" else expected)
    assert info.value.__cause__ is error


def test_parse_step_locates_handler_errors_without_problem_or_step() -> None:
    """
    Ensure that `parse_step` wraps an error from a handler in a `ParserError` naming only the section.

    Without a problem or step number, the message names neither, but the error still carries the file and line number.
    """
    error = ValueError("bad value")
    step = FileChunk(0, LINES, "given.3o")
    with pytest.raises(ParserError, match=re.escape("failed to parse section 'A' at given.3o:")) as info:
        _ = parse_step(step, parse_headers(a=handler_raising(error)), StepOutput)
    assert info.value.linenum == LINES.index(header_text("A")) + 1
    assert info.value.__cause__ is error


@pytest.mark.parametrize(
    ("kind", "filename", "expected"),
    [
        ("lines", None, None),
        ("lines", "given.3o", "given.3o"),
        ("lines", Path("given.3o"), Path("given.3o")),
        ("path", None, "PATH"),
        ("str", "given.3o", "given.3o"),
    ],
    ids=["no-filename", "str-filename", "path-filename", "from-path", "explicit-over-path"],
)
def test_parse_passes_filename_to_sections(
    tmp_path: Path, kind: SourceKind, filename: str | Path | None, expected: str | Path | None
) -> None:
    """
    Ensure that `parse` gives each section the file name as given, defaulting to the path of the file.

    @param tmp_path The pytest temporary directory
    @param kind     The kind of source
    @param filename The file name passed to `parse`
    @param expected The expected file name of the sections, with `"PATH"` standing for the path of the file
    """
    path = tmp_path / "problem.3o"
    seen: list[str | Path | None] = []

    def handler(section: Section[Eq3Data]) -> Eq3Data:
        seen.append(section.filename)
        return {}

    _ = parse(source(kind, path), parse_headers(a=handler), StepOutput, filename=filename)
    assert seen == [path if expected == "PATH" else expected]


def test_parse_propagates_parser_errors() -> None:
    """Ensure that `parse` lets a `ParserError` from a handler propagate unchanged."""
    error = ParserError("expected Temperature entry")
    with pytest.raises(ParserError) as info:
        _ = parse(LINES, parse_headers(a=handler_raising(error)), StepOutput, filename="given.3o")
    assert info.value is error


def reading_problem(n: int) -> str:
    """
    Format the line with which EQ3/6 starts reading a problem.

    @param n The number of the problem, counted from 1

    @return The line
    """
    return f" Reading problem {n:3d} from the input file ...\n"


## A file of three problems, after a banner, with the pickup line closing each problem but the last
MULTIPLE_LINES = [
    " banner\n",
    "\n",
    reading_problem(1),
    *document(
        (None, ["title 1\n"]), ("A", ["a1\n"]), ("B", ["b1\n"]), summary=(" The pickup file has been written.\n",)
    ),
    reading_problem(2),
    *document((None, ["title 2\n"]), ("B", ["b2\n"]), summary=(" The pickup file has been written.\n",)),
    reading_problem(3),
    *document((None, ["title 3\n"]), ("A", ["a3\n"]), ("C", ["c3\n"])),
]


def test_parse_splits_problems() -> None:
    """
    Ensure that `parse` returns the output of each problem, in order, starting each at its `Reading problem` line.

    Each section starts at its line in the file, numbered from 0, and the lines before the first problem belong to no
    problem.
    """
    seen: list[tuple[str, int, int]] = []

    def record(section: Section[Eq3Data]) -> Eq3Data:
        seen.append((section.header_text, section.start, len(section.lines)))
        return {"pch": float(section.start)} if section.header_text == "_problem_statement_" else {}

    header_list = [Header(pattern=h.pattern, handler=record) for h in headers("A", "B", "C")]
    assert parse(MULTIPLE_LINES, header_list, StepOutput) == single_step(
        StepOutput(pch=2.0), StepOutput(pch=10.0), StepOutput(pch=16.0)
    )
    assert seen == [
        ("_problem_statement_", 2, 2),
        ("A", 4, 2),
        ("B", 6, 2),
        ("_problem_summary_", 8, 2),
        ("_problem_statement_", 10, 2),
        ("B", 12, 2),
        ("_problem_summary_", 14, 2),
        ("_problem_statement_", 16, 2),
        ("A", 18, 2),
        ("C", 20, 2),
        ("_problem_summary_", 22, 2),
    ]


@pytest.mark.parametrize(
    ("problem", "name", "start"), [(1, "A", 4), (2, "B", 12), (3, "C", 20)], ids=["problem-1", "problem-2", "problem-3"]
)
def test_parse_locates_handler_errors_in_problems(problem: int, name: str, start: int) -> None:
    """
    Ensure that `parse` locates an error from a handler in any problem at the line of its section's header in the file.

    The message names the problem and its only step.

    @param problem The number of the problem, counted from 1
    @param name    The name of the section whose handler raises
    @param start   The line of the section's header in `MULTIPLE_LINES`, numbered from 0
    """
    error = ValueError("bad value")

    def handler(section: Section[Eq3Data]) -> Eq3Data:
        if section.start == start:
            raise error
        return {}

    header_list = [Header(pattern=h.pattern, handler=handler) for h in headers("A", "B", "C")]
    message = f"failed to parse problem {problem}, step 1, section {name!r} at given.3o:{start + 1}"
    with pytest.raises(ParserError, match=re.escape(message)):
        _ = parse(MULTIPLE_LINES, header_list, StepOutput, filename="given.3o")


@pytest.mark.parametrize("position", [3, 11, 17], ids=["problem-1", "problem-2", "problem-3"])
def test_parse_locates_unexpected_headers_in_problems(position: int) -> None:
    """
    Ensure that `parse` locates an unexpected header in any problem at its line in the file.

    @param position The index in `MULTIPLE_LINES` at which the unexpected header is inserted, just after a problem's
                    `Reading problem` line
    """
    lines = list(MULTIPLE_LINES)
    lines.insert(position, header_text("X"))
    with pytest.raises(ParserError, match=re.escape(f"unexpected header 'X' at given.3o:{position + 1}")):
        _ = parse(lines, headers("A", "B", "C"), StepOutput, filename="given.3o")


@pytest.mark.parametrize(
    ("lines", "index"),
    [
        ([" title\n", "\n", *ERROR_LINES], 2),
        (document((None, ["title\n"]), ("A", ["a\n", "\n", *ERROR_LINES])), 4),
        ([header_text("A"), "a\n", *ERROR_LINES], 2),
    ],
    ids=["in-problem-statement", "before-summary", "in-section-without-summary"],
)
@pytest.mark.parametrize(("start", "filename"), [(0, None), (10, Path("given.3o"))], ids=["at-start", "offset"])
def test_split_sections_reports_errors(lines: list[str], index: int, start: int, filename: Path | None) -> None:
    """
    Ensure that `split_sections` returns the first error reported in the lines, located at its first line in the file.

    The message is the error's block of lines, joined by spaces, without the ` * Error - ` prefix. The file name is
    stored as a `str`, and no closing separator is required after an error.

    @param lines    The lines of the file
    @param index    The index in `lines` of the first line of the error
    @param start    The line of the file at which `lines` start, numbered from 0
    @param filename The file name passed to `split_sections`
    """
    error = split_sections(lines, headers("A"), start=start, filename=filename)
    assert error == ReportedError(
        msg=ERROR_MESSAGE,
        filename=None if filename is None else str(filename),
        linenum=start + index + 1,
    )


def test_parse_reports_errors_of_problems() -> None:
    """Ensure that `parse` returns the error reported by a problem in its place, and parses the other problems."""
    lines = list(MULTIPLE_LINES)
    start = lines.index(reading_problem(2))
    stop = lines.index(reading_problem(3))
    lines[start + 1 : stop] = ["title 2\n", "\n", *ERROR_LINES, "\n"]
    assert parse(lines, headers("A", "B", "C"), StepOutput, filename="given.3o") == single_step(
        StepOutput(),
        ReportedError(msg=ERROR_MESSAGE, filename="given.3o", linenum=start + 4),
        StepOutput(),
    )


def xi_line(xi: float) -> str:
    """
    Format the line with which EQ6 starts a step of a problem.

    @param xi The reaction progress of the step

    @return The line
    """
    return f"{XI_PREFIX}{xi:12.5E}\n"


## A file of two problems, the first with a single step and the second with three, after some lines of input that
## precede the first step
MULTIPLE_STEP_LINES = [
    reading_problem(1),
    *document((None, ["title 1\n"]), ("A", ["a1\n"])),
    reading_problem(2),
    " input\n",
    xi_line(0.0),
    *document((None, ["step 1\n"]), ("A", ["a1\n"])),
    xi_line(0.5),
    *document((None, ["step 2\n"]), ("B", ["b2\n"])),
    xi_line(1.0),
    *document((None, ["step 3\n"]), ("A", ["a3\n"]), ("C", ["c3\n"])),
]

## The lines in `MULTIPLE_STEP_LINES` at which the steps of its second problem start, numbered from 0
XI_STARTS = [i for i, line in enumerate(MULTIPLE_STEP_LINES) if line.startswith(XI_PREFIX)]


def test_parse_reports_errors_of_steps() -> None:
    """Ensure that `parse` returns the error reported by a step in its place, and parses the other steps."""
    lines = list(MULTIPLE_STEP_LINES)
    start, stop = XI_STARTS[1], XI_STARTS[2]
    lines[start + 1 : stop] = ["step 2\n", "\n", *ERROR_LINES, "\n"]
    assert parse(lines, headers("A", "B", "C"), StepOutput, filename="given.3o") == Output(
        problems=[
            Problem(steps=[StepOutput()]),
            Problem(
                steps=[
                    StepOutput(),
                    ReportedError(msg=ERROR_MESSAGE, filename="given.3o", linenum=start + 4),
                    StepOutput(),
                ]
            ),
        ]
    )


class RequiredOutput(msgspec.Struct, frozen=True, kw_only=True, tag=True):
    """The output of a step that requires the pcH that the handler of the problem statement provides."""

    ## The pcH
    pch: float


@pytest.mark.parametrize("step", [1, 2, 3])
def test_parse_locates_invalid_data_in_steps(step: int) -> None:
    """
    Ensure that `parse` raises a `ParserError` at the start of a step with invalid data, naming its problem and step.

    The handler of the problem statement provides the required pcH for every step but one.

    @param step The number of the step of the second problem with invalid data, counted from 1
    """
    start = XI_STARTS[step - 1]

    def handler(section: Section[Eq3Data]) -> Eq3Data:
        return {} if section.start == start else {"pch": 1.0}

    header_list = [
        Header(pattern="_problem_statement_", handler=handler),
        *headers("A", "B", "C")[1:],
    ]
    message = f"parser produced invalid data while parsing problem 2, step {step} at given.3o:{start + 1}"
    with pytest.raises(ParserError, match=re.escape(message)) as info:
        _ = parse(MULTIPLE_STEP_LINES, header_list, RequiredOutput, filename="given.3o")
    assert isinstance(info.value.__cause__, msgspec.ValidationError)


@pytest.mark.parametrize(
    ("problem_num", "step_num", "expected"),
    [(1, 2, " problem 1, step 2"), (None, 2, " step 2"), (1, None, " problem 1"), (None, None, "")],
    ids=["problem-and-step", "step", "problem", "neither"],
)
def test_location(problem_num: int | None, step_num: int | None, expected: str) -> None:
    """
    Ensure that `_location` names whichever of the problem and step it is given, with a leading space.

    @param problem_num The number of the problem, if any
    @param step_num    The number of the step, if any
    @param expected    The expected location
    """
    assert _location(problem_num, step_num) == expected


## The sections that `parse` should find in a step: their header text, first line in the file and number of lines
StepSections = list[tuple[str, int, int]]


@st.composite
def multiple_step_files(draw: st.DrawFn) -> tuple[list[str], list[list[StepSections]]]:
    """
    Generate an output file of problems with any number of steps, each step a file from `documents`.

    A problem without steps is a single step that starts at its `Reading problem` line. A problem with steps drops the
    lines between its `Reading problem` line and its first step, as do the lines before the first problem.

    @param draw The Hypothesis draw function

    @return The lines of the file, and the sections of each step of each problem
    """
    lines = draw(st.lists(FILLER, max_size=3))
    problems: list[list[StepSections]] = []
    for problem_num in range(1, draw(st.integers(min_value=1, max_value=3)) + 1):
        lines.append(reading_problem(problem_num))
        num_steps = draw(st.integers(min_value=0, max_value=3))
        if num_steps == 0:
            leads = [lines.pop()]
        else:
            lines.extend(draw(st.lists(FILLER, max_size=3)))
            leads = [xi_line(i / num_steps) for i in range(num_steps)]
        steps: list[StepSections] = []
        for lead in leads:
            doc, names, starts = draw(documents())
            step_start = len(lines)
            lines.extend([lead, *doc])
            offsets = [0, *(start + 1 for start in starts[1:])]
            ends = [*offsets[1:], len(doc) + 1]
            steps.append([(name, step_start + i, j - i) for name, i, j in zip(names, offsets, ends, strict=True)])
        problems.append(steps)
    return lines, problems


@given(multiple_step_files())
def test_parse_partitions_problems_and_steps(case: tuple[list[str], list[list[StepSections]]]) -> None:
    """
    Ensure that `parse` splits a file into its problems and their steps, and each step into its sections.

    Each section starts at its line in the file, and the sections of each step cover its lines.

    @param case The lines of the file, and the sections of each step of each problem
    """
    lines, problems = case
    seen: StepSections = []
    contents: list[str] = []

    def record(section: Section[Eq3Data]) -> Eq3Data:
        seen.append((section.header_text, section.start, len(section.lines)))
        contents.extend(section.lines)
        return {}

    header_list = [
        Header(pattern=h.pattern, is_container=h.is_container, handler=record)
        for h in headers(*NAMES, containers=("B", "D"))
    ]
    output = parse(lines, header_list, StepOutput)
    assert [len(problem.steps) for problem in output.problems] == [len(steps) for steps in problems]
    expected = [section for steps in problems for sections in steps for section in sections]
    assert seen == expected
    assert contents == [line for _, start, length in expected for line in lines[start : start + length]]


@pytest.mark.parametrize(
    ("field", "expected"),
    [
        ("1.5", 1.5),
        (" -2.5E+03 ", -2500.0),
        ("1.2345-100", 1.2345e-100),
        ("-6.4272-119", -6.4272e-119),
        ("9.9+120", 9.9e120),
        ("12.5g", 12.5),
        ("(1.25)", 1.25),
    ],
    ids=[
        "plain",
        "exponent",
        "fortran-negative-exponent",
        "fortran-negative",
        "fortran-positive-exponent",
        "suffix",
        "parens",
    ],
)
def test_field_as_float(field: str, expected: float) -> None:
    """
    Ensure that `field_as_float` reads plain and Fortran values, and the number in a field with other characters.

    A Fortran value is written without the `E` of a three-digit exponent.

    @param field    The field
    @param expected The expected value
    """
    value = field_as_float(field, None, None)
    assert type(value) is float
    assert value == pytest.approx(expected, rel=1e-12)


@pytest.mark.parametrize(
    "field", ["N/A", "**********", " ***** "], ids=["not-available", "overflow", "padded-overflow"]
)
def test_field_as_float_reads_unavailable_values_as_nan(field: str) -> None:
    """
    Ensure that `field_as_float` reads a value that is not available, or that overflowed its field, as NaN.

    @param field The field
    """
    assert np.isnan(field_as_float(field, None, None))


@pytest.mark.parametrize(
    ("field", "filename", "linenum", "location"),
    [("abc", "given.3o", 7, "at given.3o:7"), ("--", None, 7, "at line 7"), ("kcal", None, None, "")],
    ids=["file-and-line", "line-only", "unlocated"],
)
def test_field_as_float_rejects_non_numeric_fields(
    field: str, filename: str | None, linenum: int | None, location: str
) -> None:
    """
    Ensure that `field_as_float` raises a `ParserError`, located as given, for a field without a number.

    @param field    The field
    @param filename The file name passed to `field_as_float`
    @param linenum  The line number passed to `field_as_float`
    @param location The expected location in the message
    """
    message = f"failed to read {field!r} as float {location}".rstrip()
    with pytest.raises(ParserError, match=re.escape(message) + "$"):
        _ = field_as_float(field, filename, linenum)


## Lines of a table whose rows are indented by one or three spaces, as in the summaries of solid phases
INDENTED_LINES = [
    "\n",
    " Phase                1.0   2.0\n",
    "   Member a           3.0   4.0\n",
    "   Member b           5.0   6.0\n",
    "\n",
    " Other               -7.0   8.0-100\n",
]


@pytest.mark.parametrize(
    ("start", "begin", "indent"),
    [(0, 1, 1), (1, 1, 1), (2, 2, 3), (4, 5, 1), (len(INDENTED_LINES), len(INDENTED_LINES), 0)],
    ids=["skips-blank", "at-row", "member", "after-block", "at-end"],
)
def test_indented_block_begin(start: int, begin: int, indent: int) -> None:
    """
    Ensure that `indented_block_begin` finds the first non-blank line at or after `start`, with its indentation.

    The indentation is zero if there is no such line.

    @param start  The index at which to start
    @param begin  The expected index of the first non-blank line
    @param indent The expected indentation of that line
    """
    assert indented_block_begin(INDENTED_LINES, start) == (begin, indent)


def test_indented_block_begin_with_stop() -> None:
    """Ensure that `indented_block_begin` finds no line at or after `stop`."""
    assert indented_block_begin(INDENTED_LINES, 4, stop=5) == (5, 0)


@pytest.mark.parametrize(
    ("start", "indent", "end"),
    [(1, 1, 2), (2, 3, 4), (5, 1, 6), (1, 3, 1)],
    ids=["phase", "members", "at-end", "other-indent"],
)
def test_indented_block_end(start: int, indent: int, end: int) -> None:
    """
    Ensure that `indented_block_end` ends a block at the first blank line, or line with another indentation.

    @param start  The index at which the block starts
    @param indent The indentation of the block
    @param end    The expected index one past the end of the block
    """
    assert indented_block_end(INDENTED_LINES, start, indent) == end


def test_indented_block_end_with_stop() -> None:
    """Ensure that `indented_block_end` ends a block no later than `stop`."""
    assert indented_block_end(INDENTED_LINES, 2, 3, stop=3) == 3


def test_read_indented_table_block() -> None:
    """
    Ensure that `read_indented_table_block` reads the rows of one indentation, returning where they start and stop.

    Names may contain spaces, and a Fortran value without the `E` of its exponent is read.
    """
    section = section_of(INDENTED_LINES)
    assert read_indented_table_block(section, 2, 3, ["a", "b"]) == (
        2,
        4,
        [("Member a", {"a": 3.0, "b": 4.0}), ("Member b", {"a": 5.0, "b": 6.0})],
    )
    _, _, table = read_indented_table_block(section, 5, 1, ["a", "b"])
    assert table == [("Other", {"a": -7.0, "b": pytest.approx(8.0e-100)})]


def test_read_indented_table_block_of_none() -> None:
    """Ensure that `read_indented_table_block` reads no rows, ending after it, if the block starts with `None`."""
    assert read_indented_table_block(section_of([" None\n", "\n"]), 0, 1, ["a", "b"]) == (0, 1, [])


@pytest.mark.parametrize(("start", "indent"), [(0, 1), (2, 1)], ids=["blank-line", "other-indentation"])
def test_read_indented_table_block_rejects_missing_rows(start: int, indent: int) -> None:
    """
    Ensure that `read_indented_table_block` raises a `ParserError`, at the section's header, if there are no rows.

    There are no rows if the line at `start` is blank or has a different indentation.

    @param start  The index at which the table starts
    @param indent The indentation of the table
    """
    with pytest.raises(ParserError, match=re.escape("no table entries found at line 101")):
        _ = read_indented_table_block(section_of(INDENTED_LINES), start, indent, ["a", "b"])


def test_read_indented_table_block_rejects_short_row() -> None:
    """Ensure that `read_indented_table_block` raises a `ParserError`, at its line, for a row with too few values."""
    with pytest.raises(ParserError, match=re.escape("expected 2 columns, got 1 at line 102")):
        _ = read_indented_table_block(section_of(["\n", " Phase  1.0\n"]), 1, 1, ["a", "b"])
