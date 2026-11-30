"""Test the hypothetical solid solutions handler of the section-based EQ3 output parser, `eq36.parsers.parsers`."""

from __future__ import annotations

import re
from typing import cast

import numpy as np
import pytest

from eq36.parsers.exceptions import ParserError
from eq36.parsers.parsers import (
    EndMemberSaturation,
    Header,
    SaturationState,
    Section,
    SolidSolutionSaturation,
    read_solid_solution_saturations,
)
from tests.parsers.test_parsers_eq3 import SUCCESSFUL_OUTPUTS, header_text, parse_outputs, problem_lines, read_lines
from tests.parsers.test_parsers_eq3_pure_solids import STATUSES

## The header of the saturation states of hypothetical solid solutions
SOLID_SOLUTIONS_HEADER = "Saturation States of Hypothetical Solid Solutions"

## The column header of the end member table, as `prtsso` writes it (format 1020)
COMPONENT_HEADER = "    Component                    x           Log x   Log lambda  Log activity\n"

## The column header of the saturation table, as `prtsso` writes it (format 1100)
MINERAL_HEADER = "    Mineral                       Log Q/K         Aff, kcal    State\n"

## The solid solution models that EQ3NR names (`uxtype` in `eq3nr.f90`)
MODELS = [
    "Ideal solution",
    "Binary, third-order Maclaurin",
    "Binary, parabolic Maclaurin",
    "Binary, cubic Maclaurin (P,T)",
    "Binary, Guggenheim  (T)",
    "Ternary, regular",
]


def subheader(name: str) -> str:
    """
    Format the header of a solid solution, as `prtsso` writes it (format 1010).

    @param name The name of the solid solution

    @return The header line
    """
    return f"                --- {name} ---\n"


def block(name: str, model: str, components: list[str], minerals: list[str]) -> list[str]:
    """
    Build the lines that `prtsso` writes for a solid solution.

    @param name       The name of the solid solution
    @param model      The name of the solid solution model
    @param components The rows of the end member table (format 1030)
    @param minerals   The rows of the saturation table, the solid solution first (formats 1110 to 1160)

    @return The lines of the solid solution, ending with the blank lines that follow it
    """
    return [
        subheader(name),
        "\n",
        f"   {model}\n",
        "\n",
        COMPONENT_HEADER,
        "\n",
        *components,
        "\n",
        "\n",
        MINERAL_HEADER,
        "\n",
        *minerals,
        "\n",
        "\n",
    ]


## A solid solution with an ideal model and undersaturated states, as in `200/problem.3o`
BIOTITE_LINES = block(
    "biotite-ss",
    "Ideal solution",
    [
        " annite                      4.0530E-01     -0.3922     -0.7844     -1.1767\n",
        " phlogopite                  5.9470E-01     -0.2257     -0.4514     -0.6771\n",
    ],
    [
        " biotite-ss                        -58.3379       -126.3048\n",
        "   annite                          -58.3379       -126.3048\n",
        "   phlogopite                      -58.3379       -126.3048\n",
    ],
)

## A solid solution with a non-ideal model and an end member named with a comma, as in `200/problem.3o`
FELDSPAR_LINES = block(
    "feld_bin_marg2-ss",
    "Binary, cubic Maclaurin (P,T)",
    [
        " albite,low                  3.8811E-02     -1.4110     -0.0000     -1.4110\n",
        " K-feldspar                  9.6119E-01     -0.0172     -0.0000     -0.0172\n",
    ],
    [
        " feld_bin_marg2-ss                 -26.8535        -58.1392\n",
        "   albite,low                      -26.8535        -58.1392\n",
        "   K-feldspar                      -26.8535        -58.1392\n",
    ],
)

## A solid solution with a name longer than the 24 characters of its saturation row, each saturation state, a
## three-digit exponent and an overflowed value
PLAGIOCLASE_LINES = block(
    "plagioclase_ternary_regular-ss",
    "Ternary, regular",
    [
        " anorthite                   4.0000E-01     -0.3979     -0.1000     -0.4979\n",
        " albite,high                 6.0000E-01     -0.2218      0.1000     -0.1218\n",
        " celsian                     1.0000-100   -100.0000   *********   -100.0000\n",
    ],
    [
        " plagioclase_ternary_regu            0.0000         -0.0000   SATD\n",
        "   anorthite                         0.0000          0.0000   SATD\n",
        "   albite,high                       0.5000          0.6821   SSATD\n",
        "   celsian                          -1.2500         -1.7053\n",
    ],
)

