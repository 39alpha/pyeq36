"""Test the pure liquids handler of the section-based EQ3 output parser, `eq36.outputs.common`."""

from __future__ import annotations

import math
import re
from typing import TYPE_CHECKING, cast

import pytest

from eq36.outputs.common import read_pure_liquid_saturations
from eq36.outputs.exceptions import ParserError
from eq36.outputs.models import PhaseSaturation, SaturationState
from tests.parsers.common import (
    SATURATION_COLUMN_LINES,
    SATURATION_NONE_LINE,
    SATURATION_NOTE_LINES,
    STATUSES,
    assert_saturation_states_match,
    make_section,
    problem_lines,
    read_lines,
    read_saturation_states_table,
)
from tests.parsers.test_parsers_eq3 import SUCCESSFUL_OUTPUTS, parse_outputs

if TYPE_CHECKING:
    from eq36.outputs.eq3 import Eq3Data
    from eq36.outputs.sections import Section

## The header of the saturation states of pure liquids
LIQUIDS_HEADER = "Saturation States of Pure Liquids"

## Rows of the saturation states, as `prtsip` writes them (formats 1010, 1020 and 1030), with a saturated negative zero
## and an overflowed affinity
ROW_LINES = [
    "     H2O                          -0.00000     -0.00000     SATD\n",
    "     Hg(l)                        -0.00569     -0.00778\n",
    "     Br2(l)                        0.52731      0.71933     SSATD\n",
    "     Ga(l)                      -757.80781   **********\n",
]

## The saturation states in `ROW_LINES`
LIQUIDS = [
    PhaseSaturation(name="H2O", log_qk=-0.0, affinity=-0.0, saturation_state=SaturationState.SATURATED),
    PhaseSaturation(name="Hg(l)", log_qk=-0.00569, affinity=-0.00778, saturation_state=SaturationState.UNDERSATURATED),
    PhaseSaturation(name="Br2(l)", log_qk=0.52731, affinity=0.71933, saturation_state=SaturationState.SUPERSATURATED),
    PhaseSaturation(
        name="Ga(l)", log_qk=-757.80781, affinity=float("nan"), saturation_state=SaturationState.UNDERSATURATED
    ),
]


def liquids_section(*lines: str) -> Section[Eq3Data]:
    """
    Build a section of the saturation states of pure liquids, starting at index 100.

    @param lines The lines of the section after its header

    @return The section
    """
    return make_section(LIQUIDS_HEADER, *lines)


@pytest.mark.parametrize(
    "trailing", [SATURATION_NOTE_LINES, ["\n"], []], ids=["with-note", "all-listed", "at-section-end"]
)
def test_read_pure_liquid_saturations(trailing: list[str]) -> None:
    """
    Ensure that `read_pure_liquid_saturations` reads each phase, in the order printed, with its saturation state.

    A saturated `-0.00000` keeps its sign, and an overflowed value is read as NaN.

    @param trailing The lines that follow the table
    """
    output = read_pure_liquid_saturations(liquids_section(*SATURATION_COLUMN_LINES, *ROW_LINES, *trailing))
    assert list(output) == ["pure_liquid_saturation_states"]
    liquids = output.get("pure_liquid_saturation_states")
    assert_saturation_states_match(liquids, LIQUIDS)
    assert math.copysign(1.0, liquids[0].affinity) == -1.0


@pytest.mark.parametrize(
    "trailing", [SATURATION_NOTE_LINES, ["\n"], []], ids=["with-note", "all-listed", "at-section-end"]
)
def test_read_pure_liquid_saturations_of_none(trailing: list[str]) -> None:
    """
    Ensure that `read_pure_liquid_saturations` reads no phases, under its own key, if the table is `None`.

    @param trailing The lines that follow the table
    """
    assert read_pure_liquid_saturations(liquids_section(*SATURATION_COLUMN_LINES, SATURATION_NONE_LINE, *trailing)) == {
        "pure_liquid_saturation_states": []
    }


