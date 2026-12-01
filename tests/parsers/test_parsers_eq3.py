"""Test the section-based EQ3 output parser, `eq36.parsers.parsers.parse_eq3`, against the output files on disk."""

from __future__ import annotations

import re
from dataclasses import dataclass, replace
from pathlib import Path
from typing import TYPE_CHECKING, cast

import msgspec
import pytest

from eq36.parsers.exceptions import ParserError
from eq36.parsers.parsers import (
    CAPTURE_HEADER_PATTERN,
    EQ3_HEADERS,
    Conditions,
    Element,
    Eq3Data,
    Eq3Output,
    Header,
    Output,
    Problem,
    RedoxProperties,
    ReferenceCurve,
    ReportedError,
    Section,
    parse_eq3,
    read_elemental_composition,
    read_elements_table,
    read_eq3_sensible_composition,
    read_numerical_composition,
    read_ph,
    read_problem_statement,
)
from tests.parsers.test_parsers import ERROR_LINES, ERROR_MESSAGE, split

if TYPE_CHECKING:
    from collections.abc import Callable


DATA_DIR = Path(__file__).parent.parent / "data" / "parsers"

## The EQ3 output files, relative to `DATA_DIR`.
OUTPUTS = sorted(path.relative_to(DATA_DIR).as_posix() for path in DATA_DIR.rglob("*.3o"))

MULTIPLE_PROBLEMS = {"eq36/eq3nr/cmp/bo3bufs.3o", "eq36/eq3nr/ymp/bo3bufs.3o"}
"""Files with more than one problem, which `split_sections` does not support."""

## The EQ3 output files in which EQ3NR reports an error, relative to `DATA_DIR`, with the message and line number of
## the error reported by each problem, or `None` for a problem without one
REPORTED_ERRORS: dict[str, list[tuple[str, int] | None]] = {
    "newton-raphson-failure.3o": [
        (
            (
                "(EQ3NR/eq3nr) Hybrid Newton-Raphson iteration failed after 13 iterations because the code detected"
                " that iteration was diverging."
            ),
            360,
        )
    ],
}

## The EQ3 output files in which EQ3NR reports no error, relative to `DATA_DIR`
SUCCESSFUL_OUTPUTS = [output for output in OUTPUTS if output not in REPORTED_ERRORS]

## The EQ3 output files with a single problem and no error, to which `split_sections` applies, relative to `DATA_DIR`
SINGLE_PROBLEM_OUTPUTS = [output for output in SUCCESSFUL_OUTPUTS if output not in MULTIPLE_PROBLEMS]

ALWAYS_PRINTED = {
    "Elemental Composition of the Aqueous Solution",
    "Numerical Composition of the Aqueous Solution",
    "Sensible Composition of the Aqueous Solution",
    "The pH, Eh, pe-, and Ah on various pH scales",
    "Electrical Balance Totals",
    "Distribution of Aqueous Solute Species",
    "Aqueous Redox Reactions",
    "Saturation States of Aqueous Reactions Not Fixed at Equilibrium",
}
"""The keys of the sections of the body that EQ3NR prints regardless of the run options (see `HEADERS`)."""


def read_lines(output: str) -> list[str]:
    """
    Read the lines of an output file.

    @param output The path of the file, relative to `DATA_DIR`

    @return The lines of the file
    """
    with (DATA_DIR / output).open() as handle:
        return handle.readlines()


@pytest.mark.parametrize("output", SINGLE_PROBLEM_OUTPUTS)
def test_split_sections_partitions_output(output: str) -> None:
    """
    Ensure that `split_sections` partitions an EQ3 output into sections at known headers, in order.

    Each section of the body records the text of its header.

    @param output The path of the output file, relative to `DATA_DIR`
    """
    lines = read_lines(output)
    sections = split(lines, EQ3_HEADERS)

    assert sections[0].header is EQ3_HEADERS[0]
    assert sections[-1].header is EQ3_HEADERS[-1]
    assert [line for section in sections for line in section.lines] == lines

    positions = [EQ3_HEADERS.index(section.header) for section in sections]
    assert positions == sorted(positions)

    for section in sections[1:-1]:
        match = CAPTURE_HEADER_PATTERN.match(section.lines[0])
        assert match is not None
        assert section.header_text == match[1].strip()
        assert section.header.match(match[1].strip())


@pytest.mark.parametrize("output", SINGLE_PROBLEM_OUTPUTS)
def test_split_sections_finds_always_printed_sections(output: str) -> None:
    """
    Ensure that `split_sections` finds every section that EQ3NR prints regardless of the run options.

    @param output The path of the output file, relative to `DATA_DIR`
    """
    found = {section.header.key for section in split(read_lines(output), EQ3_HEADERS)}
    assert ALWAYS_PRINTED <= found


@pytest.mark.parametrize("output", SINGLE_PROBLEM_OUTPUTS)
def test_split_sections_finds_problem_summary(output: str) -> None:
    """
    Ensure that the problem summary of an EQ3 output starts at the closing separator and ends with a normal exit.

    @param output The path of the output file, relative to `DATA_DIR`
    """
    summary = split(read_lines(output), EQ3_HEADERS)[-1]
    assert summary.lines[0].startswith(" - - -")
    assert summary.lines[-1].strip() == "Normal exit"


def problem_lines(lines: list[str]) -> list[list[str]]:
    """
    Split the lines of an EQ3 output into its problems independently of the parser.

    Each problem starts at its `Reading problem` line; the lines before the first problem are dropped.

    @param lines The lines of the output

    @return The lines of each problem, in order
    """
    starts = [i for i, line in enumerate(lines) if line.startswith(" Reading problem")]
    return [lines[i:j] for i, j in zip(starts, [*starts[1:], len(lines)], strict=True)]


