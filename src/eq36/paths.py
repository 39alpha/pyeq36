"""
Provide path resolution utilities.

These functions centralize file resolution, e.g. finding the correct binary
executable to be run. By default, the binaries bundled with this package are
used, but the `EQ36_BIN` environment variable can be set to the directory of
EQ3/6 binaries installed elsewhere.
"""

import errno
import os
import sys
from pathlib import Path


def check_filepath(filepath: str | Path, *, is_dir: bool = False) -> None:
    """
    Ensure that a filepath exists, and optionally that it is a directory.

    Any kind of file satisfies the check unless `is_dir` is `True`. The
    commands use this to check their working directory before starting a
    binary, since the errors that a process raises for an invalid working
    directory differ between platforms.

    @param filepath The filepath to check
    @param is_dir   Whether the filepath must be a directory (keyword-only)

    @throws FileNotFoundError with `errno.ENOENT` and the filepath if the
            filepath does not exist
    @throws NotADirectoryError with `errno.ENOTDIR` and the filepath if `is_dir`
            is `True` and the filepath is not a directory
    """
    filepath = Path(filepath)

    if not filepath.exists():
        msg = "filepath does not exist"
        raise FileNotFoundError(errno.ENOENT, msg, str(filepath))

    if is_dir and not filepath.is_dir():
        msg = "filepath is not a directory"
        raise NotADirectoryError(errno.ENOTDIR, msg, str(filepath))


def remove_exe(path: Path) -> Path:
    """
    Remove the `.exe` suffix, if any, from a path.

    The generated shim scripts strip `.exe` from `sys.argv[0]` on Windows, so
    paths are compared without it.

    @private

    @param path The path from which to remove the suffix

    @return The path without an `.exe` suffix (ignoring case)
    """
    return path.with_suffix("") if path.suffix.lower() == ".exe" else path


def get_bin() -> Path:
    """
    Get the path to the directory containing the EQ3/6 binaries.

    If the `EQ36_BIN` environment variable is set and non-empty, its value is
    used, with `~` expanded and relative paths resolved against the current
    working directory. Otherwise, the `bin` directory bundled with this package
    is used.

    @return The resolved path to the `bin` directory

    @throws FileNotFoundError  if the directory does not exist
    @throws FileNotFoundError  if `EQ36_BIN` cannot be expanded or resolved,
            e.g. it begins with `~` and the home directory cannot be
            determined
    @throws NotADirectoryError with `errno.ENOTDIR` and the path if the path
            exists but is not a directory
    """
    path_override = os.getenv("EQ36_BIN")
    if path_override:
        bin_path = Path(path_override)
        try:
            bin_path = bin_path.expanduser().resolve()
        except RuntimeError as err:
            msg = "bin directory from EQ36_BIN does not exist"
            raise FileNotFoundError(errno.ENOENT, msg, str(bin_path)) from err
    else:
        bin_path = (Path(__file__).parent / "bin").resolve()

    if not bin_path.exists():
        from_source = " from EQ36_BIN" if path_override else ""
        msg = f"bin directory{from_source} does not exist"
        raise FileNotFoundError(errno.ENOENT, msg, str(bin_path))
    if not bin_path.is_dir():
        from_source = " from EQ36_BIN" if path_override else ""
        msg = f"{bin_path}{from_source} is not a directory"
        raise NotADirectoryError(errno.ENOTDIR, msg, str(bin_path))
    return bin_path


def get_lib() -> Path:
    """
    Get the path to the directory containing the compiled libraries.

    Unlike `get_bin`, this always uses the `lib` directory bundled with this
    package; there is no environment variable override.

    @return The resolved path to the `lib` directory

    @throws FileNotFoundError  if the directory does not exist
    @throws NotADirectoryError with `errno.ENOTDIR` and the path if the path
            exists but is not a directory
    """
    lib_path = (Path(__file__).parent / "lib").resolve()

    if not lib_path.exists():
        msg = "lib path does not exist"
        raise FileNotFoundError(errno.ENOENT, msg, str(lib_path))
    if not lib_path.is_dir():
        msg = "lib path is not a directory"
        raise NotADirectoryError(errno.ENOTDIR, msg, str(lib_path))
    return lib_path


