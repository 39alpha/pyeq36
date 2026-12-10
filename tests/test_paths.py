"""Test the path resolution utilities in `eq36.paths`."""

import errno
import os
import re
import sys
from pathlib import Path, PureWindowsPath

import pytest

from eq36 import paths
from eq36.paths import (
    MAX_FILEPATH_BYTES,
    as_posix,
    check_filepath,
    check_filepath_compatibility,
    get_bin,
    get_execpath,
    get_lib,
    get_libpath,
    remove_exe,
    standardize_path,
)
from tests.ansi import ANSI_UNENCODABLE, NON_ASCII, ansi_encodable, requires_non_ascii
from tests.runs import TOO_LONG


def test_get_bin() -> None:
    """Ensure that `get_bin` returns the package `bin` directory."""
    assert str(get_bin()).endswith(str(Path("eq36", "bin")))


@pytest.mark.parametrize("executable", ["eqpt", "eq3nr", "eq6"])
def test_executable_paths_are_found(executable: str) -> None:
    """
    Ensure that executables are found.

    On Windows, the path is expected to have an `.exe` suffix.

    @param executable The name of the EQ3/6 executable to find
    """
    expected = executable if not sys.platform.startswith("win") else (executable + ".exe")
    assert str(get_execpath(executable)).endswith(str(Path("eq36", "bin", expected)))