## The lines of the solid solutions, in order
BLOCK_LINES = [BIOTITE_LINES, FELDSPAR_LINES, PLAGIOCLASE_LINES]


def end_member(
    name: str, values: tuple[float, float, float, float, float, float], state: SaturationState
) -> EndMemberSaturation:
    """
    Build an end member.

    @param name   The name of the end member
    @param values The mole fraction, log mole fraction, log activity coefficient, log activity, log Q/K and affinity
    @param state  The saturation state

    @return The end member
    """
    x, log_x, log_lambda, log_activity, log_qk, affinity = map(float, values)
    return EndMemberSaturation(
        name=name,
        x=x,
        log_x=log_x,
        log_lambda=log_lambda,
        log_activity=log_activity,
        log_qk=log_qk,
        affinity=affinity,
        saturation_state=state,
    )


U, S, SS = SaturationState.UNDERSATURATED, SaturationState.SATURATED, SaturationState.SUPERSATURATED

## The solid solutions in `BLOCK_LINES`
SOLID_SOLUTIONS = [
    SolidSolutionSaturation(
        name="biotite-ss",
        model="Ideal solution",
        log_qk=(-58.3379),
        affinity=(-126.3048),
        end_members=[
            end_member("annite", (4.0530e-01, -0.3922, -0.7844, -1.1767, -58.3379, -126.3048), U),
            end_member("phlogopite", (5.9470e-01, -0.2257, -0.4514, -0.6771, -58.3379, -126.3048), U),
        ],
        saturation_state=U,
    ),
    SolidSolutionSaturation(
        name="feld_bin_marg2-ss",
        model="Binary, cubic Maclaurin (P,T)",
        log_qk=(-26.8535),
        affinity=(-58.1392),
        end_members=[
            end_member("albite,low", (3.8811e-02, -1.4110, -0.0, -1.4110, -26.8535, -58.1392), U),
            end_member("K-feldspar", (9.6119e-01, -0.0172, -0.0, -0.0172, -26.8535, -58.1392), U),
        ],
        saturation_state=U,
    ),
    SolidSolutionSaturation(
        name="plagioclase_ternary_regular-ss",
        model="Ternary, regular",
        log_qk=0.0,
        affinity=(-0.0),
        end_members=[
            end_member("anorthite", (4.0e-01, -0.3979, -0.1, -0.4979, 0.0, 0.0), S),
            end_member("albite,high", (6.0e-01, -0.2218, 0.1, -0.1218, 0.5, 0.6821), SS),
            end_member("celsian", (1.0e-100, -100.0, np.nan, -100.0, -1.25, -1.7053), U),
        ],
        saturation_state=S,
    ),
]

## The lines between the section's header and the first solid solution (format 1720)
LEADING_LINES = ["\n", "\n"]

## The row that `scripx` writes if no solid solution has more than one end member (format 1740)
NONE_LINE = " None\n"


def warning_lines(name: str) -> list[str]:
    """
    Build the warning that `scripx` writes in place of a solid solution whose affinity calculation failed.

    @param name The name of the solid solution

    @return The lines of the warning (format 1730)
    """
    return [
        "\n",
        " * Warning - (EQ3NR/scripz) The hypothetical\n",
        f"       affinity calculation failed for {name}.\n",
    ]


def solid_solutions_section(*lines: str) -> Section:
    """
    Build a section of the saturation states of hypothetical solid solutions, starting at index 100.

    @param lines The lines of the section after its header

    @return The section
    """
    header = Header(pattern=SOLID_SOLUTIONS_HEADER, is_container=True)
    return Section(
        header, 100, [header_text(SOLID_SOLUTIONS_HEADER), *lines], header_text=SOLID_SOLUTIONS_HEADER, filename=None
    )


