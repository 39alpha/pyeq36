"""Test the reactant summary handler of the section-based EQ6 output parser, `eq36.outputs.eq6`."""

from __future__ import annotations

import math
import re

import msgspec
import pytest

from eq36.outputs.eq6 import Eq6Data, read_reactants
from eq36.outputs.exceptions import ParserError
from eq36.outputs.models import Reactant
from eq36.outputs.sections import Header, Section
from tests.outputs.helpers import (
    FORTRAN_EXPONENT,
)
from tests.outputs.test_eq6 import OUTPUTS, step_lines

## The header of the reactant summary
REACTANTS_HEADER = "                     --- Reactant Summary ---\n"


## The column header of the table of reactants
REACTANT_COLUMNS = "     Reactant                  Moles     Delta moles    Mass, g    Delta mass, g\n"


## The rows of the table of reactants, including a name with spaces
REACTANT_ROWS = [
    "  Calcite                    1.2190E-02  -2.0000E-03   1.2201E+00  -2.0017E-01\n",
    "  Aqueous H2SO4, 0.1 N       5.0000E-01   0.0000E+00   2.4520E+01   0.0000E+00\n",
]


## The lines of the masses of the reactants, after the table
MASS_LINES = [
    "                    Mass remaining=  2.5740E+01 grams\n",
    "                    Mass destroyed= -2.0017E-01 grams\n",
]


## The table of affinities and relative rates that follows the masses in reaction progress mode
RELATIVE_LINES = [
    "\n",
    "\n",
    "     Reactant                   Affinity     Rel. Rate\n",
    "                                kcal/mol      mol/mol\n",
    "\n",
    "  Calcite                         -0.1353  -1.0000E+00\n",
    "  Aqueous H2SO4, 0.1 N       9999999.0000   0.0000E+00\n",
]


## The reactants in `REACTANT_ROWS` with the details in `RELATIVE_LINES`, including an infinite affinity
RELATIVE_REACTANTS = [
    Reactant(
        name="Calcite",
        moles=1.2190e-2,
        delta_moles=-2.0e-3,
        mass=1.2201,
        delta_mass=-2.0017e-1,
        affinity=-0.1353,
        relative_rate=-1.0,
    ),
    Reactant(
        name="Aqueous H2SO4, 0.1 N",
        moles=0.5,
        delta_moles=0.0,
        mass=24.52,
        delta_mass=0.0,
        affinity=math.inf,
        relative_rate=0.0,
    ),
]


## The tables of rates, affinities and rate constants that follow the masses in reaction progress/time mode
##
## The first reactant has 4 rate constants, after which EQ6 prints a blank line.
KINETIC_LINES = [
    "\n",
    "\n",
    "     Reactant                 Rel. Rate      Rate         Rate\n",
    "                               mol/mol      mol/s      mol/s/cm2\n",
    "\n",
    "  Calcite                   -1.0000E+00  -7.3245E-06  -3.0307E-09\n",
    "  Aqueous H2SO4, 0.1 N       0.0000E+00   0.0000E+00   0.0000E+00\n",
    "\n",
    "\n",
    "     Reactant                   Affinity   Surface Area\n",
    "                                kcal/mol       cm2\n",
    "\n",
    "  Calcite                         -0.1353   2.4168E+03\n",
    "  Aqueous H2SO4, 0.1 N       9999999.0000   0.0000E+00\n",
    "\n",
    "\n",
    "     Reactant                Rate Constants, mol/s/cm2\n",
    "\n",
    "  Calcite                 \n",
    "                    Forward    1.0000E-13   2.0000E-13   3.0000E-13   4.0000E-13\n",
    "\n",
    "  Aqueous H2SO4, 0.1 N    \n",
    "                    Forward    1.0000E-12\n",
    "                    Backward   5.0000E-13\n",
]


