"""
Provide asynchronous versions of the functions in `eq36.commands`, for running the EQ3/6 binaries.

The functions take the same arguments, return the same results and raise the
same errors as their synchronous counterparts, but await the binary rather
than blocking, so that several can run at once, for example with
`asyncio.gather`. If the task awaiting a binary is stopped with `Task.cancel`,
the binary is killed. These functions are not exported from `eq36`; import
them from this module.
"""

from __future__ import annotations

import asyncio
import contextlib
import os
import subprocess
from typing import TYPE_CHECKING

from eq36.commands import (
    Eq3Error,
    Eq3Result,
    Eq6Error,
    Eq6Result,
    Eq36Error,
    EqptError,
    EqptResult,
    _error_guard,
    _output_path,
    _timeout_guard,
)
from eq36.paths import check_filepath, get_execpath, standardize_path

if TYPE_CHECKING:
    from pathlib import Path


async def _run(  # noqa: PLR0913
    cmd: str | Path,
    *args: str,
    timeout: float | None = None,
    error_type: type[Eq36Error],
    fname: str | Path | None = None,
    error_check: bool = True,
    cwd: str | Path | None = None,
) -> tuple[bytes, bytes]:
    """
    Run an EQ3/6 command asynchronously and return the `stdout` and `stderr` output.

    This matches `eq36.commands._run`. If the command times out, it is killed
    and the output it wrote before the timeout is kept, so that any error
    message in it is reported. If the command is interrupted in any other way,
    such as by calling `cancel` on the task awaiting it, it is killed and
    waited for before the error is raised again.

    @private

    @param cmd         The filepath of the command to run
    @param args        Arguments to pass to the command
    @param timeout     An optional timeout for the command (in seconds)
    @param error_type  The type of error to raise if an error is found in `stdout` or the
                       command exits with a non-zero exit code
    @param fname       An optional filename to include in any generated error messages
    @param error_check Whether or not to check `stdout` for error messages
    @param cwd         An optional working directory in which to run the
                       command; if `None`, the command is run in the current
                       working directory

    @return A tuple of the `stdout` and `stderr` output of the command

    @throws Eq36Error of type `error_type` if `stdout` includes an error message and `error_check == True`
    @throws Eq36Error of type `error_type` with the process' exit code if the command exits with a
            non-zero exit code (e.g. segfaults)
    @throws Eq36TimeoutError if the command times out (see
            `eq36.commands._timeout_guard`)
    @throws FileNotFoundError if `cwd` does not exist
    @throws NotADirectoryError if `cwd` is not a directory
    @throws OSError if the command cannot be executed
    @throws asyncio.CancelledError if `cancel` is called on the task awaiting
            the command, once the command has been killed
    """
    if cwd is not None:
        check_filepath(cwd, is_dir=True)

    process = await asyncio.subprocess.create_subprocess_exec(
        str(cmd),
        *args,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        cwd=cwd,
    )

    com = asyncio.ensure_future(process.communicate())
    try:
        done, _ = await asyncio.wait({com}, timeout=timeout)
        if not done:
            assert timeout is not None

            with contextlib.suppress(ProcessLookupError):
                process.kill()
            stdout, stderr = await com
            _timeout_guard(
                cmd,
                stdout,
                stderr,
                *args,
                timeout=timeout,
                error_type=error_type,
                fname=fname,
                error_check=error_check,
            )

        stdout, stderr = com.result()
    except BaseException:
        with contextlib.suppress(ProcessLookupError):
            process.kill()
        _ = com.cancel()
        await process.wait()
        raise

    if error_check:
        _error_guard(stdout, str(cmd), error_type, fname=fname)

    if process.returncode != 0:
        msg = f"{cmd} failed with an unknown error (code: {process.returncode})"
        raise error_type(msg, code=process.returncode)

    return stdout, stderr


