"""
Test that the parsers and input writers give the same results when run concurrently in threads.

The asynchronous runners in `eq36.runners` run the parsers with `asyncio.to_thread`, so several may run at once. With
the GIL, threads interleave; without it, on a free-threaded build, they run in parallel, so any shared mutable state in
the parsers could make concurrent results differ from sequential ones. Each file is processed several times, in a
shuffled order, by a pool of threads, and every result is compared with that of processing the file alone.

`eq36.outputs.data1.read_data1` is not tested, since the Fortran library cannot open the same file on two units at
once.
"""

from __future__ import annotations

import random
from concurrent.futures import ThreadPoolExecutor
from typing import TYPE_CHECKING, cast

import pytest

from eq36.format import InputFormat
from eq36.inputs import dumps_eq3, dumps_eq6
from eq36.outputs import parse_eq3, parse_eq6
from eq36.outputs.pickup import RawBottomHalf
from tests.inputs.problems import BO3BUFS, CRISQTZ, J13WSF, J13WSF_6I
from tests.outputs.helpers import DATA_DIR

if TYPE_CHECKING:
    from collections.abc import Callable, Hashable
    from pathlib import Path

## The number of threads in the pool
THREADS = 8

## The number of times each item is processed concurrently
REPEATS = 4


def outcome(process: Callable[[Hashable], object], item: Hashable) -> tuple[object, ...]:
    """
    Process an item, capturing its result or the error it raises.

    @param process The function to process the item with
    @param item    The item to process

    @return `("result", result)` if `process` returns, or `("error", type, message)` if it raises
    """
    try:
        return ("result", process(item))
    except Exception as err:
        return ("error", type(err), str(err))


def assert_concurrent_matches_sequential(process: Callable[[Hashable], object], items: list[Hashable]) -> None:
    """
    Check that processing items concurrently in threads gives the same outcome as processing each alone.

    @param process The function to process each item with
    @param items   The items to process
    """
    expected = {item: outcome(process, item) for item in items}
    batch = items * REPEATS
    random.Random(0).shuffle(batch)

    def process_one(item: Hashable) -> tuple[object, ...]:
        return outcome(process, item)

    with ThreadPoolExecutor(THREADS) as pool:
        outcomes = list(pool.map(process_one, batch))

    mismatches = [item for item, actual in zip(batch, outcomes, strict=True) if actual != expected[item]]
    assert mismatches == []


def corpus(fmt: InputFormat, pattern: str) -> list[Path]:
    """
    List the files of the `cmp` database in a corpus matching a pattern.

    @param fmt     The format of the corpus
    @param pattern The pattern of the files within the binary's directory, such as `"*.3o"`

    @return The paths of the files, sorted
    """
    return sorted((DATA_DIR / fmt.name.lower()).glob(f"eq*/cmp/{pattern}"))


@pytest.mark.parametrize("fmt", list(InputFormat), ids=lambda fmt: fmt.name.lower())
@pytest.mark.parametrize(
    ("parse", "pattern"),
    [pytest.param(parse_eq3, "*.3o", id="parse_eq3"), pytest.param(parse_eq6, "*.6o", id="parse_eq6")],
)
def test_output_parsers_are_thread_safe(
    parse: Callable[[Path], object], pattern: str, fmt: InputFormat
) -> None:
    """
    Check that parsing output files concurrently in threads gives the same results as parsing each alone.

    @param parse   The parser under test
    @param pattern The pattern of the output files to parse
    @param fmt     The format of the corpus
    """
    files = corpus(fmt, pattern)
    assert files
    assert_concurrent_matches_sequential(parse, files)  # pyrefly: ignore[bad-argument-type]


@pytest.mark.parametrize("fmt", list(InputFormat), ids=lambda fmt: fmt.name.lower())
def test_from_pickup_is_thread_safe(fmt: InputFormat) -> None:
    """
    Check that reading PICKUP files concurrently in threads gives the same results as reading each alone.

    Both EQ3NR and EQ6 PICKUP files are read. Those that `from_pickup` rejects, such as complete EQ6 input files in
    compact format, must raise the same error.

    @param fmt The format of the corpus
    """
    files = corpus(fmt, "*.[36]p")
    assert files
    assert_concurrent_matches_sequential(RawBottomHalf.from_pickup, files)  # pyrefly: ignore[bad-argument-type]


def test_input_writers_are_thread_safe() -> None:
    """Check that writing input files concurrently in threads gives the same text as writing each alone."""
    writers: list[Callable[[], str]] = [
        lambda: dumps_eq3(BO3BUFS),
        lambda: dumps_eq3(J13WSF),
        lambda: dumps_eq6(CRISQTZ),
        lambda: dumps_eq6(J13WSF_6I),
    ]

    def write(index: Hashable) -> str:
        return writers[cast("int", index)]()

    assert_concurrent_matches_sequential(write, list(range(len(writers))))
