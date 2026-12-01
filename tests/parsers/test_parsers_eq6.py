"""Test the section-based EQ6 output parser, `eq36.parsers.parsers.parse_eq6`, against the output files on disk."""

from __future__ import annotations

import re

import msgspec
import pytest

from eq36.parsers.exceptions import ParserError
from eq36.parsers.parsers import (
    Eq6Conditions,
    Eq6Data,
    Eq6Output,
    Header,
    Output,
    Reactant,
    ReportedError,
    Section,
    Timepoint,
    parse_eq6,
    read_eq6_conditions,
    read_reactants,
)
from tests.parsers.test_parsers import XI_PREFIX
from tests.parsers.test_parsers_eq3 import (
    COMPOSITIONS,
    DATA_DIR,
    assert_elements_match,
    problem_lines,
    read_composition_table,
    read_lines,
)

## The EQ6 output files, relative to `DATA_DIR`
OUTPUTS = sorted(path.relative_to(DATA_DIR).as_posix() for path in DATA_DIR.rglob("*.6o"))

## The EQ6 output files in which EQ6 reports an error, relative to `DATA_DIR`, with the message and line number of the
## error reported by each failed step, by its problem and step numbers, counted from 1
REPORTED_ERRORS: dict[str, dict[tuple[int, int], tuple[str, int]]] = {
    "eq36/eq6/ymp/heatsw.6o": {
        (1, 13): (
            (
                "(EQ6/path) Reaction path tracing has failed at Xi= 1.5000. Will try to go back to Xi= 1.5000, the last"
                " point of reaction progress at which the calculations were successful. If this succeeds, will then"
                " stop and write a pickup file. Try using this to restart the calculation."
            ),
            8940,
        ),
    },
}


def step_starts(lines: list[str]) -> list[int]:
    """
    Find the steps of a problem of an EQ6 output independently of the parser.

    @param lines The lines of the problem

    @return The index in `lines` of the `Xi=` line that starts each step, in order
    """
    return [i for i, line in enumerate(lines) if line.startswith(XI_PREFIX)]


@pytest.mark.parametrize("output", OUTPUTS)
def test_parse_eq6(output: str) -> None:
    """
    Ensure that `parse_eq6` parses each problem of an EQ6 output into one step per `Xi=` line.

    A step is either an `Eq6Output` or the error that EQ6 reports for it.

    @param output The path of the output file, relative to `DATA_DIR`
    """
    parsed = parse_eq6(DATA_DIR / output)
    problems = problem_lines(read_lines(output))
    assert [len(problem.steps) for problem in parsed.problems] == [len(step_starts(lines)) for lines in problems]
    assert all(isinstance(step, Eq6Output | ReportedError) for problem in parsed.problems for step in problem.steps)


@pytest.mark.parametrize("output", OUTPUTS)
def test_parse_eq6_round_trips_msgpack(output: str) -> None:
    """
    Ensure that the output of `parse_eq6` survives encoding to and decoding from msgpack.

    @param output The path of the output file, relative to `DATA_DIR`
    """
    encoded = msgspec.msgpack.encode(parse_eq6(DATA_DIR / output))
    decoded = msgspec.msgpack.decode(encoded, type=Output[Eq6Output])
    assert msgspec.msgpack.encode(decoded) == encoded


@pytest.mark.parametrize("output", OUTPUTS)
def test_parse_eq6_reads_reported_errors(output: str) -> None:
    """
    Ensure that `parse_eq6` returns the error EQ6 reports in a step, at its line, and the output of each other step.

    The line of each expected error is checked to start an error, and to lie within its step.

    @param output The path of the output file, relative to `DATA_DIR`
    """
    path = DATA_DIR / output
    lines = read_lines(output)
    expected = REPORTED_ERRORS.get(output, {})
    parsed = parse_eq6(path)
    problem_starts = [i for i, line in enumerate(lines) if line.startswith(" Reading problem")]
    problems = zip(parsed.problems, problem_starts, problem_lines(lines), strict=True)
    for problem_num, (problem, problem_start, chunk) in enumerate(problems, start=1):
        starts = [problem_start + start for start in step_starts(chunk)]
        ends = [*starts[1:], problem_start + len(chunk)]
        for step_num, step in enumerate(problem.steps, start=1):
            if (problem_num, step_num) in expected:
                msg, linenum = expected[problem_num, step_num]
                assert lines[linenum - 1].startswith(" * Error - ")
                assert starts[step_num - 1] < linenum <= ends[step_num - 1]
                assert step == ReportedError(msg=msg, filename=str(path), linenum=linenum)
            else:
                assert isinstance(step, Eq6Output)


