"""Test the mean ionic properties handlers of the section-based EQ6 output parser, `eq36.parsers.parsers`."""

from __future__ import annotations

import pytest

from tests.parsers.common import (
    MEAN_IONIC_HEADERS,
    assert_ionic_properties_match,
    read_ionic_properties_table,
)
from tests.parsers.test_parsers_eq6 import OUTPUTS, step_lines


@pytest.mark.parametrize("key", list(MEAN_IONIC_HEADERS))
@pytest.mark.parametrize("output", OUTPUTS)
def test_parse_eq6_reads_mean_ionic_properties(output: str, key: str) -> None:
    """
    Ensure that `parse_eq6` reads each mean ionic properties table of each step, and none if it is not printed.

    @param output The path of the output file, relative to `DATA_DIR`
    @param key    The key of the properties
    """
    for step, lines in step_lines(output):
        expected = read_ionic_properties_table(lines, MEAN_IONIC_HEADERS[key])
        properties = getattr(step, key)
        if expected is None:
            assert properties is None
        else:
            assert_ionic_properties_match(properties, expected)