def assert_solid_solutions_match(
    solid_solutions: list[SolidSolutionSaturation], expected: list[SolidSolutionSaturation]
) -> None:
    """
    Assert that solid solutions match the expected solid solutions, in order, to a relative tolerance of `1e-12`.

    NaN matches NaN.

    @param solid_solutions The solid solutions
    @param expected        The expected solid solutions
    """

    def summary(solution: SolidSolutionSaturation) -> tuple[object, ...]:
        members = [(member.name, member.saturation_state) for member in solution.end_members]
        return (solution.name, solution.model, solution.saturation_state, members)

    assert [summary(solution) for solution in solid_solutions] == [summary(solution) for solution in expected]
    for solution, expected_solution in zip(solid_solutions, expected, strict=True):
        for field in ("log_qk", "affinity"):
            value = getattr(solution, field)
            assert type(value) is float, (solution.name, field)
            assert value == pytest.approx(getattr(expected_solution, field), rel=1e-12, nan_ok=True), (
                solution.name,
                field,
            )
        for member, expected_member in zip(solution.end_members, expected_solution.end_members, strict=True):
            for field in ("x", "log_x", "log_lambda", "log_activity", "log_qk", "affinity"):
                value = getattr(member, field)
                assert type(value) is float, (solution.name, member.name, field)
                assert value == pytest.approx(getattr(expected_member, field), rel=1e-12, nan_ok=True), (
                    solution.name,
                    member.name,
                    field,
                )


@pytest.mark.parametrize("trailing", [2, 0], ids=["with-trailing-lines", "at-section-end"])
def test_read_solid_solution_saturations(trailing: int) -> None:
    """
    Ensure that `read_solid_solution_saturations` reads each solid solution, in order, however the section ends.

    The name of a solid solution is taken whole from its header, though its saturation row truncates it. The model is
    the whole line, end members are listed in the order of their table, values may have three-digit exponents, and an
    overflowed value is read as NaN.

    @param trailing The number of blank lines that follow the last solid solution
    """
    lines = [*LEADING_LINES, *(line for lines in BLOCK_LINES for line in lines)]
    lines = lines[: len(lines) - 2 + trailing]
    output = read_solid_solution_saturations(solid_solutions_section(*lines))
    assert list(output) == ["hypothetical_solid_solution_saturation_states"]
    assert_solid_solutions_match(
        cast("list[SolidSolutionSaturation]", output.get("hypothetical_solid_solution_saturation_states")),
        SOLID_SOLUTIONS,
    )


@pytest.mark.parametrize("model", MODELS)
def test_read_solid_solution_saturations_keeps_whole_model(model: str) -> None:
    """
    Ensure that `read_solid_solution_saturations` reads the whole name of each model, with its commas and spaces.

    @param model The name of the model
    """
    lines = [subheader("biotite-ss"), "\n", f"   {model}\n", *BIOTITE_LINES[3:]]
    output = read_solid_solution_saturations(solid_solutions_section(*LEADING_LINES, *lines))
    assert [
        solution.model
        for solution in cast(
            "list[SolidSolutionSaturation]", output.get("hypothetical_solid_solution_saturation_states")
        )
    ] == [model]


@pytest.mark.parametrize("trailing", [["\n"], []], ids=["with-trailing-lines", "at-section-end"])
def test_read_solid_solution_saturations_of_none(trailing: list[str]) -> None:
    """
    Ensure that `read_solid_solution_saturations` reads no solid solutions if the section is `None`.

    @param trailing The lines that follow the row
    """
    section = solid_solutions_section("\n", NONE_LINE, *trailing)
    assert read_solid_solution_saturations(section) == {"hypothetical_solid_solution_saturation_states": []}


@pytest.mark.parametrize("lines", [[], LEADING_LINES], ids=["header-only", "blank-lines-only"])
def test_read_solid_solution_saturations_without_solid_solutions(lines: list[str]) -> None:
    """
    Ensure that `read_solid_solution_saturations` raises a `ParserError` at the section's header if it is empty.

    @param lines The lines of the section after its header
    """
    with pytest.raises(ParserError, match=re.escape("no solid solutions found at line 101")):
        _ = read_solid_solution_saturations(solid_solutions_section(*lines))


