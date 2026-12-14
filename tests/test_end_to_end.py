"""
Test the input file renderers end to end, by running EQ3NR and EQ6 on rendered input files and parsing the results.

The data1 files are regenerated from their data0 files with EQPT for each test session, rather than stored, and every
expected output is produced by running the binaries on the corpus input on the same machine, since the results of EQ3/6
differ in their last digits between machines.

Options that no corpus file uses are checked against how the binaries read them: EQ6 writes its input back to its
PICKUP file, and EQ3NR reports its inputs in its output and writes some of them to its PICKUP file.

Each test runs in its own temporary directory, under short relative file names, since the binaries write their outputs
to the current working directory and truncate long file paths.
"""

from __future__ import annotations

import math
import os
import re
import shutil
from pathlib import Path
from typing import TYPE_CHECKING

import msgspec
import pytest

from eq36 import Eq3Error, eq3nr, eq6, eqpt
from eq36.inputs import dump_eq3, dump_eq6
from eq36.inputs.common import (
    AugmentG,
    AugmentLogK,
    ConstantPressure,
    ReplaceLogK,
    SteamSaturationCurve,
    Suppress,
)
from eq36.inputs.enums import IonPairKind
from eq36.inputs.eq3 import BasisConstraint, Eq3Input, IonPairActivity, Pe
from eq36.inputs.eq6 import (
    ActivationEnergy,
    ActivationEnthalpy,
    ActivityProductTerm,
    ConstantTemperature,
    Eq6Input,
    Eq6Problem,
    FluidMixingTemperature,
    GrowthLawArea,
    Linear,
    PartialEquilibrium,
    PressureLinearInTime,
    PressureLinearInXi,
    Relative,
    SuppressAll,
    SuppressAllWith,
    TemperatureLinearInTime,
    Tst,
)
from eq36.outputs import Eq3Step, Eq6Step, Output, ReportedError, parse_eq3, parse_eq6
from eq36.outputs.pickup import RawBottomHalf
from tests.eqpt_reference import DATA_DIR as DATA0_DIR
from tests.inputs.problems import BO3BUFS, CRISQTZ, J13WSF, J13WSF_6I
from tests.inputs.test_menu import EQ3_GOLDEN, EQ6_GOLDEN, MENU_DIR, block, j13wsf_with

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
                _ = eqpt(f"{database}.d0")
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
    _ = eq3nr(DATA1, f"{name}.3i")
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
    _ = eq6(DATA1, f"{name}.6i")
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
    _ = eq3nr(DATA1, "expected.3i")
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
    _ = eq6(DATA1, "expected.6i")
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


def crisqtz_with(**changes: object) -> Eq6Problem:
    """
    Build a variant of the EQ6 problem of `CRISQTZ`.

    @param changes The fields of the problem to change, by name

    @return The variant
    """
    return msgspec.structs.replace(CRISQTZ.problems[0], **changes)


def crisqtz_with_first_reactant(**changes: object) -> Eq6Problem:
    """
    Build a variant of the EQ6 problem of `CRISQTZ` whose first reactant, Cristobalite(alpha), is changed.

    @param changes The fields of the reactant to change, by name

    @return The variant
    """
    first, *rest = CRISQTZ.problems[0].reactants
    return crisqtz_with(reactants=(msgspec.structs.replace(first, **changes), *rest))


def crisqtz_with_mechanism(**changes: object) -> Eq6Problem:
    """
    Build a variant of the EQ6 problem of `CRISQTZ` whose first reactant's TST mechanism is changed.

    @param changes The fields of the mechanism to change, by name

    @return The variant
    """
    forward_rate = CRISQTZ.problems[0].reactants[0].forward_rate
    assert isinstance(forward_rate, Tst)
    mechanism = msgspec.structs.replace(forward_rate.mechanisms[0], **changes)
    return crisqtz_with_first_reactant(forward_rate=Tst(mechanisms=(mechanism,)))


