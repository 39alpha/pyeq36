"""Test the splitting of an output file into problems, steps and sections, and their parsing, `eq36.outputs.parse`."""

from __future__ import annotations

import re
import string
from pathlib import Path
from typing import TYPE_CHECKING

import msgspec
import pytest
from hypothesis import given
from hypothesis import strategies as st

from eq36.outputs.exceptions import ParserError
from eq36.outputs.models import Output, Problem, ReportedError
from eq36.outputs.parse import FileChunk, _location, parse, parse_step, split_sections
from eq36.outputs.sections import Header, Section
from tests.outputs.helpers import (
    ERROR_LINES,
    ERROR_MESSAGE,
    LINES,
    SEPARATOR,
    XI_PREFIX,
    SourceKind,
    document,
    header_text,
    source,
    split,
)

if TYPE_CHECKING:
    from collections.abc import Callable

    from eq36.outputs.eq3 import Eq3Data


## Lines that are neither headers, separators, nor the lines that start a problem or a step.
FILLER = (
    st.text(alphabet=string.ascii_letters + string.digits + " .=()", max_size=40)
    .filter(lambda s: not s.startswith((" Reading problem", XI_PREFIX)))
    .map(lambda s: s + "\n")
)


def headers(*names: str, containers: tuple[str, ...] = ()) -> list[Header[Eq3Data]]:
    """
    Build a header list, with the `_problem_statement_` and `_problem_summary_` headers, for the given section names.

    @param names      The names of the sections, in order
    @param containers The names of the sections that may contain unknown subheaders

    @return The headers
    """
    return [
        Header(pattern="_problem_statement_"),
        *(Header(pattern=name, is_container=name in containers) for name in names),
        Header(pattern="_problem_summary_"),
    ]


def section_summary(sections: list[Section[Eq3Data]]) -> list[tuple[str, int, int]]:
    """
    Summarize sections by their key, start and number of lines.

    @param sections The sections

    @return The `(key, start, length)` of each section
    """
    return [(s.header.key, s.start, len(s.lines)) for s in sections]


def test_split_sections() -> None:
    """Ensure that `split_sections` splits a file at known headers and its closing separator."""
    lines = document(
        (None, ["title\n", "\n"]),
        ("A", ["a\n"]),
        ("B", ["b\n", "b\n"]),
        summary=("\n", " Normal exit\n"),
    )
    sections = split(lines, headers("A", "B"))
    assert section_summary(sections) == [
        ("_problem_statement_", 0, 2),
        ("A", 2, 2),
        ("B", 4, 3),
        ("_problem_summary_", 7, 3),
    ]
    assert sections[-1].lines[0] == SEPARATOR
    assert [line for s in sections for line in s.lines] == lines


def test_split_sections_skips_absent_headers() -> None:
    """Ensure that `split_sections` allows known headers to be absent."""
    lines = document((None, []), ("A", []), ("C", []))
    assert [s.header.key for s in split(lines, headers("A", "B", "C"))] == [
        "_problem_statement_",
        "A",
        "C",
        "_problem_summary_",
    ]


def test_split_sections_matches_headers_without_spaces() -> None:
    """Ensure that `split_sections` recognizes headers without spaces inside the dashes."""
    lines = ["--- A---\n", "a\n", SEPARATOR, " Normal exit\n"]
    assert [s.header.key for s in split(lines, headers("A"))] == [
        "_problem_statement_",
        "A",
        "_problem_summary_",
    ]


def test_split_sections_absorbs_subheaders_of_containers() -> None:
    """Ensure that `split_sections` keeps unknown headers inside a container section."""
    lines = document((None, []), ("A", ["a\n"]), ("biotite-ss", ["x\n"]), ("garnet-ss", ["y\n"]), ("B", []))
    sections = split(lines, headers("A", "B", containers=("A",)))
    assert section_summary(sections)[:3] == [("_problem_statement_", 0, 0), ("A", 0, 6), ("B", 6, 1)]


def test_split_sections_splits_problem_summary_at_last_separator() -> None:
    """Ensure that `split_sections` starts the problem summary at the last separator in the final section."""
    lines = document((None, []), ("A", ["a\n", SEPARATOR, "subtotal\n"]))
    sections = split(lines, headers("A"))
    assert section_summary(sections) == [("_problem_statement_", 0, 0), ("A", 0, 4), ("_problem_summary_", 4, 2)]


