"""Test the section-based EQ6 output parser, `eq36.parsers.parsers.parse_eq6`, against the output files on disk."""

from __future__ import annotations

import functools
import re

import msgspec
import pytest

from eq36.parsers.exceptions import ParserError
from eq36.parsers.parsers import (
    AqueousProperties,
    AqueousSolutionChargeBalance,
    EndMemberSaturation,
    Eq6Conditions,
    Eq6Data,
    Eq6Output,
    Header,
    MorePreciseAqueousPhaseMasses,
    Output,
    Reactant,
    ReportedError,
    SaturationState,
    Section,
    SimpleSolidPhase,
    SolidMassBalance,
    SolidPhase,
    SolidSolutionProductPhase,
    Timepoint,
    parse_eq6,
    read_charge_balance,
    read_eq6_conditions,
    read_eq6_ph,
    read_more_precise_masses,
    read_reactants,
    read_solid_mass_balance,
    read_solid_phases,
    read_solid_phases_es,
    read_solid_solution_product_phases,
)
from tests.parsers.common import (
    ALKALINITY_HEADERS,
    AQUEOUS,
    AQUEOUS_LINES,
    COMPOSITION_HEADERS,
    DATA_DIR,
    DENSITY_LINES,
    FRACTION_LINES,
    MEAN_IONIC_HEADERS,
    OXYGEN,
    OXYGEN_LINES,
    PRINTED_FIELDS,
    REDOX_HEADER,
    SATURATION_HEADERS,
    SPECIES_HEADER,
    TRAILING_LINES,
    UNDEFINED_OXYGEN_LINES,
    VOLUME_LINES,
    VOLUMETRIC,
    XI_PREFIX,
    assert_alkalinity_matches,
    assert_elements_match,
    assert_fugacities_match,
    assert_ionic_properties_match,
    assert_ph_extras_match,
    assert_redox_properties_list_match,
    assert_redox_reactions_match,
    assert_saturation_states_match,
    assert_solid_solutions_match,
    assert_species_match,
    assert_unfixed_reactions_match,
    expected_redox_properties,
    header_text,
    ph_section,
    problem_lines,
    read_alkalinity_table,
    read_composition_table,
    read_fugacities_table,
    read_ionic_properties_table,
    read_lines,
    read_ph_table,
    read_redox_table,
    read_saturation_states_table,
    read_solid_solutions_table,
    read_species_table,
    read_unfixed_table,
)

## The EQ6 output files, relative to `DATA_DIR`
OUTPUTS = sorted(path.relative_to(DATA_DIR).as_posix() for path in DATA_DIR.rglob("*.6o"))

## The error that EQ6 reports in `heatsw.6o` when the reaction path cannot pass Xi= 1.5
HEATSW_ERROR = (
    "(EQ6/path) Reaction path tracing has failed at Xi= 1.5000. Will try to go back to Xi= 1.5000, the last point of"
    " reaction progress at which the calculations were successful. If this succeeds, will then stop and write a pickup"
    " file. Try using this to restart the calculation."
)

## The EQ6 output files in which EQ6 reports an error, relative to `DATA_DIR`, with the message and line number of the
## error reported by each failed step, by its problem and step numbers, counted from 1
REPORTED_ERRORS: dict[str, dict[tuple[int, int], tuple[str, int]]] = {
    "compact/eq6/ymp/heatsw.6o": {(1, 13): (HEATSW_ERROR, 8940)},
    "menu/eq6/ymp/heatsw.6o": {(1, 13): (HEATSW_ERROR, 9289)},
}


def step_starts(lines: list[str]) -> list[int]:
    """
    Find the steps of a problem of an EQ6 output independently of the parser.

    @param lines The lines of the problem

    @return The index in `lines` of the `Xi=` line that starts each step, in order
    """
    return [i for i, line in enumerate(lines) if line.startswith(XI_PREFIX)]


@functools.cache
def parse_output(output: str) -> Output[Eq6Output]:
    """
    Parse an EQ6 output with `parse_eq6`, once, so that the tests of each section share the result.

    @param output The path of the output file, relative to `DATA_DIR`

    @return The parsed output
    """
    return parse_eq6(DATA_DIR / output)


@functools.cache
def step_lines(output: str) -> list[tuple[Eq6Output, list[str]]]:
    """
    Parse an EQ6 output with `parse_eq6`, once, pairing each step that reports no error with its lines.

    @param output The path of the output file, relative to `DATA_DIR`

    @return The output and the lines of each step without an error, in order
    """
    lines = read_lines(output)
    steps: list[tuple[Eq6Output, list[str]]] = []
    for problem, chunk in zip(parse_output(output).problems, problem_lines(lines), strict=True):
        starts = step_starts(chunk)
        for step, start, end in zip(problem.steps, starts, [*starts[1:], len(chunk)], strict=True):
            if not isinstance(step, ReportedError):
                steps.append((step, chunk[start:end]))
    return steps


@pytest.mark.parametrize("output", OUTPUTS)
def test_parse_eq6(output: str) -> None:
    """
    Ensure that `parse_eq6` parses each problem of an EQ6 output into one step per `Xi=` line.

    A step is either an `Eq6Output` or the error that EQ6 reports for it.

    @param output The path of the output file, relative to `DATA_DIR`
    """
    parsed = parse_output(output)
    problems = problem_lines(read_lines(output))
    assert [len(problem.steps) for problem in parsed.problems] == [len(step_starts(lines)) for lines in problems]
    assert all(isinstance(step, Eq6Output | ReportedError) for problem in parsed.problems for step in problem.steps)


@pytest.mark.parametrize("output", OUTPUTS)
def test_parse_eq6_round_trips_msgpack(output: str) -> None:
    """
    Ensure that the output of `parse_eq6` survives encoding to and decoding from msgpack.

    @param output The path of the output file, relative to `DATA_DIR`
    """
    encoded = msgspec.msgpack.encode(parse_output(output))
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
    parsed = parse_output(output)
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
    kinetic = any(re.match(r"^\s*iopt\(2\)=\s+1 ", line) for line in read_lines(output))
    for step, lines in step_lines(output):
        head = lines[: next((i for i, line in enumerate(lines) if "---" in line), len(lines))]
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
    for step, lines in step_lines(output):
        expected = read_reactant_summary(lines)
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


