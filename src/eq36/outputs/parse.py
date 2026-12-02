"""Provide functions for splitting an EQ3/6 output file into problems, steps and sections, and parsing them."""

from __future__ import annotations

import io
import re
from dataclasses import dataclass, replace
from pathlib import Path

import msgspec

from eq36.outputs.exceptions import ParserError
from eq36.outputs.models import Output, Problem, ReportedError, T
from eq36.outputs.sections import CAPTURE_HEADER_PATTERN, Header, S, Section
from eq36.outputs.text import block_end

SEPARATOR_PATTERN = re.compile(r"^(\s-)+$")


@dataclass(frozen=True, slots=True)
class FileChunk:
    """A contiguous chunk of lines from an output file, such as a problem or a step."""

    ## The line number of the file at which the chunk starts
    start: int
    ## The newline terminated lines of the chunk
    lines: list[str]
    ## The filename of the file from which the chunk was read
    filename: str | Path | None


def split_sections(  # noqa: C901
    lines: list[str],
    headers: list[Header[S]],
    *,
    start: int = 0,
    filename: str | Path | None = None,
) -> list[Section[S]] | ReportedError:
    """
    Split the lines of a single step into sections.

    The `headers` list the known sections in the order in which they may
    appear; any of them, other than the first and the last, may be absent. A
    section starts at a header line, i.e. one of the form `--- <header text> ---`
    whose text matches one of the remaining known headers (see `Header.match`),
    and includes the header line. The lines before the first such header form
    the `"_problem_statement_"` section. The lines after the last separator line
    (` - - - ...`) form the `"_problem_summary_"` section.

    If the lines contain an error reported by EQ3/6, i.e. a line that starts
    with `" * Error - "`, the error is returned instead of the sections.

    @param lines    The lines to split
    @param headers  The known headers; the first must be `"_problem_statement_"` and the last `"_problem_summary_"`
    @param start    The index of the first of the `lines` within the file
    @param filename An optional name of the file from which the lines were read, used in error messages

    @return The sections in the order in which they appear, or the first error
            reported by EQ3/6

    @throws ParserError if `headers` is empty
    @throws ParserError if the first header is not `"_problem_statement_"`
    @throws ParserError if the last header is not `"_problem_summary_"`
    @throws ParserError if a header line does not match any of the remaining
            known headers, and is not within the section of a container header
    @throws ParserError if there is no separator line after the last section
    """
    if not headers:
        msg = "headers must have _problem_statement_ and _problem_summary_ headers at least"
        raise ParserError(msg, filename)
    if headers[0].pattern != "_problem_statement_":
        msg = 'the first header of the headers list must be a "_problem_statement_"'
        raise ParserError(msg, filename)
    if headers[-1].pattern != "_problem_summary_":
        msg = 'the last header of the headers list must be a "_problem_summary_"'
        raise ParserError(msg, filename)

    sections: list[Section[S]] = []

    prolog_header = headers[0]
    epilog_header = headers[-1]
    headers = headers[1:-1]

    header = prolog_header
    section = Section(header, start, [], header_text="_problem_statement_", filename=filename)
    for j, line in enumerate(lines):
        if line.startswith(" * Error - "):
            k = block_end(lines, j)
            msg = " ".join(line.strip() for line in lines[j:k]).replace("* Error - ", "", 1)
            return ReportedError(
                msg=msg,
                filename=str(filename) if filename is not None else None,
                linenum=start + j + 1,
            )

        next_header = CAPTURE_HEADER_PATTERN.match(line) if "---" in line else None
        if next_header:
            next_header = next_header[1].strip()
            section_num = next((i for i, h in enumerate(headers) if h.match(next_header)), None)
            if section_num is not None:
                sections.append(replace(section, lines=lines[section.start - start : j]))
                header = headers[section_num]
                section = Section(header, start + j, [], header_text=next_header, filename=filename)
                headers = headers[section_num + 1 :]
            elif not header.is_container:
                msg = f"unexpected header {next_header!r}"
                raise ParserError(msg, section.filename, linenum=start + j + 1)

    for k, line in enumerate(reversed(lines[section.start - start :])):
        if SEPARATOR_PATTERN.match(line):
            sections.append(replace(section, lines=lines[section.start - start : -k - 1]))
            section = Section(
                epilog_header,
                section.start + len(sections[-1].lines),
                [],
                header_text="_problem_summary_",
                filename=filename,
            )
            break

    sections.append(replace(section, lines=lines[section.start - start :]))

    if sections[-1].header.pattern != "_problem_summary_":
        msg = f'the final section must be a "_problem_summary_", found "{header.pattern!s}"'
        raise ParserError(msg, filename)

    return sections


def _location(problem_num: int | None, step_num: int | None) -> str:
    """
    Format the location of a step for use in error messages.

    @private

    @param problem_num An optional (1-based) problem number
    @param step_num    An optional (1-based) step number

    @return The location with a leading space, e.g. `" problem 1, step 2"`, or
            an empty string if neither number is provided
    """
    if step_num is not None and problem_num is not None:
        return f" problem {problem_num}, step {step_num}"

    if step_num is not None:
        return f" step {step_num}"

    if problem_num is not None:
        return f" problem {problem_num}"

    return ""


