"""Test the public `run_eqpt`, `run_eq3nr` and `run_eq6` functions."""

from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING, TypeAlias, cast

import msgspec
import pytest

import eq36
from eq36 import Eq3Error, Eq6Error, Eq36Error, EqptError, run_eq3nr, run_eq6, run_eqpt
from eq36.commands import Eq3Result, Eq6Result, EqptResult
from eq36.inputs import dump_eq3
from eq36.inputs.enums import Eq3ModelOptions, PickupFile, ValueConstraint
from eq36.inputs.eq3 import BalanceOn, BasisConstraint, Eq3Input, Eq3Problem, LogFO2, Valued
from eq36.outputs import parse_eq3, parse_eq6, read_data1
from eq36.paths import MAX_FILEPATH_BYTES, get_execpath
from tests.ansi import ANSI_UNENCODABLE, ansi_encodable
from tests.runs import NON_ASCII_STEMS, RUNS, TOO_LONG, Run, copy_inputs

if TYPE_CHECKING:
    from collections.abc import Callable

    ## The result of any of the commands
    CommandResult: TypeAlias = EqptResult | Eq3Result | Eq6Result


## The extensions of the files that each binary writes by default: its main output file, which the commands require
## to exist, and its pickup file, if any
OUTPUT_EXTENSIONS = {"eqpt": (".d1",), "eq3nr": (".3o", ".3p"), "eq6": (".6o", ".6p")}

## The arguments of the recorded calls to `eq36.commands._run`
RunArgs: TypeAlias = "list[tuple[tuple[object, ...], dict[str, object]]]"


def stub_run(monkeypatch: pytest.MonkeyPatch, *, write_pickup: bool) -> RunArgs:
    """
    Replace `eq36.commands._run` with a stub which records its arguments and writes empty output files.

    Like the binary, the stub writes its files, named after its last argument,
    to its working directory, creating the directory if needed.

    @param monkeypatch  The pytest monkeypatch fixture
    @param write_pickup Whether to write a pickup file, as well as the main output file

    @return A list to which the positional and keyword arguments of each call are appended
    """
    calls: RunArgs = []

    def stub(*args: object, **kwargs: object) -> tuple[bytes, bytes]:
        calls.append((args, kwargs))
        cwd = Path(cast("str | Path | None", kwargs.get("cwd")) or ".")
        cwd.mkdir(parents=True, exist_ok=True)
        extensions = OUTPUT_EXTENSIONS[Path(cast("str | Path", args[0])).stem]
        for extension in extensions if write_pickup else extensions[:1]:
            (cwd / Path(cast("str", args[-1])).with_suffix(extension).name).touch()
        return b"stdout", b"stderr"

    monkeypatch.setattr(eq36.commands, "_run", stub)
    return calls


