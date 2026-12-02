"""Test the aqueous species handler of the section-based EQ6 output parser, `eq36.parsers.parsers`."""

from __future__ import annotations

import pytest

from tests.parsers.common import (
    SPECIES_HEADER,
    assert_species_match,
    read_species_table,
)
from tests.parsers.test_parsers_eq6 import OUTPUTS, prints, step_lines


@pytest.mark.parametrize("output", OUTPUTS)
def test_parse_eq6_reads_aqueous_species(output: str) -> None:
    """
    Ensure that `parse_eq6` reads the distribution of aqueous species of each step, and none for a step without it.

    @param output The path of the output file, relative to `DATA_DIR`
    """
    for step, lines in step_lines(output):
        if prints(lines, SPECIES_HEADER):
            assert step.aqueous_species is not None
            assert_species_match(step.aqueous_species, read_species_table(lines))
        else:
            assert step.aqueous_species is None
