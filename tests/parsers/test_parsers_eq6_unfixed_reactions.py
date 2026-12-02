"""Test the unfixed reactions handler of the section-based EQ6 output parser, `eq36.parsers.parsers`."""

from __future__ import annotations

import pytest

from tests.parsers.common import (
    assert_unfixed_reactions_match,
    read_unfixed_table,
)
from tests.parsers.test_parsers_eq6 import OUTPUTS, step_lines


@pytest.mark.parametrize("output", OUTPUTS)
def test_parse_eq6_reads_unfixed_reactions(output: str) -> None:
    """
    Ensure that `parse_eq6` reads the unfixed aqueous reactions of each step, and none for a step without them.

    Names of reactions may contain `---`, e.g. `Citrate---/HCO3-`.

    @param output The path of the output file, relative to `DATA_DIR`
    """
    for step, lines in step_lines(output):
        expected = read_unfixed_table(lines)
        if expected is None:
            assert step.unfixed_reactions is None
        else:
            assert step.unfixed_reactions is not None
            assert_unfixed_reactions_match(step.unfixed_reactions, expected)
