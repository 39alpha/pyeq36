"""
Test the functions in `eq36.async_runners`, the asynchronous versions of those in `eq36.runners`.

These mirror the tests of `eq36.runners` in `tests/test_command_outputs.py`, awaiting each runner, and add tests of
what is particular to the asynchronous versions: that they return what the synchronous versions do, that they can run
concurrently, and which work they do with `asyncio.to_thread`. The binaries are run on the EQ3/6 test data, in a
temporary working directory.
"""

from __future__ import annotations

import asyncio
from pathlib import Path
from types import SimpleNamespace
from typing import TYPE_CHECKING

import msgspec
import pytest

from eq36 import async_runners, runners
from eq36.async_runners import chain, eq3nr, eq6, eqpt
from eq36.inputs.enums import Eq3ModelOptions, PickupFile, ValueConstraint
from eq36.inputs.eq3 import BalanceOn, BasisConstraint, Eq3Input, Eq3Problem, LogFO2, Valued
from eq36.inputs.eq6 import Eq6Input, Eq6Problem
from eq36.outputs import ParserError, ReportedError, parse_eq3, parse_eq6, read_data1
from eq36.outputs.pickup import RawBottomHalf
from eq36.runners import Eq3Output, Eq6Output, EqptOutput
from tests.inputs.problems import CRISQTZ, J13WSF, J13WSF_6I
from tests.runs import copy_inputs

if TYPE_CHECKING:
    from collections.abc import Callable

## A 0.1 molal sodium chloride solution, which EQ3NR solves with the `cmp` database
NACL = Eq3Problem(
    title="A 0.1 molal sodium chloride solution",
    temperature=25.0,
    electrical_balance=BalanceOn(species="Cl-"),
    redox=LogFO2(log_bars=-0.7),
    basis_species=(
        BasisConstraint(species="Na+", constraint=Valued(kind=ValueConstraint.MOLALITY, value=0.1)),
        BasisConstraint(species="Cl-", constraint=Valued(kind=ValueConstraint.MOLALITY, value=0.1)),
        BasisConstraint(species="H+", constraint=Valued(kind=ValueConstraint.PH, value=7.0)),
    ),
)


