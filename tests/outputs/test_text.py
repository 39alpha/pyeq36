"""Test the reading of blocks, tables and fields from the lines of an output file, `eq36.outputs.text`."""

from __future__ import annotations

import math
import re
import string

import numpy as np
import pytest
from hypothesis import given
from hypothesis import strategies as st

from eq36.outputs.exceptions import ParserError
from eq36.outputs.text import (
    Property,
    Value,
    block_begin,
    block_end,
    field_as_float,
    indented_block_begin,
    indented_block_end,
    inf_guard,
    property_block_end,
    read_basic_table,
    read_indented_table_block,
    read_properties_block,
    read_table_block,
    read_value_list,
)
from tests.outputs.helpers import (
    section_of,
)


@pytest.mark.parametrize(
    ("value", "expected"),
    [(9999999.0, math.inf), (-99999.0, -math.inf), (-9999999.0, -math.inf)],
    ids=["positive", "log-of-zero", "negative"],
)
def test_inf_guard_reads_sentinels(value: float, expected: float) -> None:
    """
    Ensure that `inf_guard` replaces each value that EQ3/6 prints for an infinite value with the infinity it stands for.

    @param value    The sentinel
    @param expected The infinity that the sentinel stands for
    """
    assert inf_guard(value) == expected


@pytest.mark.parametrize(
    "value",
    [0.0, -2.69897, 99999.0, -99999.5, 9999998.0, -9999999.5, 1.0e38, -1.0e38],
    ids=["zero", "ordinary", "tab-file-cap", "near-log-of-zero", "near-positive", "near-negative", "huge", "-huge"],
)
def test_inf_guard_keeps_other_values(value: float) -> None:
    """
    Ensure that `inf_guard` returns any value other than a sentinel unchanged, including values close to a sentinel.

    @param value The value
    """
    assert inf_guard(value) == value


@given(st.floats(allow_nan=False).filter(lambda value: value not in {9999999.0, -99999.0, -9999999.0}))
def test_inf_guard_is_identity_off_sentinels(value: float) -> None:
    """
    Ensure that `inf_guard` returns every finite or infinite value other than a sentinel unchanged.

    @param value The value
    """
    assert inf_guard(value) == value


def test_inf_guard_keeps_nan() -> None:
    """Ensure that `inf_guard` returns NaN, the value of an overflowed field, as NaN."""
    assert math.isnan(inf_guard(math.nan))


## Fortran-style formats in which EQ3/6 writes floating-point values.
FLOAT_FORMATS = ["{:.5E}", "{:.6g}", "{:.4f}"]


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
