"""Provide functions for executing the EQ3/6 binaries from Python, and the errors they raise."""

from __future__ import annotations

import re
import sys
from enum import IntEnum
from functools import partial
from pathlib import Path
from subprocess import PIPE, Popen, TimeoutExpired
from typing import Any

import msgspec
from typing_extensions import assert_never, override

from eq36.inputs import dump_eq3, dump_eq6
from eq36.inputs.enums import PickupFile
from eq36.inputs.eq3 import Eq3Input, Eq3Problem
from eq36.inputs.eq6 import Eq6Input, Eq6Problem
from eq36.outputs.data1 import Data1, read_data1
from eq36.outputs.eq3 import parse_eq3
from eq36.outputs.eq6 import parse_eq6
from eq36.outputs.models import Eq3Step, Eq6Step, Output
from eq36.outputs.pickup import RawBottomHalf
from eq36.paths import get_execpath, standardize_path


class RunCode(IntEnum):
    """A code to represent the execution status (exit code) of an EQ3/6 call."""

    ## The command completed without an apparent error.
    SUCCESS = 0
    ## An error occurred while running EQPT
    EQPT_ERROR = 20
    ## An error occurred while running EQ3
    EQ3_ERROR = 30
    ## An error occurred while running EQ6
    EQ6_ERROR = 60
    ## The command timed out
    TIMEOUT = 90

    def __str__(self) -> str:
        """
        Format a `RunCode` as a string for error messages.

        @return A human-readable description of the code
        """
        match self:
            case RunCode.SUCCESS:
                return "success"
            case RunCode.EQPT_ERROR:
                return "eqpt failed with an error"
            case RunCode.EQ3_ERROR:
                return "eq3 failed with an error"
            case RunCode.EQ6_ERROR:
                return "eq6 failed with an error"
            case RunCode.TIMEOUT:
                return "command timed out"
            case _:
                assert_never(self)


class Eq36Error(Exception):
    """
    An error specific to running EQ3/6 binaries.

    This is the root of the `eq36` exception hierarchy. Errors raised while
    running a particular binary are subclasses, i.e. `EqptError`, `Eq3Error`
    and `Eq6Error`, as are timeouts (`Eq36TimeoutError`).
    """

    ## The code identifying the error, either a `RunCode` or a process exit code
    code: RunCode | int

    def __init__(self, *args: object, code: RunCode | int | None = None) -> None:
        """
        Construct an `Eq36Error` from `args` and a `code`.

        @param args Positional arguments passed on to `Exception`; the first, if
                    provided, is used as the error message
        @param code An optional (keyword-only) code identifying the error;
                    defaults to `1`
        """
        super().__init__(*args)
        self.code = code if code is not None else 1

    @override
    def __str__(self) -> str:
        """
        Render the error as a string.

        If the error is initialized with a message, that is returned. Otherwise
        the code is used to generate an error message: known `RunCode` values
        are rendered via `RunCode.__str__`, and any other code is reported as
        an unknown error.

        @return The error message
        """
        if self.args:
            return str(self.args[0])

        if isinstance(self.code, IntEnum):
            return str(self.code)

        try:
            return str(RunCode(self.code))
        except ValueError:
            return f"failed with an unknown error (code: {self.code})"


class EqptError(Eq36Error):
    """An error specific to running EQPT."""

    def __init__(self, *args: object, code: RunCode | int = RunCode.EQPT_ERROR) -> None:
        """
        Construct an `EqptError` from `args` and a `code`.

        If no `args` are provided, the error message is generated from `code`
        (see `Eq36Error.__str__`).

        @param args Positional arguments passed on to `Eq36Error`; the first, if
                    provided, is used as the error message
        @param code An optional (keyword-only) code identifying the error;
                    defaults to `RunCode.EQPT_ERROR`
        """
        super().__init__(*args, code=code)


class Eq3Error(Eq36Error):
    """An error specific to running EQ3."""

    def __init__(self, *args: object, code: RunCode | int = RunCode.EQ3_ERROR) -> None:
        """
        Construct an `Eq3Error` from `args` and a `code`.

        If no `args` are provided, the error message is generated from `code`
        (see `Eq36Error.__str__`).

        @param args Positional arguments passed on to `Eq36Error`; the first, if
                    provided, is used as the error message
        @param code An optional (keyword-only) code identifying the error;
                    defaults to `RunCode.EQ3_ERROR`
        """
        super().__init__(*args, code=code)


