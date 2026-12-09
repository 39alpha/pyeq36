# ruff: noqa: SLF001
"""
Test the thin wrapper around libpyeq36 in `eq36.lib`.

The native subroutines are replaced with mocks so that the error handling and
cleanup of `read_raw_data1` can be tested without a data1 file.
"""

from __future__ import annotations

import errno
import os
import sys
from ctypes import ArgumentError
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Protocol, cast

import pytest

from eq36 import lib
from eq36.lib import Data1Error, read_raw_data1
from tests.ansi import NON_ASCII, ansi_encodable, requires_non_ascii

if TYPE_CHECKING:
    from ctypes import c_int
    from unittest.mock import MagicMock

    from pytest_mock import MockerFixture

## The logical unit "opened" by the mocked `Lib.open_data1`
UNIT = 7

## The array allocation sizes "read" by the mocked `Lib.read_header`, by argument index
HEADER_SIZES = [
    (1, 1),  # ikta_asv
    (2, 1),  # ipbt_asv
    (3, 1),  # ipch_asv
    (4, 1),  # ipcv_asv
    (5, 1),  # jpfc_asv
    (6, 1),  # napa_asv
    (7, 1),  # narx_asv
    (8, 1),  # nata_asv
    (9, 1),  # nbta_asv
    (10, 1),  # ncta_asv
    (11, 1),  # ngta_asv
    (12, 1),  # nlta_asv
    (13, 1),  # nmta_asv
    (14, 1),  # npta_asv
    (15, 1),  # nmuta_asv
    (16, 1),  # nslta_asv
    (17, 1),  # nsta_asv
    (18, 1),  # ntid_asv
    (19, 2),  # ntpr_asv
    (20, 1),  # nxta_asv
]


class Ref(Protocol):
    """The result of `ctypes.byref` applied to a `c_int`; the stubs do not expose `_obj`."""

    ## The referenced object
    _obj: c_int


def set_ref(ref: object, value: int) -> None:
    """
    Set the value of the `c_int` referenced by the result of `ctypes.byref`.

    @param ref   The reference, as passed to a native subroutine
    @param value The value to assign
    """
    cast("Ref", ref)._obj.value = value


def open_side_effect(_fname: bytes, data1: object, _errno: object, _flen: int) -> None:
    """
    Stand in for `Lib.open_data1`, successfully "opening" `UNIT`.

    @param _fname The (unused) encoded filename
    @param data1  A reference to the logical unit
    @param _errno A (unused) reference to the error code
    @param _flen  The (unused) length of the filename
    """
    set_ref(data1, UNIT)


def header_side_effect(*args: object) -> None:
    """
    Stand in for `Lib.read_header`, successfully "reading" `HEADER_SIZES`.

    @param args The arguments to `Lib.read_header`
    """
    for i, value in HEADER_SIZES:
        set_ref(args[i], value)
    set_ref(args[-1], 0)


@dataclass
class Natives:
    """The mocked native subroutines of `eq36.lib`."""

    ## The mock of `Lib.open_data1`
    open_data1: MagicMock
    ## The mock of `Lib.read_header`
    read_header: MagicMock
    ## The mock of `Lib.read_body`
    read_body: MagicMock
    ## The mock of `Lib.close_data1`
    close_data1: MagicMock


@pytest.fixture
def natives(mocker: MockerFixture) -> Natives:
    """
    Replace the native subroutines of `eq36.lib` with mocks, in place of the loaded library `eq36.lib._libeq36`.

    By default, the mocks successfully open `UNIT`, read `HEADER_SIZES` and
    read the body (leaving the arrays zeroed). Tests override the side effects
    to simulate failures.

    @param mocker The pytest-mock mocker fixture

    @return The mocks
    """
    natives = Natives(
        open_data1=mocker.MagicMock(side_effect=open_side_effect),
        read_header=mocker.MagicMock(side_effect=header_side_effect),
        read_body=mocker.MagicMock(),
        close_data1=mocker.MagicMock(),
    )
    _ = mocker.patch.object(lib, "_libeq36", natives)
    return natives


def closed_unit(natives: Natives) -> int:
    """
    Get the logical unit passed to the (single) call of `Lib.close_data1`.

    @param natives The mocked native subroutines

    @return The logical unit
    """
    natives.close_data1.assert_called_once()
    return cast("c_int", natives.close_data1.call_args.args[0]).value


def test_read_data1_returns_data(natives: Natives) -> None:
    """
    Ensure that `read_raw_data1` reads the header and body, closes the file and returns the data.

    @param natives The mocked native subroutines
    """
    data = read_raw_data1("ok.d1")

    natives.open_data1.assert_called_once()
    natives.read_header.assert_called_once()
    natives.read_body.assert_called_once()
    assert closed_unit(natives) == UNIT
    assert float(data.min_temperature) == 0.0
    assert data.max_temperature_range.tolist() == [0.0, 0.0]
    assert int(data.first_solid_solution_index) == -1
    assert int(data.last_solid_solution_index) == -1