@pytest.fixture
def run_args(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> RunArgs:
    """
    Replace `eq36.commands._run` with a stub which records its arguments and writes the main output and pickup files.

    The test is run in `tmp_path`, so that the files are not written to the repository.

    @param monkeypatch The pytest monkeypatch fixture
    @param tmp_path    A temporary directory in which to run the test

    @return A list to which the positional and keyword arguments of each call are appended
    """
    monkeypatch.chdir(tmp_path)
    return stub_run(monkeypatch, write_pickup=True)


@pytest.fixture
def run_args_without_pickup(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> RunArgs:
    """
    Replace `eq36.commands._run` with a stub which records its arguments and writes only the main output file.

    This stands in for an input file that turns off the pickup file. The test is run in `tmp_path`.

    @param monkeypatch The pytest monkeypatch fixture
    @param tmp_path    A temporary directory in which to run the test

    @return A list to which the positional and keyword arguments of each call are appended
    """
    monkeypatch.chdir(tmp_path)
    return stub_run(monkeypatch, write_pickup=False)


@pytest.fixture
def silent_run(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """
    Replace `eq36.commands._run` with a stub which succeeds without writing any files.

    The test is run in `tmp_path`, which is empty.

    @param monkeypatch The pytest monkeypatch fixture
    @param tmp_path    A temporary directory in which to run the test
    """
    monkeypatch.chdir(tmp_path)

    def stub(*_args: object, **_kwargs: object) -> tuple[bytes, bytes]:
        return b"stdout", b"stderr"

    monkeypatch.setattr(eq36.commands, "_run", stub)


@pytest.mark.parametrize("error_check", [True, False])
def test_eqpt_runs_eqpt(run_args: list[tuple[tuple[object, ...], dict[str, object]]], *, error_check: bool) -> None:
    """
    Ensure that `run_eqpt` runs the `eqpt` executable on the data0 file with the appropriate options.

    @param run_args    The recorded arguments of calls to `eq36.commands._run`
    @param error_check Whether or not to check `stdout` for error messages
    """
    data0 = Path("data0")
    assert run_eqpt(data0, timeout=10, error_check=error_check) == EqptResult(
        stdout=b"stdout", stderr=b"stderr", output_path=str(Path.cwd() / "data0.d1")
    )
    assert run_args == [
        (
            (get_execpath("eqpt"), "data0"),
            {"timeout": 10, "fname": data0, "error_type": EqptError, "error_check": error_check, "cwd": None},
        ),
    ]


@pytest.mark.parametrize("error_check", [True, False])
@pytest.mark.parametrize(
    ("command", "error_type", "result_type"),
    [(run_eq3nr, Eq3Error, Eq3Result), (run_eq6, Eq6Error, Eq6Result)],
    ids=["eq3nr", "eq6"],
)
def test_eq3nr_and_eq6_run_executable(
    run_args: list[tuple[tuple[object, ...], dict[str, object]]],
    command: Callable[..., CommandResult],
    error_type: type[Eq36Error],
    result_type: type[Eq3Result | Eq6Result],
    *,
    error_check: bool,
) -> None:
    """
    Ensure that `run_eq3nr` and `run_eq6` run their executable on the data1 and input files with the right options.

    The output and pickup files are named after the input file, in the current
    working directory.

    @param run_args    The recorded arguments of calls to `eq36.commands._run`
    @param command     The function under test
    @param error_type  The type of error that `command` should raise
    @param result_type The type of result that `command` should return
    @param error_check Whether or not to check `stdout` for error messages
    """
    executable = command.__name__.removeprefix("run_")
    ext = "3" if command is run_eq3nr else "6"
    data1, inputfile = Path("data1"), Path("input")
    assert command(data1, inputfile, timeout=10, error_check=error_check) == result_type(
        stdout=b"stdout",
        stderr=b"stderr",
        output_path=str(Path.cwd() / f"input.{ext}o"),
        pickup_path=str(Path.cwd() / f"input.{ext}p"),
    )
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
    ("command", "args"), [(run_eqpt, ("data0",)), (run_eq3nr, ("data1", "input")), (run_eq6, ("data1", "input"))]
)
def test_commands_check_errors_by_default(
    run_args: list[tuple[tuple[object, ...], dict[str, object]]],
    command: Callable[..., CommandResult],
    args: tuple[str, ...],
) -> None:
    """
    Ensure that `run_eqpt`, `run_eq3nr` and `run_eq6` check the output of their executable for errors by default.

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
        (run_eqpt, ("nope.d0",), EqptError),
        (run_eq3nr, ("nope.d1", "nope.3i"), Eq3Error),
        (run_eq6, ("nope.d1", "nope.6i"), Eq6Error),
    ],
)
def test_commands_raise_on_missing_file(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    command: Callable[..., CommandResult],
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
    [(run_eqpt, (".d0",)), (run_eq3nr, (".d1", ".3i")), (run_eq6, (".d1", ".6i"))],
    ids=["eqpt", "eq3nr", "eq6"],
)
def test_commands_report_missing_non_ascii_file(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    command: Callable[..., CommandResult],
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
    [(run_eqpt, ("nope.d0",)), (run_eq3nr, ("nope.d1", "nope.3i")), (run_eq6, ("nope.d1", "nope.6i"))],
)
def test_commands_ignore_errors_without_error_check(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    command: Callable[..., CommandResult],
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
    result = command(*args, timeout=30, error_check=False)

    assert f'The file "{args[0]}"'.encode() in result.stdout


@pytest.mark.parametrize(
    ("command", "args"),
    [(run_eqpt, ("data0",)), (run_eq3nr, ("data1", "input")), (run_eq6, ("data1", "input"))],
)
def test_commands_raise_if_executable_is_missing(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    command: Callable[..., CommandResult],
    args: tuple[str, ...],
) -> None:
    """
    Ensure that `run_eqpt`, `run_eq3nr` and `run_eq6` raise a `FileNotFoundError` if their executable is missing.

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
    Ensure that `run_eqpt`, `run_eq3nr` and `run_eq6` read and write files with non-ASCII names.

    The test data files are copied into a temporary directory, all named
    `stem`, and the command is run in that directory.

    @param monkeypatch The pytest monkeypatch fixture
    @param tmp_path    A temporary directory in which to run the command
    @param run         The command to run, its inputs and the extensions of the files it writes
    @param stem        The non-ASCII stem of the filenames
    """
    command = cast("Callable[..., CommandResult]", getattr(eq36, f"run_{run.executable}"))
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
        pytest.param(run_eqpt, (f"{ANSI_UNENCODABLE}.d0",), id="eqpt"),
        pytest.param(run_eqpt, (Path(f"{ANSI_UNENCODABLE}.d0"),), id="eqpt-path"),
        pytest.param(run_eq3nr, (f"{ANSI_UNENCODABLE}.d1", "input.3i"), id="eq3nr-data1"),
        pytest.param(run_eq3nr, ("data1.d1", f"{ANSI_UNENCODABLE}.3i"), id="eq3nr-input"),
        pytest.param(run_eq6, (f"{ANSI_UNENCODABLE}.d1", "input.6i"), id="eq6-data1"),
        pytest.param(run_eq6, ("data1.d1", f"{ANSI_UNENCODABLE}.6i"), id="eq6-input"),
    ],
)
def test_commands_reject_names_the_ansi_code_page_cannot_represent(
    popen_args: list[list[object]],
    command: Callable[..., CommandResult],
    args: tuple[str | Path, ...],
) -> None:
    """
    Ensure that the commands raise `UnicodeEncodeError`, before starting a process, for unencodable names.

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
        pytest.param(run_eqpt, (TOO_LONG,), id="eqpt"),
        pytest.param(run_eq3nr, (TOO_LONG, "input.3i"), id="eq3nr-data1"),
        pytest.param(run_eq3nr, ("data1.d1", TOO_LONG), id="eq3nr-input"),
        pytest.param(run_eq6, (TOO_LONG, "input.6i"), id="eq6-data1"),
        pytest.param(run_eq6, ("data1.d1", TOO_LONG), id="eq6-input"),
    ],
)
def test_commands_reject_long_names(
    popen_args: list[list[object]],
    command: Callable[..., CommandResult],
    args: tuple[str, ...],
) -> None:
    """
    Ensure that the commands raise a `ValueError`, before starting a process, for overlong names.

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
    ("command", "args"), [(run_eqpt, ("data0",)), (run_eq3nr, ("data1", "input")), (run_eq6, ("data1", "input"))]
)
def test_commands_pass_absolute_paths_with_cwd(
    run_args: list[tuple[tuple[object, ...], dict[str, object]]],
    command: Callable[..., CommandResult],
    args: tuple[str, ...],
    cwd: str | Path,
) -> None:
    """
    Ensure that, given a `cwd`, `run_eqpt`, `run_eq3nr` and `run_eq6` pass relative files to `_run` as absolute paths.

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
    ("command", "args"), [(run_eqpt, ("data0",)), (run_eq3nr, ("data1", "input")), (run_eq6, ("data1", "input"))]
)
def test_commands_pass_absolute_files_unchanged_with_cwd(
    tmp_path: Path,
    run_args: list[tuple[tuple[object, ...], dict[str, object]]],
    command: Callable[..., CommandResult],
    args: tuple[str, ...],
) -> None:
    """
    Ensure that, given a `cwd`, `run_eqpt`, `run_eq3nr` and `run_eq6` pass absolute files to `_run` unchanged.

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
    Ensure that the commands read files relative to the caller's working directory, and write to `cwd`.

    The test data files are copied into an `inputs` subdirectory of the
    caller's working directory, and the command is run with a relative `cwd`,
    which is resolved against the caller's working directory.

    @param monkeypatch The pytest monkeypatch fixture
    @param tmp_path    A temporary directory to use as the caller's working directory
    @param run         The command to run, its inputs and the extensions of the files it writes
    """
    command = cast("Callable[..., CommandResult]", getattr(eq36, f"run_{run.executable}"))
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
    Ensure that `run_eqpt`, `run_eq3nr` and `run_eq6` read the caller's files when `cwd` is a symbolic link.

    The link, in the caller's working directory, points to a directory
    elsewhere. A path that climbed out of `cwd` with `".."` would be resolved
    by the binary against the parent of the link's target, where the input
    files do not exist, rather than against the caller's working directory.

    @param monkeypatch The pytest monkeypatch fixture
    @param tmp_path    A temporary directory containing the caller's working directory and the link's target
    @param run         The command to run, its inputs and the extensions of the files it writes
    """
    command = cast("Callable[..., CommandResult]", getattr(eq36, f"run_{run.executable}"))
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
    Ensure that `run_eqpt` raises an `OSError`, naming `cwd`, if `cwd` is not an existing directory.

    @param monkeypatch The pytest monkeypatch fixture
    @param tmp_path    A temporary directory to use as the caller's working directory
    @param cwd         The (invalid) working directory in which to run the command
    @param error_type  The type of error that should be raised
    """
    monkeypatch.chdir(tmp_path)
    (tmp_path / "file").touch()

    with pytest.raises(error_type) as excinfo:
        _ = run_eqpt("data0", cwd=cwd)

    assert not isinstance(excinfo.value, Eq36Error)
    assert excinfo.value.filename == cwd


