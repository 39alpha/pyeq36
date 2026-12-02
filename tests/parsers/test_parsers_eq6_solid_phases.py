"""Test the summaries of solid phases and the solid mass balance read by the section-based EQ6 output parser."""

from __future__ import annotations

import re
from typing import TYPE_CHECKING

import msgspec
import pytest

from eq36.parsers.eq6 import (
    Eq6Data,
    read_grand_summary,
    read_solid_mass_balance,
    read_solid_phases,
    read_solid_phases_es,
    read_solid_phases_es_prs,
)
from eq36.parsers.exceptions import ParserError
from eq36.parsers.models import SimpleSolidPhase, SolidMassBalance, SolidPhase
from tests.parsers.common import (
    FORTRAN_EXPONENT,
    header_text,
    make_section,
)
from tests.parsers.test_parsers_eq6 import OUTPUTS, step_lines

if TYPE_CHECKING:
    from collections.abc import Callable

    from eq36.parsers.sections import Section

## The header of the summary of solid phases in the equilibrium system
SOLID_PHASES_HEADER = "Summary of Solid Phases (ES)"


## The column header of a summary of solid phases, as `scripz` writes it (format 1610)
SOLID_PHASE_COLUMNS = "   Phase/End-member            Log moles     Moles        Grams     Volume, cm3\n"


## The rows of the pure phases, as `scripz` writes them (format 1620), including a three-digit exponent
PURE_PHASE_LINES = [
    " Diaspore                        -7.2397   5.7587E-08   3.4545E-06   0.0000E+00\n",
    " Dolomite-ord                    -3.6217   2.3897E-04   4.4067E-02   1.2345-100\n",
]


## A solid solution and its end members, as `scripz` writes them (formats 1630, 1620 and 1640)
SOLID_SOLUTION_LINES = [
    "\n",
    " Smectite-di                     -7.6564   2.2062E-08   9.1363E-06   0.0000E+00\n",
    "   Beidellite-Ca                -10.0139   9.6848E-11   3.5501E-08   0.0000E+00\n",
    "   Montmor-K                     -9.1320   7.3790E-10   2.7474E-07   0.0000E+00\n",
]


## A generic ion exchanger with two sites, which `scripz` separates by a blank line (formats 1630, 1620, 1640 and 1642)
EXCHANGER_LINES = [
    "\n",
    " Exchanger 1                     -1.0000   1.0000E-01   1.0000E+00   0.0000E+00\n",
    "   Na-site1                      -2.0000   1.0000E-02   1.0000E-01   0.0000E+00\n",
    "\n",
    "   K-site2                       -3.0000   1.0000E-03   1.0000E-02   0.0000E+00\n",
]


## The table of masses created and destroyed, which `scripz` writes after the last summary (format 1820)
MASS_TABLE_LINES = [
    "\n",
    "\n",
    "                          Mass, grams       Volume, cm3\n",
    "\n",
    "           Created         4.41867E-02       0.00000E+00\n",
    "           Destroyed       0.00000E+00       0.00000E+00\n",
    "           Net             4.41867E-02       0.00000E+00\n",
    "\n",
    "          These volume totals may be incomplete because of missing\n",
    "          partial molar volume data in the data base.\n",
]


## The solid mass balance in `MASS_TABLE_LINES`
MASS_BALANCE = SolidMassBalance(
    mass_created=4.41867e-02,
    mass_destroyed=0.0,
    mass_change=4.41867e-02,
    volume_created=0.0,
    volume_destroyed=0.0,
    volume_change=0.0,
)


def phase(name: str, values: tuple[float, float, float, float]) -> SimpleSolidPhase:
    """
    Build a simple solid phase.

    @param name   The name of the phase
    @param values The log moles, moles, mass and volume

    @return The phase
    """
    log_moles, moles, mass, volume = values
    return SimpleSolidPhase(name=name, log_moles=log_moles, moles=moles, mass=mass, volume=volume)