## The blocks of an EQ6 input file that the options below affect: the starts of the first line of each and of the line
## after it
TEMPERATURE_BLOCK = ("|Temperature option (jtemp)", "|Pressure option (jpress)")
PRESSURE_BLOCK = ("|Pressure option (jpress)", "|Reactants (Irreversible Reactions)")
SURFACE_AREA_BLOCK = ("|->|Surface area option (nsk(n))", "|->|Surface area factor")
RATE_LAW_BLOCK = ("|->|Forward rate law", "|Reactant ")
SUBSET_BLOCK = ("|Mineral Sub-Set Selection Suppression Options", "|Exceptions to the Mineral Sub-Set")


## The EQ6 options that the golden models do not use: the variant of `CRISQTZ` that uses the option and the block that
## it affects
EQ6_OPTIONS = [
    pytest.param(
        crisqtz_with(temperature=TemperatureLinearInTime(base=250.0, derivative=1e-7)),
        TEMPERATURE_BLOCK,
        id="temperature-linear-in-time",
    ),
    pytest.param(
        crisqtz_with(temperature=FluidMixingTemperature(fluid1=250.0, fluid2=25.0, mass_ratio_factor=1.0)),
        TEMPERATURE_BLOCK,
        id="fluid-mixing-temperature",
    ),
    pytest.param(crisqtz_with(pressure=SteamSaturationCurve()), PRESSURE_BLOCK, id="steam-saturation-curve"),
    pytest.param(crisqtz_with(pressure=ConstantPressure(bars=100.0)), PRESSURE_BLOCK, id="constant-pressure"),
    pytest.param(
        crisqtz_with(pressure=PressureLinearInXi(base=100.0, derivative=10.0)),
        PRESSURE_BLOCK,
        id="pressure-linear-in-xi",
    ),
    pytest.param(
        crisqtz_with(pressure=PressureLinearInTime(base=100.0, derivative=1e-6)),
        PRESSURE_BLOCK,
        id="pressure-linear-in-time",
    ),
    pytest.param(
        crisqtz_with_first_reactant(surface_area=GrowthLawArea(cm2=1000.0)), SURFACE_AREA_BLOCK, id="growth-law-area"
    ),
    pytest.param(
        crisqtz_with_mechanism(temperature_dependence=ActivationEnthalpy(kcal_per_mol=15.0)),
        RATE_LAW_BLOCK,
        id="activation-enthalpy",
    ),
    pytest.param(
        crisqtz_with_mechanism(activity_product=(ActivityProductTerm(species="H+", exponent=-0.5),)),
        RATE_LAW_BLOCK,
        id="activity-product",
    ),
    pytest.param(
        crisqtz_with_first_reactant(
            forward_rate=Linear(rate_constant=1e-12, reference_temperature=250.0), backward_rate=PartialEquilibrium()
        ),
        RATE_LAW_BLOCK,
        id="linear-forward",
    ),
    pytest.param(
        crisqtz_with_first_reactant(
            forward_rate=Relative(rate=1.0),
            backward_rate=Linear(
                rate_constant=1e-12,
                reference_temperature=250.0,
                temperature_dependence=ActivationEnergy(kcal_per_mol=10.0),
            ),
        ),
        RATE_LAW_BLOCK,
        id="linear-backward-activation-energy",
    ),
    pytest.param(crisqtz_with(subset_suppressions=(SuppressAll(),)), SUBSET_BLOCK, id="suppress-all"),
    pytest.param(
        crisqtz_with(subset_suppressions=(SuppressAllWith(species="Al+++"),)), SUBSET_BLOCK, id="suppress-all-with"
    ),
]