def test_read_solid_solution_saturations_of_warnings_only() -> None:
    """
    Ensure that `read_solid_solution_saturations` reads no solid solutions if every affinity calculation failed.

    `scripx` writes a warning, but no header, in place of each solid solution whose calculation failed.
    """
    lines = [*LEADING_LINES, *warning_lines("biotite-ss"), *warning_lines("olivine-ss"), "\n"]
    assert read_solid_solution_saturations(solid_solutions_section(*lines)) == {
        "hypothetical_solid_solution_saturation_states": []
    }


def test_read_solid_solution_saturations_skips_warnings() -> None:
    """
    Ensure that `read_solid_solution_saturations` ignores the warnings written in place of failed solid solutions.

    A warning may precede the first solid solution or follow any other.
    """
    lines = [
        "\n",
        *warning_lines("olivine-ss"),
        "\n",
        *BIOTITE_LINES,
        *warning_lines("garnet-ss"),
        "\n",
        *FELDSPAR_LINES,
        *PLAGIOCLASE_LINES,
        *warning_lines("epidote-ss"),
    ]
    output = read_solid_solution_saturations(solid_solutions_section(*lines))
    assert_solid_solutions_match(
        cast("list[SolidSolutionSaturation]", output.get("hypothetical_solid_solution_saturation_states")),
        SOLID_SOLUTIONS,
    )


## The ways a solid solution can be malformed: its lines, and the error, without its location, at its header
MALFORMED_BLOCKS = {
    "blank": ([subheader("feld_bin_marg2-ss"), "\n", "\n"], "no solid solution model found"),
    "no-end-member-table": (
        [*FELDSPAR_LINES[:4], *FELDSPAR_LINES[9:]],
        "no end member table found",
    ),
    "no-saturation-table": (FELDSPAR_LINES[:9], "no saturation states found"),
}


@pytest.mark.parametrize("position", [0, 1, 2], ids=["first", "middle", "last"])
@pytest.mark.parametrize(("lines", "message"), MALFORMED_BLOCKS.values(), ids=MALFORMED_BLOCKS.keys())
def test_read_solid_solution_saturations_rejects_malformed_solid_solution(
    lines: list[str], message: str, position: int
) -> None:
    """
    Ensure that `read_solid_solution_saturations` raises a `ParserError` at the header of a malformed solid solution.

    The error is located in the file, whichever solid solution is malformed.

    @param lines    The lines of the malformed solid solution
    @param message  The expected error message, without its location
    @param position The index of the malformed solid solution
    """
    blocks = [*BLOCK_LINES]
    blocks[position] = lines
    header_index = 1 + len(LEADING_LINES) + sum(len(block_lines) for block_lines in blocks[:position])
    section = solid_solutions_section(*LEADING_LINES, *(line for block_lines in blocks for line in block_lines))
    with pytest.raises(ParserError, match=re.escape(f"{message} at line {100 + header_index + 1}")):
        _ = read_solid_solution_saturations(section)


@pytest.mark.parametrize(
    ("row", "message"),
    [(6, "expected 4 columns, got 3"), (12, "expected 2 columns, got 1"), (13, "expected 2 columns, got 1")],
    ids=["end-member-row", "solid-solution-row", "end-member-saturation-row"],
)
def test_read_solid_solution_saturations_rejects_short_row(row: int, message: str) -> None:
    """
    Ensure that `read_solid_solution_saturations` raises a `ParserError` at the line of a row with too few values.

    @param row     The index of the short row in the lines of the second solid solution
    @param message The expected error message, without its location
    """
    lines = [*FELDSPAR_LINES]
    lines[row] = lines[row].rsplit(maxsplit=1)[0] + "\n"
    section = solid_solutions_section(*LEADING_LINES, *BIOTITE_LINES, *lines)
    line_number = 100 + 1 + len(LEADING_LINES) + len(BIOTITE_LINES) + row + 1
    with pytest.raises(ParserError, match=re.escape(f"{message} at line {line_number}")):
        _ = read_solid_solution_saturations(section)


## The header of a solid solution
SUBHEADER = re.compile(r"^\s*--- (.*) ---\s*$")

## A three-digit exponent written without the `E`, as `1pe11.4` writes it
FORTRAN_EXPONENT = re.compile(r"(?<=\d)([-+]\d{3})$")

## The headers of the sections that may follow the saturation states of hypothetical solid solutions
FOLLOWING_HEADERS = {"Saturation States of Input Generic Ion Exchangers", "Generic Ion Exchangers", "Fugacities"}