def get_execpath(cmd: str | Path) -> Path:
    """
    Get the path to an executable in the EQ3/6 `bin` directory.

    The directory is found with `get_bin`, so `EQ36_BIN` is respected. `cmd`
    is resolved relative to that directory, so it may name an executable in a
    subdirectory, e.g. `"tools/eq6"`. On Windows, `cmd` is suffixed with
    `".exe"` unless it already ends with `".exe"` (ignoring case).

    @param cmd The name of the command to search for, e.g. `"eq6"`

    @return The resolved path to the executable

    @throws FileNotFoundError  if the `bin` directory does not exist
    @throws NotADirectoryError if the `bin` path is not a directory
    @throws FileNotFoundError  if the executable is not found

    @note If `cmd` is absolute, or climbs out of the `bin` directory with
          `".."`, the executable is searched for at that location instead, so
          this amounts to an existence check (with suffixing).
    """
    suffix = ".exe" if sys.platform.startswith("win") and not str(cmd).lower().endswith(".exe") else ""
    execpath = (get_bin() / (str(cmd) + suffix)).resolve()
    if not execpath.is_file():
        msg = "command not found"
        raise FileNotFoundError(errno.ENOENT, msg, str(execpath))
    return execpath


def get_libpath(lib: str | Path) -> Path:
    """
    Get the path to a library in the package's `lib` directory.

    The directory is found with `get_lib`. `lib` is resolved relative to that
    directory, so it may name a library in a subdirectory, e.g.
    `"sub/pyeq36"`. The final component of `lib` is prefixed with `"lib"`
    unless it already starts with `"lib"`, and suffixed with `".so"` (Linux),
    `".dylib"` (macOS) or `".dll"` (Windows) unless it already ends with that
    suffix, ignoring case. On any other platform no suffix is added.

    @param lib The name of the library to search for, e.g. `"pyeq36"`

    @return The resolved path to the library

    @throws FileNotFoundError  if the `lib` directory does not exist
    @throws NotADirectoryError if the `lib` path is not a directory
    @throws FileNotFoundError  if the library is not found

    @note If `lib` is absolute, or climbs out of the `lib` directory with
          `".."`, the library is searched for at that location instead, so
          this amounts to an existence check (with prefixing and suffixing).
    """
    lib = Path(lib)
    prefix = "lib" if not lib.stem.startswith("lib") else ""

    suffix = ""
    if sys.platform == "linux" and not str(lib).lower().endswith(".so"):
        suffix += ".so"
    elif sys.platform == "darwin" and not str(lib).lower().endswith(".dylib"):
        suffix += ".dylib"
    elif sys.platform.startswith("win") and not str(lib).lower().endswith(".dll"):
        suffix += ".dll"

    libpath = (get_lib() / str(lib.parent) / (prefix + lib.name + suffix)).resolve()
    if not libpath.is_file():
        msg = "library not found"
        raise FileNotFoundError(errno.ENOENT, msg, str(libpath))
    return libpath


## The maximum length, in bytes once encoded, of a filepath that the EQ3/6 binaries read without truncating it
MAX_FILEPATH_BYTES = 1024


def _fsencode(filepath: str | Path) -> bytes:
    """
    Encode a filepath as the EQ3/6 binaries receive it.

    On Windows, the filepath is encoded with the ANSI code page (`mbcs`), and
    elsewhere with the filesystem encoding (`os.fsencode`).

    @private

    @param filepath The filepath to encode

    @return The encoded filepath

    @throws UnicodeEncodeError if the filepath cannot be encoded
    """
    return str(filepath).encode("mbcs") if sys.platform.startswith("win") else os.fsencode(filepath)


