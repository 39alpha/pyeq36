"""Test the pure solids handler of the section-based EQ3 output parser, `eq36.parsers.parsers`."""

from __future__ import annotations

import re
from typing import cast

import pytest

from eq36.parsers.exceptions import ParserError
from eq36.parsers.parsers import (
    Header,
    PureSolidSaturation,
    SaturationState,
    Section,
    read_pure_solids_saturations,
)
from tests.parsers.test_parsers_eq3 import SUCCESSFUL_OUTPUTS, header_text, parse_outputs, problem_lines, read_lines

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
    PureSolidSaturation(
        name="Albite", log_qk=-1.23456, affinity=-1.6842, saturation_state=SaturationState.UNDERSATURATED
    ),
    PureSolidSaturation(name="Calcite", log_qk=0.00012, affinity=0.00016, saturation_state=SaturationState.SATURATED),
    PureSolidSaturation(
        name="Quartz", log_qk=0.52731, affinity=0.71933, saturation_state=SaturationState.SUPERSATURATED
    ),
    PureSolidSaturation(
        name="antigorite", log_qk=-757.80781, affinity=float("nan"), saturation_state=SaturationState.UNDERSATURATED
    ),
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
    return Section(
        Header(pattern=SOLIDS_HEADER),
        100,
        [header_text(SOLIDS_HEADER), *lines],
        header_text=SOLIDS_HEADER,
        filename=None,
    )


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
            assert type(value) is float, (solid.name, field)
            assert value == pytest.approx(getattr(expected_solid, field), rel=1e-12, nan_ok=True), (solid.name, field)


@pytest.mark.parametrize("trailing", [NOTE_LINES, ["\n"], []], ids=["with-note", "all-listed", "at-section-end"])
def test_read_pure_solids_saturations(trailing: list[str]) -> None:
    """
    Ensure that `read_pure_solids_saturations` reads each phase, in the order printed, with its saturation state.

    @param trailing The lines that follow the table
    """
    output = read_pure_solids_saturations(solids_section(*COLUMN_LINES, *ROW_LINES, *trailing))
    assert list(output) == ["pure_solids_saturation_states"]
    assert_solids_match(cast("list[PureSolidSaturation]", output.get("pure_solids_saturation_states")), SOLIDS)


@pytest.mark.parametrize("trailing", [NOTE_LINES, ["\n"], []], ids=["with-note", "all-listed", "at-section-end"])
def test_read_pure_solids_saturations_of_none(trailing: list[str]) -> None:
    """
    Ensure that `read_pure_solids_saturations` reads no phases, under its own key, if the table is `None`.

    @param trailing The lines that follow the table
    """
    section = solids_section(*COLUMN_LINES, NONE_LINE, *trailing)
    assert read_pure_solids_saturations(section) == {"pure_solids_saturation_states": []}


@pytest.mark.parametrize(
    "lines",
    [[], COLUMN_LINES[:2], COLUMN_LINES, [*COLUMN_LINES, "\n", "\n"]],
    ids=["header-only", "ends-at-column-header", "column-header-only", "blank-lines-only"],
)
def test_read_pure_solids_saturations_without_table(lines: list[str]) -> None:
    """
    Ensure that `read_pure_solids_saturations` raises a `ParserError` at the header if there are no rows.

    This includes a section that ends at, or in blank lines after, the column header.

    @param lines The lines of the section after its header
    """
    with pytest.raises(ParserError, match=re.escape("no saturation states found at line 101")):
        _ = read_pure_solids_saturations(solids_section(*lines))


@pytest.mark.parametrize("blanks", [0, 1, 3], ids=["no-blank-line", "one-blank-line", "three-blank-lines"])
def test_read_pure_solids_saturations_skips_blank_lines_after_column_header(blanks: int) -> None:
    """
    Ensure that `read_pure_solids_saturations` reads every row, or `None`, whatever the blank lines after the header.

    @param blanks The number of blank lines between the column header and the first row
    """
    head = [*COLUMN_LINES[:2], *["\n"] * blanks]
    output = read_pure_solids_saturations(solids_section(*head, *ROW_LINES, *NOTE_LINES))
    assert_solids_match(cast("list[PureSolidSaturation]", output.get("pure_solids_saturation_states")), SOLIDS)
    assert read_pure_solids_saturations(solids_section(*head, NONE_LINE, *NOTE_LINES)) == {
        "pure_solids_saturation_states": []
    }


@pytest.mark.parametrize("blanks", [0, 1], ids=["no-blank-line", "one-blank-line"])
def test_read_pure_solids_saturations_of_cut_off_note(blanks: int) -> None:
    """
    Ensure that `read_pure_solids_saturations` reads no phases, as for `None`, if the cut-off note follows the header.

    @param blanks The number of blank lines between the column header and the note
    """
    lines = [*COLUMN_LINES[:2], *["\n"] * blanks, *NOTE_LINES[1:]]
    assert read_pure_solids_saturations(solids_section(*lines)) == {"pure_solids_saturation_states": []}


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
        qk, affinity_value = (float("nan") if "*" in value else float(value) for value in (log_qk, affinity))
        solids.append(PureSolidSaturation(name=name, log_qk=qk, affinity=affinity_value, saturation_state=state))
    return solids


@pytest.mark.parametrize("output", SUCCESSFUL_OUTPUTS)
def test_parse_eq3_reads_pure_solids(output: str) -> None:
    """
    Ensure that `parse_eq3` reads the saturation states of pure solids, and none if the table is `None`.

    @param output The path of the output file, relative to `DATA_DIR`
    """
    for parsed, lines in zip(parse_outputs(output), problem_lines(read_lines(output)), strict=True):
        expected = read_solids_table(lines)
        if expected is None:
            assert parsed.pure_solids_saturation_states is None
        else:
            assert_solids_match(cast("list[PureSolidSaturation]", parsed.pure_solids_saturation_states), expected)
