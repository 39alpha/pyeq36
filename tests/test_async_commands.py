"""
Test the asynchronous `eqpt`, `eq3nr` and `eq6` functions in `eq36.async_commands`.

Most tests replace `eq36.async_commands._run` with a stub, which records its arguments and writes the files the binary
would; the rest run the binaries on the EQ3/6 test data, in a temporary working directory.
"""

from __future__ import annotations

import asyncio
import errno
from pathlib import Path
from typing import TYPE_CHECKING, NoReturn, TypeAlias, cast

import pytest

from eq36 import async_commands, commands
from eq36.async_commands import eq3nr, eq6, eqpt
from eq36.commands import Eq3Error, Eq3Result, Eq6Error, Eq6Result, Eq36Error, EqptError, EqptResult
from eq36.outputs import parse_eq3, parse_eq6, read_data1
from eq36.paths import get_execpath
from tests.runs import RUNS, Run, copy_inputs

if TYPE_CHECKING:
    from collections.abc import Awaitable, Callable

    ## The result of any of the commands
    CommandResult: TypeAlias = EqptResult | Eq3Result | Eq6Result

## The arguments of the recorded calls to `eq36.async_commands._run`
RunArgs: TypeAlias = "list[tuple[tuple[object, ...], dict[str, object]]]"

## The extensions of the files that each binary writes by default: its main output file and its pickup file, if any
OUTPUT_EXTENSIONS = {"eqpt": (".d1",), "eq3nr": (".3o", ".3p"), "eq6": (".6o", ".6p")}

## Each command, with the files to pass to it
COMMANDS = [
    pytest.param(eqpt, ("data0",), id="eqpt"),
    pytest.param(eq3nr, ("data1", "input"), id="eq3nr"),
    pytest.param(eq6, ("data1", "input"), id="eq6"),
]


def stub_run(monkeypatch: pytest.MonkeyPatch, *, write_main: bool = True, write_pickup: bool = True) -> RunArgs:
    """
    Replace `eq36.async_commands._run` with a stub which records its arguments and writes empty output files.

    Like the binary, the stub writes its files, named after its last argument, to its working directory, creating the
    directory if needed.

    @param monkeypatch  The pytest monkeypatch fixture
    @param write_main   Whether to write the main output file
    @param write_pickup Whether to write the pickup file, if the binary writes one

    @return A list to which the positional and keyword arguments of each call are appended
    """
    calls: RunArgs = []

    def write_outputs(args: tuple[object, ...], kwargs: dict[str, object]) -> None:
        cwd = Path(cast("str | Path | None", kwargs.get("cwd")) or ".")
        cwd.mkdir(parents=True, exist_ok=True)
        main, *pickup = OUTPUT_EXTENSIONS[Path(cast("str | Path", args[0])).stem]
        extensions = ([main] if write_main else []) + (pickup if write_pickup else [])
        for extension in extensions:
            (cwd / Path(cast("str", args[-1])).with_suffix(extension).name).touch()

    async def stub(*args: object, **kwargs: object) -> tuple[bytes, bytes]:
        calls.append((args, kwargs))
        write_outputs(args, kwargs)
        return b"stdout", b"stderr"

    monkeypatch.setattr(async_commands, "_run", stub)
    return calls