def parse_outputs(output: str) -> list[Eq3Output]:
    """
    Parse an output file with `parse_eq3`, asserting that no problem reports an error.

    @param output The path of the output file, relative to `DATA_DIR`

    @return The output of each problem, in order
    """
    parsed = parse_eq3(DATA_DIR / output)
    assert all(len(problem.steps) == 1 for problem in parsed.problems)
    outputs = [step for problem in parsed.problems for step in problem.steps if isinstance(step, Eq3Output)]
    assert len(outputs) == len(parsed.problems)
    return outputs


@pytest.mark.parametrize("output", SUCCESSFUL_OUTPUTS)
def test_parse_eq3(output: str) -> None:
    """
    Ensure that `parse_eq3` parses each problem of an EQ3 output into a single step, running each section's handler.

    @param output The path of the output file, relative to `DATA_DIR`
    """
    parsed = parse_eq3(DATA_DIR / output)
    assert len(parsed.problems) == len(problem_lines(read_lines(output)))
    assert all(len(problem.steps) == 1 and isinstance(problem.steps[0], Eq3Output) for problem in parsed.problems)


@pytest.mark.parametrize(
    ("kind", "filename", "expected"),
    [
        ("lines", None, None),
        ("lines", "given.3o", "given.3o"),
        ("path", None, "PATH"),
        ("path", "given.3o", "given.3o"),
    ],
    ids=["no-filename", "filename", "from-path", "explicit-over-path"],
)
def test_parse_eq3_locates_invalid_data(
    monkeypatch: pytest.MonkeyPatch, kind: str, filename: str | None, expected: str | None
) -> None:
    """
    Ensure that `parse_eq3` raises a `ParserError` at the start of the problem if its data are not a valid `Eq3Output`.

    The file name defaults to the path of the file. The handler of the problem statement is removed, so that the data
    lack the required conditions.

    @param monkeypatch The pytest monkeypatch fixture
    @param kind        The kind of source passed to `parse_eq3`, its lines or its path
    @param filename    The file name passed to `parse_eq3`
    @param expected    The expected file name of the error, with `"PATH"` standing for the path of the file
    """
    output = "eq36/eq3nr/ymp/swtst.3o"
    path = DATA_DIR / output
    lines = read_lines(output)
    start = next(i for i, line in enumerate(lines) if line.startswith(" Reading problem"))
    monkeypatch.setattr("eq36.parsers.parsers.EQ3_HEADERS", [replace(EQ3_HEADERS[0], handler=None), *EQ3_HEADERS[1:]])
    with pytest.raises(ParserError, match="parser produced invalid data while parsing problem 1, step 1") as info:
        _ = parse_eq3(lines if kind == "lines" else path, filename=filename)
    assert isinstance(info.value.__cause__, msgspec.ValidationError)
    assert info.value.filename == (str(path) if expected == "PATH" else expected)
    assert info.value.linenum == start + 1


@pytest.mark.parametrize("output", OUTPUTS)
def test_parse_eq3_round_trips_msgpack(output: str) -> None:
    """
    Ensure that the output of `parse_eq3` survives encoding to and decoding from msgpack, including any NaN.

    @param output The path of the output file, relative to `DATA_DIR`
    """
    encoded = msgspec.msgpack.encode(parse_eq3(DATA_DIR / output))
    decoded = msgspec.msgpack.decode(encoded, type=Output[Eq3Output])
    assert msgspec.msgpack.encode(decoded) == encoded


@pytest.mark.parametrize("filename", [None, Path("given.3o")], ids=["no-filename", "path-filename"])
def test_parse_eq3_reports_errors(filename: Path | None) -> None:
    """
    Ensure that `parse_eq3` returns the error that EQ3NR reports for a problem, at its line, in place of its output.

    The error is inserted before the first section of a single-problem output, as EQ3NR writes a failed hybrid
    Newton-Raphson iteration. The result survives encoding to and decoding from msgpack.

    @param filename The file name passed to `parse_eq3`
    """
    lines = read_lines("eq36/eq3nr/ymp/swtst.3o")
    index = next(i for i, line in enumerate(lines) if "Elemental Composition of the Aqueous Solution" in line)
    lines[index:index] = ["\n", *ERROR_LINES, "\n"]
    parsed = parse_eq3(lines, filename=filename)
    error = ReportedError(msg=ERROR_MESSAGE, filename=None if filename is None else str(filename), linenum=index + 2)
    assert parsed == Output(problems=[Problem(steps=[error])])
    assert msgspec.msgpack.decode(msgspec.msgpack.encode(parsed), type=Output[Eq3Output]) == parsed


@pytest.mark.parametrize("output", sorted(REPORTED_ERRORS))
def test_parse_eq3_reads_reported_errors(output: str) -> None:
    """
    Ensure that `parse_eq3` returns the error that EQ3NR reports for each problem that fails, at its line in the file.

    @param output The path of the output file, relative to `DATA_DIR`
    """
    path = DATA_DIR / output
    parsed = parse_eq3(path)
    lines = read_lines(output)
    assert len(parsed.problems) == len(REPORTED_ERRORS[output])
    for problem, expected in zip(parsed.problems, REPORTED_ERRORS[output], strict=True):
        [step] = problem.steps
        if expected is None:
            assert isinstance(step, Eq3Output)
        else:
            msg, linenum = expected
            assert lines[linenum - 1].startswith(" * Error - ")
            assert step == ReportedError(msg=msg, filename=str(path), linenum=linenum)


def test_eq3_data_matches_eq3_output() -> None:
    """Ensure that the keys of `Eq3Data`, which the handlers return, are the fields of `Eq3Output`."""
    assert set(Eq3Data.__annotations__) == set(Eq3Output.__struct_fields__)


## The line of an EQ3 output giving the temperature, in C
TEMPERATURE_LINE = re.compile(r"^ Temperature=\s*(\S+) C$")

## The line of an EQ3 output giving the pressure, in bars
PRESSURE_LINE = re.compile(r"^\s+Pressure=\s*(\S+)\s+bars")

