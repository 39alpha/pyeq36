# ruff: noqa: SLF001
"""
Test the EQ6 output parser, `eq36.parsers.eq6.Eq6OutputParser`.

The readers specific to EQ6 are tested against small, hand-built blocks in the
layout of compact-format EQ6 output files. The parser as a whole is tested
against the EQ6 output files in `tests/data/parsers`, and the first step of the
reaction path is compared with the output of the EQ3 run from which it starts.
"""

from __future__ import annotations

import io
import re
from dataclasses import dataclass
from itertools import pairwise
from pathlib import Path
from typing import TYPE_CHECKING

import numpy as np
import pytest

from eq36.parsers.eq3 import Eq3OutputParser
from eq36.parsers.eq6 import Eq6OutputParser
from eq36.parsers.exceptions import ParserError

if TYPE_CHECKING:
    from collections.abc import Callable

    from eq36.parsers.eq6 import Eq6Output

## The directory containing the EQ3/6 output files
DATA_DIR = Path(__file__).parent.parent / "data" / "parsers"

## The EQ6 output files of the EQ3/6 test suite, rerun from compact-format inputs
EQ36_OUTPUTS = sorted((DATA_DIR / "compact").rglob("*.6o"))

## The outputs that `Eq6OutputParser` cannot parse, relative to `DATA_DIR / "compact"`, by the reason (see `PARSERS`)
EQ36_XFAILS = {
    "kinetic run, whose Time= block precedes the temperature": {
        "eq6/cmp/crisqtz.6o",
        "eq6/cmp/j13wtuff.6o",
        "eq6/cmp/pptcal.6o",
        "eq6/cmp/pptqtz.6o",
        "eq6/cmp/pptqtza.6o",
        "eq6/ymp/crisqtz.6o",
        "eq6/ymp/j13wtuff.6o",
        "eq6/ymp/pptcal.6o",
        "eq6/ymp/pptqtz.6o",
        "eq6/ymp/pptqtza.6o",
    },
    "species or reactant names with spaces": {
        "eq6/cmp/j13wsf.6o",
        "eq6/cmp/j13wtitr.6o",
        "eq6/cmp/rwtitr.6o",
        "eq6/cmp/swtitr.6o",
        "eq6/cmp/swxrca.6o",
        "eq6/cmp/swxrcaft.6o",
        "eq6/hmw/fwbrmix.6o",
        "eq6/ymp/j13wsf.6o",
        "eq6/ymp/j13wtitr.6o",
        "eq6/ymp/rwtitr.6o",
        "eq6/ymp/swtitr.6o",
        "eq6/ymp/swxrca.6o",
        "eq6/ymp/swxrcaft.6o",
    },
    "read_product_phases crosses a step boundary when fugacities are not printed": {
        "eq6/cmp/heatsw.6o",
        "eq6/ymp/heatsw.6o",
    },
    "IndexError, mostly from the pH block without redox; some undiagnosed": {
        "eq6/cmp/dedolo.6o",
        "eq6/cmp/heatswfl.6o",
        "eq6/cmp/micro.6o",
        "eq6/cmp/microft.6o",
        "eq6/cmp/pptmins.6o",
        "eq6/fmt/c4pgwbN2.6o",
        "eq6/fmt/f24vc7b3.6o",
        "eq6/fmt/f24vc7k4.6o",
        "eq6/fmt/f24vc7m.6o",
        "eq6/fmt/gypnaclx.6o",
        "eq6/hmw/calhal.6o",
        "eq6/hmw/evapsw.6o",
        "eq6/hmw/evswgyha.6o",
        "eq6/hmw/gypanhy.6o",
        "eq6/hmw/mgso4.6o",
        "eq6/hmw/swv1sxk.6o",
        "eq6/ymp/dedolo.6o",
        "eq6/ymp/micro.6o",
        "eq6/ymp/microft.6o",
        "eq6/ymp/pptmins.6o",
        "eq6/ypf/calhal90.6o",
        "eq6/ypf/evapsw60.6o",
    },
    "fugacities are not printed, so read_fugacities swallows later steps": {
        "eq6/cmp/pyrsw.6o",
        "eq6/ymp/pyrsw.6o",
    },
}