class Eq6Error(Eq36Error):
    """An error specific to running EQ6."""

    def __init__(self, *args: object, code: RunCode | int = RunCode.EQ6_ERROR) -> None:
        """
        Construct an `Eq6Error` from `args` and a `code`.

        If no `args` are provided, the error message is generated from `code`
        (see `Eq36Error.__str__`).

        @param args Positional arguments passed on to `Eq36Error`; the first, if
                    provided, is used as the error message
        @param code An optional (keyword-only) code identifying the error;
                    defaults to `RunCode.EQ6_ERROR`
        """
        super().__init__(*args, code=code)


class Eq36TimeoutError(Eq36Error):
    """An error signifying that an EQ3/6 command timed out."""

    ## The command that timed out
    cmd: str
    ## The timeout that expired (in seconds)
    timeout: float

    def __init__(self, *args: object, cmd: str | Path, timeout: float, code: RunCode | int = RunCode.TIMEOUT) -> None:
        """
        Construct an `Eq36TimeoutError` from `args`, the command, its timeout and a `code`.

        If no `args` are provided, the error message is generated from `code`
        (see `Eq36Error.__str__`).

        @param args    Positional arguments passed on to `Eq36Error`; the first, if
                       provided, is used as the error message
        @param cmd     The (keyword-only) command that timed out; stored as a `str`
        @param timeout The (keyword-only) timeout that expired (in seconds)
        @param code    An optional (keyword-only) code identifying the error;
                       defaults to `RunCode.TIMEOUT`
        """
        super().__init__(*args, code=code)
        self.cmd = str(cmd)
        self.timeout = timeout

    @override
    # pyrefly: ignore[explicit-any]
    def __reduce__(self) -> tuple[Any, ...]:
        """
        Reduce the error for pickling and copying.

        The error is reconstructed by calling its type with `args` and the
        keyword-only `cmd` and `timeout`, after which the rest of its state,
        e.g. `code`, is restored.

        @return A constructor with `cmd` and `timeout` bound, the arguments with
                which to call it, and the error's state
        """
        return (partial(type(self), cmd=self.cmd, timeout=self.timeout), self.args, self.__dict__)


def _error_guard(output: bytes | str, cmd: str, error_type: type[Eq36Error], fname: str | Path | None = None) -> None:
    """
    Raise an informative error if one is found in the output of a command.

    The output is searched for EQ3/6 error messages, i.e. those beginning with
    `"Error - "`. An error of type `error_type` is raised for the first
    non-empty message, with the `"Error"` prefix replaced by `cmd`.

    @private

    @param output     The output (`stdout`) of the command
    @param cmd        The command that was run
    @param error_type The type of error to raise if an error is encountered
    @param fname      An optional filename to include in any error message

    @throws Eq36Error of type `error_type`, with its default code, if an error
            message is found in the command output
    """
    if isinstance(output, bytes):
        encoding = "mbcs" if sys.platform.startswith("win") else sys.getfilesystemencoding()
        output = output.decode(encoding, errors="replace")

    matches = re.finditer(r"Error - (.*?)(?:\n\s*\n|\Z)", output, flags=re.DOTALL)
    for match in matches:
        error_msg = " ".join(match.group(1).split())
        if error_msg:
            msg = f"{cmd} - {error_msg}"
            if fname is not None:
                msg += f" in file {str(fname)!r}"
            raise error_type(msg)