## The line of an EQ3 output giving the data file reference curve pressure, in bars
REFERENCE_CURVE_LINE = re.compile(r"^\s+Data file reference curve pressure=\s*(\S+)\s+bars")


@pytest.mark.parametrize("output", SUCCESSFUL_OUTPUTS)
def test_parse_eq3_reads_temperature_and_pressure(output: str) -> None:
    """
    Ensure that `parse_eq3` reads the conditions that EQ3NR echoes before the body of each problem.

    The expected values are taken from the only `Temperature=` and `Pressure=` lines of each problem, and the reference
    curve is expected only if the problem gives a reference curve pressure.

    @param output The path of the output file, relative to `DATA_DIR`
    """
    parsed = parse_outputs(output)
    problems = problem_lines(read_lines(output))
    assert len(parsed) == len(problems)
    for problem, lines in zip(parsed, problems, strict=True):
        temperatures = [float(m[1]) for line in lines if (m := TEMPERATURE_LINE.match(line))]
        pressures = [float(m[1]) for line in lines if (m := PRESSURE_LINE.match(line))]
        assert len(temperatures) == 1
        assert len(pressures) == 1
        conditions = problem.conditions
        assert conditions.temperature == pytest.approx(temperatures[0])
        assert conditions.pressure == pytest.approx(pressures[0])
        assert (conditions.reference_curve is None) == (not any(REFERENCE_CURVE_LINE.match(line) for line in lines))


def conditions(jpres3: int, *pressure_lines: str) -> list[str]:
    """
    Build the conditions, as `echox` writes them before `Numbers of Phases, Species, and Groups Thereof`.

    @param jpres3         The pressure option
    @param pressure_lines The lines that `echox` writes for the pressure, which depend on `jpres3`

    @return The lines, with a temperature of 25.50 C
    """
    return [
        " The activity coefficients of aqueous species will be\n",
        " calculated using the B-dot equation.\n",
        "\n",
        "\n",
        " Temperature=  25.50 C\n",
        "\n",
        "\n",
        f" jpres3=    {jpres3} (Pressure option switch)\n",
        "\n",
        *pressure_lines,
        "\n",
        "\n",
    ]


@pytest.mark.parametrize(
    ("lines", "expected"),
    [
        (
            conditions(0, "   Pressure=   1.0132     bars (data file reference curve value)\n"),
            Conditions(temperature=25.5, pressure=1.0132, reference_curve=None),
        ),
        (
            conditions(
                1,
                "   Pressure=   1.0132     bars (1.013-bar/steam-saturation curve value)\n",
                "   Data file reference curve pressure=   1.0132     bars\n",
                "   Pressure difference=   0.0000     bars\n",
            ),
            Conditions(
                temperature=25.5,
                pressure=1.0132,
                reference_curve=ReferenceCurve(pressure=1.0132, pressure_difference=0.0),
            ),
        ),
        (
            conditions(
                2,
                "   Pressure=   500.00     bars (specified value)\n",
                "   Data file reference curve pressure=   1.0132     bars\n",
                "   Pressure difference=   498.99     bars\n",
            ),
            Conditions(
                temperature=25.5,
                pressure=500.0,
                reference_curve=ReferenceCurve(pressure=1.0132, pressure_difference=498.99),
            ),
        ),
    ],
    ids=["jpres3=0", "jpres3=1", "jpres3=2"],
)
def test_read_problem_statement(lines: list[str], expected: Conditions) -> None:
    """
    Ensure that `read_problem_statement` reads the conditions from the problem statement for each pressure option.

    The reference curve pressure and the pressure difference are only printed when the pressure is not the reference
    curve value, i.e. when `jpres3` is nonzero. The problem statement continues past the conditions with lines that
    also contain `=`, which must not be read as part of them.

    @param lines    The lines of the problem statement
    @param expected The expected conditions
    """
    section = Section(
        Header(pattern="_problem_statement_"),
        0,
        [*lines, *PROBLEM_STATEMENT_REST],
        header_text="_problem_statement_",
        filename=None,
    )
    output = read_problem_statement(section)
    assert list(output) == ["conditions"]
    assert_conditions_match(output.get("conditions"), expected)


def assert_conditions_match(conditions: Conditions, expected: Conditions) -> None:
    """
    Assert that conditions match the expected conditions, to a relative tolerance of `1e-12`.

    @param conditions The conditions
    @param expected   The expected conditions
    """
    assert type(conditions.temperature) is float
    assert type(conditions.pressure) is float
    assert conditions.temperature == pytest.approx(expected.temperature, rel=1e-12)
    assert conditions.pressure == pytest.approx(expected.pressure, rel=1e-12)
    if expected.reference_curve is None:
        assert conditions.reference_curve is None
    else:
        assert conditions.reference_curve is not None
        assert conditions.reference_curve.pressure == pytest.approx(expected.reference_curve.pressure, rel=1e-12)
        assert conditions.reference_curve.pressure_difference == pytest.approx(
            expected.reference_curve.pressure_difference, rel=1e-12
        )


## The rest of the problem statement after the conditions, abridged: the input options and constraints, ending with an
## iteration
PROBLEM_STATEMENT_REST = [
    "       --- Numbers of Phases, Species, and Groups Thereof---\n",
    "\n",
    "   Chemical Elements             81          81          11\n",
    "\n",
    " iopt(1)=   0 (Used only by EQ6)\n",
    " iopt(2)=   0 (Used only by EQ6)\n",
    "\n",
    "                     --- Original Input Constraints ---\n",
    "\n",
    " Na+                      1.00000E-01     3   Total molality\n",
    "\n",
    " - - BEGIN ITERATIVE CALCULATIONS  - - - - - - - - - - - - - - - - - - - - - - - -\n",
    "\n",
    "   Done. Hybrid Newton-Raphson iteration converged in   8 iterations.\n",
]