## The lines with which EQ6 starts a step in kinetic mode, ending with the line after the conditions
KINETIC_LINES = [
    "                    Xi=  2.00000E-03\n",
    "                Log Xi=     -2.69897\n",
    "\n",
    "\n",
    "            Time=  2.225E+02 seconds\n",
    "                =  3.709E+00 minutes\n",
    "                =  6.181E-02 hours\n",
    "                =  2.576E-03 days\n",
    "                =  7.052E-06 years\n",
    "\n",
    "\n",
    " Temperature=  25.00 C\n",
    "\n",
    " Pressure=   1.0132     bars\n",
    "\n",
    "\n",
    " Required print point.\n",
]

## The time point in `KINETIC_LINES`
TIMEPOINT = Timepoint(seconds=222.5, minutes=3.709, hours=0.06181, days=0.002576, years=7.052e-06)

## The lines of the time point in `KINETIC_LINES`, which EQ6 prints only in kinetic mode
TIME_LINES = KINETIC_LINES[4:9]

## The lines with which EQ6 starts a step in time-independent mode
TIME_INDEPENDENT_LINES = [line for line in KINETIC_LINES if line not in TIME_LINES]


def step_section(*lines: str) -> Section[Eq6Data]:
    """
    Build the section of a step that precedes its first header, starting at index 100.

    @param lines The lines of the section

    @return The section
    """
    header = Header[Eq6Data](pattern="_problem_statement_")
    return Section(header, 100, list(lines), header_text="_problem_statement_", filename=None)


@pytest.mark.parametrize(
    ("lines", "time"), [(KINETIC_LINES, TIMEPOINT), (TIME_INDEPENDENT_LINES, None)], ids=["kinetic", "time-independent"]
)
def test_read_eq6_conditions(lines: list[str], time: Timepoint | None) -> None:
    """
    Ensure that `read_eq6_conditions` reads the progress, temperature, pressure and, if printed, time of a step.

    The conditions end at the first line that is neither blank nor a property; a `Temperature=` line after it is not
    read.

    @param lines The lines of the section
    @param time  The expected time point, or `None` if it is not printed
    """
    output = read_eq6_conditions(step_section(*lines, "\n", " Temperature=  99.00 C\n"))
    assert output == {
        "conditions": Eq6Conditions(xi=2.0e-3, log_xi=-2.69897, temperature=25.0, pressure=1.0132, time=time)
    }


@pytest.mark.parametrize(
    ("prefix", "missing"),
    [("Xi=", "xi"), ("Log Xi=", "log_xi"), ("Temperature=", "temperature"), ("Pressure=", "pressure")],
    ids=["xi", "log-xi", "temperature", "pressure"],
)
def test_read_eq6_conditions_rejects_missing_conditions(prefix: str, missing: str) -> None:
    """
    Ensure that `read_eq6_conditions` raises a `ParserError`, located at the section's first line, without a condition.

    @param prefix  The start of the stripped line of the missing condition
    @param missing The key of the missing condition
    """
    lines = [line for line in KINETIC_LINES if not line.strip().startswith(prefix)]
    message = f"failed to find system conditions: {[missing]!r} at line 101"
    with pytest.raises(ParserError, match=re.escape(message)):
        _ = read_eq6_conditions(step_section(*lines))


@pytest.mark.parametrize(
    ("line", "missing"),
    list(zip(TIME_LINES, ["seconds", "minutes", "hours", "days", "years"], strict=True)),
    ids=["seconds", "minutes", "hours", "days", "years"],
)
def test_read_eq6_conditions_rejects_incomplete_time(line: str, missing: str) -> None:
    """
    Ensure that `read_eq6_conditions` raises a `ParserError`, located at the section's first line, for a partial time.

    @param line    The line of the time point that is removed
    @param missing The key of the missing value
    """
    lines = [entry for entry in KINETIC_LINES if entry != line]
    message = f"failed to find time point values: {[missing]!r} at line 101"
    with pytest.raises(ParserError, match=re.escape(message)):
        _ = read_eq6_conditions(step_section(*lines))


