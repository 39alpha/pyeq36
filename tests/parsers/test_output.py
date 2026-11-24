# ruff: noqa: SLF001
"""
Test the readers shared by the EQ3/6 output parsers, `eq36.parsers.output.OutputParser`.

`OutputParser` is abstract, so the readers are tested through `StubParser`,
whose abstract readers do nothing. Each test reads a small, hand-built block in
the layout of the compact-format EQ3/6 output files, and checks the values
accumulated by the reader.
"""

from __future__ import annotations

import io
import re
import warnings

import numpy as np
import pytest
from typing_extensions import Self, override

from eq36.parsers.exceptions import ParserError
from eq36.parsers.models import EndMemberAccum, PureSolidAccum, SolidSolutionAccum
from eq36.parsers.output import OutputParser


class StubParser(OutputParser):
    """A concrete `OutputParser` whose abstract readers do nothing."""

    @override
    def read_elemental_composition(self) -> None:
        """Do nothing."""

    @override
    def read_numerical_composition(self) -> None:
        """Do nothing."""

    @override
    def read_sensible_composition(self) -> None:
        """Do nothing."""

    @override
    def read_bulk_properties(self) -> None:
        """Do nothing."""

    @override
    def read_charge_balance(self) -> None:
        """Do nothing."""

    @override
    def parse(self) -> Self:
        """
        Return the parser without parsing anything.

        @return The parser
        """
        return self


def parser(*lines: str) -> StubParser:
    """
    Construct a `StubParser` reading the given lines.

    @param lines The lines, without line endings

    @return The parser
    """
    return StubParser(io.StringIO("".join(f"{line}\n" for line in lines)))


## A pH block, including the pcH and pHCl
PH_BLOCK = (
    "           --- The pH, Eh, pe-, and Ah on various pH scales ---",
    "",
    "                               pH     Eh, volts        pe-       Ah, kcal",
    "",
    " NBS pH scale                2.5459     0.7821     8.3307E+00     18.0363",
    " Mesmer pH (pmH) scale       2.4930     0.7870     8.3836E+00     18.1509",
    "",
    "",
    "      pcH=      5.4936",
    "     pHCl=     11.6085",
    "",
)

## A reactant summary block with a single reactant
REACTANT_BLOCK = (
    "                     --- Reactant Summary ---",
    "",
    "     Reactant                  Moles     Delta moles    Mass, g    Delta mass, g",
    "",
    "  olivine-ss                 1.1846E-01  -2.0800E-03   1.9656E+01  -3.4400E-01",
    "",
    "",
    "                    Mass remaining=  1.9656E+01 grams",
    "                    Mass destroyed=  3.4400E-01 grams",
    "",
    "",
    "     Reactant                   Affinity     Rel. Rate",
    "                                kcal/mol      mol/mol",
    "",
    "  olivine-ss                      65.5940   1.0000E+00",
    "",
    "",
    "   Affinity of the overall irreversible reaction= 65.5940 kcal.",
    "",
)

## A summary of solid phases with a pure solid and a solid solution, followed by a grand summary
SOLID_PHASES_BLOCK = (
    "                     --- Summary of Solid Phases (ES) ---",
    "",
    "   Phase/End-member            Log moles     Moles        Grams     Volume, cm3",
    "",
    " magnetite                       -3.5567   2.7755E-04   6.4264E-02   1.0000E+00",
    "",
    " talc-ss                         -3.9482   1.1266E-04   4.4164E-02   0.0000E+00",
    "   talc                          -4.0111   9.7484E-05   3.6972E-02   0.0000E+00",
    "   minnesotaite                  -4.8189   1.5176E-05   7.1917E-03   0.0000E+00",
    "",
    "",
    "            --- Grand Summary of Solid Phases (ES + PRS + Reactants) ---",
    "",
    "   Phase/End-member            Log moles     Moles        Grams     Volume, cm3",
    "",
    " magnetite                       -3.5567   2.7755E-04   6.4264E-02   1.0000E+00",
    "",
    " olivine-ss                      -0.9264   1.1846E-01   1.9656E+01   0.0000E+00",
    "   fayalite                      -1.3244   4.7384E-02   9.6557E+00   0.0000E+00",
    "   forsterite                    -1.1483   7.1075E-02   9.9998E+00   0.0000E+00",
    "",
    "",
    "                          Mass, grams       Volume, cm3",
    "",
    "           Created         1.08592E-01       1.00000E+00",
    "           Destroyed       3.44000E-01       0.00000E+00",
    "           Net            -2.35408E-01       1.00000E+00",
    "",
)

## A solid solution product phase block for `talc-ss`
PRODUCT_PHASES_BLOCK = (
    "           --- Solid Solution Product Phases ---",
    "",
    "",
    "                --- talc-ss ---",
    "",
    "   Ideal solution",
    "",
    "    Component                    x           Log x   Log lambda  Log activity",
    "",
    " talc                        8.6530E-01     -0.0628     -0.1257     -0.1885",
    " minnesotaite                1.3470E-01     -0.8706     -1.7412     -2.6119",
    "",
    "",
    "    Mineral                       Log Q/K         Aff, kcal    State",
    "",
    " talc-ss                            -0.0000         -0.0000   SATD",
    "   talc                             -0.0000         -0.0000   SATD",
    "   minnesotaite                     -0.0100         -0.0200",
    "",
    "",
    "                     --- Fugacities ---",
    "",
)

