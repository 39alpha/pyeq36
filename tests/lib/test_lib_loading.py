"""
Test that `eq36.lib` loads the library when it is first used, rather than when it is imported.

The tests that import afresh remove `eq36.lib` (and `eq36.outputs.data1`) from `sys.modules`, so that it is imported
while its dependencies are patched. The original modules are restored afterwards. If the library cannot be found or
loaded, or lacks a subroutine, the first read raises a `RuntimeError` caused by the original error.
"""

from __future__ import annotations

import ctypes
import errno
import importlib
import shutil
import sys
import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import TYPE_CHECKING, NoReturn

import pytest

from eq36 import lib, paths
from eq36.outputs.data1 import Data1, read_data1

if TYPE_CHECKING:
    from collections.abc import Callable

## The path at which the library is "found" when `get_libpath` is patched
LIBPATH = Path("lib", "libpyeq36.so")


def found_libpath(_lib: str | Path) -> Path:
    """
    Stand in for `get_libpath`, pretending that the library is found.

    @param _lib The name of the library to search for (ignored)

    @return `LIBPATH`
    """
    return LIBPATH


class SymbollessLibrary:
    """
    Stand in for a `CDLL` which has no symbols, as if it was built with different name mangling.

    Like `CDLL`, looking up a symbol either as an attribute or by subscript
    raises an `AttributeError`.
    """

    def __getattr__(self, name: str) -> NoReturn:
        """
        Fail to look up a symbol as an attribute.

        @param name The name of the symbol

        @throws AttributeError always
        """
        msg = f"undefined symbol: {name}"
        raise AttributeError(msg)

    def __getitem__(self, name: str) -> NoReturn:
        """
        Fail to look up a symbol by subscript.

        @param name The name of the symbol

        @throws AttributeError always
        """
        return self.__getattr__(name)


def missing_library(monkeypatch: pytest.MonkeyPatch) -> BaseException:
    """
    Patch `get_libpath` to raise a `FileNotFoundError`, as it does if the library is missing.

    @param monkeypatch The pytest monkeypatch fixture

    @return The error that `get_libpath` raises
    """
    error = FileNotFoundError(errno.ENOENT, "library not found", str(LIBPATH))

    def get_libpath(_lib: str | Path) -> Path:
        raise error

    monkeypatch.setattr(paths, "get_libpath", get_libpath)
    return error


def unloadable_library(monkeypatch: pytest.MonkeyPatch) -> BaseException:
    """
    Patch `CDLL` to raise an `OSError`, as it does if the library cannot be loaded.

    @param monkeypatch The pytest monkeypatch fixture

    @return The error that `CDLL` raises
    """
    error = OSError("libgfortran.so.5: cannot open shared object file")

    def cdll(_name: str) -> object:
        raise error

    monkeypatch.setattr(paths, "get_libpath", found_libpath)
    monkeypatch.setattr(ctypes, "CDLL", cdll)
    return error


def missing_symbol(monkeypatch: pytest.MonkeyPatch) -> BaseException:
    """
    Patch `CDLL` to return a library without symbols, as if it was built with different name mangling.

    @param monkeypatch The pytest monkeypatch fixture

    @return The error raised when a symbol is looked up
    """
    library = SymbollessLibrary()

    def cdll(_name: str) -> object:
        return library

    monkeypatch.setattr(paths, "get_libpath", found_libpath)
    monkeypatch.setattr(ctypes, "CDLL", cdll)
    try:
        _ = library["__pyeq36_data1_MOD_openin"]
    except AttributeError as error:
        return error
    msg = "the patched library unexpectedly has a symbol"
    raise AssertionError(msg)


@pytest.fixture
def fresh_import(monkeypatch: pytest.MonkeyPatch) -> None:
    """
    Remove `eq36.lib` and `eq36.outputs.data1` from `sys.modules` until the test ends.

    @param monkeypatch The pytest monkeypatch fixture
    """
    for name in ["eq36.lib", "eq36.outputs.data1"]:
        monkeypatch.delitem(sys.modules, name, raising=False)


## The failures to load the library, each patching its loading to fail and returning the expected cause
FAILURES = [
    pytest.param(missing_library, id="missing"),
    pytest.param(unloadable_library, id="unloadable"),
    pytest.param(missing_symbol, id="missing-symbol"),
]