## The reactants in `REACTANT_ROWS` with the details in `KINETIC_LINES`, including an infinite affinity
KINETIC_REACTANTS = [
    msgspec.structs.replace(
        RELATIVE_REACTANTS[0],
        rate_mol_per_s=-7.3245e-6,
        rate_mol_per_s_cm2=-3.0307e-9,
        surface_area=2.4168e3,
    ),
    msgspec.structs.replace(
        RELATIVE_REACTANTS[1],
        rate_mol_per_s=0.0,
        rate_mol_per_s_cm2=0.0,
        surface_area=0.0,
    ),
]


## The lines of the overall affinity, which end the reactant summary
OVERALL_AFFINITY_LINES = [
    "\n",
    "\n",
    "   Affinity of the overall irreversible reaction= 2.2461 kcal.\n",
    "   Contributions from irreversible reactions with no thermodynamic data\n",
    "   are not included.\n",
    "\n",
]


def reactants_section(*lines: str) -> Section[Eq6Data]:
    """
    Build a reactant summary section, starting at index 100, from the lines after its header.

    @param lines The lines of the section after its header

    @return The section
    """
    header: Header[Eq6Data] = Header(pattern="Reactant Summary")
    return Section(header, 100, [REACTANTS_HEADER, *lines], header_text="Reactant Summary", filename=None)


## The lines of a reactant summary after its header, up to the end of the masses
REACTANT_SUMMARY = ["\n", "\n", REACTANT_COLUMNS, "\n", *REACTANT_ROWS, "\n", "\n", *MASS_LINES]


@pytest.mark.parametrize(
    ("details", "reactants"),
    [(RELATIVE_LINES, RELATIVE_REACTANTS), (KINETIC_LINES, KINETIC_REACTANTS)],
    ids=["relative", "kinetic"],
)
def test_read_reactants(details: list[str], reactants: list[Reactant]) -> None:
    """
    Ensure that `read_reactants` reads the reactants, their details, their masses and the overall affinity.

    The line of the overall affinity, which has an `=`, is not read as a mass.

    @param details   The lines of the tables of details after the masses
    @param reactants The expected reactants
    """
    output = read_reactants(reactants_section(*REACTANT_SUMMARY, *details, *OVERALL_AFFINITY_LINES))
    assert output == {
        "reactants": reactants,
        "reactant_mass_remaining": 25.74,
        "reactant_mass_destroyed": -2.0017e-1,
        "overall_affinity": 2.2461,
    }


def test_read_reactants_reads_infinite_overall_affinity() -> None:
    """Ensure that `read_reactants` reads an overall affinity that EQ6 reports as infinite as `inf`."""
    overall = [line.replace("2.2461", "9999999.0000") for line in OVERALL_AFFINITY_LINES]
    output = read_reactants(reactants_section(*REACTANT_SUMMARY, *RELATIVE_LINES, *overall))
    assert output["overall_affinity"] == math.inf


def test_read_reactants_of_none_table() -> None:
    """
    Ensure that `read_reactants` returns no reactants, and zero masses and affinity, if the table is `None`.

    EQ6 prints neither the masses nor the overall affinity after a `None` table.
    """
    output = read_reactants(reactants_section("\n", REACTANT_COLUMNS, "\n", "  None\n", "\n"))
    assert output == {
        "reactants": [],
        "reactant_mass_remaining": 0.0,
        "reactant_mass_destroyed": 0.0,
        "overall_affinity": 0.0,
    }


@pytest.mark.parametrize(
    ("line", "missing"),
    list(zip(MASS_LINES, ["reactant_mass_remaining", "reactant_mass_destroyed"], strict=True)),
    ids=["remaining", "destroyed"],
)
def test_read_reactants_rejects_missing_masses(line: str, missing: str) -> None:
    """
    Ensure that `read_reactants` raises a `ParserError`, located after the table, without a mass.

    @param line    The line of the mass that is removed
    @param missing The key of the missing mass
    """
    lines = [entry for entry in REACTANT_SUMMARY if entry != line]
    linenum = 100 + 1 + lines.index(REACTANT_ROWS[-1]) + 1 + 1
    message = f"failed to find mass change properties: {[missing]!r} at line {linenum}"
    with pytest.raises(ParserError, match=re.escape(message)):
        _ = read_reactants(reactants_section(*lines))