@pytest.mark.parametrize("key", list(COMPOSITION_HEADERS))
@pytest.mark.parametrize("output", OUTPUTS)
def test_parse_eq6_reads_compositions(output: str, key: str) -> None:
    """
    Ensure that `parse_eq6` reads the elemental, numerical and sensible compositions of each step.

    A step that does not print a composition, e.g. a flow-through print after a discontinuity, has none.

    @param output The path of the output file, relative to `DATA_DIR`
    @param key    The key of the composition
    """
    header = COMPOSITION_HEADERS[key]
    for step, lines in step_lines(output):
        elements = getattr(step, key)
        if not any(f"--- {header} ---" in line for line in lines):
            assert elements is None
            continue
        assert_elements_match(elements, read_composition_table(lines, header))


def eq6_ph_section(
    *,
    redox: bool = True,
    pch: float | None = 8.1238,
    oxygen: list[str] = OXYGEN_LINES,
    aqueous: list[str] = AQUEOUS_LINES,
    density: bool = True,
) -> Section[Eq6Data]:
    """
    Build an EQ6 pH section, starting at index 100.

    The section is the pH table of EQ3, with a pHCl of 8.6615, followed by the oxygen fugacity and aqueous properties.

    @param redox   Whether redox is defined, which selects the header and the columns of the table
    @param pch     The pcH, or `None` if the density is unknown and so it is not printed
    @param oxygen  The lines of the oxygen fugacity
    @param aqueous The lines of the aqueous properties that are always written
    @param density Whether the density is known, so that the volumetric properties are written

    @return The section
    """
    ph = ph_section(redox=redox, pch=pch)
    volume = VOLUME_LINES if density else []
    tds = DENSITY_LINES if density else []
    lines = [*ph.lines[:-1], *oxygen, *aqueous, *volume, *FRACTION_LINES, *tds, *TRAILING_LINES]
    header = Header[Eq6Data](pattern=ph.header_text)
    return Section(header, 100, lines, header_text=ph.header_text, filename=None)


def expected_aqueous(*, density: bool) -> AqueousProperties:
    """
    Build the aqueous properties of a section built by `eq6_ph_section`.

    @param density Whether the density is known

    @return The aqueous properties
    """
    return msgspec.structs.replace(AQUEOUS, volumetric_properties=VOLUMETRIC if density else None)


@pytest.mark.parametrize("density", [True, False], ids=["density", "no-density"])
@pytest.mark.parametrize("redox", [True, False], ids=["redox", "no-redox"])
def test_read_eq6_ph(redox: bool, density: bool) -> None:
    """
    Ensure that `read_eq6_ph` reads the pH table, pcH, pHCl, oxygen fugacity and aqueous properties.

    The volumetric properties, like the pcH, are only printed if the density is known.

    @param redox   Whether redox is defined
    @param density Whether the density is known
    """
    pch = 8.1238 if density else None
    output = read_eq6_ph(eq6_ph_section(redox=redox, pch=pch, density=density))
    assert_redox_properties_list_match(
        output["redox_properties"], expected_redox_properties(redox=redox, model_scale=False)
    )
    assert_ph_extras_match({"pch": output["pch"], "phcl": output["phcl"]}, {"pch": pch, "phcl": 8.6615})
    assert output["oxygen_fugacity"] == OXYGEN
    assert output["aqueous_properties"] == expected_aqueous(density=density)


def test_read_eq6_ph_without_oxygen_fugacity() -> None:
    """Ensure that `read_eq6_ph` reads the aqueous properties if the oxygen fugacity is not defined."""
    output = read_eq6_ph(eq6_ph_section(oxygen=UNDEFINED_OXYGEN_LINES))
    assert output["oxygen_fugacity"] is None
    assert output["aqueous_properties"] == expected_aqueous(density=True)


def test_read_eq6_ph_rejects_missing_table() -> None:
    """Ensure that `read_eq6_ph` raises a `ParserError`, located at the section's header, without a pH table."""
    section = eq6_ph_section()
    lines = [line for line in section.lines if not line.strip().endswith("Ah, kcal")]
    with pytest.raises(ParserError, match=re.escape("no redox properties found at line 101")):
        _ = read_eq6_ph(Section(section.header, 100, lines, header_text=section.header_text, filename=None))


def test_read_eq6_ph_rejects_missing_aqueous_properties() -> None:
    """
    Ensure that `read_eq6_ph` raises a `ParserError`, located after the pcH and pHCl, without the aqueous properties.

    Neither the oxygen fugacity nor the aqueous properties are printed.
    """
    section = eq6_ph_section(oxygen=[], aqueous=[], density=False)
    lines = [line for line in section.lines if line not in FRACTION_LINES or not line.strip()]
    end = next(i for i, line in enumerate(lines) if "single ion activities" in line)
    message = f"no aqueous properties found at line {100 + end + 1}"
    with pytest.raises(ParserError, match=re.escape(message)):
        _ = read_eq6_ph(Section(section.header, 100, lines, header_text=section.header_text, filename=None))


@pytest.mark.parametrize(
    ("line", "missing"),
    [(AQUEOUS_LINES[1], "activity_water"), (AQUEOUS_LINES[-1], "solution_mass")],
    ids=["first", "last"],
)
def test_read_eq6_ph_rejects_missing_aqueous_property(line: str, missing: str) -> None:
    """
    Ensure that `read_eq6_ph` raises a `ParserError`, located after the oxygen fugacity, without an aqueous property.

    @param line    The line of the aqueous property that is removed
    @param missing The key of the missing property
    """
    section = eq6_ph_section(aqueous=[entry for entry in AQUEOUS_LINES if entry != line])
    end = next(i for i, entry in enumerate(section.lines) if "Log oxygen fugacity" in entry) + 1
    message = f"failed to find aqueous properties: {[missing]!r} at line {100 + end + 1}"
    with pytest.raises(ParserError, match=re.escape(message)):
        _ = read_eq6_ph(section)