@pytest.mark.parametrize(
    "lines",
    [[], SATURATION_COLUMN_LINES[:2], SATURATION_COLUMN_LINES, [*SATURATION_COLUMN_LINES, "\n", "\n"]],
    ids=["header-only", "ends-at-column-header", "column-header-only", "blank-lines-only"],
)
def test_read_pure_liquid_saturations_without_table(lines: list[str]) -> None:
    """
    Ensure that `read_pure_liquid_saturations` raises a `ParserError` at the header if there are no rows.

    This includes a section that ends at, or in blank lines after, the column header.

    @param lines The lines of the section after its header
    """
    with pytest.raises(ParserError, match=re.escape("no saturation states found at line 101")):
        _ = read_pure_liquid_saturations(liquids_section(*lines))


@pytest.mark.parametrize("blanks", [0, 1, 3], ids=["no-blank-line", "one-blank-line", "three-blank-lines"])
def test_read_pure_liquid_saturations_skips_blank_lines_after_column_header(blanks: int) -> None:
    """
    Ensure that `read_pure_liquid_saturations` reads every row, or `None`, whatever the blank lines after the header.

    @param blanks The number of blank lines between the column header and the first row
    """
    head = [*SATURATION_COLUMN_LINES[:2], *["\n"] * blanks]
    output = read_pure_liquid_saturations(liquids_section(*head, *ROW_LINES, *SATURATION_NOTE_LINES))
    assert_saturation_states_match(output.get("pure_liquid_saturation_states"), LIQUIDS)
    assert read_pure_liquid_saturations(liquids_section(*head, SATURATION_NONE_LINE, *SATURATION_NOTE_LINES)) == {
        "pure_liquid_saturation_states": []
    }


@pytest.mark.parametrize("blanks", [0, 1], ids=["no-blank-line", "one-blank-line"])
def test_read_pure_liquid_saturations_of_cut_off_note(blanks: int) -> None:
    """
    Ensure that `read_pure_liquid_saturations` reads no phases, as for `None`, if the cut-off note follows the header.

    @param blanks The number of blank lines between the column header and the note
    """
    lines = [*SATURATION_COLUMN_LINES[:2], *["\n"] * blanks, *SATURATION_NOTE_LINES[1:]]
    assert read_pure_liquid_saturations(liquids_section(*lines)) == {"pure_liquid_saturation_states": []}


@pytest.mark.parametrize("row", range(len(ROW_LINES)))
def test_read_pure_liquid_saturations_rejects_short_row(row: int) -> None:
    """
    Ensure that `read_pure_liquid_saturations` raises a `ParserError` at the line of a row with too few values.

    The status of a row, if any, is not counted as a column.

    @param row The index of the short row
    """
    lines = [*ROW_LINES]
    head, _, status = lines[row].rstrip().rpartition(" ")
    if status in STATUSES:
        lines[row] = f"{head.rsplit(maxsplit=1)[0]}     {status}\n"
    else:
        lines[row] = lines[row].rsplit(maxsplit=1)[0] + "\n"
    with pytest.raises(ParserError, match=re.escape(f"expected 2 columns, got 1 at line {105 + row}")):
        _ = read_pure_liquid_saturations(liquids_section(*SATURATION_COLUMN_LINES, *lines, *SATURATION_NOTE_LINES))


@pytest.mark.parametrize("output", SUCCESSFUL_OUTPUTS)
def test_parse_eq3_reads_pure_liquids(output: str) -> None:
    """
    Ensure that `parse_eq3` reads the saturation states of pure liquids, and none if the table is `None`.

    @param output The path of the output file, relative to `DATA_DIR`
    """
    for parsed, lines in zip(parse_outputs(output), problem_lines(read_lines(output)), strict=True):
        expected = read_saturation_states_table(lines, LIQUIDS_HEADER)
        if expected is None:
            assert parsed.pure_liquid_saturation_states is None
        else:
            assert_saturation_states_match(
                cast("list[PhaseSaturation]", parsed.pure_liquid_saturation_states), expected
            )