@pytest.mark.usefixtures("workdir")
@pytest.mark.parametrize(("problem", "bounds"), EQ6_OPTIONS)
def test_rendered_eq6_option_is_read(
    data1_file: Callable[[str], Path], problem: Eq6Problem, bounds: tuple[str, str]
) -> None:
    """
    Check that EQ6 reads an option that no corpus file uses as it was rendered.

    The PICKUP file that EQ6 writes is a complete input file, whose top half EQ6 writes from the values it read, so the
    block that the option affects must be the same in both. Lines that hold the current surface area are left out, as
    EQ6 updates the area during the run.

    @param data1_file The `data1_file` fixture
    @param problem    A variant of `CRISQTZ` that uses the option
    @param bounds     The starts of the first line of the block and of the line after it
    """
    use_database(data1_file, "cmp")
    output = run_eq6_input(Eq6Input(problems=(problem,)), "option")
    assert not errors(output)

    def option_block(path: str) -> list[str]:
        lines = block(Path(path).read_text().splitlines(), *bounds)
        return [line for line in lines if "(sfcar(n))" not in line]

    assert option_block("option.6p") == option_block("option.6i")


def run_eq3_variant(**changes: object) -> str:
    """
    Run EQ3NR on a variant of `J13WSF` in the working directory, as `option.3i`.

    @param changes The fields of the problem to change, by name

    @return The text of the output file
    """
    with Path("option.3i").open("w", newline="") as fp:
        dump_eq3(j13wsf_with(**changes), fp)
    _ = eq3nr(DATA1, "option.3i")
    return Path("option.3o").read_text()


## The basis species of `J13WSF`, with Na+ constrained by a log activity combination with Cl-
LOG_ACTIVITY_COMBO_BASIS = tuple(
    BasisConstraint(
        species="Na+",
        constraint=IonPairActivity(kind=IonPairKind.LOG_ACTIVITY_COMBO, value=-3.0, counter_ion="Cl-"),
    )
    if basis.species == "Na+"
    else basis
    for basis in J13WSF.problems[0].basis_species
)


## The EQ3NR options that no corpus file uses: the fields of `J13WSF` to change, and the patterns of the lines in which
## EQ3NR reports how it read the option
EQ3_OPTIONS = [
    pytest.param(
        {"pressure": SteamSaturationCurve()},
        [r"jpres3=\s+1 \(Pressure option switch\)", r"Pressure=.*\(1\.013-bar/steam-saturation curve value\)"],
        id="steam-saturation-curve",
    ),
    pytest.param(
        {"pressure": ConstantPressure(bars=100.0)},
        [r"jpres3=\s+2 \(Pressure option switch\)", r"Pressure=\s+100\.00\s+bars \(specified value\)"],
        id="constant-pressure",
    ),
    pytest.param(
        {"redox": Pe(value=5.0)},
        [r"irdxc3=\s+-2 \(Default redox constraint switch\)", r"constrained by pe- =\s+5\.00000E\+00\."],
        id="pe",
    ),
    pytest.param(
        {"basis_species": LOG_ACTIVITY_COMBO_BASIS},
        [r"Na\+\s+-3\.00000E\+00\s+17\s+\|zj\| log ai", r"Counterion= Cl-"],
        id="log-activity-combo",
    ),
]


@pytest.mark.usefixtures("workdir")
@pytest.mark.parametrize(("changes", "patterns"), EQ3_OPTIONS)
def test_rendered_eq3_option_is_read(
    data1_file: Callable[[str], Path], changes: dict[str, object], patterns: list[str]
) -> None:
    """
    Check that EQ3NR reads an option that no corpus file uses as it was rendered, from how it reports its inputs.

    @param data1_file The `data1_file` fixture
    @param changes    The fields of `J13WSF` to change, by name
    @param patterns   The patterns of the lines in which EQ3NR reports the option
    """
    use_database(data1_file, "cmp")
    output = run_eq3_variant(**changes)
    for pattern in patterns:
        assert re.search(pattern, output), pattern