def test_split_sections_records_header_text() -> None:
    """
    Ensure that `split_sections` records the text of each section's header, stripped of its dashes and spaces.

    The text is the whole header, not a group captured by its pattern. The problem statement and summary, which have no
    header line, take their pattern as their text, and a container keeps its own text after absorbing subheaders.
    """
    lines = document(
        (None, ["title\n"]),
        ("A", ["a\n"]),
        ("biotite-ss", ["x\n"]),
        ("Balancing on Na+", ["b\n"]),
    )
    lines.insert(4, "--- C---\n")
    header_list = [
        Header(pattern="_problem_statement_"),
        Header(pattern="A", is_container=True),
        Header(pattern="C"),
        Header(pattern=re.compile(r"Balancing on (.*)")),
        Header(pattern="_problem_summary_"),
    ]
    sections = split(lines, header_list)
    assert [(s.header.key, s.header_text) for s in sections] == [
        ("_problem_statement_", "_problem_statement_"),
        ("A", "A"),
        ("C", "C"),
        ("Balancing on (.*)", "Balancing on Na+"),
        ("_problem_summary_", "_problem_summary_"),
    ]


@pytest.mark.parametrize(
    ("lines", "message"),
    [
        (document((None, []), ("X", [])), "unexpected header 'X' at line 1"),
        (document((None, []), ("A", []), ("X", [])), "unexpected header 'X' at line 2"),
        (document((None, []), ("B", []), ("A", [])), "unexpected header 'A' at line 2"),
        (document((None, []), ("A", []), ("A", [])), "unexpected header 'A' at line 2"),
    ],
    ids=["unknown-in-problem-statement", "unknown-in-section", "out-of-order", "repeated"],
)
def test_split_sections_rejects_unexpected_headers(lines: list[str], message: str) -> None:
    """
    Ensure that `split_sections` raises a `ParserError` for unknown, out-of-order or repeated headers.

    @param lines   The lines of the file
    @param message The expected error message
    """
    with pytest.raises(ParserError, match=re.escape(message)):
        _ = split_sections(lines, headers("A", "B"))


@pytest.mark.parametrize(
    ("lines", "message"),
    [
        ([], 'the final section must be a "_problem_summary_", found "_problem_statement_"'),
        ([header_text("A"), "a\n", " Normal exit\n"], 'the final section must be a "_problem_summary_", found "A"'),
    ],
    ids=["empty", "no-separator"],
)
def test_split_sections_requires_problem_summary(lines: list[str], message: str) -> None:
    """
    Ensure that `split_sections` raises a `ParserError` if the file has no closing separator.

    @param lines   The lines of the file
    @param message The expected error message
    """
    with pytest.raises(ParserError, match=re.escape(message)):
        _ = split_sections(lines, headers("A"))


@pytest.mark.parametrize("filename", [None, "given.3o", Path("given.3o")], ids=["none", "str", "path"])
def test_split_sections_records_filename(filename: str | Path | None) -> None:
    """
    Ensure that `split_sections` records the file name, as given, on every section.

    @param filename The file name passed to `split_sections`
    """
    lines = document((None, ["title\n"]), ("A", ["a\n"]), summary=(" Normal exit\n",))
    sections = split(lines, headers("A"), filename=filename)
    assert [section.filename for section in sections] == [filename] * len(sections)


@pytest.mark.parametrize(
    ("lines", "header_list"),
    [
        (document((None, []), ("X", [])), headers("A")),
        ([], headers("A")),
        ([], headers("A")[1:]),
    ],
    ids=["unexpected-header", "no-problem-summary", "no-problem-statement-header"],
)
def test_split_sections_locates_errors_in_file(lines: list[str], header_list: list[Header[Eq3Data]]) -> None:
    """
    Ensure that the `ParserError`s raised by `split_sections` carry the file name.

    @param lines       The lines of the file
    @param header_list The headers
    """
    with pytest.raises(ParserError) as info:
        _ = split_sections(lines, header_list, filename="given.3o")
    assert info.value.filename == "given.3o"


