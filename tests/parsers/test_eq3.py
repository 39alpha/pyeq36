# ruff: noqa: SLF001
"""
Test the EQ3 output parser, `eq36.parsers.eq3.Eq3OutputParser`.

The readers specific to EQ3 are tested against small, hand-built blocks in the
layout of compact-format EQ3 output files. The parser as a whole is tested
against the EQ3 output files in `tests/data/parsers`.
"""

from __future__ import annotations

import io
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING

import numpy as np
import pytest

from eq36.parsers.eq3 import Eq3OutputParser
from eq36.parsers.exceptions import ParserError

if TYPE_CHECKING:
    from collections.abc import Callable

    from eq36.parsers.eq3 import Eq3Output
    from eq36.parsers.models import AqueousSpecies, PureSolid

## The directory containing the EQ3/6 output files
DATA_DIR = Path(__file__).parent.parent / "data" / "parsers"

## The EQ3NR output files of the EQ3/6 test suite, rerun from compact-format inputs
EQ36_OUTPUTS = sorted((DATA_DIR / "compact").rglob("*.3o"))

## The outputs that `Eq3OutputParser` cannot parse, relative to `DATA_DIR / "compact"`, by the reason (see `PARSERS`)
EQ36_XFAILS = {
    "no electrical balancing block, which read_charge_balance requires": {
        "eq3nr/cmp/acidmwb.3o",
        "eq3nr/cmp/j13w.3o",
        "eq3nr/cmp/j13wa.3o",
        "eq3nr/cmp/j13wsf.3o",
        "eq3nr/cmp/quenchfl.3o",
        "eq3nr/cmp/rwpar.3o",
        "eq3nr/cmp/rwtst.3o",
        "eq3nr/cmp/sw2vxch.3o",
        "eq3nr/cmp/swauto.3o",
        "eq3nr/cmp/swbasw.3o",
        "eq3nr/cmp/swcaarag.3o",
        "eq3nr/cmp/swco2.3o",
        "eq3nr/cmp/swg1sx.3o",
        "eq3nr/cmp/swgeo.3o",
        "eq3nr/cmp/swmaj.3o",
        "eq3nr/cmp/swmajd.3o",
        "eq3nr/cmp/swmjdofe.3o",
        "eq3nr/cmp/swpar.3o",
        "eq3nr/cmp/swpharag.3o",
        "eq3nr/cmp/swrdxcp.3o",
        "eq3nr/cmp/swtst.3o",
        "eq3nr/cmp/swv1sx.3o",
        "eq3nr/cmp/swv1sxca.3o",
        "eq3nr/cmp/swv2sx.3o",
        "eq3nr/fmt/deadseaw.3o",
        "eq3nr/fmt/swmajm.3o",
        "eq3nr/hmw/canshbr.3o",
        "eq3nr/hmw/deadsea.3o",
        "eq3nr/hmw/swlmahcl.3o",
        "eq3nr/hmw/swmajp.3o",
        "eq3nr/hmw/swphcl.3o",
        "eq3nr/hmw/swv1sxk.3o",
        "eq3nr/ymp/acidmwb.3o",
        "eq3nr/ymp/j13w.3o",
        "eq3nr/ymp/j13wa.3o",
        "eq3nr/ymp/j13wsf.3o",
        "eq3nr/ymp/quenchfl.3o",
        "eq3nr/ymp/rwpar.3o",
        "eq3nr/ymp/rwtst.3o",
        "eq3nr/ymp/sw2vxch.3o",
        "eq3nr/ymp/swauto.3o",
        "eq3nr/ymp/swbasw.3o",
        "eq3nr/ymp/swcaarag.3o",
        "eq3nr/ymp/swco2.3o",
        "eq3nr/ymp/swg1sx.3o",
        "eq3nr/ymp/swgeo.3o",
        "eq3nr/ymp/swmaj.3o",
        "eq3nr/ymp/swmajd.3o",
        "eq3nr/ymp/swmjdofe.3o",
        "eq3nr/ymp/swpar.3o",
        "eq3nr/ymp/swpharag.3o",
        "eq3nr/ymp/swrdxcp.3o",
        "eq3nr/ymp/swtst.3o",
        "eq3nr/ymp/swv1sx.3o",
        "eq3nr/ymp/swv1sxca.3o",
        "eq3nr/ymp/swv2sx.3o",
    },
}

