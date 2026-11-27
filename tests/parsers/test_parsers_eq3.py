"""Test the section-based EQ3 output parser, `eq36.parsers.parsers.parse_eq3`, against the output files on disk."""

from __future__ import annotations

import re
from pathlib import Path

import numpy as np
import pytest

from eq36.parsers.exceptions import ParserError
from eq36.parsers.parsers import (
    CAPTURE_HEADER_PATTERN,
    HEADERS,
    Element,
    Header,
    Section,
    parse_eq3,
    read_elemental_composition,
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


## The header of the elemental composition section
ELEMENTAL_HEADER = "           --- Elemental Composition of the Aqueous Solution ---\n"

## The column headers of the elemental composition table, with and without a known density
ELEMENTAL_COLUMNS = {
    "density": "   Element        mg/L       mg/kg.sol    Molarity     Molality\n",
    "no-density": "   Element      mg/kg.sol    Molality\n",
}

## The rows of the elemental composition table, with and without a known density
ELEMENTAL_ROWS = {
    "density": [
        "     O         9.04732E+05  8.63639E+05  5.65479E+01  5.80138E+01\n",
        "     Cl        0.00000E+00  0.00000E+00  0.00000E+00  0.00000E+00\n",
        "     Fe        1.14044E+04  1.08864E+04  2.04207E-01  2.09501E-01\n",
    ],
    "no-density": [
        "     O         8.63639E+05  5.80138E+01\n",
        "     Cl        0.00000E+00  0.00000E+00\n",
        "     Fe        1.08864E+04  2.09501E-01\n",
    ],
}


def elemental_section(*lines: str) -> Section:
    """
    Build an elemental composition section, starting at index 100, from the lines after its header.

    @param lines The lines after the header

    @return The section
    """
    return Section(Header(pattern="Elemental Composition of the Aqueous Solution"), 100, [ELEMENTAL_HEADER, *lines])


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
            assert isinstance(value, np.float64), field
            assert value == pytest.approx(expected_value, rel=1e-12), field


## The elements in `ELEMENTAL_ROWS`, with and without a known density
ELEMENTS = {
    "density": [
        Element("O", np.float64(9.04732e5), np.float64(0.863639), np.float64(56.5479), np.float64(58.0138)),
        Element("Cl", np.float64(0.0), np.float64(0.0), np.float64(0.0), np.float64(0.0)),
        Element("Fe", np.float64(1.14044e4), np.float64(1.08864e-2), np.float64(0.204207), np.float64(0.209501)),
    ],
    "no-density": [
        Element("O", None, np.float64(0.863639), None, np.float64(58.0138)),
        Element("Cl", None, np.float64(0.0), None, np.float64(0.0)),
        Element("Fe", None, np.float64(1.08864e-2), None, np.float64(0.209501)),
    ],
}


@pytest.mark.parametrize("layout", ["density", "no-density"])
def test_read_elemental_composition(layout: str) -> None:
    """
    Ensure that `read_elemental_composition` reads the table whether or not the density, and so molarity, is known.

    The concentration (mg/L) and molarity are only printed when the density is known, and are otherwise `None`. The
    mass fraction is converted from mg/kg.sol.

    @param layout The layout of the table, `"density"` with four columns or `"no-density"` with two
    """
    section = elemental_section("\n", ELEMENTAL_COLUMNS[layout], "\n", *ELEMENTAL_ROWS[layout], "\n")
    output = read_elemental_composition(section)
    assert "elements" in output
    elements = output["elements"]
    assert len(elements) == len(ELEMENTS[layout])
    for element, expected in zip(elements, ELEMENTS[layout], strict=True):
        assert_element_matches(element, expected)


def test_read_elemental_composition_without_table() -> None:
    """Ensure that `read_elemental_composition` reads no elements from a section without the table."""
    assert read_elemental_composition(elemental_section("\n", " Some other text.\n", "\n")) == {"elements": []}


@pytest.mark.parametrize(
    ("lines", "message"),
    [
        (("\n", ELEMENTAL_COLUMNS["density"], "\n"), "no elements table data found at line 103"),
        (("\n", ELEMENTAL_COLUMNS["density"]), "no elements table data found at line 103"),
        (("\n", ELEMENTAL_COLUMNS["density"], "\n", "\n"), "no elements table data found at line 103"),
        (
            ("\n", ELEMENTAL_COLUMNS["density"], *ELEMENTAL_ROWS["density"]),
            "expected a blank line between the table header and contents at line 104",
        ),
        (
            ("\n", "   Element        mg/L       mg/kg.sol    Molality\n", "\n", *ELEMENTAL_ROWS["density"]),
            "unexpected table width at line 103",
        ),
    ],
    ids=["no-rows", "ends-at-header", "empty-table", "no-blank-line", "unknown-columns"],
)
def test_read_elemental_composition_rejects_malformed_tables(lines: tuple[str, ...], message: str) -> None:
    """
    Ensure that `read_elemental_composition` raises a `ParserError`, located by file line, for a malformed table.

    @param lines   The lines of the section after its header, which is at index 100
    @param message The expected error message
    """
    with pytest.raises(ParserError, match=re.escape(message)):
        _ = read_elemental_composition(elemental_section(*lines))


def read_elemental_table(lines: list[str]) -> list[Element]:
    """
    Read the elemental composition table of an EQ3 output independently of the parser.

    @param lines The lines of the output

    @return The elements, with the concentration and molarity `None` if they are not printed
    """
    start = next(i for i, line in enumerate(lines) if line.strip() == ELEMENTAL_HEADER.strip())
    columns = lines[start + 2].split()[1:]
    elements: list[Element] = []
    for line in lines[start + 4 :]:
        if not line.strip():
            break
        name, *values = line.split()
        row = {column: np.float64(value) for column, value in zip(columns, values, strict=True)}
        elements.append(
            Element(
                name,
                row.get("mg/L"),
                row["mg/kg.sol"] * np.float64(1e-6),
                row.get("Molarity"),
                row["Molality"],
            )
        )
    return elements


@pytest.mark.parametrize("output", outputs((MULTIPLE_PROBLEMS, "multiple problems")))
def test_parse_eq3_reads_elemental_composition(output: str) -> None:
    """
    Ensure that `parse_eq3` reads the elemental composition of an EQ3 output.

    @param output The path of the output file, relative to `DATA_DIR`
    """
    parsed = parse_eq3(DATA_DIR / output)
    assert "elements" in parsed
    expected = read_elemental_table(read_lines(output))
    assert len(parsed["elements"]) == len(expected)
    for element, expected_element in zip(parsed["elements"], expected, strict=True):
        assert_element_matches(element, expected_element)