@pytest.mark.parametrize(
    ("header_list", "message"),
    [
        ([], "headers must have _problem_statement_ and _problem_summary_ headers"),
        (headers("A")[1:], 'the first header of the headers list must be a "_problem_statement_"'),
        (headers("A")[:-1], 'the last header of the headers list must be a "_problem_summary_"'),
    ],
    ids=["empty", "no-problem-statement", "no-problem-summary"],
)
def test_split_sections_requires_problem_statement_and_problem_summary_headers(
    header_list: list[Header[Eq3Data]], message: str
) -> None:
    """
    Ensure that `split_sections` raises a `ParserError` unless the headers run from statement to summary.

    @param header_list The headers
    @param message     The expected error message
    """
    with pytest.raises(ParserError, match=re.escape(message)):
        _ = split_sections(document((None, [])), header_list)


NAMES = ["A", "B", "C", "D", "E"]


@st.composite
def documents(draw: st.DrawFn) -> tuple[list[str], list[str], list[int]]:
    """
    Generate an output file from a random subset of the sections `NAMES`, with containers holding subheaders.

    `B` and `D` are containers.

    @param draw The Hypothesis draw function

    @return The lines of the file, the names of its sections, and the line at which each section starts
    """
    names = [name for name in NAMES if draw(st.booleans())]
    lines = draw(st.lists(FILLER, max_size=5))
    starts = [0]
    for name in names:
        starts.append(len(lines))
        lines.append(header_text(name))
        lines.extend(draw(st.lists(FILLER, max_size=5)))
        if name in {"B", "D"}:
            for subheader in draw(st.lists(st.sampled_from(["biotite-ss", "Exchanger 1", "Site A"]), max_size=3)):
                lines.append(header_text(subheader))
                lines.extend(draw(st.lists(FILLER, max_size=3)))
    starts.append(len(lines))
    lines.append(SEPARATOR)
    lines.extend(draw(st.lists(FILLER, max_size=5)))
    return lines, ["_problem_statement_", *names, "_problem_summary_"], starts


@given(documents())
def test_split_sections_partitions_file(case: tuple[list[str], list[str], list[int]]) -> None:
    """
    Ensure that `split_sections` partitions a file into consecutive sections, one per header in the file.

    @param case The lines of the file, the names of its sections, and the line at which each section starts
    """
    lines, names, starts = case
    sections = split(lines, headers(*NAMES, containers=("B", "D")))
    assert [s.header.key for s in sections] == names
    assert [s.start for s in sections] == starts
    assert [line for s in sections for line in s.lines] == lines
    for section in sections[1:-1]:
        assert section.lines[0] == header_text(section.header.key)


def handler_returning(output: Eq3Data) -> Callable[[Section[Eq3Data]], Eq3Data]:
    """
    Build a handler that returns a fixed output.

    @param output The output

    @return The handler
    """
    return lambda _: output


def handler_raising(error: Exception) -> Callable[[Section[Eq3Data]], Eq3Data]:
    """
    Build a handler that raises an error.

    @param error The error to raise

    @return The handler
    """

    def handler(_: Section[Eq3Data]) -> Eq3Data:
        raise error

    return handler


def parse_headers(a: Callable[[Section[Eq3Data]], Eq3Data] | None = None) -> list[Header[Eq3Data]]:
    """
    Build headers for the file `LINES`, with handlers for the problem statement and `B`, and optionally for `A`.

    @param a The handler for section `A`

    @return The headers
    """
    return [
        Header(pattern="_problem_statement_", handler=handler_returning({"pch": 25.0})),
        Header(pattern="A", handler=a),
        Header(pattern="B", handler=handler_returning({"phcl": 1.0})),
        Header(pattern="C", handler=handler_returning({})),
        Header(pattern="_problem_summary_"),
    ]


class StepOutput(msgspec.Struct, frozen=True, kw_only=True, tag=True):
    """The output of a step of the files in these tests, built from the outputs of the handlers of `parse_headers`."""

    ## The pcH
    pch: float | None = None
    ## The pHCl
    phcl: float | None = None


def single_step(*steps: StepOutput | ReportedError) -> Output[StepOutput]:
    """
    Build the output of a file whose problems each have a single step.

    @param steps The step of each problem, in order

    @return The output
    """
    return Output(problems=[Problem(steps=[step]) for step in steps])


