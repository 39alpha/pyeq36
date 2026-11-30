"""Test the exceptions raised by the EQ3/6 output parsers, `eq36.parsers.exceptions`."""

from __future__ import annotations

from pathlib import Path

import pytest
from hypothesis import given
from hypothesis import strategies as st

from eq36.parsers.exceptions import ParserError


@pytest.mark.parametrize(
    ("filename", "linenum", "message"),
    [
        (None, None, "bad value"),
        (None, 12, "bad value at line 12"),
        ("problem.3o", None, "bad value in problem.3o"),
        ("problem.3o", 12, "bad value at problem.3o:12"),
        ("problem.3o", 0, "bad value at problem.3o:0"),
    ],
)
def test_parser_error_message(filename: str | None, linenum: int | None, message: str) -> None:
    """
    Ensure that a `ParserError` appends whichever of the file name and line number it has to its message.

    @param filename The file name
    @param linenum  The line number
    @param message  The expected message
    """
    error = ParserError("bad value", filename=filename, linenum=linenum)
    assert str(error) == message
    assert error.msg == "bad value"
    assert error.filename == filename
    assert error.linenum == linenum


def test_parser_error_stores_path_filename_as_str() -> None:
    """Ensure that a `ParserError` given its file name as a `Path` stores and reports it as a `str`."""
    error = ParserError("bad value", Path("dir") / "problem.3o", 12)
    assert error.filename == str(Path("dir") / "problem.3o")
    assert str(error) == f"bad value at {Path('dir') / 'problem.3o'}:12"


def test_parser_error_is_value_error() -> None:
    """Ensure that a `ParserError` can be caught as a `ValueError`."""
    error = ParserError("bad value")
    with pytest.raises(ValueError, match="bad value"):
        raise error


@given(st.text(), st.none() | st.text(), st.none() | st.integers(min_value=0))
def test_parser_error_message_starts_with_msg(msg: str, filename: str | None, linenum: int | None) -> None:
    """
    Ensure that the message of a `ParserError` starts with `msg` and mentions its location.

    @param msg      The message
    @param filename The file name
    @param linenum  The line number
    """
    text = str(ParserError(msg, filename=filename, linenum=linenum))
    assert text.startswith(msg)
    if filename is not None:
        assert filename in text[len(msg) :]
    if linenum is not None:
        assert str(linenum) in text[len(msg) :]