@pytest.mark.usefixtures("workdir")
def test_rendered_eq3_alter_options_are_read(data1_file: Callable[[str], Path]) -> None:
    """
    Check that EQ3NR reads the AugmentLogK, Replace and Suppress alter options as they were rendered.

    EQ3NR reports the change to each log K, and writes the options to its PICKUP file. It writes a Replace option as the
    equivalent AugmentLogK option, so that option's row is checked through the new log K alone.

    @param data1_file The `data1_file` fixture
    """
    use_database(data1_file, "cmp")
    alter_suppress = (
        AugmentLogK(species="MgHCO3+", value=0.5),
        ReplaceLogK(species="CaCO3(aq)", value=-7.0),
        Suppress(species="NaCl(aq)"),
    )
    output = run_eq3_variant(alter_suppress=alter_suppress)

    changes = [(float(old), float(new)) for old, new in re.findall(r"was changed from\s*(\S+) to\s*(\S+)\.\n", output)]
    assert len(changes) == 2
    assert changes[0][1] - changes[0][0] == pytest.approx(0.5, abs=1e-4)
    assert changes[1][1] == -7.0

    bounds = ("|Alter/Suppress Options", "* Valid alter/suppress strings")
    rendered = block(Path("option.3i").read_text().splitlines(), *bounds)
    pickup = block(Path("option.3p").read_text().splitlines(), *bounds)
    for species in ("MgHCO3+", "NaCl(aq)"):
        row = next(line for line in rendered if line.startswith(f"|{species} "))
        assert row in pickup


## The gas constant in kcal/mol/K, as EQ3NR uses it
GAS_CONSTANT = 1.98726e-3


@pytest.mark.xfail(
    raises=Eq3Error,
    strict=True,
    reason="EQ3/6 rejects every AugmentG option: alters requires the species' own reaction coefficient to be positive",
)
@pytest.mark.usefixtures("workdir")
def test_rendered_eq3_augment_g_is_read(data1_file: Callable[[str], Path]) -> None:
    """
    Check that EQ3NR reads the AugmentG alter option as it was rendered, and applies it.

    Augmenting the Gibbs energy of a species by `dG` should increase the log K of its reaction, in which the species has
    a coefficient of -1, by `dG / (ln(10) R T)`. EQ3NR instead rejects the option, as `alters` requires that coefficient
    to be positive, and reports that it could not find a non-zero coefficient. The test is expected to fail with that
    error until EQ3/6 is fixed.

    @param data1_file The `data1_file` fixture
    """
    use_database(data1_file, "cmp")
    output = run_eq3_variant(alter_suppress=(AugmentG(species="KSO4-", value=1.0),))

    changes = [(float(old), float(new)) for old, new in re.findall(r"was changed from\s*(\S+) to\s*(\S+)\.\n", output)]
    assert len(changes) == 1
    expected = 1.0 / (math.log(10) * GAS_CONSTANT * (25.0 + 273.15))
    assert changes[0][1] - changes[0][0] == pytest.approx(expected, abs=1e-4)


@pytest.mark.usefixtures("workdir")
def test_rendered_eq3_forced_exchanger_block_is_read(data1_file: Callable[[str], Path]) -> None:
    """
    Check that EQ3NR reads the placeholder ion exchanger block that is written when the block is forced.

    EQ3NR writes the forced block to its PICKUP file from the values it read, in the same format. The comments that
    follow it differ, as EQ3NR leaves out the heading of the valid exchange model strings, so the block ends at them.

    @param data1_file The `data1_file` fixture
    """
    use_database(data1_file, "cmp")
    _ = run_eq3_variant(force_exchanger_block=True)
    bounds = ("|Exchanger phase", "*")
    pickup = Path("option.3p").read_text().splitlines()
    assert any(line.startswith("|  [x] (.true.)") for line in pickup)
    assert block(pickup, *bounds) == block(Path("option.3i").read_text().splitlines(), *bounds)