@pytest.mark.parametrize("kind", ["lines", "stream", "str", "path"])
def test_parse_merges_handler_outputs(tmp_path: Path, kind: SourceKind) -> None:
    """
    Ensure that `parse` reads a file from any source and merges the outputs of the sections' handlers.

    A file without a `Reading problem` line is read as a single problem.

    @param tmp_path The pytest temporary directory
    @param kind     The kind of source
    """
    output = parse(source(kind, tmp_path / "problem.3o"), parse_headers(), StepOutput)
    assert output == single_step(StepOutput(pch=25.0, phcl=1.0))


@pytest.mark.parametrize("filename", [None, "given.3o"], ids=["no-filename", "explicit-filename"])
def test_parse_rejects_missing_file(tmp_path: Path, filename: str | None) -> None:
    """
    Ensure that `parse` raises a `ParserError`, caused by a `FileNotFoundError`, if the file does not exist.

    The error reports the path of the file that could not be opened, even if a file name is given.

    @param tmp_path The pytest temporary directory
    @param filename The file name passed to `parse`
    """
    path = tmp_path / "missing.3o"
    with pytest.raises(ParserError, match="failed to open") as info:
        _ = parse(path, parse_headers(), StepOutput, filename=filename)
    assert isinstance(info.value.__cause__, FileNotFoundError)
    assert info.value.filename == str(path)


@pytest.mark.parametrize(
    "error", [IndexError("list index out of range"), ValueError("bad value")], ids=["index", "value"]
)
@pytest.mark.parametrize(
    ("kind", "filename", "expected"),
    [
        ("lines", None, None),
        ("lines", "given.3o", "given.3o"),
        ("lines", Path("given.3o"), "given.3o"),
        ("path", None, "PATH"),
        ("str", "given.3o", "given.3o"),
    ],
    ids=["no-filename", "str-filename", "path-filename", "from-path", "explicit-over-path"],
)
def test_parse_locates_handler_errors(
    tmp_path: Path,
    error: Exception,
    kind: SourceKind,
    filename: str | Path | None,
    expected: str | None,
) -> None:
    """
    Ensure that `parse` wraps an `IndexError` or `ValueError` from a handler in a `ParserError` with its location.

    The location is the line of the section's header, numbered from 1, and the file name, which defaults to the path of
    the file.

    @param tmp_path The pytest temporary directory
    @param error    The error raised by the handler
    @param kind     The kind of source
    @param filename The file name passed to `parse`
    @param expected The expected file name of the error, with `"PATH"` standing for the path of the file
    """
    path = tmp_path / "problem.3o"
    with pytest.raises(ParserError, match=re.escape("failed to parse problem 1, step 1, section 'A'")) as info:
        _ = parse(source(kind, path), parse_headers(a=handler_raising(error)), StepOutput, filename=filename)
    assert info.value.linenum == LINES.index(header_text("A")) + 1
    assert info.value.filename == (str(path) if expected == "PATH" else expected)
    assert info.value.__cause__ is error


def test_parse_step_locates_handler_errors_without_problem_or_step() -> None:
    """
    Ensure that `parse_step` wraps an error from a handler in a `ParserError` naming only the section.

    Without a problem or step number, the message names neither, but the error still carries the file and line number.
    """
    error = ValueError("bad value")
    step = FileChunk(0, LINES, "given.3o")
    with pytest.raises(ParserError, match=re.escape("failed to parse section 'A' at given.3o:")) as info:
        _ = parse_step(step, parse_headers(a=handler_raising(error)), StepOutput)
    assert info.value.linenum == LINES.index(header_text("A")) + 1
    assert info.value.__cause__ is error


@pytest.mark.parametrize(
    ("kind", "filename", "expected"),
    [
        ("lines", None, None),
        ("lines", "given.3o", "given.3o"),
        ("lines", Path("given.3o"), Path("given.3o")),
        ("path", None, "PATH"),
        ("str", "given.3o", "given.3o"),
    ],
    ids=["no-filename", "str-filename", "path-filename", "from-path", "explicit-over-path"],
)
def test_parse_passes_filename_to_sections(
    tmp_path: Path, kind: SourceKind, filename: str | Path | None, expected: str | Path | None
) -> None:
    """
    Ensure that `parse` gives each section the file name as given, defaulting to the path of the file.

    @param tmp_path The pytest temporary directory
    @param kind     The kind of source
    @param filename The file name passed to `parse`
    @param expected The expected file name of the sections, with `"PATH"` standing for the path of the file
    """
    path = tmp_path / "problem.3o"
    seen: list[str | Path | None] = []

    def handler(section: Section[Eq3Data]) -> Eq3Data:
        seen.append(section.filename)
        return {}

    _ = parse(source(kind, path), parse_headers(a=handler), StepOutput, filename=filename)
    assert seen == [path if expected == "PATH" else expected]


