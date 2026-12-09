"""
Test the asynchronous execution of commands via `eq36.async_commands._run`.

The Python interpreter running the tests stands in for the EQ3/6 binaries so that the output, exit code and runtime of
the command can be controlled. Each case is also run through the synchronous `eq36.commands._run`, which the
asynchronous version must match.
"""

from __future__ import annotations

import asyncio
import contextlib
import gc
import signal
import sys
import warnings
from dataclasses import dataclass, field
from subprocess import TimeoutExpired
from typing import TYPE_CHECKING

import pytest

from eq36 import commands
from eq36.async_commands import _run
from eq36.commands import Eq36Error, Eq36TimeoutError, EqptError, RunCode

if TYPE_CHECKING:
    from asyncio.subprocess import Process

## A Python script which writes an EQ3/6-style error message to `stdout`
ERROR_SCRIPT = "print(' * Error - (EQPT/test) Something went wrong.', flush=True)"

## A Python script which takes much longer than the timeouts used in the tests
SLOW_SCRIPT = "import time; time.sleep(30)"


async def python(
    script: str,
    *,
    timeout: float | None = None,
    error_type: type[Eq36Error] = Eq36Error,
    fname: str | None = None,
    error_check: bool = True,
) -> tuple[bytes, bytes]:
    """
    Run a Python script asynchronously as though it were an EQ3/6 command.

    @param script      The Python source to run
    @param timeout     An optional timeout for the command (in seconds)
    @param error_type  The type of error to raise if an error is found in `stdout` or the
                       command exits with a non-zero exit code
    @param fname       An optional filename to include in any generated error messages
    @param error_check Whether or not to check `stdout` for error messages

    @return A tuple of the `stdout` and `stderr` output of the command
    """
    return await _run(
        sys.executable, "-c", script, timeout=timeout, error_type=error_type, fname=fname, error_check=error_check
    )


@pytest.mark.asyncio
async def test_run_returns_output() -> None:
    """Ensure that `stdout` and `stderr` are returned for a successful command."""
    stdout, stderr = await python("import sys; print('out'); print('err', file=sys.stderr)")

    assert stdout.strip() == b"out"
    assert stderr.strip() == b"err"


@pytest.mark.asyncio
async def test_run_raises_if_command_does_not_exist() -> None:
    """Ensure that an `OSError`, rather than an `Eq36Error`, is raised if the command cannot be executed."""
    with pytest.raises(OSError) as excinfo:  # noqa: PT011
        _ = await _run("/not/an/eq36/executable", error_type=Eq36Error)

    assert not isinstance(excinfo.value, Eq36Error)


@pytest.mark.asyncio
async def test_run_raises_on_error_output() -> None:
    """Ensure that an error of the provided type is raised if `stdout` contains an error message."""
    with pytest.raises(EqptError, match="Something went wrong") as excinfo:
        _ = await python(ERROR_SCRIPT, error_type=EqptError, fname="data0")

    assert type(excinfo.value) is EqptError
    assert excinfo.value.code == RunCode.EQPT_ERROR
    assert str(excinfo.value).endswith(" in file 'data0'")


@pytest.mark.asyncio
async def test_run_ignores_error_output_without_error_check() -> None:
    """Ensure that error messages in `stdout` are ignored if `error_check` is `False`."""
    stdout, _ = await python(ERROR_SCRIPT, error_type=EqptError, error_check=False)

    assert b"Something went wrong" in stdout


@pytest.mark.asyncio
@pytest.mark.parametrize("error_check", [True, False])
async def test_run_raises_on_nonzero_exit_code(*, error_check: bool) -> None:
    """
    Ensure that an error of the provided type, with the exit code, is raised if the command exits with an error.

    @param error_check Whether or not to check `stdout` for error messages
    """
    exit_code = 3
    with pytest.raises(EqptError) as excinfo:
        _ = await python(f"raise SystemExit({exit_code})", error_type=EqptError, error_check=error_check)

    assert type(excinfo.value) is EqptError
    assert excinfo.value.code == exit_code