def solid_phase(
    name: str, values: tuple[float, float, float, float], end_members: list[SimpleSolidPhase] | None = None
) -> SolidPhase:
    """
    Build a solid phase.

    @param name        The name of the phase
    @param values      The log moles, moles, mass and volume
    @param end_members The end members, or `None` for a pure phase

    @return The phase
    """
    return SolidPhase(**msgspec.structs.asdict(phase(name, values)), end_members=end_members)


## The solid phases in `PURE_PHASE_LINES`, `SOLID_SOLUTION_LINES` and `EXCHANGER_LINES`
SOLID_PHASES = [
    solid_phase("Diaspore", (-7.2397, 5.7587e-08, 3.4545e-06, 0.0)),
    solid_phase("Dolomite-ord", (-3.6217, 2.3897e-04, 4.4067e-02, 1.2345e-100)),
    solid_phase(
        "Smectite-di",
        (-7.6564, 2.2062e-08, 9.1363e-06, 0.0),
        [
            phase("Beidellite-Ca", (-10.0139, 9.6848e-11, 3.5501e-08, 0.0)),
            phase("Montmor-K", (-9.1320, 7.3790e-10, 2.7474e-07, 0.0)),
        ],
    ),
    solid_phase(
        "Exchanger 1",
        (-1.0, 0.1, 1.0, 0.0),
        [phase("Na-site1", (-2.0, 0.01, 0.1, 0.0)), phase("K-site2", (-3.0, 0.001, 0.01, 0.0))],
    ),
]


def solid_phases_section(*lines: str) -> Section[Eq6Data]:
    """
    Build a summary of solid phases, starting at index 100, from the lines after its header.

    @param lines The lines of the section after its header

    @return The section
    """
    return make_section(SOLID_PHASES_HEADER, *lines)


## The lines of a summary of solid phases with every kind of phase, after its header
SOLID_PHASE_TABLE = ["\n", SOLID_PHASE_COLUMNS, "\n", *PURE_PHASE_LINES, *SOLID_SOLUTION_LINES, *EXCHANGER_LINES]


@pytest.mark.parametrize("trailing", [MASS_TABLE_LINES, ["\n", "\n"], []], ids=["mass-table", "blank", "section-end"])
def test_read_solid_phases(trailing: list[str]) -> None:
    """
    Ensure that `read_solid_phases` reads pure phases, and solid solutions and exchangers with their end members.

    The end members of an exchanger continue after the blank line between its sites. The table ends at the solid mass
    balance, which is read if it follows the table, or at the end of the section.

    @param trailing The lines after the table
    """
    mass_balance = MASS_BALANCE if trailing is MASS_TABLE_LINES else None
    assert read_solid_phases(solid_phases_section(*SOLID_PHASE_TABLE, *trailing)) == (SOLID_PHASES, mass_balance)


def test_read_solid_phases_of_none_table() -> None:
    """Ensure that `read_solid_phases` returns no phases if the table is `None` (format 1650), and the mass balance."""
    section = solid_phases_section("\n", SOLID_PHASE_COLUMNS, "\n", " None\n", *MASS_TABLE_LINES)
    assert read_solid_phases(section) == ([], MASS_BALANCE)


@pytest.mark.parametrize(
    ("reader", "key"),
    [
        (read_solid_phases_es, "summary_of_solid_phases_es"),
        (read_solid_phases_es_prs, "summary_of_solid_phases_es_prs"),
        (read_grand_summary, "grand_summary_of_solid_phases"),
    ],
    ids=["es", "es-prs", "grand-summary"],
)
@pytest.mark.parametrize("mass_table", [True, False], ids=["mass-table", "no-mass-table"])
def test_read_solid_phase_summaries(
    reader: Callable[[Section[Eq6Data]], Eq6Data],
    key: str,
    mass_table: bool,
) -> None:
    """
    Ensure that each reader of a summary of solid phases returns its phases under its key.

    The solid mass balance is returned only if it follows the phases.

    @param reader     The reader of the summary
    @param key        The key under which the reader returns the phases
    @param mass_table Whether the solid mass balance follows the table
    """
    trailing = MASS_TABLE_LINES if mass_table else []
    output = reader(solid_phases_section(*SOLID_PHASE_TABLE, *trailing))
    expected = {key: SOLID_PHASES}
    assert output == ({**expected, "solid_mass_balance": MASS_BALANCE} if mass_table else expected)