## A fugacities block
FUGACITIES_BLOCK = (
    "                     --- Fugacities ---",
    "",
    "     Gas                     Log Fugacity    Fugacity",
    "",
    "   H2O(g)                        1.15273    1.42144E+01",
    "   CO(g)                      **********    1.12394E-25",
    "   S2(g)                      -122.08616    8.20043-123",
    "",
)


def saturation_block(header: str, *rows: str) -> tuple[str, ...]:
    """
    Construct a saturation states block of phases.

    @param header The header of the block
    @param rows   The rows of the table

    @return The lines of the block
    """
    return (
        f"           --- {header} ---",
        "",
        "       Phase                      Log Q/K    Affinity, kcal",
        "",
        *rows,
        "",
        "        Phases with affinities less than -10 kcal are not listed.",
    )


def test_reads_lines_of_file() -> None:
    """Ensure that an `OutputParser` reads the lines of the file, starting on the first line."""
    p = parser("first", "second")
    assert p.lines == ["first\n", "second\n"]
    assert p.line_num == 0
    assert p.line() == "first\n"
    assert p.peek() == "second\n"


@pytest.mark.parametrize(("line_num", "expected"), [(-1, True), (0, False), (1, False), (2, True)])
def test_eof(line_num: int, expected: bool) -> None:
    """
    Ensure that `eof` is `True` if, and only if, the current line is outside of the file.

    @param line_num The current line number
    @param expected Whether the current line is outside of the file
    """
    p = parser("first", "second")
    p.line_num = line_num
    assert p.eof() is expected


def test_eof_of_empty_file() -> None:
    """Ensure that `eof` is `True` for an empty file."""
    assert parser().eof()


def test_advance_and_retreat() -> None:
    """Ensure that `advance` and `retreat` move the current line by the given number of lines, defaulting to one."""
    p = parser("a", "b", "c", "d")
    p.advance()
    assert p.line_num == 1
    p.advance(n=2)
    assert p.line_num == 3
    p.retreat()
    assert p.line_num == 2
    p.retreat(2)
    assert p.line_num == 0


@pytest.mark.parametrize(("line", "expected"), [("", True), ("   \t", True), ("  x  ", False)])
def test_is_blank(line: str, expected: bool) -> None:
    """
    Ensure that `is_blank` is `True` if, and only if, the current line contains only whitespace.

    @param line     The current line
    @param expected Whether the line is blank
    """
    assert parser(line).is_blank() is expected


@pytest.mark.parametrize("pattern", [r"\s*Gas\s+(\w+)", re.compile(r"\s*Gas\s+(\w+)")], ids=["str", "compiled"])
def test_match_pattern(pattern: str | re.Pattern[str]) -> None:
    """
    Ensure that `match_pattern` matches the current line against a pattern.

    @param pattern The pattern
    """
    match = parser("   Gas   Fugacity").match_pattern(pattern)
    assert match is not None
    assert match[1] == "Fugacity"
    assert parser("Fugacity").match_pattern(pattern) is None


def test_match_header() -> None:
    """Ensure that `match_header` matches the current line against a header."""
    assert parser("         --- Fugacities ---").match_header("Fugacities") is not None
    assert parser("         --- Fugacities ---").match_header("Reactant Summary") is None


@pytest.mark.parametrize("pattern", [r"\s*target", re.compile(r"\s*target")], ids=["str", "compiled"])
def test_consume_to_pattern(pattern: str | re.Pattern[str]) -> None:
    """
    Ensure that `consume_to_pattern` advances to the first line, at or after the current line, matching the pattern.

    @param pattern The pattern
    """
    p = parser("a", "  target", "b", "target")
    p.consume_to_pattern(pattern)
    assert p.line_num == 1
    p.consume_to_pattern(pattern)
    assert p.line_num == 1


def test_consume_to_pattern_stops_at_end_of_file() -> None:
    """Ensure that `consume_to_pattern` advances to the end of the file if no line matches."""
    p = parser("a", "b")
    p.consume_to_pattern("target")
    assert p.line_num == len(p.lines)
    assert p.eof()


@pytest.mark.parametrize("pattern", [r"\s*x", re.compile(r"\s*x")], ids=["str", "compiled"])
def test_consume_while_pattern(pattern: str | re.Pattern[str]) -> None:
    """
    Ensure that `consume_while_pattern` advances to the first line not matching the pattern.

    @param pattern The pattern
    """
    p = parser("x", " x", "y")
    p.consume_while_pattern(pattern)
    assert p.line_num == 2


def test_consume_while_pattern_stops_at_end_of_file() -> None:
    """Ensure that `consume_while_pattern` advances to the end of the file if every line matches."""
    p = parser("x", "x")
    p.consume_while_pattern("x")
    assert p.eof()


def test_consume_blank_lines() -> None:
    """Ensure that `consume_blank_lines` advances past blank lines, including those containing only whitespace."""
    p = parser("", "   ", "text", "")
    p.consume_blank_lines()
    assert p.line_num == 2
    p.consume_blank_lines()
    assert p.line_num == 2