## The line opening each printed Xi step of the reaction path
XI_LINE = re.compile(r"^\s+Xi=\s")

## The line reporting the normal termination of the reaction path
NORMAL_TERMINATION = "          --- The reaction path has terminated normally ---"

## The line reporting the early termination of the reaction path
EARLY_TERMINATION = "          --- The reaction path has terminated early ---"

## The bulk properties of the aqueous solution, followed by the more precise masses and the alkalinity
BULK_PROPERTIES_BLOCK = (
    "                    Oxygen fugacity= 1.00000E-03 bars",
    "                Log oxygen fugacity= -3.0000",
    "",
    "                  Activity of water= 0.99961",
    "              Log activity of water= -1.70042E-04",
    "",
    "             Mole fraction of water= 0.99960",
    "         Log mole fraction of water= -1.74877E-04",
    "",
    "      Activity coefficient of water= 1.0000",
    "  Log activity coefficient of water= 4.83551E-06",
    "",
    "                Osmotic coefficient= 0.97215",
    " Stoichiometric osmotic coefficient= 0.55606",
    "",
    "                  Sum of molalities= 1.00000E-02",
    "   Sum of stoichiometric molalities= 1.00000E-01",
    "",
    "                 Ionic strength (I)= 1.00000E-03 molal",
    "      Stoichiometric ionic strength= 0.00000E+00 molal",
    "",
    "                Ionic asymmetry (J)= 5.00264E-04 molal",
    "     Stoichiometric ionic asymmetry= -5.92700E-03 molal",
    "",
    "                       Solvent mass= 50.000 g",
    "                 Solutes (TDS) mass= 6.82233E-02 g",
    "              Aqueous solution mass= 50.068 g",
    "",
    "                   Solvent fraction= 0.99864 kg.H2O/kg.sol",
    "                    Solute fraction= 1.36261E-03 kg.tds/kg.sol",
    "",
    "      Total dissolved solutes (TDS)= 1362.6 mg/kg.sol",
    "",
    "",
    "",
    "           --- More Precise Aqueous Phase Masses ---",
    "",
    "                       Solvent mass= 50.000000 g",
    "                 Solutes (TDS) mass= 6.82232799E-02 g",
    "              Aqueous solution mass= 50.068223 g",
    "",
    "",
    "",
    "",
    "      Alkalinity is not defined at 200.000 C.",
    "      It is only defined in the temperature range 0-50 C.",
)

## The charge balance of the aqueous solution
CHARGE_BALANCE_BLOCK = (
    "        --- Aqueous Solution Charge Balance ---",
    "",
    "          Actual Charge imbalance= -6.5778E-15 eq",
    "        Expected Charge imbalance= -6.5733E-15 eq",
    "               Charge discrepancy= -4.5103E-18 eq",
    "              Sigma |equivalents|=  6.5795E-04 eq",
    "",
    "          Actual Charge imbalance= -1.3138E-13 eq/kg.solu",
    "        Expected Charge imbalance= -6.5643E-15 eq/kg.solu",
    "               Charge discrepancy= -4.5041E-18 eq/kg.solu",
    "              Sigma |equivalents|=  6.5705E-04 eq/kg.solu",
    "",
    "      Relative charge discrepancy= -6.8551E-15",
    "",
)


def parser(*lines: str) -> Eq6OutputParser:
    """
    Construct an `Eq6OutputParser` reading the given lines.

    @param lines The lines, without line endings

    @return The parser
    """
    return Eq6OutputParser(io.StringIO("".join(f"{line}\n" for line in lines)))


def composition_block(header: str, columns: str, *rows: str) -> tuple[str, ...]:
    """
    Construct a composition block of the aqueous solution.

    @param header  The header of the block
    @param columns The column headings of the table
    @param rows    The rows of the table

    @return The lines of the block
    """
    return (f"           --- {header} ---", "", f"   {columns}", "", *rows, "", "next")


