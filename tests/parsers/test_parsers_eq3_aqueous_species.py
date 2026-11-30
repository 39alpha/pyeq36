"""Test the aqueous species handler of the section-based EQ3 output parser, `eq36.parsers.parsers`."""

from __future__ import annotations

import re
from typing import cast

import pytest
from msgspec.structs import fields

from eq36.parsers.exceptions import ParserError
from eq36.parsers.parsers import AqueousSpecies, Header, Section, read_aqueous_species
from tests.parsers.test_parsers_eq3 import SUCCESSFUL_OUTPUTS, header_text, parse_outputs, problem_lines, read_lines

## The header of the distribution of aqueous species
SPECIES_HEADER = "Distribution of Aqueous Solute Species"

## The column header of the distribution of aqueous species, as `prtaqs` writes it (format 1010)
COLUMN_LINES = [
    "\n",
    "    Species                  Molality    Log Molality   Log Gamma  Log Activity\n",
    "\n",
]

## Rows of the distribution of aqueous species, as `prtaqs` writes them (format 1020), in order of decreasing
## molality, with three-digit exponents and the sentinel row of `O2(g)`
ROW_LINES = [
    " Na+                        5.6662E-03      -2.2467      -0.0390      -2.2857\n",
    " B(OH)3(aq)                 4.4326E-02      -1.3533       0.0000      -1.3533\n",
    " S4-2                       4.4612-262    -261.3505      -0.2320    -261.5826\n",
    " S5-2                       7.4327-320    -319.1289      -0.2320    -319.3609\n",
    " O2(g)                      0.0000E+00  -99999.0000       0.0000      -3.0000\n",
]

## The species in `ROW_LINES`
SPECIES = [
    AqueousSpecies(name="Na+", molality=5.6662e-03, log_molality=-2.2467, log_gamma=-0.0390, log_activity=-2.2857),
    AqueousSpecies(name="B(OH)3(aq)", molality=4.4326e-02, log_molality=-1.3533, log_gamma=0.0, log_activity=-1.3533),
    AqueousSpecies(
        name="S4-2", molality=4.4612e-262, log_molality=-261.3505, log_gamma=-0.2320, log_activity=-261.5826
    ),
    AqueousSpecies(
        name="S5-2", molality=7.4327e-320, log_molality=-319.1289, log_gamma=-0.2320, log_activity=-319.3609
    ),
    AqueousSpecies(name="O2(g)", molality=0.0, log_molality=-99999.0, log_gamma=0.0, log_activity=-3.0),
]

## The note that follows the table when species are cut off (format 1030)
CUT_OFF_LINES = ["\n", "    Species with molalities less than  1.000-100 are not listed.\n", "\n"]


def species_section(*lines: str) -> Section:
    """
    Build a distribution of aqueous species section, starting at index 100.

    @param lines The lines of the section after its header

    @return The section
    """
    return Section(
        Header(pattern=SPECIES_HEADER),
        100,
        [header_text(SPECIES_HEADER), *lines],
        header_text=SPECIES_HEADER,
        filename=None,
    )


def assert_species_match(species: list[AqueousSpecies], expected: list[AqueousSpecies]) -> None:
    """
    Assert that aqueous species match the expected species, in order, to a relative tolerance of `1e-12`.

    @param species  The aqueous species
    @param expected The expected aqueous species
    """
    assert [entry.name for entry in species] == [entry.name for entry in expected]
    for entry, expected_entry in zip(species, expected, strict=True):
        for field in fields(AqueousSpecies)[1:]:
            value = getattr(entry, field.name)
            assert type(value) is float, (entry.name, field.name)
            assert value == pytest.approx(getattr(expected_entry, field.name), rel=1e-12), (entry.name, field.name)


@pytest.mark.parametrize(
    "trailing",
    [CUT_OFF_LINES, ["\n"], []],
    ids=["cut-off", "all-listed", "at-section-end"],
)
def test_read_aqueous_species(trailing: list[str]) -> None:
    """
    Ensure that `read_aqueous_species` reads each species, in the order printed, however the table ends.

    The table is followed by a note if species are cut off, by a blank line if all are listed, and by nothing if none
    are cut off despite a cut-off. Values may have three-digit exponents, and the sentinel row of `O2(g)` is kept.

    @param trailing The lines that follow the table
    """
    output = read_aqueous_species(species_section(*COLUMN_LINES, *ROW_LINES, *trailing))
    assert list(output) == ["aqueous_species"]
    assert_species_match(cast("list[AqueousSpecies]", output.get("aqueous_species")), SPECIES)


