"""Test the section-based EQ3 output parser, `eq36.parsers.parsers.parse_eq3`, against the output files on disk."""

from __future__ import annotations

import re
from pathlib import Path

import pytest

from eq36.parsers.exceptions import ParserError
from eq36.parsers.parsers import (
    CAPTURE_HEADER_PATTERN,
    HEADERS,
    Header,
    Section,
    parse_eq3,
    read_prolog,
    split_sections,
)

DATA_DIR = Path(__file__).parent.parent / "data" / "parsers"

## The EQ3 output files, relative to `DATA_DIR`.
OUTPUTS = sorted(path.relative_to(DATA_DIR).as_posix() for path in DATA_DIR.rglob("*.3o"))

MULTIPLE_PROBLEMS = {"eq36/eq3nr/cmp/bo3bufs.3o", "eq36/eq3nr/ymp/bo3bufs.3o"}
"""Files with more than one problem, which `split_sections` does not support."""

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
    outputs((MULTIPLE_PROBLEMS, "multiple problems")),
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


## The line of an EQ3 output giving the temperature, in C
TEMPERATURE_LINE = re.compile(r"^ Temperature=\s*(\S+) C$")

## The line of an EQ3 output giving the pressure, in bars
PRESSURE_LINE = re.compile(r"^\s+Pressure=\s*(\S+)\s+bars")


@pytest.mark.parametrize("output", outputs((MULTIPLE_PROBLEMS, "multiple problems")))
def test_parse_eq3_reads_temperature_and_pressure(output: str) -> None:
    """
    Ensure that `parse_eq3` reads the temperature and pressure that EQ3NR echoes before the body of the output.

    The expected values are taken from the only `Temperature=` and `Pressure=` lines of the file.

    @param output The path of the output file, relative to `DATA_DIR`
    """
    parsed = parse_eq3(DATA_DIR / output)

    lines = read_lines(output)
    temperatures = [float(m[1]) for line in lines if (m := TEMPERATURE_LINE.match(line))]
    pressures = [float(m[1]) for line in lines if (m := PRESSURE_LINE.match(line))]
    assert len(temperatures) == 1
    assert len(pressures) == 1
    assert parsed.get("temperature") == pytest.approx(temperatures[0])
    assert parsed.get("pressure") == pytest.approx(pressures[0])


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
    ("lines", "pressures"),
    [
        (
            conditions(0, "   Pressure=   1.0132     bars (data file reference curve value)\n"),
            {"pressure": 1.0132},
        ),
        (
            conditions(
                1,
                "   Pressure=   1.0132     bars (1.013-bar/steam-saturation curve value)\n",
                "   Data file reference curve pressure=   1.0132     bars\n",
                "   Pressure difference=   0.0000     bars\n",
            ),
            {"pressure": 1.0132, "reference_curve_pressure": 1.0132, "pressure_difference": 0.0},
        ),
        (
            conditions(
                2,
                "   Pressure=   500.00     bars (specified value)\n",
                "   Data file reference curve pressure=   1.0132     bars\n",
                "   Pressure difference=   498.99     bars\n",
            ),
            {"pressure": 500.0, "reference_curve_pressure": 1.0132, "pressure_difference": 498.99},
        ),
    ],
    ids=["jpres3=0", "jpres3=1", "jpres3=2"],
)
def test_read_prolog(lines: list[str], pressures: dict[str, float]) -> None:
    """
    Ensure that `read_prolog` reads the temperature and pressures from the prolog for each pressure option.

    The reference curve pressure and the pressure difference are only printed when the pressure is not the reference
    curve value, i.e. when `jpres3` is nonzero. The prolog continues past the conditions with lines that also contain
    `=`, which must not be read as part of them.

    @param lines     The lines of the prolog
    @param pressures The expected pressures, in bars, by key
    """
    section = Section(Header(pattern="_prolog_"), 0, [*lines, *PROLOG_REST])
    expected = {"temperature": 25.5, **pressures}
    assert read_prolog(section) == {key: pytest.approx(value) for key, value in expected.items()}


## The rest of the prolog after the conditions, abridged: the input options and constraints, ending with an iteration
PROLOG_REST = [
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

## The subsections that may precede the conditions in the prolog, e.g. the Pitzer tables and the ion exchange setup
PROLOG_SUBSECTIONS = [
    "               --- Pitzer Interaction Coefficient Sets ---\n",
    *(f" line {i}\n" for i in range(5)),
    "            --- Generic Ion Exchange Phase Setup ---\n",
    "                --- Exchanger 1 ---\n",
    "           --- Site A ---\n",
    *(f" line {i}\n" for i in range(5)),
]


def test_read_prolog_after_subsections() -> None:
    """Ensure that `read_prolog` reads the conditions from a prolog that contains subsections before them."""
    lines = [
        *PROLOG_SUBSECTIONS,
        *conditions(0, "   Pressure=   1.0132     bars (data file reference curve value)\n"),
        *PROLOG_REST,
    ]
    section = Section(Header(pattern="_prolog_"), 0, lines)
    assert read_prolog(section) == {"temperature": pytest.approx(25.5), "pressure": pytest.approx(1.0132)}


def test_read_prolog_without_conditions() -> None:
    """Ensure that `read_prolog` reads nothing from a prolog without the temperature and pressure."""
    assert read_prolog(Section(Header(pattern="_prolog_"), 0, PROLOG_SUBSECTIONS)) == {}