@pytest.mark.parametrize(
    ("errnum", "error_type", "error_code"),
    [
        (404, FileNotFoundError, errno.ENOENT),
        (403, OSError, errno.EIO),
        (1, OSError, errno.EIO),
    ],
)
def test_read_data1_raises_if_open_sets_errno(
    natives: Natives,
    errnum: int,
    error_type: type[OSError],
    error_code: int,
) -> None:
    """
    Ensure that `read_raw_data1` raises an `OSError`, naming the file, if opening it sets `errno`, leaving it open.

    `openin` sets `errno` to 404 if the file does not exist and 403 if it
    exists but cannot be opened.

    @param natives    The mocked native subroutines
    @param errnum     The error code set by `Lib.open_data1`
    @param error_type The exact type of the error expected
    @param error_code The `errno` of the error expected
    """

    def side_effect(fname: bytes, data1: object, err: object, flen: int) -> None:
        open_side_effect(fname, data1, err, flen)
        set_ref(err, errnum)

    natives.open_data1.side_effect = side_effect
    with pytest.raises(OSError, match="failed to open data1 file") as excinfo:
        _ = read_raw_data1("fake.d1")

    assert type(excinfo.value) is error_type
    assert excinfo.value.errno == error_code
    assert excinfo.value.filename == "fake.d1"
    natives.read_header.assert_not_called()
    natives.close_data1.assert_not_called()


def test_read_data1_propagates_open_exception(natives: Natives) -> None:
    """
    Ensure that `read_raw_data1` does not wrap exceptions raised by `Lib.open_data1`, and does not close the file.

    @param natives The mocked native subroutines
    """
    error = ArgumentError("open exploded")
    natives.open_data1.side_effect = error
    with pytest.raises(ArgumentError) as excinfo:
        _ = read_raw_data1("broken-open.d1")

    assert excinfo.value is error
    natives.read_header.assert_not_called()
    natives.close_data1.assert_not_called()


def test_read_data1_raises_if_header_sets_errno(natives: Natives) -> None:
    """
    Ensure that `read_raw_data1` raises a `Data1Error`, naming the file, if reading its header sets `errno`, closing it.

    `indath` sets `errno` to 420 if the file is not a data1 file.

    @param natives The mocked native subroutines
    """

    def side_effect(*args: object) -> None:
        set_ref(args[-1], 420)

    natives.read_header.side_effect = side_effect
    with pytest.raises(Data1Error, match=r"not a data1 file: fake\.d1"):
        _ = read_raw_data1("fake.d1")

    natives.read_body.assert_not_called()
    assert closed_unit(natives) == UNIT


def test_read_data1_raises_if_body_sets_errno(natives: Natives) -> None:
    """
    Ensure that `read_raw_data1` raises a `Data1Error`, naming the file, if `Lib.read_body` sets `errno`, and closes it.

    `indata` sets `errno` to the number of errors encountered.

    @param natives The mocked native subroutines
    """

    def side_effect(*args: object) -> None:
        set_ref(args[-1], 99)

    natives.read_body.side_effect = side_effect
    with pytest.raises(Data1Error, match=r"failed to read data1 body: errno-after-body\.d1"):
        _ = read_raw_data1("errno-after-body.d1")

    assert closed_unit(natives) == UNIT


@pytest.mark.parametrize("subroutine", ["read_header", "read_body"])
def test_read_data1_propagates_read_exception(natives: Natives, subroutine: str) -> None:
    """
    Ensure that `read_raw_data1` does not wrap exceptions raised while reading, and closes the file.

    @param natives    The mocked native subroutines
    @param subroutine The name of the mocked subroutine which raises
    """
    error = ArgumentError(f"{subroutine} exploded")
    cast("MagicMock", getattr(natives, subroutine)).side_effect = error
    with pytest.raises(ArgumentError) as excinfo:
        _ = read_raw_data1("bad.d1")

    assert excinfo.value is error
    assert closed_unit(natives) == UNIT


def test_data1_error_is_a_value_error() -> None:
    """Ensure that a `Data1Error` is caught as a `ValueError`."""
    assert issubclass(Data1Error, ValueError)


@pytest.mark.parametrize(
    "filename",
    [
        "ok.d1",
        pytest.param(f"{NON_ASCII}.d1", marks=requires_non_ascii),
        pytest.param(Path(f"{NON_ASCII}.d1"), marks=requires_non_ascii),
    ],
)
def test_read_data1_encodes_filename(natives: Natives, filename: str | Path) -> None:
    """
    Ensure that `read_raw_data1` passes the encoded filename to `Lib.open_data1`, with its length in bytes.

    The filename is encoded with `os.fsencode`, except on Windows, where it is
    encoded with the ANSI code page (`mbcs`) used by the Fortran runtime. The
    non-ASCII filenames are skipped if the ANSI code page cannot represent them.

    @param natives  The mocked native subroutines
    @param filename The filename to read, which may contain non-ASCII characters
    """
    _ = read_raw_data1(filename)

    fname = str(filename).encode("mbcs") if sys.platform.startswith("win") else os.fsencode(filename)
    natives.open_data1.assert_called_once()
    args = natives.open_data1.call_args.args
    assert args[0] == fname
    assert args[-1] == len(fname)


## A filename which only a UTF-8 ANSI code page can represent
UNENCODABLE = "\N{GRINNING FACE}.d1"


@pytest.mark.skipif(not sys.platform.startswith("win"), reason="the ANSI code page is only used on Windows")
@pytest.mark.skipif(ansi_encodable(UNENCODABLE), reason="the ANSI code page is UTF-8")
def test_read_data1_raises_on_unencodable_filename(natives: Natives) -> None:
    """
    Ensure that `read_raw_data1` raises a `UnicodeEncodeError` on Windows, before opening, for an unencodable name.

    The filename contains an emoji, which no ANSI code page other than UTF-8
    (code page 65001) can represent.

    @param natives The mocked native subroutines
    """
    with pytest.raises(UnicodeEncodeError):
        _ = read_raw_data1(UNENCODABLE)

    natives.open_data1.assert_not_called()