## The subsections that may precede the conditions in the problem statement, e.g. the Pitzer tables and the ion exchange
## setup
PROBLEM_STATEMENT_SUBSECTIONS = [
    "               --- Pitzer Interaction Coefficient Sets ---\n",
    *(f" line {i}\n" for i in range(5)),
    "            --- Generic Ion Exchange Phase Setup ---\n",
    "                --- Exchanger 1 ---\n",
    "           --- Site A ---\n",
    *(f" line {i}\n" for i in range(5)),
]


def test_read_problem_statement_after_subsections() -> None:
    """Ensure that `read_problem_statement` reads the conditions when subsections precede them."""
    lines = [
        *PROBLEM_STATEMENT_SUBSECTIONS,
        *conditions(0, "   Pressure=   1.0132     bars (data file reference curve value)\n"),
        *PROBLEM_STATEMENT_REST,
    ]
    section = Section(Header(pattern="_problem_statement_"), 0, lines, header_text="_problem_statement_", filename=None)
    output = read_problem_statement(section)
    assert_conditions_match(
        output.get("conditions"),
        Conditions(temperature=25.5, pressure=1.0132, reference_curve=None),
    )


def test_read_problem_statement_without_conditions() -> None:
    """Ensure that `read_problem_statement` raises a `ParserError`, at the first line, without the conditions."""
    message = "failed to find system conditions: ['pressure', 'temperature'] at line 1"
    with pytest.raises(ParserError, match=re.escape(message)):
        _ = read_problem_statement(
            Section(
                Header(pattern="_problem_statement_"),
                0,
                PROBLEM_STATEMENT_SUBSECTIONS,
                header_text="_problem_statement_",
                filename=None,
            )
        )


@pytest.mark.parametrize(
    ("pressure_lines", "missing"),
    [
        ([], "['pressure']"),
        (
            [
                "   Pressure=   500.00     bars (specified value)\n",
                "   Data file reference curve pressure=   1.0132     bars\n",
            ],
            "['pressure_difference']",
        ),
        (
            [
                "   Pressure=   500.00     bars (specified value)\n",
                "   Pressure difference=   498.99     bars\n",
            ],
            "['reference_curve_pressure']",
        ),
    ],
    ids=["no-pressure", "no-pressure-difference", "no-reference-curve-pressure"],
)
def test_read_problem_statement_rejects_incomplete_conditions(pressure_lines: list[str], missing: str) -> None:
    """
    Ensure that `read_problem_statement` raises a `ParserError`, at the `Temperature` line, for incomplete conditions.

    The reference curve pressure and the pressure difference are printed together or not at all.

    @param pressure_lines The lines of the pressure
    @param missing        The keys of the missing conditions, as printed in the message
    """
    section = Section(
        Header(pattern="_problem_statement_"),
        0,
        [*conditions(2, *pressure_lines), *PROBLEM_STATEMENT_REST],
        header_text="_problem_statement_",
        filename=None,
    )
    with pytest.raises(ParserError, match=re.escape(f"failed to find system conditions: {missing} at line 5")):
        _ = read_problem_statement(section)


def test_read_problem_statement_rejects_temperature_without_value() -> None:
    """Ensure that `read_problem_statement` raises a `ParserError`, at its line, for a `Temperature` without a value."""
    lines = [
        line.replace(" Temperature=  25.50 C", " Temperature not given")
        for line in conditions(0, "   Pressure=   1.0132     bars (data file reference curve value)\n")
    ]
    section = Section(
        Header(pattern="_problem_statement_"),
        0,
        [*lines, *PROBLEM_STATEMENT_REST],
        header_text="_problem_statement_",
        filename=None,
    )
    message = "failed to find system conditions: ['pressure', 'temperature'] at line 5"
    with pytest.raises(ParserError, match=re.escape(message)):
        _ = read_problem_statement(section)


@dataclass(frozen=True)
class Composition:
    """A composition section of an EQ3 output, i.e. elemental, numerical or sensible."""

    ## The key of the composition in the output
    key: str
    ## The text of the section's header
    header: str
    ## The label of the first column of the table
    label: str
    ## The handler of the section
    handler: Callable[[Section[Eq3Data]], Eq3Data]
    ## The names of the rows in the example tables
    names: tuple[str, str, str]


COMPOSITIONS = {
    composition.key: composition
    for composition in [
        Composition(
            "elemental_composition",
            "Elemental Composition of the Aqueous Solution",
            "Element",
            read_elemental_composition,
            ("O", "Cl", "Fe"),
        ),
        Composition(
            "numerical_composition",
            "Numerical Composition of the Aqueous Solution",
            "Species",
            read_numerical_composition,
            ("H2O", "Cl-", "Fe+++"),
        ),
        Composition(
            "sensible_composition",
            "Sensible Composition of the Aqueous Solution",
            "Species",
            read_eq3_sensible_composition,
            ("Al+++", "Cl-", "O2(aq)"),
        ),
    ]
}

## The values in mg/L, mg/kg.sol, molarity and molality of the rows of the example tables
ROW_VALUES = [
    (9.04732e5, 8.63639e5, 5.65479e1, 5.80138e1),
    (0.0, 0.0, 0.0, 0.0),
    (1.14044e4, 1.08864e4, 2.04207e-1, 2.09501e-1),
]

LAYOUTS = ["density", "no-density"]
"""The layouts of a composition table: with all four columns, or without the mg/L and molarity (unknown density)."""


def header_text(text: str) -> str:
    """
    Format a section header as EQ3NR writes it.

    @param text The text of the header

    @return The header line
    """
    return f"           --- {text} ---\n"


def column_header(composition: Composition, layout: str) -> str:
    """
    Format the column header of a composition table, as `prteca`, `prtnca` and `prtsca` write it.

    @param composition The composition
    @param layout      The layout of the table

    @return The column header line
    """
    if layout == "density":
        return f"   {composition.label:<24}mg/L       mg/kg.sol    Molarity     Molality\n"
    return f"   {composition.label:<22}mg/kg.sol    Molality\n"


