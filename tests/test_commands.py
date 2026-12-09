"""Test the public `eqpt`, `eq3nr` and `eq6` functions."""

from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING, cast

import pytest

import eq36
from eq36 import Eq3Error, Eq6Error, Eq36Error, EqptError, eq3nr, eq6, eqpt
from eq36.paths import MAX_FILEPATH_BYTES, get_execpath
from tests.ansi import ANSI_UNENCODABLE, ansi_encodable
from tests.runs import NON_ASCII_STEMS, RUNS, TOO_LONG, Run, copy_inputs

if TYPE_CHECKING:
    from collections.abc import Callable


@pytest.fixture
def run_args(monkeypatch: pytest.MonkeyPatch) -> list[tuple[tuple[object, ...], dict[str, object]]]:
    """
    Replace `eq36.commands._run` with a stub which records its arguments.

    @param monkeypatch The pytest monkeypatch fixture

    @return A list to which the positional and keyword arguments of each call are appended
    """
    calls: list[tuple[tuple[object, ...], dict[str, object]]] = []

    def stub(*args: object, **kwargs: object) -> tuple[bytes, bytes]:
        calls.append((args, kwargs))
        return b"stdout", b"stderr"

    monkeypatch.setattr(eq36.commands, "_run", stub)
    return calls


@pytest.mark.parametrize("error_check", [True, False])
def test_eqpt_runs_eqpt(run_args: list[tuple[tuple[object, ...], dict[str, object]]], *, error_check: bool) -> None:
    """
    Ensure that `eqpt` runs the `eqpt` executable on the data0 file with the appropriate options.

    @param run_args    The recorded arguments of calls to `eq36.commands._run`
    @param error_check Whether or not to check `stdout` for error messages
    """
    data0 = Path("data0")
    assert eqpt(data0, timeout=10, error_check=error_check) == (b"stdout", b"stderr")
    assert run_args == [
        (
            (get_execpath("eqpt"), "data0"),
            {"timeout": 10, "fname": data0, "error_type": EqptError, "error_check": error_check, "cwd": None},
        ),
    ]


@pytest.mark.parametrize("error_check", [True, False])
@pytest.mark.parametrize(
    ("command", "executable", "error_type"),
    [(eq3nr, "eq3nr", Eq3Error), (eq6, "eq6", Eq6Error)],
)
def test_eq3nr_and_eq6_run_executable(
    run_args: list[tuple[tuple[object, ...], dict[str, object]]],
    command: Callable[..., tuple[bytes, bytes]],
    executable: str,
    error_type: type[Eq36Error],
    *,
    error_check: bool,
) -> None:
    """
    Ensure that `eq3nr` and `eq6` run their executable on the data1 and input files with the appropriate options.

    @param run_args    The recorded arguments of calls to `eq36.commands._run`
    @param command     The function under test
    @param executable  The name of the executable that `command` should run
    @param error_type  The type of error that `command` should raise
    @param error_check Whether or not to check `stdout` for error messages
    """
    data1, inputfile = Path("data1"), Path("input")
    assert command(data1, inputfile, timeout=10, error_check=error_check) == (b"stdout", b"stderr")
    assert run_args == [
        (
            (get_execpath(executable), "data1", "input"),
            {
                "timeout": 10,
                "fname": inputfile,
                "error_type": error_type,
                "error_check": error_check,
                "cwd": None,
            },
        ),
    ]


@pytest.mark.parametrize(
    ("command", "args"), [(eqpt, ("data0",)), (eq3nr, ("data1", "input")), (eq6, ("data1", "input"))]
)
def test_commands_check_errors_by_default(
    run_args: list[tuple[tuple[object, ...], dict[str, object]]],
    command: Callable[..., tuple[bytes, bytes]],
    args: tuple[str, ...],
) -> None:
    """
    Ensure that `eqpt`, `eq3nr` and `eq6` check the output of their executable for errors by default.

    @param run_args The recorded arguments of calls to `eq36.commands._run`
    @param command  The function under test
    @param args     The files to pass to `command`
    """
    _ = command(*args)

    assert len(run_args) == 1
    assert run_args[0][1]["error_check"] is True


