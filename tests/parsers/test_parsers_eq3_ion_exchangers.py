"""Test the generic ion exchangers handler of the section-based EQ3 output parser, `eq36.parsers.common`."""

from __future__ import annotations

import math
import re
from typing import TYPE_CHECKING, cast

import pytest

from eq36.parsers.common import read_ion_exchanger_saturations
from eq36.parsers.exceptions import ParserError
from eq36.parsers.models import PhaseSaturation, SaturationState
from tests.parsers.common import (
    SATURATION_COLUMN_LINES,
    SATURATION_NONE_LINE,
    SATURATION_NOTE_LINES,
    assert_saturation_states_match,
    make_section,
    problem_lines,
    read_lines,
    read_saturation_states_table,
)
from tests.parsers.test_parsers_eq3 import SUCCESSFUL_OUTPUTS, parse_outputs

if TYPE_CHECKING:
    from eq36.parsers.eq3 import Eq3Data
    from eq36.parsers.sections import Section

## The header of the saturation states of generic ion exchangers
EXCHANGERS_HEADER = "Saturation States of Generic Ion Exchangers"

## Rows of the saturation states, as `prtsip` writes them (formats 1010, 1020 and 1030), with names that contain spaces,
## a saturated negative zero and an overflowed affinity
ROW_LINES = [
    "     Exchanger 1                  -0.00000     -0.00000     SATD\n",
    "     Exchanger 2                   0.00000      0.00000     SATD\n",
    "     Exchanger 3                  -0.00569     -0.00778\n",
    "     Exchanger 4                   0.52731      0.71933     SSATD\n",
    "     Exchanger 5                -757.80781   **********\n",
]

## The saturation states in `ROW_LINES`
EXCHANGERS = [
    PhaseSaturation(name="Exchanger 1", log_qk=-0.0, affinity=-0.0, saturation_state=SaturationState.SATURATED),
    PhaseSaturation(name="Exchanger 2", log_qk=0.0, affinity=0.0, saturation_state=SaturationState.SATURATED),
    PhaseSaturation(
        name="Exchanger 3", log_qk=-0.00569, affinity=-0.00778, saturation_state=SaturationState.UNDERSATURATED
    ),
    PhaseSaturation(
        name="Exchanger 4", log_qk=0.52731, affinity=0.71933, saturation_state=SaturationState.SUPERSATURATED
    ),
    PhaseSaturation(
        name="Exchanger 5", log_qk=-757.80781, affinity=float("nan"), saturation_state=SaturationState.UNDERSATURATED
    ),
]


def exchangers_section(*lines: str) -> Section[Eq3Data]:
    """
    Build a section of the saturation states of generic ion exchangers, starting at index 100.

    @param lines The lines of the section after its header

    @return The section
    """
    return make_section(EXCHANGERS_HEADER, *lines)


@pytest.mark.parametrize(
    "trailing", [SATURATION_NOTE_LINES, ["\n"], []], ids=["with-note", "all-listed", "at-section-end"]
)
def test_read_ion_exchanger_saturations(trailing: list[str]) -> None:
    """
    Ensure that `read_ion_exchanger_saturations` reads each exchanger, in the order printed, with its saturation state.

    Names may contain spaces, a saturated `-0.00000` keeps its sign, and an overflowed value is read as NaN.

    @param trailing The lines that follow the table
    """
    output = read_ion_exchanger_saturations(exchangers_section(*SATURATION_COLUMN_LINES, *ROW_LINES, *trailing))
    assert list(output) == ["generic_ion_exchanger_saturation_states"]
    exchangers = output.get("generic_ion_exchanger_saturation_states")
    assert_saturation_states_match(exchangers, EXCHANGERS)
    assert math.copysign(1.0, exchangers[0].affinity) == -1.0


@pytest.mark.parametrize(
    "trailing", [SATURATION_NOTE_LINES, ["\n"], []], ids=["with-note", "all-listed", "at-section-end"]
)
def test_read_ion_exchanger_saturations_of_none(trailing: list[str]) -> None:
    """
    Ensure that `read_ion_exchanger_saturations` reads no exchangers, under its own key, if the table is `None`.

    @param trailing The lines that follow the table
    """
    section = exchangers_section(*SATURATION_COLUMN_LINES, SATURATION_NONE_LINE, *trailing)
    assert read_ion_exchanger_saturations(section) == {"generic_ion_exchanger_saturation_states": []}


@pytest.mark.parametrize(
    "lines",
    [[], SATURATION_COLUMN_LINES[:2], SATURATION_COLUMN_LINES, [*SATURATION_COLUMN_LINES, "\n", "\n"]],
    ids=["header-only", "ends-at-column-header", "column-header-only", "blank-lines-only"],
)
def test_read_ion_exchanger_saturations_without_table(lines: list[str]) -> None:
    """
    Ensure that `read_ion_exchanger_saturations` raises a `ParserError` at the header if there are no rows.

    This includes a section that ends at, or in blank lines after, the column header.

    @param lines The lines of the section after its header
    """
    with pytest.raises(ParserError, match=re.escape("no saturation states found at line 101")):
        _ = read_ion_exchanger_saturations(exchangers_section(*lines))


@pytest.mark.parametrize("blanks", [0, 1, 3], ids=["no-blank-line", "one-blank-line", "three-blank-lines"])
def test_read_ion_exchanger_saturations_skips_blank_lines_after_column_header(blanks: int) -> None:
    """
    Ensure that `read_ion_exchanger_saturations` reads every row, or `None`, whatever the blank lines after the header.

    @param blanks The number of blank lines between the column header and the first row
    """
    head = [*SATURATION_COLUMN_LINES[:2], *["\n"] * blanks]
    output = read_ion_exchanger_saturations(exchangers_section(*head, *ROW_LINES, *SATURATION_NOTE_LINES))
    assert_saturation_states_match(output.get("generic_ion_exchanger_saturation_states"), EXCHANGERS)
    assert read_ion_exchanger_saturations(exchangers_section(*head, SATURATION_NONE_LINE, *SATURATION_NOTE_LINES)) == {
        "generic_ion_exchanger_saturation_states": []
    }


@pytest.mark.parametrize("blanks", [0, 1], ids=["no-blank-line", "one-blank-line"])
def test_read_ion_exchanger_saturations_of_cut_off_note(blanks: int) -> None:
    """
    Ensure that `read_ion_exchanger_saturations` reads no phases, as for `None`, if the cut-off note follows the header.

    @param blanks The number of blank lines between the column header and the note
    """
    lines = [*SATURATION_COLUMN_LINES[:2], *["\n"] * blanks, *SATURATION_NOTE_LINES[1:]]
    assert read_ion_exchanger_saturations(exchangers_section(*lines)) == {"generic_ion_exchanger_saturation_states": []}


@pytest.mark.parametrize("output", SUCCESSFUL_OUTPUTS)
def test_parse_eq3_reads_ion_exchanger_saturations(output: str) -> None:
    """
    Ensure that `parse_eq3` reads the saturation states of generic ion exchangers, and nothing if they are not printed.

    @param output The path of the output file, relative to `DATA_DIR`
    """
    for parsed, lines in zip(parse_outputs(output), problem_lines(read_lines(output)), strict=True):
        expected = read_saturation_states_table(lines, EXCHANGERS_HEADER)
        if expected is None:
            assert parsed.generic_ion_exchanger_saturation_states is None
        else:
            assert_saturation_states_match(
                cast("list[PhaseSaturation]", parsed.generic_ion_exchanger_saturation_states), expected
            )
