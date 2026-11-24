"""An abstract output parser."""

from __future__ import annotations

import contextlib
import re
import warnings
from abc import ABC, abstractmethod
from typing import TYPE_CHECKING

import numpy as np
from typing_extensions import Self

from eq36.parsers.exceptions import ParserError
from eq36.parsers.models import (
    AqueousSpecies,
    Element,
    EndMemberAccum,
    Gas,
    PureSolidAccum,
    Reactant,
    RedoxReaction,
    SolidSolutionAccum,
)
from eq36.parsers.utils import capture_header_pattern, field_as_float, header_pattern, safe_log10

if TYPE_CHECKING:
    import io

EQ36_NEG_INF = -99999

path_separator = re.compile("^( -)+$")
blank_line = re.compile(r"^\s*$")
_pattern_cache: dict[str, re.Pattern[str]] = {}


class OutputParser(ABC):
    """An abstract output file parser."""

    line_num: int
    lines: list[str]
    _elements: list[Element]
    _aqueous_species: list[AqueousSpecies]
    _gases: list[Gas]
    _redox_reactions: list[RedoxReaction]
    _pure_solids: dict[str, PureSolidAccum]
    _solid_solutions: dict[str, SolidSolutionAccum]
    _pch: np.float64 | None
    _phcl: np.float64 | None
    _extended_alkalinity: np.float64 | None
    _temperature: np.float64
    _pressure: np.float64
    _ph: np.float64
    _eh: np.float64
    _pe: np.float64
    _ah: np.float64
    _fo2: np.float64
    _log_fo2: np.float64
    _activity_water: np.float64
    _log_activity_water: np.float64
    _mole_fraction_water: np.float64
    _log_mole_fraction_water: np.float64
    _activity_coefficient_water: np.float64
    _log_activity_coefficient_water: np.float64
    _osmotic_coefficient: np.float64
    _stoichiometric_osmotic_coefficient: np.float64
    _sum_molalities: np.float64
    _sum_stoichiometric_molalities: np.float64
    _ionic_strength: np.float64
    _stoichiometric_ionic_strength: np.float64
    _ionic_asymmetry: np.float64
    _stoichiometric_ionic_asymmetry: np.float64
    _log_ionic_strength: np.float64
    _log_stoichiometric_ionic_strength: np.float64
    _log_sum_molalities: np.float64
    _log_sum_stoichiometric_molalities: np.float64
    _solvent_mass: np.float64
    _solute_mass: np.float64
    _solution_mass: np.float64
    _solvent_fraction: np.float64
    _solute_fraction: np.float64
    _tds: np.float64
    _reactants: list[Reactant]
    _overall_affinity: np.float64 | None
    _reactant_mass_reacted: np.float64
    _reactant_mass_remaining: np.float64
    _solid_mass_created: np.float64
    _solid_mass_destroyed: np.float64
    _solid_mass_change: np.float64
    _solid_volume_created: np.float64
    _solid_volume_destroyed: np.float64
    _solid_volume_change: np.float64
    _charge_imbalance: np.float64

    def __init__(self, file: io.TextIOBase) -> None:  # noqa: PLR0915
        """Create an output parser."""
        self.line_num = 0
        self.lines = file.readlines()
        self._reset_common_accumulators()

        self._elements = []
        self._aqueous_species = []
        self._gases = []
        self._redox_reactions = []
        self._pure_solids = {}
        self._solid_solutions = {}
        self._pch = None
        self._phcl = None
        self._extended_alkalinity = None
        self._temperature = np.float64(np.nan)
        self._pressure = np.float64(np.nan)
        self._ph = np.float64(np.nan)
        self._eh = np.float64(np.nan)
        self._pe = np.float64(np.nan)
        self._ah = np.float64(np.nan)
        self._fo2 = np.float64(np.nan)
        self._log_fo2 = np.float64(np.nan)
        self._activity_water = np.float64(np.nan)
        self._log_activity_water = np.float64(np.nan)
        self._mole_fraction_water = np.float64(np.nan)
        self._log_mole_fraction_water = np.float64(np.nan)
        self._activity_coefficient_water = np.float64(np.nan)
        self._log_activity_coefficient_water = np.float64(np.nan)
        self._osmotic_coefficient = np.float64(np.nan)
        self._stoichiometric_osmotic_coefficient = np.float64(np.nan)
        self._sum_molalities = np.float64(np.nan)
        self._sum_stoichiometric_molalities = np.float64(np.nan)
        self._ionic_strength = np.float64(np.nan)
        self._stoichiometric_ionic_strength = np.float64(np.nan)
        self._ionic_asymmetry = np.float64(np.nan)
        self._stoichiometric_ionic_asymmetry = np.float64(np.nan)
        self._log_ionic_strength = np.float64(np.nan)
        self._log_stoichiometric_ionic_strength = np.float64(np.nan)
        self._log_sum_molalities = np.float64(np.nan)
        self._log_sum_stoichiometric_molalities = np.float64(np.nan)
        self._solvent_mass = np.float64(np.nan)
        self._solute_mass = np.float64(np.nan)
        self._solution_mass = np.float64(np.nan)
        self._solvent_fraction = np.float64(np.nan)
        self._solute_fraction = np.float64(np.nan)
        self._tds = np.float64(np.nan)
        self._reactants = []
        self._overall_affinity = None
        self._reactant_mass_reacted = np.float64(np.nan)
        self._reactant_mass_remaining = np.float64(np.nan)
        self._solid_mass_created = np.float64(np.nan)
        self._solid_mass_destroyed = np.float64(np.nan)
        self._solid_mass_change = np.float64(np.nan)
        self._solid_volume_created = np.float64(np.nan)
        self._solid_volume_destroyed = np.float64(np.nan)
        self._solid_volume_change = np.float64(np.nan)
        self._charge_imbalance = np.float64(np.nan)

    def _reset_common_accumulators(self) -> None:  # noqa: PLR0915
        """Reset the accumulators."""
        self._elements = []
        self._aqueous_species = []
        self._gases = []
        self._redox_reactions = []

        self._pure_solids = {}
        self._solid_solutions = {}

        self._pch = None
        self._phcl = None
        self._extended_alkalinity = None
        self._temperature = np.float64(np.nan)
        self._pressure = np.float64(np.nan)
        self._ph = np.float64(np.nan)
        self._eh = np.float64(np.nan)
        self._pe = np.float64(np.nan)
        self._ah = np.float64(np.nan)

        self._fo2 = np.float64(np.nan)
        self._log_fo2 = np.float64(np.nan)
        self._activity_water = np.float64(np.nan)
        self._log_activity_water = np.float64(np.nan)
        self._mole_fraction_water = np.float64(np.nan)
        self._log_mole_fraction_water = np.float64(np.nan)
        self._activity_coefficient_water = np.float64(np.nan)
        self._log_activity_coefficient_water = np.float64(np.nan)

        self._osmotic_coefficient = np.float64(np.nan)
        self._stoichiometric_osmotic_coefficient = np.float64(np.nan)
        self._sum_molalities = np.float64(np.nan)
        self._sum_stoichiometric_molalities = np.float64(np.nan)
        self._ionic_strength = np.float64(np.nan)
        self._stoichiometric_ionic_strength = np.float64(np.nan)
        self._ionic_asymmetry = np.float64(np.nan)
        self._stoichiometric_ionic_asymmetry = np.float64(np.nan)

        self._log_ionic_strength = np.float64(np.nan)
        self._log_stoichiometric_ionic_strength = np.float64(np.nan)
        self._log_sum_molalities = np.float64(np.nan)
        self._log_sum_stoichiometric_molalities = np.float64(np.nan)

        self._solvent_mass = np.float64(np.nan)
        self._solute_mass = np.float64(np.nan)
        self._solution_mass = np.float64(np.nan)
        self._solvent_fraction = np.float64(np.nan)
        self._solute_fraction = np.float64(np.nan)
        self._tds = np.float64(np.nan)

        self._reactants = []
        self._overall_affinity = None
        self._reactant_mass_reacted = np.float64(np.nan)
        self._reactant_mass_remaining = np.float64(np.nan)

        self._solid_mass_created = np.float64(np.nan)
        self._solid_mass_destroyed = np.float64(np.nan)
        self._solid_mass_change = np.float64(np.nan)
        self._solid_volume_created = np.float64(np.nan)
        self._solid_volume_destroyed = np.float64(np.nan)
        self._solid_volume_change = np.float64(np.nan)

        self._charge_imbalance = np.float64(np.nan)

    def eof(self) -> bool:
        """Determine if the end of the file has been reached."""
        return not (0 <= self.line_num < len(self.lines))

    def retreat(self, n: int = 1) -> None:
        """Retreat some number of lines."""
        self.line_num -= n

    def advance(self, n: int = 1) -> None:
        """Advance some number of lines."""
        self.line_num += n

    def line(self) -> str:
        """Get the current line."""
        return self.lines[self.line_num]

    def peek(self) -> str:
        """Get the next line."""
        return self.lines[self.line_num + 1]

    def is_blank(self) -> bool:
        """Determine if the current line is blank."""
        return blank_line.match(self.line()) is not None

    def match_pattern(self, pattern: str | re.Pattern[str]) -> re.Match[str] | None:
        """Determine if the current line matches a pattern."""
        if isinstance(pattern, str):
            compiled = _pattern_cache.get(pattern)
            if compiled is None:
                compiled = _pattern_cache[pattern] = re.compile(pattern)
            pattern = compiled
        return pattern.match(self.line())

    def match_header(self, header: str) -> re.Match[str] | None:
        """Determine if the current line matches a header pattern."""
        return self.match_pattern(header_pattern(header))

    def unconsume_to_pattern(self, pattern: str | re.Pattern[str]) -> None:
        """Unconsume lines until a pattern is reached."""
        if isinstance(pattern, str):
            compiled = _pattern_cache.get(pattern)
            if compiled is None:
                compiled = _pattern_cache[pattern] = re.compile(pattern)
            pattern = compiled
        while self.eof():
            self.retreat()
        while not self.eof() and not pattern.match(self.line()):
            self.retreat()

    def consume_to_pattern(self, pattern: str | re.Pattern[str]) -> None:
        """Consume lines until a pattern is reached."""
        if isinstance(pattern, str):
            compiled = _pattern_cache.get(pattern)
            if compiled is None:
                compiled = _pattern_cache[pattern] = re.compile(pattern)
            pattern = compiled
        lines = self.lines
        line_num = self.line_num
        num_lines = len(lines)
        while line_num < num_lines and not pattern.match(lines[line_num]):
            line_num += 1
        self.line_num = line_num

    def consume_while_pattern(self, pattern: str | re.Pattern[str]) -> None:
        """Consume lines until a pattern fails to match."""
        if isinstance(pattern, str):
            compiled = _pattern_cache.get(pattern)
            if compiled is None:
                compiled = _pattern_cache[pattern] = re.compile(pattern)
            pattern = compiled
        lines = self.lines
        line_num = self.line_num
        num_lines = len(lines)
        while line_num < num_lines and pattern.match(lines[line_num]):
            line_num += 1
        self.line_num = line_num

    def consume_blank_lines(self) -> None:
        """Consume blank lines."""
        self.consume_while_pattern(blank_line)

    def consume_to_header(self, header: str) -> None:
        """Consume lines until a header is encountered."""
        self.consume_to_pattern(header_pattern(header))

    def advance_to_xi_step(self) -> bool:
        """Advance until a new Xi step is encountered."""
        self.consume_to_pattern(r"\s*Stepping to Xi")
        if self.eof():
            return False
        found_separator = False
        while not self.eof():
            if path_separator.match(self.line()):
                self.advance()
                found_separator = True
                break
            self.advance()
        if not found_separator:
            msg = "expected path separator after Stepping to Xi"
            raise ParserError(msg)
        return True

    def read_key_value(self) -> tuple[str, np.float64]:
        """Read a key value pair."""
        key, value = self.line().strip().split("=")
        return key, field_as_float(value)

    def read_key_value_unit(self) -> tuple[str, np.float64, str]:
        """Read a key value pair with a unit."""
        key, value = self.line().strip().split("=")
        value, unit = value.strip().split()
        return key, field_as_float(value), unit

    def read_basic_property(self, name: str, units: list[str] | None = None, advance: bool = True) -> np.float64:
        """Read a basic property."""
        line = self.line().strip()
        if not line.startswith(f"{name}="):
            msg = f"expected {name} entry"
            raise ParserError(msg)
        if units is None or len(units) == 0:
            _default_key, value = self.read_key_value()
        else:
            _default_key, value, unit = self.read_key_value_unit()
            if unit.lower() not in units:
                msg = f"expected {name} in {units[0]}"
                raise ParserError(msg)
        if advance:
            self.advance()
        return value

    def read_log_property(self, name: str, units: list[str] | None = None) -> tuple[np.float64, np.float64]:
        """Read a log-valued property."""
        if len(name) == 0:
            msg = "expected name to be a non-empty string"
            raise ParserError(msg)
        log_name = "Log " + name.lower()
        self.consume_to_pattern(rf"\s*{name}")
        value = self.read_basic_property(name, units=units)
        log_value = self.read_basic_property(log_name)
        return value, log_value

    def read_basic_table(
        self,
        *column_names: str,
        row_names: list[str] | None = None,
    ) -> dict[str, dict[str, np.float64]]:
        """Read a table of values."""
        table: dict[str, dict[str, np.float64]] = {}
        lines = self.lines
        line_num = self.line_num
        num_lines = len(lines)
        _blank = blank_line
        while line_num < num_lines and not _blank.match(lines[line_num]):
            name, *columns = lines[line_num].strip().split()
            if row_names is not None:
                if len(table) >= len(row_names):
                    msg = f"expected {len(row_names)} rows, got more at line {line_num}"
                    raise ParserError(msg)
                name = row_names[len(table)]
            if len(column_names) != len(columns):
                msg = f"expected {len(column_names)} columns, got {len(columns)} at line {line_num}"
                raise ParserError(msg)
            table[name] = dict(zip(column_names, map(field_as_float, columns), strict=True))
            line_num += 1
        self.line_num = line_num
        if row_names is not None and len(table) != len(row_names):
            msg = f"expected {len(row_names)} rows, got {len(table)} at line {self.line_num}"
            raise ParserError(msg)
        return table

    def consume_basic_table(self, *column_names: str, row_names: list[str] | None = None) -> None:
        """Consume a basic table."""
        _ = self.read_basic_table(*column_names, row_names=row_names)

    # NOTE: The strict positional arguments are necessary to satisfy both ruff
    #       and pyrefly. Otherwise we get either an unused variable or invalid
    #       override down the line.
    def include_aqueous_species(self, _name: str, /) -> bool:
        """Whether or not aqueous species should be included."""
        return True

    @abstractmethod
    def read_elemental_composition(self) -> None:
        """Read elemental compositions."""

    @abstractmethod
    def read_numerical_composition(self) -> None:
        """Read numerical compositions."""

    @abstractmethod
    def read_sensible_composition(self) -> None:
        """Read sensible compositions."""

    @abstractmethod
    def read_bulk_properties(self) -> None:
        """Read bulk properties."""

    @abstractmethod
    def read_charge_balance(self) -> None:
        """Read charge balance."""

    def read_ph_like(self) -> None:
        """Read a the pH, Eh, pe- and Ah on various scales."""
        self.consume_to_header("The pH, Eh, pe-, and Ah on various pH scales")
        self.advance(n=4)
        while not self.eof() and not self.is_blank():
            *scale, ph, eh, pe, ah = self.line().strip().split()
            if "*" in ph or "*" in eh or "*" in pe or "*" in ah:
                self.advance()
                continue
            scale_name = " ".join(scale)
            if scale_name in ["NBS pH scale", "NBS"]:
                self._ph = field_as_float(ph)
                self._eh = field_as_float(eh)
                self._pe = field_as_float(pe)
                self._ah = field_as_float(ah)
            self.advance()
        self.consume_blank_lines()

        with contextlib.suppress(Exception):
            self._pch = self.read_basic_property("pcH")

        with contextlib.suppress(Exception):
            self._phcl = self.read_basic_property("pHCl")

    def read_alkalinity(self) -> None:
        """Read the alkalinity block."""
        self._extended_alkalinity = None
        self.consume_to_pattern(r"^.*Alkalinity.*$")
        if self.eof() or "is not defined" in self.line():
            return
        pattern = re.compile(r"^\s*---\s+(.*) Total Alkalinity\s+--")
        found_extended = False
        while not found_extended:
            self.consume_to_pattern(pattern)
            m = pattern.match(self.line())
            if m is None:
                msg = f"unexpected state in OutputParser at line {self.line_num}"
                raise ParserError(msg)
            found_extended = m[1] == "Extended"
            self.advance(2)
            alkalinity_s, _units = self.line().strip().split()
            if found_extended:
                self._extended_alkalinity = field_as_float(alkalinity_s)
            self.advance()
            while not self.eof() and not self.is_blank():
                self.advance()

    def read_aqueous_solute(self) -> None:
        """Read the aqueous solutes."""
        self.consume_to_header("Distribution of Aqueous Solute Species")
        self.consume_to_pattern(r"\s*Species\s+Molality\s+Log Molality\s+Log Gamma\s+Log Activity\s*")
        self.advance(n=2)
        species_list: list[AqueousSpecies] = []
        lines = self.lines
        line_num = self.line_num
        num_lines = len(lines)
        _blank = blank_line
        while line_num < num_lines and not _blank.match(lines[line_num]):
            species, molality_s, log_molality_s, log_gamma_s, log_activity_s = lines[line_num].strip().split()
            if "*" in molality_s or "*" in log_molality_s or "*" in log_gamma_s or "*" in log_activity_s:
                line_num += 1
                continue
            if not self.include_aqueous_species(species):
                line_num += 1
                continue
            molality = field_as_float(molality_s)
            log_activity = field_as_float(log_activity_s)
            species_list.append(
                {
                    "name": species,
                    "log_molality": np.float64(-np.inf) if molality == 0 else field_as_float(log_molality_s),
                    "log_activity": np.float64(-np.inf) if log_activity == EQ36_NEG_INF else log_activity,
                    "log_gamma": field_as_float(log_gamma_s),
                }
            )
            line_num += 1
        self.line_num = line_num
        self._aqueous_species = species_list

    def read_redox_reactions(self) -> None:
        """Read the redox reactions."""
        self.consume_to_header("Aqueous Redox Reactions")
        self.consume_to_pattern(r"\s*Couple\s+Eh, volts\s+pe-\s+log fO2\s+Ah, kcal\s*")
        self.advance(n=2)
        reactions: list[RedoxReaction] = []
        while not self.eof() and not self.is_blank():
            couple, eh, pe, log_fo2, ah = self.line().strip().split()
            if "*" in eh or "*" in pe or "*" in log_fo2 or "*" in ah:
                self.advance()
                continue
            reactions.append(
                {
                    "couple": couple,
                    "eh": field_as_float(eh),
                    "pe": field_as_float(pe),
                    "log_fo2": field_as_float(log_fo2),
                    "ah": field_as_float(ah),
                },
            )
            self.advance()
        self._redox_reactions = reactions

    def read_reactants(self) -> None:
        """Read the reactants."""
        self._reactants = []
        self._overall_affinity = None
        self._reactant_mass_reacted = np.float64(0.0)
        self._reactant_mass_remaining = np.float64(0.0)
        self.consume_to_header("Reactant Summary")
        self.consume_to_pattern(r"^\s+Reactant\s+Moles\s+Delta moles\s+Mass, g\s+Delta mass, g\s*$")
        self.advance()
        self.consume_blank_lines()
        if self.line().strip() == "None":
            return
        raw: dict[str, dict[str, np.float64]] = {}
        with warnings.catch_warnings():
            warnings.filterwarnings("ignore", category=RuntimeWarning)
            while not self.eof() and not self.is_blank():
                name, moles, delta_moles, mass, delta_mass = self.line().strip().split()
                raw[name] = {
                    "log_moles_remaining": safe_log10(field_as_float(moles)),
                    "log_moles_reacted": safe_log10(field_as_float(delta_moles)),
                    "log_mass_remaining": safe_log10(field_as_float(mass)),
                    "log_mass_reacted": safe_log10(field_as_float(delta_mass)),
                }
                self.advance()
        self.consume_blank_lines()
        self._reactant_mass_remaining = self.read_basic_property("Mass remaining", units=["grams", "gram", "g"])
        self._reactant_mass_reacted = self.read_basic_property("Mass destroyed", units=["grams", "gram", "g"])
        self.consume_to_pattern(r"^\s+Reactant\s+Affinity\s+Rel\. Rate\s*$")
        self.advance(n=3)
        while not self.eof() and not self.is_blank():
            name, affinity_s, relative_rate_s = self.line().strip().split()
            if name not in raw:
                msg = f"found affinity for unexpected reactant at line {self.line_num}"
                raise ParserError(msg)
            if "*" in affinity_s or "*" in relative_rate_s:
                self.advance()
                continue
            raw[name]["affinity"] = field_as_float(affinity_s)
            raw[name]["relative_rate"] = field_as_float(relative_rate_s)
            self.advance()
        self.consume_blank_lines()
        self._overall_affinity = self.read_basic_property(
            "Affinity of the overall irreversible reaction",
            units=["kcal", "kcal."],
        )
        self.consume_blank_lines()
        for name, props in raw.items():
            if "affinity" not in props or "relative_rate" not in props:
                continue
            self._reactants.append(
                {
                    "name": name,
                    "affinity": props["affinity"],
                    "relative_rate": props["relative_rate"],
                    "log_moles_reacted": props["log_moles_reacted"],
                    "log_moles_remaining": props["log_moles_remaining"],
                    "log_mass_reacted": props["log_mass_reacted"],
                    "log_mass_remaining": props["log_mass_remaining"],
                },
            )

    def read_solid_blocks(self) -> None:  # noqa: PLR0912,PLR0915,C901
        """Read the solid blocks."""

        def is_end_member(s: str) -> bool:
            return s.startswith("   ")

        parent_phase: str | None = None
        with warnings.catch_warnings():
            warnings.filterwarnings("ignore", category=RuntimeWarning)
            lines = self.lines
            line_num = self.line_num
            num_lines = len(lines)
            _blank = blank_line
            while line_num < num_lines and not _blank.match(lines[line_num]):
                line = lines[line_num]
                next_line = lines[line_num + 1] if line_num + 1 < num_lines else ""
                try:
                    solid, log_moles_s, moles_s, mass_s, volume_s = line.strip().split()
                except ValueError as e:
                    msg = f"unexpected solid phase row format at line {line_num}"
                    raise ParserError(msg) from e
                if "*" in log_moles_s or "*" in moles_s or "*" in mass_s or "*" in volume_s:
                    if _blank.match(next_line):
                        line_num += 2
                    else:
                        line_num += 1
                    continue
                log_moles_value = field_as_float(log_moles_s)
                if log_moles_value == EQ36_NEG_INF:
                    log_moles_value = np.float64(-np.inf)
                mass_value = field_as_float(mass_s)
                volume_value = field_as_float(volume_s)
                if is_end_member(line):
                    if parent_phase is None:
                        msg = "unexpected end member"
                        raise ParserError(msg)
                    if parent_phase not in self._solid_solutions:
                        self._solid_solutions[parent_phase] = SolidSolutionAccum(name=parent_phase)
                    end_members = self._solid_solutions[parent_phase].end_members
                    if solid not in end_members:
                        end_members[solid] = EndMemberAccum(name=solid)
                    em = end_members[solid]
                    em.log_moles = log_moles_value
                    em.log_mass = safe_log10(mass_value)
                    em.log_volume = safe_log10(volume_value)
                elif is_end_member(next_line) and not _blank.match(next_line):
                    parent_phase = solid
                    if solid not in self._solid_solutions:
                        self._solid_solutions[solid] = SolidSolutionAccum(name=solid)
                    ss = self._solid_solutions[solid]
                    ss.log_moles = log_moles_value
                    ss.log_mass = safe_log10(mass_value)
                    ss.log_volume = safe_log10(volume_value)
                else:
                    if solid not in self._pure_solids:
                        self._pure_solids[solid] = PureSolidAccum(name=solid)
                    ps = self._pure_solids[solid]
                    ps.log_moles = log_moles_value
                    ps.log_mass = safe_log10(mass_value)
                    ps.log_volume = safe_log10(volume_value)
                    if solid.startswith("fix_f"):
                        ps.log_qk = np.float64(0.0)
                        ps.affinity = np.float64(0.0)
                    parent_phase = None
                if _blank.match(next_line):
                    line_num += 2
                else:
                    line_num += 1
            self.line_num = line_num

    def read_solid_phases(self) -> None:
        """Read the solid phases."""
        self._solid_mass_created = np.float64(0.0)
        self._solid_mass_destroyed = np.float64(0.0)
        self._solid_mass_change = np.float64(0.0)
        self._solid_volume_created = np.float64(0.0)
        self._solid_volume_destroyed = np.float64(0.0)
        self._solid_volume_change = np.float64(0.0)
        self.consume_to_header(r"Summary of Solid Phases \(ES\)")
        self.consume_to_pattern(r"\s*Phase/End-member\s+Log moles\s+Moles\s+Grams\s+Volume, cm3\s*")
        self.advance(n=2)
        if "None" in self.line():
            self.advance(n=3)
        else:
            while not self.eof() and "None" not in self.line() and not self.is_blank():
                self.read_solid_blocks()
            self.advance()
        if self.match_pattern(r"^\s*---\s+Grand Summary of Solid Phases \(ES \+ PRS \+ Reactants\)\s+---\s*$"):
            self.consume_to_pattern(r"\s*Mass, grams\s+Volume, cm3\s*")
            self.advance(n=2)
        else:
            self.advance(n=2)
        summary = self.read_basic_table("mass", "volume", row_names=["created", "destroyed", "net"])
        self._solid_mass_created = summary["created"]["mass"]
        self._solid_mass_destroyed = summary["destroyed"]["mass"]
        self._solid_mass_change = summary["net"]["mass"]
        self._solid_volume_created = summary["created"]["volume"]
        self._solid_volume_destroyed = summary["destroyed"]["volume"]
        self._solid_volume_change = summary["net"]["volume"]

    def read_aqueous_saturation_states(self) -> None:
        """Read the aqueous saturation states."""
        self.consume_to_header("Saturation States of Aqueous Reactions Not Fixed at Equilibrium")
        self.consume_to_pattern(r"\s*Reaction\s+Log Q/K\s+Affinity, kcal\s*")
        self.advance(n=2)
        while not self.eof() and not self.is_blank():
            self.advance()

    def _read_saturation_state_rows(self, header: str) -> dict[str, tuple[np.float64, np.float64]]:
        """Read staturation state rows."""
        rows: dict[str, tuple[np.float64, np.float64]] = {}
        self.consume_to_header(header)
        self.consume_to_pattern(r"\s*Phase\s+Log Q/K\s+Affinity, kcal\s*")
        self.advance(n=2)
        lines = self.lines
        line_num = self.line_num
        num_lines = len(lines)
        _blank = blank_line
        while line_num < num_lines and not _blank.match(lines[line_num]):
            cur = lines[line_num].strip()
            if cur == "None":
                break
            phase, log_qk, affinity, *rest = cur.split()
            if len(rest) > 1:
                msg = f"too many columns in {header} at line {line_num}"
                raise ParserError(msg)
            if len(rest) != 0 and rest[0] not in ["SATD", "SSATD"]:
                msg = f"unexpected value in State column of {header} at line {line_num}"
                raise ParserError(msg)
            if "*" in log_qk or "*" in affinity:
                line_num += 1
                continue
            rows[phase] = (field_as_float(log_qk), field_as_float(affinity))
            line_num += 1
        self.line_num = line_num
        return rows

    def read_pure_solid_saturation_states(self) -> None:
        """Read the pure solid saturation states."""
        for phase, (log_qk, affinity) in self._read_saturation_state_rows("Saturation States of Pure Solids").items():
            if phase not in self._pure_solids:
                self._pure_solids[phase] = PureSolidAccum(name=phase)
            self._pure_solids[phase].log_qk = log_qk
            self._pure_solids[phase].affinity = affinity

    def read_liquid_saturation_states(self) -> None:
        """Read the liquid saturation states."""
        self.consume_to_header("Saturation States of Pure Liquids")
        self.consume_to_pattern(r"\s*Phase\s+Log Q/K\s+Affinity, kcal\s*")
        self.advance(n=2)
        while not self.eof() and not self.is_blank():
            _phase, _log_qk, _affinity, *rest = self.line().strip().split()
            if len(rest) > 1:
                msg = f"too many columns in Saturation States of Pure Liquids at line {self.line_num}"
                raise ParserError(msg)
            if len(rest) != 0 and rest[0] not in ["SATD", "SSATD"]:
                msg = (
                    "unexpected value in State column of Saturation States of Pure Liquids block at line"
                    f" {self.line_num}"
                )
                raise ParserError(msg)
            self.advance()

    def read_solid_solution_saturation_states(self) -> None:
        """Read the solid solution saturation states."""
        for phase, (log_qk, affinity) in self._read_saturation_state_rows(
            "Saturation States of Solid Solutions",
        ).items():
            if phase not in self._solid_solutions:
                self._solid_solutions[phase] = SolidSolutionAccum(name=phase)
            self._solid_solutions[phase].log_qk = log_qk
            self._solid_solutions[phase].affinity = affinity
        for props in self._solid_solutions.values():
            for end_member, em_props in props.end_members.items():
                if em_props.log_qk is None and end_member in self._pure_solids:
                    em_props.log_qk = self._pure_solids[end_member].log_qk
                if em_props.affinity is None and end_member in self._pure_solids:
                    em_props.affinity = self._pure_solids[end_member].affinity

    def read_end_members(self, end_members: dict[str, EndMemberAccum]) -> None:
        """Read the solid solution end members."""
        self.consume_to_pattern(r"^\s*Component\s+x\s+Log x\s+ Log lambda\s+Log activity\s*$")
        self.advance(n=2)
        while not self.eof() and not self.is_blank():
            end_member, x, log_x, log_lambda, log_activity = self.line().strip().split()
            if "*" in x or "*" in log_x or "*" in log_lambda or "*" in log_activity:
                self.advance()
                continue
            if end_member not in end_members:
                end_members[end_member] = EndMemberAccum(name=end_member)
            em = end_members[end_member]
            em.x = field_as_float(x)
            em.log_x = field_as_float(log_x)
            em.log_lambda = field_as_float(log_lambda)
            em.log_activity = field_as_float(log_activity)
            self.advance()

    def read_mineral(
        self,
        header: str,
        phases: dict[str, SolidSolutionAccum],
        expected_phase: str | None = None,
    ) -> None:
        """Read a mineral."""
        self.consume_to_pattern(r"^\s*Mineral\s+Log Q/K\s+Aff, kcal\s+State\s*$")
        self.advance(n=2)
        mineral, log_qk, affinity, *state = self.line().strip().split()
        if expected_phase is not None and expected_phase != mineral:
            msg = (
                f"expected phase ({expected_phase}) and mineral ({mineral}) to match in {header}"
                f" at line {self.line_num}"
            )
            raise ParserError(msg)
        if len(state) > 1:
            msg = f"too many columns in {header} at {self.line_num}"
            raise ParserError(msg)
        if len(state) != 0 and state[0] not in ["SATD", "SSATD"]:
            msg = f"unexpected columns in {header} at line {self.line_num}"
            raise ParserError(msg)
        if "*" in log_qk or "*" in affinity:
            self.advance()
            return
        if mineral not in phases:
            phases[mineral] = SolidSolutionAccum(name=mineral)
        phases[mineral].log_qk = field_as_float(log_qk)
        phases[mineral].affinity = field_as_float(affinity)
        self.advance()

    def read_end_member_saturations(self, header: str, end_members: dict[str, EndMemberAccum]) -> None:
        """Read end member saturation states."""
        while not self.eof() and not self.is_blank():
            end_member, log_qk, affinity, *state = self.line().strip().split()
            if len(state) > 1:
                msg = f"too many columns in {header} at {self.line_num}"
                raise ParserError(msg)
            if len(state) != 0 and state[0] not in ["SATD", "SSATD"]:
                msg = f"unexpected value in State column of {header} block at line {self.line_num}"
                raise ParserError(msg)
            if "*" in log_qk or "*" in affinity:
                self.advance()
                continue
            if end_member not in end_members:
                msg = f"unexpected end member ({end_member}) in {header} block at line {self.line_num}"
                raise ParserError(msg)
            end_members[end_member].log_qk = field_as_float(log_qk)
            end_members[end_member].affinity = field_as_float(affinity)
            self.advance()

    def read_product_phases(self, header: str) -> None:
        """Read product phases."""
        self.consume_to_header(header)
        if self.eof():
            msg = f"expected {header} block at line {self.line_num}"
            raise ParserError(msg)
        self.advance(n=2)
        while not self.eof():
            match = re.match(capture_header_pattern(), self.line())
            if match and match[1] == "Fugacities":
                self.line_num -= 1
                break
            if match:
                phase = match[1]
                if phase not in self._solid_solutions:
                    self._solid_solutions[phase] = SolidSolutionAccum(name=phase)
                end_members = self._solid_solutions[phase].end_members
                self.read_end_members(end_members)
                self.read_mineral(header, self._solid_solutions, phase)
                self.read_end_member_saturations(header, end_members)
            self.advance()

    def read_fugacities(self) -> None:
        """Read fugacities."""
        self.consume_to_header("Fugacities")
        self.consume_to_pattern(r"\s*Gas\s+Log Fugacity\s+Fugacity\s*")
        self.advance(n=2)
        gases: list[Gas] = []
        while not self.eof() and not self.is_blank():
            gas, log_fugacity, fugacity = self.line().strip().split()
            if "*" in log_fugacity or "*" in fugacity:
                self.advance()
                continue
            gases.append({"name": gas, "log_fugacity": field_as_float(log_fugacity)})
            self.advance()
        self._gases = gases

    @abstractmethod
    def parse(self) -> Self:
        """Parse the file."""