def _run(  # noqa: PLR0913
    cmd: str | Path,
    *args: str,
    timeout: float | None = None,
    error_type: type[Eq36Error],
    fname: str | Path | None = None,
    error_check: bool = True,
    cwd: str | Path | None = None,
) -> tuple[bytes, bytes]:
    """
    Run an EQ3/6 command and return the `stdout` and `stderr` output.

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
    @throws Eq36TimeoutError if the command times out
    @throws FileNotFoundError if `cwd` does not exist
    @throws NotADirectoryError if `cwd` is not a directory
    @throws OSError if the command cannot be executed
    """
    with Popen([cmd, *args], stdout=PIPE, stderr=PIPE, cwd=cwd) as process:
        try:
            stdout, stderr = process.communicate(timeout=timeout)
            if error_check:
                _error_guard(stdout, str(cmd), error_type, fname=fname)
        except TimeoutExpired as terr:
            # The only way to land here is for timeout to not be None and for the
            # process to actually time out.
            assert timeout is not None

            process.kill()
            stdout, stderr = process.communicate()
            if error_check:
                try:
                    _error_guard(stdout, str(cmd), error_type, fname=fname)
                    msg = f"{cmd} timed out without errors"
                    if fname is not None:
                        msg += f" in file {fname!r}"
                except Eq36Error as e:
                    msg = f"{cmd} timed out with errors"
                    if fname is not None:
                        msg += f" in file {fname!r}"
                    raise Eq36TimeoutError(msg, cmd=cmd, timeout=timeout) from e

                raise Eq36TimeoutError(msg, cmd=cmd, timeout=timeout) from terr

            msg = f"{cmd} timed out"
            if fname is not None:
                msg += f" on file {fname!r}"
            raise Eq36TimeoutError(msg, cmd=cmd, timeout=timeout) from terr
        except BaseException:
            process.kill()
            raise

        if process.returncode != 0:
            msg = f"{cmd} failed with an unknown error (code: {process.returncode})"
            raise error_type(msg, code=process.returncode)

        return stdout, stderr


def _output_path(  # noqa: PLR0913
    cmd: str,
    input: str | Path,
    ext: str,
    *,
    cwd: str | Path | None = None,
    required: bool = True,
    error_check: bool = True,
) -> str:
    """
    Construct the absolute path of a file that an EQ3/6 binary writes.

    The binaries name the files they write after their input file, replacing
    its last extension, if any, with `ext` and dropping its directory, and
    write them to their working directory. If the file is required and
    `error_check` is `True`, it must exist, but it is not checked that the run
    wrote it, so a file left by an earlier run is accepted.

    @private

    @param cmd         The name of the binary, used in the error message
    @param input       The input file passed to the binary
    @param ext         The extension of the written file, including the
                       leading `"."`
    @param cwd         The working directory in which the binary was run, or
                       `None` if it was run in the current working directory; a
                       relative `cwd` is resolved against the current working
                       directory
    @param required    Whether the binary always writes the file
    @param error_check Whether to check that a required file exists

    @return The absolute path of the written file, as a string

    @throws FileNotFoundError if the file is required, `error_check` is `True`
            and the file does not exist
    """
    cwd = Path(cwd) if cwd is not None else Path.cwd()
    outpath = cwd.absolute() / Path(input).with_suffix(ext).name
    if error_check and required and not outpath.exists():
        msg = f"{cmd} output file {str(outpath)!r} not found"
        raise FileNotFoundError(msg)
    return str(outpath)


class EqptResult(msgspec.Struct, frozen=True, kw_only=True, omit_defaults=True):
    """
    The result of running `eqpt`: its output and the path of the data1 file it writes.

    The path is absolute, so it remains valid if the working directory
    changes. It is constructed from the name of the data0 file. Unless
    `run_eqpt` was called with `error_check=False`, the file existed when it
    returned.
    """

    ## The `stdout` output of `eqpt`
    stdout: bytes
    ## The `stderr` output of `eqpt`
    stderr: bytes
    ## The absolute path of the data1 (`.d1`) file
    output_path: str


