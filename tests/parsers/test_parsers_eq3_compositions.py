"""
Test the composition handlers of the section-based EQ3 output parser.

The handlers are in `eq36.outputs.common` and `eq36.outputs.eq3`.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import TYPE_CHECKING, cast

import pytest

from eq36.outputs.common import read_elemental_composition, read_elements_table, read_numerical_composition
from eq36.outputs.eq3 import Eq3Data, read_eq3_sensible_composition
from eq36.outputs.exceptions import ParserError
from eq36.outputs.models import Element
from tests.parsers.common import (
    AQUEOUS_LINES,
    COMPOSITION_HEADERS,
    DENSITY_LINES,
    FRACTION_LINES,
    OXYGEN_LINES,
    TRAILING_LINES,
    VOLUME_LINES,
    assert_elements_match,
    make_section,
    problem_lines,
    read_composition_table,
    read_lines,
)

if TYPE_CHECKING:
    from collections.abc import Callable

    from eq36.outputs.sections import Section
from tests.parsers.test_parsers_eq3 import SUCCESSFUL_OUTPUTS, parse_outputs


@dataclass(frozen=True)
class Composition:
    """A composition section of an EQ3 output, i.e. elemental, numerical or sensible."""

    ## The key of the composition in the output
    key: str
    ## The text of the section's header
    header: str
    ## The label of the first column of the table
    label: str
    ## The handler of the section
    handler: Callable[[Section[Eq3Data]], Eq3Data]
    ## The names of the rows in the example tables
    names: tuple[str, str, str]


COMPOSITIONS = {
    composition.key: composition
    for composition in [
        Composition(
            "elemental_composition",
            COMPOSITION_HEADERS["elemental_composition"],
            "Element",
            read_elemental_composition,
            ("O", "Cl", "Fe"),
        ),
        Composition(
            "numerical_composition",
            COMPOSITION_HEADERS["numerical_composition"],
            "Species",
            read_numerical_composition,
            ("H2O", "Cl-", "Fe+++"),
        ),
        Composition(
            "sensible_composition",
            COMPOSITION_HEADERS["sensible_composition"],
            "Species",
            read_eq3_sensible_composition,
            ("Al+++", "Cl-", "O2(aq)"),
        ),
    ]
}


## The values in mg/L, mg/kg.sol, molarity and molality of the rows of the example tables
ROW_VALUES = [
    (9.04732e5, 8.63639e5, 5.65479e1, 5.80138e1),
    (0.0, 0.0, 0.0, 0.0),
    (1.14044e4, 1.08864e4, 2.04207e-1, 2.09501e-1),
]


LAYOUTS = ["density", "no-density"]
"""The layouts of a composition table: with all four columns, or without the mg/L and molarity (unknown density)."""


def column_header(composition: Composition, layout: str) -> str:
    """
    Format the column header of a composition table, as `prteca`, `prtnca` and `prtsca` write it.

    @param composition The composition
    @param layout      The layout of the table

    @return The column header line
    """
    if layout == "density":
        return f"   {composition.label:<24}mg/L       mg/kg.sol    Molarity     Molality\n"
    return f"   {composition.label:<22}mg/kg.sol    Molality\n"


def rows(composition: Composition, layout: str) -> list[str]:
    """
    Format the rows of an example composition table.

    @param composition The composition
    @param layout      The layout of the table

    @return The row lines
    """
    lines: list[str] = []
    for name, values in zip(composition.names, ROW_VALUES, strict=True):
        columns = values if layout == "density" else (values[1], values[3])
        lines.append(f" {name:<24} " + " ".join(f"{value:.5E}" for value in columns) + "\n")
    return lines


def expected_elements(composition: Composition, layout: str) -> list[Element]:
    """
    Build the elements of an example composition table.

    @param composition The composition
    @param layout      The layout of the table

    @return The elements, with the concentration and molarity `None` if the density is unknown
    """
    density = layout == "density"
    return [
        Element(
            name=name,
            mass_fraction=float(mg_kg),
            molality=float(molality),
            concentration=float(mg_l) if density else None,
            molarity=float(molarity) if density else None,
        )
        for name, (mg_l, mg_kg, molarity, molality) in zip(composition.names, ROW_VALUES, strict=True)
    ]


def composition_section(composition: Composition, *lines: str) -> Section[Eq3Data]:
    """
    Build a composition section, starting at index 100, from the lines after its header.

    @param composition The composition
    @param lines       The lines after the header

    @return The section
    """
    return make_section(composition.header, *lines)


## The lines between the sensible composition table and the oxygen fugacity
PREAMBLE_LINES = [
    "   The above data have physical significance, but some may be\n",
    "   inconsistent with certain analytical methods or reporting schemes.\n",
    "\n",
]


def properties_lines(*, oxygen: list[str] = OXYGEN_LINES, density: bool = True) -> list[str]:
    """
    Build the lines that `prtvpa` writes after the sensible composition table.

    @param oxygen  The lines of the oxygen fugacity
    @param density Whether the density is known, so that the volumetric properties are written

    @return The lines
    """
    volume = VOLUME_LINES if density else []
    tds = DENSITY_LINES if density else []
    return [*PREAMBLE_LINES, *oxygen, *AQUEOUS_LINES, *volume, *FRACTION_LINES, *tds, *TRAILING_LINES]


@pytest.mark.parametrize("layout", LAYOUTS)
@pytest.mark.parametrize("key", list(COMPOSITIONS))
def test_read_composition(key: str, layout: str) -> None:
    """
    Ensure that each composition handler reads its table, whether or not the density, and so molarity, is known.

    The mg/L concentration and the molarity are only printed when the density is known, and are otherwise `None`. The
    values are as printed, e.g. the mass fraction is in mg/kg.sol.

    The sensible composition is followed by the oxygen fugacity and aqueous properties, without which it is malformed.

    @param key    The key of the composition
    @param layout The layout of the table
    """
    composition = COMPOSITIONS[key]
    lines = ["\n", column_header(composition, layout), "\n", *rows(composition, layout), "\n"]
    if key == "sensible_composition":
        lines.extend(properties_lines(density=layout == "density"))
    else:
        lines.append(" A note.\n")
    output = cast("dict[str, object]", composition.handler(composition_section(composition, *lines)))
    assert key in output
    assert_elements_match(cast("list[Element]", output[key]), expected_elements(composition, layout))


@pytest.mark.parametrize("key", list(COMPOSITIONS))
def test_read_composition_without_table(key: str) -> None:
    """
    Ensure that each composition handler raises a `ParserError`, located at the section's first line, without a table.

    @param key The key of the composition
    """
    composition = COMPOSITIONS[key]
    with pytest.raises(ParserError, match=re.escape("no elements table data found at line 101")):
        _ = composition.handler(composition_section(composition, "\n", " Some other text.\n", "\n"))


def malformed_table(case: str, composition: Composition) -> tuple[str, ...]:
    """
    Build the lines after the header of a composition section with a malformed table.

    @param case        The kind of malformation
    @param composition The composition

    @return The lines
    """
    columns = column_header(composition, "density")
    table_rows = rows(composition, "density")
    return {
        "no-rows": ("\n", columns, "\n"),
        "ends-at-header": ("\n", columns),
        "empty-table": ("\n", columns, "\n", "\n"),
        "text-after-header": ("\n", columns, "\n", " Some other text.\n", *table_rows),
        "unknown-columns": ("\n", f"   {composition.label}  mg/L  mg/kg.sol  Molality\n", "\n", *table_rows),
    }[case]


@pytest.mark.parametrize(
    ("case", "message"),
    [
        ("no-rows", "no table entries found at line 101"),
        ("ends-at-header", "no table entries found at line 101"),
        ("empty-table", "no table entries found at line 101"),
        ("text-after-header", "expected 4 columns, got 2 at line 105"),
        ("unknown-columns", "unexpected elements table width at line 103"),
    ],
)
@pytest.mark.parametrize("key", list(COMPOSITIONS))
def test_read_composition_rejects_malformed_tables(key: str, case: str, message: str) -> None:
    """
    Ensure that each composition handler raises a `ParserError`, located by file line, for a malformed table.

    A table without rows is reported at the section's first line, and a row or column header at its own line.

    @param key     The key of the composition
    @param case    The kind of malformation, see `malformed_table`
    @param message The expected error message, for a section whose header is at index 100
    """
    composition = COMPOSITIONS[key]
    with pytest.raises(ParserError, match=re.escape(message)):
        _ = composition.handler(composition_section(composition, *malformed_table(case, composition)))


@pytest.mark.parametrize("blanks", [0, 1, 3], ids=["no-blank-line", "one-blank-line", "three-blank-lines"])
@pytest.mark.parametrize("key", list(COMPOSITIONS))
def test_read_composition_skips_blank_lines_after_header(key: str, blanks: int) -> None:
    """
    Ensure that each composition handler reads every row, whatever the number of blank lines after the column header.

    @param key    The key of the composition
    @param blanks The number of blank lines between the column header and the first row
    """
    composition = COMPOSITIONS[key]
    lines = ["\n", column_header(composition, "density"), *["\n"] * blanks, *rows(composition, "density"), "\n"]
    if key == "sensible_composition":
        lines.extend(properties_lines())
    output = cast("dict[str, object]", composition.handler(composition_section(composition, *lines)))
    assert_elements_match(cast("list[Element]", output[key]), expected_elements(composition, "density"))


def test_read_elements_table_within_bounds() -> None:
    """
    Ensure that `read_elements_table` reads the table between `start` and `stop`, and returns where the table ends.

    The search for the column header starts at `start`, and the table ends at `stop` or its first blank line.
    """
    composition = COMPOSITIONS["elemental_composition"]
    table = ["\n", column_header(composition, "density"), "\n", *rows(composition, "density"), "\n"]
    section = composition_section(composition, *table, *table)
    end, elements = read_elements_table(section, start=len(table) + 1, stop=len(table) + 6)
    assert end == len(table) + 6
    assert_elements_match(elements, expected_elements(composition, "density")[:2])


def test_read_elements_table_rejects_header_past_stop() -> None:
    """Ensure that `read_elements_table` does not find a column header at or after `stop`."""
    composition = COMPOSITIONS["elemental_composition"]
    section = composition_section(
        composition, "\n", column_header(composition, "density"), "\n", *rows(composition, "density")
    )
    with pytest.raises(ParserError, match=re.escape("no elements table data found at line 101")):
        _ = read_elements_table(section, stop=2)


@pytest.mark.parametrize("key", list(COMPOSITIONS))
@pytest.mark.parametrize("output", SUCCESSFUL_OUTPUTS)
def test_parse_eq3_reads_compositions(output: str, key: str) -> None:
    """
    Ensure that `parse_eq3` reads the elemental, numerical and sensible compositions of an EQ3 output.

    @param output The path of the output file, relative to `DATA_DIR`
    @param key    The key of the composition
    """
    for parsed, lines in zip(parse_outputs(output), problem_lines(read_lines(output)), strict=True):
        expected = read_composition_table(lines, COMPOSITIONS[key].header)
        assert_elements_match(getattr(parsed, key), expected)