def test_read_reactants_rejects_unknown_units() -> None:
    """Ensure that `read_reactants` raises a `ParserError`, at its line, for a mass not in grams."""
    lines = [line.replace(" grams", " kg") for line in REACTANT_SUMMARY]
    linenum = 100 + 1 + lines.index(MASS_LINES[0].replace(" grams", " kg")) + 1
    with pytest.raises(ParserError, match=re.escape(f"expected Mass remaining in ['g', 'grams'] at line {linenum}")):
        _ = read_reactants(reactants_section(*lines))


def test_read_reactants_rejects_unknown_affinity_units() -> None:
    """Ensure that `read_reactants` raises a `ParserError`, at its line, for an overall affinity not in kcal."""
    overall = [line.replace(" kcal.", " kJ") for line in OVERALL_AFFINITY_LINES]
    lines = [*REACTANT_SUMMARY, *RELATIVE_LINES, *overall]
    linenum = 100 + 1 + lines.index(overall[2]) + 1
    message = f"expected Affinity of the overall irreversible reaction in ['kcal.'] at line {linenum}"
    with pytest.raises(ParserError, match=re.escape(message)):
        _ = read_reactants(reactants_section(*lines))


@pytest.mark.parametrize(
    "details",
    [[], ["\n", "\n", "     Reactant                   Affinity\n", *RELATIVE_LINES[3:]]],
    ids=["absent", "unknown"],
)
def test_read_reactants_rejects_missing_rates_table(details: list[str]) -> None:
    """
    Ensure that `read_reactants` raises a `ParserError`, after the masses, without a table of rates.

    @param details The lines after the masses, which either end the section or start with an unknown header
    """
    lines = [*REACTANT_SUMMARY, *details]
    header = next((i for i in range(len(REACTANT_SUMMARY), len(lines)) if lines[i].strip()), len(lines))
    linenum = 100 + 1 + header + 1
    with pytest.raises(ParserError, match=re.escape(f"failed to find reactant rates table at line {linenum}")):
        _ = read_reactants(reactants_section(*lines))


def test_read_reactants_rejects_missing_affinities_table() -> None:
    """Ensure that `read_reactants` raises a `ParserError`, at its header, without a kinetic table of affinities."""
    header = "     Reactant                   Affinity\n"
    details = [header if line.endswith("Surface Area\n") else line for line in KINETIC_LINES]
    lines = [*REACTANT_SUMMARY, *details, *OVERALL_AFFINITY_LINES]
    linenum = 100 + 1 + lines.index(header) + 1
    with pytest.raises(ParserError, match=re.escape(f"failed to find reactant affinities table at line {linenum}")):
        _ = read_reactants(reactants_section(*lines))


## The tables of details, by test id: the lines, the line of the second reactant in the table and the name of the table
DETAIL_TABLES = {
    "relative": (RELATIVE_LINES, RELATIVE_LINES[6], "rates"),
    "kinetic-rates": (KINETIC_LINES, KINETIC_LINES[6], "rates"),
    "kinetic-affinities": (KINETIC_LINES, KINETIC_LINES[13], "affinities"),
}


@pytest.mark.parametrize(("details", "row", "table_name"), DETAIL_TABLES.values(), ids=DETAIL_TABLES.keys())
def test_read_reactants_rejects_missing_details(details: list[str], row: str, table_name: str) -> None:
    """
    Ensure that `read_reactants` raises a `ParserError`, at its first row, for a reactant missing from a details table.

    @param details    The lines of the tables of details after the masses
    @param row        The row of the second reactant, which is removed
    @param table_name The name of the table, as it appears in the error message
    """
    index = [*REACTANT_SUMMARY, *details].index(row)
    lines = [*REACTANT_SUMMARY, *details, *OVERALL_AFFINITY_LINES]
    del lines[index]
    linenum = 100 + 1 + index - 1 + 1
    message = f"failed to find {table_name} for reactants: ['Aqueous H2SO4, 0.1 N'] at line {linenum}"
    with pytest.raises(ParserError, match=re.escape(message)):
        _ = read_reactants(reactants_section(*lines))


