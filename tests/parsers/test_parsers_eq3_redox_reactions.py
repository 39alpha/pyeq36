"""Test the aqueous redox reactions handler of the section-based EQ3 output parser, `eq36.parsers.parsers`."""

from __future__ import annotations

import re
from dataclasses import fields
from typing import cast

import numpy as np
import pytest

from eq36.parsers.exceptions import ParserError
from eq36.parsers.parsers import Header, RedoxReaction, Section, parse_eq3, read_redox_reactions
from tests.parsers.test_parsers_eq3 import DATA_DIR, MULTIPLE_PROBLEMS, header_text, outputs, read_lines

## The header of the aqueous redox reactions
REDOX_HEADER = "Aqueous Redox Reactions"

## The column header of the aqueous redox reactions, as `prtrdx` writes it (format 1000)
COLUMN_LINES = [
    "\n",
    "   Couple                           Eh, volts      pe-      log fO2   Ah, kcal\n",
    "\n",
]

## The row of the default redox state, as `prtrdx` writes it (format 1010)
DEFAULT_LINE = " DEFAULT                              0.666    9.7819E+00    -0.700    15.359\n"

## The default redox state in `DEFAULT_LINE`
DEFAULT = RedoxReaction("DEFAULT", np.float64(0.666), np.float64(9.7819), np.float64(-0.7), np.float64(15.359))

## Rows of redox couples, as `prtrdx` writes them (format 1020), including negative values
COUPLE_LINES = [
    " NO3-/NH3(aq)                         0.373    6.6486E+00   -29.230     8.599\n",
    " O2(aq)/H2O                           0.732    1.2377E+01    -0.734    16.885\n",
    " SO4--/HS-                           -0.215   -3.6342E+00   -72.511    -4.958\n",
]

## The redox couples in `COUPLE_LINES`
COUPLES = [
    RedoxReaction(("NO3-", "NH3(aq)"), np.float64(0.373), np.float64(6.6486), np.float64(-29.23), np.float64(8.599)),
    RedoxReaction(("O2(aq)", "H2O"), np.float64(0.732), np.float64(12.377), np.float64(-0.734), np.float64(16.885)),
    RedoxReaction(("SO4--", "HS-"), np.float64(-0.215), np.float64(-3.6342), np.float64(-72.511), np.float64(-4.958)),
]

## The note that follows the table (format 1030)
NOTE_LINES = ["\n", "    Couples required to satisfy the default redox constraint are not listed.\n", "\n"]


def redox_section(*lines: str) -> Section:
    """
    Build an aqueous redox reactions section, starting at index 100.

    @param lines The lines of the section after its header

    @return The section
    """
    return Section(Header(pattern=REDOX_HEADER), 100, [header_text(REDOX_HEADER), *lines], header_text=REDOX_HEADER)


def assert_reactions_match(reactions: list[RedoxReaction], expected: list[RedoxReaction]) -> None:
    """
    Assert that redox reactions match the expected reactions, in order, to a relative tolerance of `1e-12`.

    @param reactions The redox reactions
    @param expected  The expected redox reactions
    """
    assert [reaction.couple for reaction in reactions] == [reaction.couple for reaction in expected]
    for reaction, expected_reaction in zip(reactions, expected, strict=True):
        for field in fields(RedoxReaction)[1:]:
            value = getattr(reaction, field.name)
            assert isinstance(value, np.float64), (reaction.couple, field.name)
            assert value == pytest.approx(getattr(expected_reaction, field.name), rel=1e-12), (
                reaction.couple,
                field.name,
            )


@pytest.mark.parametrize("trailing", [NOTE_LINES, []], ids=["with-note", "at-section-end"])
@pytest.mark.parametrize(
    ("lines", "expected"),
    [([DEFAULT_LINE], [DEFAULT]), ([DEFAULT_LINE, *COUPLE_LINES], [DEFAULT, *COUPLES])],
    ids=["default-only", "with-couples"],
)
def test_read_redox_reactions(lines: list[str], expected: list[RedoxReaction], trailing: list[str]) -> None:
    """
    Ensure that `read_redox_reactions` reads the default redox state and each couple, in the order printed.

    The default is named `DEFAULT`, and each couple by the pair of its species.

    @param lines    The rows of the table
    @param expected The expected redox reactions
    @param trailing The lines that follow the table
    """
    output = read_redox_reactions(redox_section(*COLUMN_LINES, *lines, *trailing))
    assert list(output) == ["redox_reactions"]
    assert_reactions_match(cast("list[RedoxReaction]", output.get("redox_reactions")), expected)


