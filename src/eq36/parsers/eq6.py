"""Provide a parser for EQ6 output files."""

from __future__ import annotations

import re
import warnings
from pathlib import Path
from typing import TYPE_CHECKING

import numpy as np
from typing_extensions import Self, TypedDict, final, override

from eq36.parsers.exceptions import ParserError
from eq36.parsers.output import OutputParser
from eq36.parsers.utils import capture_header_pattern, safe_log10

if TYPE_CHECKING:
    import io

    from eq36.parsers.models import (
        AqueousSpecies,
        Element,
        Gas,
        PureSolid,
        Reactant,
        RedoxReaction,
        SolidSolution,
    )


class Eq6Output(TypedDict, closed=True, total=True):
    """Some Eq6Output."""

    log_xi: np.float64
    temperature: np.float64
    pressure: np.float64
    ph: np.float64
    eh: np.float64
    log_fo2: np.float64
    log_activity_water: np.float64
    log_ionic_strength: np.float64
    solute_mass: np.float64
    solvent_mass: np.float64
    solution_mass: np.float64
    tds: np.float64
    reactant_mass_reacted: np.float64
    reactant_mass_remaining: np.float64
    elements: list[Element]
    aqueous_species: list[AqueousSpecies]
    pure_solids: list[PureSolid]
    solid_solutions: list[SolidSolution]
    gases: list[Gas]
    reactants: list[Reactant]
    redox_reactions: list[RedoxReaction]
    pe: np.float64
    Ah: np.float64
    mole_fraction_water: np.float64
    log_gamma_water: np.float64
    osmotic_coefficient: np.float64
    stoichiometric_osmotic_coefficient: np.float64
    log_sum_molalities: np.float64
    log_sum_stoichiometric_molalities: np.float64
    log_stoichiometric_ionic_strength: np.float64
    ionic_asymmetry: np.float64
    stoichiometric_ionic_asymmetry: np.float64
    solute_fraction: np.float64
    solvent_fraction: np.float64
    charge_imbalance: np.float64
    solid_mass_created: np.float64
    solid_mass_destroyed: np.float64
    solid_mass_change: np.float64
    solid_volume_created: np.float64
    solid_volume_destroyed: np.float64
    solid_volume_change: np.float64

    pHCl: np.float64 | None
    expected_charge_imbalance: np.float64 | None
    charge_discrepancy: np.float64 | None
    sigma: np.float64 | None
    extended_alkalinity: np.float64 | None
    overall_affinity: np.float64 | None