def test_read_eq6_conditions_rejects_unknown_units() -> None:
    """Ensure that `read_eq6_conditions` raises a `ParserError`, at its line, for a temperature not in Celsius."""
    lines = [line.replace("25.00 C", "298.15 K") for line in KINETIC_LINES]
    with pytest.raises(ParserError, match=re.escape("expected Temperature in ['c'] at line 112")):
        _ = read_eq6_conditions(step_section(*lines))


## The lines of an EQ6 output giving the conditions of a step, by key, and their values
CONDITION_LINES = {
    "xi": re.compile(r"^\s+Xi=\s*(\S+)$"),
    "log_xi": re.compile(r"^\s+Log Xi=\s*(\S+)$"),
    "seconds": re.compile(r"^\s+Time=\s*(\S+) seconds$"),
    "minutes": re.compile(r"^\s+=\s*(\S+) minutes$"),
    "hours": re.compile(r"^\s+=\s*(\S+) hours$"),
    "days": re.compile(r"^\s+=\s*(\S+) days$"),
    "years": re.compile(r"^\s+=\s*(\S+) years$"),
    "temperature": re.compile(r"^ Temperature=\s*(\S+) C$"),
    "pressure": re.compile(r"^ Pressure=\s*(\S+)\s+bars"),
}

## A Fortran exponent written without its `E`, e.g. `1.234-100`
FORTRAN_EXPONENT = re.compile(r"(?<=\d)([-+]\d{3})$")


def read_step_conditions(lines: list[str]) -> dict[str, float]:
    """
    Read the conditions of a step of an EQ6 output independently of the parser.

    @param lines The lines of the step, up to its first header

    @return The conditions that the step prints, by key
    """
    conditions: dict[str, float] = {}
    for line in lines:
        for key, pattern in CONDITION_LINES.items():
            if key not in conditions and (match := pattern.match(line.rstrip("\n"))):
                conditions[key] = float(FORTRAN_EXPONENT.sub(r"E\1", match[1]))
    return conditions


@pytest.mark.parametrize("output", OUTPUTS)
def test_parse_eq6_reads_conditions(output: str) -> None:
    """
    Ensure that `parse_eq6` reads the conditions of each step, with a time point if and only if in kinetic mode.

    @param output The path of the output file, relative to `DATA_DIR`
    """
    lines = read_lines(output)
    kinetic = any(re.match(r"^\s*iopt\(2\)=\s+1 ", line) for line in lines)
    for problem, chunk in zip(parse_eq6(DATA_DIR / output).problems, problem_lines(lines), strict=True):
        starts = step_starts(chunk)
        for step, start, end in zip(problem.steps, starts, [*starts[1:], len(chunk)], strict=True):
            if isinstance(step, ReportedError):
                continue
            head = chunk[start:end]
            head = head[: next((i for i, line in enumerate(head) if "---" in line), len(head))]
            expected = read_step_conditions(head)
            conditions = step.conditions
            assert (conditions.time is not None) == kinetic
            got = {"xi": conditions.xi, "log_xi": conditions.log_xi}
            got |= {"temperature": conditions.temperature, "pressure": conditions.pressure}
            if conditions.time is not None:
                got |= msgspec.structs.asdict(conditions.time)
            assert got == {key: pytest.approx(value, rel=1e-12) for key, value in expected.items()}


## The header of the reactant summary
REACTANTS_HEADER = "                     --- Reactant Summary ---\n"

## The column header of the table of reactants
REACTANT_COLUMNS = "     Reactant                  Moles     Delta moles    Mass, g    Delta mass, g\n"

## The rows of the table of reactants, including a name with spaces
REACTANT_ROWS = [
    "  Calcite                    1.2190E-02  -2.0000E-03   1.2201E+00  -2.0017E-01\n",
    "  Aqueous H2SO4, 0.1 N       5.0000E-01   0.0000E+00   2.4520E+01   0.0000E+00\n",
]

