"""
Test the input file renderers end to end, by running EQ3NR and EQ6 on rendered input files and parsing the results.

The data1 files are regenerated from their data0 files with EQPT for each test session, rather than stored, and every
expected output is produced by running the binaries on the corpus input on the same machine, since the results of EQ3/6
differ in their last digits between machines.

Each test runs in its own temporary directory, under short relative file names, since the binaries write their outputs
to the current working directory and truncate long file paths.
"""

from __future__ import annotations

import os
import shutil
from pathlib import Path
from typing import TYPE_CHECKING

import msgspec
import pytest

from eq36 import run_eq3nr, run_eq6, run_eqpt
from eq36.inputs import dump_eq3, dump_eq6
from eq36.inputs.eq3 import Eq3Input
from eq36.inputs.eq6 import ConstantTemperature, Eq6Input, Eq6Problem
from eq36.outputs import Eq3Step, Eq6Step, Output, ReportedError, parse_eq3, parse_eq6
from eq36.outputs.pickup import RawBottomHalf
from tests.eqpt_reference import DATA_DIR as DATA0_DIR
from tests.inputs.problems import BO3BUFS, CRISQTZ, J13WSF, J13WSF_6I
from tests.inputs.test_menu import EQ3_GOLDEN, EQ6_GOLDEN, MENU_DIR

if TYPE_CHECKING:
    from collections.abc import Callable

    from eq36.inputs.eq3 import Eq3Problem

pytestmark = pytest.mark.e2e

## The name under which each test's data1 file is placed in its working directory
DATA1 = "data1"


@pytest.fixture(scope="session")
def data1_file(tmp_path_factory: pytest.TempPathFactory) -> Callable[[str], Path]:
    """
    Provide a function that makes the data1 file of a database, by running EQPT on its data0 file once per session.

    @param tmp_path_factory The pytest temporary directory factory fixture

    @return A function from the name of a database, such as `"cmp"`, to the path of its data1 file
    """
    directory = tmp_path_factory.mktemp("data1")
    made: dict[str, Path] = {}

    def make(database: str) -> Path:
        if database not in made:
            _ = shutil.copy(DATA0_DIR / f"{database}.d0", directory / f"{database}.d0")
            cwd = Path.cwd()
            try:
                os.chdir(directory)
                _ = run_eqpt(f"{database}.d0")
            finally:
                os.chdir(cwd)
            made[database] = directory / f"{database}.d1"
        return made[database]

    return make


