"""Test the generic ion exchangers handler of the section-based EQ3 output parser, `eq36.parsers.parsers`."""

from __future__ import annotations

import math
import re
from typing import cast

import pytest

from eq36.parsers.exceptions import ParserError
from eq36.parsers.parsers import (
    Header,
    IonExchangerSaturation,
    SaturationState,
    Section,
    read_ion_exchanger_saturations,
)
from tests.parsers.test_parsers_eq3 import SUCCESSFUL_OUTPUTS, header_text, parse_outputs, problem_lines, read_lines
from tests.parsers.test_parsers_eq3_pure_solids import COLUMN_LINES, NONE_LINE, NOTE_LINES, STATUSES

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
    IonExchangerSaturation(name="Exchanger 1", log_qk=-0.0, affinity=-0.0, saturation_state=SaturationState.SATURATED),
    IonExchangerSaturation(name="Exchanger 2", log_qk=0.0, affinity=0.0, saturation_state=SaturationState.SATURATED),
    IonExchangerSaturation(
        name="Exchanger 3", log_qk=-0.00569, affinity=-0.00778, saturation_state=SaturationState.UNDERSATURATED
    ),
    IonExchangerSaturation(
        name="Exchanger 4", log_qk=0.52731, affinity=0.71933, saturation_state=SaturationState.SUPERSATURATED
    ),
    IonExchangerSaturation(
        name="Exchanger 5", log_qk=-757.80781, affinity=float("nan"), saturation_state=SaturationState.UNDERSATURATED
    ),
]


def exchangers_section(*lines: str) -> Section:
    """
    Build a section of the saturation states of generic ion exchangers, starting at index 100.

    @param lines The lines of the section after its header

    @return The section
    """
    return Section(
        Header(pattern=EXCHANGERS_HEADER),
        100,
        [header_text(EXCHANGERS_HEADER), *lines],
        header_text=EXCHANGERS_HEADER,
        filename=None,
    )


def assert_exchangers_match(exchangers: list[IonExchangerSaturation], expected: list[IonExchangerSaturation]) -> None:
    """
    Assert that saturation states match the expected states, in order, to a relative tolerance of `1e-12`.

    NaN matches NaN.

    @param exchangers The saturation states
    @param expected   The expected saturation states
    """
    assert [(exchanger.name, exchanger.saturation_state) for exchanger in exchangers] == [
        (exchanger.name, exchanger.saturation_state) for exchanger in expected
    ]
    for exchanger, expected_exchanger in zip(exchangers, expected, strict=True):
        for field in ("log_qk", "affinity"):
            value = getattr(exchanger, field)
            assert type(value) is float, (exchanger.name, field)
            expected_value = getattr(expected_exchanger, field)
            assert value == pytest.approx(expected_value, rel=1e-12, nan_ok=True), (exchanger.name, field)


@pytest.mark.parametrize("trailing", [NOTE_LINES, ["\n"], []], ids=["with-note", "all-listed", "at-section-end"])
def test_read_ion_exchanger_saturations(trailing: list[str]) -> None:
    """
    Ensure that `read_ion_exchanger_saturations` reads each exchanger, in the order printed, with its saturation state.

    Names may contain spaces, a saturated `-0.00000` keeps its sign, and an overflowed value is read as NaN.

    @param trailing The lines that follow the table
    """
    output = read_ion_exchanger_saturations(exchangers_section(*COLUMN_LINES, *ROW_LINES, *trailing))
    assert list(output) == ["generic_ion_exchanger_saturation_states"]
    exchangers = cast("list[IonExchangerSaturation]", output.get("generic_ion_exchanger_saturation_states"))
    assert_exchangers_match(exchangers, EXCHANGERS)
    assert math.copysign(1.0, exchangers[0].affinity) == -1.0


@pytest.mark.parametrize("trailing", [NOTE_LINES, ["\n"], []], ids=["with-note", "all-listed", "at-section-end"])
def test_read_ion_exchanger_saturations_of_none(trailing: list[str]) -> None:
    """
    Ensure that `read_ion_exchanger_saturations` reads no exchangers, under its own key, if the table is `None`.

    @param trailing The lines that follow the table
    """
    section = exchangers_section(*COLUMN_LINES, NONE_LINE, *trailing)
    assert read_ion_exchanger_saturations(section) == {"generic_ion_exchanger_saturation_states": []}


@pytest.mark.parametrize(
    "lines",
    [[], COLUMN_LINES[:2], COLUMN_LINES, [*COLUMN_LINES, "\n", "\n"]],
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
    head = [*COLUMN_LINES[:2], *["\n"] * blanks]
    output = read_ion_exchanger_saturations(exchangers_section(*head, *ROW_LINES, *NOTE_LINES))
    assert_exchangers_match(
        cast("list[IonExchangerSaturation]", output.get("generic_ion_exchanger_saturation_states")), EXCHANGERS
    )
    assert read_ion_exchanger_saturations(exchangers_section(*head, NONE_LINE, *NOTE_LINES)) == {
        "generic_ion_exchanger_saturation_states": []
    }


@pytest.mark.parametrize("blanks", [0, 1], ids=["no-blank-line", "one-blank-line"])
def test_read_ion_exchanger_saturations_of_cut_off_note(blanks: int) -> None:
    """
    Ensure that `read_ion_exchanger_saturations` reads no phases, as for `None`, if the cut-off note follows the header.

    @param blanks The number of blank lines between the column header and the note
    """
    lines = [*COLUMN_LINES[:2], *["\n"] * blanks, *NOTE_LINES[1:]]
    assert read_ion_exchanger_saturations(exchangers_section(*lines)) == {"generic_ion_exchanger_saturation_states": []}


def read_exchangers_table(lines: list[str]) -> list[IonExchangerSaturation] | None:
    """
    Read the saturation states of generic ion exchangers of an EQ3 output independently of the parser.

    Names may contain spaces, and an overflowed value is read as NaN.

    @param lines The lines of the output

    @return The saturation states, in the order printed, or `None` if the section is absent
    """
    header = header_text(EXCHANGERS_HEADER).strip()
    start = next((i for i, line in enumerate(lines) if line.strip() == header), None)
    if start is None:
        return None
    exchangers: list[IonExchangerSaturation] = []
    for line in lines[start + 4 :]:
        if not line.strip() or line.strip() == "None":
            break
        tokens = line.split()
        state = STATUSES.get(tokens[-1], SaturationState.UNDERSATURATED)
        if tokens[-1] in STATUSES:
            tokens = tokens[:-1]
        *name, log_qk, affinity = tokens
        qk, affinity_value = (float("nan") if "*" in value else float(value) for value in (log_qk, affinity))
        exchangers.append(
            IonExchangerSaturation(name=" ".join(name), log_qk=qk, affinity=affinity_value, saturation_state=state)
        )
    return exchangers


@pytest.mark.parametrize("output", SUCCESSFUL_OUTPUTS)
def test_parse_eq3_reads_ion_exchanger_saturations(output: str) -> None:
    """
    Ensure that `parse_eq3` reads the saturation states of generic ion exchangers, and nothing if they are not printed.

    @param output The path of the output file, relative to `DATA_DIR`
    """
    for parsed, lines in zip(parse_outputs(output), problem_lines(read_lines(output)), strict=True):
        expected = read_exchangers_table(lines)
        if expected is None:
            assert parsed.generic_ion_exchanger_saturation_states is None
        else:
            assert_exchangers_match(
                cast("list[IonExchangerSaturation]", parsed.generic_ion_exchanger_saturation_states), expected
            )
