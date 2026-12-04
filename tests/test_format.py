"""Test the format of EQ3/6 input and PICKUP files, `eq36.format`."""

from __future__ import annotations

from eq36.format import InputFormat


def test_input_format_members() -> None:
    """Check that `InputFormat` has exactly the menu and compact formats, each equal to its format letter."""
    assert {member.name: member.value for member in InputFormat} == {"MENU": "D", "COMPACT": "W"}
    assert all(isinstance(member, str) for member in InputFormat)
    assert InputFormat.MENU == "D"
    assert InputFormat.COMPACT == "W"
