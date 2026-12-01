"""Test the mean ionic properties handlers of the section-based EQ3 output parser, `eq36.parsers.parsers`."""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import TYPE_CHECKING, cast

import pytest
from msgspec.structs import fields

from eq36.parsers.exceptions import ParserError
from eq36.parsers.parsers import (
    Header,
    IonicProperty,
    Section,
    read_mean_ionic_properties,
    read_stoichiometric_ionic_props,
)
from tests.parsers.common import header_text, problem_lines, read_lines
from tests.parsers.test_parsers_eq3 import SUCCESSFUL_OUTPUTS, parse_outputs

if TYPE_CHECKING:
    from collections.abc import Callable

    from eq36.parsers.parsers import Eq3Data


@dataclass(frozen=True)
class MeanIonicSection:
    """A mean ionic properties section of an EQ3 output."""

    ## The key of the properties in the output
    key: str
    ## The text of the section's header
    header: str
    ## The handler of the section
    handler: Callable[[Section[Eq3Data]], Eq3Data]
    ## The note that follows the table, as `prtmip` writes it (format 1030 or 1110)
    note: list[str]


SECTIONS = {
    section.key: section
    for section in [
        MeanIonicSection(
            "stoichiometric_mean_ionic_props",
            "Stoichiometric Mean Ionic Properties",
            read_stoichiometric_ionic_props,
            [
                "\n",
                "   The stoichiometric mean molalities and activity coefficients given\n",
                "   above are consistent with the sensible composition of the\n",
                "   aqueous solution.\n",
            ],
        ),
        MeanIonicSection(
            "mean_ionic_props",
            "Mean Ionic Properties",
            read_mean_ionic_properties,
            [
                "\n",
                "   The mean molalities and activity coefficients given above are\n",
                "   consistent with the speciation in the model employed.\n",
                "\n",
            ],
        ),
    ]
}

## The column header of a mean ionic properties table, as `prtmip` writes it (format 1010)
COLUMN_LINES = [
    "\n",
    "   Species                  Log a(+/-)  Log m(+/-)  Log gamma(+/-)  gamma(+/-)\n",
    "\n",
]

## Rows of a mean ionic properties table, as `prtmip` writes them (format 1020), in basis order, with a three-digit
## exponent
ROW_LINES = [
    " Ca++/Cl-                      0.5050      0.3864       0.1186      1.3139E+00\n",
    " Ca++/OH-                     -4.2836     -1.7195      -2.5641      2.7282E-03\n",
    " Na+/Cl-                     -10.0342    -10.0000      -0.0342      9.2428E-01\n",
    " H+/SO4--                   -125.1187   -1.8668    -123.2519      5.5992-124\n",
]

## The properties in `ROW_LINES`
PROPERTIES = [
    IonicProperty(species=("Ca++", "Cl-"), log_activity=0.5050, log_molality=0.3864, log_gamma=0.1186, gamma=1.3139),
    IonicProperty(
        species=("Ca++", "OH-"), log_activity=-4.2836, log_molality=-1.7195, log_gamma=-2.5641, gamma=2.7282e-03
    ),
    IonicProperty(
        species=("Na+", "Cl-"), log_activity=-10.0342, log_molality=-10.0, log_gamma=-0.0342, gamma=9.2428e-01
    ),
    IonicProperty(
        species=("H+", "SO4--"), log_activity=-125.1187, log_molality=-1.8668, log_gamma=-123.2519, gamma=5.5992e-124
    ),
]


def mean_ionic_section(section: MeanIonicSection, *lines: str) -> Section[Eq3Data]:
    """
    Build a mean ionic properties section, starting at index 100.

    @param section The mean ionic properties section
    @param lines   The lines of the section after its header

    @return The section
    """
    return Section(
        Header(pattern=section.header),
        100,
        [header_text(section.header), *lines],
        header_text=section.header,
        filename=None,
    )


def assert_properties_match(properties: list[IonicProperty], expected: list[IonicProperty]) -> None:
    """
    Assert that ionic properties match the expected properties, in order, to a relative tolerance of `1e-12`.

    @param properties The ionic properties
    @param expected   The expected ionic properties
    """
    assert [entry.species for entry in properties] == [entry.species for entry in expected]
    for entry, expected_entry in zip(properties, expected, strict=True):
        for field in fields(IonicProperty)[1:]:
            value = getattr(entry, field.name)
            assert type(value) is float, (entry.species, field.name)
            assert value == pytest.approx(getattr(expected_entry, field.name), rel=1e-12), (entry.species, field.name)


@pytest.mark.parametrize("with_note", [True, False], ids=["with-note", "at-section-end"])
@pytest.mark.parametrize("key", list(SECTIONS))
def test_read_mean_ionic_properties(key: str, with_note: bool) -> None:
    """
    Ensure that each mean ionic properties handler reads each cation/anion pair, in the order printed.

    @param key       The key of the properties
    @param with_note Whether the table is followed by its note
    """
    section = SECTIONS[key]
    trailing = section.note if with_note else []
    output = cast(
        "dict[str, object]", section.handler(mean_ionic_section(section, *COLUMN_LINES, *ROW_LINES, *trailing))
    )
    assert list(output) == [key]
    assert_properties_match(cast("list[IonicProperty]", output[key]), PROPERTIES)


