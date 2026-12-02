"""Test the problem statement handler of the section-based EQ3 output parser, `eq36.outputs.eq3`."""

from __future__ import annotations

import re

import pytest

from eq36.outputs.eq3 import read_problem_statement
from eq36.outputs.exceptions import ParserError
from eq36.outputs.models import Conditions, ReferenceCurve
from eq36.outputs.sections import Header, Section
from tests.parsers.common import (
    problem_lines,
    read_lines,
)
from tests.parsers.test_parsers_eq3 import SUCCESSFUL_OUTPUTS, parse_outputs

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