def test_parse_propagates_parser_errors() -> None:
    """Ensure that `parse` lets a `ParserError` from a handler propagate unchanged."""
    error = ParserError("expected Temperature entry")
    with pytest.raises(ParserError) as info:
        _ = parse(LINES, parse_headers(a=handler_raising(error)), StepOutput, filename="given.3o")
    assert info.value is error


def reading_problem(n: int) -> str:
    """
    Format the line with which EQ3/6 starts reading a problem.

    @param n The number of the problem, counted from 1

    @return The line
    """
    return f" Reading problem {n:3d} from the input file ...\n"


## A file of three problems, after a banner, with the pickup line closing each problem but the last
MULTIPLE_LINES = [
    " banner\n",
    "\n",
    reading_problem(1),
    *document(
        (None, ["title 1\n"]), ("A", ["a1\n"]), ("B", ["b1\n"]), summary=(" The pickup file has been written.\n",)
    ),
    reading_problem(2),
    *document((None, ["title 2\n"]), ("B", ["b2\n"]), summary=(" The pickup file has been written.\n",)),
    reading_problem(3),
    *document((None, ["title 3\n"]), ("A", ["a3\n"]), ("C", ["c3\n"])),
]


def test_parse_splits_problems() -> None:
    """
    Ensure that `parse` returns the output of each problem, in order, starting each at its `Reading problem` line.

    Each section starts at its line in the file, numbered from 0, and the lines before the first problem belong to no
    problem.
    """
    seen: list[tuple[str, int, int]] = []

    def record(section: Section[Eq3Data]) -> Eq3Data:
        seen.append((section.header_text, section.start, len(section.lines)))
        return {"pch": float(section.start)} if section.header_text == "_problem_statement_" else {}

    header_list = [Header(pattern=h.pattern, handler=record) for h in headers("A", "B", "C")]
    assert parse(MULTIPLE_LINES, header_list, StepOutput) == single_step(
        StepOutput(pch=2.0), StepOutput(pch=10.0), StepOutput(pch=16.0)
    )
    assert seen == [
        ("_problem_statement_", 2, 2),
        ("A", 4, 2),
        ("B", 6, 2),
        ("_problem_summary_", 8, 2),
        ("_problem_statement_", 10, 2),
        ("B", 12, 2),
        ("_problem_summary_", 14, 2),
        ("_problem_statement_", 16, 2),
        ("A", 18, 2),
        ("C", 20, 2),
        ("_problem_summary_", 22, 2),
    ]


@pytest.mark.parametrize(
    ("problem", "name", "start"), [(1, "A", 4), (2, "B", 12), (3, "C", 20)], ids=["problem-1", "problem-2", "problem-3"]
)
def test_parse_locates_handler_errors_in_problems(problem: int, name: str, start: int) -> None:
    """
    Ensure that `parse` locates an error from a handler in any problem at the line of its section's header in the file.

    The message names the problem and its only step.

    @param problem The number of the problem, counted from 1
    @param name    The name of the section whose handler raises
    @param start   The line of the section's header in `MULTIPLE_LINES`, numbered from 0
    """
    error = ValueError("bad value")

    def handler(section: Section[Eq3Data]) -> Eq3Data:
        if section.start == start:
            raise error
        return {}

    header_list = [Header(pattern=h.pattern, handler=handler) for h in headers("A", "B", "C")]
    message = f"failed to parse problem {problem}, step 1, section {name!r} at given.3o:{start + 1}"
    with pytest.raises(ParserError, match=re.escape(message)):
        _ = parse(MULTIPLE_LINES, header_list, StepOutput, filename="given.3o")


@pytest.mark.parametrize("position", [3, 11, 17], ids=["problem-1", "problem-2", "problem-3"])
def test_parse_locates_unexpected_headers_in_problems(position: int) -> None:
    """
    Ensure that `parse` locates an unexpected header in any problem at its line in the file.

    @param position The index in `MULTIPLE_LINES` at which the unexpected header is inserted, just after a problem's
                    `Reading problem` line
    """
    lines = list(MULTIPLE_LINES)
    lines.insert(position, header_text("X"))
    with pytest.raises(ParserError, match=re.escape(f"unexpected header 'X' at given.3o:{position + 1}")):
        _ = parse(lines, headers("A", "B", "C"), StepOutput, filename="given.3o")


