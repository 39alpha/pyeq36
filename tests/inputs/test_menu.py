"""
Test the menu-format renderer, `eq36.inputs.menu`.

Each hand-built model in `tests.inputs.problems` is rendered in menu format and compared byte for byte with its file in
the menu-format test corpus.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

import msgspec
import pytest

from eq36.format import InputFormat
from eq36.inputs.eq6 import Eq6Input
from eq36.inputs.menu import render_eq3, render_eq6
from eq36.outputs.pickup import RawBottomHalf
from tests.inputs.problems import BO3BUFS, CALNACL, CRISQTZ, HEATSWFL_6I, J13WSF, J13WSF_6I, SWXRCA_6I
from tests.outputs.helpers import DATA_DIR

if TYPE_CHECKING:
    from eq36.inputs.eq3 import Eq3Input
    from eq36.inputs.eq6 import Eq6Problem

## The menu-format test corpus
MENU_DIR = DATA_DIR / "menu"

## The EQ3NR models and the corpus files they reproduce, relative to `MENU_DIR`
EQ3_GOLDEN = [
    pytest.param(J13WSF, "eq3nr/cmp/j13wsf.3i", id="j13wsf"),
    pytest.param(CALNACL, "eq3nr/hmw/calnacl.3i", id="calnacl"),
    pytest.param(BO3BUFS, "eq3nr/cmp/bo3bufs.3i", id="bo3bufs"),
]


## The EQ6 models and the corpus files they reproduce, relative to `MENU_DIR`
EQ6_GOLDEN = [
    pytest.param(CRISQTZ, "eq6/cmp/crisqtz.6i", id="crisqtz"),
    pytest.param(HEATSWFL_6I, "eq6/cmp/heatswfl.6i", id="heatswfl"),
    pytest.param(J13WSF_6I, "eq6/cmp/j13wsf.6i", id="j13wsf.6i"),
    pytest.param(SWXRCA_6I, "eq6/cmp/swxrca.6i", id="swxrca"),
]


@pytest.mark.parametrize(("eq3", "path"), EQ3_GOLDEN)
def test_render_eq3_matches_corpus(eq3: Eq3Input, path: str) -> None:
    """
    Check that rendering an EQ3NR model in menu format reproduces its corpus file exactly.

    @param eq3  The model
    @param path The path of the corpus file, relative to the menu-format corpus
    """
    expected = (MENU_DIR / path).read_text()
    actual = render_eq3(eq3)
    assert actual.splitlines() == expected.splitlines()
    assert actual == expected


@pytest.mark.parametrize(("eq6", "path"), EQ6_GOLDEN)
def test_render_eq6_matches_corpus(eq6: Eq6Input, path: str) -> None:
    """
    Check that rendering an EQ6 model in menu format reproduces its corpus file exactly.

    The model's bottom half is taken from the corpus file itself, so this checks the top half and that the bottom half
    is written verbatim.

    @param eq6  The model
    @param path The path of the corpus file, relative to the menu-format corpus
    """
    expected = (MENU_DIR / path).read_text()
    actual = render_eq6(eq6)
    assert actual.splitlines() == expected.splitlines()
    assert actual == expected


def with_compact_bottom_half(problem: Eq6Problem) -> Eq6Problem:
    """
    Copy a problem, marking its bottom half as compact format.

    @param problem The problem

    @return The copy, whose bottom half has the same text but compact format
    """
    return msgspec.structs.replace(
        problem,
        bottom_half=RawBottomHalf(text=problem.bottom_half.text, format=InputFormat.COMPACT),
    )


def test_render_eq6_rejects_compact_bottom_half() -> None:
    """Check that rendering an EQ6 problem whose bottom half is compact format raises `ValueError`, naming it."""
    eq6 = Eq6Input(problems=(with_compact_bottom_half(CRISQTZ.problems[0]),))
    with pytest.raises(ValueError, match="problem 1: a compact bottom half cannot be written in menu format"):
        _ = render_eq6(eq6)


def test_render_eq6_rejects_compact_bottom_half_in_stack() -> None:
    """Check that a compact bottom half in the second of two stacked problems is caught and named."""
    problem = CRISQTZ.problems[0]
    eq6 = Eq6Input(problems=(problem, with_compact_bottom_half(problem)))
    with pytest.raises(ValueError, match="problem 2: a compact bottom half"):
        _ = render_eq6(eq6)
