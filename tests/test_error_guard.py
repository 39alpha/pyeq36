"""Test the detection of errors in the output of EQ3/6 commands."""

import os
import sys
from pathlib import Path

import pytest

from eq36.commands import Eq3Error, Eq6Error, Eq36Error, EqptError, RunCode, _error_guard
from tests.runs import NON_ASCII_STEMS

## The `stdout` of `eqpt` when run on a data0 file that does not exist
MISSING_FILE_OUTPUT = b'\n * Error - (EQLIBU/openin) The file "nope.d0"\n       does not exist.\n'


@pytest.mark.parametrize("output", [b"", "", b"\n * Note - all is well\n", " * Note - all is well"])
def test_error_guard_ignores_output_without_errors(output: bytes | str) -> None:
    """
    Ensure that no error is raised if the output does not contain an error message.

    @param output Command output without an error message
    """
    _error_guard(output, "cmd", error_type=EqptError)


@pytest.mark.parametrize("output", [MISSING_FILE_OUTPUT, MISSING_FILE_OUTPUT.decode("utf-8")])
def test_error_guard_raises_on_error(output: bytes | str) -> None:
    """
    Ensure that an error message is found in both `bytes` and `str` output.

    The `"Error"` prefix should be replaced with the command and whitespace,
    including newlines, collapsed.

    @param output Command output containing an error message
    """
    with pytest.raises(Eq36Error) as excinfo:
        _error_guard(output, "eqpt", error_type=EqptError)

    assert str(excinfo.value).startswith('eqpt - (EQLIBU/openin) The file "nope.d0" does not exist.')
    assert "\n" not in str(excinfo.value)


@pytest.mark.parametrize(
    ("error_type", "code"),
    [(Eq36Error, 1), (EqptError, RunCode.EQPT_ERROR), (Eq3Error, RunCode.EQ3_ERROR), (Eq6Error, RunCode.EQ6_ERROR)],
)
def test_error_guard_uses_error_type(error_type: type[Eq36Error], code: RunCode | int) -> None:
    """
    Ensure that the raised error is of the provided type and carries that type's default code.

    @param error_type The type of error to pass to `_error_guard`
    @param code       The default code of `error_type`
    """
    with pytest.raises(error_type) as excinfo:
        _error_guard(MISSING_FILE_OUTPUT, "eqpt", error_type)

    assert type(excinfo.value) is error_type
    assert excinfo.value.code == code


@pytest.mark.parametrize("fname", ["nope.d0", Path("nope.d0")])
def test_error_guard_includes_filename(fname: str | Path) -> None:
    """
    Ensure that the filename, if provided, is included in the error message.

    @param fname The filename to pass to `_error_guard`
    """
    with pytest.raises(Eq36Error) as excinfo:
        _error_guard(MISSING_FILE_OUTPUT, "eqpt", error_type=EqptError, fname=fname)

    assert str(excinfo.value).endswith(f" in file {str(fname)!r}")


def test_error_guard_raises_first_error() -> None:
    """Ensure that only the first of several error messages is included in the raised error."""
    output = b"\n * Error - (EQPT/first) The first error.\n\n * Error - (EQPT/second) The second error.\n"
    with pytest.raises(Eq36Error) as excinfo:
        _error_guard(output, "eqpt", error_type=EqptError)

    assert "first error" in str(excinfo.value)
    assert "second error" not in str(excinfo.value)


def test_error_guard_skips_empty_errors() -> None:
    """Ensure that error messages without content are skipped in favor of the first non-empty message."""
    output = b"\n * Error - \n\n * Error - (EQPT/real) The real error.\n"
    with pytest.raises(Eq36Error) as excinfo:
        _error_guard(output, "eqpt", error_type=EqptError)

    assert str(excinfo.value) == "eqpt - (EQPT/real) The real error."


@pytest.mark.parametrize("output", [b"\n * Error - \n", b"\n * Error - \n\n * Error - \n   \n"])
def test_error_guard_ignores_only_empty_errors(output: bytes) -> None:
    """
    Ensure that no error is raised if every error message is without content.

    @param output Command output containing only empty error messages
    """
    _error_guard(output, "eqpt", error_type=EqptError)


@pytest.mark.parametrize("stem", NON_ASCII_STEMS)
def test_error_guard_decodes_filenames(stem: str) -> None:
    """
    Ensure that a non-ASCII filename in the output is decoded as the binaries received it.

    The binaries echo the bytes of their arguments, which are encoded with the
    ANSI code page (`mbcs`) on Windows and with `os.fsencode` elsewhere.

    @param stem The non-ASCII stem of the filename
    """
    fname = f"{stem}.d0"
    encoded = fname.encode("mbcs") if sys.platform.startswith("win") else os.fsencode(fname)
    output = b'\n * Error - (EQLIBU/openin) The file "' + encoded + b'"\n       does not exist.\n'

    with pytest.raises(Eq36Error) as excinfo:
        _error_guard(output, "eqpt", error_type=EqptError)

    assert str(excinfo.value) == f'eqpt - (EQLIBU/openin) The file "{fname}" does not exist.'