## The bulk properties of the aqueous solution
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
    "                       Solvent mass= 1000.0 g",
    "                 Solutes (TDS) mass= 1.3645 g",
    "              Aqueous solution mass= 1001.4 g",
    "",
    "            Aqueous solution volume= 0.99800 L",
    "",
    "                   Solvent fraction= 0.99864 kg.H2O/kg.sol",
    "                    Solute fraction= 1.36261E-03 kg.tds/kg.sol",
    "",
    "      Total dissolved solutes (TDS)= 1362.6 mg/kg.sol",
    "                                TDS= 0.0000 mg/L",
    "                                TDS= 0.0000 g/L",
    "",
    "                   Solution density= 1.0034 g/mL",
    "                   Solution density= 1003.4 g/L",
    "",
)

## The electrical balance totals, preceding the block describing the electrical balancing
CHARGE_BALANCE_TOTALS = (
    "           --- Electrical Balance Totals ---",
    "",
    "                                  eq/kg.H2O",
    "",
    "        Sigma(mz) cations=     6.5795002740E-03",
    "         Sigma(mz) anions=    -6.5795002741E-03",
    "             Total charge=     1.3159000548E-02",
    "              Mean charge=     6.5795002740E-03",
    "         Charge imbalance=    -1.3146601863E-13",
    "",
    "",
    "         The electrical imbalance is:",
    "",
    "             -0.0000 per cent of the total charge",
    "             -0.0000 per cent of the mean charge",
    "",
    "",
)

## The electrical balancing on `H+`, which reports the log activity
H_PLUS_BALANCING = (
    "      --- Electrical Balancing on H+ ---",
    "",
    "           Log Activity",
    "",
    "     Input       -4.3000",
    "     Final       -2.5459",
    "     Adj          1.7541",
    "",
)

## The electrical balancing on `Na+`, which reports the concentration
NA_PLUS_BALANCING = (
    "      --- Electrical Balancing on Na+ ---",
    "",
    "                 mg/L          mg/kg.sol       Molality",
    "",
    "     Input       91.6730         91.6730    4.0000000000E-03",
    "     Final      130.4167        130.4167    5.6905202676E-03",
    "     Adj         38.7438         38.7438    1.6905202676E-03",
    "",
)


def parser(*lines: str) -> Eq3OutputParser:
    """
    Construct an `Eq3OutputParser` reading the given lines.

    @param lines The lines, without line endings

    @return The parser
    """
    return Eq3OutputParser(io.StringIO("".join(f"{line}\n" for line in lines)))


def composition_block(header: str, column: str, *rows: str) -> tuple[str, ...]:
    """
    Construct a composition block of the aqueous solution.

    @param header The header of the block
    @param column The heading of the first column, e.g. `"Element"`
    @param rows   The rows of the table

    @return The lines of the block
    """
    return (
        f"           --- {header} ---",
        "",
        f"   {column}        mg/L       mg/kg.sol    Molarity     Molality",
        "",
        *rows,
        "",
        "next",
    )


@dataclass(frozen=True)
class Expected:
    """The expected values parsed from the EQ3 output file of a case."""

    ## The temperature, in °C
    temperature: float
    ## The pressure, in bars
    pressure: float
    ## The log oxygen fugacity
    log_fo2: float
    ## The pH on the NBS scale
    ph: float
    ## The pcH
    pch: float
    ## The pHCl
    phcl: float
    ## The log activity of `H+`
    h_log_activity: float
    ## The log Q/K of barite
    barite_log_qk: float
    ## The affinity of barite, in kcal
    barite_affinity: float
    ## The number of elements
    num_elements: int
    ## The number of aqueous species
    num_aqueous_species: int
    ## The number of pure solids
    num_pure_solids: int
    ## The number of solid solutions
    num_solid_solutions: int


