"""
Test the menu-format renderer, `eq36.inputs.menu`.

Each hand-built model in `tests.inputs.problems` is rendered in menu format and compared byte for byte with its file in
the menu-format test corpus.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

import pytest

from eq36.inputs.menu import render_eq3
from tests.inputs.problems import BO3BUFS, CALNACL, J13WSF
from tests.outputs.helpers import DATA_DIR

if TYPE_CHECKING:
    from eq36.inputs.eq3 import Eq3Input

## The menu-format test corpus
MENU_DIR = DATA_DIR / "menu"

## The EQ3NR models and the corpus files they reproduce, relative to `MENU_DIR`
EQ3_GOLDEN = [
    pytest.param(J13WSF, "eq3nr/cmp/j13wsf.3i", id="j13wsf"),
    pytest.param(CALNACL, "eq3nr/hmw/calnacl.3i", id="calnacl"),
    pytest.param(BO3BUFS, "eq3nr/cmp/bo3bufs.3i", id="bo3bufs"),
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