@pytest.mark.parametrize(
    ("command", "args", "error_type"),
    [
        (eqpt, ("nope.d0",), EqptError),
        (eq3nr, ("nope.d1", "nope.3i"), Eq3Error),
        (eq6, ("nope.d1", "nope.6i"), Eq6Error),
    ],
)
def test_commands_raise_on_missing_file(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    command: Callable[..., tuple[bytes, bytes]],
    args: tuple[str, ...],
    error_type: type[Eq36Error],
) -> None:
    """
    Ensure that the EQ3/6 binaries' error messages are raised as the error type specific to each binary.

    The binaries are run in a temporary directory on files that do not exist.
    The first file is reported as missing, and the last file is named in the
    error message.

    @param monkeypatch The pytest monkeypatch fixture
    @param tmp_path    A temporary directory in which to run the command
    @param command     The function under test
    @param args        The (missing) files to pass to `command`
    @param error_type  The type of error that `command` should raise, with its default code
    """
    monkeypatch.chdir(tmp_path)
    with pytest.raises(error_type, match=f'The file "{args[0]}" does not exist') as excinfo:
        _ = command(*args, timeout=30)

    assert type(excinfo.value) is error_type
    assert excinfo.value.code == error_type().code
    assert str(excinfo.value).endswith(f" in file {args[-1]!r}")


@pytest.mark.parametrize("stem", NON_ASCII_STEMS)
@pytest.mark.parametrize(
    ("command", "extensions"),
    [(eqpt, (".d0",)), (eq3nr, (".d1", ".3i")), (eq6, (".d1", ".6i"))],
    ids=["eqpt", "eq3nr", "eq6"],
)
def test_commands_report_missing_non_ascii_file(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    command: Callable[..., tuple[bytes, bytes]],
    extensions: tuple[str, ...],
    stem: str,
) -> None:
    """
    Ensure that a missing file with a non-ASCII name is named correctly in the raised error.

    The binaries are run in a temporary directory on files that do not exist,
    and the first file is reported as missing.

    @param monkeypatch The pytest monkeypatch fixture
    @param tmp_path    A temporary directory in which to run the command
    @param command     The function under test
    @param extensions  The extensions of the (missing) files to pass to `command`
    @param stem        The non-ASCII stem of the filenames
    """
    args = [f"{stem}{extension}" for extension in extensions]
    monkeypatch.chdir(tmp_path)
    with pytest.raises(Eq36Error) as excinfo:
        _ = command(*args, timeout=30)

    assert f'The file "{args[0]}" does not exist' in str(excinfo.value)


@pytest.mark.parametrize(
    ("command", "args"),
    [(eqpt, ("nope.d0",)), (eq3nr, ("nope.d1", "nope.3i")), (eq6, ("nope.d1", "nope.6i"))],
)
def test_commands_ignore_errors_without_error_check(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    command: Callable[..., tuple[bytes, bytes]],
    args: tuple[str, ...],
) -> None:
    """
    Ensure that the EQ3/6 binaries' error messages are not raised if `error_check` is `False`.

    The binaries are run in a temporary directory on files that do not exist.
    They report the missing file in `stdout` but exit successfully, so the
    output is returned.

    @param monkeypatch The pytest monkeypatch fixture
    @param tmp_path    A temporary directory in which to run the command
    @param command     The function under test
    @param args        The (missing) files to pass to `command`
    """
    monkeypatch.chdir(tmp_path)
    stdout, _ = command(*args, timeout=30, error_check=False)

    assert f'The file "{args[0]}"'.encode() in stdout


@pytest.mark.parametrize(
    ("command", "args"),
    [(eqpt, ("data0",)), (eq3nr, ("data1", "input")), (eq6, ("data1", "input"))],
)
def test_commands_raise_if_executable_is_missing(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    command: Callable[..., tuple[bytes, bytes]],
    args: tuple[str, ...],
) -> None:
    """
    Ensure that `eqpt`, `eq3nr` and `eq6` raise a `FileNotFoundError` if their executable is missing.

    This is the same type that `Popen` raises if it cannot find an executable,
    so callers see one type of error for a missing executable.

    @param monkeypatch The pytest monkeypatch fixture
    @param tmp_path    An empty temporary directory to use as the `bin` directory
    @param command     The function under test
    @param args        The files to pass to `command`
    """
    monkeypatch.setenv("EQ36_BIN", str(tmp_path))
    with pytest.raises(FileNotFoundError, match="command not found"):
        _ = command(*args)