async def eqpt(
    data0: str | Path,
    *,
    timeout: float | None = None,
    error_check: bool = True,
    cwd: str | Path | None = None,
) -> EqptResult:
    """
    Run `eqpt` on a data0 file asynchronously.

    This matches `eq36.commands.eqpt`, but awaits the binary rather than
    blocking. All generated files are left in `cwd`, or the current working
    directory if `cwd` is `None`, even if an error occurs. Relative filepaths
    are interpreted relative to the current working directory, not `cwd`. If
    `cancel` is called on the task awaiting the binary, the binary is killed.

    @param data0       The filepath of an EQ3/6 data0 file
    @param timeout     An optional (keyword-only) timeout for the command (in
                       seconds)
    @param error_check Whether or not to check the output of the command for
                       errors (keyword-only)
    @param cwd         An optional (keyword-only) working directory in which to
                       run the command

    @return An `EqptResult` with the `stdout` and `stderr` output of the command
            and the path of the data1 file

    @throws EqptError if `stdout` includes an error message and `error_check == True`
    @throws EqptError with the process' exit code if the command exits with a non-zero exit code (e.g. segfaults)
    @throws Eq36TimeoutError if the command times out
    @throws FileNotFoundError if the `bin` directory does not exist
    @throws NotADirectoryError if the `bin` path is not a directory
    @throws FileNotFoundError if the `eqpt` executable is not found
    @throws FileNotFoundError if `cwd` does not exist
    @throws NotADirectoryError if `cwd` is not a directory
    @throws UnicodeEncodeError if a filepath cannot be encoded, e.g. on Windows if the ANSI code page cannot
            represent it
    @throws ValueError if a filepath is longer than `MAX_FILEPATH_BYTES` bytes once encoded
            (if `cwd` is provided, relative filepaths are checked once made
            absolute)
    @throws FileNotFoundError if `error_check == True` and the data1 file
            does not exist once the command completes
    @throws OSError if the executable cannot be executed
    """
    stdout, stderr = await _run(
        get_execpath("eqpt"),
        standardize_path(data0, cwd),
        timeout=timeout,
        fname=data0,
        error_type=EqptError,
        error_check=error_check,
        cwd=cwd,
    )

    return EqptResult(
        stdout=stdout,
        stderr=stderr,
        output_path=_output_path("eqpt", data0, ".d1", cwd=cwd, error_check=error_check),
    )


async def eq3nr(
    data1: str | Path,
    threei: str | Path,
    *,
    timeout: float | None = None,
    error_check: bool = True,
    cwd: str | Path | None = None,
) -> Eq3Result:
    """
    Run `eq3nr` on a data1 and a 3i file asynchronously.

    This matches `eq36.commands.eq3nr`, but awaits the binary rather than
    blocking. All generated files are left in `cwd`, or the current working
    directory if `cwd` is `None`, even if an error occurs. Relative filepaths
    are interpreted relative to the current working directory, not `cwd`. If
    `cancel` is called on the task awaiting the binary, the binary is killed.

    @param data1       The filepath of an EQ3/6 data1 file
    @param threei      The filepath of an EQ3NR input (3i) file
    @param timeout     An optional (keyword-only) timeout for the command (in
                       seconds)
    @param error_check Whether or not to check the output of the command for
                       errors (keyword-only)
    @param cwd         An optional (keyword-only) working directory in which to
                       run the command

    @return An `Eq3Result` with the `stdout` and `stderr` output of the command,
            the path of the output file and the path of the pickup file, if
            it exists

    @throws Eq3Error if `stdout` includes an error message and `error_check == True`
    @throws Eq3Error with the process' exit code if the command exits with a non-zero exit code (e.g. segfaults)
    @throws Eq36TimeoutError if the command times out
    @throws FileNotFoundError if the `bin` directory does not exist
    @throws NotADirectoryError if the `bin` path is not a directory
    @throws FileNotFoundError if the `eq3nr` executable is not found
    @throws FileNotFoundError if `cwd` does not exist
    @throws NotADirectoryError if `cwd` is not a directory
    @throws UnicodeEncodeError if a filepath cannot be encoded, e.g. on Windows if the ANSI code page cannot
            represent it
    @throws ValueError if a filepath is longer than `MAX_FILEPATH_BYTES` bytes once encoded
            (if `cwd` is provided, relative filepaths are checked once made
            absolute)
    @throws FileNotFoundError if `error_check == True` and the output (3o)
            file does not exist once the command completes
    @throws OSError if the executable cannot be executed
    """
    stdout, stderr = await _run(
        get_execpath("eq3nr"),
        standardize_path(data1, cwd),
        standardize_path(threei, cwd),
        timeout=timeout,
        fname=threei,
        error_type=Eq3Error,
        error_check=error_check,
        cwd=cwd,
    )

    pickup_path = _output_path("eq3nr", threei, ".3p", cwd=cwd, required=False, error_check=error_check)
    pickup_exists = await asyncio.to_thread(os.path.exists, pickup_path)

    return Eq3Result(
        stdout=stdout,
        stderr=stderr,
        output_path=_output_path("eq3nr", threei, ".3o", cwd=cwd, error_check=error_check),
        pickup_path=pickup_path if pickup_exists else None,
    )


