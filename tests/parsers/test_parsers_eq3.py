"""Test the section-based EQ3 output parser, `eq36.parsers.parsers.parse_eq3`, against the output files on disk."""

from __future__ import annotations

import functools
from dataclasses import replace
from pathlib import Path

import msgspec
import pytest

from eq36.parsers.exceptions import ParserError
from eq36.parsers.parsers import (
    CAPTURE_HEADER_PATTERN,
    EQ3_HEADERS,
    Eq3Data,
    Eq3Output,
    Output,
    Problem,
    ReportedError,
    parse_eq3,
)
from tests.parsers.common import (
    DATA_DIR,
    ERROR_LINES,
    ERROR_MESSAGE,
    problem_lines,
    read_lines,
    split,
)

## The EQ3 output files, relative to `DATA_DIR`.
OUTPUTS = sorted(path.relative_to(DATA_DIR).as_posix() for path in DATA_DIR.rglob("*.3o"))


MULTIPLE_PROBLEMS = {f"{style}/eq3nr/{data}/bo3bufs.3o" for style in ("compact", "menu") for data in ("cmp", "ymp")}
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


@functools.cache
def parse_output(output: str) -> Output[Eq3Output]:
    """
    Parse an EQ3 output with `parse_eq3`, once, so that the tests of each section share the result.

    @param output The path of the output file, relative to `DATA_DIR`

    @return The parsed output
    """
    return parse_eq3(DATA_DIR / output)


def parse_outputs(output: str) -> list[Eq3Output]:
    """
    Parse an output file with `parse_eq3`, asserting that no problem reports an error.

    @param output The path of the output file, relative to `DATA_DIR`

    @return The output of each problem, in order
    """
    parsed = parse_output(output)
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
    parsed = parse_output(output)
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
    output = "compact/eq3nr/ymp/swtst.3o"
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
    encoded = msgspec.msgpack.encode(parse_output(output))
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
    lines = read_lines("compact/eq3nr/ymp/swtst.3o")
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
    parsed = parse_output(output)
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