@pytest.mark.parametrize(
    ("lines", "index"),
    [
        ([" title\n", "\n", *ERROR_LINES], 2),
        (document((None, ["title\n"]), ("A", ["a\n", "\n", *ERROR_LINES])), 4),
        ([header_text("A"), "a\n", *ERROR_LINES], 2),
    ],
    ids=["in-problem-statement", "before-summary", "in-section-without-summary"],
)
@pytest.mark.parametrize(("start", "filename"), [(0, None), (10, Path("given.3o"))], ids=["at-start", "offset"])
def test_split_sections_reports_errors(lines: list[str], index: int, start: int, filename: Path | None) -> None:
    """
    Ensure that `split_sections` returns the first error reported in the lines, located at its first line in the file.

    The message is the error's block of lines, joined by spaces, without the ` * Error - ` prefix. The file name is
    stored as a `str`, and no closing separator is required after an error.

    @param lines    The lines of the file
    @param index    The index in `lines` of the first line of the error
    @param start    The line of the file at which `lines` start, numbered from 0
    @param filename The file name passed to `split_sections`
    """
    error = split_sections(lines, headers("A"), start=start, filename=filename)
    assert error == ReportedError(
        msg=ERROR_MESSAGE,
        filename=None if filename is None else str(filename),
        linenum=start + index + 1,
    )


def test_parse_reports_errors_of_problems() -> None:
    """Ensure that `parse` returns the error reported by a problem in its place, and parses the other problems."""
    lines = list(MULTIPLE_LINES)
    start = lines.index(reading_problem(2))
    stop = lines.index(reading_problem(3))
    lines[start + 1 : stop] = ["title 2\n", "\n", *ERROR_LINES, "\n"]
    assert parse(lines, headers("A", "B", "C"), StepOutput, filename="given.3o") == single_step(
        StepOutput(),
        ReportedError(msg=ERROR_MESSAGE, filename="given.3o", linenum=start + 4),
        StepOutput(),
    )


def xi_line(xi: float) -> str:
    """
    Format the line with which EQ6 starts a step of a problem.

    @param xi The reaction progress of the step

    @return The line
    """
    return f"{XI_PREFIX}{xi:12.5E}\n"


## A file of two problems, the first with a single step and the second with three, after some lines of input that
## precede the first step
MULTIPLE_STEP_LINES = [
    reading_problem(1),
    *document((None, ["title 1\n"]), ("A", ["a1\n"])),
    reading_problem(2),
    " input\n",
    xi_line(0.0),
    *document((None, ["step 1\n"]), ("A", ["a1\n"])),
    xi_line(0.5),
    *document((None, ["step 2\n"]), ("B", ["b2\n"])),
    xi_line(1.0),
    *document((None, ["step 3\n"]), ("A", ["a3\n"]), ("C", ["c3\n"])),
]

## The lines in `MULTIPLE_STEP_LINES` at which the steps of its second problem start, numbered from 0
XI_STARTS = [i for i, line in enumerate(MULTIPLE_STEP_LINES) if line.startswith(XI_PREFIX)]


def test_parse_reports_errors_of_steps() -> None:
    """Ensure that `parse` returns the error reported by a step in its place, and parses the other steps."""
    lines = list(MULTIPLE_STEP_LINES)
    start, stop = XI_STARTS[1], XI_STARTS[2]
    lines[start + 1 : stop] = ["step 2\n", "\n", *ERROR_LINES, "\n"]
    assert parse(lines, headers("A", "B", "C"), StepOutput, filename="given.3o") == Output(
        problems=[
            Problem(steps=[StepOutput()]),
            Problem(
                steps=[
                    StepOutput(),
                    ReportedError(msg=ERROR_MESSAGE, filename="given.3o", linenum=start + 4),
                    StepOutput(),
                ]
            ),
        ]
    )


class RequiredOutput(msgspec.Struct, frozen=True, kw_only=True, tag=True):
    """The output of a step that requires the pcH that the handler of the problem statement provides."""

    ## The pcH
    pch: float