## The modules which read data1 files with the library, with the name of their reading function
READERS = [
    pytest.param("eq36.lib", "read_raw_data1", id="eq36.lib"),
    pytest.param("eq36.outputs.data1", "read_data1", id="eq36.outputs.data1"),
]


@pytest.mark.usefixtures("fresh_import")
@pytest.mark.parametrize("failure", FAILURES)
@pytest.mark.parametrize(("module", "reader"), READERS)
def test_import_does_not_load_library(
    monkeypatch: pytest.MonkeyPatch,
    failure: Callable[[pytest.MonkeyPatch], BaseException],
    module: str,
    reader: str,  # noqa: ARG001
) -> None:
    """
    Ensure that a module which reads data1 files can be imported even if the library cannot be loaded.

    @param monkeypatch The pytest monkeypatch fixture
    @param failure     A function which patches the loading of the library to fail
    @param module      The name of the module to import
    @param reader      The name of the reading function of the module (unused)
    """
    _ = failure(monkeypatch)
    _ = importlib.import_module(module)


@pytest.mark.usefixtures("fresh_import")
@pytest.mark.parametrize("failure", FAILURES)
@pytest.mark.parametrize(("module", "reader"), READERS)
def test_read_raises_runtime_error(
    monkeypatch: pytest.MonkeyPatch,
    failure: Callable[[pytest.MonkeyPatch], BaseException],
    module: str,
    reader: str,
) -> None:
    """
    Ensure that reading a data1 file raises a `RuntimeError`, caused by the original error, if the library cannot load.

    The library is loaded before the file is opened, so the file need not exist.

    @param monkeypatch The pytest monkeypatch fixture
    @param failure     A function which patches the loading of the library to fail, returning the expected cause
    @param module      The name of the module to import
    @param reader      The name of the reading function to call
    """
    cause = failure(monkeypatch)
    read = getattr(importlib.import_module(module), reader)

    with pytest.raises(RuntimeError) as excinfo:
        _ = read("missing.d1")

    assert excinfo.value.__cause__ is not None
    assert type(excinfo.value.__cause__) is type(cause)
    assert str(excinfo.value.__cause__) == str(cause)


class Symbol:
    """Stand in for a symbol of a `CDLL`, whose argument and return types can be set."""

    ## The `ctypes` types of the arguments
    argtypes: object = None
    ## The `ctypes` type of the return value
    restype: object = None


class CountingLibrary:
    """Stand in for a `CDLL`, counting the lookups of each symbol."""

    def __init__(self) -> None:
        """Construct a library which has looked up no symbols."""
        ## The number of lookups of each symbol, by name
        self.lookups: dict[str, int] = {}

    def __getitem__(self, name: str) -> Symbol:
        """
        Look up a symbol by subscript, counting the lookup.

        @param name The name of the symbol

        @return A new symbol
        """
        self.lookups[name] = self.lookups.get(name, 0) + 1
        return Symbol()


def test_library_and_symbols_are_loaded_once(monkeypatch: pytest.MonkeyPatch) -> None:
    """
    Ensure that a `Lib` loads the library, and looks up each symbol, only once, and sets the symbol's types.

    @param monkeypatch The pytest monkeypatch fixture
    """
    library = CountingLibrary()
    loads: list[str] = []

    def cdll(name: str) -> CountingLibrary:
        loads.append(name)
        return library

    monkeypatch.setattr(lib, "get_libpath", found_libpath)
    monkeypatch.setattr(lib, "CDLL", cdll)
    native = lib.Lib()

    assert loads == []
    first = native.open_data1
    assert native.open_data1 is first
    _ = native.close_data1

    assert loads == [str(LIBPATH)]
    assert library.lookups == {"__pyeq36_data1_MOD_openin": 1, "__pyeq36_data1_MOD_closein": 1}
    assert isinstance(first, Symbol)
    assert first.argtypes is not None
    assert first.restype is None


def test_failed_load_is_retried(monkeypatch: pytest.MonkeyPatch) -> None:
    """
    Ensure that a `Lib` tries to load the library again after a failure, rather than remembering the failure.

    @param monkeypatch The pytest monkeypatch fixture
    """
    library = CountingLibrary()
    error = OSError("libgfortran.so.5: cannot open shared object file")
    outcomes: list[BaseException | CountingLibrary] = [error, library]

    def cdll(_name: str) -> CountingLibrary:
        outcome = outcomes.pop(0)
        if isinstance(outcome, BaseException):
            raise outcome
        return outcome

    monkeypatch.setattr(lib, "get_libpath", found_libpath)
    monkeypatch.setattr(lib, "CDLL", cdll)
    native = lib.Lib()

    with pytest.raises(RuntimeError, match="could not load libpyeq36"):
        _ = native.open_data1
    _ = native.open_data1

    assert library.lookups == {"__pyeq36_data1_MOD_openin": 1}


