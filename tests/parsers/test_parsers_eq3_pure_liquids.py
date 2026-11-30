"""Test the pure liquids handler of the section-based EQ3 output parser, `eq36.parsers.parsers`."""

from __future__ import annotations

import math
import re
from typing import cast

import pytest

from eq36.parsers.exceptions import ParserError
from eq36.parsers.parsers import (
    Header,
    PureLiquidSaturation,
    SaturationState,
    Section,
    read_pure_liquids,
)
from tests.parsers.test_parsers_eq3 import SUCCESSFUL_OUTPUTS, header_text, parse_outputs, problem_lines, read_lines
from tests.parsers.test_parsers_eq3_pure_solids import COLUMN_LINES, NONE_LINE, NOTE_LINES, STATUSES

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
    PureLiquidSaturation(name="H2O", log_qk=-0.0, affinity=-0.0, saturation_state=SaturationState.SATURATED),
    PureLiquidSaturation(
        name="Hg(l)", log_qk=-0.00569, affinity=-0.00778, saturation_state=SaturationState.UNDERSATURATED
    ),
    PureLiquidSaturation(
        name="Br2(l)", log_qk=0.52731, affinity=0.71933, saturation_state=SaturationState.SUPERSATURATED
    ),
    PureLiquidSaturation(
        name="Ga(l)", log_qk=-757.80781, affinity=float("nan"), saturation_state=SaturationState.UNDERSATURATED
    ),
]


def liquids_section(*lines: str) -> Section:
    """
    Build a section of the saturation states of pure liquids, starting at index 100.

    @param lines The lines of the section after its header

    @return The section
    """
    return Section(
        Header(pattern=LIQUIDS_HEADER),
        100,
        [header_text(LIQUIDS_HEADER), *lines],
        header_text=LIQUIDS_HEADER,
        filename=None,
    )


def assert_liquids_match(liquids: list[PureLiquidSaturation], expected: list[PureLiquidSaturation]) -> None:
    """
    Assert that saturation states match the expected states, in order, to a relative tolerance of `1e-12`.

    NaN matches NaN.

    @param liquids  The saturation states
    @param expected The expected saturation states
    """
    assert [(liquid.name, liquid.saturation_state) for liquid in liquids] == [
        (liquid.name, liquid.saturation_state) for liquid in expected
    ]
    for liquid, expected_liquid in zip(liquids, expected, strict=True):
        for field in ("log_qk", "affinity"):
            value = getattr(liquid, field)
            assert type(value) is float, (liquid.name, field)
            assert value == pytest.approx(getattr(expected_liquid, field), rel=1e-12, nan_ok=True), (liquid.name, field)


@pytest.mark.parametrize("trailing", [NOTE_LINES, ["\n"], []], ids=["with-note", "all-listed", "at-section-end"])
def test_read_pure_liquids(trailing: list[str]) -> None:
    """
    Ensure that `read_pure_liquids` reads each phase, in the order printed, with its saturation state.

    A saturated `-0.00000` keeps its sign, and an overflowed value is read as NaN.

    @param trailing The lines that follow the table
    """
    output = read_pure_liquids(liquids_section(*COLUMN_LINES, *ROW_LINES, *trailing))
    assert list(output) == ["pure_liquids_saturation_states"]
    liquids = cast("list[PureLiquidSaturation]", output.get("pure_liquids_saturation_states"))
    assert_liquids_match(liquids, LIQUIDS)
    assert math.copysign(1.0, liquids[0].affinity) == -1.0


@pytest.mark.parametrize("trailing", [NOTE_LINES, ["\n"], []], ids=["with-note", "all-listed", "at-section-end"])
def test_read_pure_liquids_of_none(trailing: list[str]) -> None:
    """
    Ensure that `read_pure_liquids` reads no phases, under its own key, if the table is `None`.

    @param trailing The lines that follow the table
    """
    assert read_pure_liquids(liquids_section(*COLUMN_LINES, NONE_LINE, *trailing)) == {
        "pure_liquids_saturation_states": []
    }


