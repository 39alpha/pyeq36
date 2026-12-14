"""Test the public functions that render EQ3NR and EQ6 input files to strings and files, `eq36.inputs`."""

from __future__ import annotations

import io
import math
import re
from typing import TYPE_CHECKING

import msgspec
import pytest

from eq36.format import InputFormat
from eq36.inputs import dump_eq3, dump_eq6, dumps_eq3, dumps_eq6
from eq36.inputs.eq3 import Eq3Input
from eq36.inputs.eq6 import Eq6Input
from eq36.inputs.menu import render_eq3, render_eq6
from eq36.outputs.pickup import RawBottomHalf
from tests.inputs.problems import CRISQTZ, J13WSF
from tests.outputs.helpers import DATA_DIR

if TYPE_CHECKING:
    from pathlib import Path

## The corpus file that `J13WSF` reproduces in menu format
J13WSF_MENU = DATA_DIR / "menu" / "eq3nr" / "cmp" / "j13wsf.3i"

## The corpus file that `CRISQTZ` reproduces in menu format
CRISQTZ_MENU = DATA_DIR / "menu" / "eq6" / "cmp" / "crisqtz.6i"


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


def test_dump_eq3_rejects_non_finite_values() -> None:
    """Check that `dump_eq3` raises a `ValueError` for a value that is not finite, and writes nothing."""
    problem = msgspec.structs.replace(J13WSF.problems[0], temperature=math.nan)
    fp = io.StringIO()
    with pytest.raises(ValueError, match=re.escape("value (nan) is not finite")):
        dump_eq3(Eq3Input(problems=(problem,)), fp)
    assert fp.getvalue() == ""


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


def test_dumps_eq6_defaults_to_menu() -> None:
    """Check that `dumps_eq6` renders in menu format when no format is given."""
    assert dumps_eq6(CRISQTZ) == dumps_eq6(CRISQTZ, InputFormat.MENU)


def test_dumps_eq6_menu() -> None:
    """Check that `dumps_eq6` in menu format returns what the menu renderer returns."""
    assert dumps_eq6(CRISQTZ, fmt=InputFormat.MENU) == render_eq6(CRISQTZ)


def test_dump_eq6_writes_dumps_eq6() -> None:
    """Check that `dump_eq6` writes exactly the text that `dumps_eq6` returns, and returns `None`."""
    fp = io.StringIO()
    assert dump_eq6(CRISQTZ, fp) is None
    assert fp.getvalue() == dumps_eq6(CRISQTZ)


def test_dump_eq6_to_file_matches_corpus(tmp_path: Path) -> None:
    """
    Check that `dump_eq6` to a file opened with `newline=""` reproduces the corpus file byte for byte.

    @param tmp_path The pytest temporary directory fixture
    """
    path = tmp_path / "crisqtz.6i"
    with path.open("w", newline="") as fp:
        dump_eq6(CRISQTZ, fp, fmt=InputFormat.MENU)
    assert path.read_bytes() == CRISQTZ_MENU.read_bytes()


def test_dumps_eq6_compact_is_not_implemented() -> None:
    """Check that `dumps_eq6` raises `NotImplementedError` for compact format, which comes in a later phase."""
    with pytest.raises(NotImplementedError):
        _ = dumps_eq6(CRISQTZ, fmt=InputFormat.COMPACT)


def test_dump_eq6_compact_is_not_implemented() -> None:
    """Check that `dump_eq6` raises `NotImplementedError` for compact format without writing anything."""
    fp = io.StringIO()
    with pytest.raises(NotImplementedError):
        dump_eq6(CRISQTZ, fp, fmt=InputFormat.COMPACT)
    assert fp.getvalue() == ""


def test_dump_eq6_compact_bottom_half_writes_nothing() -> None:
    """
    Check that `dump_eq6` in menu format raises `ValueError` without writing anything if a bottom half is compact.

    The compact bottom half is in the second of two stacked problems, so a renderer that wrote problems as it went would
    leave the first one behind.
    """
    problem = CRISQTZ.problems[0]
    compact = msgspec.structs.replace(
        problem,
        bottom_half=RawBottomHalf(text=problem.bottom_half.text, format=InputFormat.COMPACT),
    )
    fp = io.StringIO()
    with pytest.raises(ValueError, match="problem 2: a compact bottom half"):
        dump_eq6(Eq6Input(problems=(problem, compact)), fp)
    assert fp.getvalue() == ""
