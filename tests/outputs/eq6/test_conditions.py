"""Test the conditions handler of the section-based EQ6 output parser, `eq36.outputs.eq6`."""

from __future__ import annotations

import re

import msgspec
import pytest

from eq36.outputs.eq6 import Eq6Data, read_eq6_conditions
from eq36.outputs.exceptions import ParserError
from eq36.outputs.models import Eq6Conditions, Timepoint
from eq36.outputs.sections import Header, Section
from tests.outputs.helpers import (
    FORTRAN_EXPONENT,
    read_lines,
)
from tests.outputs.test_eq6 import OUTPUTS, step_lines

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
    header: Header[Eq6Data] = Header(pattern="_problem_statement_")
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


def read_conditions_table(lines: list[str]) -> dict[str, float]:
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
        expected = read_conditions_table(head)
        conditions = step.conditions
        assert (conditions.time is not None) == kinetic
        got = {"xi": conditions.xi, "log_xi": conditions.log_xi}
        got |= {"temperature": conditions.temperature, "pressure": conditions.pressure}
        if conditions.time is not None:
            got |= msgspec.structs.asdict(conditions.time)
        assert got == {key: pytest.approx(value, rel=1e-12) for key, value in expected.items()}
