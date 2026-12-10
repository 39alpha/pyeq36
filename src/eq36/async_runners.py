"""
Provide asynchronous versions of the functions in `eq36.runners`, which run the EQ3/6 binaries and parse their files.

The functions take the same arguments and return the same results as their
synchronous counterparts. They run the binaries with `eq36.async_commands`,
so several can run at once, for example with `asyncio.gather`, and write the
input files and parse the output and pickup files with `asyncio.to_thread`,
so that the event loop is not blocked while they do. Only `eqpt` reads its
data1 file in the event loop. These functions are not exported from `eq36`;
import them from this module.
"""

from __future__ import annotations

import asyncio
import os
from pathlib import Path

import msgspec

from eq36 import async_commands
from eq36.inputs import dump_eq3, dump_eq6
from eq36.inputs.enums import PickupFile
from eq36.inputs.eq3 import Eq3Input, Eq3Problem
from eq36.inputs.eq6 import Eq6Input, Eq6Problem
from eq36.outputs.data1 import read_data1
from eq36.outputs.eq3 import parse_eq3
from eq36.outputs.eq6 import parse_eq6
from eq36.outputs.pickup import RawBottomHalf
from eq36.runners import Eq3Output, Eq6Output, EqptOutput


async def eqpt(
    data0: str | Path,
    *,
    timeout: float | None = None,
    error_check: bool = True,
    cwd: str | Path | None = None,
) -> EqptOutput:
    """
    Run `eqpt` on a data0 file asynchronously and read the data1 file it writes.

    This matches `eq36.runners.eqpt`, but awaits the binary rather than
    blocking. The binary is run with `eq36.async_commands.eqpt`, and the data1
    file is read with `eq36.outputs.data1.read_data1`. All generated files are
    left in `cwd`, or the current working directory if `cwd` is `None`. A
    relative `data0` is interpreted relative to the current working
    directory, not `cwd`.

    @param data0       The filepath of an EQ3/6 data0 file
    @param timeout     An optional (keyword-only) timeout for the command (in
                       seconds)
    @param error_check Whether or not to check the output of the command for
                       errors (keyword-only); the data1 file is read either way
    @param cwd         An optional (keyword-only) working directory in which to
                       run the command

    @return An `EqptOutput` with the `stdout` and `stderr` output of the
            command, and the path to and contents of the data1 file

    @throws Exception any of the exceptions raised by `eq36.async_commands.eqpt`
    @throws OSError if the data1 file cannot be opened, for example if
            `error_check == False` and the command did not write it (see
            `eq36.outputs.data1.read_data1`)
    @throws eq36.lib.Data1Error if the data1 file is invalid (see
            `eq36.outputs.data1.read_data1`)
    @throws RuntimeError if the `libpyeq36` shared library, which reads the
            data1 file, cannot be loaded (see `eq36.outputs.data1.read_data1`)

    @note The data1 file is read in the event loop, not with
          `asyncio.to_thread`, so the loop is blocked while it is read. The
          `libpyeq36` shared library cannot open the same file from two
          threads at once.
    """
    result = await async_commands.eqpt(data0, timeout=timeout, error_check=error_check, cwd=cwd)

    # read_data1 is blocking, but we cannot safely run it with `to_thread` yet.
    return EqptOutput(
        stdout=result.stdout,
        stderr=result.stderr,
        output_path=result.output_path,
        output=read_data1(result.output_path),
    )