def test_consume_to_header() -> None:
    """Ensure that `consume_to_header` advances to the header, ignoring lines merely containing it."""
    p = parser(" Fugacities", " Table of --- Fugacities ---", "   --- Fugacities ---")
    p.consume_to_header("Fugacities")
    assert p.line_num == 2


@pytest.mark.parametrize("pattern", ["target", re.compile("target")], ids=["str", "compiled"])
def test_unconsume_to_pattern(pattern: str | re.Pattern[str]) -> None:
    """
    Ensure that `unconsume_to_pattern` retreats to the last line, at or before the current line, matching the pattern.

    @param pattern The pattern
    """
    p = parser("target", "a", "target", "b")
    p.line_num = 3
    p.unconsume_to_pattern(pattern)
    assert p.line_num == 2
    p.unconsume_to_pattern(pattern)
    assert p.line_num == 2


def test_unconsume_to_pattern_from_end_of_file() -> None:
    """Ensure that `unconsume_to_pattern` starts from the last line when at the end of the file."""
    p = parser("target", "a", "target")
    p.consume_to_pattern("missing")
    p.unconsume_to_pattern("target")
    assert p.line_num == 2


def test_unconsume_to_pattern_stops_before_start_of_file() -> None:
    """Ensure that `unconsume_to_pattern` retreats past the first line if no line matches."""
    p = parser("a", "b")
    p.line_num = 1
    p.unconsume_to_pattern("target")
    assert p.line_num == -1
    assert p.eof()


def test_advance_to_xi_step() -> None:
    """Ensure that `advance_to_xi_step` advances to the line following the path separator after `Stepping to Xi`."""
    p = parser(
        " Stepping to Xi=  0.0000E+00, delxi=  0.0000E+00, nord= 0",
        "",
        " Steps completed=     0, iter=  20",
        "",
        " - - - - - - - - - - - - - - - -",
        "",
        "                    Xi=  0.00000E+00",
    )
    assert p.advance_to_xi_step()
    assert p.line_num == 5


def test_advance_to_xi_step_returns_false_without_step() -> None:
    """Ensure that `advance_to_xi_step` returns `False` at the end of the file if there are no more steps."""
    p = parser(" - - - - - - - -", "                    Xi=  0.00000E+00")
    assert not p.advance_to_xi_step()
    assert p.eof()


def test_advance_to_xi_step_rejects_missing_separator() -> None:
    """Ensure that `advance_to_xi_step` raises a `ParserError` if no path separator follows `Stepping to Xi`."""
    p = parser(" Stepping to Xi=  0.0000E+00", "                    Xi=  0.00000E+00")
    with pytest.raises(ParserError, match="expected path separator after Stepping to Xi"):
        _ = p.advance_to_xi_step()


def test_read_key_value() -> None:
    """Ensure that `read_key_value` reads a key and a floating-point value from the current line."""
    key, value = parser("      pcH=      5.4936").read_key_value()
    assert key == "pcH"
    assert value == pytest.approx(5.4936)


def test_read_key_value_unit() -> None:
    """Ensure that `read_key_value_unit` reads a key, a floating-point value and a unit from the current line."""
    key, value, unit = parser("    Ionic strength (I)= 7.38270E-03 molal").read_key_value_unit()
    assert key == "Ionic strength (I)"
    assert value == pytest.approx(7.3827e-3)
    assert unit == "molal"


def test_read_basic_property() -> None:
    """Ensure that `read_basic_property` reads the value of the property and advances to the next line."""
    p = parser("                    Xi=  1.00000E-08", "next")
    assert p.read_basic_property("Xi") == pytest.approx(1e-8)
    assert p.line_num == 1


def test_read_basic_property_without_advancing() -> None:
    """Ensure that `read_basic_property` does not advance if `advance` is `False`."""
    p = parser("                    Xi=  1.00000E-08", "next")
    assert p.read_basic_property("Xi", advance=False) == pytest.approx(1e-8)
    assert p.line_num == 0


@pytest.mark.parametrize("unit", ["g", "G", "grams"])
def test_read_basic_property_with_units(unit: str) -> None:
    """
    Ensure that `read_basic_property` accepts any of the given units, regardless of case.

    @param unit The unit of the property
    """
    p = parser(f"   Solvent mass= 50.000 {unit}")
    assert p.read_basic_property("Solvent mass", units=["grams", "gram", "g"]) == pytest.approx(50.0)


def test_read_basic_property_rejects_other_property() -> None:
    """Ensure that `read_basic_property` raises a `ParserError` if the current line is a different property."""
    with pytest.raises(ParserError, match="expected Pressure entry"):
        _ = parser(" Temperature= 200.00 C").read_basic_property("Pressure")


def test_read_basic_property_rejects_other_units() -> None:
    """Ensure that `read_basic_property` raises a `ParserError` if the property has unexpected units."""
    with pytest.raises(ParserError, match="expected Pressure in bars"):
        _ = parser(" Pressure= 300.00 MPa").read_basic_property("Pressure", units=["bars", "bar"])


def test_read_log_property() -> None:
    """Ensure that `read_log_property` advances to the property and reads it and its logarithm."""
    p = parser(
        "",
        "                    Oxygen fugacity= 1.00000E-03 bars",
        "                Log oxygen fugacity= -3.0000",
        "next",
    )
    value, log_value = p.read_log_property("Oxygen fugacity", units=["bars", "bar"])
    assert value == pytest.approx(1e-3)
    assert log_value == pytest.approx(-3.0)
    assert p.line() == "next\n"


