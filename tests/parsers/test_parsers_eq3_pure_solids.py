"""Test the pure solids handler of the section-based EQ3 output parser, `eq36.parsers.parsers`."""

from __future__ import annotations

import re
from typing import cast

import numpy as np
import pytest

from eq36.parsers.exceptions import ParserError
from eq36.parsers.parsers import (
    Header,
    PureSolidSaturation,
    SaturationState,
    Section,
    parse_eq3,
    read_pure_solids_saturations,
)
from tests.parsers.test_parsers_eq3 import DATA_DIR, MULTIPLE_PROBLEMS, header_text, outputs, read_lines

## The header of the saturation states of pure solids
SOLIDS_HEADER = "Saturation States of Pure Solids"

## The column header of the saturation states, as `prtsip` writes it (format 1000)
COLUMN_LINES = [
    "\n",
    "       Phase                      Log Q/K    Affinity, kcal\n",
    "\n",
]

## Rows of the saturation states, as `prtsip` writes them (formats 1010, 1020 and 1030), with an overflowed affinity
ROW_LINES = [
    "     Albite                      -1.23456     -1.68420\n",
    "     Calcite                      0.00012      0.00016     SATD\n",
    "     Quartz                       0.52731      0.71933     SSATD\n",
    "     antigorite                 -757.80781   **********\n",
]

## The saturation states in `ROW_LINES`
SOLIDS = [
    PureSolidSaturation("Albite", np.float64(-1.23456), np.float64(-1.6842), SaturationState.UNDERSATURATED),
    PureSolidSaturation("Calcite", np.float64(0.00012), np.float64(0.00016), SaturationState.SATURATED),
    PureSolidSaturation("Quartz", np.float64(0.52731), np.float64(0.71933), SaturationState.SUPERSATURATED),
    PureSolidSaturation("antigorite", np.float64(-757.80781), np.float64(np.nan), SaturationState.UNDERSATURATED),
]

## The row that replaces the table when no phases are listed (format 1040)
NONE_LINE = "     None\n"

## The note that follows the table if phases are cut off (format 1050)
NOTE_LINES = ["\n", "        Phases with affinities less than -10 kcal are not listed.\n", "\n"]


def solids_section(*lines: str) -> Section:
    """
    Build a section of the saturation states of pure solids, starting at index 100.

    @param lines The lines of the section after its header

    @return The section
    """
    return Section(Header(pattern=SOLIDS_HEADER), 100, [header_text(SOLIDS_HEADER), *lines])


def assert_solids_match(solids: list[PureSolidSaturation], expected: list[PureSolidSaturation]) -> None:
    """
    Assert that saturation states match the expected states, in order, to a relative tolerance of `1e-12`.

    NaN matches NaN.

    @param solids   The saturation states
    @param expected The expected saturation states
    """
    assert [(solid.name, solid.saturation_state) for solid in solids] == [
        (solid.name, solid.saturation_state) for solid in expected
    ]
    for solid, expected_solid in zip(solids, expected, strict=True):
        for field in ("log_qk", "affinity"):
            value = getattr(solid, field)
            assert isinstance(value, np.float64), (solid.name, field)
            assert value == pytest.approx(getattr(expected_solid, field), rel=1e-12, nan_ok=True), (solid.name, field)


@pytest.mark.parametrize("trailing", [NOTE_LINES, ["\n"], []], ids=["with-note", "all-listed", "at-section-end"])
def test_read_pure_solids_saturations(trailing: list[str]) -> None:
    """
    Ensure that `read_pure_solids_saturations` reads each phase, in the order printed, with its saturation state.

    @param trailing The lines that follow the table
    """
    output = read_pure_solids_saturations(solids_section(*COLUMN_LINES, *ROW_LINES, *trailing))
    assert list(output) == ["pure_solids"]
    assert_solids_match(cast("list[PureSolidSaturation]", output.get("pure_solids")), SOLIDS)