## The reactants in `REACTANT_ROWS`
REACTANTS = [
    Reactant(name="Calcite", moles=1.2190e-2, delta_moles=-2.0e-3, mass=1.2201, delta_mass=-2.0017e-1),
    Reactant(name="Aqueous H2SO4, 0.1 N", moles=0.5, delta_moles=0.0, mass=24.52, delta_mass=0.0),
]

## The lines of the masses of the reactants, after the table
MASS_LINES = [
    "                    Mass remaining=  2.5740E+01 grams\n",
    "                    Mass destroyed= -2.0017E-01 grams\n",
]

## The tables that follow the masses, which have lines with `=` of their own
RATE_LINES = [
    "     Reactant                 Rel. Rate      Rate         Rate\n",
    "                               mol/mol      mol/s      mol/s/cm2\n",
    "\n",
    "  Calcite                   -1.0000E+00  -7.3245E-06  -3.0307E-09\n",
    "\n",
    "   Affinity of the overall irreversible reaction= 2.2461 kcal.\n",
]


def reactants_section(*lines: str) -> Section[Eq6Data]:
    """
    Build a reactant summary section, starting at index 100, from the lines after its header.

    @param lines The lines of the section after its header

    @return The section
    """
    header = Header[Eq6Data](pattern="Reactant Summary")
    return Section(header, 100, [REACTANTS_HEADER, *lines], header_text="Reactant Summary", filename=None)


## The lines of a reactant summary after its header, up to the end of the masses
REACTANT_SUMMARY = ["\n", "\n", REACTANT_COLUMNS, "\n", *REACTANT_ROWS, "\n", "\n", *MASS_LINES]


def test_read_reactants() -> None:
    """
    Ensure that `read_reactants` reads the table of reactants and their masses, and nothing after them.

    The lines with `=` in the tables after the masses are not read as masses.
    """
    output = read_reactants(reactants_section(*REACTANT_SUMMARY, "\n", "\n", *RATE_LINES))
    assert output == {
        "reactants": REACTANTS,
        "reactant_mass_remaining": 25.74,
        "reactant_mass_destroyed": -2.0017e-1,
    }


def test_read_reactants_of_none_table() -> None:
    """
    Ensure that `read_reactants` returns no reactants, and masses of zero, if the table is `None`.

    EQ6 prints no masses after a `None` table.
    """
    output = read_reactants(reactants_section("\n", REACTANT_COLUMNS, "\n", "  None\n", "\n"))
    assert output == {"reactants": [], "reactant_mass_remaining": 0.0, "reactant_mass_destroyed": 0.0}


@pytest.mark.parametrize(
    ("line", "missing"),
    list(zip(MASS_LINES, ["reactant_mass_remaining", "reactant_mass_destroyed"], strict=True)),
    ids=["remaining", "destroyed"],
)
def test_read_reactants_rejects_missing_masses(line: str, missing: str) -> None:
    """
    Ensure that `read_reactants` raises a `ParserError`, located after the table, without a mass.

    @param line    The line of the mass that is removed
    @param missing The key of the missing mass
    """
    lines = [entry for entry in REACTANT_SUMMARY if entry != line]
    linenum = 100 + 1 + lines.index(REACTANT_ROWS[-1]) + 1 + 1
    message = f"failed to find mass change properties: {[missing]!r} at line {linenum}"
    with pytest.raises(ParserError, match=re.escape(message)):
        _ = read_reactants(reactants_section(*lines))


def test_read_reactants_rejects_unknown_units() -> None:
    """Ensure that `read_reactants` raises a `ParserError`, at its line, for a mass not in grams."""
    lines = [line.replace(" grams", " kg") for line in REACTANT_SUMMARY]
    linenum = 100 + 1 + lines.index(MASS_LINES[0].replace(" grams", " kg")) + 1
    with pytest.raises(ParserError, match=re.escape(f"expected Mass remaining in ['g', 'grams'] at line {linenum}")):
        _ = read_reactants(reactants_section(*lines))


## The lines of the masses of the reactants in an EQ6 output, by key, and their values
MASS_PATTERNS = {
    "reactant_mass_remaining": re.compile(r"^\s+Mass remaining=\s*(\S+) grams$"),
    "reactant_mass_destroyed": re.compile(r"^\s+Mass destroyed=\s*(\S+) grams$"),
}