@pytest.mark.parametrize("stem", NON_ASCII_STEMS)
@pytest.mark.parametrize("run", RUNS, ids=lambda run: run.executable)
def test_commands_run_files_with_non_ascii_names(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    run: Run,
    stem: str,
) -> None:
    """
    Ensure that `eqpt`, `eq3nr` and `eq6` read and write files with non-ASCII names.

    The test data files are copied into a temporary directory, all named
    `stem`, and the command is run in that directory.

    @param monkeypatch The pytest monkeypatch fixture
    @param tmp_path    A temporary directory in which to run the command
    @param run         The command to run, its inputs and the extensions of the files it writes
    @param stem        The non-ASCII stem of the filenames
    """
    command = cast("Callable[..., tuple[bytes, bytes]]", getattr(eq36, run.executable))
    monkeypatch.chdir(tmp_path)
    args = copy_inputs(run.inputs, stem, tmp_path)

    _ = command(*args, timeout=30)

    for extension in run.extensions:
        assert (tmp_path / f"{stem}{extension}").is_file()


class ProcessStartedError(Exception):
    """Raised by the `Popen` stub to stop a command once it would have started a process."""


@pytest.fixture
def popen_args(monkeypatch: pytest.MonkeyPatch) -> list[list[object]]:
    """
    Replace `Popen` in `eq36.commands` with a stub which records its command line and raises `ProcessStartedError`.

    @param monkeypatch The pytest monkeypatch fixture

    @return A list to which the command line of each call is appended
    """
    calls: list[list[object]] = []

    def stub(args: list[object], *_args: object, **_kwargs: object) -> None:
        calls.append(args)
        raise ProcessStartedError

    monkeypatch.setattr(eq36.commands, "Popen", stub)
    return calls


@pytest.mark.parametrize(
    ("command", "args"),
    [
        pytest.param(eqpt, (f"{ANSI_UNENCODABLE}.d0",), id="eqpt"),
        pytest.param(eqpt, (Path(f"{ANSI_UNENCODABLE}.d0"),), id="eqpt-path"),
        pytest.param(eq3nr, (f"{ANSI_UNENCODABLE}.d1", "input.3i"), id="eq3nr-data1"),
        pytest.param(eq3nr, ("data1.d1", f"{ANSI_UNENCODABLE}.3i"), id="eq3nr-input"),
        pytest.param(eq6, (f"{ANSI_UNENCODABLE}.d1", "input.6i"), id="eq6-data1"),
        pytest.param(eq6, ("data1.d1", f"{ANSI_UNENCODABLE}.6i"), id="eq6-input"),
    ],
)
def test_commands_reject_names_the_ansi_code_page_cannot_represent(
    popen_args: list[list[object]],
    command: Callable[..., tuple[bytes, bytes]],
    args: tuple[str | Path, ...],
) -> None:
    """
    Ensure that `eqpt`, `eq3nr` and `eq6` raise `UnicodeEncodeError`, before starting a process, for unencodable names.

    On Windows, the executables receive their arguments in the ANSI code page,
    which replaces characters that it cannot represent with "best fit"
    substitutes, so that the executable would silently open a different file.
    One of the names contains an emoji, which no ANSI code page other than
    UTF-8 can represent. Where the ANSI code page can represent every name,
    i.e. on other platforms or a UTF-8 code page, the names must instead be
    passed on to the executable unchanged.

    @param popen_args The recorded command lines of calls to `Popen`
    @param command    The function under test
    @param args       The files to pass to `command`, one of which contains an emoji
    """
    if all(ansi_encodable(str(arg)) for arg in args):
        with pytest.raises(ProcessStartedError):
            _ = command(*args)

        assert len(popen_args) == 1
        assert popen_args[0][1:] == [str(arg) for arg in args]
    else:
        with pytest.raises(UnicodeEncodeError):
            _ = command(*args)

        assert popen_args == []