## The expected values for each case, i.e. directory, of compact-format EQ3/6 output files
EXPECTED = {
    "200": Expected(
        temperature=200.0,
        pressure=300.0,
        log_fo2=-3.0,
        ph=2.5459,
        pch=5.4936,
        phcl=11.6085,
        h_log_activity=-2.5459,
        barite_log_qk=-4.38511,
        barite_affinity=-9.49402,
        num_elements=16,
        num_aqueous_species=132,
        num_pure_solids=143,
        num_solid_solutions=27,
    ),
    "250": Expected(
        temperature=250.0,
        pressure=300.0,
        log_fo2=-3.0,
        ph=2.5549,
        pch=5.4936,
        phcl=11.6373,
        h_log_activity=-2.5549,
        barite_log_qk=-4.51197,
        barite_affinity=-10.80097,
        num_elements=16,
        num_aqueous_species=132,
        num_pure_solids=143,
        num_solid_solutions=27,
    ),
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
def output(case: str) -> Eq3Output:
    """
    Parse the EQ3 output file of the case.

    @param case The name of the case

    @return The output
    """
    output = Eq3OutputParser(DATA_DIR / case / "problem.3o").parse().output
    assert output is not None
    return output


def aqueous_species(output: Eq3Output, name: str) -> AqueousSpecies:
    """
    Find an aqueous species in the output.

    @param output The output
    @param name   The name of the species

    @return The species
    """
    return next(species for species in output["aqueous_species"] if species["name"] == name)


def pure_solid(output: Eq3Output, name: str) -> PureSolid:
    """
    Find a pure solid in the output.

    @param output The output
    @param name   The name of the solid

    @return The solid
    """
    return next(solid for solid in output["pure_solids"] if solid["name"] == name)


@pytest.mark.parametrize("as_type", [str, Path], ids=["str", "path"])
def test_reads_file_by_path(tmp_path: Path, as_type: type[str | Path]) -> None:
    """
    Ensure that the parser reads the file at a path, given as a `str` or `Path`.

    @param tmp_path A temporary directory in which to write the file
    @param as_type  The type of the path
    """
    path = tmp_path / "problem.3o"
    _ = path.write_text("first\nsecond\n")
    p = Eq3OutputParser(as_type(path))
    assert p.lines == ["first\n", "second\n"]
    assert p.output is None


def test_reads_problem_3o_by_default(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """
    Ensure that the parser reads `problem.3o` in the current directory by default.

    @param tmp_path    A temporary directory in which to write the file
    @param monkeypatch The pytest monkeypatch fixture
    """
    _ = (tmp_path / "problem.3o").write_text("first\n")
    monkeypatch.chdir(tmp_path)
    assert Eq3OutputParser().lines == ["first\n"]


def test_rejects_missing_file(tmp_path: Path) -> None:
    """
    Ensure that the parser raises a `ParserError`, caused by a `FileNotFoundError`, if the file does not exist.

    @param tmp_path A temporary directory in which the file does not exist
    """
    with pytest.raises(ParserError, match="failed to open 3o file") as excinfo:
        _ = Eq3OutputParser(tmp_path / "missing.3o")
    assert isinstance(excinfo.value.__cause__, FileNotFoundError)


def test_read_elemental_composition() -> None:
    """Ensure that `read_elemental_composition` reads the log molality and mass fraction of each element."""
    p = parser(
        *composition_block(
            "Elemental Composition of the Aqueous Solution",
            "Element",
            "     Na        2.29584E+01  2.29584E+01  9.98637E-07  1.00000E-03",
            "     Cr        3.41616E+02  3.41616E+02  6.57004E-06  0.00000E+00",
        ),
    )
    p.read_elemental_composition()
    assert p._elements == [
        {"name": "Na", "log_molality": pytest.approx(-3.0), "mass_fraction": pytest.approx(2.29584e-5)},
        {"name": "Cr", "log_molality": -np.inf, "mass_fraction": pytest.approx(3.41616e-4)},
    ]
    assert p.line() == "\n"


@pytest.mark.parametrize(
    ("method", "header"),
    [
        (Eq3OutputParser.read_numerical_composition, "Numerical Composition of the Aqueous Solution"),
        (Eq3OutputParser.read_sensible_composition, "Sensible Composition of the Aqueous Solution"),
    ],
    ids=["numerical", "sensible"],
)
def test_read_species_composition(method: Callable[[Eq3OutputParser], None], header: str) -> None:
    """
    Ensure that the readers of the species compositions advance past the composition table.

    @param method The reader
    @param header The header of the composition block
    """
    p = parser(
        *composition_block(
            header,
            "Species",
            " Na+                       2.29584E+01  2.29584E+01  9.98637E-07  1.00000E-03",
            " CrO4-2                    7.62082E+02  7.62082E+02  6.57004E-06  6.57900E-03",
        ),
    )
    method(p)
    assert p.line_num == 6


def test_read_bulk_properties() -> None:
    """Ensure that `read_bulk_properties` reads the bulk properties of the aqueous solution."""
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
    assert p._solvent_mass == pytest.approx(1000.0)
    assert p._solute_mass == pytest.approx(1.3645)
    assert p._solution_mass == pytest.approx(1001.4)
    assert p._solution_volume == pytest.approx(0.998)
    assert p._solvent_fraction == pytest.approx(0.99864)
    assert p._solute_fraction == pytest.approx(1.36261e-3)
    assert p._tds == pytest.approx(1362.6)
    assert p._solution_density == pytest.approx(1.0034)


@pytest.mark.parametrize("balancing", [H_PLUS_BALANCING, NA_PLUS_BALANCING], ids=["log-activity", "concentration"])
def test_read_charge_balance(balancing: tuple[str, ...]) -> None:
    """
    Ensure that `read_charge_balance` reads the electrical balance totals and advances past the electrical balancing.

    The electrical balancing reports the log activity of `H+`, and the concentration of other species.

    @param balancing The block describing the electrical balancing
    """
    p = parser(*CHARGE_BALANCE_TOTALS, *balancing, "next")
    p.read_charge_balance()
    assert p._cations == pytest.approx(6.5795002740e-3)
    assert p._anions == pytest.approx(-6.5795002741e-3)
    assert p._total_charge == pytest.approx(1.3159000548e-2)
    assert p._mean_charge == pytest.approx(6.5795002740e-3)
    assert p._charge_imbalance == pytest.approx(-1.3146601863e-13)
    assert p.line_num == len(CHARGE_BALANCE_TOTALS) + len(balancing) - 1


def test_parse_rejects_early_termination() -> None:
    """Ensure that `parse` raises a `ParserError` if the file does not end with a normal exit."""
    text = (DATA_DIR / "200" / "problem.3o").read_text()
    truncated = text[: text.rindex(" Normal exit")]
    with pytest.raises(ParserError, match="eq3 terminated early"):
        _ = Eq3OutputParser(io.StringIO(truncated)).parse()


def test_parse_wraps_errors() -> None:
    """Ensure that `parse` raises a `ParserError` reporting the line at which parsing failed."""
    text = (DATA_DIR / "200" / "problem.3o").read_text()
    botched = text.replace("--- Electrical Balance Totals ---", "--- Unexpected Header ---", 1)
    with pytest.raises(ParserError, match=r"failed to parse EQ3 output at line \d+"):
        _ = Eq3OutputParser(io.StringIO(botched)).parse()


def test_parses_conditions(output: Eq3Output, expected: Expected) -> None:
    """
    Ensure that the parser reads the temperature, pressure, oxygen fugacity and pH of the output file.

    @param output   The output
    @param expected The expected values
    """
    assert output["temperature"] == pytest.approx(expected.temperature)
    assert output["pressure"] == pytest.approx(expected.pressure)
    assert output["log_fo2"] == pytest.approx(expected.log_fo2)
    assert output["ph"] == pytest.approx(expected.ph)
    assert output["pcH"] == pytest.approx(expected.pch)
    assert output["pHCl"] == pytest.approx(expected.phcl)
    assert aqueous_species(output, "H+")["log_activity"] == pytest.approx(expected.h_log_activity)


def test_parses_saturation_states(output: Eq3Output, expected: Expected) -> None:
    """
    Ensure that the parser reads the saturation states of the pure solids.

    @param output   The output
    @param expected The expected values
    """
    barite = pure_solid(output, "barite")
    assert barite["log_qk"] == pytest.approx(expected.barite_log_qk)
    assert barite["affinity"] == pytest.approx(expected.barite_affinity)


def test_parses_collections(output: Eq3Output, expected: Expected) -> None:
    """
    Ensure that the parser reads each element, species and phase of the output file.

    @param output   The output
    @param expected The expected values
    """
    assert len(output["elements"]) == expected.num_elements
    assert len(output["aqueous_species"]) == expected.num_aqueous_species
    assert len(output["pure_solids"]) == expected.num_pure_solids
    assert len(output["solid_solutions"]) == expected.num_solid_solutions
    assert output["gases"] == []
    assert [reaction["couple"] for reaction in output["redox_reactions"]] == ["DEFAULT"]


def test_parses_output_without_hypothetical_solid_solutions() -> None:
    """Ensure that the parser reads an output file without saturation states of hypothetical solid solutions."""
    output = Eq3OutputParser(DATA_DIR / "no-hypothetical-solid-solutions.3o").parse().output
    assert output is not None
    assert output["solid_solutions"] == []
    assert output["gases"] == []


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
    Ensure that the parser reads each EQ3NR output file of the EQ3/6 test suite.

    @param file The output file
    """
    assert Eq3OutputParser(file).parse().output is not None