def test_read_eq6_ph_rejects_partial_volumetric_properties() -> None:
    """Ensure that `read_eq6_ph` raises a `ParserError` if only some of the volumetric properties are printed."""
    section = eq6_ph_section()
    lines = [line for line in section.lines if line not in VOLUME_LINES[1:]]
    end = next(i for i, entry in enumerate(lines) if "Log oxygen fugacity" in entry) + 1
    message = f"failed to find aqueous volumetric properties: ['volume'] at line {100 + end + 1}"
    with pytest.raises(ParserError, match=re.escape(message)):
        _ = read_eq6_ph(Section(section.header, 100, lines, header_text=section.header_text, filename=None))


def test_read_eq6_ph_rejects_incomplete_oxygen_fugacity() -> None:
    """Ensure that `read_eq6_ph` raises a `ParserError`, at its line, if the oxygen fugacity lacks its logarithm."""
    section = eq6_ph_section(oxygen=OXYGEN_LINES[:-1])
    start = next(i for i, line in enumerate(section.lines) if "Oxygen fugacity=" in line)
    message = f"failed to find oxygen properties: ['log_fo2'] at line {100 + start + 1}"
    with pytest.raises(ParserError, match=re.escape(message)):
        _ = read_eq6_ph(section)


def read_step_properties(lines: list[str]) -> dict[str, float]:
    """
    Read the oxygen fugacity and aqueous properties of a step of an EQ6 output independently of the parser.

    @param lines The lines of the step

    @return The values, by field name
    """
    start = next(i for i, line in enumerate(lines) if "on various pH scales ---" in line)
    stop = next((i for i in range(start + 1, len(lines)) if "---" in lines[i]), len(lines))
    values: dict[str, float] = {}
    for line in lines[start:stop]:
        name, sep, rest = line.partition("=")
        if not sep:
            continue
        value, *unit = rest.split()
        key = (name.strip(), unit[0] if unit else None)
        if key in PRINTED_FIELDS:
            values[PRINTED_FIELDS[key]] = float(FORTRAN_EXPONENT.sub(r"E\1", value))
    return values


@pytest.mark.parametrize("output", OUTPUTS)
def test_parse_eq6_reads_ph(output: str) -> None:
    """
    Ensure that `parse_eq6` reads the pH table, pcH, pHCl, oxygen fugacity and aqueous properties of each step.

    A step that does not print its pH, e.g. a flow-through print after a discontinuity, has none of them.

    @param output The path of the output file, relative to `DATA_DIR`
    """
    for step, lines in step_lines(output):
        if not any("on various pH scales ---" in line for line in lines):
            assert step.redox_properties is None
            assert step.pch is None
            assert step.phcl is None
            assert step.oxygen_fugacity is None
            assert step.aqueous_properties is None
            continue
        properties, extra = read_ph_table(lines)
        assert step.redox_properties is not None
        assert_redox_properties_list_match(step.redox_properties, properties)
        assert_ph_extras_match(
            {"pch": step.pch, "phcl": step.phcl}, {"pch": extra.get("pcH"), "phcl": extra.get("pHCl")}
        )
        got: dict[str, float] = {}
        aqueous = step.aqueous_properties
        assert aqueous is not None
        for source in (step.oxygen_fugacity, aqueous, aqueous.volumetric_properties):
            if source is not None:
                got |= {
                    name: value
                    for name, value in msgspec.structs.asdict(source).items()
                    if name != "volumetric_properties"
                }
        assert got == {key: pytest.approx(value, rel=1e-12) for key, value in read_step_properties(lines).items()}


## The header of the more precise aqueous phase masses
MASSES_HEADER = "More Precise Aqueous Phase Masses"

## The lines of the more precise aqueous phase masses, after their header
MASSES_LINES = [
    "\n",
    "                       Solvent mass= 1000.0161 g\n",
    "                 Solutes (TDS) mass= 1.9163834 g\n",
    "              Aqueous solution mass= 1001.9325 g\n",
    "\n",
    "\n",
]

## The more precise aqueous phase masses in `MASSES_LINES`
MASSES = MorePreciseAqueousPhaseMasses(solvent_mass=1000.0161, solute_mass=1.9163834, solution_mass=1001.9325)


def masses_section(*lines: str) -> Section[Eq6Data]:
    """
    Build a section of the more precise aqueous phase masses, starting at index 100, from the lines after its header.

    @param lines The lines of the section after its header

    @return The section
    """
    header = Header[Eq6Data](pattern=MASSES_HEADER)
    return Section(header, 100, [header_text(MASSES_HEADER), *lines], header_text=MASSES_HEADER, filename=None)


def test_read_more_precise_masses() -> None:
    """Ensure that `read_more_precise_masses` reads the solvent, solute and solution masses."""
    assert read_more_precise_masses(masses_section(*MASSES_LINES)) == {"more_precise_aqueous_phase_masses": MASSES}


@pytest.mark.parametrize(
    ("line", "missing"),
    list(zip(MASSES_LINES[1:4], ["solvent_mass", "solute_mass", "solution_mass"], strict=True)),
    ids=["solvent", "solute", "solution"],
)
def test_read_more_precise_masses_rejects_missing_mass(line: str, missing: str) -> None:
    """
    Ensure that `read_more_precise_masses` raises a `ParserError`, located at the section's header, without a mass.

    @param line    The line of the mass that is removed
    @param missing The key of the missing mass
    """
    lines = [entry for entry in MASSES_LINES if entry != line]
    message = f"failed to find more precise aqueous phase masses: {[missing]!r} at line 101"
    with pytest.raises(ParserError, match=re.escape(message)):
        _ = read_more_precise_masses(masses_section(*lines))


def test_read_more_precise_masses_rejects_unknown_units() -> None:
    """Ensure that `read_more_precise_masses` raises a `ParserError`, at its line, for a mass not in grams."""
    lines = [line.replace("1000.0161 g", "1.0000161 kg") for line in MASSES_LINES]
    with pytest.raises(ParserError, match=re.escape("expected Solvent mass in ['g'] at line 103")):
        _ = read_more_precise_masses(masses_section(*lines))


## The lines of the more precise aqueous phase masses in an EQ6 output, by key, and their values
MASS_LINE_PATTERNS = {
    "solvent_mass": re.compile(r"^\s+Solvent mass=\s*(\S+) g$"),
    "solute_mass": re.compile(r"^\s+Solutes \(TDS\) mass=\s*(\S+) g$"),
    "solution_mass": re.compile(r"^\s+Aqueous solution mass=\s*(\S+) g$"),
}