def rows(composition: Composition, layout: str) -> list[str]:
    """
    Format the rows of an example composition table.

    @param composition The composition
    @param layout      The layout of the table

    @return The row lines
    """
    lines: list[str] = []
    for name, values in zip(composition.names, ROW_VALUES, strict=True):
        columns = values if layout == "density" else (values[1], values[3])
        lines.append(f" {name:<24} " + " ".join(f"{value:.5E}" for value in columns) + "\n")
    return lines


def expected_elements(composition: Composition, layout: str) -> list[Element]:
    """
    Build the elements of an example composition table.

    @param composition The composition
    @param layout      The layout of the table

    @return The elements, with the concentration and molarity `None` if the density is unknown
    """
    density = layout == "density"
    return [
        Element(
            name=name,
            mass_fraction=float(mg_kg),
            molality=float(molality),
            concentration=float(mg_l) if density else None,
            molarity=float(molarity) if density else None,
        )
        for name, (mg_l, mg_kg, molarity, molality) in zip(composition.names, ROW_VALUES, strict=True)
    ]


def composition_section(composition: Composition, *lines: str) -> Section[Eq3Data]:
    """
    Build a composition section, starting at index 100, from the lines after its header.

    @param composition The composition
    @param lines       The lines after the header

    @return The section
    """
    return Section(
        Header(pattern=composition.header),
        100,
        [header_text(composition.header), *lines],
        header_text=composition.header,
        filename=None,
    )


def assert_element_matches(element: Element, expected: Element) -> None:
    """
    Assert that an element matches the expected element, comparing values to a relative tolerance of `1e-12`.

    @param element  The element
    @param expected The expected element
    """
    assert element.name == expected.name
    for field in ("concentration", "mass_fraction", "molarity", "molality"):
        value, expected_value = getattr(element, field), getattr(expected, field)
        if expected_value is None:
            assert value is None, field
        else:
            assert type(value) is float, field
            assert value == pytest.approx(expected_value, rel=1e-12), field


def assert_elements_match(elements: list[Element], expected: list[Element]) -> None:
    """
    Assert that a list of elements matches the expected elements, in order.

    @param elements The elements
    @param expected The expected elements
    """
    assert [element.name for element in elements] == [element.name for element in expected]
    for element, expected_element in zip(elements, expected, strict=True):
        assert_element_matches(element, expected_element)


## The lines between the sensible composition table and the oxygen fugacity
PREAMBLE_LINES = [
    "   The above data have physical significance, but some may be\n",
    "   inconsistent with certain analytical methods or reporting schemes.\n",
    "\n",
]

## The oxygen fugacity, as `prtvpa` writes it (format 1000)
OXYGEN_LINES = [
    "\n",
    "\n",
    "                    Oxygen fugacity= 2.60827E-37 bars\n",
    "                Log oxygen fugacity= -36.584\n",
]

## The oxygen fugacity when it is not defined (format 1010)
UNDEFINED_OXYGEN_LINES = ["\n", "        Oxygen fugacity is not defined.\n"]

## The aqueous properties that `prtvpa` always writes (formats 1020 to 1080, 1100, 1120 and 1140), split around the
## volume, which is only written if the density is known
AQUEOUS_LINES = [
    "\n",
    "                  Activity of water= 0.98698\n",
    "              Log activity of water= -5.69361E-03\n",
    "\n",
    "             Mole fraction of water= 0.98506\n",
    "         Log mole fraction of water= -6.53809E-03\n",
    "\n",
    "      Activity coefficient of water= 1.0019\n",
    "  Log activity coefficient of water= 8.44484E-04\n",
    "\n",
    "                Osmotic coefficient= 0.86430\n",
    " Stoichiometric osmotic coefficient= 0.55727\n",
    "\n",
    "                  Sum of molalities= 0.84197\n",
    "   Sum of stoichiometric molalities= 1.3058\n",
    "\n",
    "                 Ionic strength (I)= 0.92575 molal\n",
    "      Stoichiometric ionic strength= 2.2779 molal\n",
    "\n",
    "                Ionic asymmetry (J)= 7.77526E-02 molal\n",
    "     Stoichiometric ionic asymmetry= -6.21570E-02 molal\n",
    "\n",
    "                       Solvent mass= 1000.0 g\n",
    "                 Solutes (TDS) mass= 74.738 g\n",
    "              Aqueous solution mass= 1074.7 g\n",
]

## The volume, as `prtvpa` writes it if the density is known (format 1110)
VOLUME_LINES = ["\n", "            Aqueous solution volume= 1.0259 L\n"]

## The fractions and the TDS per mass of solution that `prtvpa` always writes (formats 1120 and 1140)
FRACTION_LINES = [
    "\n",
    "                   Solvent fraction= 0.93046 kg.H2O/kg.sol\n",
    "                    Solute fraction= 6.95406E-02 kg.tds/kg.sol\n",
    "\n",
    "      Total dissolved solutes (TDS)= 69541. mg/kg.sol\n",
]

## The properties that `prtvpa` writes after the TDS if the density is known (formats 1210, 1220 and 1240)
DENSITY_LINES = [
    "                                TDS= 72849. mg/L\n",
    "                                TDS= 72.849 g/L\n",
    "\n",
    "                   Solution density= 1.0476 g/mL\n",
    "                   Solution density= 1047.6 g/L\n",
    "\n",
    "                  Molarity/molality= 0.97473 kg.H2O/L\n",
    "                  Molality/molarity= 1.0259 L/kg.H2O\n",
]

## The lines that follow the aqueous properties to the end of the section
TRAILING_LINES = ["\n", "\n"]