def test_read_log_property_rejects_empty_name() -> None:
    """Ensure that `read_log_property` raises a `ParserError` if the name is empty."""
    with pytest.raises(ParserError, match="expected name to be a non-empty string"):
        _ = parser("value=1").read_log_property("")


def test_read_basic_table() -> None:
    """Ensure that `read_basic_table` reads rows, keyed by name, up to the next blank line."""
    p = parser(
        "     Na        2.29584E+01  1.00000E-03",
        "     S2        8.20043-123  1.00000E-09",
        "",
        "     K         4.14662E+01  1.06201E-03",
    )
    table = p.read_basic_table("mass_fraction", "molality")
    assert table == {
        "Na": {"mass_fraction": pytest.approx(22.9584), "molality": pytest.approx(1e-3)},
        "S2": {"mass_fraction": pytest.approx(8.20043e-123), "molality": pytest.approx(1e-9)},
    }
    assert p.line_num == 2


def test_read_basic_table_with_row_names() -> None:
    """Ensure that `read_basic_table` names the rows with `row_names`, if given."""
    table = parser(
        "           Created         1.0E+00       2.0E+00",
        "           Destroyed       3.0E+00       4.0E+00",
        "",
    ).read_basic_table("mass", "volume", row_names=["created", "destroyed"])
    assert table == {"created": {"mass": 1.0, "volume": 2.0}, "destroyed": {"mass": 3.0, "volume": 4.0}}


def test_read_basic_table_rejects_wrong_number_of_columns() -> None:
    """Ensure that `read_basic_table` raises a `ParserError` if a row has the wrong number of columns."""
    with pytest.raises(ParserError, match="expected 2 columns, got 3 at line 0"):
        _ = parser(" Na 1.0 2.0 3.0", "").read_basic_table("mass_fraction", "molality")


@pytest.mark.parametrize(
    ("rows", "message"),
    [
        (["a 1.0", "b 2.0"], "expected 1 rows, got more at line 1"),
        ([], "expected 1 rows, got 0 at line 0"),
    ],
    ids=["too-many", "too-few"],
)
def test_read_basic_table_rejects_wrong_number_of_rows(rows: list[str], message: str) -> None:
    """
    Ensure that `read_basic_table` raises a `ParserError` if the number of rows differs from that of `row_names`.

    @param rows    The rows of the table
    @param message The expected error message
    """
    with pytest.raises(ParserError, match=message):
        _ = parser(*rows, "").read_basic_table("value", row_names=["only"])


def test_consume_basic_table() -> None:
    """Ensure that `consume_basic_table` advances past the table."""
    p = parser(" Na 1.0 2.0", " K 3.0 4.0", "", "next")
    p.consume_basic_table("mass_fraction", "molality")
    assert p.line_num == 2


def test_includes_all_aqueous_species() -> None:
    """Ensure that `include_aqueous_species` includes every aqueous species by default."""
    assert parser().include_aqueous_species("O2(g)")


def test_read_ph_like() -> None:
    """Ensure that `read_ph_like` reads the pH, Eh, pe- and Ah on the NBS scale, the pcH and the pHCl."""
    p = parser("preamble", *PH_BLOCK)
    p.read_ph_like()
    assert p._ph == pytest.approx(2.5459)
    assert p._eh == pytest.approx(0.7821)
    assert p._pe == pytest.approx(8.3307)
    assert p._ah == pytest.approx(18.0363)
    assert p._pch == pytest.approx(5.4936)
    assert p._phcl == pytest.approx(11.6085)


def test_read_ph_like_without_pch_or_phcl() -> None:
    """Ensure that `read_ph_like` leaves the pcH and pHCl unset if they are not reported."""
    p = parser(*PH_BLOCK[:7], "   The single ion activities and activity coefficients listed below")
    p.read_ph_like()
    assert p._ph == pytest.approx(2.5459)
    assert p._pch is None
    assert p._phcl is None


def test_read_ph_like_skips_overflowed_scales() -> None:
    """Ensure that `read_ph_like` skips scales with overflowed (starred) fields."""
    p = parser(*PH_BLOCK[:4], " NBS pH scale                2.5459     0.7821     **********     18.0363", "")
    p.read_ph_like()
    assert np.isnan(p._ph)
    assert np.isnan(p._pe)


def test_read_alkalinity_not_defined() -> None:
    """Ensure that `read_alkalinity` leaves the extended alkalinity unset if alkalinity is not defined."""
    p = parser(
        "      Alkalinity is not defined at 200.000 C.",
        "      It is only defined in the temperature range 0-50 C.",
    )
    p.read_alkalinity()
    assert p._extended_alkalinity is None


def test_read_alkalinity() -> None:
    """Ensure that `read_alkalinity` reads the extended total alkalinity, skipping the other alkalinity blocks."""
    p = parser(
        "             --- HCO3-CO3-OH Total Alkalinity ---",
        "",
        "                   1.20000E+00 eq/kg.H2O",
        "                   6.00000E+01 mg/L CaCO3",
        "",
        "              --- Extended Total Alkalinity ---",
        "",
        "                   2.20000E+00 eq/kg.H2O",
        "                   1.10000E+02 mg/L CaCO3",
        "",
        "next",
    )
    p.read_alkalinity()
    assert p._extended_alkalinity == pytest.approx(2.2)
    assert p.line_num == 9