def read_step_masses(lines: list[str]) -> dict[str, float] | None:
    """
    Read the more precise aqueous phase masses of a step of an EQ6 output independently of the parser.

    @param lines The lines of the step

    @return The masses, by key, or `None` if the step does not print them
    """
    start = next((i for i, line in enumerate(lines) if f"--- {MASSES_HEADER} ---" in line), None)
    if start is None:
        return None
    stop = next((i for i in range(start + 1, len(lines)) if "---" in lines[i]), len(lines))
    return {
        key: float(match[1])
        for key, pattern in MASS_LINE_PATTERNS.items()
        for line in lines[start:stop]
        if (match := pattern.match(line.rstrip("\n")))
    }


@pytest.mark.parametrize("output", OUTPUTS)
def test_parse_eq6_reads_more_precise_masses(output: str) -> None:
    """
    Ensure that `parse_eq6` reads the more precise aqueous phase masses of each step, and none for a step without them.

    @param output The path of the output file, relative to `DATA_DIR`
    """
    for step, lines in step_lines(output):
        expected = read_step_masses(lines)
        masses = step.more_precise_aqueous_phase_masses
        if expected is None:
            assert masses is None
        else:
            assert masses is not None
            assert msgspec.structs.asdict(masses) == pytest.approx(expected, rel=1e-12)


@pytest.mark.parametrize("key", list(ALKALINITY_HEADERS))
@pytest.mark.parametrize("output", OUTPUTS)
def test_parse_eq6_reads_alkalinity(output: str, key: str) -> None:
    """
    Ensure that `parse_eq6` reads each alkalinity of each step, and none for an alkalinity that is not printed.

    @param output The path of the output file, relative to `DATA_DIR`
    @param key    The key of the alkalinity
    """
    for step, lines in step_lines(output):
        expected = read_alkalinity_table(lines, ALKALINITY_HEADERS[key])
        alkalinity = getattr(step, key)
        if expected is None:
            assert alkalinity is None
        else:
            assert_alkalinity_matches(alkalinity, expected)


## The header of the aqueous solution charge balance
CHARGE_BALANCE_HEADER = "Aqueous Solution Charge Balance"

## The lines of the aqueous solution charge balance, after its header, as `scripz` writes them (format 1510)
CHARGE_BALANCE_LINES = [
    "\n",
    "          Actual Charge imbalance=  8.4756E-12 eq\n",
    "        Expected Charge imbalance=  8.4757E-12 eq\n",
    "               Charge discrepancy= -1.2038E-16 eq\n",
    "              Sigma |equivalents|=  4.2910E-02 eq\n",
    "\n",
    "          Actual Charge imbalance=  8.4592E-12 eq/kg.solu\n",
    "        Expected Charge imbalance=  8.4595E-12 eq/kg.solu\n",
    "               Charge discrepancy= -1.2015E-16 eq/kg.solu\n",
    "              Sigma |equivalents|=  4.2828E-02 eq/kg.solu\n",
    "\n",
    "      Relative charge discrepancy= -2.8054E-15\n",
    "\n",
    "\n",
]

## The aqueous solution charge balance in `CHARGE_BALANCE_LINES`
CHARGE_BALANCE = AqueousSolutionChargeBalance(
    actual_charge_imbalance_eq=8.4756e-12,
    expected_charge_imbalance_eq=8.4757e-12,
    charge_discrepancy_eq=-1.2038e-16,
    sigma_equivalents_eq=4.2910e-02,
    actual_charge_imbalance_eq_per_kg_sol=8.4592e-12,
    expected_charge_imbalance_eq_per_kg_sol=8.4595e-12,
    charge_discrepancy_eq_per_kg_sol=-1.2015e-16,
    sigma_equivalents_eq_per_kg_sol=4.2828e-02,
    relative_charge_discrepancy=-2.8054e-15,
)

## The keys of `AqueousSolutionChargeBalance`, in the order of the lines of `CHARGE_BALANCE_LINES` that hold them
CHARGE_BALANCE_KEYS = list(AqueousSolutionChargeBalance.__struct_fields__)


def charge_balance_section(*lines: str) -> Section[Eq6Data]:
    """
    Build a section of the aqueous solution charge balance, starting at index 100, from the lines after its header.

    @param lines The lines of the section after its header

    @return The section
    """
    header = Header[Eq6Data](pattern=CHARGE_BALANCE_HEADER)
    section_lines = [header_text(CHARGE_BALANCE_HEADER), *lines]
    return Section(header, 100, section_lines, header_text=CHARGE_BALANCE_HEADER, filename=None)


def test_read_charge_balance() -> None:
    """Ensure that `read_charge_balance` reads the charge balance in equivalents and per kilogram of solution."""
    output = read_charge_balance(charge_balance_section(*CHARGE_BALANCE_LINES))
    assert output == {"aqueous_solution_charge_balance": CHARGE_BALANCE}


@pytest.mark.parametrize(
    ("line", "missing"),
    list(zip([line for line in CHARGE_BALANCE_LINES if line.strip()], CHARGE_BALANCE_KEYS, strict=True)),
    ids=CHARGE_BALANCE_KEYS,
)
def test_read_charge_balance_rejects_missing_value(line: str, missing: str) -> None:
    """
    Ensure that `read_charge_balance` raises a `ParserError`, located at the section's header, without a value.

    Each value in equivalents is told apart from the one per kilogram of solution by its unit.

    @param line    The line of the value that is removed
    @param missing The key of the missing value
    """
    lines = [entry for entry in CHARGE_BALANCE_LINES if entry != line]
    message = f"failed to find aqueous charge balance properties: {[missing]!r} at line 101"
    with pytest.raises(ParserError, match=re.escape(message)):
        _ = read_charge_balance(charge_balance_section(*lines))


def test_read_charge_balance_rejects_unknown_units() -> None:
    """Ensure that `read_charge_balance` raises a `ParserError`, at its line, for a value in an unknown unit."""
    lines = [line.replace("8.4756E-12 eq", "8.4756E-12 meq") for line in CHARGE_BALANCE_LINES]
    message = "expected Actual Charge imbalance in ['eq', 'eq/kg.solu'] at line 103"
    with pytest.raises(ParserError, match=re.escape(message)):
        _ = read_charge_balance(charge_balance_section(*lines))