@pytest.mark.parametrize(
    ("command", "args"),
    [
        pytest.param(eqpt, (TOO_LONG,), id="eqpt"),
        pytest.param(eq3nr, (TOO_LONG, "input.3i"), id="eq3nr-data1"),
        pytest.param(eq3nr, ("data1.d1", TOO_LONG), id="eq3nr-input"),
        pytest.param(eq6, (TOO_LONG, "input.6i"), id="eq6-data1"),
        pytest.param(eq6, ("data1.d1", TOO_LONG), id="eq6-input"),
    ],
)
def test_commands_reject_long_names(
    popen_args: list[list[object]],
    command: Callable[..., tuple[bytes, bytes]],
    args: tuple[str, ...],
) -> None:
    """
    Ensure that `eqpt`, `eq3nr` and `eq6` raise a `ValueError`, before starting a process, for overlong names.

    The binaries would otherwise silently truncate them.

    @param popen_args The recorded command lines of calls to `Popen`
    @param command    The function under test
    @param args       The files to pass to `command`, one of which is too long
    """
    with pytest.raises(ValueError, match=str(MAX_FILEPATH_BYTES)):
        _ = command(*args)

    assert popen_args == []


@pytest.mark.parametrize("cwd", ["out", Path("out")])
@pytest.mark.parametrize(
    ("command", "args"), [(eqpt, ("data0",)), (eq3nr, ("data1", "input")), (eq6, ("data1", "input"))]
)
def test_commands_pass_absolute_paths_with_cwd(
    run_args: list[tuple[tuple[object, ...], dict[str, object]]],
    command: Callable[..., tuple[bytes, bytes]],
    args: tuple[str, ...],
    cwd: str | Path,
) -> None:
    """
    Ensure that, given a `cwd`, `eqpt`, `eq3nr` and `eq6` pass relative files to `_run` as absolute paths.

    The files are resolved against the caller's working directory rather than
    `cwd`. The `cwd` itself, and the filename used in error messages, are
    passed on unchanged.

    @param run_args The recorded arguments of calls to `eq36.commands._run`
    @param command  The function under test
    @param args     The (relative) files to pass to `command`
    @param cwd      The working directory in which to run the command
    """
    _ = command(*args, cwd=cwd)

    assert len(run_args) == 1
    passed, options = run_args[0]
    assert passed[1:] == tuple(str(Path.cwd() / arg) for arg in args)
    assert options["cwd"] == cwd
    assert options["fname"] == args[-1]


@pytest.mark.parametrize(
    ("command", "args"), [(eqpt, ("data0",)), (eq3nr, ("data1", "input")), (eq6, ("data1", "input"))]
)
def test_commands_pass_absolute_files_unchanged_with_cwd(
    tmp_path: Path,
    run_args: list[tuple[tuple[object, ...], dict[str, object]]],
    command: Callable[..., tuple[bytes, bytes]],
    args: tuple[str, ...],
) -> None:
    """
    Ensure that, given a `cwd`, `eqpt`, `eq3nr` and `eq6` pass absolute files to `_run` unchanged.

    @param tmp_path The temporary directory containing the (absolute) files
    @param run_args The recorded arguments of calls to `eq36.commands._run`
    @param command  The function under test
    @param args     The names of the files to pass to `command`, within `tmp_path`
    """
    files = [tmp_path / arg for arg in args]

    _ = command(*files, cwd="out")

    assert len(run_args) == 1
    assert run_args[0][0][1:] == tuple(str(file) for file in files)


@pytest.mark.parametrize("run", RUNS, ids=lambda run: run.executable)
def test_commands_write_outputs_to_cwd(monkeypatch: pytest.MonkeyPatch, tmp_path: Path, run: Run) -> None:
    """
    Ensure that `eqpt`, `eq3nr` and `eq6` read files relative to the caller's working directory, and write to `cwd`.

    The test data files are copied into an `inputs` subdirectory of the
    caller's working directory, and the command is run with a relative `cwd`,
    which is resolved against the caller's working directory.

    @param monkeypatch The pytest monkeypatch fixture
    @param tmp_path    A temporary directory to use as the caller's working directory
    @param run         The command to run, its inputs and the extensions of the files it writes
    """
    command = cast("Callable[..., tuple[bytes, bytes]]", getattr(eq36, run.executable))
    monkeypatch.chdir(tmp_path)
    (tmp_path / "inputs").mkdir()
    (tmp_path / "out").mkdir()
    args = [Path("inputs", name) for name in copy_inputs(run.inputs, "test", tmp_path / "inputs")]

    _ = command(*args, timeout=30, cwd="out")

    for extension in run.extensions:
        assert (tmp_path / "out" / f"test{extension}").is_file()
        assert not (tmp_path / f"test{extension}").exists()
        assert not (tmp_path / "inputs" / f"test{extension}").exists()