async def eq3nr(  # noqa: PLR0913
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
    Write an EQ3NR input file, run `eq3nr` on it asynchronously and parse the files it writes.

    This matches `eq36.runners.eq3nr`, but awaits the binary rather than
    blocking, and writes the input file and parses the output and pickup files
    with `asyncio.to_thread`. The input is written in menu format to
    `{basename}.3i` in `cwd`, or the current working directory if `cwd` is
    `None`, replacing any existing file of that name. A single `Eq3Problem` is
    written as an `Eq3Input` with one problem. The binary is run on it with
    `eq36.async_commands.eq3nr`, also in `cwd`, so the output and pickup files
    are `{basename}.3o` and `{basename}.3p`. The output file is parsed with
    `eq36.outputs.eq3.parse_eq3` and, if `read_pickup` is `True` and it exists,
    the pickup file with `eq36.outputs.pickup.RawBottomHalf.from_pickup`. A
    relative `data1` is interpreted relative to the current working directory,
    not `cwd`.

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

    @throws Exception any of the exceptions raised by
            `eq36.async_commands.eq3nr`
    @throws OSError if the input file cannot be written, for example if `cwd`
            does not exist
    @throws eq36.outputs.ParserError if the output file cannot be opened, for
            example if `error_check == False` and the command did not write
            it, or if the output or pickup file cannot be parsed

    @note The data1 and input files are always passed to the binary as
          absolute paths, even if `cwd` is `None`, so a `ValueError` is raised
          if either is longer than `MAX_FILEPATH_BYTES` bytes once made
          absolute (see `eq36.async_commands.eq3nr`).
    """
    if isinstance(threei, Eq3Problem):
        return await eq3nr(
            data1,
            Eq3Input(problems=(threei,)),
            timeout=timeout,
            error_check=error_check,
            cwd=cwd,
            basename=basename,
            read_pickup=read_pickup,
        )

    cwd = Path(await asyncio.to_thread(os.path.abspath, cwd)) if cwd is not None else Path.cwd()
    input = cwd / (basename + ".3i")
    with input.open("w") as fp:
        await asyncio.to_thread(dump_eq3, threei, fp)

    result = await async_commands.eq3nr(data1, input, timeout=timeout, error_check=error_check, cwd=cwd)
    output = await asyncio.to_thread(parse_eq3, result.output_path)

    pickup: tuple[RawBottomHalf, ...] | None = None
    if read_pickup and result.pickup_path:
        pickup = await asyncio.to_thread(RawBottomHalf.from_pickup, result.pickup_path)

    return Eq3Output(
        stdout=result.stdout,
        stderr=result.stderr,
        output_path=result.output_path,
        pickup_path=result.pickup_path,
        output=output,
        pickup=pickup,
    )


async def eq6(  # noqa: PLR0913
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
    Write an EQ6 input file, run `eq6` on it asynchronously and parse the files it writes.

    This matches `eq36.runners.eq6`, but awaits the binary rather than blocking,
    and writes the input file and parses the output and pickup files with
    `asyncio.to_thread`. The input is written in menu format to `{basename}.6i`
    in `cwd`, or the current working directory if `cwd` is `None`, replacing any
    existing file of that name. A single `Eq6Problem` is written as an
    `Eq6Input` with one problem. The binary is run on it with
    `eq36.async_commands.eq6`, also in `cwd`, so the output and pickup files are
    `{basename}.6o` and `{basename}.6p`. The output file is parsed with
    `eq36.outputs.eq6.parse_eq6` and, if `read_pickup` is `True` and it exists,
    the bottom halves are read from the pickup file with
    `eq36.outputs.pickup.RawBottomHalf.from_pickup`, dropping its top halves. A
    relative `data1` is interpreted relative to the current working directory,
    not `cwd`.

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

    @throws Exception any of the exceptions raised by `eq36.async_commands.eq6`
    @throws OSError if the input file cannot be written, for example if `cwd`
            does not exist
    @throws eq36.outputs.ParserError if the output file cannot be opened, for
            example if `error_check == False` and the command did not write
            it, or if the output or pickup file cannot be parsed

    @note The data1 and input files are always passed to the binary as
          absolute paths, even if `cwd` is `None`, so a `ValueError` is raised
          if either is longer than `MAX_FILEPATH_BYTES` bytes once made
          absolute (see `eq36.async_commands.eq6`).
    """
    if isinstance(sixi, Eq6Problem):
        return await eq6(
            data1,
            Eq6Input(problems=(sixi,)),
            timeout=timeout,
            error_check=error_check,
            cwd=cwd,
            basename=basename,
            read_pickup=read_pickup,
        )

    cwd = Path(await asyncio.to_thread(os.path.abspath, cwd)) if cwd is not None else Path.cwd()
    input = cwd / (basename + ".6i")
    with input.open("w") as fp:
        await asyncio.to_thread(dump_eq6, sixi, fp)

    result = await async_commands.eq6(data1, input, timeout=timeout, error_check=error_check, cwd=cwd)
    output = await asyncio.to_thread(parse_eq6, result.output_path)

    pickup: tuple[RawBottomHalf, ...] | None = None
    if read_pickup and result.pickup_path:
        pickup = await asyncio.to_thread(RawBottomHalf.from_pickup, result.pickup_path)

    return Eq6Output(
        stdout=result.stdout,
        stderr=result.stderr,
        output_path=result.output_path,
        pickup_path=result.pickup_path,
        output=output,
        pickup=pickup,
    )


async def chain(
    data1: str | Path,
    *problems: Eq3Problem | Eq6Problem,
    timeout: float | None = None,
    error_check: bool = True,
    cwd: str | Path | None = None,
    basename: str = "problem",
) -> list[Eq3Output | Eq6Output]:
    """
    Run a sequence of EQ3NR and EQ6 problems asynchronously, starting each EQ6 problem from where the last one left off.

    This matches `eq36.runners.chain`. Each problem needs the pickup file of the
    one before it, so the problems are run one after another, not concurrently.
    The problems are run in order with `eq3nr` and `eq6`, each made to write a
    pickup file whatever its `pickup_file` option; the given problems are not
    changed. An EQ6 problem after the first is run from the first bottom half
    read from the pickup file of the problem before it, whether that is an EQ3NR
    or an EQ6 problem, in place of its own. An EQ6 problem given first keeps its
    own bottom half, and EQ3NR problems are run as given. The files of problem
    `n`, counting from 1, are named after `f"{basename}_{n:02d}"`, such as
    `problem_01.3i` and `problem_02.6o`, and written to `cwd`, or the current
    working directory if `cwd` is `None`.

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
        results.append(await result)

    return results


__all__ = [
    "chain",
    "eq3nr",
    "eq6",
    "eqpt",
]
