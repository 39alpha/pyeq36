"""
Test that the `eq36` packages import cleanly in any order.

`eq36.inputs.eq6` imports `eq36.outputs.pickup`, and `eq36.runners` imports `eq36`, `eq36.inputs` and `eq36.outputs`,
so an import of one from another must not lead back to a module that is still being initialized. Whether such a cycle
fails depends only on which module is imported first, so each module is imported first, followed by all the others.
Each runs in a fresh interpreter, so that the modules the test suite has already imported cannot hide a cycle.
"""

from __future__ import annotations

import subprocess
import sys
import sysconfig
from pathlib import Path

import pytest

import eq36
from eq36 import commands

## The modules on either side of the dependencies of `eq36.inputs` on `eq36.outputs`, and of `eq36.runners` on the rest
MODULES = [
    "eq36",
    "eq36.commands",
    "eq36.runners",
    "eq36.inputs",
    "eq36.inputs.menu",
    "eq36.inputs.eq6",
    "eq36.outputs",
    "eq36.outputs.pickup",
]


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


def test_eq36_exports_commands() -> None:
    """Check that `eq36` exports exactly what `eq36.commands` exports, and not the runners in `eq36.runners`."""
    assert sorted(eq36.__all__) == sorted(commands.__all__)
    assert all(getattr(eq36, name) is getattr(commands, name) for name in commands.__all__)


@pytest.mark.skipif(
    not sysconfig.get_config_var("Py_GIL_DISABLED"), reason="only a free-threaded build can run without the GIL"
)
def test_gil_stays_disabled() -> None:
    """
    Check that importing every `eq36` module and reading a data1 file leave the GIL disabled on a free-threaded build.

    CPython enables the GIL if it imports an extension module, such as one of a dependency, that does not declare
    itself safe to run without it. Reading a data1 file loads the `libpyeq36` shared library. Each runs in a fresh
    interpreter, so that the modules the test suite has already imported cannot hide an extension that enables the GIL.
    """
    data1 = Path(__file__).parent.parent / "eq36" / "test" / "data" / "eqpt" / "cmp.d1"
    script = "; ".join(
        [
            "import sys",
            f"import {', '.join(MODULES)}",
            "import eq36.async_commands, eq36.async_runners, eq36.lib, eq36.outputs.data1",
            f"eq36.outputs.data1.read_data1({str(data1)!r})",
            "print(sys._is_gil_enabled())",
        ]
    )
    result = subprocess.run([sys.executable, "-c", script], capture_output=True, text=True, check=False)

    assert result.returncode == 0, result.stderr
    assert result.stdout.strip() == "False", result.stderr