def check_filepath_compatibility(filepath: str | Path) -> str:
    """
    Ensure that a filepath can be passed to the EQ3/6 binaries, returning it as a string.

    The binaries silently truncate filepaths longer than `MAX_FILEPATH_BYTES`
    bytes once encoded. On Windows, they receive filepaths in the ANSI code
    page, which silently substitutes characters that it cannot represent, so
    that a binary could open a different file.

    @param filepath The filepath to check

    @return The filepath as a string

    @throws UnicodeEncodeError if the filepath cannot be encoded, e.g. on
            Windows if the ANSI code page cannot represent it
    @throws ValueError if the encoded filepath is longer than
            `MAX_FILEPATH_BYTES` bytes
    """
    filepath = str(filepath)
    try:
        arg = _fsencode(filepath)
    except UnicodeEncodeError as err:
        msg = f"invalid character in {filepath!r}"
        raise UnicodeEncodeError(err.encoding, err.object, err.start, err.end, msg) from err
    if len(arg) > MAX_FILEPATH_BYTES:
        msg = f"filepath {filepath!r} exceeds {MAX_FILEPATH_BYTES} bytes"
        raise ValueError(msg)
    return filepath


def as_posix(filepath: str | Path) -> str:
    """
    Separate the directories of a filepath with `/` on Windows, as the EQ3/6 binaries expect.

    The binaries name the files they write after their input files, and find
    the directory of an input file by its last `/`. On Windows, a filepath
    separated by backslashes would make them write their files beside the
    input file rather than in their working directory, so the backslashes are
    replaced; Windows accepts either. On other platforms, the filepath is
    returned unchanged, since a backslash is an ordinary character in a file
    name there.

    @param filepath The filepath

    @return The filepath as a string, with its directories separated by `/` on
            Windows
    """
    return str(Path(filepath).as_posix() if sys.platform.startswith("win") else filepath)


def standardize_path(filepath: str | Path, cwd: str | Path | None = None) -> str:
    """
    Prepare a filepath to be passed to an EQ3/6 binary run in the working directory `cwd`.

    Filepaths are interpreted relative to the caller's working directory, not
    `cwd`. If `cwd` is provided, a relative filepath is made absolute by
    joining it to the caller's working directory, without resolving symbolic
    links, so that the binary finds the same file regardless of its working
    directory. Absolute filepaths, and any filepath if `cwd` is `None`, are
    returned unchanged, except that on Windows the directories of every
    result are separated by `/` (see `as_posix`). In every case, the result is
    checked with `check_filepath_compatibility`.

    @param filepath The filepath to prepare
    @param cwd      The working directory in which the binary will be run, or
                    `None` if it will be run in the caller's working directory

    @return The prepared filepath as a string

    @throws UnicodeEncodeError if the filepath cannot be encoded; if it was made
            absolute, the error names the original filepath and is caused by
            the error for the absolute filepath
    @throws ValueError if the encoded filepath is longer than
            `MAX_FILEPATH_BYTES` bytes; if it was made absolute, the error names
            the original filepath and is caused by the error for the absolute
            filepath

    @note Only whether `cwd` is `None` affects the result; its value is
          otherwise unused, and it need not exist.
    @note A relative filepath that is short enough to pass to the binary as is
          may be too long once made absolute.
    """
    filepath = Path(filepath)

    if cwd is None or filepath.is_absolute():
        return check_filepath_compatibility(as_posix(filepath))

    stdpath = as_posix(filepath.absolute())
    try:
        return check_filepath_compatibility(stdpath)
    except UnicodeEncodeError as err:
        msg = f"failed to standardize path {str(filepath)!r}"
        raise UnicodeEncodeError(err.encoding, err.object, err.start, err.end, msg) from err
    except ValueError as err:
        msg = f"failed to standardize path {str(filepath)!r}"
        raise ValueError(msg) from err


__all__ = [
    "MAX_FILEPATH_BYTES",
    "as_posix",
    "check_filepath",
    "check_filepath_compatibility",
    "get_bin",
    "get_execpath",
    "get_lib",
    "get_libpath",
    "standardize_path",
]