@pytest.fixture
def workdir(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """
    Make the test's temporary directory its working directory.

    @param tmp_path    The pytest temporary directory fixture
    @param monkeypatch The pytest monkeypatch fixture

    @return The working directory
    """
    monkeypatch.chdir(tmp_path)
    return tmp_path


def use_database(data1_file: Callable[[str], Path], database: str) -> None:
    """
    Copy the data1 file of a database into the working directory, as `DATA1`.

    @param data1_file The `data1_file` fixture
    @param database   The name of the database
    """
    _ = shutil.copy(data1_file(database), DATA1)


def run_eq3_input(eq3: Eq3Input, name: str) -> Output[Eq3Step]:
    """
    Render an EQ3NR input file into the working directory, run EQ3NR on it, and parse the output.

    @param eq3  The input file
    @param name The stem of the file names, such as `"problem"` for `problem.3i`

    @return The parsed output
    """
    with Path(f"{name}.3i").open("w", newline="") as fp:
        dump_eq3(eq3, fp)
    _ = run_eq3nr(DATA1, f"{name}.3i")
    return parse_eq3(f"{name}.3o")


def run_eq6_input(eq6_input: Eq6Input, name: str) -> Output[Eq6Step]:
    """
    Render an EQ6 input file into the working directory, run EQ6 on it, and parse the output.

    @param eq6_input The input file
    @param name      The stem of the file names, such as `"problem"` for `problem.6i`

    @return The parsed output
    """
    with Path(f"{name}.6i").open("w", newline="") as fp:
        dump_eq6(eq6_input, fp)
    _ = run_eq6(DATA1, f"{name}.6i")
    return parse_eq6(f"{name}.6o")


def run_chain(eq3_problem: Eq3Problem, eq6_problem: Eq6Problem) -> tuple[Output[Eq3Step], Output[Eq6Step]]:
    """
    Run an EQ3NR problem, then an EQ6 problem started from the bottom half in EQ3NR's PICKUP file.

    The EQ6 problem's own bottom half is replaced. This stands in for the chaining runner proposed in `RUNNERS`.

    @param eq3_problem The EQ3NR problem, which must write a PICKUP file holding its bottom half alone
    @param eq6_problem The EQ6 problem

    @return The parsed outputs of EQ3NR and EQ6
    """
    eq3_output = run_eq3_input(Eq3Input(problems=(eq3_problem,)), "chain")
    (bottom_half,) = RawBottomHalf.from_pickup("chain.3p")
    eq6_problem = msgspec.structs.replace(eq6_problem, bottom_half=bottom_half)
    return eq3_output, run_eq6_input(Eq6Input(problems=(eq6_problem,)), "chain")


def errors(output: Output[Eq3Step] | Output[Eq6Step]) -> list[ReportedError]:
    """
    Collect the errors that EQ3NR or EQ6 reported in an output.

    @param output The parsed output

    @return The reported errors, in the order they appear
    """
    return [step for problem in output.problems for step in problem.steps if isinstance(step, ReportedError)]


def database_of(path: str) -> str:
    """
    Find the database of a corpus file from its path, the name of the directory it is in.

    @param path The path of the file, relative to the menu-format corpus, such as `"eq3nr/cmp/j13wsf.3i"`

    @return The name of the database, such as `"cmp"`
    """
    return path.split("/")[1]


@pytest.mark.parametrize(("eq3", "path"), EQ3_GOLDEN)
def test_rendered_eq3_runs_like_corpus(
    workdir: Path, data1_file: Callable[[str], Path], eq3: Eq3Input, path: str
) -> None:
    """
    Check that EQ3NR gives the same results for a rendered model as for the corpus input it reproduces.

    The expected output comes from running EQ3NR on the corpus input itself, on the same machine.

    @param workdir    The working directory fixture
    @param data1_file The `data1_file` fixture
    @param eq3        The model
    @param path       The path of the corpus file, relative to the menu-format corpus
    """
    use_database(data1_file, database_of(path))
    _ = shutil.copy(MENU_DIR / path, workdir / "expected.3i")
    _ = run_eq3nr(DATA1, "expected.3i")
    expected = parse_eq3("expected.3o")
    assert run_eq3_input(eq3, "actual") == expected
    assert not errors(expected)


@pytest.mark.parametrize(("eq6_input", "path"), EQ6_GOLDEN)
def test_rendered_eq6_runs_like_corpus(
    workdir: Path,
    data1_file: Callable[[str], Path],
    eq6_input: Eq6Input,
    path: str,
) -> None:
    """
    Check that EQ6 gives the same results for a rendered model as for the corpus input it reproduces.

    The expected output comes from running EQ6 on the corpus input itself, on the same machine.

    @param workdir    The working directory fixture
    @param data1_file The `data1_file` fixture
    @param eq6_input  The model
    @param path       The path of the corpus file, relative to the menu-format corpus
    """
    use_database(data1_file, database_of(path))
    _ = shutil.copy(MENU_DIR / path, workdir / "expected.6i")
    _ = run_eq6(DATA1, "expected.6i")
    expected = parse_eq6("expected.6o")
    assert run_eq6_input(eq6_input, "actual") == expected
    assert not errors(expected)


@pytest.mark.usefixtures("workdir")
def test_eq3_pickup_starts_eq6(data1_file: Callable[[str], Path]) -> None:
    """
    Check that EQ6 runs from the bottom half that EQ3NR writes, for the `j13wsf` pair of problems.

    @param data1_file The `data1_file` fixture
    """
    use_database(data1_file, "cmp")
    eq3_output, eq6_output = run_chain(J13WSF.problems[0], J13WSF_6I.problems[0])
    assert [len(problem.steps) for problem in eq3_output.problems] == [1]
    assert not errors(eq3_output)
    assert len(eq6_output.problems) == 1
    assert len(eq6_output.problems[0].steps) > 1
    assert not errors(eq6_output)


@pytest.mark.usefixtures("workdir")
def test_stacked_eq3_pickup_starts_stacked_eq6(data1_file: Callable[[str], Path]) -> None:
    """
    Check that each of the three problems of `bo3bufs` writes a bottom half that starts an EQ6 problem.

    @param data1_file The `data1_file` fixture
    """
    use_database(data1_file, "cmp")
    eq3_output = run_eq3_input(BO3BUFS, "bo3bufs")
    assert len(eq3_output.problems) == 3
    assert not errors(eq3_output)

    bottom_halves = RawBottomHalf.from_pickup("bo3bufs.3p")
    assert len(bottom_halves) == 3
    problems = tuple(
        Eq6Problem(title=f"Borate buffer {n}", temperature=ConstantTemperature(celsius=25.0), bottom_half=bottom_half)
        for n, bottom_half in enumerate(bottom_halves, 1)
    )
    eq6_output = run_eq6_input(Eq6Input(problems=problems), "buffers")
    assert len(eq6_output.problems) == 3
    assert not errors(eq6_output)


@pytest.mark.usefixtures("workdir")
def test_stacked_eq6_runs_each_problem(data1_file: Callable[[str], Path]) -> None:
    """
    Check that EQ6 runs each problem of a stacked input file as it runs the problem on its own.

    Two `crisqtz` problems are stacked. EQ6 reads the format of each problem from its first line, so anything between
    the problems, such as a blank line, makes it misread the second.

    @param data1_file The `data1_file` fixture
    """
    use_database(data1_file, "cmp")
    single = run_eq6_input(CRISQTZ, "single")
    stacked = run_eq6_input(Eq6Input(problems=CRISQTZ.problems * 2), "stacked")
    assert not errors(stacked)
    assert stacked.problems == single.problems * 2


@pytest.mark.usefixtures("workdir")
def test_stacked_eq6_pickup_starts_eq6(data1_file: Callable[[str], Path]) -> None:
    """
    Check that EQ6 runs from each bottom half of the PICKUP file that EQ6 writes for a stacked input file.

    The PICKUP file is a complete EQ6 input file per problem, so `RawBottomHalf.from_pickup` drops each top half. Each
    `crisqtz` problem is run again from the bottom half its run wrote.

    @param data1_file The `data1_file` fixture
    """
    use_database(data1_file, "cmp")
    first = run_eq6_input(Eq6Input(problems=CRISQTZ.problems * 2), "stacked")
    assert not errors(first)

    bottom_halves = RawBottomHalf.from_pickup("stacked.6p")
    assert len(bottom_halves) == 2
    assert all("| Main Title" not in bottom_half.text for bottom_half in bottom_halves)

    problems = tuple(
        msgspec.structs.replace(CRISQTZ.problems[0], bottom_half=bottom_half) for bottom_half in bottom_halves
    )
    restarted = run_eq6_input(Eq6Input(problems=problems), "restarted")
    assert len(restarted.problems) == 2
    assert all(len(problem.steps) > 1 for problem in restarted.problems)
    assert not errors(restarted)