@pytest.mark.parametrize(
    "lines",
    [[], COLUMN_LINES[:2], COLUMN_LINES, [*COLUMN_LINES, "\n", "\n"]],
    ids=["header-only", "ends-at-column-header", "column-header-only", "blank-lines-only"],
)
def test_read_pure_liquids_without_table(lines: list[str]) -> None:
    """
    Ensure that `read_pure_liquids` raises a `ParserError` at the header if there are no rows.

    This includes a section that ends at, or in blank lines after, the column header.

    @param lines The lines of the section after its header
    """
    with pytest.raises(ParserError, match=re.escape("no saturation states found at line 101")):
        _ = read_pure_liquids(liquids_section(*lines))


@pytest.mark.parametrize("blanks", [0, 1, 3], ids=["no-blank-line", "one-blank-line", "three-blank-lines"])
def test_read_pure_liquids_skips_blank_lines_after_column_header(blanks: int) -> None:
    """
    Ensure that `read_pure_liquids` reads every row, or `None`, whatever the blank lines after the header.

    @param blanks The number of blank lines between the column header and the first row
    """
    head = [*COLUMN_LINES[:2], *["\n"] * blanks]
    output = read_pure_liquids(liquids_section(*head, *ROW_LINES, *NOTE_LINES))
    assert_liquids_match(cast("list[PureLiquidSaturation]", output.get("pure_liquids_saturation_states")), LIQUIDS)
    assert read_pure_liquids(liquids_section(*head, NONE_LINE, *NOTE_LINES)) == {"pure_liquids_saturation_states": []}


@pytest.mark.parametrize("blanks", [0, 1], ids=["no-blank-line", "one-blank-line"])
def test_read_pure_liquids_of_cut_off_note(blanks: int) -> None:
    """
    Ensure that `read_pure_liquids` reads no phases, as for `None`, if the cut-off note follows the header.

    @param blanks The number of blank lines between the column header and the note
    """
    lines = [*COLUMN_LINES[:2], *["\n"] * blanks, *NOTE_LINES[1:]]
    assert read_pure_liquids(liquids_section(*lines)) == {"pure_liquids_saturation_states": []}


@pytest.mark.parametrize("row", range(len(ROW_LINES)))
def test_read_pure_liquids_rejects_short_row(row: int) -> None:
    """
    Ensure that `read_pure_liquids` raises a `ParserError` at the line of a row with too few values.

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
        _ = read_pure_liquids(liquids_section(*COLUMN_LINES, *lines, *NOTE_LINES))


def read_liquids_table(lines: list[str]) -> list[PureLiquidSaturation] | None:
    """
    Read the saturation states of pure liquids of an EQ3 output independently of the parser.

    An overflowed value is read as NaN.

    @param lines The lines of the output

    @return The saturation states, in the order printed, or `None` if the section is absent
    """
    header = header_text(LIQUIDS_HEADER).strip()
    start = next((i for i, line in enumerate(lines) if line.strip() == header), None)
    if start is None:
        return None
    liquids: list[PureLiquidSaturation] = []
    for line in lines[start + 4 :]:
        if not line.strip() or line.strip() == "None":
            break
        tokens = line.split()
        state = STATUSES.get(tokens[-1], SaturationState.UNDERSATURATED)
        if tokens[-1] in STATUSES:
            tokens = tokens[:-1]
        name, log_qk, affinity = tokens
        qk, affinity_value = (float("nan") if "*" in value else float(value) for value in (log_qk, affinity))
        liquids.append(PureLiquidSaturation(name=name, log_qk=qk, affinity=affinity_value, saturation_state=state))
    return liquids


@pytest.mark.parametrize("output", SUCCESSFUL_OUTPUTS)
def test_parse_eq3_reads_pure_liquids(output: str) -> None:
    """
    Ensure that `parse_eq3` reads the saturation states of pure liquids, and none if the table is `None`.

    @param output The path of the output file, relative to `DATA_DIR`
    """
    for parsed, lines in zip(parse_outputs(output), problem_lines(read_lines(output)), strict=True):
        expected = read_liquids_table(lines)
        if expected is None:
            assert parsed.pure_liquids_saturation_states is None
        else:
            assert_liquids_match(cast("list[PureLiquidSaturation]", parsed.pure_liquids_saturation_states), expected)
