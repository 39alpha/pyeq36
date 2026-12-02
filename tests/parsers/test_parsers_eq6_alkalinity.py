"""Test the alkalinity handlers of the section-based EQ6 output parser, `eq36.parsers.parsers`."""

from __future__ import annotations

import pytest

from tests.parsers.common import (
    ALKALINITY_HEADERS,
    assert_alkalinity_matches,
    read_alkalinity_table,
)
from tests.parsers.test_parsers_eq6 import OUTPUTS, step_lines


@pytest.mark.parametrize("key", list(ALKALINITY_HEADERS))
@pytest.mark.parametrize("output", OUTPUTS)
def test_parse_eq6_reads_alkalinity(output: str, key: str) -> None:
    """
    Ensure that `parse_eq6` reads each alkalinity of each step, and none for an alkalinity that is not printed.

    @param output The path of the output file, relative to `DATA_DIR`
    @param key    The key of the alkalinity
    """
    for step, lines in step_lines(output):
        expected = read_alkalinity_table(lines, ALKALINITY_HEADERS[key])
        alkalinity = getattr(step, key)
        if expected is None:
            assert alkalinity is None
        else:
            assert_alkalinity_matches(alkalinity, expected)