@final
class Eq6OutputParser(OutputParser):
    """A parser for EQ6 output files."""

    path: list[Eq6Output]
    _xi: np.float64
    _log_xi: np.float64
    _expected_charge_imbalance: np.float64 | None
    _charge_discrepancy: np.float64 | None
    _sigma: np.float64 | None

    def __init__(self, file: str | Path | io.TextIOBase | None = None) -> None:
        """Create an Eq6OutputParser."""
        if file is None:
            file = Path("problem.6o")
        try:
            if isinstance(file, (str, Path)):
                with Path(file).open("r") as handle:
                    super().__init__(handle)
            else:
                super().__init__(file)
        except FileNotFoundError as e:
            msg = "failed to open 6o file"
            raise ParserError(msg) from e

        self.path = []
        self._xi = np.float64(np.nan)
        self._log_xi = np.float64(np.nan)
        self._expected_charge_imbalance = None
        self._charge_discrepancy = None
        self._sigma = None

        self._reset_step_accumulators()

    def _reset_step_accumulators(self) -> None:
        self._reset_common_accumulators()
        self._xi = np.float64(0.0)
        self._log_xi = np.float64(0.0)
        self._expected_charge_imbalance = None
        self._charge_discrepancy = None
        self._sigma = None

    @override
    def read_elemental_composition(self) -> None:
        self.consume_to_header("Elemental Composition of the Aqueous Solution")
        self.advance(n=2)
        if self.match_pattern(r"\s*Element\s+mg/kg\.sol\s+Molality\s*"):
            self.advance(n=2)
            table = self.read_basic_table("mass_fraction", "molality")
        elif self.match_pattern(r"\s*Element\s+mg/L\s+mg/kg\.sol\s+Molarity\s+Molality\s*"):
            self.advance(n=2)
            table = self.read_basic_table("mass_per_volume", "mass_fraction", "molarity", "molality")
        else:
            msg = "expected a table header"
            raise ParserError(msg)
        elements: list[Element] = []
        with warnings.catch_warnings():
            warnings.filterwarnings("ignore", category=RuntimeWarning)
            for name, props in table.items():
                elements.append(
                    {
                        "name": name,
                        "log_molality": safe_log10(props["molality"]),
                        "mass_fraction": props["mass_fraction"] * np.float64(1e-6),
                    }
                )
        self._elements = elements

    @override
    def read_numerical_composition(self) -> None:
        self.consume_to_header("Numerical Composition of the Aqueous Solution")
        self.advance(n=2)
        if self.match_pattern(r"\s*Species\s+mg/kg\.sol\s+Molality\s*"):
            self.advance(n=2)
            self.consume_basic_table("mass_fraction", "molality")
        elif self.match_pattern(r"\s*Species\s+mg/L\s+mg/kg\.sol\s+Molarity\s+Molality\s*"):
            self.advance(n=2)
            self.consume_basic_table("mass_per_volume", "mass_fraction", "molarity", "molality")
        else:
            msg = "expected a table header"
            raise ParserError(msg)

    @override
    def read_sensible_composition(self) -> None:
        self.consume_to_header("Sensible Composition of the Aqueous Solution")
        self.advance(n=2)
        if self.match_pattern(r"\s*Species\s+mg/kg\.sol\s+Molality\s*"):
            self.advance(n=2)
            self.consume_basic_table("mass_fraction", "molality")
        elif self.match_pattern(r"\s*Species\s+mg/L\s+mg/kg\.sol\s+Molarity\s+Molality\s*"):
            self.advance(n=2)
            self.consume_basic_table("mass_per_volume", "mass_fraction", "molarity", "molality")
        else:
            msg = "expected a table header"
            raise ParserError(msg)

    @override
    def read_bulk_properties(self) -> None:
        self._fo2, self._log_fo2 = self.read_log_property("Oxygen fugacity", units=["bars", "bar"])
        self._activity_water, self._log_activity_water = self.read_log_property("Activity of water")
        self._mole_fraction_water, self._log_mole_fraction_water = self.read_log_property("Mole fraction of water")
        self._activity_coefficient_water, self._log_activity_coefficient_water = self.read_log_property(
            "Activity coefficient of water",
        )
        self.consume_to_pattern(r"\s*Osmotic coefficient")
        self._osmotic_coefficient = self.read_basic_property("Osmotic coefficient")
        self._stoichiometric_osmotic_coefficient = self.read_basic_property("Stoichiometric osmotic coefficient")
        self.consume_to_pattern(r"\s*Sum of molalities")
        self._sum_molalities = self.read_basic_property("Sum of molalities")
        self._sum_stoichiometric_molalities = self.read_basic_property("Sum of stoichiometric molalities")
        self.consume_to_pattern(r"\s*Ionic strength \(I\)")
        self._ionic_strength = self.read_basic_property("Ionic strength (I)", units=["molal"])
        self._stoichiometric_ionic_strength = self.read_basic_property("Stoichiometric ionic strength", units=["molal"])
        self.consume_to_pattern(r"\s*Ionic asymmetry \(J\)")
        self._ionic_asymmetry = self.read_basic_property("Ionic asymmetry (J)", units=["molal"])
        self._stoichiometric_ionic_asymmetry = self.read_basic_property(
            "Stoichiometric ionic asymmetry",
            units=["molal"],
        )
        self.consume_to_pattern(r"\s*Solvent mass")
        self._solvent_mass = self.read_basic_property("Solvent mass", units=["grams", "gram", "g"])
        self._solute_mass = self.read_basic_property("Solutes (TDS) mass", units=["grams", "gram", "g"])
        self._solution_mass = self.read_basic_property("Aqueous solution mass", units=["grams", "gram", "g"])
        self.consume_to_pattern(r"\s*Solvent fraction")
        self._solvent_fraction = self.read_basic_property("Solvent fraction", units=["kg.h2o/kg.sol"])
        self._solute_fraction = self.read_basic_property("Solute fraction", units=["kg.tds/kg.sol"])
        self.consume_to_pattern(r"\s*Total dissolved solutes \(TDS\)")
        self._tds = self.read_basic_property("Total dissolved solutes (TDS)", units=["mg/kg.sol"])
        self.consume_to_header("More Precise Aqueous Phase Masses")
        self.advance(n=2)
        self._solvent_mass = self.read_basic_property("Solvent mass", units=["grams", "gram", "g"])
        self._solute_mass = self.read_basic_property("Solutes (TDS) mass", units=["grams", "gram", "g"])
        self._solution_mass = self.read_basic_property("Aqueous solution mass", units=["grams", "gram", "g"])
        with warnings.catch_warnings():
            warnings.filterwarnings("ignore", category=RuntimeWarning)
            self._log_ionic_strength = safe_log10(self._ionic_strength)
            self._log_stoichiometric_ionic_strength = safe_log10(self._stoichiometric_ionic_strength)
            self._log_sum_molalities = safe_log10(self._sum_molalities)
            self._log_sum_stoichiometric_molalities = safe_log10(self._sum_stoichiometric_molalities)
        self.read_alkalinity()

    @override
    def include_aqueous_species(self, name: str) -> bool:
        return name != "O2(g)"

    @override
    def read_charge_balance(self) -> None:
        self.consume_to_header("Aqueous Solution Charge Balance")
        self.advance(n=2)
        self._charge_imbalance = self.read_basic_property("Actual Charge imbalance", units=["eq"])
        self._expected_charge_imbalance = self.read_basic_property("Expected Charge imbalance", units=["eq"])
        self._charge_discrepancy = self.read_basic_property("Charge discrepancy", units=["eq"])
        self._sigma = self.read_basic_property("Sigma |equivalents|", units=["eq"])
        self.advance()
        _ = self.read_basic_property("Actual Charge imbalance", units=["eq/kg.solu"])
        _ = self.read_basic_property("Expected Charge imbalance", units=["eq/kg.solu"])
        _ = self.read_basic_property("Charge discrepancy", units=["eq/kg.solu"])
        _ = self.read_basic_property("Sigma |equivalents|", units=["eq/kg.solu"])
        self.advance()
        _ = self.read_basic_property("Relative charge discrepancy")

    def _build_point(self) -> Eq6Output:

        return {
            "log_xi": self._log_xi,
            "temperature": self._temperature,
            "pressure": self._pressure,
            "ph": self._ph,
            "eh": self._eh,
            "log_fo2": self._log_fo2,
            "log_activity_water": self._log_activity_water,
            "log_ionic_strength": self._log_ionic_strength,
            "solute_mass": self._solute_mass,
            "solvent_mass": self._solvent_mass,
            "solution_mass": self._solution_mass,
            "tds": self._tds,
            "reactant_mass_reacted": self._reactant_mass_reacted,
            "reactant_mass_remaining": self._reactant_mass_remaining,
            "elements": self._elements,
            "aqueous_species": self._aqueous_species,
            "pure_solids": [a.freeze() for a in self._pure_solids.values()],
            "solid_solutions": [a.freeze() for a in self._solid_solutions.values()],
            "gases": self._gases,
            "reactants": self._reactants,
            "redox_reactions": self._redox_reactions,
            "pe": self._pe,
            "Ah": self._ah,
            "mole_fraction_water": self._mole_fraction_water,
            "log_gamma_water": self._log_activity_coefficient_water,
            "osmotic_coefficient": self._osmotic_coefficient,
            "stoichiometric_osmotic_coefficient": self._stoichiometric_osmotic_coefficient,
            "log_sum_molalities": self._log_sum_molalities,
            "log_sum_stoichiometric_molalities": self._log_sum_stoichiometric_molalities,
            "log_stoichiometric_ionic_strength": self._log_stoichiometric_ionic_strength,
            "ionic_asymmetry": self._ionic_asymmetry,
            "stoichiometric_ionic_asymmetry": self._stoichiometric_ionic_asymmetry,
            "solute_fraction": self._solute_fraction,
            "solvent_fraction": self._solvent_fraction,
            "charge_imbalance": self._charge_imbalance,
            "solid_mass_created": self._solid_mass_created,
            "solid_mass_destroyed": self._solid_mass_destroyed,
            "solid_mass_change": self._solid_mass_change,
            "solid_volume_created": self._solid_volume_created,
            "solid_volume_destroyed": self._solid_volume_destroyed,
            "solid_volume_change": self._solid_volume_change,
            "pHCl": self._phcl,
            "expected_charge_imbalance": self._expected_charge_imbalance,
            "charge_discrepancy": self._charge_discrepancy,
            "sigma": self._sigma,
            "extended_alkalinity": self._extended_alkalinity,
            "overall_affinity": self._overall_affinity,
        }

    def _read_solid_solutions(self) -> None:
        summary_header = "Summary of Saturated and Supersaturated Phases"
        saturation_header = "Saturation States of Solid Solutions"
        if self.match_header(saturation_header):
            self.read_solid_solution_saturation_states()
            self.read_product_phases("Solid Solution Product Phases")
        elif not self.match_header(summary_header):
            header = re.match(capture_header_pattern(), self.line())
            got = f", got {header[1]!r}" if header is not None else ""
            msg = f"expected either {saturation_header!r} or {summary_header!r} header{got} at line {self.line_num}"
            raise ParserError(msg)

    def parse_step(self) -> Self:
        """Parse a step."""
        try:
            self.consume_blank_lines()
            self._xi = self.read_basic_property("Xi")
            self.advance()
            with warnings.catch_warnings():
                warnings.filterwarnings("ignore", category=RuntimeWarning)
                self._log_xi = safe_log10(self._xi)
            self.consume_blank_lines()
            self._temperature = self.read_basic_property("Temperature", units=["celsius", "c"])
            self.consume_blank_lines()
            self._pressure = self.read_basic_property("Pressure", units=["bars", "bar"])
            self.read_reactants()
            self.read_elemental_composition()
            self.read_numerical_composition()
            self.read_sensible_composition()
            self.read_ph_like()
            self.read_bulk_properties()
            self.read_charge_balance()
            self.read_aqueous_solute()
            self.read_redox_reactions()
            self.read_solid_phases()
            self.read_aqueous_saturation_states()
            self.read_pure_solid_saturation_states()
            self.read_liquid_saturation_states()
            self.consume_to_header(".*")
            if not self.eof():
                self._read_solid_solutions()
            self.read_fugacities()
        except Exception as e:
            msg = f"failed to parse EQ6 output at line {self.line_num}"
            raise ParserError(msg) from e
        self.path.append(self._build_point())
        self._reset_step_accumulators()
        return self

    def check_path_termination(self) -> None:
        """Check the path termination status."""
        pattern = re.compile(r"^\s*---\s+The reaction path has terminated (early|normally)\s+---\s*$")
        self.unconsume_to_pattern(pattern)
        if self.eof():
            msg = "no reaction path termination status found"
            raise ParserError(msg)

        match = pattern.match(self.line())
        if match is None:
            msg = "no reaction path termination status found"
            raise ParserError(msg)
        if match[1] != "normally":
            msg = "eq6 reaction path terminated early"
            raise ParserError(msg)

    @override
    def parse(self) -> Self:
        while self.advance_to_xi_step():
            _ = self.parse_step()
        self.check_path_termination()
        return self


_ = OutputParser.register(Eq6OutputParser)
