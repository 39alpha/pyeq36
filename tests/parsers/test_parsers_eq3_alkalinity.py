"""Test the alkalinity handlers of the section-based EQ3 output parser, `eq36.parsers.parsers`."""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import TYPE_CHECKING, cast

import pytest
from msgspec.structs import fields

from eq36.parsers.exceptions import ParserError
from eq36.parsers.parsers import (
    Alkalinity,
    Header,
    Section,
    read_extended_alkalinity,
    read_hco3_co3_oh_alkalinity,
    read_input_alkalinity,
)
from tests.parsers.common import header_text, problem_lines, read_lines
from tests.parsers.test_parsers_eq3 import SUCCESSFUL_OUTPUTS, parse_outputs

if TYPE_CHECKING:
    from collections.abc import Callable

    from eq36.parsers.parsers import Eq3Data


@dataclass(frozen=True)
class AlkalinitySection:
    """An alkalinity section of an EQ3 output."""

    ## The key of the alkalinity in the output
    key: str
    ## The text of the section's header
    header: str
    ## The handler of the section
    handler: Callable[[Section[Eq3Data]], Eq3Data]


SECTIONS = {
    section.key: section
    for section in [
        AlkalinitySection("hco3_co3_oh_alkalinity", "HCO3-CO3-OH Total Alkalinity", read_hco3_co3_oh_alkalinity),
        AlkalinitySection("extended_alkalinity", "Extended Total Alkalinity", read_extended_alkalinity),
        AlkalinitySection("input_alkalinity", "Input Total Alkalinity", read_input_alkalinity),
    ]
}

## The lines of an alkalinity table when the density is known, as `prtalk` writes them (format 1030)
DENSITY_LINES = [
    "                 2.00357E-13 eq/kg.H2O\n",
    "                 1.95294E-13 eq/L\n",
    "                 9.32121E-09 mg/kg.sol CaCO3\n",
    "                 1.13644E-08 mg/kg.sol HCO3-\n",
    "                 9.76472E-09 mg/L CaCO3\n",
    "                 1.19051E-08 mg/L HCO3-\n",
]

## The alkalinity in `DENSITY_LINES`
DENSITY_ALKALINITY = Alkalinity(
    eq_per_kg_h2o=2.00357e-13,
    eq_per_l=1.95294e-13,
    mg_per_kg_sol_caco3=9.32121e-09,
    mg_per_kg_sol_hco3=1.13644e-08,
    mg_per_l_caco3=9.76472e-09,
    mg_per_l_hco3=1.19051e-08,
)

## The lines of an alkalinity table when the density is unknown (format 1040), in the fixed-point form of `1pg12.5`
NO_DENSITY_LINES = [
    "                 2.32000E-03 eq/kg.H2O\n",
    "                  112.13     mg/kg.sol CaCO3\n",
    "                  136.70     mg/kg.sol HCO3-\n",
]

## The alkalinity in `NO_DENSITY_LINES`, without the volumetric measures
NO_DENSITY_ALKALINITY = Alkalinity(
    eq_per_kg_h2o=2.32e-3,
    eq_per_l=None,
    mg_per_kg_sol_caco3=112.13,
    mg_per_kg_sol_hco3=136.70,
    mg_per_l_caco3=None,
    mg_per_l_hco3=None,
)

## The lines of an alkalinity table with negative values
NEGATIVE_LINES = [
    "                -1.50000E-04 eq/kg.H2O\n",
    "                -7.50615     mg/kg.sol CaCO3\n",
    "                -9.15150     mg/kg.sol HCO3-\n",
]

## The alkalinity in `NEGATIVE_LINES`
NEGATIVE_ALKALINITY = Alkalinity(
    eq_per_kg_h2o=(-1.5e-4),
    eq_per_l=None,
    mg_per_kg_sol_caco3=(-7.50615),
    mg_per_kg_sol_hco3=(-9.15150),
    mg_per_l_caco3=None,
    mg_per_l_hco3=None,
)

## The line that replaces the table when the coefficients to compute an alkalinity are not available
UNAVAILABLE = "      Coefficients to compute this alkalinity are not available.\n"


def alkalinity_section(section: AlkalinitySection, *lines: str) -> Section[Eq3Data]:
    """
    Build an alkalinity section, starting at index 100, as `prtalk` writes it.

    @param section The alkalinity section
    @param lines   The lines of the table

    @return The section
    """
    return Section(
        Header(pattern=section.header),
        100,
        [header_text(section.header), "\n", *lines, "\n", "\n"],
        header_text=section.header,
        filename=None,
    )