def parse_step(
    step: FileChunk,
    headers: list[Header[S]],
    step_type: type[T],
    *,
    problem_num: int | None = None,
    step_num: int | None = None,
) -> T | ReportedError:
    """
    Parse a single step of an EQ3/6 problem.

    The step is split into sections (see `split_sections`), each of which is
    parsed with its header's handler. The data produced by the handlers are then
    converted to a `step_type`.

    @param step        The lines of the step
    @param headers     The known headers (see `split_sections`)
    @param step_type   The type of the parsed step, e.g. `Eq3Step`
    @param problem_num An optional (1-based) problem number, used in error messages
    @param step_num    An optional (1-based) step number, used in error messages

    @return The parsed step, or the error reported by EQ3/6 in lieu of the step's results

    @throws ParserError if the step cannot be split into sections (see `split_sections`)
    @throws ParserError if a section cannot be parsed
    @throws ParserError if the data produced by the handlers cannot be converted to a `step_type`
    """
    sections = split_sections(step.lines, headers, start=step.start, filename=step.filename)
    if isinstance(sections, ReportedError):
        return sections

    output: dict[str, object] = {}
    for section in sections:
        try:
            parsed_section = section.parse()
        except ParserError:
            raise
        except (IndexError, ValueError) as err:
            location = _location(problem_num, step_num)
            if location != "":
                location += ","
            msg = f"failed to parse{location} section {section.header.key!r}"
            raise ParserError(msg, step.filename, linenum=section.start + 1) from err

        if parsed_section:
            output.update(parsed_section)

    try:
        return msgspec.convert(output, step_type)
    except msgspec.ValidationError as err:
        location = _location(problem_num, step_num)
        msg = f"parser produced invalid data while parsing{location}"
        raise ParserError(msg, filename=step.filename, linenum=step.start + 1) from err


def parse_problem(
    problem: FileChunk,
    headers: list[Header[S]],
    step_type: type[T],
    *,
    problem_num: int | None = None,
) -> Problem[T]:
    """
    Parse a single problem of an EQ3/6 output file.

    The problem is split into steps, each of which starts with a line that
    starts with `"Xi="` indented by 20 spaces. If there are no such lines, the
    problem consists of a single step.

    @param problem     The lines of the problem
    @param headers     The known headers (see `split_sections`)
    @param step_type   The type of the parsed steps, e.g. `Eq3Step`
    @param problem_num An optional (1-based) problem number, used in error messages

    @return The parsed problem

    @throws ParserError if a step cannot be parsed (see `parse_step`)
    """
    matches = [i for i in range(len(problem.lines)) if problem.lines[i].startswith("                    Xi=")]
    if not matches:
        return Problem(
            steps=[
                parse_step(
                    FileChunk(problem.start, problem.lines, problem.filename),
                    headers,
                    step_type,
                    problem_num=problem_num,
                    step_num=1,
                )
            ]
        )

    ends = [*matches[1:], len(problem.lines)]

    steps = [
        FileChunk(problem.start + i, problem.lines[i:j], problem.filename) for i, j in zip(matches, ends, strict=True)
    ]
    return Problem(
        steps=[
            parse_step(step, headers, step_type, problem_num=problem_num, step_num=step_num)
            for step_num, step in enumerate(steps, start=1)
        ]
    )


def parse(
    file: str | Path | io.TextIOBase | list[str],
    headers: list[Header[S]],
    step_type: type[T],
    *,
    filename: str | Path | None = None,
) -> Output[T]:
    """
    Parse an EQ3/6 output file.

    The output is split into problems, each of which starts with a line that
    starts with `" Reading problem"`. If there are no such lines, the output
    consists of a single problem.

    @param file      The output to parse: a path to the output file, an open
                     text stream, or the lines of the output
    @param headers   The known headers (see `split_sections`)
    @param step_type The type of the parsed steps, e.g. `Eq3Step`
    @param filename  An optional name of the file, used in error messages;
                     defaults to `file` if it is a path

    @return The parsed output

    @throws ParserError if `file` is a path to a file that does not exist
    @throws ParserError if a problem cannot be parsed (see `parse_problem`)

    @todo A `str` is always treated as a path, never as the content of the output.
    """
    try:
        if isinstance(file, (str, Path)):
            with Path(file).open("r") as handle:
                return parse(handle, headers, step_type, filename=filename if filename is not None else file)
        if isinstance(file, io.TextIOBase):
            return parse(file.readlines(), headers, step_type, filename=filename)
    except FileNotFoundError as e:
        filename = file if isinstance(file, (str, Path)) else filename
        msg = "failed to open output file"
        raise ParserError(msg, filename) from e

    matches = [i for i in range(len(file)) if file[i].startswith(" Reading problem")]
    if not matches:
        return Output(problems=[parse_problem(FileChunk(0, file, filename), headers, step_type, problem_num=1)])

    ends = [*matches[1:], len(file)]

    problems = [FileChunk(i, file[i:j], filename) for i, j in zip(matches, ends, strict=True)]
    return Output(
        problems=[
            parse_problem(problem, headers, step_type, problem_num=problem_num)
            for problem_num, problem in enumerate(problems, start=1)
        ]
    )


__all__ = [
    "FileChunk",
    "parse",
    "parse_problem",
    "parse_step",
    "split_sections",
]
