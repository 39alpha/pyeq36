"""
Test that the `eq36` packages import cleanly in any order.

`eq36.inputs.eq6` imports `eq36.outputs.pickup`, so an import of one package from the other must not lead back to a
module that is still being initialized. Whether such a cycle fails depends only on which module is imported first, so
each module is imported first, followed by all the others. Each runs in a fresh interpreter, so that the modules the
test suite has already imported cannot hide a cycle.
"""

from __future__ import annotations

import subprocess
import sys

import pytest

## The modules on either side of the dependency of `eq36.inputs` on `eq36.outputs`
MODULES = ["eq36.inputs", "eq36.inputs.menu", "eq36.inputs.eq6", "eq36.outputs", "eq36.outputs.pickup"]


@pytest.mark.parametrize("first", MODULES)
def test_import_first(first: str) -> None:
    """
    Check that importing a module first, then all the others, in a fresh interpreter succeeds.

    @param first The module imported first
    """
    modules = ", ".join([first, *(module for module in MODULES if module != first)])
    result = subprocess.run(
        [sys.executable, "-c", f"import {modules}"],
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, result.stderr