def run_eqpt(
    data0: str | Path,
    *,
    timeout: float | None = None,
    error_check: bool = True,
    cwd: str | Path | None = None,
) -> EqptResult:
    """
    Run `eqpt` on a data0 file.

    All generated files are left in `cwd`, or the current working directory if
    `cwd` is `None`, even if an error occurs. Relative filepaths are
    interpreted relative to the current working directory, not `cwd`.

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
    stdout, stderr = _run(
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


class EqptOutput(msgspec.Struct, frozen=True, kw_only=True, omit_defaults=True):
    """
    The result of `eqpt`: the output of the binary, and the data1 file it writes, both as a path and parsed.

    The path is absolute, so it remains valid if the working directory
    changes.
    """

    ## The `stdout` output of `eqpt`
    stdout: bytes
    ## The `stderr` output of `eqpt`
    stderr: bytes
    ## The absolute path of the data1 (`.d1`) file
    output_path: str
    ## The parsed data1 file
    output: Data1


def eqpt(
    data0: str | Path,
    *,
    timeout: float | None = None,
    error_check: bool = True,
    cwd: str | Path | None = None,
) -> EqptOutput:
    """
    Run `eqpt` on a data0 file and read the data1 file it writes.

    The binary is run with `run_eqpt`, and the data1 file is read with
    `eq36.outputs.data1.read_data1`. All generated files are left in `cwd`, or
    the current working directory if `cwd` is `None`. A relative `data0` is
    interpreted relative to the current working directory, not `cwd`.

    @param data0       The filepath of an EQ3/6 data0 file
    @param timeout     An optional (keyword-only) timeout for the command (in
                       seconds)
    @param error_check Whether or not to check the output of the command for
                       errors (keyword-only); the data1 file is read either way
    @param cwd         An optional (keyword-only) working directory in which to
                       run the command

    @return An `EqptOutput` with the `stdout` and `stderr` output of the
            command, and the path to and contents of the data1 file

    @throws Exception any of the exceptions raised by `run_eqpt`
    @throws OSError if the data1 file cannot be opened, for example if
            `error_check == False` and the command did not write it (see
            `eq36.outputs.data1.read_data1`)
    @throws eq36.lib.Data1Error if the data1 file is invalid (see
            `eq36.outputs.data1.read_data1`)
    """
    result = run_eqpt(data0, timeout=timeout, error_check=error_check, cwd=cwd)
    return EqptOutput(
        stdout=result.stdout,
        stderr=result.stderr,
        output_path=result.output_path,
        output=read_data1(result.output_path),
    )


class Eq3Result(msgspec.Struct, frozen=True, kw_only=True, omit_defaults=True):
    """
    The result of running `eq3nr`: its output and the paths of the output and pickup files it writes.

    The paths are absolute, so they remain valid if the working directory
    changes. They are constructed from the name of the 3i file. Unless
    `run_eq3nr` was called with `error_check=False`, the output file existed
    when it returned. The input file can turn off the pickup file, so
    `pickup_path` is `None` if no pickup file exists once `eq3nr` completes; a
    file left by an earlier run counts as existing.
    """

    ## The `stdout` output of `eq3nr`
    stdout: bytes
    ## The `stderr` output of `eq3nr`
    stderr: bytes
    ## The absolute path of the output (`.3o`) file
    output_path: str
    ## The absolute path of the pickup (`.3p`) file, or `None` if it does not exist
    pickup_path: str | None = None


def run_eq3nr(
    data1: str | Path,
    threei: str | Path,
    *,
    timeout: float | None = None,
    error_check: bool = True,
    cwd: str | Path | None = None,
) -> Eq3Result:
    """
    Run `eq3nr` on a data1 and a 3i file.

    All generated files are left in `cwd`, or the current working directory if
    `cwd` is `None`, even if an error occurs. Relative filepaths are
    interpreted relative to the current working directory, not `cwd`.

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
    stdout, stderr = _run(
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

    return Eq3Result(
        stdout=stdout,
        stderr=stderr,
        output_path=_output_path("eq3nr", threei, ".3o", cwd=cwd, error_check=error_check),
        pickup_path=pickup_path if Path(pickup_path).exists() else None,
    )


class Eq3Output(msgspec.Struct, frozen=True, kw_only=True, omit_defaults=True):
    """
    The result of `eq3nr`: the output of the binary, and the output and pickup files it writes, as paths and parsed.

    The paths are absolute, so they remain valid if the working directory
    changes. The pickup fields are `None` if no pickup file exists once
    `eq3nr` completes, and `pickup` is also `None` if it was not read.
    """

    ## The `stdout` output of `eq3nr`
    stdout: bytes
    ## The `stderr` output of `eq3nr`
    stderr: bytes
    ## The absolute path of the output (`.3o`) file
    output_path: str
    ## The parsed output file
    output: Output[Eq3Step]
    ## The absolute path of the pickup (`.3p`) file, or `None` if it does not exist
    pickup_path: str | None = None
    ## The EQ6 bottom halves read from the pickup file, one per problem, or `None`
    pickup: tuple[RawBottomHalf, ...] | None = None


def eq3nr(  # noqa: PLR0913
    data1: str | Path,
    threei: Eq3Input | Eq3Problem,
    *,
    timeout: float | None = None,
    error_check: bool = True,
    cwd: str | Path | None = None,
    basename: str = "problem",
    read_pickup: bool = True,
) -> Eq3Output:
    """
    Write an EQ3NR input file, run `eq3nr` on it and parse the files it writes.

    The input is written in menu format to `{basename}.3i` in `cwd`, or the
    current working directory if `cwd` is `None`, replacing any existing file
    of that name. A single `Eq3Problem` is written as an `Eq3Input` with one
    problem. The binary is run on it with `run_eq3nr`, also in `cwd`, so the
    output and pickup files are `{basename}.3o` and `{basename}.3p`. The output
    file is parsed with `eq36.outputs.eq3.parse_eq3` and, if `read_pickup` is
    `True` and it exists, the pickup file with
    `eq36.outputs.pickup.RawBottomHalf.from_pickup`. A relative `data1` is
    interpreted relative to the current working directory, not `cwd`.

    @param data1       The filepath of an EQ3/6 data1 file
    @param threei      The EQ3NR input, or a single problem
    @param timeout     An optional (keyword-only) timeout for the command (in
                       seconds)
    @param error_check Whether or not to check the output of the command for
                       errors (keyword-only); the output file is parsed either
                       way
    @param cwd         An optional (keyword-only) working directory in which to
                       write the input file and run the command
    @param basename    The (keyword-only) stem of the input file, which also
                       names the files that `eq3nr` writes
    @param read_pickup Whether or not to read the pickup file (keyword-only)

    @return An `Eq3Output` with the `stdout` and `stderr` output of the
            command, and the paths to and contents of the output and pickup
            files

    @throws Exception any of the exceptions raised by `run_eq3nr`
    @throws OSError if the input file cannot be written, for example if `cwd`
            does not exist
    @throws eq36.outputs.ParserError if the output file cannot be opened, for
            example if `error_check == False` and the command did not write
            it, or if the output or pickup file cannot be parsed

    @note The data1 and input files are always passed to the binary as
          absolute paths, even if `cwd` is `None`, so a `ValueError` is raised
          if either is longer than `MAX_FILEPATH_BYTES` bytes once made
          absolute (see `run_eq3nr`).
    """
    if isinstance(threei, Eq3Problem):
        return eq3nr(
            data1,
            Eq3Input(problems=(threei,)),
            timeout=timeout,
            error_check=error_check,
            cwd=cwd,
            basename=basename,
            read_pickup=read_pickup,
        )

    cwd = Path(cwd).absolute() if cwd is not None else Path.cwd()
    input = cwd / (basename + ".3i")
    with input.open("w") as fp:
        dump_eq3(threei, fp)

    result = run_eq3nr(data1, input, timeout=timeout, error_check=error_check, cwd=cwd)
    output = parse_eq3(result.output_path)
    pickup = RawBottomHalf.from_pickup(result.pickup_path) if read_pickup and result.pickup_path is not None else None

    return Eq3Output(
        stdout=result.stdout,
        stderr=result.stderr,
        output_path=result.output_path,
        pickup_path=result.pickup_path,
        output=output,
        pickup=pickup,
    )


class Eq6Result(msgspec.Struct, frozen=True, kw_only=True, omit_defaults=True):
    """
    The result of running `eq6`: its output and the paths of the output and pickup files it writes.

    The paths are absolute, so they remain valid if the working directory
    changes. They are constructed from the name of the 6i file. Unless
    `run_eq6` was called with `error_check=False`, the output file existed
    when it returned. The input file can turn off the pickup file, so
    `pickup_path` is `None` if no pickup file exists once `eq6` completes; a
    file left by an earlier run counts as existing. Other files that `eq6`
    writes, such as the `.6tx` file, are not included.
    """

    ## The `stdout` output of `eq6`
    stdout: bytes
    ## The `stderr` output of `eq6`
    stderr: bytes
    ## The absolute path of the output (`.6o`) file
    output_path: str
    ## The absolute path of the pickup (`.6p`) file, or `None` if it does not exist
    pickup_path: str | None


def run_eq6(
    data1: str | Path,
    sixi: str | Path,
    *,
    timeout: float | None = None,
    error_check: bool = True,
    cwd: str | Path | None = None,
) -> Eq6Result:
    """
    Run `eq6` on a data1 and a 6i file.

    All generated files are left in `cwd`, or the current working directory if
    `cwd` is `None`, even if an error occurs. Relative filepaths are
    interpreted relative to the current working directory, not `cwd`.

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
    stdout, stderr = _run(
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

    return Eq6Result(
        stdout=stdout,
        stderr=stderr,
        output_path=_output_path("eq6", sixi, ".6o", cwd=cwd, error_check=error_check),
        pickup_path=pickup_path if Path(pickup_path).exists() else None,
    )


class Eq6Output(msgspec.Struct, frozen=True, kw_only=True, omit_defaults=True):
    """
    The result of `eq6`: the output of the binary, and the output and pickup files it writes, as paths and parsed.

    The paths are absolute, so they remain valid if the working directory
    changes. The pickup fields are `None` if no pickup file exists once `eq6`
    completes, and `pickup` is also `None` if it was not read.
    """

    ## The `stdout` output of `eq6`
    stdout: bytes
    ## The `stderr` output of `eq6`
    stderr: bytes
    ## The absolute path of the output (`.6o`) file
    output_path: str
    ## The parsed output file
    output: Output[Eq6Step]
    ## The absolute path of the pickup (`.6p`) file, or `None` if it does not exist
    pickup_path: str | None = None
    ## The EQ6 bottom halves read from the pickup file, one per problem, or `None`
    pickup: tuple[RawBottomHalf, ...] | None = None


def eq6(  # noqa: PLR0913
    data1: str | Path,
    sixi: Eq6Input | Eq6Problem,
    *,
    timeout: float | None = None,
    error_check: bool = True,
    cwd: str | Path | None = None,
    basename: str = "problem",
    read_pickup: bool = True,
) -> Eq6Output:
    """
    Write an EQ6 input file, run `eq6` on it and parse the files it writes.

    The input is written in menu format to `{basename}.6i` in `cwd`, or the
    current working directory if `cwd` is `None`, replacing any existing file
    of that name. A single `Eq6Problem` is written as an `Eq6Input` with one
    problem. The binary is run on it with `run_eq6`, also in `cwd`, so the
    output and pickup files are `{basename}.6o` and `{basename}.6p`. The output
    file is parsed with `eq36.outputs.eq6.parse_eq6` and, if `read_pickup` is
    `True` and it exists, the bottom halves are read from the pickup file with
    `eq36.outputs.pickup.RawBottomHalf.from_pickup`, dropping its top halves.
    A relative `data1` is interpreted relative to the current working
    directory, not `cwd`.

    @param data1       The filepath of an EQ3/6 data1 file
    @param sixi        The EQ6 input, or a single problem
    @param timeout     An optional (keyword-only) timeout for the command (in
                       seconds)
    @param error_check Whether or not to check the output of the command for
                       errors (keyword-only); the output file is parsed either
                       way
    @param cwd         An optional (keyword-only) working directory in which to
                       write the input file and run the command
    @param basename    The (keyword-only) stem of the input file, which also
                       names the files that `eq6` writes
    @param read_pickup Whether or not to read the pickup file (keyword-only)

    @return An `Eq6Output` with the `stdout` and `stderr` output of the
            command, and the paths to and contents of the output and pickup
            files

    @throws Exception any of the exceptions raised by `run_eq6`
    @throws OSError if the input file cannot be written, for example if `cwd`
            does not exist
    @throws eq36.outputs.ParserError if the output file cannot be opened, for
            example if `error_check == False` and the command did not write
            it, or if the output or pickup file cannot be parsed

    @note The data1 and input files are always passed to the binary as
          absolute paths, even if `cwd` is `None`, so a `ValueError` is raised
          if either is longer than `MAX_FILEPATH_BYTES` bytes once made
          absolute (see `run_eq6`).
    """
    if isinstance(sixi, Eq6Problem):
        return eq6(
            data1,
            Eq6Input(problems=(sixi,)),
            timeout=timeout,
            error_check=error_check,
            cwd=cwd,
            basename=basename,
            read_pickup=read_pickup,
        )

    cwd = Path(cwd).absolute() if cwd is not None else Path.cwd()
    input = cwd / (basename + ".6i")
    with input.open("w") as fp:
        dump_eq6(sixi, fp)

    result = run_eq6(data1, input, timeout=timeout, error_check=error_check, cwd=cwd)
    output = parse_eq6(result.output_path)
    pickup = RawBottomHalf.from_pickup(result.pickup_path) if read_pickup and result.pickup_path is not None else None

    return Eq6Output(
        stdout=result.stdout,
        stderr=result.stderr,
        output_path=result.output_path,
        pickup_path=result.pickup_path,
        output=output,
        pickup=pickup,
    )


def chain(
    data1: str | Path,
    *problems: Eq3Problem | Eq6Problem,
    timeout: float | None = None,
    error_check: bool = True,
    cwd: str | Path | None = None,
    basename: str = "problem",
) -> list[Eq3Output | Eq6Output]:
    """
    Run a sequence of EQ3NR and EQ6 problems, starting each EQ6 problem from the system the problem before it left.

    The problems are run in order with `eq3nr` and `eq6`, each made to write a
    pickup file whatever its `pickup_file` option; the given problems are not
    changed. An EQ6 problem after the first is run from the first bottom half
    read from the pickup file of the problem before it, whether that is an
    EQ3NR or an EQ6 problem, in place of its own. An EQ6 problem given first
    keeps its own bottom half, and EQ3NR problems are run as given. The files
    of problem `n`, counting from 1, are named after `f"{basename}_{n:02d}"`,
    such as `problem_01.3i` and `problem_02.6o`, and written to `cwd`, or the
    current working directory if `cwd` is `None`.

    @param data1       The filepath of an EQ3/6 data1 file
    @param problems    The problems to run, in order
    @param timeout     An optional (keyword-only) timeout for each command (in
                       seconds)
    @param error_check Whether or not to check the output of each command for
                       errors (keyword-only)
    @param cwd         An optional (keyword-only) working directory in which to
                       write the input files and run the commands
    @param basename    The (keyword-only) stem from which the files of each
                       problem are named

    @return The result of each problem, in order; empty if no problems are
            given

    @throws Exception any of the exceptions raised by `eq3nr` or `eq6`, which
            stop the sequence, leaving the files of the problems already run

    @note Each problem replaces any existing files of the same names (see
          `eq3nr` and `eq6`).
    """
    kwargs = {"timeout": timeout, "error_check": error_check, "cwd": cwd}
    results: list[Eq3Output | Eq6Output] = []
    for n, problem in enumerate(problems, 1):
        kwargs["basename"] = f"{basename}_{n:02d}"

        prob = msgspec.structs.replace(
            problem,
            model_options=msgspec.structs.replace(
                problem.model_options,
                pickup_file=PickupFile.WRITE,
            ),
        )

        if results and isinstance(problem, Eq6Problem):
            assert results[-1].pickup is not None
            prob = msgspec.structs.replace(prob, bottom_half=results[-1].pickup[0])

        result = eq3nr(data1, prob, **kwargs) if isinstance(prob, Eq3Problem) else eq6(data1, prob, **kwargs)
        results.append(result)

    return results


__all__ = [
    "Eq3Error",
    "Eq3Result",
    "Eq6Error",
    "Eq6Result",
    "Eq36Error",
    "Eq36TimeoutError",
    "EqptError",
    "EqptResult",
    "RunCode",
    "run_eq3nr",
    "run_eq6",
    "run_eqpt",
]