@pytest.mark.parametrize(("details", "row", "table_name"), DETAIL_TABLES.values(), ids=DETAIL_TABLES.keys())
def test_read_reactants_rejects_extra_details(details: list[str], row: str, table_name: str) -> None:
    """
    Ensure that `read_reactants` raises a `ParserError`, at its first row, for an unknown reactant in a details table.

    @param details    The lines of the tables of details after the masses
    @param row        The row of the second reactant, before which a row of an unknown reactant is inserted
    @param table_name The name of the table, as it appears in the error message
    """
    extra = row.replace("Aqueous H2SO4, 0.1 N", "Gypsum              ")
    index = [*REACTANT_SUMMARY, *details].index(row)
    lines = [*REACTANT_SUMMARY, *details, *OVERALL_AFFINITY_LINES]
    lines.insert(index, extra)
    linenum = 100 + 1 + index - 1 + 1
    message = f"found reactants in {table_name} table that are missing from mass table: ['Gypsum'] at line {linenum}"
    with pytest.raises(ParserError, match=re.escape(message)):
        _ = read_reactants(reactants_section(*lines))


@pytest.mark.parametrize("details", [RELATIVE_LINES, KINETIC_LINES], ids=["relative", "kinetic"])
def test_read_reactants_rejects_missing_overall_affinity(details: list[str]) -> None:
    """
    Ensure that `read_reactants` raises a `ParserError`, at the end of the section, without an overall affinity.

    @param details The lines of the tables of details after the masses
    """
    lines = [*REACTANT_SUMMARY, *details]
    linenum = 100 + 1 + len(lines) + 1
    with pytest.raises(ParserError, match=re.escape(f"failed to find overall affinity at line {linenum}")):
        _ = read_reactants(reactants_section(*lines))


## The lines of the masses of the reactants in an EQ6 output, by key, and their values
MASS_PATTERNS = {
    "reactant_mass_remaining": re.compile(r"^\s+Mass remaining=\s*(\S+) grams$"),
    "reactant_mass_destroyed": re.compile(r"^\s+Mass destroyed=\s*(\S+) grams$"),
}


## The line of the overall affinity of the reactants in an EQ6 output, and its value
AFFINITY_PATTERN = re.compile(r"^\s+Affinity of the overall irreversible reaction=\s*(\S+) kcal\.$")


## The headers of the tables of details of the reactants in an EQ6 output, and the names of their columns
DETAIL_HEADERS = {
    re.compile(r"^\s+Reactant\s+Affinity\s+Rel\. Rate$"): ["affinity", "relative_rate"],
    re.compile(r"^\s+Reactant\s+Rel\. Rate\s+Rate\s+Rate$"): ["relative_rate", "rate_mol_per_s", "rate_mol_per_s_cm2"],
    re.compile(r"^\s+Reactant\s+Affinity\s+Surface Area$"): ["affinity", "surface_area"],
}


def read_value(field: str) -> float:
    """
    Read a value of a reactant summary, reading the value that EQ6 prints for an infinite affinity as `inf`.

    @param field The field to read

    @return The value
    """
    return math.inf if field == "9999999.0000" else float(FORTRAN_EXPONENT.sub(r"E\1", field))


