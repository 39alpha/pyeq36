"""Test the more precise aqueous phase masses handler of the section-based EQ6 output parser, `eq36.parsers.eq6`."""

from __future__ import annotations

import re
from typing import TYPE_CHECKING

import msgspec
import pytest

from eq36.parsers.eq6 import Eq6Data, read_more_precise_masses
from eq36.parsers.exceptions import ParserError
from eq36.parsers.models import MorePreciseAqueousPhaseMasses
from tests.parsers.common import (
    make_section,
)
from tests.parsers.test_parsers_eq6 import OUTPUTS, step_lines

if TYPE_CHECKING:
    from eq36.parsers.sections import Section

## The header of the more precise aqueous phase masses
MASSES_HEADER = "More Precise Aqueous Phase Masses"


## The lines of the more precise aqueous phase masses, after their header
MASSES_LINES = [
    "\n",
    "                       Solvent mass= 1000.0161 g\n",
    "                 Solutes (TDS) mass= 1.9163834 g\n",
    "              Aqueous solution mass= 1001.9325 g\n",
    "\n",
    "\n",
]


## The more precise aqueous phase masses in `MASSES_LINES`
MASSES = MorePreciseAqueousPhaseMasses(solvent_mass=1000.0161, solute_mass=1.9163834, solution_mass=1001.9325)


def masses_section(*lines: str) -> Section[Eq6Data]:
    """
    Build a section of the more precise aqueous phase masses, starting at index 100, from the lines after its header.

    @param lines The lines of the section after its header

    @return The section
    """
    return make_section(MASSES_HEADER, *lines)


def test_read_more_precise_masses() -> None:
    """Ensure that `read_more_precise_masses` reads the solvent, solute and solution masses."""
    assert read_more_precise_masses(masses_section(*MASSES_LINES)) == {"more_precise_aqueous_phase_masses": MASSES}


@pytest.mark.parametrize(
    ("line", "missing"),
    list(zip(MASSES_LINES[1:4], ["solvent_mass", "solute_mass", "solution_mass"], strict=True)),
    ids=["solvent", "solute", "solution"],
)
def test_read_more_precise_masses_rejects_missing_mass(line: str, missing: str) -> None:
    """
    Ensure that `read_more_precise_masses` raises a `ParserError`, located at the section's header, without a mass.

    @param line    The line of the mass that is removed
    @param missing The key of the missing mass
    """
    lines = [entry for entry in MASSES_LINES if entry != line]
    message = f"failed to find more precise aqueous phase masses: {[missing]!r} at line 101"
    with pytest.raises(ParserError, match=re.escape(message)):
        _ = read_more_precise_masses(masses_section(*lines))


def test_read_more_precise_masses_rejects_unknown_units() -> None:
    """Ensure that `read_more_precise_masses` raises a `ParserError`, at its line, for a mass not in grams."""
    lines = [line.replace("1000.0161 g", "1.0000161 kg") for line in MASSES_LINES]
    with pytest.raises(ParserError, match=re.escape("expected Solvent mass in ['g'] at line 103")):
        _ = read_more_precise_masses(masses_section(*lines))


## The lines of the more precise aqueous phase masses in an EQ6 output, by key, and their values
MASS_LINE_PATTERNS = {
    "solvent_mass": re.compile(r"^\s+Solvent mass=\s*(\S+) g$"),
    "solute_mass": re.compile(r"^\s+Solutes \(TDS\) mass=\s*(\S+) g$"),
    "solution_mass": re.compile(r"^\s+Aqueous solution mass=\s*(\S+) g$"),
}


def read_masses_table(lines: list[str]) -> dict[str, float] | None:
    """
    Read the more precise aqueous phase masses of a step of an EQ6 output independently of the parser.

    @param lines The lines of the step

    @return The masses, by key, or `None` if the step does not print them
    """
    start = next((i for i, line in enumerate(lines) if f"--- {MASSES_HEADER} ---" in line), None)
    if start is None:
        return None
    stop = next((i for i in range(start + 1, len(lines)) if "---" in lines[i]), len(lines))
    return {
        key: float(match[1])
        for key, pattern in MASS_LINE_PATTERNS.items()
        for line in lines[start:stop]
        if (match := pattern.match(line.rstrip("\n")))
    }


@pytest.mark.parametrize("output", OUTPUTS)
def test_parse_eq6_reads_more_precise_masses(output: str) -> None:
    """
    Ensure that `parse_eq6` reads the more precise aqueous phase masses of each step, and none for a step without them.

    @param output The path of the output file, relative to `DATA_DIR`
    """
    for step, lines in step_lines(output):
        expected = read_masses_table(lines)
        masses = step.more_precise_aqueous_phase_masses
        if expected is None:
            assert masses is None
        else:
            assert masses is not None
            assert msgspec.structs.asdict(masses) == pytest.approx(expected, rel=1e-12)