@pytest.mark.skipif(sys.platform == "win32", reason="processes are not terminated by signals on Windows")
@pytest.mark.asyncio
@pytest.mark.parametrize("error_check", [True, False])
async def test_run_raises_on_signal(*, error_check: bool) -> None:
    """
    Ensure that an error of the provided type, with a negative exit code, is raised if the command is killed.

    @param error_check Whether or not to check `stdout` for error messages
    """
    script = "import os, signal; os.kill(os.getpid(), signal.SIGKILL)"
    with pytest.raises(EqptError) as excinfo:
        _ = await python(script, error_type=EqptError, error_check=error_check)

    assert type(excinfo.value) is EqptError
    assert excinfo.value.code == -signal.SIGKILL


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("script", "error_check", "message"),
    [
        (SLOW_SCRIPT, True, "timed out without errors"),
        (SLOW_SCRIPT, False, "timed out"),
        (f"{ERROR_SCRIPT}; {SLOW_SCRIPT}", False, "timed out"),
    ],
)
async def test_run_raises_on_timeout(script: str, message: str, *, error_check: bool) -> None:
    """
    Ensure that an `Eq36TimeoutError` with `RunCode.TIMEOUT` is raised if the command times out.

    The error carries the command and the timeout, and is caused by a `TimeoutExpired` for the command line, holding the
    output, as the synchronous version is.

    @param script      The Python source to run
    @param message     The expected error message, less the command
    @param error_check Whether or not to check `stdout` for error messages
    """
    with pytest.raises(Eq36TimeoutError) as excinfo:
        _ = await python(script, timeout=0.5, error_type=EqptError, error_check=error_check)

    assert type(excinfo.value) is Eq36TimeoutError
    assert excinfo.value.code == RunCode.TIMEOUT
    assert str(excinfo.value) == f"{sys.executable} {message}"
    assert excinfo.value.cmd == sys.executable
    assert excinfo.value.timeout == 0.5
    cause = excinfo.value.__cause__
    assert isinstance(cause, TimeoutExpired)
    assert cause.cmd == [sys.executable, "-c", script]
    assert cause.timeout == 0.5
    assert isinstance(cause.output, bytes)


@pytest.mark.asyncio
async def test_run_raises_on_timeout_with_errors() -> None:
    """
    Ensure that a timeout reports, and is caused by, an error message written to `stdout` before the timeout.

    The output written before the timeout is kept, so the error message is found.
    """
    with pytest.raises(Eq36TimeoutError) as excinfo:
        _ = await python(f"{ERROR_SCRIPT}; {SLOW_SCRIPT}", timeout=0.5, error_type=EqptError)

    assert type(excinfo.value) is Eq36TimeoutError
    assert excinfo.value.code == RunCode.TIMEOUT
    assert str(excinfo.value) == f"{sys.executable} timed out with errors"
    assert type(excinfo.value.__cause__) is EqptError
    assert excinfo.value.__cause__.code == RunCode.EQPT_ERROR


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("script", "error_check", "message"),
    [
        (SLOW_SCRIPT, True, "timed out without errors in file 'data0'"),
        (f"{ERROR_SCRIPT}; {SLOW_SCRIPT}", True, "timed out with errors in file 'data0'"),
        (SLOW_SCRIPT, False, "timed out on file 'data0'"),
        (f"{ERROR_SCRIPT}; {SLOW_SCRIPT}", False, "timed out on file 'data0'"),
    ],
)
async def test_run_timeout_includes_filename(script: str, message: str, *, error_check: bool) -> None:
    """
    Ensure that the filename, if provided, is included in the timeout error message.

    @param script      The Python source to run
    @param message     The expected error message, less the command
    @param error_check Whether or not to check `stdout` for error messages
    """
    with pytest.raises(Eq36TimeoutError) as excinfo:
        _ = await python(script, timeout=0.5, fname="data0", error_check=error_check)

    assert str(excinfo.value) == f"{sys.executable} {message}"


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("script", "timeout", "error_check"),
    [
        pytest.param(ERROR_SCRIPT, None, True, id="error"),
        pytest.param("raise SystemExit(3)", None, True, id="exit-code"),
        pytest.param(SLOW_SCRIPT, 0.5, True, id="timeout"),
        pytest.param(SLOW_SCRIPT, 0.5, False, id="timeout-without-error-check"),
        pytest.param(f"{ERROR_SCRIPT}; {SLOW_SCRIPT}", 0.5, True, id="timeout-with-errors"),
    ],
)
async def test_run_matches_synchronous_run(script: str, timeout: float | None, *, error_check: bool) -> None:
    """
    Ensure that the asynchronous `_run` raises the same error as the synchronous one, with the same cause.

    The type, message and code of the error are compared, as are the type, command line and timeout of its cause.

    @param script      The Python source to run
    @param timeout     An optional timeout for the command (in seconds)
    @param error_check Whether or not to check `stdout` for error messages
    """

    def describe(error: Eq36Error) -> tuple[object, ...]:
        cause = error.__cause__
        return (
            type(error),
            str(error),
            error.code,
            type(cause),
            getattr(cause, "cmd", None),
            getattr(cause, "timeout", None),
        )

    kwargs = {"timeout": timeout, "error_type": EqptError, "fname": "data0", "error_check": error_check}
    with pytest.raises(Eq36Error) as async_info:
        _ = await _run(sys.executable, "-c", script, **kwargs)
    with pytest.raises(Eq36Error) as sync_info:
        _ = commands._run(sys.executable, "-c", script, **kwargs)  # noqa: SLF001

    assert describe(async_info.value) == describe(sync_info.value)