def read_details(section: list[str]) -> dict[str, dict[str, float]]:
    """
    Read the tables of details of the reactants of a reactant summary independently of the parser.

    Each table starts three lines after its header, after the units and a blank line, and ends at a blank line.

    @param section The lines of the reactant summary

    @return The details of each reactant, keyed by name
    """
    details: dict[str, dict[str, float]] = {}
    for i, line in enumerate(section):
        columns = next((cols for pattern, cols in DETAIL_HEADERS.items() if pattern.match(line.rstrip())), None)
        if columns is None:
            continue
        for row in section[i + 3 :]:
            if not row.strip():
                break
            name, *values = row.rsplit(maxsplit=len(columns))
            details.setdefault(name.strip(), {}).update(zip(columns, map(read_value, values), strict=True))
    return details


def read_reactants_table(lines: list[str]) -> tuple[list[Reactant], dict[str, float]] | None:
    """
    Read the reactants, their details, their masses and the overall affinity of an EQ6 step independently of the parser.

    @param lines The lines of the step

    @return The reactants, and their masses and overall affinity by key, or `None` if the step has no reactant summary
    """
    start = next((i for i, line in enumerate(lines) if "--- Reactant Summary ---" in line), None)
    if start is None:
        return None
    stop = next((i for i in range(start + 1, len(lines)) if "---" in lines[i]), len(lines))
    section = lines[start:stop]
    column = next(i for i, line in enumerate(section) if line.rstrip().endswith("Delta mass, g"))
    first = next(i for i in range(column + 1, len(section)) if section[i].strip())
    if section[first].strip() == "None":
        return [], dict.fromkeys([*MASS_PATTERNS, "overall_affinity"], 0.0)
    details = read_details(section)
    reactants: list[Reactant] = []
    for line in section[first:]:
        if not line.strip():
            break
        name, *values = line.rsplit(maxsplit=4)
        moles, delta_moles, mass, delta_mass = (float(FORTRAN_EXPONENT.sub(r"E\1", value)) for value in values)
        reactants.append(
            Reactant(
                name=name.strip(),
                moles=moles,
                delta_moles=delta_moles,
                mass=mass,
                delta_mass=delta_mass,
                **details[name.strip()],
            )
        )
    masses = {
        key: float(FORTRAN_EXPONENT.sub(r"E\1", match[1]))
        for key, pattern in MASS_PATTERNS.items()
        for line in section
        if (match := pattern.match(line.rstrip("\n")))
    }
    masses["overall_affinity"] = next(
        read_value(match[1]) for line in section if (match := AFFINITY_PATTERN.match(line.rstrip("\n")))
    )
    return reactants, masses


def reported_values(reactant: Reactant) -> dict[str, float]:
    """
    Get the values of a reactant that are reported, that is those that are not `None`, without its name.

    @param reactant The reactant

    @return The reported values, keyed by field name
    """
    values = msgspec.structs.asdict(reactant)
    del values["name"]
    return {key: value for key, value in values.items() if value is not None}


@pytest.mark.parametrize("output", OUTPUTS)
def test_parse_eq6_reads_reactants(output: str) -> None:
    """
    Ensure that `parse_eq6` reads the reactant summary of each step, and none for a step without a summary.

    The reactant summary comprises the reactants and their details, their masses and the overall affinity.

    @param output The path of the output file, relative to `DATA_DIR`
    """
    for step, lines in step_lines(output):
        expected = read_reactants_table(lines)
        if expected is None:
            assert step.reactants is None
            assert step.reactant_mass_remaining is None
            assert step.reactant_mass_destroyed is None
            assert step.overall_affinity is None
            continue
        reactants, masses = expected
        assert step.reactants is not None
        assert [reactant.name for reactant in step.reactants] == [reactant.name for reactant in reactants]
        for got, want in zip(step.reactants, reactants, strict=True):
            assert reported_values(got) == pytest.approx(reported_values(want), rel=1e-12)
        got_masses = {"reactant_mass_remaining": step.reactant_mass_remaining}
        got_masses["reactant_mass_destroyed"] = step.reactant_mass_destroyed
        got_masses["overall_affinity"] = step.overall_affinity
        assert got_masses == pytest.approx(masses, rel=1e-12)