## The units of the values of the aqueous solution charge balance, by the suffix of the keys holding them
CHARGE_BALANCE_UNITS = {"eq": "_eq", "eq/kg.solu": "_eq_per_kg_sol", None: ""}

## The names of the values of the aqueous solution charge balance, by the stem of the keys holding them
CHARGE_BALANCE_NAMES = {
    "Actual Charge imbalance": "actual_charge_imbalance",
    "Expected Charge imbalance": "expected_charge_imbalance",
    "Charge discrepancy": "charge_discrepancy",
    "Sigma |equivalents|": "sigma_equivalents",
    "Relative charge discrepancy": "relative_charge_discrepancy",
}


def read_step_charge_balance(lines: list[str]) -> dict[str, float] | None:
    """
    Read the aqueous solution charge balance of a step of an EQ6 output independently of the parser.

    @param lines The lines of the step

    @return The values, by key, or `None` if the step does not print the charge balance
    """
    start = next((i for i, line in enumerate(lines) if f"--- {CHARGE_BALANCE_HEADER} ---" in line), None)
    if start is None:
        return None
    stop = next((i for i in range(start + 1, len(lines)) if "---" in lines[i]), len(lines))
    values: dict[str, float] = {}
    for line in lines[start + 1 : stop]:
        name, sep, rest = line.partition("=")
        if not sep:
            continue
        value, *unit = rest.split()
        key = CHARGE_BALANCE_NAMES[name.strip()] + CHARGE_BALANCE_UNITS[unit[0] if unit else None]
        values[key] = float(value)
    return values


@pytest.mark.parametrize("output", OUTPUTS)
def test_parse_eq6_reads_charge_balance(output: str) -> None:
    """
    Ensure that `parse_eq6` reads the aqueous solution charge balance of each step, and none for a step without it.

    @param output The path of the output file, relative to `DATA_DIR`
    """
    for step, lines in step_lines(output):
        expected = read_step_charge_balance(lines)
        balance = step.aqueous_solution_charge_balance
        if expected is None:
            assert balance is None
        else:
            assert balance is not None
            assert msgspec.structs.asdict(balance) == pytest.approx(expected, rel=1e-12)


def prints(lines: list[str], header: str) -> bool:
    """
    Check whether the lines of a step contain a section.

    @param lines  The lines of the step
    @param header The text of the header of the section

    @return Whether the section is printed
    """
    return any(line.strip() == header_text(header).strip() for line in lines)


@pytest.mark.parametrize("output", OUTPUTS)
def test_parse_eq6_reads_aqueous_species(output: str) -> None:
    """
    Ensure that `parse_eq6` reads the distribution of aqueous species of each step, and none for a step without it.

    @param output The path of the output file, relative to `DATA_DIR`
    """
    for step, lines in step_lines(output):
        if prints(lines, SPECIES_HEADER):
            assert step.aqueous_species is not None
            assert_species_match(step.aqueous_species, read_species_table(lines))
        else:
            assert step.aqueous_species is None


@pytest.mark.parametrize("key", list(MEAN_IONIC_HEADERS))
@pytest.mark.parametrize("output", OUTPUTS)
def test_parse_eq6_reads_mean_ionic_properties(output: str, key: str) -> None:
    """
    Ensure that `parse_eq6` reads each mean ionic properties table of each step, and none if it is not printed.

    @param output The path of the output file, relative to `DATA_DIR`
    @param key    The key of the properties
    """
    for step, lines in step_lines(output):
        expected = read_ionic_properties_table(lines, MEAN_IONIC_HEADERS[key])
        properties = getattr(step, key)
        if expected is None:
            assert properties is None
        else:
            assert_ionic_properties_match(properties, expected)


@pytest.mark.parametrize("output", OUTPUTS)
def test_parse_eq6_reads_redox_reactions(output: str) -> None:
    """
    Ensure that `parse_eq6` reads the aqueous redox reactions of each step, and none for a step without them.

    @param output The path of the output file, relative to `DATA_DIR`
    """
    for step, lines in step_lines(output):
        if prints(lines, REDOX_HEADER):
            assert step.redox_reactions is not None
            assert_redox_reactions_match(step.redox_reactions, read_redox_table(lines))
        else:
            assert step.redox_reactions is None


## The header of the summary of solid phases in the equilibrium system
SOLID_PHASES_HEADER = "Summary of Solid Phases (ES)"

## The column header of a summary of solid phases, as `scripz` writes it (format 1610)
SOLID_PHASE_COLUMNS = "   Phase/End-member            Log moles     Moles        Grams     Volume, cm3\n"

## The rows of the pure phases, as `scripz` writes them (format 1620), including a three-digit exponent
PURE_PHASE_LINES = [
    " Diaspore                        -7.2397   5.7587E-08   3.4545E-06   0.0000E+00\n",
    " Dolomite-ord                    -3.6217   2.3897E-04   4.4067E-02   1.2345-100\n",
]

## A solid solution and its end members, as `scripz` writes them (formats 1630, 1620 and 1640)
SOLID_SOLUTION_LINES = [
    "\n",
    " Smectite-di                     -7.6564   2.2062E-08   9.1363E-06   0.0000E+00\n",
    "   Beidellite-Ca                -10.0139   9.6848E-11   3.5501E-08   0.0000E+00\n",
    "   Montmor-K                     -9.1320   7.3790E-10   2.7474E-07   0.0000E+00\n",
]

## A generic ion exchanger with two sites, which `scripz` separates by a blank line (formats 1630, 1620, 1640 and 1642)
EXCHANGER_LINES = [
    "\n",
    " Exchanger 1                     -1.0000   1.0000E-01   1.0000E+00   0.0000E+00\n",
    "   Na-site1                      -2.0000   1.0000E-02   1.0000E-01   0.0000E+00\n",
    "\n",
    "   K-site2                       -3.0000   1.0000E-03   1.0000E-02   0.0000E+00\n",
]