def assert_alkalinity_matches(alkalinity: Alkalinity, expected: Alkalinity) -> None:
    """
    Assert that an alkalinity matches the expected alkalinity, comparing values to a relative tolerance of `1e-12`.

    @param alkalinity The alkalinity
    @param expected   The expected alkalinity
    """
    for field in fields(Alkalinity):
        value, expected_value = getattr(alkalinity, field.name), getattr(expected, field.name)
        if expected_value is None:
            assert value is None, field.name
        else:
            assert type(value) is float, field.name
            assert value == pytest.approx(expected_value, rel=1e-12), field.name


@pytest.mark.parametrize(
    ("lines", "expected"),
    [
        (DENSITY_LINES, DENSITY_ALKALINITY),
        (NO_DENSITY_LINES, NO_DENSITY_ALKALINITY),
        (NEGATIVE_LINES, NEGATIVE_ALKALINITY),
    ],
    ids=["density", "no-density", "negative"],
)
@pytest.mark.parametrize("key", list(SECTIONS))
def test_read_alkalinity(key: str, lines: list[str], expected: Alkalinity) -> None:
    """
    Ensure that each alkalinity handler reads the alkalinity in each unit printed.

    The volumetric measures (eq/L and mg/L) are only printed when the density is known, and are otherwise `None`.
    Values may be in the exponential or fixed-point form of `1pg12.5`, and may be negative.

    @param key      The key of the alkalinity
    @param lines    The lines of the table
    @param expected The expected alkalinity
    """
    section = SECTIONS[key]
    output = cast("dict[str, object]", section.handler(alkalinity_section(section, *lines)))
    assert list(output) == [key]
    assert_alkalinity_matches(cast("Alkalinity", output[key]), expected)


@pytest.mark.parametrize("lines", [DENSITY_LINES, NO_DENSITY_LINES], ids=["density", "no-density"])
@pytest.mark.parametrize("key", list(SECTIONS))
def test_read_alkalinity_at_section_end(key: str, lines: list[str]) -> None:
    """
    Ensure that each alkalinity handler reads a table that ends the section, with no blank line after it.

    @param key   The key of the alkalinity
    @param lines The lines of the table
    """
    section = SECTIONS[key]
    output = cast(
        "dict[str, object]",
        section.handler(
            Section(
                Header(pattern=section.header),
                100,
                [header_text(section.header), "\n", *lines],
                header_text=section.header,
                filename=None,
            )
        ),
    )
    assert list(output) == [key]


@pytest.mark.parametrize("at_end", [False, True], ids=["followed-by-blanks", "at-section-end"])
@pytest.mark.parametrize("key", ["hco3_co3_oh_alkalinity", "extended_alkalinity"])
def test_read_alkalinity_without_coefficients(key: str, at_end: bool) -> None:
    """
    Ensure that an alkalinity handler reads nothing if the coefficients to compute the alkalinity are not available.

    @param key    The key of the alkalinity
    @param at_end Whether the line ends the section
    """
    section = SECTIONS[key]
    if at_end:
        alkalinity = Section(
            Header(pattern=section.header),
            100,
            [header_text(section.header), "\n", UNAVAILABLE],
            header_text=section.header,
            filename=None,
        )
    else:
        alkalinity = alkalinity_section(section, UNAVAILABLE)
    assert section.handler(alkalinity) == {}


@pytest.mark.parametrize("blanks", [0, 1, 3], ids=["header-only", "one-blank", "three-blanks"])
@pytest.mark.parametrize("key", list(SECTIONS))
def test_read_alkalinity_of_empty_section(key: str, blanks: int) -> None:
    """
    Ensure that each alkalinity handler raises a `ParserError`, located at the section's header, if it has no table.

    @param key    The key of the alkalinity
    @param blanks The number of blank lines after the header
    """
    section = SECTIONS[key]
    empty = Section(
        Header(pattern=section.header),
        100,
        [header_text(section.header), *["\n"] * blanks],
        header_text=section.header,
        filename=None,
    )
    with pytest.raises(ParserError, match=re.escape("no information in alkalinity section at line 101")):
        _ = section.handler(empty)


@pytest.mark.parametrize(
    "lines",
    [
        DENSITY_LINES[:1],
        NO_DENSITY_LINES[:2],
        DENSITY_LINES[:4],
        DENSITY_LINES[:5],
        [*DENSITY_LINES, DENSITY_LINES[0]],
    ],
    ids=["1", "2", "4", "5", "7"],
)
@pytest.mark.parametrize("key", list(SECTIONS))
def test_read_alkalinity_rejects_entry_count(key: str, lines: list[str]) -> None:
    """
    Ensure that each alkalinity handler raises a `ParserError` at the table's first line unless it has 3 or 6 lines.

    @param key   The key of the alkalinity
    @param lines The lines of the table
    """
    section = SECTIONS[key]
    message = f"expected 3 or 6 entries in alkalinity section; got {len(lines)} at line 103"
    with pytest.raises(ParserError, match=re.escape(message)):
        _ = section.handler(alkalinity_section(section, *lines))