@dataclass(frozen=True)
class Expected:
    """The expected values parsed from the EQ6 output file of a case."""

    ## The number of steps of the reaction path
    num_steps: int
    ## The temperature, in °C
    temperature: float
    ## The pH, on the NBS scale, of the first step
    first_ph: float
    ## The pH, on the NBS scale, of the last step
    last_ph: float
    ## The log oxygen fugacity of the last step
    last_log_fo2: float
    ## The number of aqueous species of the first step
    first_num_aqueous_species: int
    ## The number of aqueous species of the last step
    last_num_aqueous_species: int
    ## The affinity, in kcal, of the overall irreversible reaction of the first step
    first_overall_affinity: float
    ## The affinity, in kcal, of the overall irreversible reaction of the last step
    last_overall_affinity: float
    ## The mass, in grams, of solids created by the last step
    last_solid_mass_created: float
    ## The net change, in grams, of the mass of solids by the last step
    last_solid_mass_change: float


## The expected values for each case, i.e. directory, of compact-format EQ3/6 output files
EXPECTED = {
    "200": Expected(
        num_steps=424,
        temperature=200.0,
        first_ph=2.5459,
        last_ph=6.7168,
        last_log_fo2=-51.259,
        first_num_aqueous_species=123,
        last_num_aqueous_species=127,
        first_overall_affinity=65.594,
        last_overall_affinity=1.762,
        last_solid_mass_created=22.6757,
        last_solid_mass_change=2.6757,
    ),
    "250": Expected(
        num_steps=375,
        temperature=250.0,
        first_ph=2.5549,
        last_ph=6.3215,
        last_log_fo2=-44.962,
        first_num_aqueous_species=124,
        last_num_aqueous_species=128,
        first_overall_affinity=66.648,
        last_overall_affinity=1.1145,
        last_solid_mass_created=22.6796,
        last_solid_mass_change=2.67958,
    ),
}


@dataclass(frozen=True)
class Precipitates:
    """The solids precipitated as of a step of the reaction path."""

    ## The index of the step
    step: int
    ## The names of the precipitated pure solids
    pure_solids: list[str]
    ## The names of the precipitated solid solutions
    solid_solutions: list[str]
    ## The mass, in grams, of solids created
    mass_created: float
    ## The mass, in grams, of solids destroyed
    mass_destroyed: float
    ## The net change, in grams, of the mass of solids
    mass_change: float


## The solids precipitated as of selected steps of the reaction path of each case
PRECIPITATES = {
    "200": [
        Precipitates(0, [], [], 0.0, 0.0, 0.0),
        Precipitates(13, ["hematite"], [], 4.14981e-11, 2.44626e-07, -2.44584e-07),
        Precipitates(97, ["hematite"], ["talc-ss"], 0.0041396, 0.0107527, -0.00661308),
        Precipitates(107, ["hematite"], ["serpentine-ss", "talc-ss"], 0.0121262, 0.0166993, -0.00457313),
        Precipitates(256, ["hematite", "magnetite"], ["serpentine-ss", "talc-ss"], 0.256186, 0.229253, 0.0269328),
        Precipitates(270, ["magnetite"], ["serpentine-ss", "talc-ss"], 0.324796, 0.292082, 0.0327141),
        Precipitates(332, ["magnetite"], ["serpentine-ss"], 2.46971, 2.17138, 0.298327),
    ],
    "250": [
        Precipitates(0, [], [], 0.0, 0.0, 0.0),
        Precipitates(7, ["hematite"], [], 2.27141e-11, 1.66461e-07, -1.66439e-07),
        Precipitates(81, ["hematite"], ["serpentine-ss"], 0.00393931, 0.0102326, -0.00629332),
        Precipitates(90, ["hematite"], ["serpentine-ss", "talc-ss"], 0.0109385, 0.0164508, -0.00551227),
        Precipitates(219, ["hematite", "magnetite"], ["serpentine-ss", "talc-ss"], 0.246305, 0.221933, 0.0243718),
        Precipitates(233, ["magnetite"], ["serpentine-ss", "talc-ss"], 0.314243, 0.284304, 0.029939),
        Precipitates(301, ["magnetite"], ["serpentine-ss"], 2.59509, 2.28514, 0.309956),
    ],
}