def test_read_aqueous_solute() -> None:
    """Ensure that `read_aqueous_solute` reads the molality, activity and activity coefficient of each species."""
    p = parser(
        "                --- Distribution of Aqueous Solute Species ---",
        "",
        "    Species                  Molality    Log Molality   Log Gamma  Log Activity",
        "",
        " CO2                        9.9993E-03      -2.0000       0.0014      -1.9987",
        " HCrO4-                     6.2761E-03      -2.2023      -0.0570      -2.2593",
        "",
    )
    p.read_aqueous_solute()
    assert p._aqueous_species == [
        {
            "name": "CO2",
            "log_molality": pytest.approx(-2.0),
            "log_activity": pytest.approx(-1.9987),
            "log_gamma": pytest.approx(0.0014),
        },
        {
            "name": "HCrO4-",
            "log_molality": pytest.approx(-2.2023),
            "log_activity": pytest.approx(-2.2593),
            "log_gamma": pytest.approx(-0.057),
        },
    ]


def test_read_aqueous_solute_handles_vanishing_species() -> None:
    """Ensure that `read_aqueous_solute` uses `-inf` for the logarithms of vanishing molalities and activities."""
    p = parser(
        "                --- Distribution of Aqueous Solute Species ---",
        "",
        "    Species                  Molality    Log Molality   Log Gamma  Log Activity",
        "",
        " CrO+                       0.0000E+00  -99999.0000       0.0000  -99999.0000",
        " **********                 **********   **********   **********   **********",
        "",
    )
    p.read_aqueous_solute()
    assert len(p._aqueous_species) == 1
    species = p._aqueous_species[0]
    assert np.isneginf(species["log_molality"])
    assert np.isneginf(species["log_activity"])
    assert species["log_gamma"] == 0.0


def test_read_aqueous_solute_excludes_species(monkeypatch: pytest.MonkeyPatch) -> None:
    """
    Ensure that `read_aqueous_solute` excludes the species rejected by `include_aqueous_species`.

    @param monkeypatch The pytest monkeypatch fixture
    """
    p = parser(
        "                --- Distribution of Aqueous Solute Species ---",
        "",
        "    Species                  Molality    Log Molality   Log Gamma  Log Activity",
        "",
        " CO2                        9.9993E-03      -2.0000       0.0014      -1.9987",
        " O2(g)                      1.0017E-06      -5.9993       0.0000      -5.9993",
        "",
    )

    def include_aqueous_species(name: str) -> bool:
        """
        Exclude `O2(g)`.

        @param name The name of the species

        @return Whether the species is included
        """
        return name != "O2(g)"

    monkeypatch.setattr(p, "include_aqueous_species", include_aqueous_species)
    p.read_aqueous_solute()
    assert [species["name"] for species in p._aqueous_species] == ["CO2"]


def test_read_redox_reactions() -> None:
    """Ensure that `read_redox_reactions` reads each couple, skipping those with overflowed (starred) fields."""
    p = parser(
        "                --- Aqueous Redox Reactions ---",
        "",
        "   Couple                           Eh, volts      pe-      log fO2   Ah, kcal",
        "",
        " DEFAULT                              0.782    8.3307E+00    -3.000    18.036",
        " Fe+3/Fe+2                       **********    8.0000E+00    -4.000    17.000",
        "",
    )
    p.read_redox_reactions()
    assert p._redox_reactions == [
        {
            "couple": "DEFAULT",
            "eh": pytest.approx(0.782),
            "pe": pytest.approx(8.3307),
            "log_fo2": pytest.approx(-3.0),
            "ah": pytest.approx(18.036),
        },
    ]


def test_read_reactants() -> None:
    """Ensure that `read_reactants` reads the reactants, the reactant masses and the overall affinity."""
    p = parser(*REACTANT_BLOCK)
    p.read_reactants()
    assert p._reactant_mass_remaining == pytest.approx(19.656)
    assert p._reactant_mass_reacted == pytest.approx(0.344)
    assert p._overall_affinity == pytest.approx(65.594)
    assert len(p._reactants) == 1
    reactant = p._reactants[0]
    assert reactant["name"] == "olivine-ss"
    assert reactant["affinity"] == pytest.approx(65.594)
    assert reactant["relative_rate"] == pytest.approx(1.0)
    assert reactant["log_moles_remaining"] == pytest.approx(np.log10(0.11846))
    assert reactant["log_mass_remaining"] == pytest.approx(np.log10(19.656))


def test_read_reactants_handles_nonpositive_values() -> None:
    """Ensure that `read_reactants` uses `-inf` and `nan` for the logarithms of zero and negative values."""
    p = parser(
        *REACTANT_BLOCK[:4],
        "  olivine-ss                 0.0000E+00  -1.0000E+00   0.0000E+00  -2.0000E+00",
        *REACTANT_BLOCK[5:],
    )
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        p.read_reactants()
    reactant = p._reactants[0]
    assert np.isneginf(reactant["log_moles_remaining"])
    assert np.isneginf(reactant["log_mass_remaining"])
    assert np.isnan(reactant["log_moles_reacted"])
    assert np.isnan(reactant["log_mass_reacted"])


