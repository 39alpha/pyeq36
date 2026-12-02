"""Test the section-based EQ6 output parser, `eq36.parsers.parsers.parse_eq6`, against the output files on disk."""

from __future__ import annotations

import functools
from dataclasses import replace

import msgspec
import pytest

from eq36.parsers.exceptions import ParserError
from eq36.parsers.parsers import (
    EQ6_HEADERS,
    Eq6Data,
    Eq6Output,
    Output,
    Problem,
    ReportedError,
    parse_eq6,
)
from tests.parsers.common import (
    DATA_DIR,
    ERROR_LINES,
    ERROR_MESSAGE,
    XI_PREFIX,
    header_text,
    problem_lines,
    read_lines,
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


def prints(lines: list[str], header: str) -> bool:
    """
    Check whether the lines of a step contain a section.

    @param lines  The lines of the step
    @param header The text of the header of the section

    @return Whether the section is printed
    """
    return any(line.strip() == header_text(header).strip() for line in lines)


def test_eq6_data_matches_eq6_output() -> None:
    """Ensure that the keys of `Eq6Data`, which the handlers return, are the fields of `Eq6Output`."""
    assert set(Eq6Data.__annotations__) == set(Eq6Output.__struct_fields__)


## A small EQ6 output with one problem of several steps, in which to insert errors
SMALL_OUTPUT = "compact/eq6/ymp/dedolo.6o"


@pytest.mark.parametrize(
    ("kind", "filename", "expected"),
    [
        ("lines", None, None),
        ("lines", "given.6o", "given.6o"),
        ("path", None, "PATH"),
        ("path", "given.6o", "given.6o"),
    ],
    ids=["no-filename", "filename", "from-path", "explicit-over-path"],
)
def test_parse_eq6_locates_invalid_data(
    monkeypatch: pytest.MonkeyPatch, kind: str, filename: str | None, expected: str | None
) -> None:
    """
    Ensure that `parse_eq6` raises a `ParserError` at the start of the first step if its data are invalid.

    The handler of the conditions is removed, so that the data lack the required conditions. The file name defaults to
    the path of the file.

    @param monkeypatch The pytest monkeypatch fixture
    @param kind        The kind of source passed to `parse_eq6`, its lines or its path
    @param filename    The file name passed to `parse_eq6`
    @param expected    The expected file name of the error, with `"PATH"` standing for the path of the file
    """
    path = DATA_DIR / SMALL_OUTPUT
    lines = read_lines(SMALL_OUTPUT)
    start = next(i for i, line in enumerate(lines) if line.startswith(XI_PREFIX))
    monkeypatch.setattr("eq36.parsers.parsers.EQ6_HEADERS", [replace(EQ6_HEADERS[0], handler=None), *EQ6_HEADERS[1:]])
    with pytest.raises(ParserError, match="parser produced invalid data while parsing problem 1, step 1") as info:
        _ = parse_eq6(lines if kind == "lines" else path, filename=filename)
    assert isinstance(info.value.__cause__, msgspec.ValidationError)
    assert info.value.filename == (str(path) if expected == "PATH" else expected)
    assert info.value.linenum == start + 1


def test_parse_eq6_reports_errors() -> None:
    """
    Ensure that `parse_eq6` returns the error that EQ6 reports in a step, at its line, in place of the step.

    The error is inserted into the second step, before its first section. The other steps are parsed, and the result
    survives encoding to and decoding from msgpack.
    """
    lines = read_lines(SMALL_OUTPUT)
    second = [i for i, line in enumerate(lines) if line.startswith(XI_PREFIX)][1]
    index = next(i for i in range(second, len(lines)) if "--- " in lines[i])
    lines[index:index] = ["\n", *ERROR_LINES, "\n"]
    parsed = parse_eq6(lines, filename="given.6o")
    [problem] = parsed.problems
    assert problem.steps[1] == ReportedError(msg=ERROR_MESSAGE, filename="given.6o", linenum=index + 2)
    assert all(isinstance(step, Eq6Output) for i, step in enumerate(problem.steps) if i != 1)
    assert msgspec.msgpack.decode(msgspec.msgpack.encode(parsed), type=Output[Eq6Output]) == Output(
        problems=[Problem(steps=problem.steps)]
    )