@pytest.mark.parametrize("step", [1, 2, 3])
def test_parse_locates_invalid_data_in_steps(step: int) -> None:
    """
    Ensure that `parse` raises a `ParserError` at the start of a step with invalid data, naming its problem and step.

    The handler of the problem statement provides the required pcH for every step but one.

    @param step The number of the step of the second problem with invalid data, counted from 1
    """
    start = XI_STARTS[step - 1]

    def handler(section: Section[Eq3Data]) -> Eq3Data:
        return {} if section.start == start else {"pch": 1.0}

    header_list = [
        Header(pattern="_problem_statement_", handler=handler),
        *headers("A", "B", "C")[1:],
    ]
    message = f"parser produced invalid data while parsing problem 2, step {step} at given.3o:{start + 1}"
    with pytest.raises(ParserError, match=re.escape(message)) as info:
        _ = parse(MULTIPLE_STEP_LINES, header_list, RequiredOutput, filename="given.3o")
    assert isinstance(info.value.__cause__, msgspec.ValidationError)


@pytest.mark.parametrize(
    ("problem_num", "step_num", "expected"),
    [(1, 2, " problem 1, step 2"), (None, 2, " step 2"), (1, None, " problem 1"), (None, None, "")],
    ids=["problem-and-step", "step", "problem", "neither"],
)
def test_location(problem_num: int | None, step_num: int | None, expected: str) -> None:
    """
    Ensure that `_location` names whichever of the problem and step it is given, with a leading space.

    @param problem_num The number of the problem, if any
    @param step_num    The number of the step, if any
    @param expected    The expected location
    """
    assert _location(problem_num, step_num) == expected


## The sections that `parse` should find in a step: their header text, first line in the file and number of lines
StepSections = list[tuple[str, int, int]]


@st.composite
def multiple_step_files(draw: st.DrawFn) -> tuple[list[str], list[list[StepSections]]]:
    """
    Generate an output file of problems with any number of steps, each step a file from `documents`.

    A problem without steps is a single step that starts at its `Reading problem` line. A problem with steps drops the
    lines between its `Reading problem` line and its first step, as do the lines before the first problem.

    @param draw The Hypothesis draw function

    @return The lines of the file, and the sections of each step of each problem
    """
    lines = draw(st.lists(FILLER, max_size=3))
    problems: list[list[StepSections]] = []
    for problem_num in range(1, draw(st.integers(min_value=1, max_value=3)) + 1):
        lines.append(reading_problem(problem_num))
        num_steps = draw(st.integers(min_value=0, max_value=3))
        if num_steps == 0:
            leads = [lines.pop()]
        else:
            lines.extend(draw(st.lists(FILLER, max_size=3)))
            leads = [xi_line(i / num_steps) for i in range(num_steps)]
        steps: list[StepSections] = []
        for lead in leads:
            doc, names, starts = draw(documents())
            step_start = len(lines)
            lines.extend([lead, *doc])
            offsets = [0, *(start + 1 for start in starts[1:])]
            ends = [*offsets[1:], len(doc) + 1]
            steps.append([(name, step_start + i, j - i) for name, i, j in zip(names, offsets, ends, strict=True)])
        problems.append(steps)
    return lines, problems


@given(multiple_step_files())
def test_parse_partitions_problems_and_steps(case: tuple[list[str], list[list[StepSections]]]) -> None:
    """
    Ensure that `parse` splits a file into its problems and their steps, and each step into its sections.

    Each section starts at its line in the file, and the sections of each step cover its lines.

    @param case The lines of the file, and the sections of each step of each problem
    """
    lines, problems = case
    seen: StepSections = []
    contents: list[str] = []

    def record(section: Section[Eq3Data]) -> Eq3Data:
        seen.append((section.header_text, section.start, len(section.lines)))
        contents.extend(section.lines)
        return {}

    header_list = [
        Header(pattern=h.pattern, is_container=h.is_container, handler=record)
        for h in headers(*NAMES, containers=("B", "D"))
    ]
    output = parse(lines, header_list, StepOutput)
    assert [len(problem.steps) for problem in output.problems] == [len(steps) for steps in problems]
    expected = [section for steps in problems for sections in steps for section in sections]
    assert seen == expected
    assert contents == [line for _, start, length in expected for line in lines[start : start + length]]