@pytest.fixture(scope="module", params=sorted(EXPECTED))
def case(request: pytest.FixtureRequest) -> str:
    """
    Provide the name of each case, i.e. directory, of compact-format EQ3/6 output files.

    @param request The pytest fixture request, whose `param` is the name of the case

    @return The name of the case
    """
    return str(request.param)


@pytest.fixture(scope="module")
def expected(case: str) -> Expected:
    """
    Provide the expected values for the case.

    @param case The name of the case

    @return The expected values
    """
    return EXPECTED[case]


@pytest.fixture(scope="module")
def path(case: str) -> list[Eq6Output]:
    """
    Parse the EQ6 output file of the case.

    @param case The name of the case

    @return The reaction path
    """
    return Eq6OutputParser(DATA_DIR / case / "problem.6o").parse().path


@pytest.mark.parametrize("as_type", [str, Path], ids=["str", "path"])
def test_reads_file_by_path(tmp_path: Path, as_type: type[str | Path]) -> None:
    """
    Ensure that the parser reads the file at a path, given as a `str` or `Path`, and starts with an empty path.

    @param tmp_path A temporary directory in which to write the file
    @param as_type  The type of the path
    """
    file = tmp_path / "problem.6o"
    _ = file.write_text("first\nsecond\n")
    p = Eq6OutputParser(as_type(file))
    assert p.lines == ["first\n", "second\n"]
    assert p.path == []
    assert p._xi == 0.0
    assert p._log_xi == 0.0