def properties_lines(*, oxygen: list[str] = OXYGEN_LINES, density: bool = True) -> list[str]:
    """
    Build the lines that `prtvpa` writes after the sensible composition table.

    @param oxygen  The lines of the oxygen fugacity
    @param density Whether the density is known, so that the volumetric properties are written

    @return The lines
    """
    volume = VOLUME_LINES if density else []
    tds = DENSITY_LINES if density else []
    return [*PREAMBLE_LINES, *oxygen, *AQUEOUS_LINES, *volume, *FRACTION_LINES, *tds, *TRAILING_LINES]


@pytest.mark.parametrize("layout", LAYOUTS)
@pytest.mark.parametrize("key", list(COMPOSITIONS))
def test_read_composition(key: str, layout: str) -> None:
    """
    Ensure that each composition handler reads its table, whether or not the density, and so molarity, is known.

    The mg/L concentration and the molarity are only printed when the density is known, and are otherwise `None`. The
    values are as printed, e.g. the mass fraction is in mg/kg.sol.

    The sensible composition is followed by the oxygen fugacity and aqueous properties, without which it is malformed.

    @param key    The key of the composition
    @param layout The layout of the table
    """
    composition = COMPOSITIONS[key]
    lines = ["\n", column_header(composition, layout), "\n", *rows(composition, layout), "\n"]
    if key == "sensible_composition":
        lines.extend(properties_lines(density=layout == "density"))
    else:
        lines.append(" A note.\n")
    output = cast("dict[str, object]", composition.handler(composition_section(composition, *lines)))
    assert key in output
    assert_elements_match(cast("list[Element]", output[key]), expected_elements(composition, layout))


@pytest.mark.parametrize("key", list(COMPOSITIONS))
def test_read_composition_without_table(key: str) -> None:
    """
    Ensure that each composition handler raises a `ParserError`, located at the section's first line, without a table.

    @param key The key of the composition
    """
    composition = COMPOSITIONS[key]
    with pytest.raises(ParserError, match=re.escape("no elements table data found at line 101")):
        _ = composition.handler(composition_section(composition, "\n", " Some other text.\n", "\n"))


def malformed_table(case: str, composition: Composition) -> tuple[str, ...]:
    """
    Build the lines after the header of a composition section with a malformed table.

    @param case        The kind of malformation
    @param composition The composition

    @return The lines
    """
    columns = column_header(composition, "density")
    table_rows = rows(composition, "density")
    return {
        "no-rows": ("\n", columns, "\n"),
        "ends-at-header": ("\n", columns),
        "empty-table": ("\n", columns, "\n", "\n"),
        "text-after-header": ("\n", columns, "\n", " Some other text.\n", *table_rows),
        "unknown-columns": ("\n", f"   {composition.label}  mg/L  mg/kg.sol  Molality\n", "\n", *table_rows),
    }[case]


@pytest.mark.parametrize(
    ("case", "message"),
    [
        ("no-rows", "no table entries found at line 101"),
        ("ends-at-header", "no table entries found at line 101"),
        ("empty-table", "no table entries found at line 101"),
        ("text-after-header", "expected 4 columns, got 2 at line 105"),
        ("unknown-columns", "unexpected elements table width at line 103"),
    ],
)
@pytest.mark.parametrize("key", list(COMPOSITIONS))
def test_read_composition_rejects_malformed_tables(key: str, case: str, message: str) -> None:
    """
    Ensure that each composition handler raises a `ParserError`, located by file line, for a malformed table.

    A table without rows is reported at the section's first line, and a row or column header at its own line.

    @param key     The key of the composition
    @param case    The kind of malformation, see `malformed_table`
    @param message The expected error message, for a section whose header is at index 100
    """
    composition = COMPOSITIONS[key]
    with pytest.raises(ParserError, match=re.escape(message)):
        _ = composition.handler(composition_section(composition, *malformed_table(case, composition)))


@pytest.mark.parametrize("blanks", [0, 1, 3], ids=["no-blank-line", "one-blank-line", "three-blank-lines"])
@pytest.mark.parametrize("key", list(COMPOSITIONS))
def test_read_composition_skips_blank_lines_after_header(key: str, blanks: int) -> None:
    """
    Ensure that each composition handler reads every row, whatever the number of blank lines after the column header.

    @param key    The key of the composition
    @param blanks The number of blank lines between the column header and the first row
    """
    composition = COMPOSITIONS[key]
    lines = ["\n", column_header(composition, "density"), *["\n"] * blanks, *rows(composition, "density"), "\n"]
    if key == "sensible_composition":
        lines.extend(properties_lines())
    output = cast("dict[str, object]", composition.handler(composition_section(composition, *lines)))
    assert_elements_match(cast("list[Element]", output[key]), expected_elements(composition, "density"))


def test_read_elements_table_within_bounds() -> None:
    """
    Ensure that `read_elements_table` reads the table between `start` and `stop`, and returns where the table ends.

    The search for the column header starts at `start`, and the table ends at `stop` or its first blank line.
    """
    composition = COMPOSITIONS["elemental_composition"]
    table = ["\n", column_header(composition, "density"), "\n", *rows(composition, "density"), "\n"]
    section = composition_section(composition, *table, *table)
    end, elements = read_elements_table(section, start=len(table) + 1, stop=len(table) + 6)
    assert end == len(table) + 6
    assert_elements_match(elements, expected_elements(composition, "density")[:2])


def test_read_elements_table_rejects_header_past_stop() -> None:
    """Ensure that `read_elements_table` does not find a column header at or after `stop`."""
    composition = COMPOSITIONS["elemental_composition"]
    section = composition_section(
        composition, "\n", column_header(composition, "density"), "\n", *rows(composition, "density")
    )
    with pytest.raises(ParserError, match=re.escape("no elements table data found at line 101")):
        _ = read_elements_table(section, stop=2)