## The table of masses created and destroyed, which `scripz` writes after the last summary (format 1820)
MASS_TABLE_LINES = [
    "\n",
    "\n",
    "                          Mass, grams       Volume, cm3\n",
    "\n",
    "           Created         4.41867E-02       0.00000E+00\n",
    "           Destroyed       0.00000E+00       0.00000E+00\n",
    "           Net             4.41867E-02       0.00000E+00\n",
    "\n",
    "          These volume totals may be incomplete because of missing\n",
    "          partial molar volume data in the data base.\n",
]

## The solid mass balance in `MASS_TABLE_LINES`
MASS_BALANCE = SolidMassBalance(
    mass_created=4.41867e-02,
    mass_destroyed=0.0,
    mass_change=4.41867e-02,
    volume_created=0.0,
    volume_destroyed=0.0,
    volume_change=0.0,
)


def phase(name: str, values: tuple[float, float, float, float]) -> SimpleSolidPhase:
    """
    Build a simple solid phase.

    @param name   The name of the phase
    @param values The log moles, moles, mass and volume

    @return The phase
    """
    log_moles, moles, mass, volume = values
    return SimpleSolidPhase(name=name, log_moles=log_moles, moles=moles, mass=mass, volume=volume)


def solid_phase(
    name: str, values: tuple[float, float, float, float], end_members: list[SimpleSolidPhase] | None = None
) -> SolidPhase:
    """
    Build a solid phase.

    @param name        The name of the phase
    @param values      The log moles, moles, mass and volume
    @param end_members The end members, or `None` for a pure phase

    @return The phase
    """
    return SolidPhase(**msgspec.structs.asdict(phase(name, values)), end_members=end_members)


## The solid phases in `PURE_PHASE_LINES`, `SOLID_SOLUTION_LINES` and `EXCHANGER_LINES`
SOLID_PHASES = [
    solid_phase("Diaspore", (-7.2397, 5.7587e-08, 3.4545e-06, 0.0)),
    solid_phase("Dolomite-ord", (-3.6217, 2.3897e-04, 4.4067e-02, 1.2345e-100)),
    solid_phase(
        "Smectite-di",
        (-7.6564, 2.2062e-08, 9.1363e-06, 0.0),
        [
            phase("Beidellite-Ca", (-10.0139, 9.6848e-11, 3.5501e-08, 0.0)),
            phase("Montmor-K", (-9.1320, 7.3790e-10, 2.7474e-07, 0.0)),
        ],
    ),
    solid_phase(
        "Exchanger 1",
        (-1.0, 0.1, 1.0, 0.0),
        [phase("Na-site1", (-2.0, 0.01, 0.1, 0.0)), phase("K-site2", (-3.0, 0.001, 0.01, 0.0))],
    ),
]


def solid_phases_section(*lines: str) -> Section[Eq6Data]:
    """
    Build a summary of solid phases, starting at index 100, from the lines after its header.

    @param lines The lines of the section after its header

    @return The section
    """
    header = Header[Eq6Data](pattern=SOLID_PHASES_HEADER)
    section_lines = [header_text(SOLID_PHASES_HEADER), *lines]
    return Section(header, 100, section_lines, header_text=SOLID_PHASES_HEADER, filename=None)


## The lines of a summary of solid phases with every kind of phase, after its header
SOLID_PHASE_TABLE = ["\n", SOLID_PHASE_COLUMNS, "\n", *PURE_PHASE_LINES, *SOLID_SOLUTION_LINES, *EXCHANGER_LINES]


@pytest.mark.parametrize("trailing", [MASS_TABLE_LINES, ["\n", "\n"], []], ids=["mass-table", "blank", "section-end"])
def test_read_solid_phases(trailing: list[str]) -> None:
    """
    Ensure that `read_solid_phases` reads pure phases, and solid solutions and exchangers with their end members.

    The end members of an exchanger continue after the blank line between its sites. The table ends at the solid mass
    balance, which is read if it follows the table, or at the end of the section.

    @param trailing The lines after the table
    """
    mass_balance = MASS_BALANCE if trailing is MASS_TABLE_LINES else None
    assert read_solid_phases(solid_phases_section(*SOLID_PHASE_TABLE, *trailing)) == (SOLID_PHASES, mass_balance)


def test_read_solid_phases_of_none_table() -> None:
    """Ensure that `read_solid_phases` returns no phases if the table is `None` (format 1650), and the mass balance."""
    section = solid_phases_section("\n", SOLID_PHASE_COLUMNS, "\n", " None\n", *MASS_TABLE_LINES)
    assert read_solid_phases(section) == ([], MASS_BALANCE)


@pytest.mark.parametrize("mass_table", [True, False], ids=["mass-table", "no-mass-table"])
def test_read_solid_phases_es(mass_table: bool) -> None:
    """
    Ensure that `read_solid_phases_es` returns the phases of the summary of solid phases (ES).

    The solid mass balance is returned only if it follows the phases.

    @param mass_table Whether the solid mass balance follows the table
    """
    trailing = MASS_TABLE_LINES if mass_table else []
    output = read_solid_phases_es(solid_phases_section(*SOLID_PHASE_TABLE, *trailing))
    expected = {"summary_of_solid_phases_es": SOLID_PHASES}
    assert output == ({**expected, "solid_mass_balance": MASS_BALANCE} if mass_table else expected)


def test_read_solid_phases_rejects_missing_column_header() -> None:
    """Ensure that `read_solid_phases` raises a `ParserError`, located at the section's header, without a table."""
    with pytest.raises(ParserError, match=re.escape("no solid phase data found at line 101")):
        _ = read_solid_phases(solid_phases_section("\n", *PURE_PHASE_LINES))


def test_read_solid_phases_rejects_end_member_without_phase() -> None:
    """Ensure that `read_solid_phases` raises a `ParserError`, at its line, for an end member before any phase."""
    lines = ["\n", SOLID_PHASE_COLUMNS, "\n", *SOLID_SOLUTION_LINES[2:]]
    message = "end_member 'Beidellite-Ca' does not follow a solid phase at line 105"
    with pytest.raises(ParserError, match=re.escape(message)):
        _ = read_solid_phases(solid_phases_section(*lines))