def test_get_bin_raises_if_missing(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """
    Ensure that `get_bin` raises a `FileNotFoundError`, naming the path, if the `bin` directory does not exist.

    @param monkeypatch The pytest monkeypatch fixture
    @param tmp_path    A temporary directory without a `bin` subdirectory
    """
    monkeypatch.setattr(paths, "__file__", str(tmp_path / "paths.py"))
    with pytest.raises(FileNotFoundError, match="does not exist") as excinfo:
        _ = get_bin()

    assert excinfo.value.errno == errno.ENOENT
    assert excinfo.value.filename == str((tmp_path / "bin").resolve())
    assert str(excinfo.value).count(repr(excinfo.value.filename)) == 1
    assert "EQ36_BIN" not in str(excinfo.value)


def test_get_bin_raises_if_not_a_directory(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """
    Ensure that `get_bin` raises a `NotADirectoryError`, naming the path, if the `bin` path is a file.

    @param monkeypatch The pytest monkeypatch fixture
    @param tmp_path    A temporary directory in which `bin` is a file
    """
    (tmp_path / "bin").touch()
    monkeypatch.setattr(paths, "__file__", str(tmp_path / "paths.py"))
    with pytest.raises(NotADirectoryError, match="is not a directory") as excinfo:
        _ = get_bin()

    assert str((tmp_path / "bin").resolve()) in str(excinfo.value)
    assert "EQ36_BIN" not in str(excinfo.value)


def test_get_execpath_raises_if_bin_is_missing(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """
    Ensure that `get_execpath` raises a `FileNotFoundError` if the `bin` directory does not exist.

    @param monkeypatch The pytest monkeypatch fixture
    @param tmp_path    A temporary directory without a `bin` subdirectory
    """
    monkeypatch.setattr(paths, "__file__", str(tmp_path / "paths.py"))
    with pytest.raises(FileNotFoundError, match="does not exist"):
        _ = get_execpath("eqpt")


def test_get_execpath_raises_if_not_found() -> None:
    """Ensure that `get_execpath` raises a `FileNotFoundError`, naming the path, if the executable does not exist."""
    with pytest.raises(FileNotFoundError, match="command not found") as excinfo:
        _ = get_execpath("not-an-eq36-executable")

    assert excinfo.value.errno == errno.ENOENT
    assert Path(excinfo.value.filename).name.startswith("not-an-eq36-executable")
    assert str(excinfo.value).count(repr(excinfo.value.filename)) == 1


@pytest.mark.skipif(sys.platform.startswith("win"), reason="the executables are suffixed on windows")
@pytest.mark.parametrize("executable", ["eqpt", "eqpt.exe"])
def test_get_execpath_adds_exe_suffix_on_windows(monkeypatch: pytest.MonkeyPatch, executable: str) -> None:
    """
    Ensure that `get_execpath` searches for an `.exe` suffixed executable on Windows.

    The platform is faked, so the unsuffixed executable that is installed is
    not found; the error's `filename` reveals which file was searched for. A
    command which is already suffixed should not be suffixed again.

    @param monkeypatch The pytest monkeypatch fixture
    @param executable  The name of the command to search for
    """
    monkeypatch.setattr(sys, "platform", "win32")
    with pytest.raises(FileNotFoundError, match="command not found") as excinfo:
        _ = get_execpath(executable)

    assert Path(excinfo.value.filename).name == "eqpt.exe"


## The suffix of executables on the current platform
EXE_SUFFIX = ".exe" if sys.platform.startswith("win") else ""


def test_get_bin_uses_eq36_bin(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """
    Ensure that `get_bin` returns the directory given by `EQ36_BIN`.

    @param monkeypatch The pytest monkeypatch fixture
    @param tmp_path    A temporary directory to use as the `bin` directory
    """
    monkeypatch.setenv("EQ36_BIN", str(tmp_path))
    assert get_bin() == tmp_path.resolve()


def test_get_bin_ignores_empty_eq36_bin(monkeypatch: pytest.MonkeyPatch) -> None:
    """
    Ensure that `get_bin` returns the bundled `bin` directory if `EQ36_BIN` is empty.

    @param monkeypatch The pytest monkeypatch fixture
    """
    monkeypatch.setenv("EQ36_BIN", "")
    assert get_bin() == (Path(paths.__file__).parent / "bin").resolve()


def test_get_bin_expands_user_in_eq36_bin(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """
    Ensure that `~` in `EQ36_BIN` is expanded to the user's home directory.

    @param monkeypatch The pytest monkeypatch fixture
    @param tmp_path    A temporary directory to use as the home directory
    """
    (tmp_path / "bin").mkdir()
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("USERPROFILE", str(tmp_path))
    monkeypatch.setenv("EQ36_BIN", str(Path("~", "bin")))
    assert get_bin() == (tmp_path / "bin").resolve()


def test_get_bin_resolves_relative_eq36_bin(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """
    Ensure that a relative `EQ36_BIN` is resolved against the current working directory.

    @param monkeypatch The pytest monkeypatch fixture
    @param tmp_path    A temporary directory to use as the working directory
    """
    (tmp_path / "bin").mkdir()
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("EQ36_BIN", "bin")
    assert get_bin() == (tmp_path / "bin").resolve()


@pytest.mark.parametrize(
    ("name", "error", "match"),
    [
        ("missing", FileNotFoundError, "from EQ36_BIN does not exist"),
        ("file", NotADirectoryError, "from EQ36_BIN is not a directory"),
    ],
)
def test_get_bin_raises_if_eq36_bin_is_not_a_directory(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    name: str,
    error: type[OSError],
    match: str,
) -> None:
    """
    Ensure that `get_bin` raises an appropriate `OSError`, naming `EQ36_BIN`, if `EQ36_BIN` is not a directory.

    @param monkeypatch The pytest monkeypatch fixture
    @param tmp_path    A temporary directory in which `file` (but not `missing`) exists
    @param name        The name of the path, within `tmp_path`, to use as `EQ36_BIN`
    @param error       The type of error expected
    @param match       A pattern the error message is expected to match
    """
    (tmp_path / "file").touch()
    monkeypatch.setenv("EQ36_BIN", str(tmp_path / name))
    with pytest.raises(error, match=match):
        _ = get_bin()


@pytest.mark.skipif(sys.platform.startswith("win"), reason="`~user` does not fail to expand on Windows")
def test_get_bin_raises_if_eq36_bin_cannot_be_expanded(monkeypatch: pytest.MonkeyPatch) -> None:
    """
    Ensure that `get_bin` raises a `FileNotFoundError`, naming `EQ36_BIN`, if `EQ36_BIN` cannot be expanded.

    `Path.expanduser` raises a `RuntimeError` for `~user` if the user is
    unknown; this is the cause of the raised error.

    @param monkeypatch The pytest monkeypatch fixture
    """
    path = "~not-an-eq36-user/bin"
    monkeypatch.setenv("EQ36_BIN", path)
    with pytest.raises(FileNotFoundError, match="from EQ36_BIN does not exist") as excinfo:
        _ = get_bin()

    assert excinfo.value.errno == errno.ENOENT
    assert excinfo.value.filename == path
    assert isinstance(excinfo.value.__cause__, RuntimeError)


def test_get_execpath_uses_eq36_bin(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """
    Ensure that `get_execpath` finds executables in the directory given by `EQ36_BIN`.

    @param monkeypatch The pytest monkeypatch fixture
    @param tmp_path    A temporary directory to use as the `bin` directory
    """
    executable = tmp_path / f"eqpt{EXE_SUFFIX}"
    executable.touch()
    monkeypatch.setenv("EQ36_BIN", str(tmp_path))
    assert get_execpath("eqpt") == executable.resolve()


def test_get_execpath_searches_subdirectories(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """
    Ensure that `get_execpath` searches the subdirectory of `bin` given by the parent of the command.

    @param monkeypatch The pytest monkeypatch fixture
    @param tmp_path    A temporary directory to use as the `bin` directory
    """
    (tmp_path / "tools").mkdir()
    executable = tmp_path / "tools" / f"eqpt{EXE_SUFFIX}"
    executable.touch()
    monkeypatch.setenv("EQ36_BIN", str(tmp_path))
    assert get_execpath(Path("tools", "eqpt")) == executable.resolve()


def test_get_execpath_ignores_case_of_exe_suffix(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """
    Ensure that, on Windows, `get_execpath` does not add `.exe` to a command already suffixed in another case.

    The platform is faked, so the command must be found as given rather than
    with a second suffix, i.e. `eqpt.EXE.exe`.

    @param monkeypatch The pytest monkeypatch fixture
    @param tmp_path    A temporary directory to use as the `bin` directory
    """
    executable = tmp_path / "eqpt.EXE"
    executable.touch()
    monkeypatch.setenv("EQ36_BIN", str(tmp_path))
    monkeypatch.setattr(sys, "platform", "win32")
    assert get_execpath("eqpt.EXE") == executable.resolve()


def test_get_execpath_raises_if_not_in_eq36_bin(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """
    Ensure that `get_execpath` raises a `FileNotFoundError` if the executable is not in the `EQ36_BIN` directory.

    @param monkeypatch The pytest monkeypatch fixture
    @param tmp_path    An empty temporary directory to use as the `bin` directory
    """
    monkeypatch.setenv("EQ36_BIN", str(tmp_path))
    with pytest.raises(FileNotFoundError, match="command not found"):
        _ = get_execpath("eqpt")


@pytest.mark.parametrize(
    ("path", "expected"),
    [
        (Path("eqpt.exe"), Path("eqpt")),
        (Path("eqpt.EXE"), Path("eqpt")),
        (Path("bin", "eqpt.exe"), Path("bin", "eqpt")),
        (Path("eqpt"), Path("eqpt")),
        (Path("eqpt.txt"), Path("eqpt.txt")),
    ],
)
def test_remove_exe(path: Path, expected: Path) -> None:
    """
    Ensure that `remove_exe` removes an `.exe` suffix, ignoring case, and leaves other paths unchanged.

    @param path     The path from which to remove the suffix
    @param expected The expected path
    """
    assert remove_exe(path) == expected


def test_get_lib() -> None:
    """Ensure that `get_lib` returns the package `lib` directory."""
    assert get_lib() == (Path(paths.__file__).parent / "lib").resolve()


def test_get_lib_raises_if_missing(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """
    Ensure that `get_lib` raises a `FileNotFoundError`, naming the path, if the `lib` directory does not exist.

    @param monkeypatch The pytest monkeypatch fixture
    @param tmp_path    A temporary directory without a `lib` subdirectory
    """
    monkeypatch.setattr(paths, "__file__", str(tmp_path / "paths.py"))
    with pytest.raises(FileNotFoundError, match="does not exist") as excinfo:
        _ = get_lib()

    assert excinfo.value.errno == errno.ENOENT
    assert excinfo.value.filename == str((tmp_path / "lib").resolve())
    assert str(excinfo.value).count(repr(excinfo.value.filename)) == 1


def test_get_lib_raises_if_not_a_directory(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """
    Ensure that `get_lib` raises a `NotADirectoryError`, naming the path, if the `lib` path is a file.

    @param monkeypatch The pytest monkeypatch fixture
    @param tmp_path    A temporary directory in which `lib` is a file
    """
    (tmp_path / "lib").touch()
    monkeypatch.setattr(paths, "__file__", str(tmp_path / "paths.py"))
    with pytest.raises(NotADirectoryError, match="is not a directory") as excinfo:
        _ = get_lib()

    assert str((tmp_path / "lib").resolve()) in str(excinfo.value)


## The suffix of shared libraries on the current platform
LIB_SUFFIX = ".dll" if sys.platform.startswith("win") else ".dylib" if sys.platform == "darwin" else ".so"


def test_get_libpath_finds_pyeq36() -> None:
    """Ensure that `get_libpath` finds the bundled `pyeq36` library."""
    assert get_libpath("pyeq36") == get_lib() / f"libpyeq36{LIB_SUFFIX}"


@pytest.fixture
def lib_dir(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Path:
    """
    Make `get_lib` return an empty temporary `lib` directory.

    @param monkeypatch The pytest monkeypatch fixture
    @param tmp_path    A temporary directory in which to create the `lib` directory

    @return The resolved `lib` directory
    """
    monkeypatch.setattr(paths, "__file__", str(tmp_path / "paths.py"))
    lib = tmp_path / "lib"
    lib.mkdir()
    return lib.resolve()


@pytest.mark.parametrize(
    ("platform", "lib", "expected"),
    [
        ("linux", "pyeq36", "libpyeq36.so"),
        ("linux", "libpyeq36", "libpyeq36.so"),
        ("linux", "pyeq36.so", "libpyeq36.so"),
        ("linux", "libpyeq36.so", "libpyeq36.so"),
        ("linux", Path("pyeq36"), "libpyeq36.so"),
        ("darwin", "pyeq36", "libpyeq36.dylib"),
        ("darwin", "libpyeq36.dylib", "libpyeq36.dylib"),
        ("win32", "pyeq36", "libpyeq36.dll"),
        ("win32", "pyeq36.dll", "libpyeq36.dll"),
        ("freebsd14", "pyeq36", "libpyeq36"),
    ],
)
def test_get_libpath_names_library_for_platform(
    monkeypatch: pytest.MonkeyPatch,
    lib_dir: Path,
    platform: str,
    lib: str | Path,
    expected: str,
) -> None:
    """
    Ensure that `get_libpath` adds the `lib` prefix and the platform's suffix only where they are missing.

    On unrecognized platforms, no suffix is added.

    @param monkeypatch The pytest monkeypatch fixture
    @param lib_dir     The temporary `lib` directory
    @param platform    The value of `sys.platform`
    @param lib         The name of the library to search for
    @param expected    The expected filename of the library
    """
    (lib_dir / expected).touch()
    monkeypatch.setattr(sys, "platform", platform)
    assert get_libpath(lib) == lib_dir / expected


def test_get_libpath_searches_subdirectories(monkeypatch: pytest.MonkeyPatch, lib_dir: Path) -> None:
    """
    Ensure that `get_libpath` searches the subdirectory of `lib` given by the parent of the library name.

    @param monkeypatch The pytest monkeypatch fixture
    @param lib_dir     The temporary `lib` directory
    """
    (lib_dir / "sub").mkdir()
    (lib_dir / "sub" / "libpyeq36.so").touch()
    monkeypatch.setattr(sys, "platform", "linux")
    assert get_libpath(Path("sub", "pyeq36")) == lib_dir / "sub" / "libpyeq36.so"


def test_get_libpath_raises_if_not_found(lib_dir: Path) -> None:
    """
    Ensure that `get_libpath` raises a `FileNotFoundError`, naming the path, if the library is not in `lib`.

    @param lib_dir The (empty) temporary `lib` directory
    """
    with pytest.raises(FileNotFoundError, match="library not found") as excinfo:
        _ = get_libpath("pyeq36")

    assert excinfo.value.errno == errno.ENOENT
    assert Path(excinfo.value.filename).parent == lib_dir
    assert str(excinfo.value).count(repr(excinfo.value.filename)) == 1


def test_get_libpath_raises_if_lib_is_missing(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """
    Ensure that `get_libpath` raises a `FileNotFoundError` if the `lib` directory does not exist.

    @param monkeypatch The pytest monkeypatch fixture
    @param tmp_path    A temporary directory without a `lib` subdirectory
    """
    monkeypatch.setattr(paths, "__file__", str(tmp_path / "paths.py"))
    with pytest.raises(FileNotFoundError) as excinfo:
        _ = get_libpath("pyeq36")

    assert excinfo.value.filename == str((tmp_path / "lib").resolve())


@pytest.mark.parametrize(
    "filepath",
    [
        "ok.d1",
        Path("dir", "ok.d1"),
        pytest.param(f"{NON_ASCII}.d1", marks=requires_non_ascii),
        pytest.param(Path(NON_ASCII, f"{NON_ASCII}.d1"), marks=requires_non_ascii),
    ],
)
def test_check_filepath_compatibility_returns_string(filepath: str | Path) -> None:
    """
    Ensure that `check_filepath_compatibility` returns an encodable filepath as a string.

    The non-ASCII filepaths are skipped if the ANSI code page cannot represent them.

    @param filepath The filepath to check
    """
    assert check_filepath_compatibility(filepath) == str(filepath)


@pytest.mark.parametrize("filepath", [f"{ANSI_UNENCODABLE}.d1", Path(ANSI_UNENCODABLE, "ok.d1")])
def test_check_filepath_compatibility_ignores_ansi_code_page_on_other_platforms(
    monkeypatch: pytest.MonkeyPatch, filepath: str | Path
) -> None:
    """
    Ensure that `check_filepath_compatibility` does not use the ANSI code page on platforms other than Windows.

    @param monkeypatch The pytest monkeypatch fixture
    @param filepath    A filepath which no ANSI code page other than UTF-8 can represent
    """
    monkeypatch.setattr(sys, "platform", "linux")
    assert check_filepath_compatibility(filepath) == str(filepath)


@pytest.mark.skipif(not sys.platform.startswith("win"), reason="the ANSI code page is only used on Windows")
@pytest.mark.skipif(ansi_encodable(ANSI_UNENCODABLE), reason="the ANSI code page is UTF-8")
@pytest.mark.parametrize("filepath", [f"{ANSI_UNENCODABLE}.d1", Path(ANSI_UNENCODABLE, "ok.d1")])
def test_check_filepath_compatibility_raises_on_windows(filepath: str | Path) -> None:
    """
    Ensure that `check_filepath_compatibility` raises `UnicodeEncodeError`, naming the filepath, on Windows.

    @param filepath A filepath which no ANSI code page other than UTF-8 can represent
    """
    with pytest.raises(UnicodeEncodeError) as excinfo:
        _ = check_filepath_compatibility(filepath)

    assert repr(str(filepath)) in str(excinfo.value)
    assert excinfo.value.object == str(filepath)
    assert isinstance(excinfo.value.__cause__, UnicodeEncodeError)


@pytest.mark.skipif(sys.platform.startswith("win"), reason="filepaths are encoded with the ANSI code page on Windows")
@pytest.mark.parametrize("filepath", ["\ud800.d1", Path("\ud800", "ok.d1")])
def test_check_filepath_compatibility_raises_for_unencodable_filepath(filepath: str | Path) -> None:
    """
    Ensure that `check_filepath_compatibility` raises `UnicodeEncodeError`, naming the filepath, on other platforms.

    A lone surrogate that `os.fsencode` cannot map back to a byte cannot be encoded on any filesystem encoding.

    @param filepath A filepath containing a lone surrogate
    """
    with pytest.raises(UnicodeEncodeError) as excinfo:
        _ = check_filepath_compatibility(filepath)

    assert repr(str(filepath)) in str(excinfo.value)
    assert excinfo.value.object == str(filepath)
    assert isinstance(excinfo.value.__cause__, UnicodeEncodeError)


@pytest.mark.parametrize(
    "filepath", ["a" * (MAX_FILEPATH_BYTES - 3) + ".d1", Path("a" * (MAX_FILEPATH_BYTES - 6), "ok.d1")]
)
def test_check_filepath_compatibility_accepts_maximum_length(filepath: str | Path) -> None:
    """
    Ensure that `check_filepath_compatibility` accepts a filepath of exactly `MAX_FILEPATH_BYTES` bytes.

    @param filepath An ASCII filepath of `MAX_FILEPATH_BYTES` bytes
    """
    assert len(str(filepath)) == MAX_FILEPATH_BYTES
    assert check_filepath_compatibility(filepath) == str(filepath)


@pytest.mark.parametrize("filepath", [TOO_LONG, Path("a" * (MAX_FILEPATH_BYTES - 5), "ok.d1")])
def test_check_filepath_compatibility_rejects_long_filepaths(filepath: str | Path) -> None:
    """
    Ensure that `check_filepath_compatibility` raises `ValueError` for a filepath over `MAX_FILEPATH_BYTES` bytes.

    The binaries would otherwise silently truncate it.

    @param filepath An ASCII filepath of `MAX_FILEPATH_BYTES + 1` bytes
    """
    assert len(str(filepath)) == MAX_FILEPATH_BYTES + 1
    with pytest.raises(ValueError, match=str(MAX_FILEPATH_BYTES)):
        _ = check_filepath_compatibility(filepath)


@requires_non_ascii
def test_check_filepath_compatibility_counts_encoded_bytes() -> None:
    """
    Ensure that `check_filepath_compatibility` limits the length of the encoded filepath, not the number of characters.

    The filepath has fewer than `MAX_FILEPATH_BYTES` characters. It is encoded as
    the binaries receive it, with the ANSI code page (`mbcs`) on Windows and
    `os.fsencode` elsewhere, which may take more than one byte per character,
    e.g. two for `NON_ASCII` in UTF-8.
    """
    filepath = NON_ASCII * (MAX_FILEPATH_BYTES // 2 + 1)
    encoded = filepath.encode("mbcs") if sys.platform.startswith("win") else os.fsencode(filepath)

    if len(encoded) > MAX_FILEPATH_BYTES:
        with pytest.raises(ValueError, match=str(MAX_FILEPATH_BYTES)):
            _ = check_filepath_compatibility(filepath)
    else:
        assert check_filepath_compatibility(filepath) == filepath


@pytest.mark.parametrize("filepath", ["ok.d1", Path("dir", "ok.d1"), Path("ok.d1").absolute()])
def test_standardize_path_without_cwd_returns_filepath_unchanged(filepath: str | Path) -> None:
    """
    Ensure that `standardize_path` returns the filepath unchanged, as a string, if no `cwd` is provided.

    On Windows, the directories are separated by `/` rather than a backslash (see `as_posix`).

    @param filepath The filepath to standardize
    """
    assert standardize_path(filepath) == Path(filepath).as_posix()


@pytest.mark.parametrize("cwd", ["out", Path("out"), Path("out").absolute()])
def test_standardize_path_returns_absolute_filepath_unchanged(tmp_path: Path, cwd: str | Path) -> None:
    """
    Ensure that `standardize_path` returns an absolute filepath unchanged, as a string, if a `cwd` is provided.

    On Windows, the directories are separated by `/` rather than a backslash (see `as_posix`).

    @param tmp_path A temporary directory containing the filepath
    @param cwd      The working directory in which the filepath will be used
    """
    filepath = tmp_path / "dir" / "ok.d1"
    assert standardize_path(filepath, cwd) == filepath.as_posix()


@pytest.mark.parametrize("filepath", ["ok.d1", Path("dir", "ok.d1"), Path("..", "ok.d1")])
@pytest.mark.parametrize("cwd", ["out", Path("out"), Path("..", "out")])
def test_standardize_path_resolves_against_callers_working_directory(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, filepath: str | Path, cwd: str | Path
) -> None:
    """
    Ensure that `standardize_path` makes a relative filepath absolute against the caller's working directory, not `cwd`.

    The result does not depend on `cwd`, which need not exist.

    @param monkeypatch The pytest monkeypatch fixture
    @param tmp_path    A temporary directory to use as the caller's working directory
    @param filepath    The relative filepath to standardize
    @param cwd         The working directory in which the filepath will be used
    """
    monkeypatch.chdir(tmp_path)
    expected = (Path.cwd() / filepath).as_posix()

    assert standardize_path(filepath, cwd) == expected
    assert standardize_path(filepath, Path(cwd).absolute()) == expected


def test_standardize_path_does_not_resolve_symlinks(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """
    Ensure that `standardize_path` keeps symbolic links in the filepath, rather than resolving them.

    @param monkeypatch The pytest monkeypatch fixture
    @param tmp_path    A temporary directory to use as the caller's working directory
    """
    target = tmp_path / "target"
    target.mkdir()
    try:
        (tmp_path / "link").symlink_to(target, target_is_directory=True)
    except OSError as err:
        pytest.skip(f"cannot create a symbolic link: {err}")
    monkeypatch.chdir(tmp_path)

    assert standardize_path(Path("link", "ok.d1"), "out") == (Path.cwd() / "link" / "ok.d1").as_posix()


def test_standardize_path_accepts_maximum_length_once_absolute(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """
    Ensure that `standardize_path` accepts a relative filepath that is exactly `MAX_FILEPATH_BYTES` bytes once absolute.

    @param monkeypatch The pytest monkeypatch fixture
    @param tmp_path    A temporary directory to use as the caller's working directory
    """
    monkeypatch.chdir(tmp_path)
    filepath = "a" * (MAX_FILEPATH_BYTES - len(str(Path.cwd())) - 4) + ".d1"
    expected = (Path.cwd() / filepath).as_posix()

    assert len(expected) == MAX_FILEPATH_BYTES
    assert standardize_path(filepath, "out") == expected


def test_standardize_path_rejects_filepath_too_long_once_absolute(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """
    Ensure that `standardize_path` raises `ValueError`, naming the filepath, if it is too long once absolute.

    The relative filepath is itself short enough, and is accepted if no `cwd`
    is provided. The cause of the error reports the length limit.

    @param monkeypatch The pytest monkeypatch fixture
    @param tmp_path    A temporary directory to use as the caller's working directory
    """
    monkeypatch.chdir(tmp_path)
    filepath = "a" * (MAX_FILEPATH_BYTES - len(str(Path.cwd())) - 3) + ".d1"

    assert len(str(Path.cwd() / filepath)) == MAX_FILEPATH_BYTES + 1
    assert standardize_path(filepath) == filepath
    with pytest.raises(ValueError, match=re.escape(f"failed to standardize path {filepath!r}")) as excinfo:
        _ = standardize_path(filepath, "out")

    assert not isinstance(excinfo.value, UnicodeEncodeError)
    assert isinstance(excinfo.value.__cause__, ValueError)
    assert str(MAX_FILEPATH_BYTES) in str(excinfo.value.__cause__)


@pytest.mark.skipif(sys.platform.startswith("win"), reason="filepaths are encoded with the ANSI code page on Windows")
@pytest.mark.parametrize("filepath", ["\ud800.d1", Path("\ud800", "ok.d1")])
def test_standardize_path_raises_for_unencodable_filepath(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, filepath: str | Path
) -> None:
    """
    Ensure that `standardize_path` raises `UnicodeEncodeError`, naming the filepath, if a `cwd` is provided.

    A lone surrogate that `os.fsencode` cannot map back to a byte cannot be
    encoded on any filesystem encoding. The error keeps its type, rather than
    becoming a plain `ValueError`, and its object is the absolute filepath.

    @param monkeypatch The pytest monkeypatch fixture
    @param tmp_path    A temporary directory to use as the caller's working directory
    @param filepath    A filepath containing a lone surrogate
    """
    monkeypatch.chdir(tmp_path)
    with pytest.raises(UnicodeEncodeError) as excinfo:
        _ = standardize_path(filepath, "out")

    assert f"failed to standardize path {str(filepath)!r}" in str(excinfo.value)
    assert excinfo.value.object == (Path.cwd() / filepath).as_posix()
    assert isinstance(excinfo.value.__cause__, UnicodeEncodeError)


@pytest.mark.skipif(not sys.platform.startswith("win"), reason="the ANSI code page is only used on Windows")
@pytest.mark.skipif(ansi_encodable(ANSI_UNENCODABLE), reason="the ANSI code page is UTF-8")
def test_standardize_path_raises_for_unencodable_working_directory_on_windows(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """
    Ensure that `standardize_path` raises `UnicodeEncodeError` on Windows for an unencodable working directory.

    The relative filepath is itself encodable, and is accepted if no `cwd` is
    provided, but the ANSI code page cannot represent the working directory
    that it is joined to.

    @param monkeypatch The pytest monkeypatch fixture
    @param tmp_path    A temporary directory in which to create the working directory
    """
    workdir = tmp_path / ANSI_UNENCODABLE
    workdir.mkdir()
    monkeypatch.chdir(workdir)

    assert standardize_path("ok.d1") == "ok.d1"
    with pytest.raises(UnicodeEncodeError, match=re.escape("failed to standardize path 'ok.d1'")):
        _ = standardize_path("ok.d1", "out")


def test_standardize_path_ignores_ansi_code_page_on_other_platforms(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """
    Ensure that `standardize_path` does not use the ANSI code page for the working directory off Windows.

    @param monkeypatch The pytest monkeypatch fixture
    @param tmp_path    A temporary directory in which to create the working directory
    """
    workdir = tmp_path / ANSI_UNENCODABLE
    workdir.mkdir()
    monkeypatch.chdir(workdir)
    monkeypatch.setattr(sys, "platform", "linux")

    assert standardize_path("ok.d1", "out") == (Path.cwd() / "ok.d1").as_posix()


@pytest.mark.parametrize(
    ("filepath", "expected"),
    [
        ("ok.d1", "ok.d1"),
        ("dir\\ok.d1", "dir/ok.d1"),
        ("C:\\work\\run 1\\ok.d1", "C:/work/run 1/ok.d1"),
        ("C:/work\\mixed/ok.d1", "C:/work/mixed/ok.d1"),
        ("\\\\server\\share\\ok.d1", "//server/share/ok.d1"),
    ],
)
def test_as_posix_uses_forward_slashes_on_windows(
    monkeypatch: pytest.MonkeyPatch, filepath: str, expected: str
) -> None:
    """
    Ensure that `as_posix` separates directories with `/` on Windows, since the binaries only recognize `/`.

    Windows is simulated by reporting it as the platform and parsing paths with `PureWindowsPath`, so that the test runs
    on any platform.

    @param monkeypatch The pytest monkeypatch fixture
    @param filepath    A Windows filepath
    @param expected    The filepath with its directories separated by `/`
    """
    monkeypatch.setattr(sys, "platform", "win32")
    monkeypatch.setattr(paths, "Path", PureWindowsPath)

    assert as_posix(filepath) == expected


@pytest.mark.parametrize("filepath", ["ok.d1", "dir\\ok.d1", Path("dir", "ok.d1")])
def test_as_posix_leaves_filepaths_unchanged_on_other_platforms(
    monkeypatch: pytest.MonkeyPatch, filepath: str | Path
) -> None:
    """
    Ensure that `as_posix` returns the filepath unchanged, as a string, on platforms other than Windows.

    A backslash is an ordinary character in a file name on these platforms, so it is kept.

    @param monkeypatch The pytest monkeypatch fixture
    @param filepath    The filepath
    """
    monkeypatch.setattr(sys, "platform", "linux")

    assert as_posix(filepath) == str(filepath)


@pytest.mark.skipif(not sys.platform.startswith("win"), reason="paths are only separated by `\\` on Windows")
@pytest.mark.parametrize("cwd", [None, "out"], ids=["no-cwd", "cwd"])
def test_standardize_path_uses_forward_slashes_on_windows(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, cwd: str | None
) -> None:
    """
    Ensure that `standardize_path` separates directories with `/` on Windows, with or without a `cwd`.

    With a `cwd`, the filepath is made absolute, which on Windows separates its directories with backslashes again, so
    the result must still be converted.

    @param monkeypatch The pytest monkeypatch fixture
    @param tmp_path    A temporary directory to use as the caller's working directory
    @param cwd         The working directory in which the filepath will be used, or `None`
    """
    monkeypatch.chdir(tmp_path)

    result = standardize_path(Path("dir", "ok.d1"), cwd)

    assert "\\" not in result
    assert result == ("dir/ok.d1" if cwd is None else (Path.cwd() / "dir" / "ok.d1").as_posix())


@pytest.mark.parametrize("path_type", [str, Path])
@pytest.mark.parametrize(("name", "is_dir"), [("file", False), ("dir", False), ("dir", True)])
def test_check_filepath_accepts_existing_paths(
    tmp_path: Path, name: str, path_type: type[str | Path], *, is_dir: bool
) -> None:
    """
    Ensure that `check_filepath` accepts an existing file or directory, and a directory if `is_dir` is `True`.

    @param tmp_path  A temporary directory containing the paths
    @param name      The name of the path to check, either a file or a directory
    @param path_type The type of the path, either `str` or `Path`
    @param is_dir    Whether the path must be a directory
    """
    (tmp_path / "file").touch()
    (tmp_path / "dir").mkdir()

    check_filepath(path_type(tmp_path / name), is_dir=is_dir)


@pytest.mark.parametrize("is_dir", [False, True])
def test_check_filepath_raises_if_missing(tmp_path: Path, *, is_dir: bool) -> None:
    """
    Ensure that `check_filepath` raises `FileNotFoundError`, with `errno.ENOENT` and the path, if the path is missing.

    Existence is checked first, so a missing path raises `FileNotFoundError` even if it must be a directory.

    @param tmp_path A temporary directory in which the path is missing
    @param is_dir   Whether the path must be a directory
    """
    missing = tmp_path / "missing"

    with pytest.raises(FileNotFoundError) as excinfo:
        check_filepath(missing, is_dir=is_dir)

    assert (excinfo.value.errno, excinfo.value.filename) == (errno.ENOENT, str(missing))


def test_check_filepath_raises_if_not_a_directory(tmp_path: Path) -> None:
    """
    Ensure that `check_filepath` raises `NotADirectoryError`, with `errno.ENOTDIR` and the path, for a file if `is_dir`.

    @param tmp_path A temporary directory containing the file
    """
    file = tmp_path / "file"
    file.touch()

    with pytest.raises(NotADirectoryError) as excinfo:
        check_filepath(file, is_dir=True)

    assert (excinfo.value.errno, excinfo.value.filename) == (errno.ENOTDIR, str(file))