def read_composition_table(lines: list[str], composition: Composition) -> list[Element]:
    """
    Read a composition table of an EQ3 or EQ6 output independently of the parser.

    @param lines       The lines of the output
    @param composition The composition

    @return The elements, with the concentration and molarity `None` if they are not printed
    """
    start = next(i for i, line in enumerate(lines) if line.strip() == header_text(composition.header).strip())
    columns = lines[start + 2].split()[1:]
    elements: list[Element] = []
    for line in lines[start + 4 :]:
        if not line.strip():
            break
        fields = line.split()
        name, values = fields[: -len(columns)], fields[-len(columns) :]
        row = {column: float(value) for column, value in zip(columns, values, strict=True)}
        elements.append(
            Element(
                name=" ".join(name),
                mass_fraction=row["mg/kg.sol"],
                molality=row["Molality"],
                concentration=row.get("mg/L"),
                molarity=row.get("Molarity"),
            )
        )
    return elements


@pytest.mark.parametrize("key", list(COMPOSITIONS))
@pytest.mark.parametrize("output", SUCCESSFUL_OUTPUTS)
def test_parse_eq3_reads_compositions(output: str, key: str) -> None:
    """
    Ensure that `parse_eq3` reads the elemental, numerical and sensible compositions of an EQ3 output.

    @param output The path of the output file, relative to `DATA_DIR`
    @param key    The key of the composition
    """
    for parsed, lines in zip(parse_outputs(output), problem_lines(read_lines(output)), strict=True):
        expected = read_composition_table(lines, COMPOSITIONS[key])
        assert_elements_match(getattr(parsed, key), expected)


## The scales printed in every pH table, with their values with and without redox
PH_SCALES = {
    "NBS pH scale": (8.2233, 0.7325, 12.382, 16.8926),
    "Mesmer pH (pmH) scale": (8.1185, 0.7387, 12.487, 17.0356),
}

## The scale of the activity coefficient model, printed first unless it is the NBS or Mesmer scale
MODEL_SCALE = ("Pitzer pH scale", (8.2526, 0.7307, 12.353, 16.8526))


def ph_row(scale: str, values: tuple[float, float, float, float], *, redox: bool) -> str:
    """
    Format a row of the pH table, as `prpheh` writes it.

    @param scale  The name of the pH scale
    @param values The pH, Eh (volts), pe- and Ah (kcal)
    @param redox  Whether redox is defined, in which case the Eh, pe- and Ah are printed

    @return The row line
    """
    ph, eh, pe, ah = values
    if redox:
        return f" {scale:<24}  {ph:8.4f}   {eh:8.4f}    {pe:11.4E}  {ah:10.4f}\n"
    return f"      {scale:<24}   {ph:11.4f}\n"


def ph_section(
    *,
    redox: bool = True,
    model_scale: bool = False,
    pch: float | None = 8.1238,
    phcl: float | None = 8.6615,
    rows: bool = True,
) -> Section[Eq3Data]:
    """
    Build a pH section, starting at index 100, as `prpheh` writes it.

    @param redox       Whether redox is defined, which selects the header, the columns and the number of values
    @param model_scale Whether to print the row of the model's pH scale before the NBS and Mesmer rows
    @param pch         The pcH, or `None` if the density is unknown and so it is not printed
    @param phcl        The pHCl, or `None` if it is undefined because no Cl- is present
    @param rows        Whether to print the rows of the table

    @return The section
    """
    if redox:
        header = "The pH, Eh, pe-, and Ah on various pH scales"
        columns = "                               pH     Eh, volts        pe-       Ah, kcal\n"
    else:
        header = "The pH on various pH scales"
        columns = "                                        pH\n"
    scales = [MODEL_SCALE] if model_scale else []
    scales.extend(PH_SCALES.items())
    table = [ph_row(scale, values, redox=redox) for scale, values in scales] if rows else []
    lines = [header_text(header), "\n", columns, "\n", *table, "\n", "\n"]
    if pch is not None:
        lines.append(f"      pcH= {pch:11.4f}\n")
    if phcl is None:
        lines.append("     The pHCl is undefined because no Cl- is present.\n")
    else:
        lines.append(f"     pHCl= {phcl:11.4f}\n")
    lines += [
        "\n",
        "\n",
        "   The single ion activities and activity coefficients listed below\n",
        "   are consistent with the NBS pH scale.\n",
        "\n",
        "      pcH=      9.9999\n",
    ]
    return Section(Header(pattern=header), 100, lines, header_text=header, filename=None)


def assert_redox_properties_match(properties: RedoxProperties, expected: RedoxProperties) -> None:
    """
    Assert that redox properties match the expected properties, comparing values to a relative tolerance of `1e-12`.

    @param properties The redox properties
    @param expected   The expected redox properties
    """
    assert properties.scale == expected.scale
    for field in ("ph", "Eh", "pe", "Ah"):
        value, expected_value = getattr(properties, field), getattr(expected, field)
        if expected_value is None:
            assert value is None, field
        else:
            assert type(value) is float, field
            assert value == pytest.approx(expected_value, rel=1e-12), field


def expected_redox_properties(*, redox: bool, model_scale: bool) -> list[RedoxProperties]:
    """
    Build the redox properties of a pH section built by `ph_section`.

    @param redox       Whether redox is defined
    @param model_scale Whether the row of the model's pH scale is printed

    @return The redox properties, in the order printed
    """
    scales = [MODEL_SCALE] if model_scale else []
    scales.extend(PH_SCALES.items())
    return [
        RedoxProperties(
            scale=scale,
            ph=float(ph),
            Eh=float(eh) if redox else None,
            pe=float(pe) if redox else None,
            Ah=float(ah) if redox else None,
        )
        for scale, (ph, eh, pe, ah) in scales
    ]


def assert_redox_properties_list_match(properties: list[RedoxProperties], expected: list[RedoxProperties]) -> None:
    """
    Assert that a list of redox properties matches the expected list, in order.

    @param properties The redox properties
    @param expected   The expected redox properties
    """
    assert [entry.scale for entry in properties] == [entry.scale for entry in expected]
    for entry, expected_entry in zip(properties, expected, strict=True):
        assert_redox_properties_match(entry, expected_entry)