def as_float(field: str) -> float:
    """
    Read a value of an EQ3 output independently of the parser.

    @param field The value as written

    @return The value, or NaN if it overflowed
    """
    return float("nan") if "*" in field else float(FORTRAN_EXPONENT.sub(r"E\1", field))


def rows_after(lines: list[str], suffix: str) -> list[str]:
    """
    Find the rows of the table whose column header ends with the given suffix.

    @param lines  The lines of a solid solution
    @param suffix The end of the column header

    @return The rows of the table
    """
    start = next(i for i, line in enumerate(lines) if line.rstrip().endswith(suffix)) + 2
    stop = next((i for i in range(start, len(lines)) if not lines[i].strip()), len(lines))
    return lines[start:stop]


def read_solid_solution_block(name: str, lines: list[str]) -> SolidSolutionSaturation:
    """
    Read a solid solution of an EQ3 output independently of the parser.

    @param name  The name of the solid solution, from its header
    @param lines The lines of the solid solution after its header

    @return The solid solution
    """
    model = next(line.strip() for line in lines if line.strip())
    saturations: list[tuple[str, list[float], SaturationState]] = []
    for row in rows_after(lines, "State"):
        tokens = row.split()
        state = STATUSES.get(tokens[-1], SaturationState.UNDERSATURATED)
        if tokens[-1] in STATUSES:
            tokens = tokens[:-1]
        saturations.append((" ".join(tokens[:-2]), [as_float(value) for value in tokens[-2:]], state))
    (_, (log_qk, affinity), state), *member_saturations = saturations
    members: list[EndMemberSaturation] = []
    for row, (_, (member_qk, member_affinity), member_state) in zip(
        rows_after(lines, "Log activity"), member_saturations, strict=True
    ):
        member, *values = row.rsplit(maxsplit=4)
        x, log_x, log_lambda, log_activity = (as_float(value) for value in values)
        members.append(
            EndMemberSaturation(
                name=member.strip(),
                x=x,
                log_x=log_x,
                log_lambda=log_lambda,
                log_activity=log_activity,
                log_qk=member_qk,
                affinity=member_affinity,
                saturation_state=member_state,
            )
        )
    return SolidSolutionSaturation(
        name=name, model=model, log_qk=log_qk, affinity=affinity, end_members=members, saturation_state=state
    )


def read_solid_solutions_table(lines: list[str]) -> list[SolidSolutionSaturation] | None:
    """
    Read the saturation states of hypothetical solid solutions of an EQ3 output independently of the parser.

    @param lines The lines of the output

    @return The solid solutions, in the order printed, or `None` if the section is absent
    """
    header = header_text(SOLID_SOLUTIONS_HEADER).strip()
    start = next((i for i, line in enumerate(lines) if line.strip() == header), None)
    if start is None:
        return None
    stop = next(
        i
        for i in range(start + 1, len(lines))
        if lines[i].startswith(" - - -") or ((m := SUBHEADER.match(lines[i])) and m[1] in FOLLOWING_HEADERS)
    )
    headers = [(i, m[1]) for i in range(start + 1, stop) if (m := SUBHEADER.match(lines[i]))]
    ends = [i for i, _ in headers[1:]] + [stop]
    return [read_solid_solution_block(name, lines[i + 1 : end]) for (i, name), end in zip(headers, ends, strict=True)]


@pytest.mark.parametrize("output", SUCCESSFUL_OUTPUTS)
def test_parse_eq3_reads_hypothetical_solid_solutions(output: str) -> None:
    """
    Ensure that `parse_eq3` reads the saturation states of hypothetical solid solutions, and none if it is absent.

    EQ3NR prints the section only if `iopt(4) >= 1` and the data file has solid solutions.

    @param output The path of the output file, relative to `DATA_DIR`
    """
    for parsed, lines in zip(parse_outputs(output), problem_lines(read_lines(output)), strict=True):
        expected = read_solid_solutions_table(lines)
        if expected is None:
            assert parsed.hypothetical_solid_solution_saturation_states is None
        else:
            assert_solid_solutions_match(
                cast("list[SolidSolutionSaturation]", parsed.hypothetical_solid_solution_saturation_states), expected
            )
