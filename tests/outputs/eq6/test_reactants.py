"""Test the reactant summary handler of the section-based EQ6 output parser, `eq36.outputs.eq6`."""

from __future__ import annotations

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


## The reactants in `REACTANT_ROWS`
REACTANTS = [
    Reactant(name="Calcite", moles=1.2190e-2, delta_moles=-2.0e-3, mass=1.2201, delta_mass=-2.0017e-1),
    Reactant(name="Aqueous H2SO4, 0.1 N", moles=0.5, delta_moles=0.0, mass=24.52, delta_mass=0.0),
]


## The lines of the masses of the reactants, after the table
MASS_LINES = [
    "                    Mass remaining=  2.5740E+01 grams\n",
    "                    Mass destroyed= -2.0017E-01 grams\n",
]


## The tables that follow the masses, which have lines with `=` of their own
RATE_LINES = [
    "     Reactant                 Rel. Rate      Rate         Rate\n",
    "                               mol/mol      mol/s      mol/s/cm2\n",
    "\n",
    "  Calcite                   -1.0000E+00  -7.3245E-06  -3.0307E-09\n",
    "\n",
    "   Affinity of the overall irreversible reaction= 2.2461 kcal.\n",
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


def test_read_reactants() -> None:
    """
    Ensure that `read_reactants` reads the table of reactants, their masses and the overall affinity.

    The lines with `=` in the tables after the masses are not read as masses.
    """
    output = read_reactants(reactants_section(*REACTANT_SUMMARY, "\n", "\n", *RATE_LINES))
    assert output == {
        "reactants": REACTANTS,
        "reactant_mass_remaining": 25.74,
        "reactant_mass_destroyed": -2.0017e-1,
        "overall_affinity": 2.2461,
    }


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
    lines = [*REACTANT_SUMMARY, "\n", "\n", *(line.replace(" kcal.", " kJ") for line in RATE_LINES)]
    linenum = 100 + 1 + len(lines)
    message = f"expected Affinity of the overall irreversible reaction in ['kcal.'] at line {linenum}"
    with pytest.raises(ParserError, match=re.escape(message)):
        _ = read_reactants(reactants_section(*lines))


## The lines of the masses of the reactants in an EQ6 output, by key, and their values
MASS_PATTERNS = {
    "reactant_mass_remaining": re.compile(r"^\s+Mass remaining=\s*(\S+) grams$"),
    "reactant_mass_destroyed": re.compile(r"^\s+Mass destroyed=\s*(\S+) grams$"),
}


## The line of the overall affinity of the reactants in an EQ6 output, and its value
AFFINITY_PATTERN = re.compile(r"^\s+Affinity of the overall irreversible reaction=\s*(\S+) kcal\.$")


def read_reactants_table(lines: list[str]) -> tuple[list[Reactant], dict[str, float]] | None:
    """
    Read the reactants, their masses and the overall affinity of an EQ6 step independently of the parser.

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
    reactants: list[Reactant] = []
    for line in section[first:]:
        if not line.strip():
            break
        name, *values = line.rsplit(maxsplit=4)
        moles, delta_moles, mass, delta_mass = (float(FORTRAN_EXPONENT.sub(r"E\1", value)) for value in values)
        reactants.append(
            Reactant(name=name.strip(), moles=moles, delta_moles=delta_moles, mass=mass, delta_mass=delta_mass)
        )
    masses = {
        key: float(FORTRAN_EXPONENT.sub(r"E\1", match[1]))
        for key, pattern in MASS_PATTERNS.items()
        for line in section
        if (match := pattern.match(line.rstrip("\n")))
    }
    masses["overall_affinity"] = next(
        float(match[1]) for line in section if (match := AFFINITY_PATTERN.match(line.rstrip("\n")))
    )
    return reactants, masses


@pytest.mark.parametrize("output", OUTPUTS)
def test_parse_eq6_reads_reactants(output: str) -> None:
    """
    Ensure that `parse_eq6` reads the reactant summary of each step, and none for a step without a summary.

    The reactant summary comprises the reactants, their masses and the overall affinity.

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
            assert msgspec.structs.astuple(got)[1:] == pytest.approx(msgspec.structs.astuple(want)[1:], rel=1e-12)
        got_masses = {"reactant_mass_remaining": step.reactant_mass_remaining}
        got_masses["reactant_mass_destroyed"] = step.reactant_mass_destroyed
        got_masses["overall_affinity"] = step.overall_affinity
        assert got_masses == pytest.approx(masses, rel=1e-12)