def test_reads_problem_6o_by_default(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """
    Ensure that the parser reads `problem.6o` in the current directory by default.

    @param tmp_path    A temporary directory in which to write the file
    @param monkeypatch The pytest monkeypatch fixture
    """
    _ = (tmp_path / "problem.6o").write_text("first\n")
    monkeypatch.chdir(tmp_path)
    assert Eq6OutputParser().lines == ["first\n"]


def test_rejects_missing_file(tmp_path: Path) -> None:
    """
    Ensure that the parser raises a `ParserError`, caused by a `FileNotFoundError`, if the file does not exist.

    @param tmp_path A temporary directory in which the file does not exist
    """
    with pytest.raises(ParserError, match="failed to open 6o file") as excinfo:
        _ = Eq6OutputParser(tmp_path / "missing.6o")
    assert isinstance(excinfo.value.__cause__, FileNotFoundError)


@pytest.mark.parametrize(
    ("columns", "row"),
    [
        ("Element      mg/kg.sol    Molality", "     Na        2.29584E+01  1.00000E-03"),
        (
            "Element        mg/L       mg/kg.sol    Molarity     Molality",
            "     Na        2.20000E+01  2.29584E+01  9.98637E-07  1.00000E-03",
        ),
    ],
    ids=["mass-fraction", "concentration"],
)
def test_read_elemental_composition(columns: str, row: str) -> None:
    """
    Ensure that `read_elemental_composition` reads the log molality and mass fraction of each element.

    The table may, or may not, include the concentrations per unit volume.

    @param columns The column headings of the table
    @param row     The row of the table
    """
    p = parser(*composition_block("Elemental Composition of the Aqueous Solution", columns, row))
    p.read_elemental_composition()
    assert p._elements == [
        {"name": "Na", "log_molality": pytest.approx(-3.0), "mass_fraction": pytest.approx(2.29584e-5)}
    ]
    assert p.line() == "\n"


@pytest.mark.parametrize(
    ("method", "header"),
    [
        (Eq6OutputParser.read_numerical_composition, "Numerical Composition of the Aqueous Solution"),
        (Eq6OutputParser.read_sensible_composition, "Sensible Composition of the Aqueous Solution"),
    ],
    ids=["numerical", "sensible"],
)
@pytest.mark.parametrize(
    ("columns", "row"),
    [
        ("Species                  mg/kg.sol    Molality", " Na+                       2.29584E+01  1.00000E-03"),
        (
            "Species                  mg/L       mg/kg.sol    Molarity     Molality",
            " Na+                       2.20000E+01  2.29584E+01  9.98637E-07  1.00000E-03",
        ),
    ],
    ids=["mass-fraction", "concentration"],
)
def test_read_species_composition(
    method: Callable[[Eq6OutputParser], None],
    header: str,
    columns: str,
    row: str,
) -> None:
    """
    Ensure that the readers of the species compositions advance past the composition table.

    The table may, or may not, include the concentrations per unit volume.

    @param method  The reader
    @param header  The header of the composition block
    @param columns The column headings of the table
    @param row     The row of the table
    """
    p = parser(*composition_block(header, columns, row))
    method(p)
    assert p.line_num == 5


@pytest.mark.parametrize(
    ("method", "header", "column"),
    [
        (Eq6OutputParser.read_elemental_composition, "Elemental Composition of the Aqueous Solution", "Element"),
        (Eq6OutputParser.read_numerical_composition, "Numerical Composition of the Aqueous Solution", "Species"),
        (Eq6OutputParser.read_sensible_composition, "Sensible Composition of the Aqueous Solution", "Species"),
    ],
    ids=["elemental", "numerical", "sensible"],
)
def test_read_composition_rejects_unknown_columns(
    method: Callable[[Eq6OutputParser], None],
    header: str,
    column: str,
) -> None:
    """
    Ensure that the readers of the compositions raise a `ParserError` for tables with unknown columns.

    @param method The reader
    @param header The header of the composition block
    @param column The heading of the first column
    """
    p = parser(*composition_block(header, f"{column}   mol/L", " Na  1.0"))
    with pytest.raises(ParserError, match="expected a table header"):
        method(p)


def test_read_bulk_properties() -> None:
    """Ensure that `read_bulk_properties` reads the bulk properties, taking the masses from the more precise values."""
    p = parser(*BULK_PROPERTIES_BLOCK)
    p.read_bulk_properties()
    assert p._log_fo2 == pytest.approx(-3.0)
    assert p._log_activity_water == pytest.approx(-1.70042e-4)
    assert p._mole_fraction_water == pytest.approx(0.9996)
    assert p._log_activity_coefficient_water == pytest.approx(4.83551e-6)
    assert p._osmotic_coefficient == pytest.approx(0.97215)
    assert p._stoichiometric_osmotic_coefficient == pytest.approx(0.55606)
    assert p._log_sum_molalities == pytest.approx(-2.0)
    assert p._log_sum_stoichiometric_molalities == pytest.approx(-1.0)
    assert p._log_ionic_strength == pytest.approx(-3.0)
    assert np.isneginf(p._log_stoichiometric_ionic_strength)
    assert p._ionic_asymmetry == pytest.approx(5.00264e-4)
    assert p._stoichiometric_ionic_asymmetry == pytest.approx(-5.927e-3)
    assert p._solvent_fraction == pytest.approx(0.99864)
    assert p._solute_fraction == pytest.approx(1.36261e-3)
    assert p._tds == pytest.approx(1362.6)
    assert p._solvent_mass == pytest.approx(50.0)
    assert p._solute_mass == pytest.approx(6.82232799e-2, rel=1e-9)
    assert p._solution_mass == pytest.approx(50.068223, rel=1e-9)
    assert p._extended_alkalinity is None


@pytest.mark.parametrize(("name", "expected"), [("O2(g)", False), ("O2", True), ("H+", True)])
def test_include_aqueous_species(name: str, expected: bool) -> None:
    """
    Ensure that `include_aqueous_species` excludes only `O2(g)`.

    @param name     The name of the species
    @param expected Whether the species is included
    """
    assert parser().include_aqueous_species(name) is expected


def test_read_charge_balance() -> None:
    """Ensure that `read_charge_balance` reads the charge balance, in equivalents, of the aqueous solution."""
    p = parser(*CHARGE_BALANCE_BLOCK)
    p.read_charge_balance()
    assert p._charge_imbalance == pytest.approx(-6.5778e-15)
    assert p._expected_charge_imbalance == pytest.approx(-6.5733e-15)
    assert p._charge_discrepancy == pytest.approx(-4.5103e-18)
    assert p._sigma == pytest.approx(6.5795e-4)
    assert p.line_num == len(CHARGE_BALANCE_BLOCK) - 1


def test_read_solid_solutions() -> None:
    """Ensure that `_read_solid_solutions` reads the saturation states of solid solutions and the product phases."""
    p = parser(
        "           --- Saturation States of Solid Solutions ---",
        "",
        "       Phase                      Log Q/K    Affinity, kcal",
        "",
        "     talc-ss                     -0.00000     -0.00000     SATD",
        "",
        "           --- Solid Solution Product Phases ---",
        "",
        "",
        "                --- talc-ss ---",
        "",
        "    Component                    x           Log x   Log lambda  Log activity",
        "",
        " talc                        1.0000E+00      0.0000      0.0000      0.0000",
        "",
        "    Mineral                       Log Q/K         Aff, kcal    State",
        "",
        " talc-ss                            -0.0000         -0.0000   SATD",
        "   talc                             -0.0000         -0.0000   SATD",
        "",
        "                     --- Fugacities ---",
    )
    p._read_solid_solutions()
    talc = p._solid_solutions["talc-ss"]
    assert talc.log_qk == 0.0
    assert list(talc.end_members) == ["talc"]
    assert talc.end_members["talc"].x == 1.0


def test_read_solid_solutions_skips_summary() -> None:
    """Ensure that `_read_solid_solutions` reads nothing if solid solutions are suppressed."""
    p = parser("           --- Summary of Saturated and Supersaturated Phases ---", "")
    p._read_solid_solutions()
    assert p._solid_solutions == {}
    assert p.line_num == 0


def test_read_solid_solutions_rejects_unexpected_header() -> None:
    """Ensure that `_read_solid_solutions` raises a `ParserError` naming an unexpected header."""
    p = parser("           --- Unexpected Header ---")
    with pytest.raises(ParserError, match="got 'Unexpected Header' at line 0"):
        p._read_solid_solutions()


def test_parse_step() -> None:
    """Ensure that `parse_step` appends the step to the path and resets the accumulated data."""
    p = Eq6OutputParser(DATA_DIR / "200" / "problem.6o")
    assert p.advance_to_xi_step()
    assert p.parse_step() is p
    assert len(p.path) == 1
    step = p.path[0]
    assert np.isneginf(step["log_xi"])
    assert step["temperature"] == pytest.approx(200.0)
    assert step["pressure"] == pytest.approx(300.0)
    assert p._xi == 0.0
    assert p._log_xi == 0.0
    assert np.isnan(p._temperature)
    assert p._elements == []
    assert p._pure_solids == {}


def test_parse_step_wraps_errors() -> None:
    """Ensure that `parse_step` raises a `ParserError` reporting the line at which parsing failed."""
    p = parser(" Temperature= 200.00 C")
    with pytest.raises(ParserError, match="failed to parse EQ6 output at line 0"):
        _ = p.parse_step()
    assert p.path == []


def test_check_path_termination_accepts_normal_termination() -> None:
    """Ensure that `check_path_termination` accepts a reaction path that terminated normally."""
    p = parser("header", NORMAL_TERMINATION, "", " Normal exit")
    p.line_num = len(p.lines)
    p.check_path_termination()
    assert p.line_num == 1


def test_check_path_termination_rejects_early_termination() -> None:
    """Ensure that `check_path_termination` raises a `ParserError` if the reaction path terminated early."""
    p = parser("header", EARLY_TERMINATION)
    p.line_num = len(p.lines)
    with pytest.raises(ParserError, match="eq6 reaction path terminated early"):
        p.check_path_termination()


def test_check_path_termination_rejects_missing_status() -> None:
    """Ensure that `check_path_termination` raises a `ParserError` if the termination status is missing."""
    p = parser("header", "no status here")
    p.line_num = len(p.lines)
    with pytest.raises(ParserError, match="no reaction path termination status found"):
        p.check_path_termination()


def test_parse_without_steps() -> None:
    """Ensure that `parse` checks the termination status even if there are no steps."""
    p = parser("header", NORMAL_TERMINATION)
    assert p.parse() is p
    assert p.path == []


def test_parse_rejects_early_termination() -> None:
    """Ensure that `parse` raises a `ParserError` if the reaction path terminated early."""
    with pytest.raises(ParserError, match="eq6 reaction path terminated early"):
        _ = parser("header", EARLY_TERMINATION).parse()


def test_parse_rejects_missing_separator() -> None:
    """Ensure that `parse` raises a `ParserError` if the path separator following `Stepping to Xi` is missing."""
    p = parser(" Stepping to Xi=  0.0000E+00", "                    Xi=  0.00000E+00", NORMAL_TERMINATION)
    with pytest.raises(ParserError, match="expected path separator after Stepping to Xi"):
        _ = p.parse()


def test_parses_every_step(path: list[Eq6Output], expected: Expected) -> None:
    """
    Ensure that the parser reads every step of the reaction path, in order of increasing reaction progress.

    @param path     The reaction path
    @param expected The expected values
    """
    assert len(path) == expected.num_steps
    assert np.isneginf(path[0]["log_xi"])
    assert path[-1]["log_xi"] == pytest.approx(np.log10(0.120535))
    assert all(a["log_xi"] <= b["log_xi"] for a, b in pairwise(path))


def test_parses_conditions(path: list[Eq6Output], expected: Expected) -> None:
    """
    Ensure that the parser reads the temperature, pressure, oxygen fugacity and pH of the first and last steps.

    @param path     The reaction path
    @param expected The expected values
    """
    first, last = path[0], path[-1]
    assert first["temperature"] == pytest.approx(expected.temperature)
    assert last["temperature"] == pytest.approx(expected.temperature)
    assert first["pressure"] == pytest.approx(300.0)
    assert last["pressure"] == pytest.approx(300.0)
    assert first["log_fo2"] == pytest.approx(-3.0)
    assert last["log_fo2"] == pytest.approx(expected.last_log_fo2)
    assert first["ph"] == pytest.approx(expected.first_ph)
    assert last["ph"] == pytest.approx(expected.last_ph)


def test_parses_collections(path: list[Eq6Output], expected: Expected) -> None:
    """
    Ensure that the parser reads each element, species and phase of the first and last steps.

    @param path     The reaction path
    @param expected The expected values
    """
    first, last = path[0], path[-1]
    assert len(first["elements"]) == len(last["elements"]) == 16
    assert len(first["aqueous_species"]) == expected.first_num_aqueous_species
    assert len(last["aqueous_species"]) == expected.last_num_aqueous_species
    assert all(species["name"] != "O2(g)" for species in first["aqueous_species"])
    assert len(first["gases"]) == len(last["gases"]) == 11
    assert len(first["pure_solids"]) == 143
    assert len(last["pure_solids"]) == 144
    assert len(first["solid_solutions"]) == len(last["solid_solutions"]) == 27


def test_parses_reactants(path: list[Eq6Output], expected: Expected) -> None:
    """
    Ensure that the parser reads the reactants and the affinity of the overall irreversible reaction.

    @param path     The reaction path
    @param expected The expected values
    """
    first, last = path[0], path[-1]
    assert [reactant["name"] for reactant in first["reactants"]] == ["olivine-ss"]
    assert first["overall_affinity"] == pytest.approx(expected.first_overall_affinity)
    assert last["overall_affinity"] == pytest.approx(expected.last_overall_affinity)


def test_parses_solid_mass_totals(path: list[Eq6Output], expected: Expected) -> None:
    """
    Ensure that the parser reads the mass totals of the solids of the last step.

    @param path     The reaction path
    @param expected The expected values
    """
    assert path[-1]["solid_mass_created"] == pytest.approx(expected.last_solid_mass_created)
    assert path[-1]["solid_mass_change"] == pytest.approx(expected.last_solid_mass_change)


def test_parses_precipitates_ignoring_grand_summary(case: str, path: list[Eq6Output]) -> None:
    """
    Ensure that the precipitated solids are those of the summary of solid phases, rather than the grand summary.

    The grand summary includes the reactants, e.g. `olivine-ss`, which are not precipitates.

    @param case The name of the case
    @param path The reaction path
    """
    for precipitates in PRECIPITATES[case]:
        step = path[precipitates.step]
        assert [solid["name"] for solid in step["pure_solids"] if solid["log_moles"] is not None] == (
            precipitates.pure_solids
        )
        assert [solid["name"] for solid in step["solid_solutions"] if solid["log_moles"] is not None] == (
            precipitates.solid_solutions
        )
        assert step["solid_mass_created"] == precipitates.mass_created
        assert step["solid_mass_destroyed"] == precipitates.mass_destroyed
        assert step["solid_mass_change"] == precipitates.mass_change


def test_first_step_matches_eq3_output(case: str, path: list[Eq6Output]) -> None:
    """
    Ensure that the first step of the reaction path matches the output of the EQ3 run from which it starts.

    @param case The name of the case
    @param path The reaction path
    """
    eq3 = Eq3OutputParser(DATA_DIR / case / "problem.3o").parse().output
    assert eq3 is not None
    first = path[0]
    assert first["temperature"] == pytest.approx(eq3["temperature"])
    assert first["pressure"] == pytest.approx(eq3["pressure"])
    assert first["log_fo2"] == pytest.approx(eq3["log_fo2"])
    assert first["ph"] == pytest.approx(eq3["ph"])
    assert first["pHCl"] == pytest.approx(eq3["pHCl"])
    eq3_h = next(species for species in eq3["aqueous_species"] if species["name"] == "H+")
    eq6_h = next(species for species in first["aqueous_species"] if species["name"] == "H+")
    assert eq6_h["log_activity"] == pytest.approx(eq3_h["log_activity"])


def test_parses_output_with_suppressed_minerals_and_solid_solutions() -> None:
    """Ensure that the parser reads an output file for which minerals and solid solutions are suppressed."""
    path = Eq6OutputParser(DATA_DIR / "suppressed-minerals-and-solid-solutions.6o").parse().path
    assert len(path) == 23
    assert path[-1]["solid_solutions"] == []
    assert len(path[-1]["gases"]) == 11


def test_parse_rejects_unexpected_header_after_pure_liquids() -> None:
    """Ensure that the parser raises a `ParserError` for an unexpected header following the pure liquids."""
    text = (DATA_DIR / "suppressed-minerals-and-solid-solutions.6o").read_text()
    botched = text.replace("Summary of Saturated and Supersaturated Phases", "Unexpected Header", 1)
    with pytest.raises(ParserError, match="failed to parse EQ6 output") as excinfo:
        _ = Eq6OutputParser(io.StringIO(botched)).parse()
    assert "Unexpected Header" in str(excinfo.value.__cause__)


def eq36_output_params() -> list[object]:
    """
    Build the parameters of `test_parses_eq36_output`, marking the outputs in `EQ36_XFAILS` as strict expected failures.

    @return The parameters
    """
    params: list[object] = []
    for file in EQ36_OUTPUTS:
        name = file.relative_to(DATA_DIR / "compact").as_posix()
        reasons = [reason for reason, names in EQ36_XFAILS.items() if name in names]
        marks = [pytest.mark.xfail(strict=True, reason=reasons[0])] if reasons else []
        params.append(pytest.param(file, marks=marks, id=name))
    return params


@pytest.mark.parametrize("file", eq36_output_params())
def test_parses_eq36_output(file: Path) -> None:
    """
    Ensure that the parser reads each EQ6 output file of the EQ3/6 test suite, with one point per printed Xi step.

    The printed Xi steps are counted by the `Xi=` line that opens each one.

    @param file The output file
    """
    num_steps = sum(1 for line in file.read_text().splitlines() if XI_LINE.match(line))
    assert num_steps > 0
    assert len(Eq6OutputParser(file).parse().path) == num_steps