@pytest.fixture
def run_args(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> RunArgs:
    """
    Replace `eq36.async_commands._run` with a stub which writes the main output and pickup files, in `tmp_path`.

    @param monkeypatch The pytest monkeypatch fixture
    @param tmp_path    A temporary directory in which to run the test

    @return A list to which the positional and keyword arguments of each call are appended
    """
    monkeypatch.chdir(tmp_path)
    return stub_run(monkeypatch)


@pytest.mark.asyncio
@pytest.mark.parametrize("error_check", [True, False])
@pytest.mark.parametrize(
    ("command", "args", "error_type"),
    [
        pytest.param(eqpt, ("data0",), EqptError, id="eqpt"),
        pytest.param(eq3nr, ("data1", "input"), Eq3Error, id="eq3nr"),
        pytest.param(eq6, ("data1", "input"), Eq6Error, id="eq6"),
    ],
)
async def test_commands_run_executable(
    run_args: RunArgs,
    command: Callable[..., Awaitable[CommandResult]],
    args: tuple[str, ...],
    error_type: type[Eq36Error],
    *,
    error_check: bool,
) -> None:
    """
    Ensure that the commands run their executable on their files, with the appropriate options.

    @param run_args    The recorded arguments of calls to `eq36.async_commands._run`
    @param command     The function under test
    @param args        The files to pass to `command`
    @param error_type  The type of error that `command` should raise
    @param error_check Whether or not to check `stdout` for error messages
    """
    _ = await command(*args, timeout=10, error_check=error_check)

    assert run_args == [
        (
            (get_execpath(command.__name__), *args),
            {"timeout": 10, "fname": args[-1], "error_type": error_type, "error_check": error_check, "cwd": None},
        ),
    ]


@pytest.mark.asyncio
@pytest.mark.parametrize(("command", "args"), COMMANDS)
async def test_commands_check_errors_by_default(
    run_args: RunArgs, command: Callable[..., Awaitable[CommandResult]], args: tuple[str, ...]
) -> None:
    """
    Ensure that the commands check the output of their executable for errors by default.

    @param run_args The recorded arguments of calls to `eq36.async_commands._run`
    @param command  The function under test
    @param args     The files to pass to `command`
    """
    _ = await command(*args)

    assert run_args[0][1]["error_check"] is True


@pytest.mark.asyncio
@pytest.mark.parametrize(("command", "args"), COMMANDS)
async def test_commands_pass_absolute_paths_with_cwd(
    run_args: RunArgs, command: Callable[..., Awaitable[CommandResult]], args: tuple[str, ...]
) -> None:
    """
    Ensure that, given a `cwd`, the commands pass relative files to `_run` as absolute paths.

    The files are resolved against the caller's working directory rather than `cwd`, and `cwd` and the filename used in
    error messages are passed on unchanged.

    @param run_args The recorded arguments of calls to `eq36.async_commands._run`
    @param command  The function under test
    @param args     The (relative) files to pass to `command`
    """
    _ = await command(*args, cwd="out")

    passed, options = run_args[0]
    assert passed[1:] == tuple((Path.cwd() / arg).as_posix() for arg in args)
    assert options["cwd"] == "out"
    assert options["fname"] == args[-1]


@pytest.mark.asyncio
@pytest.mark.parametrize("cwd", [None, "out"], ids=["no-cwd", "cwd"])
async def test_commands_return_results(run_args: RunArgs, cwd: str | None) -> None:
    """
    Ensure that the commands return their output and the absolute paths of the files they wrote, in `cwd`.

    @param run_args The recorded arguments of calls to `eq36.async_commands._run`
    @param cwd      The working directory in which to run the commands, or `None`
    """
    outdir = Path.cwd() / cwd if cwd is not None else Path.cwd()

    results = [
        await eqpt("cmp.d0", cwd=cwd),
        await eq3nr("cmp.d1", Path("inputs", "nacl.3i"), cwd=cwd),
        await eq6("cmp.d1", Path("inputs", "nacl.6i"), cwd=cwd),
    ]

    assert len(run_args) == 3
    assert results == [
        EqptResult(stdout=b"stdout", stderr=b"stderr", output_path=str(outdir / "cmp.d1")),
        Eq3Result(
            stdout=b"stdout",
            stderr=b"stderr",
            output_path=str(outdir / "nacl.3o"),
            pickup_path=str(outdir / "nacl.3p"),
        ),
        Eq6Result(
            stdout=b"stdout",
            stderr=b"stderr",
            output_path=str(outdir / "nacl.6o"),
            pickup_path=str(outdir / "nacl.6p"),
        ),
    ]


@pytest.mark.asyncio
@pytest.mark.parametrize(("command", "inputfile"), [(eq3nr, "nacl.3i"), (eq6, "nacl.6i")])
async def test_eq3nr_and_eq6_do_not_require_pickup_file(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    command: Callable[..., Awaitable[Eq3Result | Eq6Result]],
    inputfile: str,
) -> None:
    """
    Ensure that `eq3nr` and `eq6` succeed without a pickup file, and have no pickup path.

    @param monkeypatch The pytest monkeypatch fixture
    @param tmp_path    A temporary directory in which to run the test
    @param command     The function under test
    @param inputfile   The input file to pass to `command`
    """
    monkeypatch.chdir(tmp_path)
    _ = stub_run(monkeypatch, write_pickup=False)

    result = await command("cmp.d1", inputfile)

    assert Path(result.output_path).is_file()  # noqa: ASYNC240
    assert result.pickup_path is None


@pytest.mark.asyncio
@pytest.mark.parametrize(("command", "args"), COMMANDS)
async def test_commands_raise_if_main_output_is_missing(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    command: Callable[..., Awaitable[CommandResult]],
    args: tuple[str, ...],
) -> None:
    """
    Ensure that the commands raise `FileNotFoundError` if a successful run did not write its main output file.

    @param monkeypatch The pytest monkeypatch fixture
    @param tmp_path    A temporary directory in which to run the test
    @param command     The function under test
    @param args        The files to pass to `command`
    """
    monkeypatch.chdir(tmp_path)
    _ = stub_run(monkeypatch, write_main=False, write_pickup=False)

    with pytest.raises(FileNotFoundError, match=f"^{command.__name__} output file "):
        _ = await command(*args)


@pytest.mark.asyncio
@pytest.mark.parametrize(("command", "args"), COMMANDS)
async def test_commands_do_not_require_outputs_without_error_check(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    command: Callable[..., Awaitable[CommandResult]],
    args: tuple[str, ...],
) -> None:
    """
    Ensure that the commands return the path of a missing main output file if `error_check` is `False`.

    @param monkeypatch The pytest monkeypatch fixture
    @param tmp_path    A temporary directory in which to run the test
    @param command     The function under test
    @param args        The files to pass to `command`
    """
    monkeypatch.chdir(tmp_path)
    _ = stub_run(monkeypatch, write_main=False, write_pickup=False)

    result = await command(*args, error_check=False)

    assert not Path(result.output_path).exists()  # noqa: ASYNC240
    if not isinstance(result, EqptResult):
        assert result.pickup_path is None


@pytest.mark.parametrize(("command", "args"), COMMANDS)
def test_commands_take_options_by_keyword_only(
    command: Callable[..., Awaitable[CommandResult]], args: tuple[str, ...]
) -> None:
    """
    Ensure that the commands reject `timeout`, `error_check` and `cwd` passed positionally, when called.

    @param command The function under test
    @param args    The files to pass to `command`
    """
    for options in [(10,), (10, False), (10, False, "out")]:
        with pytest.raises(TypeError):
            _ = command(*args, *options)


@pytest.mark.asyncio
@pytest.mark.parametrize("use_cwd", [True, False], ids=["cwd", "no-cwd"])
@pytest.mark.parametrize("run", RUNS, ids=lambda run: run.executable)
async def test_commands_run_binaries(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, run: Run, *, use_cwd: bool
) -> None:
    """
    Ensure that the commands run their binary, returning paths to the files it wrote, which can be parsed.

    The paths match those that the synchronous command returns for the same run.

    @param monkeypatch The pytest monkeypatch fixture
    @param tmp_path    A temporary directory to use as the caller's working directory
    @param run         The command to run, its inputs and the extensions of the files it writes
    @param use_cwd     Whether to run the command in an `out` subdirectory rather than the caller's directory
    """
    command = cast("Callable[..., Awaitable[CommandResult]]", getattr(async_commands, run.executable))
    sync_command = cast("Callable[..., CommandResult]", getattr(commands, run.executable))
    monkeypatch.chdir(tmp_path)
    outdir = tmp_path / "out" if use_cwd else tmp_path
    outdir.mkdir(exist_ok=True)
    args = copy_inputs(run.inputs, "test", tmp_path)
    cwd = "out" if use_cwd else None

    result = await command(*args, timeout=30, cwd=cwd)

    assert b"Normal exit" in result.stdout
    assert Path(result.output_path).samefile(outdir / f"test{run.extensions[0]}")  # noqa: ASYNC240
    if isinstance(result, EqptResult):
        _ = read_data1(result.output_path)
    else:
        assert result.pickup_path is not None
        _ = parse_eq3(result.output_path) if isinstance(result, Eq3Result) else parse_eq6(result.output_path)

    sync_result = sync_command(*args, timeout=30, cwd=cwd)
    assert result.output_path == sync_result.output_path
    if not isinstance(result, EqptResult):
        assert result.pickup_path == cast("Eq3Result | Eq6Result", sync_result).pickup_path


@pytest.mark.asyncio
async def test_commands_run_concurrently(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """
    Ensure that several commands can run concurrently, each in its own working directory.

    The same input file is run in three directories at once, so each must read and write only its own files.

    @param monkeypatch The pytest monkeypatch fixture
    @param tmp_path    A temporary directory to use as the caller's working directory
    """
    monkeypatch.chdir(tmp_path)
    data1, threei = copy_inputs(["eqpt/cmp.d1", "eq3nr/cmp/acidmwb.3i"], "test", tmp_path)
    outdirs = [tmp_path / f"run{n}" for n in range(3)]
    for outdir in outdirs:
        outdir.mkdir()

    results = await asyncio.gather(*(eq3nr(data1, threei, timeout=30, cwd=outdir) for outdir in outdirs))

    assert [result.output_path for result in results] == [str(outdir / "test.3o") for outdir in outdirs]
    assert all(b"Normal exit" in result.stdout for result in results)
    assert not (tmp_path / "test.3o").exists()


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("cwd", "error_type", "error_number"),
    [("missing", FileNotFoundError, errno.ENOENT), ("file", NotADirectoryError, errno.ENOTDIR)],
)
async def test_commands_raise_for_invalid_cwd(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, cwd: str, error_type: type[OSError], error_number: int
) -> None:
    """
    Ensure that `eqpt` raises an `OSError`, naming `cwd`, before starting a process, if `cwd` is not a directory.

    `cwd` is checked before the binary is started, so the error is the same on every platform.

    @param monkeypatch  The pytest monkeypatch fixture
    @param tmp_path     A temporary directory to use as the caller's working directory
    @param cwd          The (invalid) working directory in which to run the command
    @param error_type   The type of error that should be raised
    @param error_number The `errno` of the error
    """
    monkeypatch.chdir(tmp_path)
    (tmp_path / "file").touch()
    started: list[object] = []

    async def create_subprocess_exec(*args: object, **_kwargs: object) -> NoReturn:
        started.append(args)
        msg = "a process was started"
        raise AssertionError(msg)

    monkeypatch.setattr(asyncio.subprocess, "create_subprocess_exec", create_subprocess_exec)

    with pytest.raises(error_type) as excinfo:
        _ = await eqpt("data0", cwd=cwd)

    assert not isinstance(excinfo.value, Eq36Error)
    assert (excinfo.value.errno, excinfo.value.filename) == (error_number, cwd)
    assert started == []