@pytest.mark.parametrize("run", RUNS, ids=lambda run: run.executable)
def test_commands_read_files_relative_to_caller_with_symlinked_cwd(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, run: Run
) -> None:
    """
    Ensure that `eqpt`, `eq3nr` and `eq6` read the caller's files when `cwd` is a symbolic link.

    The link, in the caller's working directory, points to a directory
    elsewhere. A path that climbed out of `cwd` with `".."` would be resolved
    by the binary against the parent of the link's target, where the input
    files do not exist, rather than against the caller's working directory.

    @param monkeypatch The pytest monkeypatch fixture
    @param tmp_path    A temporary directory containing the caller's working directory and the link's target
    @param run         The command to run, its inputs and the extensions of the files it writes
    """
    command = cast("Callable[..., tuple[bytes, bytes]]", getattr(eq36, run.executable))
    caller, target = tmp_path / "caller", tmp_path / "elsewhere" / "target"
    caller.mkdir()
    target.mkdir(parents=True)
    try:
        (caller / "link").symlink_to(target, target_is_directory=True)
    except OSError as err:
        pytest.skip(f"cannot create a symbolic link: {err}")
    monkeypatch.chdir(caller)
    args = copy_inputs(run.inputs, "test", caller)

    _ = command(*args, timeout=30, cwd="link")

    for extension in run.extensions:
        assert (target / f"test{extension}").is_file()


@pytest.mark.parametrize(
    ("cwd", "error_type"),
    [("missing", FileNotFoundError), ("file", NotADirectoryError)],
)
def test_commands_raise_for_invalid_cwd(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, cwd: str, error_type: type[OSError]
) -> None:
    """
    Ensure that `eqpt` raises an `OSError`, naming `cwd`, if `cwd` is not an existing directory.

    @param monkeypatch The pytest monkeypatch fixture
    @param tmp_path    A temporary directory to use as the caller's working directory
    @param cwd         The (invalid) working directory in which to run the command
    @param error_type  The type of error that should be raised
    """
    monkeypatch.chdir(tmp_path)
    (tmp_path / "file").touch()

    with pytest.raises(error_type) as excinfo:
        _ = eqpt("data0", cwd=cwd)

    assert not isinstance(excinfo.value, Eq36Error)
    assert excinfo.value.filename == cwd


@pytest.mark.parametrize(
    ("command", "extensions"),
    [(eqpt, (".d0",)), (eq3nr, (".d1", ".3i")), (eq6, (".d1", ".6i"))],
    ids=["eqpt", "eq3nr", "eq6"],
)
def test_commands_reject_names_too_long_once_absolute(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    popen_args: list[list[object]],
    command: Callable[..., tuple[bytes, bytes]],
    extensions: tuple[str, ...],
) -> None:
    """
    Ensure that, given a `cwd`, `eqpt`, `eq3nr` and `eq6` reject names that are only too long once made absolute.

    Each name is short enough to be passed to the binary as is, but is one byte
    too long once joined to the caller's working directory, so a `ValueError`
    is raised before starting a process.

    @param monkeypatch The pytest monkeypatch fixture
    @param tmp_path    A temporary directory to use as the caller's working directory
    @param popen_args  The recorded command lines of calls to `Popen`
    @param command     The function under test
    @param extensions  The extensions of the files to pass to `command`
    """
    monkeypatch.chdir(tmp_path)
    length = MAX_FILEPATH_BYTES - len(str(Path.cwd()))
    args = ["a" * (length - len(extension)) + extension for extension in extensions]

    with pytest.raises(ValueError, match="failed to standardize path") as excinfo:
        _ = command(*args, cwd=tmp_path)

    assert isinstance(excinfo.value.__cause__, ValueError)
    assert str(MAX_FILEPATH_BYTES) in str(excinfo.value.__cause__)
    assert popen_args == []

    with pytest.raises(ProcessStartedError):
        _ = command(*args)
