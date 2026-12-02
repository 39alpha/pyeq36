"""Test the headers and sections of an output file, `eq36.outputs.sections`."""

from __future__ import annotations

import re
from typing import TYPE_CHECKING

import pytest

from eq36.outputs.sections import Header, Section

if TYPE_CHECKING:
    from eq36.outputs.eq3 import Eq3Data


@pytest.mark.parametrize(
    ("pattern", "text", "matches"),
    [
        ("Fugacities", "Fugacities", True),
        ("Fugacities", "Fugacities of gases", False),
        ("Mean Ionic Properties", "Stoichiometric Mean Ionic Properties", False),
        (
            ["The pH on various pH scales", "The pH, Eh, pe-, and Ah on various pH scales"],
            "The pH on various pH scales",
            True,
        ),
        (["The pH on various pH scales", "The pH, Eh, pe-, and Ah on various pH scales"], "The pH", False),
        (re.compile(r"Electrical Balancing on (\S+)"), "Electrical Balancing on SO4--", True),
        (re.compile(r"Electrical Balancing on (\S+)"), "Electrical Balance Totals", False),
        (re.compile(r"(Major )?Species by Contribution"), "Major Species by Contribution", True),
        (re.compile(r"(Major )?Species by Contribution"), "Species by Contribution", True),
        ([re.compile("A+"), re.compile("B+")], "BB", True),
    ],
)
def test_header_match(
    pattern: str | re.Pattern[str] | list[str] | list[re.Pattern[str]],
    text: str,
    matches: bool,
) -> None:
    """
    Ensure that `Header.match` matches strings exactly, and regular expressions from the start of the text.

    @param pattern The pattern of the header
    @param text    The text of a header in the file
    @param matches Whether the header is expected to match
    """
    assert Header(pattern=pattern).match(text) is matches


@pytest.mark.parametrize(
    ("pattern", "key"),
    [
        ("Fugacities", "Fugacities"),
        (
            ["The pH, Eh, pe-, and Ah on various pH scales", "The pH on various pH scales"],
            "The pH, Eh, pe-, and Ah on various pH scales",
        ),
        (re.compile(r"Electrical Balancing on (\S+)"), r"Electrical Balancing on (\S+)"),
    ],
)
def test_header_key(pattern: str | re.Pattern[str] | list[str], key: str) -> None:
    """
    Ensure that `Header.key` is the header's first pattern, or the source of a regular expression.

    @param pattern The pattern of the header
    @param key     The expected key
    """
    assert Header(pattern=pattern).key == key


def test_section_parse_without_handler() -> None:
    """Ensure that `Section.parse` returns `None` if the header has no handler."""
    assert Section(Header(pattern="A"), 0, ["--- A ---\n"], header_text="A", filename=None).parse() is None


def test_section_parse_calls_handler() -> None:
    """Ensure that `Section.parse` returns the result of calling the header's handler on the section."""
    seen: list[Section[Eq3Data]] = []

    def handler(section: Section[Eq3Data]) -> Eq3Data:
        seen.append(section)
        return {"pch": 25.0}

    section = Section(Header(pattern="A", handler=handler), 3, ["--- A ---\n"], header_text="A", filename=None)
    assert section.parse() == {"pch": 25.0}
    assert seen == [section]