async def eq6(
    data1: str | Path,
    sixi: str | Path,
    *,
    timeout: float | None = None,
    error_check: bool = True,
    cwd: str | Path | None = None,
) -> Eq6Result:
    """
    Run `eq6` on a data1 and a 6i file asynchronously.

    This matches `eq36.commands.eq6`, but awaits the binary rather than
    blocking. All generated files are left in `cwd`, or the current working
    directory if `cwd` is `None`, even if an error occurs. Relative filepaths
    are interpreted relative to the current working directory, not `cwd`. If
    `cancel` is called on the task awaiting the binary, the binary is killed.

    @param data1       The filepath of an EQ3/6 data1 file
    @param sixi        The filepath of an EQ6 input (6i) file
    @param timeout     An optional (keyword-only) timeout for the command (in
                       seconds)
    @param error_check Whether or not to check the output of the command for
                       errors (keyword-only)
    @param cwd         An optional (keyword-only) working directory in which to
                       run the command

    @return An `Eq6Result` with the `stdout` and `stderr` output of the command,
            the path of the output file and the path of the pickup file, if
            it exists

    @throws Eq6Error if `stdout` includes an error message and `error_check == True`
    @throws Eq6Error with the process' exit code if the command exits with a non-zero exit code (e.g. segfaults)
    @throws Eq36TimeoutError if the command times out
    @throws FileNotFoundError if the `bin` directory does not exist
    @throws NotADirectoryError if the `bin` path is not a directory
    @throws FileNotFoundError if the `eq6` executable is not found
    @throws FileNotFoundError if `cwd` does not exist
    @throws NotADirectoryError if `cwd` is not a directory
    @throws UnicodeEncodeError if a filepath cannot be encoded, e.g. on Windows if the ANSI code page cannot
            represent it
    @throws ValueError if a filepath is longer than `MAX_FILEPATH_BYTES` bytes once encoded
            (if `cwd` is provided, relative filepaths are checked once made
            absolute)
    @throws FileNotFoundError if `error_check == True` and the output (6o)
            file does not exist once the command completes
    @throws OSError if the executable cannot be executed
    """
    stdout, stderr = await _run(
        get_execpath("eq6"),
        standardize_path(data1, cwd),
        standardize_path(sixi, cwd),
        timeout=timeout,
        fname=sixi,
        error_type=Eq6Error,
        error_check=error_check,
        cwd=cwd,
    )

    pickup_path = _output_path("eq6", sixi, ".6p", cwd=cwd, required=False, error_check=error_check)
    pickup_exists = await asyncio.to_thread(os.path.exists, pickup_path)

    return Eq6Result(
        stdout=stdout,
        stderr=stderr,
        output_path=_output_path("eq6", sixi, ".6o", cwd=cwd, error_check=error_check),
        pickup_path=pickup_path if pickup_exists else None,
    )


__all__ = [
    "eq3nr",
    "eq6",
    "eqpt",
]
