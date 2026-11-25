"""Test the section-based EQ3 output parser, `eq36.parsers.parsers.parse_eq3`, against the output files on disk."""

from __future__ import annotations

from pathlib import Path

import pytest

from eq36.parsers.exceptions import ParserError
from eq36.parsers.parsers import CAPTURE_HEADER_PATTERN, HEADERS, parse_eq3, split_sections

DATA_DIR = Path(__file__).parent.parent / "data" / "parsers"

## The EQ3 output files, relative to `DATA_DIR`.
OUTPUTS = sorted(path.relative_to(DATA_DIR).as_posix() for path in DATA_DIR.rglob("*.3o"))

MULTIPLE_PROBLEMS = {"eq36/eq3nr/cmp/bo3bufs.3o", "eq36/eq3nr/ymp/bo3bufs.3o"}
"""Files with more than one problem, which `split_sections` does not support."""

PROLOG_ENDS_EARLY = {
    *(
        f"eq36/eq3nr/{db}/{name}.3o"
        for db in ("cmp", "ymp")
        for name in ("sw2vxch", "swg1sx", "swv1sx", "swv1sxca", "swv2sx")
    ),
    "eq36/eq3nr/hmw/canshbr.3o",
    "eq36/eq3nr/hmw/swv1sxk.3o",
}
"""
Files in which a known header (ion exchange setup or Pitzer tables) ends the prolog before the temperature and pressure.
"""


ALWAYS_PRINTED = {
    "Numbers of Phases, Species, and Groups Thereof",
    "Original Input Constraints",
    "Modified Input Constraints",
    "Inactive Species",
    "Elemental Composition of the Aqueous Solution",
    "Numerical Composition of the Aqueous Solution",
    "Sensible Composition of the Aqueous Solution",
    "The pH, Eh, pe-, and Ah on various pH scales",
    "Electrical Balance Totals",
    "Distribution of Aqueous Solute Species",
    "Aqueous Redox Reactions",
    "Saturation States of Aqueous Reactions Not Fixed at Equilibrium",
}
"""The keys of the sections that EQ3NR prints regardless of the run options (see `HEADERS`)."""


def outputs(*xfails: tuple[set[str], str]) -> list[object]:
    """
    Build the parameters of a test over `OUTPUTS`, marking the given files as strict expected failures.

    @param xfails The files expected to fail, with the reason, as `(files, reason)` pairs

    @return The parameters
    """
    params: list[object] = []
    for output in OUTPUTS:
        reasons = [reason for files, reason in xfails if output in files]
        marks = [pytest.mark.xfail(raises=ParserError, strict=True, reason=reasons[0])] if reasons else []
        params.append(pytest.param(output, marks=marks, id=output))
    return params


def read_lines(output: str) -> list[str]:
    """
    Read the lines of an output file.

    @param output The path of the file, relative to `DATA_DIR`

    @return The lines of the file
    """
    with (DATA_DIR / output).open() as handle:
        return handle.readlines()


@pytest.mark.parametrize("output", outputs((MULTIPLE_PROBLEMS, "multiple problems")))
def test_split_sections_partitions_output(output: str) -> None:
    """
    Ensure that `split_sections` partitions an EQ3 output into sections at known headers, in order.

    @param output The path of the output file, relative to `DATA_DIR`
    """
    lines = read_lines(output)
    sections = split_sections(lines, HEADERS)

    assert sections[0].header is HEADERS[0]
    assert sections[-1].header is HEADERS[-1]
    assert [line for section in sections for line in section.lines] == lines

    positions = [HEADERS.index(section.header) for section in sections]
    assert positions == sorted(positions)

    for section in sections[1:-1]:
        match = CAPTURE_HEADER_PATTERN.match(section.lines[0])
        assert match is not None
        assert section.header.match(match[1].strip())


@pytest.mark.parametrize("output", outputs((MULTIPLE_PROBLEMS, "multiple problems")))
def test_split_sections_finds_always_printed_sections(output: str) -> None:
    """
    Ensure that `split_sections` finds every section that EQ3NR prints regardless of the run options.

    @param output The path of the output file, relative to `DATA_DIR`
    """
    found = {section.header.key for section in split_sections(read_lines(output), HEADERS)}
    assert ALWAYS_PRINTED <= found


@pytest.mark.parametrize("output", outputs((MULTIPLE_PROBLEMS, "multiple problems")))
def test_split_sections_finds_epilog(output: str) -> None:
    """
    Ensure that the epilog of an EQ3 output starts at the closing separator and ends with a normal exit.

    @param output The path of the output file, relative to `DATA_DIR`
    """
    epilog = split_sections(read_lines(output), HEADERS)[-1]
    assert epilog.lines[0].startswith(" - - -")
    assert epilog.lines[-1].strip() == "Normal exit"


@pytest.mark.parametrize(
    "output",
    outputs(
        (MULTIPLE_PROBLEMS, "multiple problems"),
        (PROLOG_ENDS_EARLY, "the prolog ends before the temperature and pressure"),
    ),
)
def test_parse_eq3(output: str) -> None:
    """
    Ensure that `parse_eq3` parses an EQ3 output, running the handler of each section.

    @param output The path of the output file, relative to `DATA_DIR`
    """
    parsed = parse_eq3(DATA_DIR / output)
    assert {"temperature", "pressure", "elements", "log_fo2", "log_activity_water", "mole_fraction_water"} <= set(
        parsed
    )
