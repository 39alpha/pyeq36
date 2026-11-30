"""Test the unfixed reactions handler of the section-based EQ3 output parser, `eq36.parsers.parsers`."""

from __future__ import annotations

import math
import re
from typing import cast

import pytest
from msgspec.structs import fields

from eq36.parsers.exceptions import ParserError
from eq36.parsers.parsers import Header, Section, UnfixedReaction, read_unfixed_reactions
from tests.parsers.test_parsers_eq3 import SUCCESSFUL_OUTPUTS, header_text, parse_outputs, problem_lines, read_lines

## The header of the saturation states of the aqueous reactions not fixed at equilibrium
UNFIXED_HEADER = "Saturation States of Aqueous Reactions Not Fixed at Equilibrium"

## The column header of the unfixed reactions, as `prtsia` writes it (format 1010)
COLUMN_LINES = [
    "\n",
    "   Reaction                           Log Q/K    Affinity, kcal\n",
    "\n",
]

## Rows of unfixed reactions, as `prtsia` writes them (format 1020), with a negative zero, values that are not
## available and values that overflow `f10.5`
ROW_LINES = [
    " HS-/SO4--                           -82.36107   -106.52250\n",
    " Fe+++/Fe++                            7.64203      9.88390\n",
    " NO3-/NH3(aq)                         -0.00000     -0.00000\n",
    " O2(aq)/O2(g)                            N/A          N/A   \n",
    " NO2-/NH3(aq)                        **********   **********\n",
]

## The unfixed reactions in `ROW_LINES`
REACTIONS = [
    UnfixedReaction(species=("HS-", "SO4--"), log_qk=-82.36107, affinity=-106.5225),
    UnfixedReaction(species=("Fe+++", "Fe++"), log_qk=7.64203, affinity=9.8839),
    UnfixedReaction(species=("NO3-", "NH3(aq)"), log_qk=-0.0, affinity=-0.0),
    UnfixedReaction(species=("O2(aq)", "O2(g)"), log_qk=float("nan"), affinity=float("nan")),
    UnfixedReaction(species=("NO2-", "NH3(aq)"), log_qk=float("nan"), affinity=float("nan")),
]

## The row that replaces the table when no reactions are listed (format 1030)
NONE_LINE = " None\n"


def unfixed_section(*lines: str) -> Section:
    """
    Build a section of the unfixed reactions, starting at index 100.

    @param lines The lines of the section after its header

    @return The section
    """
    return Section(
        Header(pattern=UNFIXED_HEADER),
        100,
        [header_text(UNFIXED_HEADER), *lines],
        header_text=UNFIXED_HEADER,
        filename=None,
    )


def assert_reactions_match(reactions: list[UnfixedReaction], expected: list[UnfixedReaction]) -> None:
    """
    Assert that unfixed reactions match the expected reactions, in order, to a relative tolerance of `1e-12`.

    NaN matches NaN.

    @param reactions The unfixed reactions
    @param expected  The expected unfixed reactions
    """
    assert [reaction.species for reaction in reactions] == [reaction.species for reaction in expected]
    for reaction, expected_reaction in zip(reactions, expected, strict=True):
        for field in fields(UnfixedReaction)[1:]:
            value = getattr(reaction, field.name)
            assert type(value) is float, (reaction.species, field.name)
            assert value == pytest.approx(getattr(expected_reaction, field.name), rel=1e-12, nan_ok=True), (
                reaction.species,
                field.name,
            )


@pytest.mark.parametrize("trailing", [["\n"], []], ids=["followed-by-blank", "at-section-end"])
def test_read_unfixed_reactions(trailing: list[str]) -> None:
    """
    Ensure that `read_unfixed_reactions` reads each reaction, in the order printed, as a pair of species.

    Values that are not available or that overflow are read as NaN.

    @param trailing The lines that follow the table
    """
    output = read_unfixed_reactions(unfixed_section(*COLUMN_LINES, *ROW_LINES, *trailing))
    assert list(output) == ["unfixed_reactions"]
    reactions = cast("list[UnfixedReaction]", output.get("unfixed_reactions"))
    assert_reactions_match(reactions, REACTIONS)
    assert math.copysign(1.0, reactions[2].log_qk) == -1.0


@pytest.mark.parametrize("trailing", [["\n"], []], ids=["followed-by-blank", "at-section-end"])
def test_read_unfixed_reactions_of_none(trailing: list[str]) -> None:
    """
    Ensure that `read_unfixed_reactions` reads no reactions if the table is `None`.

    @param trailing The lines that follow the table
    """
    assert read_unfixed_reactions(unfixed_section(*COLUMN_LINES, NONE_LINE, *trailing)) == {"unfixed_reactions": []}