def test_read_reactants_without_reactants() -> None:
    """Ensure that `read_reactants` records no reactants and zero mass if there are no reactants."""
    p = parser(*REACTANT_BLOCK[:4], " None", "")
    p.read_reactants()
    assert p._reactants == []
    assert p._overall_affinity is None
    assert p._reactant_mass_remaining == 0.0
    assert p._reactant_mass_reacted == 0.0


def test_read_reactants_rejects_unexpected_reactant() -> None:
    """Ensure that `read_reactants` raises a `ParserError` for an affinity of a reactant missing from the summary."""
    p = parser(*REACTANT_BLOCK[:14], "  quartz                          65.5940   1.0000E+00", *REACTANT_BLOCK[15:])
    with pytest.raises(ParserError, match="found affinity for unexpected reactant at line 14"):
        p.read_reactants()


def test_read_solid_blocks() -> None:
    """Ensure that `read_solid_blocks` distinguishes pure solids, solid solutions and their end members."""
    p = parser(*SOLID_PHASES_BLOCK[4:9], "", "", "next")
    p.read_solid_blocks()
    assert p.line_num == 6
    assert list(p._pure_solids) == ["magnetite"]
    magnetite = p._pure_solids["magnetite"]
    assert magnetite.log_moles == pytest.approx(-3.5567)
    assert magnetite.log_mass == pytest.approx(np.log10(6.4264e-2))
    assert magnetite.log_volume == pytest.approx(0.0)
    assert magnetite.log_qk is None
    assert list(p._solid_solutions) == ["talc-ss"]
    talc = p._solid_solutions["talc-ss"]
    assert talc.log_moles == pytest.approx(-3.9482)
    assert talc.log_mass == pytest.approx(np.log10(4.4164e-2))
    assert talc.log_volume is not None
    assert np.isneginf(talc.log_volume)
    assert list(talc.end_members) == ["talc", "minnesotaite"]
    assert talc.end_members["minnesotaite"].log_moles == pytest.approx(-4.8189)
    assert talc.end_members["minnesotaite"].log_mass == pytest.approx(np.log10(7.1917e-3))


def test_read_solid_blocks_handles_fixed_fugacity_phases() -> None:
    """Ensure that `read_solid_blocks` sets the saturation state of fictive fixed fugacity phases to equilibrium."""
    p = parser(" fix_f_O2                        -99999   0.0000E+00   0.0000E+00   0.0000E+00", "")
    p.read_solid_blocks()
    solid = p._pure_solids["fix_f_O2"]
    assert solid.log_moles is not None
    assert np.isneginf(solid.log_moles)
    assert solid.log_qk == 0.0
    assert solid.affinity == 0.0


def test_read_solid_blocks_skips_overflowed_rows() -> None:
    """Ensure that `read_solid_blocks` skips rows with overflowed (starred) fields."""
    p = parser(" STAR1 * * * *", " STAR2 * * * *", "")
    p.read_solid_blocks()
    assert p._pure_solids == {}
    assert p._solid_solutions == {}
    assert p.line_num == 3


def test_read_solid_blocks_rejects_malformed_rows() -> None:
    """Ensure that `read_solid_blocks` raises a `ParserError` for rows with the wrong number of columns."""
    with pytest.raises(ParserError, match="unexpected solid phase row format at line 0"):
        parser(" None", "").read_solid_blocks()


def test_read_solid_blocks_rejects_orphaned_end_members() -> None:
    """Ensure that `read_solid_blocks` raises a `ParserError` for an end member without a solid solution."""
    with pytest.raises(ParserError, match="unexpected end member"):
        parser(*SOLID_PHASES_BLOCK[7:9], "").read_solid_blocks()


def test_read_solid_phases() -> None:
    """Ensure that `read_solid_phases` reads the solid phases and mass and volume totals, ignoring the grand summary."""
    p = parser(*SOLID_PHASES_BLOCK)
    p.read_solid_phases()
    assert list(p._pure_solids) == ["magnetite"]
    assert list(p._solid_solutions) == ["talc-ss"]
    assert p._solid_mass_created == pytest.approx(0.108592)
    assert p._solid_mass_destroyed == pytest.approx(0.344)
    assert p._solid_mass_change == pytest.approx(-0.235408)
    assert p._solid_volume_created == pytest.approx(1.0)
    assert p._solid_volume_destroyed == 0.0
    assert p._solid_volume_change == pytest.approx(1.0)


def test_read_solid_phases_without_solids() -> None:
    """Ensure that `read_solid_phases` reads the mass and volume totals if there are no solid phases."""
    p = parser(*SOLID_PHASES_BLOCK[:4], " None", "", "", *SOLID_PHASES_BLOCK[11:])
    p.read_solid_phases()
    assert p._pure_solids == {}
    assert p._solid_solutions == {}
    assert p._solid_mass_created == pytest.approx(0.108592)


def test_read_solid_phases_without_grand_summary() -> None:
    """Ensure that `read_solid_phases` reads the mass and volume totals if there is no grand summary."""
    p = parser(*SOLID_PHASES_BLOCK[:11], *SOLID_PHASES_BLOCK[22:])
    p.read_solid_phases()
    assert list(p._pure_solids) == ["magnetite"]
    assert p._solid_mass_created == pytest.approx(0.108592)