@pytest.mark.parametrize(
    ("command", "extensions"),
    [(run_eqpt, (".d0",)), (run_eq3nr, (".d1", ".3i")), (run_eq6, (".d1", ".6i"))],
    ids=["eqpt", "eq3nr", "eq6"],
)
def test_commands_reject_names_too_long_once_absolute(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    popen_args: list[list[object]],
    command: Callable[..., CommandResult],
    extensions: tuple[str, ...],
) -> None:
    """
    Ensure that, given a `cwd`, the commands reject names that are only too long once made absolute.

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


@pytest.mark.parametrize(
    ("inputfile", "name"),
    [
        ("nacl.3i", "nacl"),
        (Path("dir", "nacl.3i"), "nacl"),
        ("acid.mwb.3i", "acid.mwb"),
        ("acidmwb", "acidmwb"),
        ("nacl.txt", "nacl"),
    ],
)
def test_result_paths_are_named_after_input_file(
    run_args: list[tuple[tuple[object, ...], dict[str, object]]], inputfile: str | Path, name: str
) -> None:
    """
    Ensure that the paths in a result are named as the binaries name their output files.

    The binaries replace the last extension of the input file, if any, and
    drop its directory. These names were checked against `eq3nr` and `eqpt`.

    @param run_args  The recorded arguments of calls to `eq36.commands._run`
    @param inputfile The input file to pass to the command
    @param name      The expected stem of the output files
    """
    eq3_result = run_eq3nr("data1", inputfile)
    eq6_result = run_eq6("data1", inputfile)
    eqpt_result = run_eqpt(inputfile)

    assert len(run_args) == 3
    assert eq3_result.output_path == str(Path.cwd() / f"{name}.3o")
    assert eq3_result.pickup_path == str(Path.cwd() / f"{name}.3p")
    assert eq6_result.output_path == str(Path.cwd() / f"{name}.6o")
    assert eq6_result.pickup_path == str(Path.cwd() / f"{name}.6p")
    assert eqpt_result.output_path == str(Path.cwd() / f"{name}.d1")


@pytest.mark.parametrize("cwd_is_absolute", [True, False], ids=["absolute", "relative"])
def test_result_paths_are_in_cwd(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    run_args: list[tuple[tuple[object, ...], dict[str, object]]],
    *,
    cwd_is_absolute: bool,
) -> None:
    """
    Ensure that, given a `cwd`, the paths in a result are absolute paths in `cwd`.

    A relative `cwd` is resolved against the caller's working directory.

    @param monkeypatch     The pytest monkeypatch fixture
    @param tmp_path        A temporary directory to use as the caller's working directory
    @param run_args        The recorded arguments of calls to `eq36.commands._run`
    @param cwd_is_absolute Whether to pass `cwd` as an absolute or a relative path
    """
    monkeypatch.chdir(tmp_path)
    expected = Path.cwd() / "out"
    cwd = expected if cwd_is_absolute else Path("out")

    eq3_result = run_eq3nr("data1", Path("inputs", "nacl.3i"), cwd=cwd)
    eq6_result = run_eq6("data1", Path("inputs", "nacl.6i"), cwd=cwd)
    eqpt_result = run_eqpt(Path("inputs", "cmp.d0"), cwd=cwd)

    assert len(run_args) == 3
    assert (eq3_result.output_path, eq3_result.pickup_path) == (str(expected / "nacl.3o"), str(expected / "nacl.3p"))
    assert (eq6_result.output_path, eq6_result.pickup_path) == (str(expected / "nacl.6o"), str(expected / "nacl.6p"))
    assert eqpt_result.output_path == str(expected / "cmp.d1")


@pytest.mark.parametrize("result_type", [EqptResult, Eq3Result, Eq6Result])
def test_results_round_trip_through_json(result_type: type[CommandResult]) -> None:
    """
    Ensure that a result can be encoded as JSON and decoded unchanged.

    @param result_type The type of result to encode
    """
    paths = {"pickup_path": "/out/nacl.3p"} if result_type is not EqptResult else {}
    result = result_type(stdout=b"out\xff", stderr=b"err", output_path="/out/nacl.3o", **paths)

    assert msgspec.json.decode(msgspec.json.encode(result), type=result_type) == result


@pytest.mark.parametrize("result_type", [Eq3Result, Eq6Result])
def test_results_without_pickup_round_trip_through_json(result_type: type[Eq3Result | Eq6Result]) -> None:
    """
    Ensure that a result with no pickup path can be encoded as JSON and decoded unchanged.

    @param result_type The type of result to encode
    """
    result = result_type(stdout=b"out", stderr=b"err", output_path="/out/nacl.3o", pickup_path=None)

    assert msgspec.json.decode(msgspec.json.encode(result), type=result_type) == result


@pytest.mark.parametrize("use_cwd", [True, False], ids=["cwd", "no-cwd"])
@pytest.mark.parametrize("run", RUNS, ids=lambda run: run.executable)
def test_results_name_files_written_by_binaries(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, run: Run, *, use_cwd: bool
) -> None:
    """
    Ensure that the paths in the result of a real run name the files the binary wrote, and can be parsed.

    The paths are absolute, so they remain valid after the caller changes its
    working directory. The binary's report goes to `stdout`, not `stderr`.

    @param monkeypatch The pytest monkeypatch fixture
    @param tmp_path    A temporary directory to use as the caller's working directory
    @param run         The command to run, its inputs and the extensions of the files it writes
    @param use_cwd     Whether to run the command in an `out` subdirectory rather than the caller's directory
    """
    command = cast("Callable[..., CommandResult]", getattr(eq36, f"run_{run.executable}"))
    monkeypatch.chdir(tmp_path)
    outdir = tmp_path / "out" if use_cwd else tmp_path
    outdir.mkdir(exist_ok=True)
    args = copy_inputs(run.inputs, "test", tmp_path)

    result = command(*args, timeout=30, cwd="out" if use_cwd else None)
    monkeypatch.chdir(tmp_path.parent)

    assert b"Normal exit" in result.stdout
    assert b"Normal exit" not in result.stderr
    assert Path(result.output_path).samefile(outdir / f"test{run.extensions[0]}")
    if isinstance(result, EqptResult):
        _ = read_data1(result.output_path)
    else:
        assert result.pickup_path is not None
        assert Path(result.pickup_path).samefile(outdir / f"test{run.extensions[1]}")
        _ = parse_eq3(result.output_path) if isinstance(result, Eq3Result) else parse_eq6(result.output_path)


@pytest.mark.usefixtures("silent_run")
@pytest.mark.parametrize(
    ("command", "args", "missing"),
    [
        (run_eqpt, ("cmp.d0",), "cmp.d1"),
        (run_eq3nr, ("cmp.d1", "nacl.3i"), "nacl.3o"),
        (run_eq6, ("cmp.d1", "nacl.6i"), "nacl.6o"),
    ],
    ids=["eqpt", "eq3nr", "eq6"],
)
def test_commands_raise_if_main_output_is_missing(
    command: Callable[..., CommandResult], args: tuple[str, ...], missing: str
) -> None:
    """
    Ensure that the commands raise `FileNotFoundError` if a successful run did not write its main output.

    The error names the command and the missing file, and is not an `Eq36Error`.

    @param command The function under test
    @param args    The files to pass to `command`
    @param missing The name of the main output file, which is not written
    """
    with pytest.raises(FileNotFoundError) as excinfo:
        _ = command(*args)

    assert not isinstance(excinfo.value, Eq36Error)
    assert str(excinfo.value).startswith(f"{command.__name__.removeprefix('run_')} output file ")
    assert repr(str(Path.cwd() / missing)) in str(excinfo.value)


@pytest.mark.usefixtures("silent_run")
@pytest.mark.parametrize(
    ("command", "args"), [(run_eqpt, ("cmp.d0",)), (run_eq3nr, ("cmp.d1", "nacl.3i")), (run_eq6, ("cmp.d1", "nacl.6i"))]
)
def test_commands_do_not_require_outputs_without_error_check(
    command: Callable[..., CommandResult], args: tuple[str, ...]
) -> None:
    """
    Ensure that the commands return the path of a missing main output file if `error_check` is `False`.

    A missing pickup file has no path.

    @param command The function under test
    @param args    The files to pass to `command`
    """
    result = command(*args, error_check=False)

    assert result.stdout == b"stdout"
    assert not Path(result.output_path).exists()
    if not isinstance(result, EqptResult):
        assert result.pickup_path is None


@pytest.mark.parametrize(("command", "inputfile"), [(run_eq3nr, "nacl.3i"), (run_eq6, "nacl.6i")])
def test_eq3nr_and_eq6_do_not_require_pickup_file(
    run_args_without_pickup: RunArgs,
    command: Callable[..., Eq3Result | Eq6Result],
    inputfile: str,
) -> None:
    """
    Ensure that `run_eq3nr` and `run_eq6` succeed without a pickup file, and have no pickup path.

    The binaries do not write a pickup file if the input file says not to, so
    its absence is not an error. The stub writes only the main output file.

    @param run_args_without_pickup The recorded arguments of calls to `eq36.commands._run`
    @param command                 The function under test
    @param inputfile               The input file to pass to `command`
    """
    result = command("cmp.d1", inputfile)

    assert len(run_args_without_pickup) == 1
    assert Path(result.output_path).is_file()
    assert result.pickup_path is None


@pytest.mark.parametrize(("command", "inputfile"), [(run_eq3nr, "nacl.3i"), (run_eq6, "nacl.6i")])
@pytest.mark.parametrize("error_check", [True, False])
def test_eq3nr_and_eq6_report_pickup_file_left_by_earlier_run(
    run_args_without_pickup: RunArgs,
    command: Callable[..., Eq3Result | Eq6Result],
    inputfile: str,
    *,
    error_check: bool,
) -> None:
    """
    Ensure that `run_eq3nr` and `run_eq6` report a pickup file that exists, even if the run did not write it.

    This documents the current behavior: whether the pickup file exists is
    checked, not whether the run wrote it, regardless of `error_check`.

    @param run_args_without_pickup The recorded arguments of calls to `eq36.commands._run`
    @param command                 The function under test
    @param inputfile               The input file to pass to `command`
    @param error_check             Whether or not to check the output of the command for errors
    """
    stale = Path.cwd() / Path(inputfile).with_suffix(inputfile[-3:-1] + "p").name
    stale.touch()

    result = command("cmp.d1", inputfile, error_check=error_check)

    assert len(run_args_without_pickup) == 1
    assert result.pickup_path == str(stale)


def test_eq3nr_runs_without_writing_pickup_file(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """
    Ensure that `run_eq3nr` succeeds on a problem that turns off the pickup file, which the binary then does not write.

    @param monkeypatch The pytest monkeypatch fixture
    @param tmp_path    A temporary directory in which to run the command
    """
    molality = ValueConstraint.MOLALITY
    problem = Eq3Problem(
        title="A 0.1 molal sodium chloride solution without a pickup file",
        temperature=25.0,
        electrical_balance=BalanceOn(species="Cl-"),
        redox=LogFO2(log_bars=-0.7),
        basis_species=(
            BasisConstraint(species="Na+", constraint=Valued(kind=molality, value=0.1)),
            BasisConstraint(species="Cl-", constraint=Valued(kind=molality, value=0.1)),
            BasisConstraint(species="H+", constraint=Valued(kind=ValueConstraint.PH, value=7.0)),
        ),
        model_options=Eq3ModelOptions(pickup_file=PickupFile.NONE),
    )
    monkeypatch.chdir(tmp_path)
    (data1,) = copy_inputs(["eqpt/cmp.d1"], "cmp", tmp_path)
    with Path("nopickup.3i").open("w") as fp:
        dump_eq3(Eq3Input(problems=(problem,)), fp)

    result = run_eq3nr(data1, "nopickup.3i", timeout=30)

    assert Path(result.output_path).is_file()
    assert result.pickup_path is None
    assert not (Path.cwd() / "nopickup.3p").exists()


@pytest.mark.parametrize(
    ("command", "args"), [(run_eqpt, ("data0",)), (run_eq3nr, ("data1", "input")), (run_eq6, ("data1", "input"))]
)
def test_commands_take_options_by_keyword_only(
    run_args: list[tuple[tuple[object, ...], dict[str, object]]],
    command: Callable[..., CommandResult],
    args: tuple[str, ...],
) -> None:
    """
    Ensure that the commands reject `timeout`, `error_check` and `cwd` passed positionally, before running anything.

    @param run_args The recorded arguments of calls to `eq36.commands._run`
    @param command  The function under test
    @param args     The files to pass to `command`
    """
    for options in [(10,), (10, False), (10, False, "out")]:
        with pytest.raises(TypeError):
            _ = command(*args, *options)

    assert run_args == []