def test_read_solid_phases_rejects_missing_column_header() -> None:
    """Ensure that `read_solid_phases` raises a `ParserError`, located at the section's header, without a table."""
    with pytest.raises(ParserError, match=re.escape("no solid phase data found at line 101")):
        _ = read_solid_phases(solid_phases_section("\n", *PURE_PHASE_LINES))


def test_read_solid_phases_rejects_end_member_without_phase() -> None:
    """Ensure that `read_solid_phases` raises a `ParserError`, at its line, for an end member before any phase."""
    lines = ["\n", SOLID_PHASE_COLUMNS, "\n", *SOLID_SOLUTION_LINES[2:]]
    message = "end_member 'Beidellite-Ca' does not follow a solid phase at line 105"
    with pytest.raises(ParserError, match=re.escape(message)):
        _ = read_solid_phases(solid_phases_section(*lines))


def test_read_solid_phases_rejects_unexpected_indentation() -> None:
    """Ensure that `read_solid_phases` raises a `ParserError`, at its line, for a row indented as neither."""
    lines = [*SOLID_PHASE_TABLE[:3], "  Diaspore   -7.2397   5.7587E-08   3.4545E-06   0.0000E+00\n"]
    message = "expected a solid phase or end_member, got 'Diaspore   -7.2397   5.7587E-08   3.4545E-06   0.0000E+00'"
    with pytest.raises(ParserError, match=re.escape(f"{message} at line 105")):
        _ = read_solid_phases(solid_phases_section(*lines))


@pytest.mark.parametrize("line", [0, 1], ids=["first", "second"])
def test_read_solid_phases_rejects_short_rows(line: int) -> None:
    """
    Ensure that `read_solid_phases` raises a `ParserError`, at its line, for a row with too few values.

    @param line The index of the row in `PURE_PHASE_LINES` that is short
    """
    rows = list(PURE_PHASE_LINES)
    rows[line] = rows[line].rsplit(maxsplit=1)[0] + "\n"
    with pytest.raises(ParserError, match=re.escape(f"expected 4 columns, got 3 at line {105 + line}")):
        _ = read_solid_phases(solid_phases_section("\n", SOLID_PHASE_COLUMNS, "\n", *rows))


def read_solid_phases_table(lines: list[str], header: str) -> list[SolidPhase] | None:
    """
    Read a summary of solid phases of a step of an EQ6 output independently of the parser.

    Rows indented by one space are phases, and rows indented by three spaces are end members of the last phase.

    @param lines  The lines of the step
    @param header The text of the header of the summary

    @return The phases, or `None` if the step does not print the summary
    """
    start = next((i for i, line in enumerate(lines) if line.strip() == header_text(header).strip()), None)
    if start is None:
        return None
    groups: list[tuple[SimpleSolidPhase, list[SimpleSolidPhase]]] = []
    for line in lines[start + 1 :]:
        if "---" in line or line.strip().startswith("Mass, grams"):
            break
        if not line.strip() or line.strip() == "None" or line.strip().endswith("Volume, cm3"):
            continue
        name, *values = line.rsplit(maxsplit=4)
        log_moles, moles, mass, volume = (float(FORTRAN_EXPONENT.sub(r"E\1", value)) for value in values)
        row = phase(name.strip(), (log_moles, moles, mass, volume))
        if len(line) - len(line.lstrip()) == 1:
            groups.append((row, []))
        else:
            groups[-1][1].append(row)
    return [SolidPhase(**msgspec.structs.asdict(row), end_members=members or None) for row, members in groups]