@pytest.mark.parametrize(
    "lines",
    [[], COLUMN_LINES, [*COLUMN_LINES, "\n", "\n"]],
    ids=["header-only", "column-header-only", "blank-lines-only"],
)
def test_read_redox_reactions_without_table(lines: list[str]) -> None:
    """
    Ensure that `read_redox_reactions` raises a `ParserError` at the section's header if there are no rows.

    @param lines The lines of the section after its header
    """
    with pytest.raises(ParserError, match=re.escape("no table entries found at line 101")):
        _ = read_redox_reactions(redox_section(*lines))


@pytest.mark.parametrize("blanks", [0, 1, 3], ids=["no-blank-line", "one-blank-line", "three-blank-lines"])
def test_read_redox_reactions_skips_blank_lines_after_column_header(blanks: int) -> None:
    """
    Ensure that `read_redox_reactions` reads every row, whatever the number of blank lines after the column header.

    @param blanks The number of blank lines between the column header and the first row
    """
    lines = [*COLUMN_LINES[:2], *["\n"] * blanks, DEFAULT_LINE, *COUPLE_LINES, *NOTE_LINES]
    output = read_redox_reactions(redox_section(*lines))
    assert_reactions_match(cast("list[RedoxReaction]", output.get("redox_reactions")), [DEFAULT, *COUPLES])


@pytest.mark.parametrize("blanks", [0, 1], ids=["no-blank-line", "one-blank-line"])
def test_read_redox_reactions_of_note(blanks: int) -> None:
    """
    Ensure that `read_redox_reactions` reads no reactions if the note follows the column header.

    @param blanks The number of blank lines between the column header and the note
    """
    lines = [*COLUMN_LINES[:2], *["\n"] * blanks, *NOTE_LINES[1:]]
    assert read_redox_reactions(redox_section(*lines)) == {"redox_reactions": []}


@pytest.mark.parametrize("row", range(1 + len(COUPLE_LINES)))
def test_read_redox_reactions_rejects_short_row(row: int) -> None:
    """
    Ensure that `read_redox_reactions` raises a `ParserError` at the line of a row with too few values.

    @param row The index of the short row
    """
    lines = [DEFAULT_LINE, *COUPLE_LINES]
    lines[row] = lines[row].rsplit(maxsplit=1)[0] + "\n"
    with pytest.raises(ParserError, match=re.escape(f"expected 4 columns, got 3 at line {105 + row}")):
        _ = read_redox_reactions(redox_section(*COLUMN_LINES, *lines, *NOTE_LINES))


@pytest.mark.parametrize("name", ["NO3-NH3(aq)", "NO3-/NO2-/NH3(aq)"], ids=["no-separator", "two-separators"])
@pytest.mark.parametrize("row", range(1, 1 + len(COUPLE_LINES)))
def test_read_redox_reactions_rejects_unpaired_couple(row: int, name: str) -> None:
    """
    Ensure that `read_redox_reactions` raises a `ParserError` at the line of a couple that is not a pair of species.

    @param row  The index of the row of the couple
    @param name The name of the couple
    """
    lines = [DEFAULT_LINE, *COUPLE_LINES]
    lines[row] = f" {name:<35}" + lines[row][36:]
    message = f"redox couple {name!r} does not have exactly one '/' separator at line {105 + row}"
    with pytest.raises(ParserError, match=re.escape(message)):
        _ = read_redox_reactions(redox_section(*COLUMN_LINES, *lines, *NOTE_LINES))


def read_redox_table(lines: list[str]) -> list[RedoxReaction]:
    """
    Read the aqueous redox reactions of an EQ3 output independently of the parser.

    @param lines The lines of the output

    @return The redox reactions, in the order printed
    """
    start = next(i for i, line in enumerate(lines) if line.strip() == header_text(REDOX_HEADER).strip())
    reactions: list[RedoxReaction] = []
    for line in lines[start + 4 :]:
        if not line.strip():
            break
        name, *values = line.split()
        couple: str | tuple[str, str] = name
        if name != "DEFAULT":
            first, second = name.split("/")
            couple = (first, second)
        reactions.append(RedoxReaction(couple, *(np.float64(value) for value in values)))
    return reactions


@pytest.mark.parametrize("output", outputs((MULTIPLE_PROBLEMS, "multiple problems")))
def test_parse_eq3_reads_redox_reactions(output: str) -> None:
    """
    Ensure that `parse_eq3` reads the aqueous redox reactions of an EQ3 output, starting with the default.

    @param output The path of the output file, relative to `DATA_DIR`
    """
    parsed = cast("dict[str, object]", parse_eq3(DATA_DIR / output))
    reactions = cast("list[RedoxReaction]", parsed["redox_reactions"])
    assert reactions[0].couple == "DEFAULT"
    assert_reactions_match(reactions, read_redox_table(read_lines(output)))