def test_read_aqueous_saturation_states() -> None:
    """Ensure that `read_aqueous_saturation_states` advances past the saturation states of aqueous reactions."""
    p = parser(
        "      --- Saturation States of Aqueous Reactions Not Fixed at Equilibrium ---",
        "",
        "   Reaction                           Log Q/K    Affinity, kcal",
        "",
        " None",
        "",
    )
    p.read_aqueous_saturation_states()
    assert p.line_num == 5


def test_read_pure_solid_saturation_states() -> None:
    """Ensure that `read_pure_solid_saturation_states` reads the saturation states, skipping overflowed rows."""
    p = parser(
        *saturation_block(
            "Saturation States of Pure Solids",
            "     barite                       -4.38511     -9.49402",
            "     magnetite                     0.00000      0.00000     SATD",
            "     goethite                      1.74899      3.78667     SSATD",
            "     graphite                   **********   **********",
        ),
    )
    p._pure_solids["magnetite"] = PureSolidAccum(name="magnetite", log_moles=np.float64(-3.5567))
    p.read_pure_solid_saturation_states()
    assert list(p._pure_solids) == ["magnetite", "barite", "goethite"]
    assert p._pure_solids["barite"] == PureSolidAccum(
        name="barite",
        log_qk=np.float64(-4.38511),
        affinity=np.float64(-9.49402),
    )
    assert p._pure_solids["magnetite"] == PureSolidAccum(
        name="magnetite",
        log_qk=np.float64(0.0),
        affinity=np.float64(0.0),
        log_moles=np.float64(-3.5567),
    )


def test_read_pure_solid_saturation_states_without_phases() -> None:
    """Ensure that `read_pure_solid_saturation_states` reads no phases if there are none."""
    p = parser(*saturation_block("Saturation States of Pure Solids", " None"))
    p.read_pure_solid_saturation_states()
    assert p._pure_solids == {}


@pytest.mark.parametrize(
    ("row", "message"),
    [
        ("     barite      -4.38511     -9.49402     INVALID", "unexpected value in State column"),
        ("     barite      -4.38511     -9.49402     SATD  SATD", "too many columns"),
    ],
    ids=["invalid-state", "too-many-columns"],
)
def test_read_pure_solid_saturation_states_rejects_malformed_rows(row: str, message: str) -> None:
    """
    Ensure that `read_pure_solid_saturation_states` raises a `ParserError` for malformed rows.

    @param row     The malformed row
    @param message The expected error message
    """
    p = parser(*saturation_block("Saturation States of Pure Solids", row))
    with pytest.raises(ParserError, match=message):
        p.read_pure_solid_saturation_states()


def test_read_liquid_saturation_states() -> None:
    """Ensure that `read_liquid_saturation_states` advances past the saturation states of pure liquids."""
    p = parser(
        *saturation_block(
            "Saturation States of Pure Liquids",
            "     H2O                          -0.00017     -0.00037",
            "     Hg                            0.00000      0.00000     SATD",
        ),
    )
    p.read_liquid_saturation_states()
    assert p.line_num == 6


@pytest.mark.parametrize(
    ("row", "message"),
    [
        ("     H2O      -0.00017     -0.00037     INVALID", "unexpected value in State column"),
        ("     H2O      -0.00017     -0.00037     SATD  SATD", "too many columns"),
    ],
    ids=["invalid-state", "too-many-columns"],
)
def test_read_liquid_saturation_states_rejects_malformed_rows(row: str, message: str) -> None:
    """
    Ensure that `read_liquid_saturation_states` raises a `ParserError` for malformed rows.

    @param row     The malformed row
    @param message The expected error message
    """
    p = parser(*saturation_block("Saturation States of Pure Liquids", row))
    with pytest.raises(ParserError, match=message):
        p.read_liquid_saturation_states()


def test_read_solid_solution_saturation_states() -> None:
    """Ensure that `read_solid_solution_saturation_states` reads the saturation states of the solid solutions."""
    p = parser(
        *saturation_block(
            "Saturation States of Solid Solutions",
            "     talc-ss                      0.00000      0.00000     SATD",
            "     biotite-ss                 **********   **********",
        ),
    )
    p.read_solid_solution_saturation_states()
    assert p._solid_solutions == {
        "talc-ss": SolidSolutionAccum(name="talc-ss", log_qk=np.float64(0.0), affinity=np.float64(0.0)),
    }


def test_read_solid_solution_saturation_states_fills_end_members_from_pure_solids() -> None:
    """Ensure that `read_solid_solution_saturation_states` takes unset end-member saturation states from pure solids."""
    p = parser(*saturation_block("Saturation States of Solid Solutions", " None"))
    p._pure_solids["talc"] = PureSolidAccum(name="talc", log_qk=np.float64(-1.0), affinity=np.float64(-2.0))
    p._solid_solutions["talc-ss"] = SolidSolutionAccum(
        name="talc-ss",
        end_members={
            "talc": EndMemberAccum(name="talc"),
            "minnesotaite": EndMemberAccum(name="minnesotaite"),
        },
    )
    p.read_solid_solution_saturation_states()
    end_members = p._solid_solutions["talc-ss"].end_members
    assert end_members["talc"] == EndMemberAccum(name="talc", log_qk=np.float64(-1.0), affinity=np.float64(-2.0))
    assert end_members["minnesotaite"] == EndMemberAccum(name="minnesotaite")


