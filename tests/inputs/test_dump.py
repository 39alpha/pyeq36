"""Test the public functions that render input files to strings and files, `dumps_eq3` and `dump_eq3`."""

from __future__ import annotations

import io
from typing import TYPE_CHECKING

import pytest

from eq36.inputs import dump_eq3, dumps_eq3
from eq36.inputs.enums import InputFormat
from eq36.inputs.menu import render_eq3
from tests.inputs.problems import J13WSF
from tests.outputs.helpers import DATA_DIR

if TYPE_CHECKING:
    from pathlib import Path

## The corpus file that `J13WSF` reproduces in menu format
J13WSF_MENU = DATA_DIR / "menu" / "eq3nr" / "cmp" / "j13wsf.3i"


def test_dumps_eq3_defaults_to_menu() -> None:
    """Check that `dumps_eq3` renders in menu format when no format is given."""
    assert dumps_eq3(J13WSF) == dumps_eq3(J13WSF, InputFormat.MENU)


def test_dumps_eq3_menu() -> None:
    """Check that `dumps_eq3` in menu format returns what the menu renderer returns."""
    assert dumps_eq3(J13WSF, fmt=InputFormat.MENU) == render_eq3(J13WSF)


def test_dump_eq3_writes_dumps_eq3() -> None:
    """Check that `dump_eq3` writes exactly the text that `dumps_eq3` returns, and returns `None`."""
    fp = io.StringIO()
    assert dump_eq3(J13WSF, fp) is None
    assert fp.getvalue() == dumps_eq3(J13WSF)


def test_dump_eq3_to_file_matches_corpus(tmp_path: Path) -> None:
    """
    Check that `dump_eq3` to a file opened with `newline=""` reproduces the corpus file byte for byte.

    @param tmp_path The pytest temporary directory fixture
    """
    path = tmp_path / "j13wsf.3i"
    with path.open("w", newline="") as fp:
        dump_eq3(J13WSF, fp, fmt=InputFormat.MENU)
    assert path.read_bytes() == J13WSF_MENU.read_bytes()


def test_dumps_eq3_compact_is_not_implemented() -> None:
    """Check that `dumps_eq3` raises `NotImplementedError` for compact format, which comes in a later phase."""
    with pytest.raises(NotImplementedError):
        _ = dumps_eq3(J13WSF, fmt=InputFormat.COMPACT)


def test_dump_eq3_compact_is_not_implemented() -> None:
    """Check that `dump_eq3` raises `NotImplementedError` for compact format without writing anything."""
    fp = io.StringIO()
    with pytest.raises(NotImplementedError):
        dump_eq3(J13WSF, fp, fmt=InputFormat.COMPACT)
    assert fp.getvalue() == ""