## The number of threads that use a `Lib` for the first time at once
THREADS = 8

## The symbols of each subroutine of a `Lib`, by the name of its property
SUBROUTINES = {
    "open_data1": "__pyeq36_data1_MOD_openin",
    "close_data1": "__pyeq36_data1_MOD_closein",
    "read_header": "__pyeq36_data1_MOD_indath",
    "read_body": "__pyeq36_data1_MOD_indata",
}


def run_at_once(task: Callable[[], object], threads: int = THREADS) -> list[object]:
    """
    Run a task in several threads, released together by a barrier so that they overlap as much as possible.

    @param task    The task to run in each thread
    @param threads The number of threads

    @return The result of each thread, or the exception it raised
    """
    barrier = threading.Barrier(threads)

    def run() -> object:
        _ = barrier.wait()
        try:
            return task()
        except Exception as err:
            return err

    def run_one(_index: int) -> object:
        return run()

    with ThreadPoolExecutor(threads) as pool:
        return list(pool.map(run_one, range(threads)))


@pytest.mark.parametrize("attempt", range(20))
def test_concurrent_first_use_loads_working_subroutines(monkeypatch: pytest.MonkeyPatch, attempt: int) -> None:
    """
    Ensure that threads using a new `Lib` for the first time at once all get working subroutines from one library.

    `functools.cached_property` does not lock, so on a free-threaded build several threads may load the library, or
    look up a subroutine, at once. Every thread must get each subroutine, at its address in the library, with its
    argument types set, and every load must return the same underlying library. The race is not deterministic, so it is
    attempted several times.

    @param monkeypatch The pytest monkeypatch fixture
    @param attempt     The number of the attempt (unused)
    """
    _ = attempt
    loads: list[ctypes.CDLL] = []
    lock = threading.Lock()
    real_cdll = lib.CDLL

    def cdll(name: str) -> ctypes.CDLL:
        library = real_cdll(name)
        with lock:
            loads.append(library)
        return library

    monkeypatch.setattr(lib, "CDLL", cdll)
    native = lib.Lib()

    def use() -> dict[str, tuple[int | None, bool]]:
        subroutines = {name: getattr(native, name) for name in SUBROUTINES}
        return {
            name: (ctypes.cast(subroutine, ctypes.c_void_p).value, bool(subroutine.argtypes))
            for name, subroutine in subroutines.items()
        }

    results = run_at_once(use)

    assert [result for result in results if isinstance(result, Exception)] == []
    assert loads
    assert len({library._handle for library in loads}) == 1  # noqa: SLF001
    expected = {
        name: (ctypes.cast(loads[0][symbol], ctypes.c_void_p).value, True) for name, symbol in SUBROUTINES.items()
    }
    assert all(result == expected for result in results)


@pytest.mark.parametrize("attempt", range(3))
def test_concurrent_first_reads_of_distinct_files(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, attempt: int
) -> None:
    """
    Ensure that threads reading distinct data1 files at once, with a library not yet loaded, read them correctly.

    The module's `Lib` is replaced with a new one, so the threads' first reads load the library and its subroutines at
    once. Each thread reads its own copy of `cmp.d1`, and every result must match a sequential read made afterwards.

    @param monkeypatch The pytest monkeypatch fixture
    @param tmp_path    A temporary directory for the copies of the data1 file
    @param attempt     The number of the attempt (unused)
    """
    _ = attempt
    source = Path(__file__).parent.parent.parent / "eq36" / "test" / "data" / "eqpt" / "cmp.d1"
    copies = [tmp_path / f"copy{n}.d1" for n in range(THREADS)]
    for copy in copies:
        _ = shutil.copy(source, copy)
    monkeypatch.setattr(lib, "_libeq36", lib.Lib())
    files = iter(copies)
    files_lock = threading.Lock()

    def read() -> Data1:
        with files_lock:
            path = next(files)
        return read_data1(path)

    results = run_at_once(read)

    assert [result for result in results if isinstance(result, Exception)] == []
    expected = read_data1(source)
    assert all(result == expected for result in results)