def test_read_end_members() -> None:
    """Ensure that `read_end_members` reads the composition and activity of each end member."""
    end_members: dict[str, EndMemberAccum] = {}
    p = parser(*PRODUCT_PHASES_BLOCK[7:12])
    p.read_end_members(end_members)
    assert list(end_members) == ["talc", "minnesotaite"]
    assert end_members["talc"] == EndMemberAccum(
        name="talc",
        x=np.float64(0.8653),
        log_x=np.float64(-0.0628),
        log_lambda=np.float64(-0.1257),
        log_activity=np.float64(-0.1885),
    )


def test_read_mineral() -> None:
    """Ensure that `read_mineral` reads the saturation state of the solid solution."""
    phases: dict[str, SolidSolutionAccum] = {}
    p = parser(*PRODUCT_PHASES_BLOCK[13:16])
    p.read_mineral("Solid Solution Product Phases", phases, "talc-ss")
    assert phases == {"talc-ss": SolidSolutionAccum(name="talc-ss", log_qk=np.float64(0.0), affinity=np.float64(0.0))}
    assert p.line_num == 3


def test_read_mineral_rejects_unexpected_phase() -> None:
    """Ensure that `read_mineral` raises a `ParserError` if the mineral is not the expected phase."""
    p = parser(*PRODUCT_PHASES_BLOCK[13:16])
    with pytest.raises(ParserError, match=r"expected phase \(serpentine-ss\) and mineral \(talc-ss\) to match"):
        p.read_mineral("Solid Solution Product Phases", {}, "serpentine-ss")


def test_read_end_member_saturations() -> None:
    """Ensure that `read_end_member_saturations` reads the saturation state of each end member."""
    end_members = {name: EndMemberAccum(name=name) for name in ["talc", "minnesotaite"]}
    p = parser(*PRODUCT_PHASES_BLOCK[16:19])
    p.read_end_member_saturations("Solid Solution Product Phases", end_members)
    assert end_members["talc"] == EndMemberAccum(name="talc", log_qk=np.float64(0.0), affinity=np.float64(0.0))
    assert end_members["minnesotaite"] == EndMemberAccum(
        name="minnesotaite",
        log_qk=np.float64(-0.01),
        affinity=np.float64(-0.02),
    )


def test_read_end_member_saturations_rejects_unknown_end_member() -> None:
    """Ensure that `read_end_member_saturations` raises a `ParserError` for an end member that has not been read."""
    p = parser(*PRODUCT_PHASES_BLOCK[16:19])
    with pytest.raises(ParserError, match=r"unexpected end member \(talc\)"):
        p.read_end_member_saturations("Solid Solution Product Phases", {})


def test_read_end_member_saturations_rejects_invalid_state() -> None:
    """Ensure that `read_end_member_saturations` raises a `ParserError` for an unexpected value in the State column."""
    p = parser("   talc                             -0.0000         -0.0000   INVALID", "")
    with pytest.raises(ParserError, match="unexpected value in State column"):
        p.read_end_member_saturations("Solid Solution Product Phases", {"talc": EndMemberAccum(name="talc")})


def test_read_product_phases() -> None:
    """Ensure that `read_product_phases` reads each product phase, stopping on the line before the fugacities."""
    p = parser(*PRODUCT_PHASES_BLOCK)
    p.read_product_phases("Solid Solution Product Phases")
    assert p.match_header("Fugacities") is None
    p.advance()
    assert p.match_header("Fugacities") is not None
    talc = p._solid_solutions["talc-ss"]
    assert talc.log_qk == 0.0
    assert talc.affinity == 0.0
    assert list(talc.end_members) == ["talc", "minnesotaite"]
    assert talc.end_members["talc"].x == pytest.approx(0.8653)
    assert talc.end_members["minnesotaite"].affinity == pytest.approx(-0.02)


def test_read_product_phases_without_phases() -> None:
    """Ensure that `read_product_phases` reads no phases if there are none."""
    p = parser(*PRODUCT_PHASES_BLOCK[:2], " None", "", *PRODUCT_PHASES_BLOCK[-2:])
    p.read_product_phases("Solid Solution Product Phases")
    assert p._solid_solutions == {}
    p.advance()
    assert p.match_header("Fugacities") is not None


def test_read_product_phases_rejects_missing_header() -> None:
    """Ensure that `read_product_phases` raises a `ParserError`, reading no phases, if the header is missing."""
    p = parser("           --- Some Other Section ---", *PRODUCT_PHASES_BLOCK[1:])
    with pytest.raises(ParserError, match="expected Solid Solution Product Phases block"):
        p.read_product_phases("Solid Solution Product Phases")
    assert p._solid_solutions == {}


def test_read_fugacities() -> None:
    """Ensure that `read_fugacities` reads the fugacity of each gas, skipping those with overflowed (starred) fields."""
    p = parser(*FUGACITIES_BLOCK)
    p.read_fugacities()
    assert p._gases == [
        {"name": "H2O(g)", "log_fugacity": pytest.approx(1.15273)},
        {"name": "S2(g)", "log_fugacity": pytest.approx(-122.08616)},
    ]