@pytest.mark.parametrize("model_scale", [False, True], ids=["nbs-or-mesmer", "model-scale"])
@pytest.mark.parametrize("redox", [True, False], ids=["redox", "no-redox"])
def test_read_ph(redox: bool, model_scale: bool) -> None:
    """
    Ensure that `read_ph` reads the pH, and the Eh, pe- and Ah if redox is defined, on each scale printed.

    The NBS and Mesmer scales are always printed. The model's scale is printed first unless it is one of them. Without
    redox, the Eh, pe- and Ah are `None`.

    @param redox       Whether redox is defined
    @param model_scale Whether the row of the model's pH scale is printed
    """
    output = cast("dict[str, object]", read_ph(ph_section(redox=redox, model_scale=model_scale)))
    properties = cast("list[RedoxProperties]", output["redox_properties"])
    assert_redox_properties_list_match(properties, expected_redox_properties(redox=redox, model_scale=model_scale))


@pytest.mark.parametrize(
    ("pch", "phcl"),
    [(8.1238, 8.6615), (8.1238, None), (None, 8.6615), (None, None)],
    ids=["both", "phcl-undefined", "density-unknown", "neither"],
)
def test_read_ph_reads_pch_and_phcl(pch: float | None, phcl: float | None) -> None:
    """
    Ensure that `read_ph` reads the pcH and pHCl after the table, and nothing after them.

    The pcH is only printed if the density is known, and the pHCl is replaced by a sentence if no Cl- is present. Both
    are always in the output, and are `None` if they are not printed. A `pcH=` line after the closing sentence is not
    read.

    @param pch  The pcH, or `None` if it is not printed
    @param phcl The pHCl, or `None` if it is undefined
    """
    output = cast("dict[str, object]", read_ph(ph_section(pch=pch, phcl=phcl)))
    assert_ph_extras_match(output, {"pch": pch, "phcl": phcl})


def assert_ph_extras_match(output: dict[str, object], expected: dict[str, float | None]) -> None:
    """
    Assert that an output has the expected pcH and pHCl, each `None` or a `float` close to the expected value.

    @param output   The output
    @param expected The expected pcH and pHCl, by key
    """
    for key in ("pch", "phcl"):
        assert key in output, key
        value, expected_value = output[key], expected[key]
        if expected_value is None:
            assert value is None, key
        else:
            assert type(value) is float, key
            assert value == pytest.approx(expected_value), key


def test_read_ph_rejects_empty_table() -> None:
    """
    Ensure that `read_ph` raises a `ParserError` if the table has no rows.

    The first line after the column header, here the `pcH=` line, is read as a row, and rejected at its line.
    """
    with pytest.raises(ParserError, match=re.escape("expected 4 columns, got 1 at line 107")):
        _ = read_ph(ph_section(rows=False))


@pytest.mark.parametrize(
    ("length", "message"),
    [(1, "no redox properties found"), (3, "no table entries found"), (4, "no table entries found")],
    ids=["header-only", "ends-at-column-header", "ends-after-column-header"],
)
def test_read_ph_rejects_truncated_section(length: int, message: str) -> None:
    """
    Ensure that `read_ph` raises a `ParserError`, located at the section's header, if the section ends before the table.

    Without a column header, `read_ph` reports that there are no redox properties, and with one, that the table is
    empty.

    @param length  The number of lines of the section that are kept
    @param message The expected error message, without its location
    """
    section = ph_section()
    truncated = replace(section, lines=section.lines[:length])
    with pytest.raises(ParserError, match=re.escape(f"{message} at line 101")):
        _ = read_ph(truncated)


def test_read_ph_of_section_ending_after_first_row() -> None:
    """Ensure that `read_ph` reads the table of a section that ends right after its first row."""
    section = ph_section()
    truncated = replace(section, lines=section.lines[:5])
    output = cast("dict[str, object]", read_ph(truncated))
    assert [entry.scale for entry in cast("list[RedoxProperties]", output["redox_properties"])] == ["NBS pH scale"]


def read_ph_table(lines: list[str]) -> tuple[list[RedoxProperties], dict[str, float]]:
    """
    Read the pH table, pcH and pHCl of an EQ3 output independently of the parser.

    @param lines The lines of the output

    @return The redox properties, in the order printed, and the pcH and pHCl, by key, if they are printed
    """
    start = next(i for i, line in enumerate(lines) if "on various pH scales" in line)
    redox = "Eh" in lines[start]
    count = 4 if redox else 1
    properties: list[RedoxProperties] = []
    i = start + 4
    while lines[i].strip():
        fields = lines[i].split()
        scale, values = " ".join(fields[:-count]), [float(value) for value in fields[-count:]]
        properties.append(
            RedoxProperties(
                scale=scale,
                ph=values[0],
                Eh=values[1] if redox else None,
                pe=values[2] if redox else None,
                Ah=values[3] if redox else None,
            )
        )
        i += 1
    extra: dict[str, float] = {}
    while not lines[i].strip() or "=" in lines[i]:
        if "=" in lines[i]:
            key, value = lines[i].split("=")
            extra[key.strip()] = float(value)
        i += 1
    return properties, extra


@pytest.mark.parametrize("output", SUCCESSFUL_OUTPUTS)
def test_parse_eq3_reads_ph(output: str) -> None:
    """
    Ensure that `parse_eq3` reads the pH table, pcH and pHCl of an EQ3 output, with `None` for those not printed.

    @param output The path of the output file, relative to `DATA_DIR`
    """
    for parsed, lines in zip(parse_outputs(output), problem_lines(read_lines(output)), strict=True):
        expected_properties, expected_extra = read_ph_table(lines)
        assert_redox_properties_list_match(parsed.redox_properties, expected_properties)
        assert_ph_extras_match(
            {"pch": parsed.pch, "phcl": parsed.phcl},
            {"pch": expected_extra.get("pcH"), "phcl": expected_extra.get("pHCl")},
        )