@pytest.mark.parametrize(
    ("lines", "row"),
    [(DENSITY_LINES, row) for row in range(6)] + [(NO_DENSITY_LINES, row) for row in range(3)],
    ids=[f"density-{row}" for row in range(6)] + [f"no-density-{row}" for row in range(3)],
)
@pytest.mark.parametrize("key", list(SECTIONS))
def test_read_alkalinity_rejects_unit(key: str, lines: list[str], row: int) -> None:
    """
    Ensure that each alkalinity handler raises a `ParserError`, located at the line, for a value in the wrong unit.

    @param key   The key of the alkalinity
    @param lines The lines of the table
    @param row   The index of the line with the wrong unit
    """
    section = SECTIONS[key]
    expected = lines[row].split(maxsplit=1)[1].strip()
    bad = [*lines]
    bad[row] = lines[row].replace(expected, "mg/kg.H2O")
    message = f"expected value with units {expected!r}; got 'mg/kg.H2O' at line {103 + row}"
    with pytest.raises(ParserError, match=re.escape(message)):
        _ = section.handler(alkalinity_section(section, *bad))


@pytest.mark.parametrize("key", list(SECTIONS))
def test_read_alkalinity_rejects_reordered_units(key: str) -> None:
    """
    Ensure that each alkalinity handler raises a `ParserError` if the units are not in the order `prtalk` writes them.

    @param key The key of the alkalinity
    """
    section = SECTIONS[key]
    lines = [NO_DENSITY_LINES[0], NO_DENSITY_LINES[2], NO_DENSITY_LINES[1]]
    message = "expected value with units 'mg/kg.sol CaCO3'; got 'mg/kg.sol HCO3-' at line 104"
    with pytest.raises(ParserError, match=re.escape(message)):
        _ = section.handler(alkalinity_section(section, *lines))


## The units of an alkalinity, as printed, by the field of `Alkalinity` holding them
UNITS = {
    "eq/kg.H2O": "eq_per_kg_h2o",
    "eq/L": "eq_per_l",
    "mg/kg.sol CaCO3": "mg_per_kg_sol_caco3",
    "mg/kg.sol HCO3-": "mg_per_kg_sol_hco3",
    "mg/L CaCO3": "mg_per_l_caco3",
    "mg/L HCO3-": "mg_per_l_hco3",
}


def read_alkalinity_table(lines: list[str], section: AlkalinitySection) -> Alkalinity | None:
    """
    Read an alkalinity section of an EQ3 output independently of the parser.

    @param lines   The lines of the output
    @param section The alkalinity section

    @return The alkalinity, or `None` if the section is absent or has no values
    """
    header = header_text(section.header).strip()
    start = next((i for i, line in enumerate(lines) if line.strip() == header), None)
    if start is None:
        return None
    values: dict[str, float | None] = dict.fromkeys(UNITS.values())
    for line in lines[start + 2 :]:
        if not line.strip():
            break
        value, unit = line.split(maxsplit=1)
        if unit.strip() in UNITS:
            values[UNITS[unit.strip()]] = float(value)
    eq_per_kg_h2o, mg_per_kg_sol_caco3, mg_per_kg_sol_hco3 = (
        values["eq_per_kg_h2o"],
        values["mg_per_kg_sol_caco3"],
        values["mg_per_kg_sol_hco3"],
    )
    if eq_per_kg_h2o is None or mg_per_kg_sol_caco3 is None or mg_per_kg_sol_hco3 is None:
        return None
    return Alkalinity(
        eq_per_kg_h2o=eq_per_kg_h2o,
        eq_per_l=values["eq_per_l"],
        mg_per_kg_sol_caco3=mg_per_kg_sol_caco3,
        mg_per_kg_sol_hco3=mg_per_kg_sol_hco3,
        mg_per_l_caco3=values["mg_per_l_caco3"],
        mg_per_l_hco3=values["mg_per_l_hco3"],
    )


@pytest.mark.parametrize("key", list(SECTIONS))
@pytest.mark.parametrize("output", SUCCESSFUL_OUTPUTS)
def test_parse_eq3_reads_alkalinity(output: str, key: str) -> None:
    """
    Ensure that `parse_eq3` reads each alkalinity of an EQ3 output, and nothing for an alkalinity that is not printed.

    @param output The path of the output file, relative to `DATA_DIR`
    @param key    The key of the alkalinity
    """
    for parsed, lines in zip(parse_outputs(output), problem_lines(read_lines(output)), strict=True):
        expected = read_alkalinity_table(lines, SECTIONS[key])
        if expected is None:
            assert getattr(parsed, key) is None
        else:
            assert_alkalinity_matches(cast("Alkalinity", getattr(parsed, key)), expected)