@pytest.mark.parametrize(
    "lines",
    [[], COLUMN_LINES, [*COLUMN_LINES, "\n", "\n"]],
    ids=["header-only", "column-header-only", "blank-lines-only"],
)
@pytest.mark.parametrize("key", list(SECTIONS))
def test_read_mean_ionic_properties_without_table(key: str, lines: list[str]) -> None:
    """
    Ensure that each mean ionic properties handler raises a `ParserError` at the header if there are no rows.

    @param key   The key of the properties
    @param lines The lines of the section after its header
    """
    section = SECTIONS[key]
    with pytest.raises(ParserError, match=re.escape("no table entries found at line 101")):
        _ = section.handler(mean_ionic_section(section, *lines))


@pytest.mark.parametrize("blanks", [0, 1, 3], ids=["no-blank-line", "one-blank-line", "three-blank-lines"])
@pytest.mark.parametrize("key", list(SECTIONS))
def test_read_mean_ionic_properties_skips_blank_lines_after_column_header(key: str, blanks: int) -> None:
    """
    Ensure that each mean ionic properties handler reads every row, whatever the blank lines after the column header.

    @param key    The key of the properties
    @param blanks The number of blank lines between the column header and the first row
    """
    section = SECTIONS[key]
    lines = [*COLUMN_LINES[:2], *["\n"] * blanks, *ROW_LINES, *section.note]
    output = cast("dict[str, object]", section.handler(mean_ionic_section(section, *lines)))
    assert_properties_match(cast("list[IonicProperty]", output[key]), PROPERTIES)


@pytest.mark.parametrize("blanks", [0, 1], ids=["no-blank-line", "one-blank-line"])
@pytest.mark.parametrize("key", list(SECTIONS))
def test_read_mean_ionic_properties_of_note(key: str, blanks: int) -> None:
    """
    Ensure that each mean ionic properties handler reads no pairs if its note follows the column header.

    `prtmip` writes the note without any rows if there is no cation/anion pair.

    @param key    The key of the properties
    @param blanks The number of blank lines between the column header and the note
    """
    section = SECTIONS[key]
    lines = [*COLUMN_LINES[:2], *["\n"] * blanks, *section.note[1:]]
    assert section.handler(mean_ionic_section(section, *lines)) == {key: []}


@pytest.mark.parametrize("row", range(len(ROW_LINES)))
@pytest.mark.parametrize("key", list(SECTIONS))
def test_read_mean_ionic_properties_rejects_short_row(key: str, row: int) -> None:
    """
    Ensure that each mean ionic properties handler raises a `ParserError` at the line of a row with too few values.

    @param key The key of the properties
    @param row The index of the short row
    """
    section = SECTIONS[key]
    lines = [*ROW_LINES]
    lines[row] = lines[row].rsplit(maxsplit=1)[0] + "\n"
    with pytest.raises(ParserError, match=re.escape(f"expected 4 columns, got 3 at line {105 + row}")):
        _ = section.handler(mean_ionic_section(section, *COLUMN_LINES, *lines, *section.note))


@pytest.mark.parametrize("name", ["Ca++Cl-", "Ca++/Cl-/OH-"], ids=["no-separator", "two-separators"])
@pytest.mark.parametrize("row", range(len(ROW_LINES)))
@pytest.mark.parametrize("key", list(SECTIONS))
def test_read_mean_ionic_properties_rejects_unpaired_name(key: str, row: int, name: str) -> None:
    """
    Ensure that each mean ionic properties handler raises a `ParserError` at the line of a name that is not a pair.

    @param key  The key of the properties
    @param row  The index of the row with the name
    @param name The name
    """
    section = SECTIONS[key]
    lines = [*ROW_LINES]
    lines[row] = f" {name:<27}" + lines[row][28:]
    message = f"species {name!r} pair does not have exactly one '/' separator at line {105 + row}"
    with pytest.raises(ParserError, match=re.escape(message)):
        _ = section.handler(mean_ionic_section(section, *COLUMN_LINES, *lines, *section.note))


## A three-digit exponent written without the `E`, as `1pe11.4` writes it
FORTRAN_EXPONENT = re.compile(r"(?<=\d)([-+]\d{3})$")


def read_properties_table(lines: list[str], section: MeanIonicSection) -> list[IonicProperty] | None:
    """
    Read a mean ionic properties table of an EQ3 output independently of the parser.

    @param lines   The lines of the output
    @param section The mean ionic properties section

    @return The ionic properties, in the order printed, or `None` if the section is absent
    """
    start = next((i for i, line in enumerate(lines) if line.strip() == header_text(section.header).strip()), None)
    if start is None:
        return None
    properties: list[IonicProperty] = []
    for line in lines[start + 4 :]:
        if not line.strip():
            break
        name, *values = line.split()
        cation, anion = name.split("/")
        log_activity, log_molality, log_gamma, gamma = (float(FORTRAN_EXPONENT.sub(r"E\1", value)) for value in values)
        properties.append(
            IonicProperty(
                species=(cation, anion),
                log_activity=log_activity,
                log_molality=log_molality,
                log_gamma=log_gamma,
                gamma=gamma,
            )
        )
    return properties


@pytest.mark.parametrize("key", list(SECTIONS))
@pytest.mark.parametrize("output", SUCCESSFUL_OUTPUTS)
def test_parse_eq3_reads_mean_ionic_properties(output: str, key: str) -> None:
    """
    Ensure that `parse_eq3` reads each mean ionic properties table of an EQ3 output, and nothing if it is not printed.

    @param output The path of the output file, relative to `DATA_DIR`
    @param key    The key of the properties
    """
    for parsed, lines in zip(parse_outputs(output), problem_lines(read_lines(output)), strict=True):
        expected = read_properties_table(lines, SECTIONS[key])
        if expected is None:
            assert getattr(parsed, key) is None
        else:
            assert_properties_match(cast("list[IonicProperty]", getattr(parsed, key)), expected)