@pytest.mark.parametrize(
    "lines",
    [[], COLUMN_LINES[:2], COLUMN_LINES, [*COLUMN_LINES, "\n", "\n"]],
    ids=["header-only", "ends-at-column-header", "column-header-only", "blank-lines-only"],
)
def test_read_unfixed_reactions_without_table(lines: list[str]) -> None:
    """
    Ensure that `read_unfixed_reactions` raises a `ParserError` at the section's header if there are no rows.

    This includes a section that ends at, or in blank lines after, the column header.

    @param lines The lines of the section after its header
    """
    with pytest.raises(ParserError, match=re.escape("no table entries found at line 101")):
        _ = read_unfixed_reactions(unfixed_section(*lines))


@pytest.mark.parametrize("blanks", [0, 1, 3], ids=["no-blank-line", "one-blank-line", "three-blank-lines"])
def test_read_unfixed_reactions_skips_blank_lines_after_column_header(blanks: int) -> None:
    """
    Ensure that `read_unfixed_reactions` reads every row, or `None`, whatever the blank lines after the column header.

    @param blanks The number of blank lines between the column header and the first row
    """
    head = [*COLUMN_LINES[:2], *["\n"] * blanks]
    output = read_unfixed_reactions(unfixed_section(*head, *ROW_LINES, "\n"))
    assert_reactions_match(cast("list[UnfixedReaction]", output.get("unfixed_reactions")), REACTIONS)
    assert read_unfixed_reactions(unfixed_section(*head, NONE_LINE, "\n")) == {"unfixed_reactions": []}


@pytest.mark.parametrize("row", range(len(ROW_LINES)))
def test_read_unfixed_reactions_rejects_short_row(row: int) -> None:
    """
    Ensure that `read_unfixed_reactions` raises a `ParserError` at the line of a row with too few values.

    @param row The index of the short row
    """
    lines = [*ROW_LINES]
    lines[row] = lines[row].rsplit(maxsplit=1)[0] + "\n"
    with pytest.raises(ParserError, match=re.escape(f"expected 2 columns, got 1 at line {105 + row}")):
        _ = read_unfixed_reactions(unfixed_section(*COLUMN_LINES, *lines, "\n"))


@pytest.mark.parametrize("name", ["HS-SO4--", "HS-/S--/SO4--"], ids=["no-separator", "two-separators"])
@pytest.mark.parametrize("row", range(len(ROW_LINES)))
def test_read_unfixed_reactions_rejects_unpaired_species(row: int, name: str) -> None:
    """
    Ensure that `read_unfixed_reactions` raises a `ParserError` at the line of a reaction that is not a pair of species.

    @param row  The index of the row of the reaction
    @param name The name of the reaction
    """
    lines = [*ROW_LINES]
    lines[row] = f" {name:<35}" + lines[row][36:]
    message = f"reaction species {name!r} does not have exactly one '/' separator at line {105 + row}"
    with pytest.raises(ParserError, match=re.escape(message)):
        _ = read_unfixed_reactions(unfixed_section(*COLUMN_LINES, *lines, "\n"))


def read_unfixed_table(lines: list[str]) -> list[UnfixedReaction]:
    """
    Read the unfixed reactions of an EQ3 output independently of the parser, reading `N/A` as NaN.

    @param lines The lines of the output

    @return The unfixed reactions, in the order printed
    """
    start = next(i for i, line in enumerate(lines) if line.strip() == header_text(UNFIXED_HEADER).strip())
    reactions: list[UnfixedReaction] = []
    for line in lines[start + 4 :]:
        if not line.strip() or line.strip() == "None":
            break
        name, log_qk, affinity = line.split()
        first, second = name.split("/")
        qk, affinity_value = (float("nan") if value == "N/A" else float(value) for value in (log_qk, affinity))
        reactions.append(UnfixedReaction(species=(first, second), log_qk=qk, affinity=affinity_value))
    return reactions


@pytest.mark.parametrize("output", SUCCESSFUL_OUTPUTS)
def test_parse_eq3_reads_unfixed_reactions(output: str) -> None:
    """
    Ensure that `parse_eq3` reads the unfixed reactions of an EQ3 output, and none if the table is `None`.

    @param output The path of the output file, relative to `DATA_DIR`
    """
    for parsed, lines in zip(parse_outputs(output), problem_lines(read_lines(output)), strict=True):
        expected = read_unfixed_table(lines)
        assert_reactions_match(parsed.unfixed_reactions, expected)