@pytest.mark.parametrize("trailing", [NOTE_LINES, ["\n"], []], ids=["with-note", "all-listed", "at-section-end"])
def test_read_pure_solids_saturations_of_none(trailing: list[str]) -> None:
    """
    Ensure that `read_pure_solids_saturations` reads no phases, under its own key, if the table is `None`.

    @param trailing The lines that follow the table
    """
    section = solids_section(*COLUMN_LINES, NONE_LINE, *trailing)
    assert read_pure_solids_saturations(section) == {"pure_solids": []}


@pytest.mark.parametrize(
    "lines",
    [[], COLUMN_LINES, [*COLUMN_LINES[:2], ROW_LINES[0]]],
    ids=["header-only", "column-header-only", "no-blank-after-column-header"],
)
def test_read_pure_solids_saturations_without_table(lines: list[str]) -> None:
    """
    Ensure that `read_pure_solids_saturations` raises a `ParserError` at the header if it ends before the first row.

    @param lines The lines of the section after its header
    """
    message = "section does not contain any pure solid saturation states at line 101"
    with pytest.raises(ParserError, match=re.escape(message)):
        _ = read_pure_solids_saturations(solids_section(*lines))


def test_read_pure_solids_saturations_rejects_empty_table() -> None:
    """Ensure that `read_pure_solids_saturations` raises a `ParserError` at the header if the table has no rows."""
    with pytest.raises(ParserError, match=re.escape("no pure solid saturation states found at line 101")):
        _ = read_pure_solids_saturations(solids_section(*COLUMN_LINES, *NOTE_LINES))


@pytest.mark.parametrize("row", range(len(ROW_LINES)))
def test_read_pure_solids_saturations_rejects_short_row(row: int) -> None:
    """
    Ensure that `read_pure_solids_saturations` raises a `ParserError` at the line of a row with too few values.

    The status of a row, if any, is not counted as a column.

    @param row The index of the short row
    """
    lines = [*ROW_LINES]
    head, _, status = lines[row].rstrip().rpartition(" ")
    if status in {"SATD", "SSATD"}:
        lines[row] = f"{head.rsplit(maxsplit=1)[0]}     {status}\n"
    else:
        lines[row] = lines[row].rsplit(maxsplit=1)[0] + "\n"
    with pytest.raises(ParserError, match=re.escape(f"expected 2 columns, got 1 at line {105 + row}")):
        _ = read_pure_solids_saturations(solids_section(*COLUMN_LINES, *lines, *NOTE_LINES))


## The saturation state of each status printed after a row
STATUSES = {"SATD": SaturationState.SATURATED, "SSATD": SaturationState.SUPERSATURATED}


def read_solids_table(lines: list[str]) -> list[PureSolidSaturation] | None:
    """
    Read the saturation states of pure solids of an EQ3 output independently of the parser.

    An overflowed value is read as NaN.

    @param lines The lines of the output

    @return The saturation states, in the order printed, or `None` if the section is absent
    """
    header = header_text(SOLIDS_HEADER).strip()
    start = next((i for i, line in enumerate(lines) if line.strip() == header), None)
    if start is None:
        return None
    solids: list[PureSolidSaturation] = []
    for line in lines[start + 4 :]:
        if not line.strip() or line.strip() == "None":
            break
        tokens = line.split()
        state = STATUSES.get(tokens[-1], SaturationState.UNDERSATURATED)
        if tokens[-1] in STATUSES:
            tokens = tokens[:-1]
        name, log_qk, affinity = tokens
        qk, affinity_value = (np.float64(np.nan) if "*" in value else np.float64(value) for value in (log_qk, affinity))
        solids.append(PureSolidSaturation(name, qk, affinity_value, state))
    return solids


@pytest.mark.parametrize("output", outputs((MULTIPLE_PROBLEMS, "multiple problems")))
def test_parse_eq3_reads_pure_solids(output: str) -> None:
    """
    Ensure that `parse_eq3` reads the saturation states of pure solids, and none if the table is `None`.

    @param output The path of the output file, relative to `DATA_DIR`
    """
    parsed = cast("dict[str, object]", parse_eq3(DATA_DIR / output))
    expected = read_solids_table(read_lines(output))
    if expected is None:
        assert "pure_solids" not in parsed
    else:
        assert_solids_match(cast("list[PureSolidSaturation]", parsed["pure_solids"]), expected)