## The headers of the summaries of solid phases, by the key of the summary in the output
SOLID_PHASE_SUMMARIES = {
    "summary_of_solid_phases_es": SOLID_PHASES_HEADER,
    "summary_of_solid_phases_es_prs": "Summary of Solid Phases (ES + PRS)",
    "grand_summary_of_solid_phases": "Grand Summary of Solid Phases (ES + PRS + Reactants)",
}


@pytest.mark.parametrize("key", list(SOLID_PHASE_SUMMARIES))
@pytest.mark.parametrize("output", OUTPUTS)
def test_parse_eq6_reads_summaries_of_solid_phases(output: str, key: str) -> None:
    """
    Ensure that `parse_eq6` reads each summary of solid phases of each step, and none for a summary that is not printed.

    @param output The path of the output file, relative to `DATA_DIR`
    @param key    The key of the summary
    """
    for step, lines in step_lines(output):
        expected = read_solid_phases_table(lines, SOLID_PHASE_SUMMARIES[key])
        phases = getattr(step, key)
        if expected is None:
            assert phases is None
            continue
        assert phases is not None
        assert [(p.name, [m.name for m in p.end_members or []]) for p in phases] == [
            (p.name, [m.name for m in p.end_members or []]) for p in expected
        ]
        for got, want in zip(phases, expected, strict=True):
            for got_row, want_row in zip(
                [got, *(got.end_members or [])], [want, *(want.end_members or [])], strict=True
            ):
                assert msgspec.structs.astuple(got_row)[1:5] == pytest.approx(
                    msgspec.structs.astuple(want_row)[1:5], rel=1e-12
                )


def test_read_solid_mass_balance() -> None:
    """Ensure that `read_solid_mass_balance` reads the mass and volume created, destroyed and net, from its header."""
    section = solid_phases_section(*MASS_TABLE_LINES)
    start = next(i for i, line in enumerate(section.lines) if "Mass, grams" in line)
    assert read_solid_mass_balance(section, start) == MASS_BALANCE


@pytest.mark.parametrize("row", ["Created", "Destroyed", "Net"])
def test_read_solid_mass_balance_rejects_missing_row(row: str) -> None:
    """
    Ensure that `read_solid_mass_balance` raises a `ParserError`, located at its first row, without one of its rows.

    @param row The name of the row that is removed
    """
    section = solid_phases_section(*(line for line in MASS_TABLE_LINES if line.split()[:1] != [row]))
    start = next(i for i, line in enumerate(section.lines) if "Mass, grams" in line)
    first = next(i for i in range(start + 1, len(section.lines)) if section.lines[i].strip())
    message = f"failed to find solid mass balance rows: {[row]!r} at line {100 + first + 1}"
    with pytest.raises(ParserError, match=re.escape(message)):
        _ = read_solid_mass_balance(section, start)


## The rows of the solid mass balance in an EQ6 output, as `scripz` writes them (format 1820)
MASS_BALANCE_ROW = re.compile(r"^\s+(Created|Destroyed|Net)\s+(\S+)\s+(\S+)\s*$")


@pytest.mark.parametrize("output", OUTPUTS)
def test_parse_eq6_reads_solid_mass_balance(output: str) -> None:
    """
    Ensure that `parse_eq6` reads the solid mass balance of each step, whichever summary of solid phases it follows.

    @param output The path of the output file, relative to `DATA_DIR`
    """
    for step, lines in step_lines(output):
        rows = {m[1]: (float(m[2]), float(m[3])) for line in lines if (m := MASS_BALANCE_ROW.match(line.rstrip("\n")))}
        balance = step.solid_mass_balance
        assert balance is not None
        assert rows == {
            "Created": pytest.approx((balance.mass_created, balance.volume_created), rel=1e-12),
            "Destroyed": pytest.approx((balance.mass_destroyed, balance.volume_destroyed), rel=1e-12),
            "Net": pytest.approx((balance.mass_change, balance.volume_change), rel=1e-12),
        }
