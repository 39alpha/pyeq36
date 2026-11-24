"""Provide a parser for EQ3 output files."""

from __future__ import annotations

import re
import warnings
from pathlib import Path
from typing import TYPE_CHECKING

import numpy as np
from typing_extensions import Self, TypedDict, final, override

from eq36.parsers.exceptions import ParserError
from eq36.parsers.output import OutputParser
from eq36.parsers.utils import safe_log10

if TYPE_CHECKING:
    import io

    from eq36.parsers.models import (
        AqueousSpecies,
        Element,
        Gas,
        PureSolid,
        RedoxReaction,
        SolidSolution,
    )


class Eq3Output(TypedDict, closed=True, total=True):
    """The output of Eq3."""

    temperature: np.float64
    pressure: np.float64
    ph: np.float64
    log_fo2: np.float64
    log_activity_water: np.float64
    eh: np.float64
    log_ionic_strength: np.float64
    solute_mass: np.float64
    solvent_mass: np.float64
    solution_mass: np.float64
    tds: np.float64
    elements: list[Element]
    aqueous_species: list[AqueousSpecies]
    pure_solids: list[PureSolid]
    solid_solutions: list[SolidSolution]
    gases: list[Gas]
    redox_reactions: list[RedoxReaction]
    mole_fraction_water: np.float64
    log_gamma_water: np.float64
    pe: np.float64
    Ah: np.float64
    log_stoichiometric_ionic_strength: np.float64
    ionic_asymmetry: np.float64
    stoichiometric_ionic_asymmetry: np.float64
    osmotic_coefficient: np.float64
    stoichiometric_osmotic_coefficient: np.float64
    log_sum_molalities: np.float64
    log_sum_stoichiometric_molalities: np.float64
    charge_imbalance: np.float64
    solute_fraction: np.float64
    solvent_fraction: np.float64

    pcH: np.float64 | None
    pHCl: np.float64 | None
    anions: np.float64 | None
    cations: np.float64 | None
    total_charge: np.float64 | None
    mean_charge: np.float64 | None
    solution_volume: np.float64 | None
    extended_alkalinity: np.float64 | None