@pytest.fixture
def workdir(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Path:
    """
    Make a temporary directory, containing the `cmp` data1 file as `cmp.d1`, the working directory.

    @param monkeypatch The pytest monkeypatch fixture
    @param tmp_path    The temporary directory

    @return The working directory
    """
    monkeypatch.chdir(tmp_path)
    _ = copy_inputs(["eqpt/cmp.d1"], "cmp", tmp_path)
    return Path.cwd()


@pytest.mark.asyncio
@pytest.mark.parametrize("cwd", [None, "out"], ids=["no-cwd", "cwd"])
async def test_eqpt_reads_data1_file(workdir: Path, cwd: str | None) -> None:
    """
    Ensure that `eqpt` runs `eqpt` and returns the data1 file it writes, both as a path and parsed.

    The data0 file is read relative to the caller's working directory, and the data1 file is written to `cwd`.

    @param workdir The working directory
    @param cwd     The working directory in which to run `eqpt`, relative to `workdir`, or `None`
    """
    (data0,) = copy_inputs(["eqpt/1kb.d0"], "test", workdir)
    outdir = workdir / cwd if cwd is not None else workdir
    outdir.mkdir(exist_ok=True)

    result = await eqpt(data0, timeout=60, cwd=cwd)

    assert isinstance(result, EqptOutput)
    assert b"Normal exit" in result.stdout
    assert result.output_path == str(outdir / "test.d1")
    assert result.output == read_data1(result.output_path)


@pytest.mark.asyncio
@pytest.mark.parametrize("threei", [NACL, Eq3Input(problems=(NACL,))], ids=["problem", "input"])
@pytest.mark.parametrize("cwd", [None, "out"], ids=["no-cwd", "cwd"])
async def test_eq3nr_writes_input_and_parses_output_and_pickup(
    workdir: Path, threei: Eq3Problem | Eq3Input, cwd: str | None
) -> None:
    """
    Ensure that `eq3nr` writes `problem.3i` to `cwd`, runs `eq3nr` on it, and parses the output and pickup files.

    A single problem is run as an input file with that one problem. The data1 file is read relative to the caller's
    working directory.

    @param workdir The working directory
    @param threei  The EQ3NR input, or a single problem
    @param cwd     The working directory in which to run `eq3nr`, relative to `workdir`, or `None`
    """
    outdir = workdir / cwd if cwd is not None else workdir
    outdir.mkdir(exist_ok=True)

    result = await eq3nr("cmp.d1", threei, timeout=30, cwd=cwd)

    assert isinstance(result, Eq3Output)
    assert (outdir / "problem.3i").is_file()
    assert result.output_path == str(outdir / "problem.3o")
    assert result.output == parse_eq3(result.output_path)
    assert len(result.output.problems) == 1
    assert result.pickup_path == str(outdir / "problem.3p")
    assert result.pickup == RawBottomHalf.from_pickup(outdir / "problem.3p")
    assert result.pickup is not None
    assert len(result.pickup) == 1


@pytest.mark.asyncio
@pytest.mark.parametrize("threei", [NACL, Eq3Input(problems=(NACL,))], ids=["problem", "input"])
async def test_eq3nr_uses_basename_and_skips_pickup(workdir: Path, threei: Eq3Problem | Eq3Input) -> None:
    """
    Ensure that `eq3nr` names its files after `basename`, and does not read the pickup file if `read_pickup` is `False`.

    Both options are passed through when a single problem is given.

    @param workdir The working directory
    @param threei  The EQ3NR input, or a single problem
    """
    result = await eq3nr("cmp.d1", threei, timeout=30, basename="nacl", read_pickup=False)

    assert (workdir / "nacl.3i").is_file()
    assert not (workdir / "problem.3i").exists()
    assert result.output_path == str(workdir / "nacl.3o")
    assert result.pickup_path == str(workdir / "nacl.3p")
    assert result.pickup is None


@pytest.mark.asyncio
async def test_eq3nr_without_pickup_file(workdir: Path) -> None:
    """
    Ensure that `eq3nr` succeeds on a problem that turns off the pickup file, with no pickup path or contents.

    @param workdir The working directory
    """
    problem = Eq3Problem(
        title=NACL.title,
        temperature=NACL.temperature,
        electrical_balance=NACL.electrical_balance,
        redox=NACL.redox,
        basis_species=NACL.basis_species,
        model_options=Eq3ModelOptions(pickup_file=PickupFile.NONE),
    )

    result = await eq3nr("cmp.d1", problem, timeout=30)

    assert result.output_path == str(workdir / "problem.3o")
    assert result.pickup_path is None
    assert result.pickup is None


@pytest.mark.asyncio
async def test_eq3nr_replaces_existing_input_file(workdir: Path) -> None:
    """
    Ensure that `eq3nr` replaces an existing input file of the same name.

    @param workdir The working directory
    """
    _ = (workdir / "problem.3i").write_text("not an input file\n")

    result = await eq3nr("cmp.d1", NACL, timeout=30)

    assert (workdir / "problem.3i").read_text() != "not an input file\n"
    assert len(result.output.problems) == 1


@pytest.mark.asyncio
@pytest.mark.parametrize("sixi", [CRISQTZ, CRISQTZ.problems[0]], ids=["input", "problem"])
@pytest.mark.parametrize("cwd", [None, "out"], ids=["no-cwd", "cwd"])
async def test_eq6_writes_input_and_parses_output_and_pickup(
    workdir: Path, sixi: Eq6Input | Eq6Problem, cwd: str | None
) -> None:
    """
    Ensure that `eq6` writes the input file to `cwd`, named after `basename`, runs `eq6` on it, and parses its files.

    A single problem is run as an input file with that one problem, and `basename` is passed through. The pickup file,
    a complete EQ6 input file, is read into one bottom half per problem.

    @param workdir The working directory
    @param sixi    The EQ6 input, or a single problem
    @param cwd     The working directory in which to run `eq6`, relative to `workdir`, or `None`
    """
    outdir = workdir / cwd if cwd is not None else workdir
    outdir.mkdir(exist_ok=True)

    result = await eq6("cmp.d1", sixi, timeout=60, cwd=cwd, basename="crisqtz")

    assert isinstance(result, Eq6Output)
    assert (outdir / "crisqtz.6i").is_file()
    assert result.output_path == str(outdir / "crisqtz.6o")
    assert result.output == parse_eq6(result.output_path)
    expected_problems = len(sixi.problems) if isinstance(sixi, Eq6Input) else 1
    assert len(result.output.problems) == expected_problems
    assert result.pickup_path == str(outdir / "crisqtz.6p")
    assert result.pickup == RawBottomHalf.from_pickup(outdir / "crisqtz.6p")
    assert result.pickup is not None
    assert len(result.pickup) == expected_problems


@pytest.mark.asyncio
@pytest.mark.parametrize("sixi", [CRISQTZ, CRISQTZ.problems[0]], ids=["input", "problem"])
async def test_eq6_skips_pickup(workdir: Path, sixi: Eq6Input | Eq6Problem) -> None:
    """
    Ensure that `eq6` does not read the pickup file if `read_pickup` is `False`, but still gives its path.

    The option is passed through when a single problem is given.

    @param workdir The working directory
    @param sixi    The EQ6 input, or a single problem
    """
    result = await eq6("cmp.d1", sixi, timeout=60, read_pickup=False)

    assert result.pickup_path == str(workdir / "problem.6p")
    assert result.pickup is None


@pytest.mark.asyncio
async def test_eq6_restarts_from_its_pickup(workdir: Path) -> None:
    """
    Ensure that the bottom half `eq6` reads from its pickup file can start another `eq6` run.

    @param workdir The working directory
    """
    first = await eq6("cmp.d1", CRISQTZ.problems[0], timeout=60, basename="first")
    assert first.pickup is not None
    (bottom_half,) = first.pickup

    second = await eq6(
        "cmp.d1",
        msgspec.structs.replace(CRISQTZ.problems[0], bottom_half=bottom_half),
        timeout=60,
        basename="second",
    )

    assert second.output_path == str(workdir / "second.6o")
    assert len(second.output.problems[0].steps) > 1


@pytest.mark.asyncio
@pytest.mark.usefixtures("workdir")
async def test_eqpt_reads_data1_file_even_without_error_check() -> None:
    """
    Ensure that `eqpt` raises an `OSError` if `error_check` is `False` and `eqpt` wrote no data1 file.

    `eqpt` is run on a data0 file that does not exist, so it fails without writing the data1 file, which `eqpt` then
    tries to read.
    """
    with pytest.raises(OSError):  # noqa: PT011
        _ = await eqpt("nope.d0", timeout=30, error_check=False)


@pytest.mark.asyncio
@pytest.mark.parametrize("runner", ["eq3nr", "eq6"])
@pytest.mark.usefixtures("workdir")
async def test_eq3nr_and_eq6_parse_output_even_without_error_check(runner: str) -> None:
    """
    Ensure that `eq3nr` and `eq6` raise a `ParserError` if `error_check` is `False` and the binary wrote no output.

    The binaries are run on a data1 file that does not exist, so they fail without writing their output file, which the
    functions then try to parse. The parser reports the missing file as a `ParserError` caused by a `FileNotFoundError`.

    @param runner The name of the function under test
    """
    run = (
        eq3nr("nope.d1", NACL, timeout=30, error_check=False)
        if runner == "eq3nr"
        else eq6("nope.d1", CRISQTZ, timeout=30, error_check=False)
    )
    with pytest.raises(ParserError, match="failed to open output file") as excinfo:
        _ = await run

    assert isinstance(excinfo.value.__cause__, FileNotFoundError)


def reported_errors(result: Eq3Output | Eq6Output) -> list[ReportedError]:
    """
    Collect the errors reported in the output of a run.

    @param result The result of the run

    @return The reported errors, in the order they appear
    """
    return [step for problem in result.output.problems for step in problem.steps if isinstance(step, ReportedError)]


@pytest.mark.asyncio
async def test_chain_starts_eq6_from_eq3(workdir: Path) -> None:
    """
    Ensure that `chain` runs an EQ6 problem from the bottom half that the EQ3NR problem before it wrote.

    The files of each problem are named after `basename` and the 1-based, two-digit number of the problem.

    @param workdir The working directory
    """
    results = await chain("cmp.d1", J13WSF.problems[0], J13WSF_6I.problems[0], timeout=60)

    assert [type(result) for result in results] == [Eq3Output, Eq6Output]
    assert [result.output_path for result in results] == [
        str(workdir / "problem_01.3o"),
        str(workdir / "problem_02.6o"),
    ]
    assert results[0].pickup is not None
    assert results[0].pickup[0].text in (workdir / "problem_02.6i").read_text()
    assert len(results[1].output.problems[0].steps) > 1
    assert not any(reported_errors(result) for result in results)


@pytest.mark.asyncio
async def test_chain_continues_eq6_from_eq6(workdir: Path) -> None:
    """
    Ensure that `chain` runs an EQ6 problem from the bottom half that the EQ6 problem before it wrote.

    The first problem keeps its own bottom half.

    @param workdir The working directory
    """
    problem = CRISQTZ.problems[0]

    results = await chain("cmp.d1", problem, problem, timeout=60)

    assert [type(result) for result in results] == [Eq6Output, Eq6Output]
    assert problem.bottom_half.text in (workdir / "problem_01.6i").read_text()
    assert results[0].pickup is not None
    assert results[0].pickup[0].text in (workdir / "problem_02.6i").read_text()
    assert not any(reported_errors(result) for result in results)


@pytest.mark.asyncio
async def test_chain_turns_on_pickup_file(workdir: Path) -> None:
    """
    Ensure that `chain` makes each problem write a pickup file, even if the problem turns it off.

    @param workdir The working directory
    """
    eq3_problem = J13WSF.problems[0]
    no_pickup = msgspec.structs.replace(
        eq3_problem, model_options=msgspec.structs.replace(eq3_problem.model_options, pickup_file=PickupFile.NONE)
    )

    results = await chain("cmp.d1", no_pickup, J13WSF_6I.problems[0], timeout=60)

    assert all(result.pickup is not None for result in results)
    assert (workdir / "problem_01.3p").is_file()
    assert no_pickup.model_options.pickup_file == PickupFile.NONE


@pytest.mark.asyncio
async def test_chain_uses_basename_and_cwd(workdir: Path) -> None:
    """
    Ensure that `chain` names the files of each problem after `basename`, and writes them to `cwd`.

    @param workdir The working directory
    """
    (workdir / "out").mkdir()

    results = await chain("cmp.d1", J13WSF.problems[0], J13WSF_6I.problems[0], timeout=60, cwd="out", basename="j13wsf")

    assert [result.output_path for result in results] == [
        str(workdir / "out" / "j13wsf_01.3o"),
        str(workdir / "out" / "j13wsf_02.6o"),
    ]
    assert (workdir / "out" / "j13wsf_01.3i").is_file()
    assert (workdir / "out" / "j13wsf_02.6i").is_file()


@pytest.mark.asyncio
@pytest.mark.usefixtures("workdir")
async def test_chain_of_no_problems() -> None:
    """Ensure that `chain` runs nothing and returns an empty list if no problems are given."""
    assert await chain("cmp.d1") == []


@pytest.mark.asyncio
async def test_runners_match_synchronous_runners(workdir: Path) -> None:
    """
    Ensure that each runner returns what its synchronous counterpart in `eq36.runners` returns for the same run.

    Each pair of runs is made in its own directory, so the paths differ only in their directory, and the parsed files
    must be equal.

    @param workdir The working directory
    """
    (data0,) = copy_inputs(["eqpt/1kb.d0"], "test", workdir)
    for directory in ("sync", "async"):
        (workdir / directory).mkdir()

    pairs = [
        (runners.eqpt(data0, timeout=60, cwd="sync"), await eqpt(data0, timeout=60, cwd="async")),
        (runners.eq3nr("cmp.d1", NACL, timeout=30, cwd="sync"), await eq3nr("cmp.d1", NACL, timeout=30, cwd="async")),
        (runners.eq6("cmp.d1", CRISQTZ, timeout=60, cwd="sync"), await eq6("cmp.d1", CRISQTZ, timeout=60, cwd="async")),
    ]

    for sync_result, async_result in pairs:
        assert type(async_result) is type(sync_result)
        assert async_result.output == sync_result.output
        assert Path(async_result.output_path).name == Path(sync_result.output_path).name
        assert Path(async_result.output_path).parent == workdir / "async"
        if not isinstance(sync_result, EqptOutput):
            assert isinstance(async_result, Eq3Output | Eq6Output)
            assert async_result.pickup == sync_result.pickup


@pytest.mark.asyncio
async def test_runners_run_concurrently(workdir: Path) -> None:
    """
    Ensure that several runners, and several chains, can run concurrently, each in its own working directory.

    @param workdir The working directory
    """
    directories = ["eq3nr", "eq6", "first", "second"]
    for directory in directories:
        (workdir / directory).mkdir()

    eq3_result, eq6_result, *chains = await asyncio.gather(
        eq3nr("cmp.d1", NACL, timeout=30, cwd="eq3nr"),
        eq6("cmp.d1", CRISQTZ, timeout=60, cwd="eq6"),
        chain("cmp.d1", J13WSF.problems[0], J13WSF_6I.problems[0], timeout=60, cwd="first"),
        chain("cmp.d1", J13WSF.problems[0], J13WSF_6I.problems[0], timeout=60, cwd="second"),
    )

    assert eq3_result.output_path == str(workdir / "eq3nr" / "problem.3o")
    assert eq6_result.output_path == str(workdir / "eq6" / "problem.6o")
    for directory, results in zip(["first", "second"], chains, strict=True):
        outputs = [result.output_path for result in results]
        assert outputs == [str(workdir / directory / "problem_01.3o"), str(workdir / directory / "problem_02.6o")]
        assert not any(reported_errors(result) for result in results)


@pytest.fixture
def threaded(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    """
    Record the name of each function that `eq36.async_runners`, but not `eq36.async_commands`, runs in a thread.

    @param monkeypatch The pytest monkeypatch fixture

    @return A list to which the name of each function is appended
    """
    names: list[str] = []

    async def record(func: Callable[..., object], /, *args: object, **kwargs: object) -> object:
        names.append(getattr(func, "__name__", repr(func)))
        return await asyncio.to_thread(func, *args, **kwargs)

    # Only `eq36.async_runners` is patched, as `eq36.async_commands` also uses `asyncio.to_thread`.
    monkeypatch.setattr(async_runners, "asyncio", SimpleNamespace(to_thread=record))
    return names


@pytest.mark.asyncio
@pytest.mark.usefixtures("workdir")
@pytest.mark.parametrize(
    ("runner", "expected"),
    [
        pytest.param("eq3nr", ["abspath", "dump_eq3", "parse_eq3", "from_pickup"], id="eq3nr"),
        pytest.param("eq6", ["abspath", "dump_eq6", "parse_eq6", "from_pickup"], id="eq6"),
    ],
)
async def test_eq3nr_and_eq6_write_and_parse_in_threads(threaded: list[str], runner: str, expected: list[str]) -> None:
    """
    Ensure that `eq3nr` and `eq6` write the input file and parse the output and pickup files with `asyncio.to_thread`.

    @param threaded The names of the functions run with `asyncio.to_thread`
    @param runner   The name of the function under test
    @param expected The names of the functions it should run with `asyncio.to_thread`, in order
    """
    if runner == "eq3nr":
        _ = await eq3nr("cmp.d1", NACL, timeout=30, cwd=".")
    else:
        _ = await eq6("cmp.d1", CRISQTZ, timeout=60, cwd=".")

    assert threaded == expected


@pytest.mark.asyncio
async def test_eqpt_reads_data1_file_in_event_loop(workdir: Path, threaded: list[str]) -> None:
    """
    Ensure that `eqpt` reads its data1 file in the event loop, not with `asyncio.to_thread`.

    The `libpyeq36` shared library cannot open the same file from two threads at once, so the read is not moved to a
    thread.

    @param workdir  The working directory
    @param threaded The names of the functions run with `asyncio.to_thread`
    """
    (data0,) = copy_inputs(["eqpt/1kb.d0"], "test", workdir)

    _ = await eqpt(data0, timeout=60)

    assert "read_data1" not in threaded
