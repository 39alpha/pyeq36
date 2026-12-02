"""Test the saturation state handlers of the section-based EQ6 output parser, `eq36.parsers.parsers`."""

from __future__ import annotations

import pytest

from tests.parsers.common import (
    SATURATION_HEADERS,
    assert_saturation_states_match,
    read_saturation_states_table,
)
from tests.parsers.test_parsers_eq6 import OUTPUTS, step_lines


@pytest.mark.parametrize("key", list(SATURATION_HEADERS))
@pytest.mark.parametrize("output", OUTPUTS)
def test_parse_eq6_reads_saturation_states(output: str, key: str) -> None:
    """
    Ensure that `parse_eq6` reads each table of saturation states of each step, and none for a table not printed.

    @param output The path of the output file, relative to `DATA_DIR`
    @param key    The key of the table
    """
    for step, lines in step_lines(output):
        expected = read_saturation_states_table(lines, SATURATION_HEADERS[key])
        states = getattr(step, key)
        if expected is None:
            assert states is None
        else:
            assert_saturation_states_match(states, expected)
