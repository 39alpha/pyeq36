"""Test the fugacities handler of the section-based EQ6 output parser, `eq36.parsers.parsers`."""

from __future__ import annotations

import pytest

from tests.parsers.common import (
    assert_fugacities_match,
    read_fugacities_table,
)
from tests.parsers.test_parsers_eq6 import OUTPUTS, step_lines


@pytest.mark.parametrize("output", OUTPUTS)
def test_parse_eq6_reads_fugacities(output: str) -> None:
    """
    Ensure that `parse_eq6` reads the fugacities of each step, and none for a step without them.

    The fugacities are often the last section of a step, followed by the narrative of the next step.

    @param output The path of the output file, relative to `DATA_DIR`
    """
    for step, lines in step_lines(output):
        expected = read_fugacities_table(lines)
        if expected is None:
            assert step.fugacities is None
        else:
            assert step.fugacities is not None
            assert_fugacities_match(step.fugacities, expected)