@final
class Eq3OutputParser(OutputParser):
    """A parser for EQ3 output files."""

    output: Eq3Output | None
    _solution_volume: np.float64 | None
    _solution_density: np.float64 | None
    _cations: np.float64 | None
    _anions: np.float64 | None
    _total_charge: np.float64 | None
    _mean_charge: np.float64 | None

    def __init__(self, file: str | Path | io.TextIOBase | None = None) -> None:
        """Create an Eq3OutputParser."""
        if file is None:
            file = Path("problem.3o")
        try:
            if isinstance(file, (str, Path)):
                with Path(file).open("r") as handle:
                    super().__init__(handle)
            else:
                super().__init__(file)
        except FileNotFoundError as e:
            msg = "failed to open 3o file"
            raise ParserError(msg) from e

        self.output = None
        self._solution_volume = None
        self._solution_density = None
        self._cations = None
        self._anions = None
        self._total_charge = None
        self._mean_charge = None

    @override
    def read_elemental_composition(self) -> None:
        """Read elemental compositions."""
        self.consume_to_header("Elemental Composition of the Aqueous Solution")
        self.consume_to_pattern(r"\s*Element\s+mg/L\s+mg/kg\.sol\s+Molarity\s+Molality\s*")
        self.advance(n=2)
        table = self.read_basic_table("concentration", "mass_fraction", "molarity", "molality")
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
        self.consume_to_pattern(r"\s*Species\s+mg/L\s+mg/kg\.sol\s+Molarity\s+Molality\s*")
        self.advance(n=2)
        self.consume_basic_table("concentration", "mass_fraction", "molarity", "molality")

    @override
    def read_sensible_composition(self) -> None:
        self.consume_to_header("Sensible Composition of the Aqueous Solution")
        self.consume_to_pattern(r"\s*Species\s+mg/L\s+mg/kg\.sol\s+Molarity\s+Molality\s*")
        self.advance(n=2)
        self.consume_basic_table("concentration", "mass_fraction", "molarity", "molality")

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
        self.consume_to_pattern(r"\s*Aqueous solution volume")
        self._solution_volume = self.read_basic_property("Aqueous solution volume", units=["liters", "l"])
        self.consume_to_pattern(r"\s*Solvent fraction")
        self._solvent_fraction = self.read_basic_property("Solvent fraction", units=["kg.h2o/kg.sol"])
        self._solute_fraction = self.read_basic_property("Solute fraction", units=["kg.tds/kg.sol"])
        self.consume_to_pattern(r"\s*Total dissolved solutes \(TDS\)")
        self._tds = self.read_basic_property("Total dissolved solutes (TDS)", units=["mg/kg.sol"])
        self.consume_to_pattern(r"\s*Solution density")
        self._solution_density = self.read_basic_property("Solution density", units=["g/ml"])
        with warnings.catch_warnings():
            warnings.filterwarnings("ignore", category=RuntimeWarning)
            self._log_ionic_strength = safe_log10(self._ionic_strength)
            self._log_stoichiometric_ionic_strength = safe_log10(self._stoichiometric_ionic_strength)
            self._log_sum_molalities = safe_log10(self._sum_molalities)
            self._log_sum_stoichiometric_molalities = safe_log10(self._sum_stoichiometric_molalities)

    @override
    def read_charge_balance(self) -> None:
        self.consume_to_header("Electrical Balance Totals")
        self.advance(n=4)
        self._cations = self.read_basic_property("Sigma(mz) cations")
        self._anions = self.read_basic_property("Sigma(mz) anions")
        self._total_charge = self.read_basic_property("Total charge")
        self._mean_charge = self.read_basic_property("Mean charge")
        self._charge_imbalance = self.read_basic_property("Charge imbalance")
        self.advance(4)
        self.advance()
        self.advance(3)
        m = re.compile(r"^\s*---\s+Electrical Balancing on (.*)\s+---\s*$").match(self.line())
        if m is None:
            msg = f"expected Electrical Balancing block at {self.line_num}"
            raise ParserError(msg)
        self.advance(4)

        try:
            self.consume_basic_table("concentration", "mass_fraction", "molality")
        except ParserError:
            self.consume_basic_table("log_activity")

    def _build_point(self) -> Eq3Output:
        return {
            "temperature": self._temperature,
            "pressure": self._pressure,
            "ph": self._ph,
            "log_fo2": self._log_fo2,
            "log_activity_water": self._log_activity_water,
            "eh": self._eh,
            "log_ionic_strength": self._log_ionic_strength,
            "solute_mass": self._solute_mass,
            "solvent_mass": self._solvent_mass,
            "solution_mass": self._solution_mass,
            "tds": self._tds,
            "elements": self._elements,
            "aqueous_species": self._aqueous_species,
            "pure_solids": [a.freeze() for a in self._pure_solids.values()],
            "solid_solutions": [a.freeze() for a in self._solid_solutions.values()],
            "gases": self._gases,
            "redox_reactions": self._redox_reactions,
            "mole_fraction_water": self._mole_fraction_water,
            "log_gamma_water": self._log_activity_coefficient_water,
            "pe": self._pe,
            "Ah": self._ah,
            "log_stoichiometric_ionic_strength": self._log_stoichiometric_ionic_strength,
            "ionic_asymmetry": self._ionic_asymmetry,
            "stoichiometric_ionic_asymmetry": self._stoichiometric_ionic_asymmetry,
            "osmotic_coefficient": self._osmotic_coefficient,
            "stoichiometric_osmotic_coefficient": self._stoichiometric_osmotic_coefficient,
            "log_sum_molalities": self._log_sum_molalities,
            "log_sum_stoichiometric_molalities": self._log_sum_stoichiometric_molalities,
            "charge_imbalance": self._charge_imbalance,
            "solute_fraction": self._solute_fraction,
            "solvent_fraction": self._solvent_fraction,
            "pcH": self._pch,
            "pHCl": self._phcl,
            "anions": self._anions,
            "cations": self._cations,
            "total_charge": self._total_charge,
            "mean_charge": self._mean_charge,
            "solution_volume": self._solution_volume,
            "extended_alkalinity": self._extended_alkalinity,
        }

    @override
    def parse(self) -> Self:
        try:
            self.consume_to_pattern(r"\s*\* General\s*$")
            self.advance()
            self._temperature = self.read_basic_property("tempc")
            self.advance()
            self._pressure = self.read_basic_property("press")
            self.read_elemental_composition()
            self.read_numerical_composition()
            self.read_sensible_composition()
            self.read_bulk_properties()
            self.read_ph_like()
            self.read_alkalinity()
            self.read_charge_balance()
            self.read_aqueous_solute()
            self.read_redox_reactions()
            self.read_aqueous_saturation_states()
            self.read_pure_solid_saturation_states()
            self.read_liquid_saturation_states()
            self.read_solid_solution_saturation_states()

            header = "Saturation States of Hypothetical Solid Solutions"
            self.consume_to_header(header)
            if not self.eof():
                self.read_product_phases(header)
                self.read_fugacities()
        except Exception as e:
            msg = f"failed to parse EQ3 output at line {self.line_num}"
            raise ParserError(msg) from e

        if "Normal exit" not in self.lines[-1]:
            msg = "eq3 terminated early"
            raise ParserError(msg)

        self.output = self._build_point()
        return self


_ = OutputParser.register(Eq3OutputParser)
