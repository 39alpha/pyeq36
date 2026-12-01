"""Test the section-based EQ6 output parser, `eq36.parsers.parsers.parse_eq6`, against the output files on disk."""

from __future__ import annotations

import msgspec
import pytest

from eq36.parsers.parsers import Eq6Output, Output, ReportedError, parse_eq6
from tests.parsers.test_parsers import XI_PREFIX
from tests.parsers.test_parsers_eq3 import DATA_DIR, problem_lines, read_lines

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
