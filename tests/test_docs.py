"""
Test that the Python examples in the README and the user guide run.

The examples of a page build on one another, as in an interactive session, and the user guide's pages build on the
pages before them, so the examples are run in order in a single namespace and working directory. Where an example
relies on something that the documentation leaves to the reader, such as an input file it does not write, a short
setup step runs before it. An example that only defines a coroutine function is followed by a step that runs it.

Each example is compiled with the path of its page and its line numbers, so that a traceback points at the page.
"""

from __future__ import annotations

import shutil
from pathlib import Path
from typing import TYPE_CHECKING

import pytest

from eq36 import eqpt
from tests.eqpt_reference import DATA_DIR as DATA0_DIR

if TYPE_CHECKING:
    from collections.abc import Iterable

pytestmark = pytest.mark.e2e

## The root of the repository
ROOT = Path(__file__).parent.parent

## The pages of the user guide, in the order in which their examples build on one another
USER_GUIDE = [ROOT / "docs" / "inputs.md", ROOT / "docs" / "running.md", ROOT / "docs" / "outputs.md"]

## The setup steps to run before an example, keyed by the page, relative to `ROOT`, and the (1-based) index of the
## example on the page
BEFORE = {
    # The page writes nacl.3i and then reads the PICKUP file that EQ3NR writes for it.
    ("docs/inputs.md", 2): 'import eq36\neq36.eq3nr("cmp.d1", "nacl.3i")',
    # The example runs EQ3NR on two input files that no example writes.
    ("docs/running.md", 6): 'import shutil\nshutil.copy("nacl.3i", "kcl.3i")\nshutil.copy("nacl.3i", "cacl2.3i")',
    # The example chains a second solution that no example defines.
    ("docs/running.md", 7): "other_solution = solution",
}

## The steps to run after an example that only defines a coroutine function, keyed as `BEFORE`
AFTER = {
    ("docs/running.md", 7): "chains = asyncio.run(main())",
    ("docs/running.md", 8): "limited = asyncio.run(main([solution, solution]))",
}


def python_examples(path: Path) -> list[tuple[int, str]]:
    """
    Extract the Python examples from a Markdown page, the fenced code blocks marked `python`.

    @param path The path of the page

    @return The line number of the first line of each example, and its code, in the order they appear
    """
    examples: list[tuple[int, str]] = []
    start: int | None = None
    body: list[str] = []
    for number, line in enumerate(path.read_text().splitlines(keepends=True), 1):
        if start is None and line.rstrip() == "```python":
            start = number + 1
            body.clear()
        elif start is not None and line.rstrip() == "```":
            examples.append((start, "".join(body)))
            start = None
        elif start is not None:
            body.append(line)
    return examples


def run_examples(pages: Iterable[Path]) -> None:
    """
    Run the Python examples of pages in order, in one namespace, with the setup steps in `BEFORE` and `AFTER`.

    @param pages The paths of the pages

    @throws AssertionError if a setup step refers to an example that does not exist
    """
    namespace: dict[str, object] = {"__name__": "__docs__"}
    for path in pages:
        page = path.relative_to(ROOT).as_posix()
        examples = python_examples(path)
        steps = {key for key in (*BEFORE, *AFTER) if key[0] == page}
        assert all(1 <= index <= len(examples) for _, index in steps), f"a setup step of {page} has no example"
        for index, (line, code) in enumerate(examples, 1):
            if (page, index) in BEFORE:
                exec(BEFORE[page, index], namespace)  # noqa: S102
            exec(compile("\n" * (line - 1) + code, str(path), "exec"), namespace)  # noqa: S102
            if (page, index) in AFTER:
                exec(AFTER[page, index], namespace)  # noqa: S102


@pytest.fixture
def docs_workdir(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """
    Provide a working directory with the `cmp` database, as `cmp.d0` and the `cmp.d1` that EQPT makes from it.

    @param tmp_path    The pytest temporary directory fixture
    @param monkeypatch The pytest monkeypatch fixture

    @return The working directory
    """
    monkeypatch.chdir(tmp_path)
    _ = shutil.copy(DATA0_DIR / "cmp.d0", "cmp.d0")
    _ = eqpt("cmp.d0")
    return tmp_path


@pytest.mark.usefixtures("docs_workdir")
def test_readme_examples_run() -> None:
    """Check that the Python examples in the README run."""
    run_examples([ROOT / "README.md"])


@pytest.mark.usefixtures("docs_workdir")
def test_user_guide_examples_run() -> None:
    """Check that the Python examples in the user guide run, page after page."""
    run_examples(USER_GUIDE)