def test_read_aqueous_species_keeps_repeated_names() -> None:
    """Ensure that `read_aqueous_species` keeps every row, in order, even if a species is listed twice."""
    output = read_aqueous_species(species_section(*COLUMN_LINES, ROW_LINES[0], ROW_LINES[1], ROW_LINES[0], "\n"))
    species = cast("list[AqueousSpecies]", output.get("aqueous_species"))
    assert_species_match(species, [SPECIES[0], SPECIES[1], SPECIES[0]])


@pytest.mark.parametrize(
    "lines",
    [[], COLUMN_LINES, [*COLUMN_LINES, "\n", "\n"]],
    ids=["header-only", "column-header-only", "blank-lines-only"],
)
def test_read_aqueous_species_without_table(lines: list[str]) -> None:
    """
    Ensure that `read_aqueous_species` raises a `ParserError` at the section's header if there are no rows.

    @param lines The lines of the section after its header
    """
    with pytest.raises(ParserError, match=re.escape("no table entries found at line 101")):
        _ = read_aqueous_species(species_section(*lines))


@pytest.mark.parametrize("blanks", [0, 1, 3], ids=["no-blank-line", "one-blank-line", "three-blank-lines"])
def test_read_aqueous_species_skips_blank_lines_after_column_header(blanks: int) -> None:
    """
    Ensure that `read_aqueous_species` reads every row, whatever the number of blank lines after the column header.

    @param blanks The number of blank lines between the column header and the first row
    """
    lines = [*COLUMN_LINES[:2], *["\n"] * blanks, *ROW_LINES, *CUT_OFF_LINES]
    output = read_aqueous_species(species_section(*lines))
    assert_species_match(cast("list[AqueousSpecies]", output.get("aqueous_species")), SPECIES)


@pytest.mark.parametrize("blanks", [0, 1], ids=["no-blank-line", "one-blank-line"])
def test_read_aqueous_species_of_cut_off_note(blanks: int) -> None:
    """
    Ensure that `read_aqueous_species` reads no species if the cut-off note follows the column header.

    `prtaqs` writes the note without any rows if every species is below the cut-off.

    @param blanks The number of blank lines between the column header and the note
    """
    lines = [*COLUMN_LINES[:2], *["\n"] * blanks, *CUT_OFF_LINES[1:]]
    assert read_aqueous_species(species_section(*lines)) == {"aqueous_species": []}


@pytest.mark.parametrize("row", range(len(ROW_LINES)))
def test_read_aqueous_species_rejects_short_row(row: int) -> None:
    """
    Ensure that `read_aqueous_species` raises a `ParserError` at the line of a row with too few values.

    @param row The index of the short row
    """
    lines = [*ROW_LINES]
    lines[row] = lines[row].rsplit(maxsplit=1)[0] + "\n"
    with pytest.raises(ParserError, match=re.escape(f"expected 4 columns, got 3 at line {105 + row}")):
        _ = read_aqueous_species(species_section(*COLUMN_LINES, *lines, *CUT_OFF_LINES))


## A three-digit exponent written without the `E`, as `1pe11.4` writes it
FORTRAN_EXPONENT = re.compile(r"(?<=\d)([-+]\d{3})$")


def read_species_table(lines: list[str]) -> list[AqueousSpecies]:
    """
    Read the distribution of aqueous species of an EQ3 output independently of the parser.

    @param lines The lines of the output

    @return The aqueous species, in the order printed
    """
    start = next(i for i, line in enumerate(lines) if line.strip() == header_text(SPECIES_HEADER).strip())
    species: list[AqueousSpecies] = []
    for line in lines[start + 4 :]:
        if not line.strip():
            break
        name, *values = line.split()
        molality, log_molality, log_gamma, log_activity = (
            float(FORTRAN_EXPONENT.sub(r"E\1", value)) for value in values
        )
        species.append(
            AqueousSpecies(
                name=name,
                molality=molality,
                log_molality=log_molality,
                log_gamma=log_gamma,
                log_activity=log_activity,
            )
        )
    return species


@pytest.mark.parametrize("output", SUCCESSFUL_OUTPUTS)
def test_parse_eq3_reads_aqueous_species(output: str) -> None:
    """
    Ensure that `parse_eq3` reads the distribution of aqueous species of an EQ3 output.

    @param output The path of the output file, relative to `DATA_DIR`
    """
    for parsed, lines in zip(parse_outputs(output), problem_lines(read_lines(output)), strict=True):
        expected = read_species_table(lines)
        assert_species_match(parsed.aqueous_species, expected)