def read_reactant_summary(lines: list[str]) -> tuple[list[Reactant], dict[str, float]] | None:
    """
    Read the table of reactants and their masses of a step of an EQ6 output independently of the parser.

    @param lines The lines of the step

    @return The reactants and their masses, by key, or `None` if the step has no reactant summary
    """
    start = next((i for i, line in enumerate(lines) if "--- Reactant Summary ---" in line), None)
    if start is None:
        return None
    stop = next((i for i in range(start + 1, len(lines)) if "---" in lines[i]), len(lines))
    section = lines[start:stop]
    column = next(i for i, line in enumerate(section) if line.rstrip().endswith("Delta mass, g"))
    first = next(i for i in range(column + 1, len(section)) if section[i].strip())
    if section[first].strip() == "None":
        return [], dict.fromkeys(MASS_PATTERNS, 0.0)
    reactants: list[Reactant] = []
    for line in section[first:]:
        if not line.strip():
            break
        name, *values = line.rsplit(maxsplit=4)
        moles, delta_moles, mass, delta_mass = (float(FORTRAN_EXPONENT.sub(r"E\1", value)) for value in values)
        reactants.append(
            Reactant(name=name.strip(), moles=moles, delta_moles=delta_moles, mass=mass, delta_mass=delta_mass)
        )
    masses = {
        key: float(FORTRAN_EXPONENT.sub(r"E\1", match[1]))
        for key, pattern in MASS_PATTERNS.items()
        for line in section
        if (match := pattern.match(line.rstrip("\n")))
    }
    return reactants, masses


@pytest.mark.parametrize("output", OUTPUTS)
def test_parse_eq6_reads_reactants(output: str) -> None:
    """
    Ensure that `parse_eq6` reads the reactants and their masses of each step, and none for a step without a summary.

    @param output The path of the output file, relative to `DATA_DIR`
    """
    lines = read_lines(output)
    for problem, chunk in zip(parse_eq6(DATA_DIR / output).problems, problem_lines(lines), strict=True):
        starts = step_starts(chunk)
        for step, start, end in zip(problem.steps, starts, [*starts[1:], len(chunk)], strict=True):
            if isinstance(step, ReportedError):
                continue
            expected = read_reactant_summary(chunk[start:end])
            if expected is None:
                assert step.reactants is None
                assert step.reactant_mass_remaining is None
                assert step.reactant_mass_destroyed is None
                continue
            reactants, masses = expected
            assert step.reactants is not None
            assert [reactant.name for reactant in step.reactants] == [reactant.name for reactant in reactants]
            for got, want in zip(step.reactants, reactants, strict=True):
                assert msgspec.structs.astuple(got)[1:] == pytest.approx(msgspec.structs.astuple(want)[1:], rel=1e-12)
            got_masses = {"reactant_mass_remaining": step.reactant_mass_remaining}
            got_masses["reactant_mass_destroyed"] = step.reactant_mass_destroyed
            assert got_masses == pytest.approx(masses, rel=1e-12)


@pytest.mark.parametrize("key", list(COMPOSITIONS))
@pytest.mark.parametrize("output", OUTPUTS)
def test_parse_eq6_reads_compositions(output: str, key: str) -> None:
    """
    Ensure that `parse_eq6` reads the elemental, numerical and sensible compositions of each step.

    A step that does not print a composition, e.g. a flow-through print after a discontinuity, has none.

    @param output The path of the output file, relative to `DATA_DIR`
    @param key    The key of the composition
    """
    composition = COMPOSITIONS[key]
    lines = read_lines(output)
    for problem, chunk in zip(parse_eq6(DATA_DIR / output).problems, problem_lines(lines), strict=True):
        starts = step_starts(chunk)
        for step, start, end in zip(problem.steps, starts, [*starts[1:], len(chunk)], strict=True):
            if isinstance(step, ReportedError):
                continue
            step_lines = chunk[start:end]
            elements = getattr(step, key)
            if not any(f"--- {composition.header} ---" in line for line in step_lines):
                assert elements is None
                continue
            assert_elements_match(elements, read_composition_table(step_lines, composition))