@dataclass
class Started:
    """The processes that `_run` has started."""

    ## The started processes, in order
    processes: list[Process] = field(default_factory=list)
    ## Set once a process has been started
    event: asyncio.Event = field(default_factory=asyncio.Event)


@pytest.fixture
def started(monkeypatch: pytest.MonkeyPatch) -> Started:
    """
    Record each process that `_run` starts.

    @param monkeypatch The pytest monkeypatch fixture

    @return The record of the started processes
    """
    record = Started()
    create = asyncio.subprocess.create_subprocess_exec

    async def create_and_record(*args: str, **kwargs: object) -> Process:
        process = await create(*args, **kwargs)  # pyrefly: ignore[bad-argument-type]
        record.processes.append(process)
        record.event.set()
        return process

    monkeypatch.setattr(asyncio.subprocess, "create_subprocess_exec", create_and_record)
    return record


@pytest.mark.asyncio
async def test_run_kills_command_if_cancelled(started: Started) -> None:
    """
    Ensure that the command is killed, and waited for, if the task running it is cancelled.

    The command would otherwise run for `SLOW_SCRIPT`'s 30 seconds. Its exit code is set, so it has been waited for.

    @param started The processes started by `_run`
    """
    task = asyncio.create_task(python(SLOW_SCRIPT))
    _ = await started.event.wait()
    _ = task.cancel()

    with pytest.raises(asyncio.CancelledError):
        await task

    assert len(started.processes) == 1
    assert started.processes[0].returncode is not None
    assert started.processes[0].returncode != 0


@pytest.mark.asyncio
async def test_run_kills_command_if_interrupted(monkeypatch: pytest.MonkeyPatch, started: Started) -> None:
    """
    Ensure that the command is killed if an error other than a timeout interrupts the wait for it.

    `asyncio.wait` is replaced with a stub which raises a `RuntimeError`, leaving the command running.

    @param monkeypatch The pytest monkeypatch fixture
    @param started     The processes started by `_run`
    """

    async def wait(*_args: object, **_kwargs: object) -> object:
        msg = "interrupted"
        raise RuntimeError(msg)

    monkeypatch.setattr(asyncio, "wait", wait)
    with pytest.raises(RuntimeError, match="interrupted"):
        _ = await python(SLOW_SCRIPT)

    assert len(started.processes) == 1
    assert started.processes[0].returncode is not None
    assert started.processes[0].returncode != 0


@pytest.mark.parametrize(
    "script",
    [
        pytest.param("print('ok')", id="success"),
        pytest.param(ERROR_SCRIPT, id="error"),
        pytest.param(SLOW_SCRIPT, id="timeout"),
    ],
)
def test_run_leaves_no_unclosed_resources(script: str) -> None:
    """
    Ensure that `_run` closes the subprocess and its pipes, whether the command succeeds, fails or times out.

    An unclosed subprocess transport or pipe would emit a `ResourceWarning` once collected. The event loop is run, and
    closed, by `asyncio.run` so that its resources are released before collecting.

    @param script The Python source to run
    """
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always", ResourceWarning)
        with contextlib.suppress(Eq36Error):
            _ = asyncio.run(python(script, timeout=0.5, error_type=EqptError))
        _ = gc.collect()

    assert [warning for warning in caught if issubclass(warning.category, ResourceWarning)] == []