def test_read_solid_phases_rejects_unexpected_indentation() -> None:
    """Ensure that `read_solid_phases` raises a `ParserError`, at its line, for a row indented as neither."""
    lines = [*SOLID_PHASE_TABLE[:3], "  Diaspore   -7.2397   5.7587E-08   3.4545E-06   0.0000E+00\n"]
    message = "expected a solid phase or end_member, got 'Diaspore   -7.2397   5.7587E-08   3.4545E-06   0.0000E+00'"
    with pytest.raises(ParserError, match=re.escape(f"{message} at line 105")):
        _ = read_solid_phases(solid_phases_section(*lines))


@pytest.mark.parametrize("line", [0, 1], ids=["first", "second"])
def test_read_solid_phases_rejects_short_rows(line: int) -> None:
    """
    Ensure that `read_solid_phases` raises a `ParserError`, at its line, for a row with too few values.

    @param line The index of the row in `PURE_PHASE_LINES` that is short
    """
    rows = list(PURE_PHASE_LINES)
    rows[line] = rows[line].rsplit(maxsplit=1)[0] + "\n"
    with pytest.raises(ParserError, match=re.escape(f"expected 4 columns, got 3 at line {105 + line}")):
        _ = read_solid_phases(solid_phases_section("\n", SOLID_PHASE_COLUMNS, "\n", *rows))


def read_step_solid_phases(lines: list[str], header: str) -> list[SolidPhase] | None:
    """
    Read a summary of solid phases of a step of an EQ6 output independently of the parser.

    Rows indented by one space are phases, and rows indented by three spaces are end members of the last phase.

    @param lines  The lines of the step
    @param header The text of the header of the summary

    @return The phases, or `None` if the step does not print the summary
    """
    start = next((i for i, line in enumerate(lines) if line.strip() == header_text(header).strip()), None)
    if start is None:
        return None
    groups: list[tuple[SimpleSolidPhase, list[SimpleSolidPhase]]] = []
    for line in lines[start + 1 :]:
        if "---" in line or line.strip().startswith("Mass, grams"):
            break
        if not line.strip() or line.strip() == "None" or line.strip().endswith("Volume, cm3"):
            continue
        name, *values = line.rsplit(maxsplit=4)
        log_moles, moles, mass, volume = (float(FORTRAN_EXPONENT.sub(r"E\1", value)) for value in values)
        row = phase(name.strip(), (log_moles, moles, mass, volume))
        if len(line) - len(line.lstrip()) == 1:
            groups.append((row, []))
        else:
            groups[-1][1].append(row)
    return [SolidPhase(**msgspec.structs.asdict(row), end_members=members or None) for row, members in groups]


## The headers of the summaries of solid phases, by the key of the summary in the output
SOLID_PHASE_SUMMARIES = {
    "summary_of_solid_phases_es": SOLID_PHASES_HEADER,
    "summary_of_solid_phases_es_prs": "Summary of Solid Phases (ES + PRS)",
    "grand_summary_of_solid_phases": "Grand Summary of Solid Phases (ES + PRS + Reactants)",
}


@pytest.mark.parametrize("key", list(SOLID_PHASE_SUMMARIES))
@pytest.mark.parametrize("output", OUTPUTS)
def test_parse_eq6_reads_summaries_of_solid_phases(output: str, key: str) -> None:
    """
    Ensure that `parse_eq6` reads each summary of solid phases of each step, and none for a summary that is not printed.

    @param output The path of the output file, relative to `DATA_DIR`
    @param key    The key of the summary
    """
    for step, lines in step_lines(output):
        expected = read_step_solid_phases(lines, SOLID_PHASE_SUMMARIES[key])
        phases = getattr(step, key)
        if expected is None:
            assert phases is None
            continue
        assert phases is not None
        assert [(p.name, [m.name for m in p.end_members or []]) for p in phases] == [
            (p.name, [m.name for m in p.end_members or []]) for p in expected
        ]
        for got, want in zip(phases, expected, strict=True):
            for got_row, want_row in zip(
                [got, *(got.end_members or [])], [want, *(want.end_members or [])], strict=True
            ):
                assert msgspec.structs.astuple(got_row)[1:5] == pytest.approx(
                    msgspec.structs.astuple(want_row)[1:5], rel=1e-12
                )


@pytest.mark.parametrize("output", OUTPUTS)
def test_parse_eq6_reads_unfixed_reactions(output: str) -> None:
    """
    Ensure that `parse_eq6` reads the unfixed aqueous reactions of each step, and none for a step without them.

    Names of reactions may contain `---`, e.g. `Citrate---/HCO3-`.

    @param output The path of the output file, relative to `DATA_DIR`
    """
    for step, lines in step_lines(output):
        expected = read_unfixed_table(lines)
        if expected is None:
            assert step.unfixed_reactions is None
        else:
            assert step.unfixed_reactions is not None
            assert_unfixed_reactions_match(step.unfixed_reactions, expected)


@pytest.mark.parametrize("key", list(SATURATION_HEADERS))
@pytest.mark.parametrize("output", OUTPUTS)
def test_parse_eq6_reads_saturation_states(output: str, key: str) -> None:
    """
    Ensure that `parse_eq6` reads each table of saturation states of each step, and none for a table not printed.

    @param output The path of the output file, relative to `DATA_DIR`
    @param key    The key of the table
    """
    for step, lines in step_lines(output):
        expected = read_saturation_states_table(lines, SATURATION_HEADERS[key])
        states = getattr(step, key)
        if expected is None:
            assert states is None
        else:
            assert_saturation_states_match(states, expected)


## The header of the solid solution product phases
PRODUCT_PHASES_HEADER = "Solid Solution Product Phases"

## A solid solution product phase, as `prtsso` writes it, from `cmp/heatswfl.6o`
PRODUCT_PHASE_LINES = [
    "\n",
    "\n",
    "                --- Saponite-tri ---\n",
    "\n",
    "   Ideal solution\n",
    "\n",
    "    Component                    x           Log x   Log lambda  Log activity\n",
    "\n",
    " Saponite-Ca                 1.0825E-01     -0.9656      0.6469     -0.3186\n",
    " Saponite-H                  4.1824E-05     -4.3786      2.9336     -1.4449\n",
    "\n",
    "\n",
    "    Mineral                       Log Q/K         Aff, kcal    State\n",
    "\n",
    " Saponite-tri                        0.0000          0.0000   SATD\n",
    "   Saponite-Ca                       0.0000          0.0000   SATD\n",
    "   Saponite-H                        0.0000          0.0000   SATD\n",
    "\n",
    "\n",
]

