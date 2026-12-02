"""Test the aqueous redox reactions handler of the section-based EQ6 output parser, `eq36.parsers.parsers`."""

from __future__ import annotations

import pytest

from tests.parsers.common import (
    REDOX_HEADER,
    assert_redox_reactions_match,
    read_redox_table,
)
from tests.parsers.test_parsers_eq6 import OUTPUTS, prints, step_lines


@pytest.mark.parametrize("output", OUTPUTS)
def test_parse_eq6_reads_redox_reactions(output: str) -> None:
    """
    Ensure that `parse_eq6` reads the aqueous redox reactions of each step, and none for a step without them.

    @param output The path of the output file, relative to `DATA_DIR`
    """
    for step, lines in step_lines(output):
        if prints(lines, REDOX_HEADER):
            assert step.redox_reactions is not None
            assert_redox_reactions_match(step.redox_reactions, read_redox_table(lines))
        else:
            assert step.redox_reactions is None