## The narrative after a step, which `dumpdp` interrupts with a header of its own (format 1000)
NARRATIVE_LINES = [
    " - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - -\n",
    "\n",
    " Steps completed=     1, iter=   8, ncorr= 0\n",
    "\n",
    " --- Saponite-tri is no longer precipitating ---\n",
    "       Shifted: Saponite-tri\n",
    "\n",
]

## The solid solution in `PRODUCT_PHASE_LINES`
PRODUCT_PHASE = SolidSolutionProductPhase(
    name="Saponite-tri",
    model="Ideal solution",
    log_qk=0.0,
    affinity=0.0,
    saturation_state=SaturationState.SATURATED,
    end_members=[
        EndMemberSaturation(
            name="Saponite-Ca",
            x=1.0825e-01,
            log_x=-0.9656,
            log_lambda=0.6469,
            log_activity=-0.3186,
            log_qk=0.0,
            affinity=0.0,
            saturation_state=SaturationState.SATURATED,
        ),
        EndMemberSaturation(
            name="Saponite-H",
            x=4.1824e-05,
            log_x=-4.3786,
            log_lambda=2.9336,
            log_activity=-1.4449,
            log_qk=0.0,
            affinity=0.0,
            saturation_state=SaturationState.SATURATED,
        ),
    ],
)


def product_phases_section(*lines: str) -> Section[Eq6Data]:
    """
    Build a section of the solid solution product phases, starting at index 100, from the lines after its header.

    @param lines The lines of the section after its header

    @return The section
    """
    header = Header[Eq6Data](pattern=PRODUCT_PHASES_HEADER)
    section_lines = [header_text(PRODUCT_PHASES_HEADER), *lines]
    return Section(header, 100, section_lines, header_text=PRODUCT_PHASES_HEADER, filename=None)


@pytest.mark.parametrize("narrative", [NARRATIVE_LINES, []], ids=["with-narrative", "at-section-end"])
def test_read_solid_solution_product_phases(narrative: list[str]) -> None:
    """
    Ensure that `read_solid_solution_product_phases` reads each solid solution, and not the narrative after the step.

    The header with which `dumpdp` reports a phase that is no longer precipitating is not a solid solution.

    @param narrative The lines that follow the solid solutions in the section
    """
    output = read_solid_solution_product_phases(product_phases_section(*PRODUCT_PHASE_LINES, *narrative))
    assert output == {"solid_solution_product_phases": [PRODUCT_PHASE]}


@pytest.mark.parametrize("output", OUTPUTS)
def test_parse_eq6_reads_solid_solution_product_phases(output: str) -> None:
    """
    Ensure that `parse_eq6` reads the solid solution product phases of each step, and none for a step without them.

    @param output The path of the output file, relative to `DATA_DIR`
    """
    for step, lines in step_lines(output):
        expected = read_solid_solutions_table(lines, PRODUCT_PHASES_HEADER)
        phases = step.solid_solution_product_phases
        if expected is None:
            assert phases is None
        else:
            assert phases is not None
            assert_solid_solutions_match(phases, expected)


@pytest.mark.parametrize("output", OUTPUTS)
def test_parse_eq6_reads_fugacities(output: str) -> None:
    """
    Ensure that `parse_eq6` reads the fugacities of each step, and none for a step without them.

    The fugacities are often the last section of a step, followed by the narrative of the next step.

    @param output The path of the output file, relative to `DATA_DIR`
    """
    for step, lines in step_lines(output):
        expected = read_fugacities_table(lines)
        if expected is None:
            assert step.fugacities is None
        else:
            assert step.fugacities is not None
            assert_fugacities_match(step.fugacities, expected)


def test_read_solid_mass_balance() -> None:
    """Ensure that `read_solid_mass_balance` reads the mass and volume created, destroyed and net, from its header."""
    section = solid_phases_section(*MASS_TABLE_LINES)
    start = next(i for i, line in enumerate(section.lines) if "Mass, grams" in line)
    assert read_solid_mass_balance(section, start) == MASS_BALANCE


@pytest.mark.parametrize("row", ["Created", "Destroyed", "Net"])
def test_read_solid_mass_balance_rejects_missing_row(row: str) -> None:
    """
    Ensure that `read_solid_mass_balance` raises a `ParserError`, located at its first row, without one of its rows.

    @param row The name of the row that is removed
    """
    section = solid_phases_section(*(line for line in MASS_TABLE_LINES if line.split()[:1] != [row]))
    start = next(i for i, line in enumerate(section.lines) if "Mass, grams" in line)
    first = next(i for i in range(start + 1, len(section.lines)) if section.lines[i].strip())
    message = f"failed to find solid mass balance rows: {[row]!r} at line {100 + first + 1}"
    with pytest.raises(ParserError, match=re.escape(message)):
        _ = read_solid_mass_balance(section, start)


## The rows of the solid mass balance in an EQ6 output, as `scripz` writes them (format 1820)
MASS_BALANCE_ROW = re.compile(r"^\s+(Created|Destroyed|Net)\s+(\S+)\s+(\S+)\s*$")


@pytest.mark.parametrize("output", OUTPUTS)
def test_parse_eq6_reads_solid_mass_balance(output: str) -> None:
    """
    Ensure that `parse_eq6` reads the solid mass balance of each step, whichever summary of solid phases it follows.

    @param output The path of the output file, relative to `DATA_DIR`
    """
    for step, lines in step_lines(output):
        rows = {m[1]: (float(m[2]), float(m[3])) for line in lines if (m := MASS_BALANCE_ROW.match(line.rstrip("\n")))}
        balance = step.solid_mass_balance
        assert balance is not None
        assert rows == {
            "Created": pytest.approx((balance.mass_created, balance.volume_created), rel=1e-12),
            "Destroyed": pytest.approx((balance.mass_destroyed, balance.volume_destroyed), rel=1e-12),
            "Net": pytest.approx((balance.mass_change, balance.volume_change), rel=1e-12),
        }
