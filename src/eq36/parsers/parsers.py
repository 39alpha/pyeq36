"""Provide parsers for EQ3 and EQ6 output files."""

from __future__ import annotations

import io
import re
from collections.abc import Mapping
from dataclasses import dataclass, replace
from enum import Enum
from pathlib import Path
from typing import TYPE_CHECKING, Generic, TypeAlias

import msgspec
from typing_extensions import NotRequired, ReadOnly, TypedDict, TypeVar

from eq36.parsers.exceptions import ParserError

if TYPE_CHECKING:
    from collections.abc import Callable

CAPTURE_HEADER_PATTERN = re.compile(r"^\s*---\s*(.+)\s*---\s*$")
SEPARATOR_PATTERN = re.compile(r"^(\s-)+$")
FORTRAN_FLOAT_RE: re.Pattern[str] = re.compile(r"([-\+]?\d+(\.\d+)?)([-\+]\d+)")
NUMERIC_FALLBACK_RE: re.Pattern[str] = re.compile(r"[0-9Ee\+\.-]+")


def field_as_float(field: str, filename: str | Path | None, linenum: int | None) -> float:
    """
    Parse a field from an EQ3/6 output file as a `float`.

    Leading and trailing whitespace is ignored, and the field is then parsed as
    the first of the following that applies:

    1. `nan`, if the field is `"N/A"` or contains a `*`, e.g. a Fortran overflow
       such as `"**********"`
    2. a Fortran-style float with the exponent marker omitted, e.g. `"1.234-100"`
       is read as `1.234e-100`
    3. the first run of numeric characters (digits, `E`, `e`, `+`, `-` and `.`)
       in the field, e.g. `"1.0E+00"`

    @param field    The field to parse
    @param filename The name of the file from which the field was read, used in error messages
    @param linenum  The line number from which the field was read, used in error messages

    @return The parsed value

    @throws ParserError if the field cannot be parsed as a `float`
    """
    field = field.strip()
    if field == "N/A" or "*" in field:
        return float("nan")

    match = FORTRAN_FLOAT_RE.match(field)
    if match:
        return float(match[1] + "e" + match[3])

    fallback = NUMERIC_FALLBACK_RE.search(field)
    if fallback is not None:
        try:
            return float(fallback[0])
        except ValueError:
            pass

    msg = f"failed to read {field!r} as float"
    raise ParserError(msg, filename, linenum)


@dataclass(frozen=True, slots=True)
class FileChunk:
    """A contiguous chunk of lines from an output file, such as a problem or a step."""

    ## The line number of the file at which the section starts.
    start: int
    ## The newline terminated lines of the section
    lines: list[str]
    ## The filename of the file from which the section was read
    filename: str | Path | None


S = TypeVar("S", bound=Mapping[str, object])
T = TypeVar("T", bound=msgspec.Struct)


@dataclass(frozen=True, slots=True, kw_only=True)
class Header(Generic[S]):
    """
    A known section header of an EQ3/6 output file, and how to handle its section.

    Section headers take the form `--- <header text> ---`. The `pattern` is
    matched against the header text, and is either a string, which must equal the
    text exactly, a compiled regular expression, which must match at the start of
    the text, or a list of either, any of which may match. The pseudo-headers
    `"_problem_statement_"` and `"_problem_summary_"` denote the text before the
    first section and after the last section, respectively (see `split_sections`).

    The section of a container header (`is_container`) may contain headers that
    are not known, e.g. those of subsections; an unknown header is otherwise an
    error. If a `handler` is provided, it is used to parse the section (see
    `Section.parse`); otherwise the section is not parsed.
    """

    pattern: str | re.Pattern[str] | list[str] | list[re.Pattern[str]]
    is_container: bool = False
    handler: Callable[[Section[S]], S] | None = None

    @property
    def key(self) -> str:
        """
        Get a key identifying the header, for use in error messages.

        @return The header's pattern, or the first pattern if `pattern` is a list;
                compiled regular expressions are represented by their pattern string
        """
        pattern = self.pattern[0] if isinstance(self.pattern, list) else self.pattern
        return pattern if isinstance(pattern, str) else pattern.pattern

    def match(self, header: str) -> bool:
        """
        Determine whether header text matches the header's pattern.

        @param header The text of a header, without the surrounding `---`

        @return `True` if `header` equals a string pattern or a regular expression
                pattern matches at its start, and `False` otherwise
        """
        patterns = self.pattern if isinstance(self.pattern, list) else [self.pattern]
        for pattern in patterns:
            if (isinstance(pattern, str) and pattern == header) or (
                isinstance(pattern, re.Pattern) and pattern.match(header)
            ):
                return True
        return False


@dataclass(frozen=True, slots=True)
class Section(Generic[S]):
    """A section of an EQ3/6 output file, along with the known header that introduced it."""

    ## The section header
    header: Header[S]
    ## The line number of the file at which the section starts, which is that of the section header
    start: int
    ## The newline terminated lines of the section
    lines: list[str]
    ## The captured header pattern
    header_text: str
    ## The filename of the file from which the section was read
    filename: str | Path | None

    def parse(self) -> S | None:
        """
        Parse the section with its header's handler.

        Any exception raised by the handler is propagated.

        @return The data produced by the handler, or `None` if the header has no handler

        @throws ParserError if the handler fails to parse the section
        """
        if self.header.handler is not None:
            return self.header.handler(self)

        return None


@dataclass(frozen=True, slots=True)
class Property:
    """
    A named property to read from a block of `<name> = <value> [<unit>]` lines.

    The `key` is the name under which the value is stored, the `name` is the name
    of the property as it appears in the output, and the `units`, if not `None`,
    are the lowercase units in which the property may be reported. Properties may
    share a `name` if they are distinguished by their units. See
    `read_properties_block`.
    """

    key: str
    name: str
    units: list[str] | None = None


@dataclass(frozen=True, slots=False)
class Value:
    """
    An entry in a list of `<value> <unit>` lines.

    The `key` is the name under which the value is stored and the `unit`, if not
    `None`, is the unit in which the value must be reported. See
    `read_value_list`.
    """

    key: str
    unit: str | None


class ReferenceCurve(msgspec.Struct, frozen=True, kw_only=True, omit_defaults=True):
    """
    The data file's reference curve pressure, and the system's deviation from it.

    The `pressure` is the reference curve pressure (in bars) at the system's
    temperature, and `pressure_difference` is the system's pressure less the
    reference curve pressure (in bars).
    """

    pressure: float
    pressure_difference: float


class Conditions(msgspec.Struct, frozen=True, kw_only=True, omit_defaults=True):
    """
    The physical conditions of an EQ3 problem.

    The `temperature` is in degrees Celsius and the `pressure` is in bars. The
    `reference_curve` is only provided if the output reports the data file's
    reference curve pressure.
    """

    temperature: float
    pressure: float
    reference_curve: ReferenceCurve | None = None


class Element(msgspec.Struct, frozen=True, kw_only=True, omit_defaults=True):
    """
    The concentration of an element (or other basis) in the aqueous solution.

    The `mass_fraction` is in mg/kg of solution and the `molality` in mol/kg of
    water. The `concentration` (in mg/L) and `molarity` (in mol/L) are only
    provided if the solution density is known.
    """

    name: str
    mass_fraction: float
    molality: float
    concentration: float | None = None
    molarity: float | None = None


class OxygenFugacity(msgspec.Struct, frozen=True, kw_only=True, omit_defaults=True):
    """The oxygen fugacity (in bars) of the aqueous solution and its base-10 logarithm."""

    fo2: float
    log_fo2: float


class VolumetricProperties(msgspec.Struct, frozen=True, kw_only=True, omit_defaults=True):
    """
    The properties of the aqueous solution that depend on its density.

    These are only reported if the solution density is known. The fields'
    units are given by their names, e.g. `density_g_ml` is in g/mL and
    `molarity_over_molality` is in kg of water per liter of solution; the
    `volume` is in liters.
    """

    volume: float
    density_g_ml: float
    density_g_l: float
    tds_mg_l: float
    tds_g_l: float
    molarity_over_molality: float
    molality_over_molarity: float


class AqueousProperties(msgspec.Struct, frozen=True, kw_only=True, omit_defaults=True):
    """
    The bulk properties of the aqueous solution, such as the activity of water and the ionic strength.

    The ionic strengths and asymmetries are in molal, the masses are in grams,
    the `solvent_fraction` and `solute_fraction` are in kg per kg of solution,
    and `tds_mg_kg` is in mg per kg of solution. The `volumetric_properties` are
    only provided if the solution density is known.
    """

    activity_water: float
    log_activity_water: float
    mole_fraction_water: float
    log_mole_fraction_water: float
    activity_coefficient_water: float
    log_activity_coefficient_water: float
    osmotic_coefficient: float
    stoichiometric_osmotic_coefficient: float
    sum_of_molalities: float
    sum_of_stoichiometric_molalities: float
    ionic_strength: float
    stoichiometric_ionic_strength: float
    ionic_asymmetry: float
    stoichiometric_ionic_asymmetry: float
    solvent_mass: float
    solute_mass: float
    solution_mass: float
    solvent_fraction: float
    solute_fraction: float
    tds_mg_kg: float
    volumetric_properties: VolumetricProperties | None = None


class RedoxProperties(msgspec.Struct, frozen=True, kw_only=True, omit_defaults=True):
    """
    The pH and, if reported, other redox properties of the solution on a given pH scale.

    The `Eh` is in volts and the `Ah` in kcal; `Eh`, `pe` and `Ah` are `None` if
    they are not reported, e.g. because the redox state is not defined.
    """

    scale: str
    ph: float
    Eh: float | None = None
    pe: float | None = None
    Ah: float | None = None


class Alkalinity(msgspec.Struct, frozen=True, kw_only=True, omit_defaults=True):
    """
    An alkalinity of the aqueous solution.

    The fields' units are given by their names, e.g. `mg_per_kg_sol_caco3` is the
    alkalinity in mg of CaCO3 per kg of solution. The per-liter values are only
    provided if the solution density is known.
    """

    eq_per_kg_h2o: float
    mg_per_kg_sol_caco3: float
    mg_per_kg_sol_hco3: float
    eq_per_l: float | None = None
    mg_per_l_caco3: float | None = None
    mg_per_l_hco3: float | None = None


class ElectricalBalanceTotals(msgspec.Struct, frozen=True, kw_only=True, omit_defaults=True):
    """
    The totals used to assess the electrical balance of the aqueous solution.

    The `cations` and `anions` are the sums of the molalities of the cations and
    anions, respectively, weighted by the magnitudes of their charges.
    """

    cations: float
    anions: float
    total_charge: float
    mean_charge: float
    charge_imbalance: float


class AqueousSpecies(msgspec.Struct, frozen=True, kw_only=True, omit_defaults=True):
    """The concentration and activity of an aqueous species."""

    name: str
    molality: float
    log_molality: float
    log_gamma: float
    log_activity: float


class IonicProperty(msgspec.Struct, frozen=True, kw_only=True, omit_defaults=True):
    """
    The mean ionic properties of a pair of oppositely charged species.

    The `species` are the cation and anion as named in the output, e.g.
    `("Na+", "Cl-")`, and `gamma` is the mean activity coefficient.
    """

    species: tuple[str, str]
    log_activity: float
    log_molality: float
    log_gamma: float
    gamma: float


class RedoxReaction(msgspec.Struct, frozen=True, kw_only=True, omit_defaults=True):
    """
    The redox state of the aqueous solution as implied by a redox couple.

    The `couple` is either the pair of species as named in the output, or
    `"DEFAULT"` for the default redox constraint. The `Eh` is in volts and the
    `Ah` in kcal.
    """

    couple: str | tuple[str, str]
    Eh: float
    pe: float
    log_fo2: float
    Ah: float


class UnfixedReaction(msgspec.Struct, frozen=True, kw_only=True, omit_defaults=True):
    """
    The saturation state of an aqueous reaction that is not fixed at equilibrium.

    The `species` are the pair of species as named in the output, and the
    `affinity` is in kcal.
    """

    species: tuple[str, str]
    log_qk: float
    affinity: float


class SaturationState(str, Enum):
    """The saturation state of a phase, as reported by EQ3/6."""

    UNDERSATURATED = "USATD"
    SATURATED = "SATD"
    SUPERSATURATED = "SSATD"


class PhaseSaturation(msgspec.Struct, frozen=True, kw_only=True, omit_defaults=True):
    """
    The saturation state of a phase with respect to the aqueous solution.

    The `affinity` is in kcal.
    """

    name: str
    log_qk: float
    affinity: float
    saturation_state: SaturationState


class EndMemberSaturation(PhaseSaturation, frozen=True, kw_only=True, omit_defaults=True):
    """
    The saturation state and composition of an end member of a solid solution.

    The `x` is the mole fraction of the end member in the solid solution and
    `log_lambda` is the base-10 logarithm of its activity coefficient.
    """

    x: float
    log_x: float
    log_lambda: float
    log_activity: float


class SolidSolutionProductPhase(PhaseSaturation, frozen=True, kw_only=True, omit_defaults=True):
    """
    The saturation state and composition of a solid solution.

    The `model` is the solid solution model as named in the output, e.g.
    `"Ideal solution"`.
    """

    model: str
    end_members: list[EndMemberSaturation]


class Fugacity(msgspec.Struct, frozen=True, kw_only=True, omit_defaults=True):
    """The fugacity of a gas species (in bars) and its base-10 logarithm."""

    name: str
    fugacity: float
    log_fugacity: float


class ReportedError(msgspec.Struct, frozen=True, kw_only=True, omit_defaults=True, tag=True):
    """
    An error reported by EQ3/6 in its output, in lieu of a step's results.

    The `linenum` is the line number of the error message in the file named
    `filename`, if any.
    """

    msg: str
    filename: str | None
    linenum: int


class ConditionsData(TypedDict, closed=True, total=True):
    """The data read from the prolog of an EQ3 problem by `read_problem_statement`."""

    conditions: ReadOnly[Conditions]


class ElementalCompositionData(TypedDict, closed=True, total=True):
    """The data read by `read_elemental_composition`."""

    elemental_composition: ReadOnly[list[Element]]


class NumericalCompositionData(TypedDict, closed=True, total=True):
    """The data read by `read_numerical_composition`."""

    numerical_composition: ReadOnly[list[Element]]


class Eq3SensibleCompositionData(TypedDict, closed=True, total=True):
    """The data read by `read_eq3_sensible_composition`."""

    sensible_composition: ReadOnly[list[Element]]
    oxygen_fugacity: ReadOnly[OxygenFugacity | None]
    aqueous_properties: ReadOnly[AqueousProperties]


class Eq3RedoxData(TypedDict, closed=True, total=True):
    """The data read by `read_eq3_ph`."""

    redox_properties: ReadOnly[list[RedoxProperties]]
    pch: ReadOnly[float | None]
    phcl: ReadOnly[float | None]


class HCO3CO3OHAlkalinityData(TypedDict, closed=True, total=False):
    """
    The data read by `read_hco3_co3_oh_alkalinity`.

    The alkalinity is omitted if it was not computed.
    """

    hco3_co3_oh_alkalinity: ReadOnly[Alkalinity]


class ExtendedAlkalinityData(TypedDict, closed=True, total=False):
    """
    The data read by `read_extended_alkalinity`.

    The alkalinity is omitted if it was not computed.
    """

    extended_alkalinity: ReadOnly[Alkalinity]


class InputAlkalinityData(TypedDict, closed=True, total=False):
    """
    The data read by `read_input_alkalinity`.

    The alkalinity is omitted if it was not computed.
    """

    input_alkalinity: ReadOnly[Alkalinity]


class ElectricalBalanceData(TypedDict, closed=True, total=True):
    """The data read by `read_electrical_balance_totals`."""

    electrical_balance_totals: ReadOnly[ElectricalBalanceTotals]


class AqueousSpeciesData(TypedDict, closed=True, total=True):
    """The data read by `read_aqueous_species`."""

    aqueous_species: ReadOnly[list[AqueousSpecies]]


class StoichiometricIonicPropertiesData(TypedDict, closed=True, total=True):
    """The data read by `read_stoichiometric_ionic_props`."""

    stoichiometric_mean_ionic_props: ReadOnly[list[IonicProperty]]


class MeanIonicPropertiesData(TypedDict, closed=True, total=True):
    """The data read by `read_mean_ionic_properties`."""

    mean_ionic_props: ReadOnly[list[IonicProperty]]


class RedoxReactionsData(TypedDict, closed=True, total=True):
    """The data read by `read_redox_reactions`."""

    redox_reactions: ReadOnly[list[RedoxReaction]]


class UnfixedReactionsData(TypedDict, closed=True, total=True):
    """The data read by `read_unfixed_reactions`."""

    unfixed_reactions: ReadOnly[list[UnfixedReaction]]


class PureSolidSaturationStatesData(TypedDict, closed=True, total=True):
    """The data read by `read_pure_solid_saturations`."""

    pure_solid_saturation_states: ReadOnly[list[PhaseSaturation]]


class PureLiquidSaturationStatesData(TypedDict, closed=True, total=True):
    """The data read by `read_pure_liquid_saturations`."""

    pure_liquid_saturation_states: ReadOnly[list[PhaseSaturation]]


class SolidSolutionSaturationStatesData(TypedDict, closed=True, total=True):
    """The data read by `read_solid_solution_saturations`."""

    solid_solution_saturation_states: ReadOnly[list[PhaseSaturation]]


class GenericIonExchangerSaturationStatesData(TypedDict, closed=True, total=True):
    """The data read by `read_ion_exchanger_saturations`."""

    generic_ion_exchanger_saturation_states: ReadOnly[list[PhaseSaturation]]


class HypotheticalSolidSolutionSaturationStatesData(TypedDict, closed=True, total=True):
    """The data read by `read_hypothetical_solid_solution_saturations`."""

    hypothetical_solid_solution_saturation_states: ReadOnly[list[SolidSolutionProductPhase]]


class FugacityData(TypedDict, closed=True, total=True):
    """The data read by `read_fugacities`."""

    fugacities: ReadOnly[list[Fugacity]]


class Eq3Data(TypedDict, closed=True, total=False):
    """
    The data read from the sections of a single EQ3 step.

    This is the union of the data produced by the handlers in `EQ3_HEADERS`.
    """

    conditions: ReadOnly[Conditions]
    elemental_composition: ReadOnly[list[Element]]
    numerical_composition: ReadOnly[list[Element]]
    sensible_composition: ReadOnly[list[Element]]
    oxygen_fugacity: ReadOnly[OxygenFugacity | None]
    aqueous_properties: ReadOnly[AqueousProperties]
    redox_properties: ReadOnly[list[RedoxProperties]]
    pch: ReadOnly[float | None]
    phcl: ReadOnly[float | None]
    hco3_co3_oh_alkalinity: ReadOnly[Alkalinity]
    extended_alkalinity: ReadOnly[Alkalinity]
    input_alkalinity: ReadOnly[Alkalinity]
    electrical_balance_totals: ReadOnly[ElectricalBalanceTotals]
    aqueous_species: ReadOnly[list[AqueousSpecies]]
    stoichiometric_mean_ionic_props: ReadOnly[list[IonicProperty]]
    mean_ionic_props: ReadOnly[list[IonicProperty]]
    redox_reactions: ReadOnly[list[RedoxReaction]]
    unfixed_reactions: ReadOnly[list[UnfixedReaction]]
    pure_solid_saturation_states: ReadOnly[list[PhaseSaturation]]
    pure_liquid_saturation_states: ReadOnly[list[PhaseSaturation]]
    solid_solution_saturation_states: ReadOnly[list[PhaseSaturation]]
    generic_ion_exchanger_saturation_states: ReadOnly[list[PhaseSaturation]]
    hypothetical_solid_solution_saturation_states: ReadOnly[list[SolidSolutionProductPhase]]
    fugacities: ReadOnly[list[Fugacity]]


class Eq3Step(msgspec.Struct, frozen=True, kw_only=True, omit_defaults=True, tag=True):
    """
    The speciation of an aqueous solution computed in a single EQ3 step.

    Fields that default to `None` correspond to sections of the output that are
    optional, e.g. because they depend on the run options.
    """

    conditions: Conditions
    elemental_composition: list[Element]
    numerical_composition: list[Element]
    sensible_composition: list[Element]
    aqueous_properties: AqueousProperties
    redox_properties: list[RedoxProperties]
    electrical_balance_totals: ElectricalBalanceTotals
    aqueous_species: list[AqueousSpecies]
    redox_reactions: list[RedoxReaction]
    unfixed_reactions: list[UnfixedReaction]
    oxygen_fugacity: OxygenFugacity | None = None
    pch: float | None = None
    phcl: float | None = None
    hco3_co3_oh_alkalinity: Alkalinity | None = None
    extended_alkalinity: Alkalinity | None = None
    input_alkalinity: Alkalinity | None = None
    stoichiometric_mean_ionic_props: list[IonicProperty] | None = None
    mean_ionic_props: list[IonicProperty] | None = None
    pure_solid_saturation_states: list[PhaseSaturation] | None = None
    pure_liquid_saturation_states: list[PhaseSaturation] | None = None
    generic_ion_exchanger_saturation_states: list[PhaseSaturation] | None = None
    solid_solution_saturation_states: list[PhaseSaturation] | None = None
    hypothetical_solid_solution_saturation_states: list[SolidSolutionProductPhase] | None = None
    fugacities: list[Fugacity] | None = None


def block_begin(lines: list[str], start: int, *, stop: int | None = None) -> int:
    """
    Find the start of the next block of non-blank lines.

    @param lines The lines to search
    @param start The index of the line at which to start the search
    @param stop  An optional index of the line at which to stop the search; defaults to `len(lines)`

    @return The index of the first non-blank line at or after `start`, or `stop`
            if there is no such line
    """
    stop = min(stop, len(lines)) if stop is not None else len(lines)

    begin = start
    while begin < stop and not lines[begin].strip():
        begin += 1
    return begin


def block_end(lines: list[str], start: int, *, stop: int | None = None) -> int:
    """
    Find the end of a block of non-blank lines.

    @param lines The lines to search
    @param start The index of the line at which to start the search
    @param stop  An optional index of the line at which to stop the search; defaults to `len(lines)`

    @return The index of the first blank line at or after `start`, or `stop` if
            there is no such line
    """
    stop = min(stop, len(lines)) if stop is not None else len(lines)

    end = start
    while end < stop and lines[end].strip():
        end += 1
    return end


def property_block_end(lines: list[str], start: int, *, stop: int | None = None, separator: str = "=") -> int:
    """
    Find the end of a block of key-value properties.

    The block may contain blank lines, and ends at the first non-blank line that
    does not contain the `separator`.

    @param lines     The lines to search
    @param start     The index of the line at which to start the search
    @param stop      An optional index of the line at which to stop the search; defaults to `len(lines)`
    @param separator The separator between the keys and the values

    @return The index of the first non-blank line at or after `start` without
            the `separator`, or `stop` if there is no such line
    """
    stop = min(stop, len(lines)) if stop is not None else len(lines)

    end = start
    while end < stop and (not lines[end].strip() or separator in lines[end]):
        end += 1
    return end


def read_properties_block(
    section: Section[S],
    start: int,
    props: list[Property],
    *,
    stop: int | None = None,
    separator: str = "=",
) -> tuple[int, dict[str, float]]:
    """
    Read a block of key-value properties from a section.

    Each line of the block takes the form `<name> <separator> <value> [<unit>]`,
    and the block ends as described in `property_block_end`. A line is read as
    the first property in `props` whose `name` matches `<name>` and whose `units`
    contain the lowercased `<unit>` (or are `None`). Lines whose names do not
    match any of the properties are ignored. Properties that are not found are
    omitted from the output.

    @param section   The section to read
    @param start     The index of the line of the section at which the block starts
    @param props     The properties to read
    @param stop      An optional index of the line at which to stop reading; defaults to the end of the section
    @param separator The separator between the names and the values

    @return A tuple of the index of the line at which the block ends, and the
            values of the properties that were found, keyed by `Property.key`

    @throws ParserError if a property is found more than once
    @throws ParserError if a property is reported in units other than its `units`
    @throws ParserError if a value cannot be parsed as a `float`
    """
    props_by_name: dict[str, list[Property]] = {}
    for prop in props:
        props_by_name.setdefault(prop.name, []).append(prop)

    stop = property_block_end(section.lines, start, stop=stop, separator=separator)

    output: dict[str, float] = {}
    for i in range(start, stop):
        line = section.lines[i]
        name, sep, rest = line.strip().partition(separator)
        name = name.strip()
        if not sep or name not in props_by_name:
            continue
        fields = rest.split()
        unit = fields[1].lower() if len(fields) > 1 else None
        for prop in props_by_name[name]:
            if prop.units is None or unit in prop.units:
                if prop.key in output:
                    msg = f"duplicate {prop.name} entry"
                    raise ParserError(msg, section.filename, linenum=section.start + i + 1)
                try:
                    output[prop.key] = float(fields[0])
                except ValueError:
                    output[prop.key] = field_as_float(fields[0], section.filename, linenum=section.start + i + 1)
                break
        else:
            units = list(dict.fromkeys(u for prop in props_by_name[name] for u in prop.units or []))
            msg = f"expected {name} in {units!r}"
            raise ParserError(msg, section.filename, linenum=section.start + i + 1)

    return stop, output


Table: TypeAlias = list[tuple[str, dict[str, float]]]


def read_table_block(
    section: Section[S],
    start: int,
    column_names: list[str],
    *,
    stop: int | None = None,
    empty_sentinels: tuple[str, ...] = (),
) -> tuple[int, Table]:
    """
    Read a table of named rows of values from a section.

    The table is the block of non-blank lines that starts at `start`. Each line
    takes the form `<name> <value> ...`, with one value per column; the name may
    contain whitespace. If the first line of the table starts with one of the
    `empty_sentinels`, e.g. `"None"`, the table is empty.

    @param section         The section to read
    @param start           The index of the line of the section at which the table starts
    @param column_names    The names of the columns of values
    @param stop            An optional index of the line at which to stop reading; defaults to the end of the section
    @param empty_sentinels The prefixes of a line that indicates that the table is empty

    @return A tuple of the index of the line at which the table ends, and the
            rows of the table as `(name, values)` pairs, with the `values` keyed
            by column name

    @throws ParserError if there are no lines at `start`
    @throws ParserError if a row does not have as many values as there are columns
    @throws ParserError if a value cannot be parsed as a `float`
    """
    table: Table = []

    stop = block_end(section.lines, start, stop=stop)
    if start >= stop:
        msg = "no table entries found"
        raise ParserError(msg, section.filename, linenum=section.start + 1)

    if section.lines[start].strip().startswith(empty_sentinels):
        return start + 1, table

    for i in range(start, stop):
        line = section.lines[i].strip()
        name, *columns = line.rsplit(maxsplit=len(column_names))
        if len(column_names) != len(columns):
            msg = f"expected {len(column_names)} columns, got {len(columns)}"
            raise ParserError(msg, section.filename, linenum=section.start + i + 1)

        try:
            props = dict(zip(column_names, map(float, columns)))  # noqa: B905
        except ValueError:
            linenum = section.start + i + 1
            props = dict(zip(column_names, [field_as_float(c, section.filename, linenum) for c in columns]))  # noqa: B905

        table.append((name, props))

    return stop, table


def read_basic_table(
    section: Section[S],
    *,
    header_suffix: str,
    columns: list[str],
    empty_sentinels: tuple[str, ...] = (),
) -> tuple[int, int, Table]:
    """
    Read a table of named rows of values that follows a column header line.

    The table is read with `read_table_block`, starting with the first non-blank
    line after the first line that ends with `header_suffix`.

    @param section         The section to read
    @param header_suffix   The suffix of the table's column header line, e.g. `"Log Activity"`
    @param columns         The names of the columns of values
    @param empty_sentinels The prefixes of a line that indicates that the table is empty

    @return A tuple of the indices of the lines at which the table starts and
            ends, and the rows of the table (see `read_table_block`)

    @throws ParserError if no line ends with `header_suffix`
    @throws ParserError if the table cannot be read (see `read_table_block`)
    """
    for i, line in enumerate(section.lines):
        if line.strip().endswith(header_suffix):
            table_start = block_begin(section.lines, i + 1)
            table_stop, table = read_table_block(section, table_start, columns, empty_sentinels=empty_sentinels)
            return table_start, table_stop, table

    msg = "no table entries found"
    raise ParserError(msg, section.filename, linenum=section.start + 1)


SATURATION_COLUMNS = ["log_qk", "affinity"]


def read_saturation_table_block(
    section: Section[S],
    start: int,
    *,
    stop: int | None = None,
    empty_sentinels: tuple[str, ...] = ("None", "Phases with affinities"),
) -> list[PhaseSaturation]:
    """
    Read a table of the saturation states of phases from a section.

    The table is the block of non-blank lines that starts at `start`. Each line
    takes the form `<name> <log Q/K> <affinity> [<state>]`, where `<state>` is
    `SATD` or `SSATD`; a phase without a state is taken to be undersaturated. If
    the first line of the table starts with one of the `empty_sentinels`, the
    table is empty.

    @param section         The section to read
    @param start           The index of the line of the section at which the table starts
    @param stop            An optional index of the line at which to stop reading; defaults to the end of the section
    @param empty_sentinels The prefixes of a line that indicates that the table is empty

    @return The saturation states of the phases, in the order in which they appear

    @throws ParserError if there are no lines at `start`
    @throws ParserError if a row does not have exactly two values (other than the state)
    @throws ParserError if a value cannot be parsed as a `float`
    """
    table: list[PhaseSaturation] = []

    stop = block_end(section.lines, start, stop=stop)
    if start >= stop:
        msg = "no saturation states found"
        raise ParserError(msg, section.filename, linenum=section.start + 1)

    if section.lines[start].strip().startswith(empty_sentinels):
        return []

    for i in range(start, stop):
        line = section.lines[i].strip()
        head, _, last = line.rpartition(" ")
        if last in {"SATD", "SSATD"}:
            state = SaturationState(last)
            line = head
        else:
            state = SaturationState.UNDERSATURATED

        name, *columns = line.rsplit(maxsplit=len(SATURATION_COLUMNS))
        if len(columns) != len(SATURATION_COLUMNS):
            msg = f"expected {len(SATURATION_COLUMNS)} columns, got {len(columns)}"
            raise ParserError(msg, section.filename, linenum=section.start + i + 1)

        try:
            props = dict(zip(SATURATION_COLUMNS, map(float, columns)))  # noqa: B905
        except ValueError:
            linenum = section.start + i + 1
            props = dict(
                zip(
                    SATURATION_COLUMNS,
                    [field_as_float(c, section.filename, linenum) for c in columns],
                    strict=True,
                )
            )

        table.append(PhaseSaturation(name=name, saturation_state=state, **props))

    return table


def read_saturation_table(section: Section[S]) -> list[PhaseSaturation]:
    """
    Read a table of the saturation states of phases that follows a column header line.

    The table is read with `read_saturation_table_block`, starting with the first
    non-blank line after the first line that ends with `"Affinity, kcal"`.

    @param section The section to read

    @return The saturation states of the phases, in the order in which they appear

    @throws ParserError if no line ends with `"Affinity, kcal"`
    @throws ParserError if the table cannot be read (see `read_saturation_table_block`)
    """
    for i, line in enumerate(section.lines):
        if line.strip().endswith("Affinity, kcal"):
            table_start = block_begin(section.lines, i + 1)
            return read_saturation_table_block(section, table_start)

    msg = "no saturation states found"
    raise ParserError(msg, section.filename, linenum=section.start + 1)


def read_problem_statement(section: Section[S]) -> ConditionsData:
    """
    Read the physical conditions from the prolog of an EQ3 problem.

    The conditions are read from the last block of properties that starts with a
    `Temperature` line. The data file's reference curve pressure and the pressure
    difference must either both be present or both be absent.

    @param section The prolog section of an EQ3 problem

    @return The physical conditions

    @throws ParserError if the temperature or pressure is not found
    @throws ParserError if only one of the reference curve pressure and the pressure difference is found
    @throws ParserError if the conditions cannot be read (see `read_properties_block`)
    """
    props: dict[str, float] = {}
    start = 0
    for i, line in enumerate(reversed(section.lines)):
        if line.strip().startswith("Temperature"):
            start = len(section.lines) - i - 1
            _, props = read_properties_block(
                section,
                start,
                [
                    Property("temperature", "Temperature", ["c"]),
                    Property("pressure", "Pressure", ["bar", "bars"]),
                    Property("reference_curve_pressure", "Data file reference curve pressure", ["bar", "bars"]),
                    Property("pressure_difference", "Pressure difference", ["bar", "bars"]),
                ],
            )
            break

    missing_props = sorted({"temperature", "pressure"} - set(props))
    if missing_props:
        msg = f"failed to find system conditions: {missing_props!r}"
        raise ParserError(msg, section.filename, linenum=section.start + start + 1)

    missing_props = sorted({"reference_curve_pressure", "pressure_difference"} - set(props))
    if len(missing_props) == 1:
        msg = f"failed to find system conditions: {missing_props!r}"
        raise ParserError(msg, section.filename, linenum=section.start + start + 1)

    if missing_props:
        reference_curve = None
    else:
        reference_curve = ReferenceCurve(
            pressure=props["reference_curve_pressure"],
            pressure_difference=props["pressure_difference"],
        )

    return {
        "conditions": Conditions(
            temperature=props["temperature"],
            pressure=props["pressure"],
            reference_curve=reference_curve,
        )
    }


def read_elements_table(
    section: Section[S], *, start: int | None = None, stop: int | None = None
) -> tuple[int, list[Element]]:
    """
    Read a table of the concentrations of elements from a section.

    The table starts with the first non-blank line after the first line that
    ends with `"Molality"`. The column header line determines the columns: a
    header with three fields provides the mass fraction and molality, and a
    header with five fields additionally provides the concentration and
    molarity.

    @param section The section to read
    @param start   An optional index of the line at which to start the search for the table; defaults to `0`
    @param stop    An optional index of the line at which to stop reading; defaults to the end of the section

    @return A tuple of the index of the line at which the table ends, and the
            elements in the order in which they appear

    @throws ParserError if no line ends with `"Molality"`
    @throws ParserError if the column header line has neither three nor five fields
    @throws ParserError if the table cannot be read (see `read_table_block`)

    @todo Get rid of the `start` and `stop` arguments if they are not needed by
          either the EQ3 or EQ6 parser.
    """
    start = start if start is not None else 0
    stop = stop if stop is not None else len(section.lines)

    table: Table = []
    for i in range(start, stop):
        line = section.lines[i].strip()
        if line.endswith("Molality"):
            match len(line.split()):
                case 3:
                    columns = ["mass_fraction", "molality"]
                case 5:
                    columns = ["concentration", "mass_fraction", "molarity", "molality"]
                case _:
                    msg = "unexpected elements table width"
                    raise ParserError(msg, section.filename, linenum=section.start + i + 1)

            table_start = block_begin(section.lines, i + 1, stop=stop)
            stop, table = read_table_block(section, table_start, columns, stop=stop)
            break
    else:
        msg = "no elements table data found"
        raise ParserError(msg, section.filename, linenum=section.start + start + 1)

    return stop, [
        Element(
            name=name,
            concentration=props.get("concentration"),
            mass_fraction=props["mass_fraction"],
            molarity=props.get("molarity"),
            molality=props["molality"],
        )
        for name, props in table
    ]


def read_elemental_composition(section: Section[S]) -> ElementalCompositionData:
    """
    Read the "Elemental Composition of the Aqueous Solution" section.

    @param section The section to read

    @return The elemental composition of the aqueous solution

    @throws ParserError if the composition cannot be read (see `read_elements_table`)
    """
    _, elements = read_elements_table(section)
    return {"elemental_composition": elements}


def read_numerical_composition(section: Section[S]) -> NumericalCompositionData:
    """
    Read the "Numerical Composition of the Aqueous Solution" section.

    @param section The section to read

    @return The numerical composition of the aqueous solution

    @throws ParserError if the composition cannot be read (see `read_elements_table`)
    """
    _, elements = read_elements_table(section)
    return {"numerical_composition": elements}


OXYGEN_PROPS = [
    Property("fo2", "Oxygen fugacity", units=["bars", "bar"]),
    Property("log_fo2", "Log oxygen fugacity"),
]

AQUEOUS_PROPS: list[Property] = [
    Property("activity_water", "Activity of water"),
    Property("log_activity_water", "Log activity of water"),
    Property("mole_fraction_water", "Mole fraction of water"),
    Property("log_mole_fraction_water", "Log mole fraction of water"),
    Property("activity_coefficient_water", "Activity coefficient of water"),
    Property("log_activity_coefficient_water", "Log activity coefficient of water"),
    Property("osmotic_coefficient", "Osmotic coefficient"),
    Property("stoichiometric_osmotic_coefficient", "Stoichiometric osmotic coefficient"),
    Property("sum_of_molalities", "Sum of molalities"),
    Property("sum_of_stoichiometric_molalities", "Sum of stoichiometric molalities"),
    Property("ionic_strength", "Ionic strength (I)", units=["molal"]),
    Property("stoichiometric_ionic_strength", "Stoichiometric ionic strength", units=["molal"]),
    Property("ionic_asymmetry", "Ionic asymmetry (J)", units=["molal"]),
    Property("stoichiometric_ionic_asymmetry", "Stoichiometric ionic asymmetry", units=["molal"]),
    Property("solvent_mass", "Solvent mass", units=["g"]),
    Property("solute_mass", "Solutes (TDS) mass", units=["g"]),
    Property("solution_mass", "Aqueous solution mass", units=["g"]),
    Property("solvent_fraction", "Solvent fraction", units=["kg.h2o/kg.sol"]),
    Property("solute_fraction", "Solute fraction", units=["kg.tds/kg.sol"]),
    Property("tds_mg_kg", "Total dissolved solutes (TDS)", units=["mg/kg.sol"]),
]

VOLUMETRIC_PROPS: list[Property] = [
    Property("volume", "Aqueous solution volume", units=["l"]),
    Property("tds_mg_l", "TDS", units=["mg/l"]),
    Property("tds_g_l", "TDS", units=["g/l"]),
    Property("density_g_ml", "Solution density", units=["g/ml"]),
    Property("density_g_l", "Solution density", units=["g/l"]),
    Property("molarity_over_molality", "Molarity/molality", units=["kg.h2o/l"]),
    Property("molality_over_molarity", "Molality/molarity", units=["l/kg.h2o"]),
]


def read_fo2_and_aqueous_properties(
    section: Section[S],
    start: int = 0,
) -> tuple[int, OxygenFugacity | None, AqueousProperties]:
    """
    Read the oxygen fugacity and the bulk properties of the aqueous solution from a section.

    The properties are read from the block of properties that starts with the
    first line, at or after `start`, that starts with `"Oxygen fugacity"`. The
    oxygen fugacity is `None` if the output reports that it is not defined. The
    volumetric properties must either all be present or all be absent.

    @param section The section to read
    @param start   The index of the line of the section at which to start the search

    @return A tuple of the index of the line at which the properties end, the
            oxygen fugacity and the aqueous properties

    @throws ParserError if no line starts with `"Oxygen fugacity"`
    @throws ParserError if the oxygen fugacity or its logarithm is not found
    @throws ParserError if any of the aqueous properties are not found
    @throws ParserError if some, but not all, of the volumetric properties are found
    @throws ParserError if the properties cannot be read (see `read_properties_block`)
    """
    for i in range(start, len(section.lines)):
        line = section.lines[i].strip()
        if line.startswith("Oxygen fugacity"):
            if line.endswith("is not defined."):
                end_oxygen = i + 1
                oxygen_fugacity = None
            else:
                end_oxygen, oxygen = read_properties_block(section, i, OXYGEN_PROPS, stop=i + 2)
                missing_oxygen_props = sorted({prop.key for prop in OXYGEN_PROPS} - set(oxygen))
                if missing_oxygen_props:
                    msg = f"failed to find oxygen properties: {missing_oxygen_props!r}"
                    raise ParserError(msg, section.filename, linenum=section.start + i + 1)
                oxygen_fugacity = OxygenFugacity(**oxygen)

            stop, aqueous_volume_props = read_properties_block(section, end_oxygen, AQUEOUS_PROPS + VOLUMETRIC_PROPS)
            break
    else:
        msg = "no aqueous properties found"
        raise ParserError(msg, section.filename, linenum=section.start + start + 1)

    missing_aqueous_props = sorted({prop.key for prop in AQUEOUS_PROPS} - set(aqueous_volume_props))
    if missing_aqueous_props:
        msg = f"failed to find aqueous properties: {missing_aqueous_props!r}"
        raise ParserError(msg, section.filename, linenum=section.start + end_oxygen + 1)
    aqueous = {prop.key: aqueous_volume_props[prop.key] for prop in AQUEOUS_PROPS}

    missing_volume_props = sorted({prop.key for prop in VOLUMETRIC_PROPS} - set(aqueous_volume_props))
    if missing_volume_props and len(missing_volume_props) != len(VOLUMETRIC_PROPS):
        msg = f"failed to find aqueous volumetric properties: {missing_volume_props!r}"
        raise ParserError(msg, section.filename, linenum=section.start + end_oxygen + 1)
    volume = (
        VolumetricProperties(**{prop.key: aqueous_volume_props[prop.key] for prop in VOLUMETRIC_PROPS})
        if not missing_volume_props
        else None
    )

    return stop, oxygen_fugacity, AqueousProperties(**aqueous, volumetric_properties=volume)


def read_eq3_sensible_composition(section: Section[S]) -> Eq3SensibleCompositionData:
    """
    Read the "Sensible Composition of the Aqueous Solution" section of EQ3 output.

    In EQ3 output, this section also includes the oxygen fugacity and the bulk
    properties of the aqueous solution.

    @param section The section to read

    @return The sensible composition, oxygen fugacity and bulk properties of the aqueous solution

    @throws ParserError if the composition cannot be read (see `read_elements_table`)
    @throws ParserError if the properties cannot be read (see `read_fo2_and_aqueous_properties`)
    """
    end_elements, elements = read_elements_table(section)
    _, oxygen_fugacity, aqueous_properties = read_fo2_and_aqueous_properties(section, end_elements)

    return {
        "sensible_composition": elements,
        "oxygen_fugacity": oxygen_fugacity,
        "aqueous_properties": aqueous_properties,
    }


OPTIONAL_REDOX_PROPS = [
    Property("pcH", "pcH"),
    Property("pHCl", "pHCl"),
]


def read_ph(section: Section[S]) -> tuple[int, list[RedoxProperties], float | None, float | None]:
    """
    Read the pH and redox properties on various pH scales from a section.

    If the section's header line contains `"Eh"`, the table provides the pH, Eh,
    pe- and Ah on each scale; otherwise it provides only the pH. The table is
    followed by the optional pcH and pHCl.

    @param section The section to read

    @return A tuple of the index of the line at which the properties end, the
            redox properties on each pH scale, the pcH and the pHCl; the pcH
            and pHCl are `None` if they are not reported

    @throws ParserError if no line ends with `"Ah, kcal"` or `"pH"`
    @throws ParserError if the table cannot be read (see `read_table_block`)
    @throws ParserError if the pcH or pHCl cannot be read (see `read_properties_block`)
    """
    table_keys = ["pH", "Eh", "pe-", "Ah"] if "Eh" in section.lines[0] else ["pH"]
    for i in range(len(section.lines)):
        line = section.lines[i].strip()
        if line.endswith(("Ah, kcal", "pH")):
            table_start = block_begin(section.lines, i + 1)
            stop, table = read_table_block(section, table_start, table_keys)
            end_ph, props = read_properties_block(section, stop, OPTIONAL_REDOX_PROPS)
            break
    else:
        msg = "no redox properties found"
        raise ParserError(msg, section.filename, linenum=section.start + 1)

    redox_properties = [
        RedoxProperties(
            scale=scale,
            ph=redox_props["pH"],
            Eh=redox_props.get("Eh"),
            pe=redox_props.get("pe-"),
            Ah=redox_props.get("Ah"),
        )
        for scale, redox_props in table
    ]
    return end_ph, redox_properties, props.get("pcH"), props.get("pHCl")


def read_eq3_ph(section: Section[S]) -> Eq3RedoxData:
    """
    Read the "The pH, Eh, pe-, and Ah on various pH scales" section of EQ3 output.

    The section may instead be titled "The pH on various pH scales".

    @param section The section to read

    @return The redox properties on each pH scale, the pcH and the pHCl

    @throws ParserError if the properties cannot be read (see `read_ph`)
    """
    _, redox_properties, pch, phcl = read_ph(section)
    return {"redox_properties": redox_properties, "pch": pch, "phcl": phcl}


def read_value_list(
    section: Section[S],
    start: int,
    rows: list[Value],
    stop: int | None = None,
) -> tuple[int, dict[str, float]]:
    """
    Read a list of values with units from a section.

    The list is the block of non-blank lines that starts at `start`. Each line
    takes the form `<value> <unit>`, and the lines correspond, in order, to the
    `rows`.

    @param section The section to read
    @param start   The index of the line of the section at which the list starts
    @param rows    The expected entries of the list
    @param stop    An optional index of the line at which to stop reading; defaults to the end of the section

    @return A tuple of the index of the line at which the list ends, and the
            values keyed by `Value.key`

    @throws ParserError if the number of lines differs from the number of `rows`
    @throws ParserError if a value's unit differs from that of its row
    @throws ParserError if a value cannot be parsed as a `float`
    """
    stop = block_end(section.lines, start, stop=stop)

    if stop - start != len(rows):
        msg = f"expected {len(rows)} rows, got {stop - start}"
        raise ParserError(msg, section.filename, linenum=section.start + start + 1)

    output: dict[str, float] = {}
    for i, entry in zip(range(start, stop), rows, strict=True):
        value, got_unit = section.lines[i].strip().split(maxsplit=1)
        got_unit = got_unit.strip()
        if entry.unit is not None and entry.unit != got_unit:
            msg = f"expected value with units {entry.unit!r}; got {got_unit!r}"
            raise ParserError(msg, section.filename, linenum=section.start + i + 1)
        try:
            output[entry.key] = float(value)
        except ValueError:
            output[entry.key] = field_as_float(value, section.filename, linenum=section.start + start + i + 1)
    return stop, output


ALKALINITY_VALUES = [
    Value("eq_per_kg_h2o", "eq/kg.H2O"),
    Value("mg_per_kg_sol_caco3", "mg/kg.sol CaCO3"),
    Value("mg_per_kg_sol_hco3", "mg/kg.sol HCO3-"),
]

ALKALINITY_VALUES_WITH_DENSITY = [
    Value("eq_per_kg_h2o", "eq/kg.H2O"),
    Value("eq_per_l", "eq/L"),
    Value("mg_per_kg_sol_caco3", "mg/kg.sol CaCO3"),
    Value("mg_per_kg_sol_hco3", "mg/kg.sol HCO3-"),
    Value("mg_per_l_caco3", "mg/L CaCO3"),
    Value("mg_per_l_hco3", "mg/L HCO3-"),
]


def read_alkalinity(section: Section[S]) -> Alkalinity | None:
    """
    Read an alkalinity section.

    The alkalinity is read from the first block of non-blank lines after the
    section header, which has either three entries or, if the solution density
    is known, six entries.

    @param section The section to read

    @return The alkalinity, or `None` if the alkalinity was not computed, i.e.
            the section instead reports the coefficients needed to compute it

    @throws ParserError if the section has no lines after the header
    @throws ParserError if the block has neither three nor six entries
    @throws ParserError if the entries cannot be read (see `read_value_list`)
    """
    start = block_begin(section.lines, 1)
    stop = block_end(section.lines, start)

    if start >= stop:
        msg = "no information in alkalinity section"
        raise ParserError(msg, section.filename, linenum=section.start + 1)

    if section.lines[start].strip().startswith("Coefficients to compute"):
        return None

    match stop - start:
        case 3:
            rows = ALKALINITY_VALUES
        case 6:
            rows = ALKALINITY_VALUES_WITH_DENSITY
        case _:
            msg = f"expected 3 or 6 entries in alkalinity section; got {stop - start}"
            raise ParserError(msg, section.filename, linenum=section.start + start + 1)

    _, output = read_value_list(section, start, rows)
    return Alkalinity(**output)


def read_hco3_co3_oh_alkalinity(section: Section[S]) -> HCO3CO3OHAlkalinityData:
    """
    Read the "HCO3-CO3-OH Total Alkalinity" section.

    @param section The section to read

    @return The alkalinity, if it was computed

    @throws ParserError if the alkalinity cannot be read (see `read_alkalinity`)
    """
    alkalinity = read_alkalinity(section)
    return {"hco3_co3_oh_alkalinity": alkalinity} if alkalinity is not None else {}


def read_extended_alkalinity(section: Section[S]) -> ExtendedAlkalinityData:
    """
    Read the "Extended Total Alkalinity" section.

    @param section The section to read

    @return The alkalinity, if it was computed

    @throws ParserError if the alkalinity cannot be read (see `read_alkalinity`)
    """
    alkalinity = read_alkalinity(section)
    return {"extended_alkalinity": alkalinity} if alkalinity is not None else {}


def read_input_alkalinity(section: Section[S]) -> InputAlkalinityData:
    """
    Read the "Input Total Alkalinity" section.

    @param section The section to read

    @return The alkalinity, if it was computed

    @throws ParserError if the alkalinity cannot be read (see `read_alkalinity`)
    """
    alkalinity = read_alkalinity(section)
    return {"input_alkalinity": alkalinity} if alkalinity is not None else {}


ELECTRICAL_BALANCE_PROPS = [
    Property("cations", "Sigma(mz) cations"),
    Property("anions", "Sigma(mz) anions"),
    Property("total_charge", "Total charge"),
    Property("mean_charge", "Mean charge"),
    Property("charge_imbalance", "Charge imbalance"),
]


def read_electrical_balance_totals(section: Section[S]) -> ElectricalBalanceData:
    """
    Read the "Electrical Balance Totals" section.

    @param section The section to read

    @return The electrical balance totals

    @throws ParserError if any of the totals are not found
    @throws ParserError if the totals cannot be read (see `read_properties_block`)
    """
    props: dict[str, float] = {}

    for start, line in enumerate(section.lines):
        if line.strip().startswith("Sigma(mz) cations"):
            _, props = read_properties_block(section, start, ELECTRICAL_BALANCE_PROPS)
            break

    missing_props = sorted({prop.key for prop in ELECTRICAL_BALANCE_PROPS} - set(props))
    if missing_props:
        msg = f"failed to find electrical balance totals: {missing_props!r}"
        raise ParserError(msg, section.filename, linenum=section.start + 1)

    return {"electrical_balance_totals": ElectricalBalanceTotals(**props)}


def read_aqueous_species(section: Section[S]) -> AqueousSpeciesData:
    """
    Read the "Distribution of Aqueous Solute Species" section.

    @param section The section to read

    @return The aqueous species in the order in which they appear; the list is
            empty if no species are reported

    @throws ParserError if the table cannot be read (see `read_basic_table`)
    """
    _, _, table = read_basic_table(
        section,
        header_suffix="Log Activity",
        columns=["molality", "log_molality", "log_gamma", "log_activity"],
        empty_sentinels=("Species with molalities",),
    )

    return {
        "aqueous_species": [
            AqueousSpecies(
                name=name,
                molality=props["molality"],
                log_molality=props["log_molality"],
                log_gamma=props["log_gamma"],
                log_activity=props["log_activity"],
            )
            for name, props in table
        ],
    }


def read_mean_ionic_props_table(section: Section[S]) -> list[IonicProperty]:
    """
    Read a table of mean ionic properties from a section.

    Each row of the table is named by a pair of species separated by a `/`, e.g.
    `Na+/Cl-`.

    @param section The section to read

    @return The mean ionic properties in the order in which they appear; the
            list is empty if no properties are reported

    @throws ParserError if a row's name does not have exactly one `/`
    @throws ParserError if the table cannot be read (see `read_basic_table`)
    """
    table_start, _, table = read_basic_table(
        section,
        header_suffix="gamma(+/-)",
        columns=["log_activity", "log_molality", "log_gamma", "gamma"],
        empty_sentinels=("The mean molalities", "The stoichiometric mean molalities"),
    )

    ionic_properties: list[IonicProperty] = []
    for i, (name, props) in enumerate(table):
        species = tuple(name.split("/"))
        if len(species) != 2:  # noqa: PLR2004
            msg = f"species {name!r} pair does not have exactly one '/' separator"
            raise ParserError(msg, section.filename, linenum=section.start + table_start + i + 1)
        ionic_properties.append(IonicProperty(species=species, **props))
    return ionic_properties


def read_stoichiometric_ionic_props(section: Section[S]) -> StoichiometricIonicPropertiesData:
    """
    Read the "Stoichiometric Mean Ionic Properties" section.

    @param section The section to read

    @return The stoichiometric mean ionic properties

    @throws ParserError if the properties cannot be read (see `read_mean_ionic_props_table`)
    """
    return {"stoichiometric_mean_ionic_props": read_mean_ionic_props_table(section)}


def read_mean_ionic_properties(section: Section[S]) -> MeanIonicPropertiesData:
    """
    Read the "Mean Ionic Properties" section.

    @param section The section to read

    @return The mean ionic properties

    @throws ParserError if the properties cannot be read (see `read_mean_ionic_props_table`)
    """
    return {"mean_ionic_props": read_mean_ionic_props_table(section)}


def read_redox_reactions(section: Section[S]) -> RedoxReactionsData:
    """
    Read the "Aqueous Redox Reactions" section.

    Each row of the table is named either by a redox couple, i.e. a pair of
    species separated by a `/`, or `DEFAULT`.

    @param section The section to read

    @return The redox reactions in the order in which they appear; the list is
            empty if no reactions are reported

    @throws ParserError if a couple does not have exactly one `/`
    @throws ParserError if the table cannot be read (see `read_basic_table`)
    """
    table_start, _, table = read_basic_table(
        section,
        header_suffix="Ah, kcal",
        columns=["Eh", "pe", "log_fo2", "Ah"],
        empty_sentinels=("Couples required",),
    )

    redox_reactions: list[RedoxReaction] = []
    for i, (name, props) in enumerate(table):
        couple = name if name == "DEFAULT" else tuple(name.split("/"))
        if not isinstance(couple, str) and len(couple) != 2:  # noqa: PLR2004
            msg = f"redox couple {name!r} does not have exactly one '/' separator"
            raise ParserError(msg, section.filename, linenum=section.start + table_start + i + 1)
        redox_reactions.append(RedoxReaction(couple=couple, **props))
    return {"redox_reactions": redox_reactions}


def read_unfixed_reactions(section: Section[S]) -> UnfixedReactionsData:
    """
    Read the "Saturation States of Aqueous Reactions Not Fixed at Equilibrium" section.

    Each row of the table is named by a pair of species separated by a `/`.

    @param section The section to read

    @return The reactions in the order in which they appear; the list is empty
            if no reactions are reported

    @throws ParserError if a row's name does not have exactly one `/`
    @throws ParserError if the table cannot be read (see `read_basic_table`)
    """
    table_start, _, table = read_basic_table(
        section,
        header_suffix="Affinity, kcal",
        columns=["log_qk", "affinity"],
        empty_sentinels=("None",),
    )

    reactions: list[UnfixedReaction] = []
    for i, (name, props) in enumerate(table):
        species = tuple(name.split("/"))
        if len(species) != 2:  # noqa: PLR2004
            msg = f"reaction species {name!r} does not have exactly one '/' separator"
            raise ParserError(msg, section.filename, linenum=section.start + table_start + i + 1)
        reactions.append(UnfixedReaction(species=species, **props))
    return {"unfixed_reactions": reactions}


def read_pure_solid_saturations(section: Section[S]) -> PureSolidSaturationStatesData:
    """
    Read the "Saturation States of Pure Solids" section.

    @param section The section to read

    @return The saturation states of the pure solids

    @throws ParserError if the table cannot be read (see `read_saturation_table`)
    """
    return {"pure_solid_saturation_states": read_saturation_table(section)}


def read_pure_liquid_saturations(section: Section[S]) -> PureLiquidSaturationStatesData:
    """
    Read the "Saturation States of Pure Liquids" section.

    @param section The section to read

    @return The saturation states of the pure liquids

    @throws ParserError if the table cannot be read (see `read_saturation_table`)
    """
    return {"pure_liquid_saturation_states": read_saturation_table(section)}


def read_solid_solution_saturations(section: Section[S]) -> SolidSolutionSaturationStatesData:
    """
    Read the "Saturation States of Solid Solutions" section.

    @param section The section to read

    @return The saturation states of the solid solutions

    @throws ParserError if the table cannot be read (see `read_saturation_table`)
    """
    return {"solid_solution_saturation_states": read_saturation_table(section)}


def read_ion_exchanger_saturations(section: Section[S]) -> GenericIonExchangerSaturationStatesData:
    """
    Read the "Saturation States of Generic Ion Exchangers" section.

    @param section The section to read

    @return The saturation states of the generic ion exchangers

    @throws ParserError if the table cannot be read (see `read_saturation_table`)
    """
    return {"generic_ion_exchanger_saturation_states": read_saturation_table(section)}


def read_solid_solution(section: Section[S]) -> SolidSolutionProductPhase:
    """
    Read the subsection describing a single solid solution.

    The solid solution is named by the subsection's header text. The subsection
    provides the solid solution model, a table of the composition of the end
    members (following a line that ends with `"Log activity"`), and a table of
    saturation states (following a line that ends with `"State"`). The first
    row of the saturation table is the solid solution itself, and the remaining
    rows are its end members.

    @param section The subsection to read

    @return The saturation state and composition of the solid solution

    @throws ParserError if the subsection has no lines after the header
    @throws ParserError if no line ends with `"Log activity"`
    @throws ParserError if no line ends with `"State"`
    @throws ParserError if a table cannot be read (see `read_table_block` and `read_saturation_table_block`)
    @throws IndexError if the saturation table is empty
    """
    start = block_begin(section.lines, 1)
    stop = block_end(section.lines, start)
    if start >= stop:
        msg = "no solid solution model found"
        raise ParserError(msg, section.filename, linenum=section.start + 1)

    model = section.lines[start].strip()

    for i in range(stop, len(section.lines)):
        line = section.lines[i].strip()
        if line.endswith("Log activity"):
            start = block_begin(section.lines, i + 1)
            stop, components = read_table_block(section, start, ["x", "log_x", "log_lambda", "log_activity"])
            break
    else:
        msg = "no end member table found"
        raise ParserError(msg, section.filename, linenum=section.start + 1)

    for i in range(stop, len(section.lines)):
        line = section.lines[i].strip()
        if line.endswith("State"):
            table_start = block_begin(section.lines, i + 1)
            table = read_saturation_table_block(section, table_start)
            break
    else:
        msg = "no saturation states found"
        raise ParserError(msg, section.filename, linenum=section.start + 1)

    phase_sat = table[0]

    end_member_props = dict(components)

    end_members: list[EndMemberSaturation] = [
        EndMemberSaturation(
            name=em.name,
            log_qk=em.log_qk,
            affinity=em.affinity,
            saturation_state=em.saturation_state,
            x=(props := end_member_props[em.name])["x"],
            log_x=props["log_x"],
            log_lambda=props["log_lambda"],
            log_activity=props["log_activity"],
        )
        for em in table[1:]
    ]

    return SolidSolutionProductPhase(
        name=section.header_text,
        model=model,
        log_qk=phase_sat.log_qk,
        affinity=phase_sat.affinity,
        saturation_state=phase_sat.saturation_state,
        end_members=end_members,
    )


def is_solid_solution_phase_header(line: str) -> bool:
    """
    Determine whether a line could be the header of a solid solution's subsection.

    @param line The line to check

    @return `True` if the line contains `---` but not `"no longer precipitating"`, and `False` otherwise
    """
    return "---" in line and "no longer precipitating" not in line


def read_solid_solution_products(section: Section[S]) -> list[SolidSolutionProductPhase]:
    """
    Read the solid solutions of a section, each of which has its own subsection.

    Each subsection starts with a header line (see
    `is_solid_solution_phase_header`) and is read with `read_solid_solution`.

    @param section The section to read

    @return The solid solutions in the order in which they appear; the list is
            empty if the section reports `None` or has no subsections

    @throws ParserError if the section has no lines after the header
    @throws ParserError if a subsection cannot be read (see `read_solid_solution`)
    """
    start = block_begin(section.lines, 1)
    if start >= len(section.lines):
        msg = "no solid solutions found"
        raise ParserError(msg, section.filename, linenum=section.start + 1)

    if section.lines[start].strip() == "None":
        return []

    matches = [
        (i, m[1].strip())
        for i in range(start, len(section.lines))
        if (
            m := CAPTURE_HEADER_PATTERN.match(section.lines[i])
            if is_solid_solution_phase_header(section.lines[i])
            else None
        )
    ]

    if not matches:
        return []

    ends = [j for j, _ in matches[1:]] + [len(section.lines)]

    subsections = (
        Section(
            Header(pattern=CAPTURE_HEADER_PATTERN),
            section.start + i,
            section.lines[i:j],
            header_text,
            section.filename,
        )
        for (i, header_text), j in zip(matches, ends, strict=True)
    )

    return [read_solid_solution(s) for s in subsections]


def read_hypothetical_solid_solution_saturations(section: Section[S]) -> HypotheticalSolidSolutionSaturationStatesData:
    """
    Read the "Saturation States of Hypothetical Solid Solutions" section.

    @param section The section to read

    @return The saturation states and compositions of the hypothetical solid solutions

    @throws ParserError if the solid solutions cannot be read (see `read_solid_solution_products`)
    """
    return {"hypothetical_solid_solution_saturation_states": read_solid_solution_products(section)}


def read_fugacities(section: Section[S]) -> FugacityData:
    """
    Read the "Fugacities" section.

    @param section The section to read

    @return The fugacities of the gas species in the order in which they appear;
            the list is empty if no fugacities are reported

    @throws ParserError if the table cannot be read (see `read_basic_table`)
    """
    _, _, table = read_basic_table(
        section,
        header_suffix="Fugacity",
        columns=["log_fugacity", "fugacity"],
        empty_sentinels=("None",),
    )

    return {
        "fugacities": [
            Fugacity(
                name=name,
                fugacity=props["fugacity"],
                log_fugacity=props["log_fugacity"],
            )
            for name, props in table
        ],
    }


def split_sections(  # noqa: C901
    lines: list[str],
    headers: list[Header[S]],
    *,
    start: int = 0,
    filename: str | Path | None = None,
) -> list[Section[S]] | ReportedError:
    """
    Split the lines of a single step into sections.

    The `headers` list the known sections in the order in which they may
    appear; any of them, other than the first and the last, may be absent. A
    section starts at a header line, i.e. one of the form `--- <header text> ---`
    whose text matches one of the remaining known headers (see `Header.match`),
    and includes the header line. The lines before the first such header form
    the `"_problem_statement_"` section. The lines after the last separator line
    (` - - - ...`) form the `"_problem_summary_"` section.

    If the lines contain an error reported by EQ3/6, i.e. a line that starts
    with `" * Error - "`, the error is returned instead of the sections.

    @param lines    The lines to split
    @param headers  The known headers; the first must be `"_problem_statement_"` and the last `"_problem_summary_"`
    @param start    The index of the first of the `lines` within the file
    @param filename An optional name of the file from which the lines were read, used in error messages

    @return The sections in the order in which they appear, or the first error
            reported by EQ3/6

    @throws ParserError if `headers` is empty
    @throws ParserError if the first header is not `"_problem_statement_"`
    @throws ParserError if the last header is not `"_problem_summary_"`
    @throws ParserError if a header line does not match any of the remaining
            known headers, and is not within the section of a container header
    @throws ParserError if there is no separator line after the last section
    """
    if not headers:
        msg = "headers must have _problem_statement_ and _problem_summary_ headers at least"
        raise ParserError(msg, filename)
    if headers[0].pattern != "_problem_statement_":
        msg = 'the first header of the headers list must be a "_problem_statement_"'
        raise ParserError(msg, filename)
    if headers[-1].pattern != "_problem_summary_":
        msg = 'the last header of the headers list must be a "_problem_summary_"'
        raise ParserError(msg, filename)

    sections: list[Section[S]] = []

    prolog_header = headers[0]
    epilog_header = headers[-1]
    headers = headers[1:-1]

    header = prolog_header
    section = Section(header, start, [], header_text="_problem_statement_", filename=filename)
    for j, line in enumerate(lines):
        if line.startswith(" * Error - "):
            k = block_end(lines, j)
            msg = " ".join(line.strip() for line in lines[j:k]).replace("* Error - ", "", 1)
            return ReportedError(
                msg=msg,
                filename=str(filename) if filename is not None else None,
                linenum=start + j + 1,
            )

        next_header = CAPTURE_HEADER_PATTERN.match(line) if "---" in line else None
        if next_header:
            next_header = next_header[1].strip()
            section_num = next((i for i, h in enumerate(headers) if h.match(next_header)), None)
            if section_num is not None:
                sections.append(replace(section, lines=lines[section.start - start : j]))
                header = headers[section_num]
                section = Section(header, start + j, [], header_text=next_header, filename=filename)
                headers = headers[section_num + 1 :]
            elif not header.is_container:
                msg = f"unexpected header {next_header!r}"
                raise ParserError(msg, section.filename, linenum=start + j + 1)

    for k, line in enumerate(reversed(lines[section.start - start :])):
        if SEPARATOR_PATTERN.match(line):
            sections.append(replace(section, lines=lines[section.start - start : -k - 1]))
            section = Section(
                epilog_header,
                section.start + len(sections[-1].lines),
                [],
                header_text="_problem_summary_",
                filename=filename,
            )
            break

    sections.append(replace(section, lines=lines[section.start - start :]))

    if sections[-1].header.pattern != "_problem_summary_":
        msg = f'the final section must be a "_problem_summary_", found "{header.pattern!s}"'
        raise ParserError(msg, filename)

    return sections


class Problem(msgspec.Struct, Generic[T], frozen=True, kw_only=True, omit_defaults=True):
    """
    A single problem in an EQ3/6 output file.

    Each step is either the results of the step or an error reported by EQ3/6.
    """

    steps: list[T | ReportedError]


class Output(msgspec.Struct, Generic[T], frozen=True, kw_only=True, omit_defaults=True):
    """A fully parsed EQ3/6 output file, consisting of one or more problems."""

    problems: list[Problem[T]]


def _location(problem_num: int | None, step_num: int | None) -> str:
    """
    Format the location of a step for use in error messages.

    @private

    @param problem_num An optional (1-based) problem number
    @param step_num    An optional (1-based) step number

    @return The location with a leading space, e.g. `" problem 1, step 2"`, or
            an empty string if neither number is provided
    """
    if step_num is not None and problem_num is not None:
        return f" problem {problem_num}, step {step_num}"

    if step_num is not None:
        return f" step {step_num}"

    if problem_num is not None:
        return f" problem {problem_num}"

    return ""


def parse_step(
    step: FileChunk,
    headers: list[Header[S]],
    step_type: type[T],
    *,
    problem_num: int | None = None,
    step_num: int | None = None,
) -> T | ReportedError:
    """
    Parse a single step of an EQ3/6 problem.

    The step is split into sections (see `split_sections`), each of which is
    parsed with its header's handler. The data produced by the handlers are then
    converted to a `step_type`.

    @param step        The lines of the step
    @param headers     The known headers (see `split_sections`)
    @param step_type   The type of the parsed step, e.g. `Eq3Step`
    @param problem_num An optional (1-based) problem number, used in error messages
    @param step_num    An optional (1-based) step number, used in error messages

    @return The parsed step, or the error reported by EQ3/6 in lieu of the step's results

    @throws ParserError if the step cannot be split into sections (see `split_sections`)
    @throws ParserError if a section cannot be parsed
    @throws ParserError if the data produced by the handlers cannot be converted to a `step_type`
    """
    sections = split_sections(step.lines, headers, start=step.start, filename=step.filename)
    if isinstance(sections, ReportedError):
        return sections

    output: dict[str, object] = {}
    for section in sections:
        try:
            parsed_section = section.parse()
        except ParserError:
            raise
        except (IndexError, ValueError) as err:
            location = _location(problem_num, step_num)
            if location != "":
                location += ","
            msg = f"failed to parse{location} section {section.header.key!r}"
            raise ParserError(msg, step.filename, linenum=section.start + 1) from err

        if parsed_section:
            output.update(parsed_section)

    try:
        return msgspec.convert(output, step_type)
    except msgspec.ValidationError as err:
        location = _location(problem_num, step_num)
        msg = f"parser produced invalid data while parsing{location}"
        raise ParserError(msg, filename=step.filename, linenum=step.start + 1) from err


def parse_problem(
    problem: FileChunk,
    headers: list[Header[S]],
    step_type: type[T],
    *,
    problem_num: int | None = None,
) -> Problem[T]:
    """
    Parse a single problem of an EQ3/6 output file.

    The problem is split into steps, each of which starts with a line that
    starts with `"Xi="` indented by 20 spaces. If there are no such lines, the
    problem consists of a single step.

    @param problem     The lines of the problem
    @param headers     The known headers (see `split_sections`)
    @param step_type   The type of the parsed steps, e.g. `Eq3Step`
    @param problem_num An optional (1-based) problem number, used in error messages

    @return The parsed problem

    @throws ParserError if a step cannot be parsed (see `parse_step`)
    """
    matches = [i for i in range(len(problem.lines)) if problem.lines[i].startswith("                    Xi=")]
    if not matches:
        return Problem(
            steps=[
                parse_step(
                    FileChunk(problem.start, problem.lines, problem.filename),
                    headers,
                    step_type,
                    problem_num=problem_num,
                    step_num=1,
                )
            ]
        )

    ends = [*matches[1:], len(problem.lines)]

    steps = [
        FileChunk(problem.start + i, problem.lines[i:j], problem.filename) for i, j in zip(matches, ends, strict=True)
    ]
    return Problem(
        steps=[
            parse_step(step, headers, step_type, problem_num=problem_num, step_num=step_num)
            for step_num, step in enumerate(steps, start=1)
        ]
    )


def parse(
    file: str | Path | io.TextIOBase | list[str],
    headers: list[Header[S]],
    step_type: type[T],
    *,
    filename: str | Path | None = None,
) -> Output[T]:
    """
    Parse an EQ3/6 output file.

    The output is split into problems, each of which starts with a line that
    starts with `" Reading problem"`. If there are no such lines, the output
    consists of a single problem.

    @param file      The output to parse: a path to the output file, an open
                     text stream, or the lines of the output
    @param headers   The known headers (see `split_sections`)
    @param step_type The type of the parsed steps, e.g. `Eq3Step`
    @param filename  An optional name of the file, used in error messages;
                     defaults to `file` if it is a path

    @return The parsed output

    @throws ParserError if `file` is a path to a file that does not exist
    @throws ParserError if a problem cannot be parsed (see `parse_problem`)

    @todo A `str` is always treated as a path, never as the content of the output.
    """
    try:
        if isinstance(file, (str, Path)):
            with Path(file).open("r") as handle:
                return parse(handle, headers, step_type, filename=filename if filename is not None else file)
        if isinstance(file, io.TextIOBase):
            return parse(file.readlines(), headers, step_type, filename=filename)
    except FileNotFoundError as e:
        filename = file if isinstance(file, (str, Path)) else filename
        msg = "failed to open output file"
        raise ParserError(msg, filename) from e

    matches = [i for i in range(len(file)) if file[i].startswith(" Reading problem")]
    if not matches:
        return Output(problems=[parse_problem(FileChunk(0, file, filename), headers, step_type, problem_num=1)])

    ends = [*matches[1:], len(file)]

    problems = [FileChunk(i, file[i:j], filename) for i, j in zip(matches, ends, strict=True)]
    return Output(
        problems=[
            parse_problem(problem, headers, step_type, problem_num=problem_num)
            for problem_num, problem in enumerate(problems, start=1)
        ]
    )


EQ3_HEADERS: list[Header[Eq3Data]] = [
    Header(pattern="_problem_statement_", is_container=True, handler=read_problem_statement),
    Header(pattern="Elemental Composition of the Aqueous Solution", handler=read_elemental_composition),
    Header(pattern="Numerical Composition of the Aqueous Solution", handler=read_numerical_composition),
    Header(pattern="Sensible Composition of the Aqueous Solution", handler=read_eq3_sensible_composition),
    Header(
        pattern=["The pH, Eh, pe-, and Ah on various pH scales", "The pH on various pH scales"],
        handler=read_eq3_ph,
    ),
    Header(pattern="HCO3-CO3-OH Total Alkalinity", handler=read_hco3_co3_oh_alkalinity),
    Header(pattern="Extended Total Alkalinity", handler=read_extended_alkalinity),
    Header(pattern="Input Total Alkalinity", handler=read_input_alkalinity),
    Header(pattern="Electrical Balance Totals", handler=read_electrical_balance_totals),
    Header(pattern=re.compile(r"Electrical Balancing on (.*)")),
    Header(
        pattern=[
            "Cation/H+ Activity Ratios",
            "Ion-H+ Activity Ratios",
            "Ion-H+ Activity Ratios and Neutral Species Activities",
        ],
    ),
    Header(pattern="Distribution of Aqueous Solute Species", handler=read_aqueous_species),
    Header(pattern="Stoichiometric Mean Ionic Properties", handler=read_stoichiometric_ionic_props),
    Header(pattern="Mean Ionic Properties", handler=read_mean_ionic_properties),
    Header(pattern=re.compile(r"(Major )?Species by Contribution to Aqueous Mass Balances")),
    Header(pattern="Aqueous Redox Reactions", handler=read_redox_reactions),
    Header(pattern="Saturation States of Aqueous Reactions Not Fixed at Equilibrium", handler=read_unfixed_reactions),
    Header(pattern="Saturation States of Pure Solids", handler=read_pure_solid_saturations),
    Header(pattern="Saturation States of Pure Liquids", handler=read_pure_liquid_saturations),
    Header(pattern="Saturation States of Solid Solutions", handler=read_solid_solution_saturations),
    Header(pattern="Saturation States of Generic Ion Exchangers", handler=read_ion_exchanger_saturations),
    Header(pattern="Summary of Saturated and Supersaturated Phases"),
    Header(pattern="Saturation States of Input Solid Solutions", is_container=True),
    Header(
        pattern="Saturation States of Hypothetical Solid Solutions",
        is_container=True,
        handler=read_hypothetical_solid_solution_saturations,
    ),
    Header(pattern="Saturation States of Input Generic Ion Exchangers"),
    Header(pattern="Generic Ion Exchangers", is_container=True),
    Header(pattern="Fugacities", handler=read_fugacities),
    Header(pattern="_problem_summary_"),
]


def parse_eq3(file: str | Path | io.TextIOBase | list[str], *, filename: str | Path | None = None) -> Output[Eq3Step]:
    """
    Parse an EQ3 output file.

    @param file     The output to parse: a path to the output file, an open text
                    stream, or the lines of the output
    @param filename An optional name of the file, used in error messages;
                    defaults to `file` if it is a path

    @return The parsed output

    @throws ParserError if the output cannot be parsed (see `parse`)
    """
    return parse(file, EQ3_HEADERS, Eq3Step, filename=filename)


class Timepoint(msgspec.Struct, frozen=True, kw_only=True, omit_defaults=True):
    """A point in time, expressed in various units."""

    seconds: float
    minutes: float
    hours: float
    days: float
    years: float


class Eq6Conditions(msgspec.Struct, frozen=True, kw_only=True, omit_defaults=True):
    """
    The physical conditions of an EQ6 step.

    The `xi` is the reaction progress (in moles), the `temperature` is in degrees
    Celsius and the `pressure` is in bars. The `time` is only provided if the
    output reports it.
    """

    xi: float
    log_xi: float
    temperature: float
    pressure: float
    time: Timepoint | None = None


class Reactant(msgspec.Struct, frozen=True, kw_only=True, omit_defaults=True):
    """
    The amount of a reactant remaining, and its change since the start of the run.

    The `moles` and `delta_moles` are in moles, and the `mass` and `delta_mass`
    in grams.
    """

    name: str
    moles: float
    delta_moles: float
    mass: float
    delta_mass: float


class MorePreciseAqueousPhaseMasses(msgspec.Struct, frozen=True, kw_only=True, omit_defaults=True):
    """The masses (in grams) of the aqueous solution's components, reported to more significant figures."""

    solvent_mass: float
    solute_mass: float
    solution_mass: float


class AqueousSolutionChargeBalance(msgspec.Struct, frozen=True, kw_only=True, omit_defaults=True):
    """
    The charge balance of the aqueous solution.

    The fields' units are given by their names, e.g. `charge_discrepancy_eq` is
    in equivalents and `charge_discrepancy_eq_per_kg_sol` is in equivalents per
    kg of solution.
    """

    actual_charge_imbalance_eq: float
    expected_charge_imbalance_eq: float
    charge_discrepancy_eq: float
    sigma_equivalents_eq: float
    actual_charge_imbalance_eq_per_kg_sol: float
    expected_charge_imbalance_eq_per_kg_sol: float
    charge_discrepancy_eq_per_kg_sol: float
    sigma_equivalents_eq_per_kg_sol: float
    relative_charge_discrepancy: float


class SimpleSolidPhase(msgspec.Struct, frozen=True, kw_only=True, omit_defaults=True):
    """
    A simple solid phase, such as an end member or pure solid.

    The `mass` is in grams and the `volume` in cubic centimeters.
    """

    name: str
    log_moles: float
    moles: float
    mass: float
    volume: float


class SolidPhase(SimpleSolidPhase, frozen=True, kw_only=True, omit_defaults=True):
    """
    A solid phase, possibly a solid solution.

    The `end_members` are only provided for solid solutions.
    """

    end_members: list[SimpleSolidPhase] | None = None


class Eq6ConditionsData(TypedDict, closed=True, total=True):
    """The data read from the prolog of an EQ6 step by `read_eq6_conditions`."""

    conditions: ReadOnly[Eq6Conditions]


class ReactantData(TypedDict, closed=True, total=True):
    """
    The data read by `read_reactants`.

    The masses are in grams.
    """

    reactants: ReadOnly[list[Reactant]]
    reactant_mass_remaining: ReadOnly[float]
    reactant_mass_destroyed: ReadOnly[float]


class Eq6SensibleCompositionData(TypedDict, closed=True, total=True):
    """The data read by `read_eq6_sensible_composition`."""

    sensible_composition: ReadOnly[list[Element]]


class Eq6RedoxData(TypedDict, closed=True, total=True):
    """The data read by `read_eq6_ph`."""

    redox_properties: ReadOnly[list[RedoxProperties]]
    pch: ReadOnly[float | None]
    phcl: ReadOnly[float | None]
    oxygen_fugacity: ReadOnly[OxygenFugacity | None]
    aqueous_properties: ReadOnly[AqueousProperties]


class MorePreciseAqueousPhaseMassesData(TypedDict, closed=True, total=True):
    """The data read by `read_more_precise_masses`."""

    more_precise_aqueous_phase_masses: ReadOnly[MorePreciseAqueousPhaseMasses]


class AqueousSolutionChargeBalanceData(TypedDict, closed=True, total=True):
    """The data read by `read_charge_balance`."""

    aqueous_solution_charge_balance: ReadOnly[AqueousSolutionChargeBalance]


class SummaryOfSolidPhasesESData(TypedDict, closed=True, total=True):
    """
    The data read by `read_solid_phases_es`.

    The solid mass balance is omitted if it is not reported.
    """

    summary_of_solid_phases_es: ReadOnly[list[SolidPhase]]
    solid_mass_balance: NotRequired[ReadOnly[SolidMassBalance]]


class SolidMassBalance(msgspec.Struct, frozen=True, kw_only=True, omit_defaults=True):
    """
    The mass and volume of solids created and destroyed.

    The masses are in grams and the volumes in cubic centimeters.
    """

    mass_created: float
    mass_destroyed: float
    mass_change: float
    volume_created: float
    volume_destroyed: float
    volume_change: float


class SummaryOfSolidPhasesESPRSData(TypedDict, closed=True, total=True):
    """
    The data read by `read_solid_phases_es_prs`.

    The solid mass balance is omitted if it is not reported.
    """

    summary_of_solid_phases_es_prs: ReadOnly[list[SolidPhase]]
    solid_mass_balance: NotRequired[ReadOnly[SolidMassBalance]]


class GrandSummaryOfSolidPhasesData(TypedDict, closed=True, total=True):
    """
    The data read by `read_grand_summary`.

    The solid mass balance is omitted if it is not reported.
    """

    grand_summary_of_solid_phases: ReadOnly[list[SolidPhase]]
    solid_mass_balance: NotRequired[ReadOnly[SolidMassBalance]]


class SolidSolutionProductPhaseData(TypedDict, closed=True, total=True):
    """The data read by `read_solid_solution_product_phases`."""

    solid_solution_product_phases: ReadOnly[list[SolidSolutionProductPhase]]


class Eq6Data(TypedDict, closed=True, total=False):
    """
    The data read from the sections of a single EQ6 step.

    This is the union of the data produced by the handlers in `EQ6_HEADERS`.
    """

    conditions: ReadOnly[Eq6Conditions]
    reactants: ReadOnly[list[Reactant]]
    reactant_mass_remaining: ReadOnly[float]
    reactant_mass_destroyed: ReadOnly[float]
    elemental_composition: ReadOnly[list[Element]]
    numerical_composition: ReadOnly[list[Element]]
    sensible_composition: ReadOnly[list[Element]]
    redox_properties: ReadOnly[list[RedoxProperties]]
    pch: ReadOnly[float | None]
    phcl: ReadOnly[float | None]
    oxygen_fugacity: ReadOnly[OxygenFugacity | None]
    aqueous_properties: ReadOnly[AqueousProperties]
    more_precise_aqueous_phase_masses: ReadOnly[MorePreciseAqueousPhaseMasses]
    hco3_co3_oh_alkalinity: ReadOnly[Alkalinity]
    extended_alkalinity: ReadOnly[Alkalinity]
    input_alkalinity: ReadOnly[Alkalinity]
    aqueous_solution_charge_balance: ReadOnly[AqueousSolutionChargeBalance]
    aqueous_species: ReadOnly[list[AqueousSpecies]]
    stoichiometric_mean_ionic_props: ReadOnly[list[IonicProperty]]
    mean_ionic_props: ReadOnly[list[IonicProperty]]
    redox_reactions: ReadOnly[list[RedoxReaction]]
    summary_of_solid_phases_es: ReadOnly[list[SolidPhase]]
    summary_of_solid_phases_es_prs: ReadOnly[list[SolidPhase]]
    grand_summary_of_solid_phases: ReadOnly[list[SolidPhase]]
    solid_mass_balance: ReadOnly[SolidMassBalance]
    unfixed_reactions: ReadOnly[list[UnfixedReaction]]
    pure_solid_saturation_states: ReadOnly[list[PhaseSaturation]]
    pure_liquid_saturation_states: ReadOnly[list[PhaseSaturation]]
    solid_solution_saturation_states: ReadOnly[list[PhaseSaturation]]
    generic_ion_exchanger_saturation_states: ReadOnly[list[PhaseSaturation]]
    solid_solution_product_phases: ReadOnly[list[SolidSolutionProductPhase]]
    fugacities: ReadOnly[list[Fugacity]]


class Eq6Step(msgspec.Struct, frozen=True, kw_only=True, omit_defaults=True, tag=True):
    """
    The state of the system at a given reaction progress, computed in a single EQ6 step.

    Fields that default to `None` correspond to sections of the output that are
    optional, e.g. because they depend on the run options.
    """

    conditions: Eq6Conditions
    reactants: list[Reactant] | None = None
    reactant_mass_remaining: float | None = None
    reactant_mass_destroyed: float | None = None
    elemental_composition: list[Element] | None = None
    numerical_composition: list[Element] | None = None
    sensible_composition: list[Element] | None = None
    redox_properties: list[RedoxProperties] | None = None
    pch: float | None = None
    phcl: float | None = None
    oxygen_fugacity: OxygenFugacity | None = None
    aqueous_properties: AqueousProperties | None = None
    more_precise_aqueous_phase_masses: MorePreciseAqueousPhaseMasses | None = None
    hco3_co3_oh_alkalinity: Alkalinity | None = None
    extended_alkalinity: Alkalinity | None = None
    input_alkalinity: Alkalinity | None = None
    aqueous_solution_charge_balance: AqueousSolutionChargeBalance | None = None
    aqueous_species: list[AqueousSpecies] | None = None
    stoichiometric_mean_ionic_props: list[IonicProperty] | None = None
    mean_ionic_props: list[IonicProperty] | None = None
    redox_reactions: list[RedoxReaction] | None = None
    summary_of_solid_phases_es: list[SolidPhase] | None = None
    summary_of_solid_phases_es_prs: list[SolidPhase] | None = None
    grand_summary_of_solid_phases: list[SolidPhase] | None = None
    solid_mass_balance: SolidMassBalance | None = None
    unfixed_reactions: list[UnfixedReaction] | None = None
    pure_solid_saturation_states: list[PhaseSaturation] | None = None
    pure_liquid_saturation_states: list[PhaseSaturation] | None = None
    solid_solution_saturation_states: list[PhaseSaturation] | None = None
    generic_ion_exchanger_saturation_states: list[PhaseSaturation] | None = None
    solid_solution_product_phases: list[SolidSolutionProductPhase] | None = None
    fugacities: list[Fugacity] | None = None


CONDITION_PROPS = [
    Property("xi", "Xi"),
    Property("log_xi", "Log Xi"),
    Property("temperature", "Temperature", ["c"]),
    Property("pressure", "Pressure", ["bar", "bars"]),
]

TIME_PROPS = [
    Property("seconds", "Time", ["seconds"]),
    Property("minutes", "", ["minutes"]),
    Property("hours", "", ["hours"]),
    Property("days", "", ["days"]),
    Property("years", "", ["years"]),
]


def read_eq6_conditions(section: Section[S]) -> Eq6ConditionsData:
    """
    Read the physical conditions from the prolog of an EQ6 step.

    The time point values must either all be present or all be absent.

    @param section The prolog section of an EQ6 step

    @return The physical conditions

    @throws ParserError if Xi, log Xi, the temperature or the pressure is not found
    @throws ParserError if some, but not all, of the time point values are found
    @throws ParserError if the conditions cannot be read (see `read_properties_block`)
    """
    _, props = read_properties_block(section, 0, CONDITION_PROPS + TIME_PROPS)

    missing_props = sorted({prop.key for prop in CONDITION_PROPS} - set(props))
    if missing_props:
        msg = f"failed to find system conditions: {missing_props!r}"
        raise ParserError(msg, section.filename, linenum=section.start + 1)

    missing_time_props = sorted({prop.key for prop in TIME_PROPS} - set(props))
    if missing_time_props and len(missing_time_props) != len(TIME_PROPS):
        msg = f"failed to find time point values: {missing_time_props!r}"
        raise ParserError(msg, section.filename, linenum=section.start + 1)

    time = (
        Timepoint(
            seconds=props["seconds"],
            minutes=props["minutes"],
            hours=props["hours"],
            days=props["days"],
            years=props["years"],
        )
        if not missing_time_props
        else None
    )

    return {
        "conditions": Eq6Conditions(
            xi=props["xi"],
            log_xi=props["log_xi"],
            temperature=props["temperature"],
            pressure=props["pressure"],
            time=time,
        ),
    }


REACTANT_MASS_CHANGE_PROPS = [
    Property("reactant_mass_remaining", "Mass remaining", ["g", "grams"]),
    Property("reactant_mass_destroyed", "Mass destroyed", ["g", "grams"]),
]


def read_reactants(section: Section[S]) -> ReactantData:
    """
    Read the "Reactant Summary" section.

    The table of reactants is followed by the mass of reactants remaining and
    destroyed. If there are no reactants, the masses are taken to be zero.

    @param section The section to read

    @return The reactants in the order in which they appear, and the mass (in
            grams) of reactants remaining and destroyed

    @throws ParserError if the table cannot be read (see `read_basic_table`)
    @throws ParserError if the mass remaining or the mass destroyed is not found
    @throws ParserError if the masses cannot be read (see `read_properties_block`)
    """
    _, table_stop, table = read_basic_table(
        section,
        header_suffix="Delta mass, g",
        columns=["moles", "delta_moles", "mass", "delta_mass"],
        empty_sentinels=("None",),
    )

    if not table:
        return {"reactants": [], "reactant_mass_remaining": 0.0, "reactant_mass_destroyed": 0.0}

    _, mass_change_props = read_properties_block(section, table_stop + 1, REACTANT_MASS_CHANGE_PROPS)

    missing_props = sorted({prop.key for prop in REACTANT_MASS_CHANGE_PROPS} - set(mass_change_props))
    if missing_props:
        msg = f"failed to find mass change properties: {missing_props!r}"
        raise ParserError(msg, section.filename, linenum=section.start + table_stop + 1)

    return {
        "reactants": [
            Reactant(
                name=name,
                moles=props["moles"],
                delta_moles=props["delta_moles"],
                mass=props["mass"],
                delta_mass=props["delta_mass"],
            )
            for name, props in table
        ],
        "reactant_mass_remaining": mass_change_props["reactant_mass_remaining"],
        "reactant_mass_destroyed": mass_change_props["reactant_mass_destroyed"],
    }


def read_eq6_sensible_composition(section: Section[S]) -> Eq6SensibleCompositionData:
    """
    Read the "Sensible Composition of the Aqueous Solution" section of EQ6 output.

    @param section The section to read

    @return The sensible composition of the aqueous solution

    @throws ParserError if the composition cannot be read (see `read_elements_table`)
    """
    _, elements = read_elements_table(section)
    return {"sensible_composition": elements}


def read_eq6_ph(section: Section[S]) -> Eq6RedoxData:
    """
    Read the "The pH, Eh, pe-, and Ah on various pH scales" section of EQ6 output.

    The section may instead be titled "The pH on various pH scales". In EQ6
    output, this section also includes the oxygen fugacity and the bulk
    properties of the aqueous solution.

    @param section The section to read

    @return The redox properties on each pH scale, the pcH, the pHCl, and the
            oxygen fugacity and bulk properties of the aqueous solution

    @throws ParserError if the redox properties cannot be read (see `read_ph`)
    @throws ParserError if the properties cannot be read (see `read_fo2_and_aqueous_properties`)
    """
    end_ph, redox_properties, pch, phcl = read_ph(section)
    _, oxygen_fugacity, aqueous_properties = read_fo2_and_aqueous_properties(section, end_ph)

    return {
        "redox_properties": redox_properties,
        "pch": pch,
        "phcl": phcl,
        "oxygen_fugacity": oxygen_fugacity,
        "aqueous_properties": aqueous_properties,
    }


MORE_PRECISE_MASSES_PROPS = [
    Property("solvent_mass", "Solvent mass", units=["g"]),
    Property("solute_mass", "Solutes (TDS) mass", units=["g"]),
    Property("solution_mass", "Aqueous solution mass", units=["g"]),
]


def read_more_precise_masses(section: Section[S]) -> MorePreciseAqueousPhaseMassesData:
    """
    Read the "More Precise Aqueous Phase Masses" section.

    @param section The section to read

    @return The masses of the aqueous solution's components

    @throws ParserError if any of the masses are not found
    @throws ParserError if the masses cannot be read (see `read_properties_block`)
    """
    _, props = read_properties_block(section, 1, MORE_PRECISE_MASSES_PROPS)
    missing_props = sorted({prop.key for prop in MORE_PRECISE_MASSES_PROPS} - set(props))
    if missing_props:
        msg = f"failed to find more precise aqueous phase masses: {missing_props!r}"
        raise ParserError(msg, section.filename, linenum=section.start + 1)

    return {
        "more_precise_aqueous_phase_masses": MorePreciseAqueousPhaseMasses(
            solvent_mass=props["solvent_mass"],
            solute_mass=props["solute_mass"],
            solution_mass=props["solution_mass"],
        ),
    }


AQUEOUS_SOLUTION_CHARGE_BALANCE_PROPS = [
    Property("actual_charge_imbalance_eq", "Actual Charge imbalance", units=["eq"]),
    Property("expected_charge_imbalance_eq", "Expected Charge imbalance", units=["eq"]),
    Property("charge_discrepancy_eq", "Charge discrepancy", units=["eq"]),
    Property("sigma_equivalents_eq", "Sigma |equivalents|", units=["eq"]),
    Property("actual_charge_imbalance_eq_per_kg_sol", "Actual Charge imbalance", units=["eq/kg.solu"]),
    Property("expected_charge_imbalance_eq_per_kg_sol", "Expected Charge imbalance", units=["eq/kg.solu"]),
    Property("charge_discrepancy_eq_per_kg_sol", "Charge discrepancy", units=["eq/kg.solu"]),
    Property("sigma_equivalents_eq_per_kg_sol", "Sigma |equivalents|", units=["eq/kg.solu"]),
    Property("relative_charge_discrepancy", "Relative charge discrepancy"),
]


def read_charge_balance(section: Section[S]) -> AqueousSolutionChargeBalanceData:
    """
    Read the "Aqueous Solution Charge Balance" section.

    @param section The section to read

    @return The charge balance of the aqueous solution

    @throws ParserError if any of the charge balance properties are not found
    @throws ParserError if the properties cannot be read (see `read_properties_block`)
    """
    _, props = read_properties_block(section, 1, AQUEOUS_SOLUTION_CHARGE_BALANCE_PROPS)
    missing_props = sorted({prop.key for prop in AQUEOUS_SOLUTION_CHARGE_BALANCE_PROPS} - set(props))
    if missing_props:
        msg = f"failed to find aqueous charge balance properties: {missing_props!r}"
        raise ParserError(msg, section.filename, linenum=section.start + 1)

    return {
        "aqueous_solution_charge_balance": AqueousSolutionChargeBalance(
            actual_charge_imbalance_eq=props["actual_charge_imbalance_eq"],
            expected_charge_imbalance_eq=props["expected_charge_imbalance_eq"],
            charge_discrepancy_eq=props["charge_discrepancy_eq"],
            sigma_equivalents_eq=props["sigma_equivalents_eq"],
            actual_charge_imbalance_eq_per_kg_sol=props["actual_charge_imbalance_eq_per_kg_sol"],
            expected_charge_imbalance_eq_per_kg_sol=props["expected_charge_imbalance_eq_per_kg_sol"],
            charge_discrepancy_eq_per_kg_sol=props["charge_discrepancy_eq_per_kg_sol"],
            sigma_equivalents_eq_per_kg_sol=props["sigma_equivalents_eq_per_kg_sol"],
            relative_charge_discrepancy=props["relative_charge_discrepancy"],
        ),
    }


def _indent_size(line: str) -> int:
    """
    Measure the indentation of a line.

    @private

    @param line The line to measure

    @return The number of leading whitespace characters
    """
    return len(line) - len(line.lstrip())


def indented_block_begin(lines: list[str], start: int, *, stop: int | None = None) -> tuple[int, int]:
    """
    Find the start of the next block of non-blank lines, and its indentation.

    @param lines The lines to search
    @param start The index of the line at which to start the search
    @param stop  An optional index of the line at which to stop the search; defaults to `len(lines)`

    @return A tuple of the index of the first non-blank line at or after `start`
            (or `stop` if there is no such line), and the indentation of that
            line (or `0` if there is no such line)
    """
    stop = min(stop, len(lines)) if stop is not None else len(lines)

    begin = start
    while begin < stop and not lines[begin].strip():
        begin += 1

    return begin, _indent_size(lines[begin]) if begin < stop else 0


def indented_block_end(lines: list[str], start: int, indent: int, *, stop: int | None = None) -> int:
    """
    Find the end of a block of non-blank lines with a given indentation.

    @param lines  The lines to search
    @param start  The index of the line at which to start the search
    @param indent The indentation of the lines in the block
    @param stop   An optional index of the line at which to stop the search; defaults to `len(lines)`

    @return The index of the first line at or after `start` that is blank or
            has a different indentation, or `stop` if there is no such line
    """
    stop = min(stop, len(lines)) if stop is not None else len(lines)

    end = start
    while end < stop and lines[end].strip() and _indent_size(lines[end]) == indent:
        end += 1
    return end


def read_indented_table_block(
    section: Section[S],
    start: int,
    indent: int,
    column_names: list[str],
    *,
    stop: int | None = None,
) -> tuple[int, int, Table]:
    """
    Read a table of named rows of values with a given indentation from a section.

    The table is the block of non-blank lines that starts at `start` and has
    the indentation `indent`. Each line takes the form `<name> <value> ...`, with
    one value per column; the name may contain whitespace. If the first line of
    the table starts with `"None"`, the table is empty.

    @param section      The section to read
    @param start        The index of the line of the section at which the table starts
    @param indent       The indentation of the lines of the table
    @param column_names The names of the columns of values
    @param stop         An optional index of the line at which to stop reading; defaults to the end of the section

    @return A tuple of the indices of the lines at which the table starts and
            ends, and the rows of the table as `(name, values)` pairs, with the
            `values` keyed by column name

    @throws ParserError if there are no lines with the indentation at `start`
    @throws ParserError if a row does not have as many values as there are columns
    @throws ParserError if a value cannot be parsed as a `float`
    """
    stop = indented_block_end(section.lines, start, indent, stop=stop)
    if start >= stop:
        msg = "no table entries found"
        raise ParserError(msg, section.filename, linenum=section.start + 1)

    table: Table = []
    if section.lines[start].strip().startswith("None"):
        return start, start + 1, table

    for i in range(start, stop):
        line = section.lines[i].strip()
        name, *columns = line.rsplit(maxsplit=len(column_names))
        if len(column_names) != len(columns):
            msg = f"expected {len(column_names)} columns, got {len(columns)}"
            raise ParserError(msg, section.filename, linenum=section.start + i + 1)

        try:
            props = dict(zip(column_names, map(float, columns)))  # noqa: B905
        except ValueError:
            linenum = section.start + i + 1
            props = dict(zip(column_names, [field_as_float(c, section.filename, linenum) for c in columns]))  # noqa: B905

        table.append((name, props))
    return start, stop, table


PHASE_INDENT = 1
END_MEMBER_INDENT = 3


def read_solid_mass_balance(section: Section[S], start: int) -> SolidMassBalance:
    """
    Read the table of the mass and volume of solids created and destroyed from a section.

    The table has `Created`, `Destroyed` and `Net` rows.

    @param section The section to read
    @param start   The index of the table's column header line, i.e. the line that starts with `"Mass, grams"`

    @return The solid mass balance

    @throws ParserError if any of the rows are not found
    @throws ParserError if the table cannot be read (see `read_table_block`)
    """
    start = block_begin(section.lines, start + 1)
    _, table = read_table_block(section, start, ["mass", "volume"])

    missing_rows = sorted({"Created", "Destroyed", "Net"} - {row for row, _ in table})
    if missing_rows:
        msg = f"failed to find solid mass balance rows: {missing_rows!r}"
        raise ParserError(msg, section.filename, linenum=section.start + start + 1)

    props = {
        f"{prop}_{name.lower() if name != 'Net' else 'change'}": value
        for name, props in table
        for prop, value in props.items()
    }
    return SolidMassBalance(
        mass_created=props["mass_created"],
        mass_destroyed=props["mass_destroyed"],
        mass_change=props["mass_change"],
        volume_created=props["volume_created"],
        volume_destroyed=props["volume_destroyed"],
        volume_change=props["volume_change"],
    )


def read_solid_phases(section: Section[S]) -> tuple[list[SolidPhase], SolidMassBalance | None]:
    """
    Read a summary of solid phases, and the solid mass balance, from a section.

    The table of phases follows the first line that ends with `"Volume, cm3"`.
    Phases are indented by one space, and the end members of a solid solution
    are indented by three spaces and follow the solid solution. The table may be
    followed by the solid mass balance (see `read_solid_mass_balance`).

    @param section The section to read

    @return A tuple of the solid phases in the order in which they appear, and
            the solid mass balance, or `None` if it is not reported

    @throws ParserError if no line ends with `"Volume, cm3"`
    @throws ParserError if end members do not follow a solid phase
    @throws ParserError if a block of lines has neither the indentation of a phase nor that of an end member
    @throws ParserError if a table cannot be read (see `read_indented_table_block` and `read_solid_mass_balance`)
    """
    for start, line in enumerate(section.lines):
        if line.strip().endswith("Volume, cm3"):
            block_start, indent = indented_block_begin(section.lines, start + 1)
            break
    else:
        msg = "no solid phase data found"
        raise ParserError(msg, section.filename, linenum=section.start + 1)

    solid_mass_balance: SolidMassBalance | None = None
    groups: list[tuple[str, dict[str, float], list[SimpleSolidPhase] | None]] = []
    while block_start < len(section.lines):
        if section.lines[block_start].strip().startswith("Mass, grams"):
            solid_mass_balance = read_solid_mass_balance(section, block_start)
            break

        _, block_stop, phase_data = read_indented_table_block(
            section,
            block_start,
            indent,
            ["log_moles", "moles", "mass", "volume"],
        )

        if indent == PHASE_INDENT:
            groups.extend((name, props, None) for name, props in phase_data)
        elif indent == END_MEMBER_INDENT and groups:
            name, props, end_members = groups[-1]
            end_members = [*(end_members or []), *(SimpleSolidPhase(name=name, **props) for name, props in phase_data)]
            groups[-1] = (name, props, end_members)
        elif indent == END_MEMBER_INDENT:
            msg = f"end_member {phase_data[0][0]!r} does not follow a solid phase"
            raise ParserError(msg, section.filename, linenum=section.start + block_start + 1)
        else:
            msg = f"expected a solid phase or end_member, got {section.lines[block_start].strip()!r}"
            raise ParserError(msg, section.filename, linenum=section.start + block_start + 1)

        block_start, indent = indented_block_begin(section.lines, block_stop)

    return [
        SolidPhase(
            name=name,
            **props,
            end_members=end_members,
        )
        for name, props, end_members in groups
    ], solid_mass_balance


def read_solid_phases_es(section: Section[S]) -> SummaryOfSolidPhasesESData:
    """
    Read the "Summary of Solid Phases (ES)" section.

    The section includes the solids in the equilibrium system.

    @param section The section to read

    @return The solid phases, and the solid mass balance if it is reported

    @throws ParserError if the solid phases cannot be read (see `read_solid_phases`)
    """
    phases, mass_balance = read_solid_phases(section)
    if mass_balance is not None:
        return {
            "summary_of_solid_phases_es": phases,
            "solid_mass_balance": mass_balance,
        }

    return {"summary_of_solid_phases_es": phases}


def read_solid_phases_es_prs(section: Section[S]) -> SummaryOfSolidPhasesESPRSData:
    """
    Read the "Summary of Solid Phases (ES + PRS)" section.

    The section includes the solids in both the equilibrium system and the
    physically removed system.

    @param section The section to read

    @return The solid phases, and the solid mass balance if it is reported

    @throws ParserError if the solid phases cannot be read (see `read_solid_phases`)
    """
    phases, mass_balance = read_solid_phases(section)
    if mass_balance is not None:
        return {
            "summary_of_solid_phases_es_prs": phases,
            "solid_mass_balance": mass_balance,
        }

    return {"summary_of_solid_phases_es_prs": phases}


def read_grand_summary(section: Section[S]) -> GrandSummaryOfSolidPhasesData:
    """
    Read the "Grand Summary of Solid Phases (ES + PRS + Reactants)" section.

    The section includes the solids in the equilibrium system, the physically
    removed system and the reactants.

    @param section The section to read

    @return The solid phases, and the solid mass balance if it is reported

    @throws ParserError if the solid phases cannot be read (see `read_solid_phases`)
    """
    phases, mass_balance = read_solid_phases(section)
    if mass_balance is not None:
        return {
            "grand_summary_of_solid_phases": phases,
            "solid_mass_balance": mass_balance,
        }

    return {"grand_summary_of_solid_phases": phases}


def read_solid_solution_product_phases(section: Section[S]) -> SolidSolutionProductPhaseData:
    """
    Read the "Solid Solution Product Phases" section.

    @param section The section to read

    @return The saturation states and compositions of the solid solution product phases

    @throws ParserError if the solid solutions cannot be read (see `read_solid_solution_products`)
    """
    return {"solid_solution_product_phases": read_solid_solution_products(section)}


EQ6_HEADERS: list[Header[Eq6Data]] = [
    Header(pattern="_problem_statement_", handler=read_eq6_conditions),
    Header(pattern="Reactant Summary", handler=read_reactants),
    Header(pattern="Elemental Composition of the Aqueous Solution", handler=read_elemental_composition),
    Header(pattern="Numerical Composition of the Aqueous Solution", handler=read_numerical_composition),
    Header(pattern="Sensible Composition of the Aqueous Solution", handler=read_eq6_sensible_composition),
    Header(
        pattern=["The pH, Eh, pe-, and Ah on various pH scales", "The pH on various pH scales"], handler=read_eq6_ph
    ),
    Header(pattern="More Precise Aqueous Phase Masses", handler=read_more_precise_masses),
    Header(pattern="HCO3-CO3-OH Total Alkalinity", handler=read_hco3_co3_oh_alkalinity),
    Header(pattern="Extended Total Alkalinity", handler=read_extended_alkalinity),
    Header(pattern="Input Total Alkalinity", handler=read_input_alkalinity),
    Header(pattern="Aqueous Solution Charge Balance", handler=read_charge_balance),
    Header(pattern="Distribution of Aqueous Solute Species", handler=read_aqueous_species),
    Header(pattern=re.compile(r"(Major )?Species by Contribution to Aqueous Mass Balances")),
    Header(pattern="Stoichiometric Mean Ionic Properties", handler=read_stoichiometric_ionic_props),
    Header(pattern="Mean Ionic Properties", handler=read_mean_ionic_properties),
    Header(
        pattern=[
            "Cation/H+ Activity Ratios",
            "Ion-H+ Activity Ratios",
            "Ion-H+ Activity Ratios and Neutral Species Activities",
        ],
    ),
    Header(pattern="Aqueous Redox Reactions", handler=read_redox_reactions),
    Header(pattern="Summary of Solid Phases (ES)", handler=read_solid_phases_es),
    Header(pattern="Summary of Solid Phases (ES, Instantaneous Basis)", is_container=True),
    Header(pattern="Summary of Solid Phases (ES + PRS)", handler=read_solid_phases_es_prs, is_container=True),
    Header(
        pattern="Grand Summary of Solid Phases (ES + PRS + Reactants)", handler=read_grand_summary, is_container=True
    ),
    Header(
        pattern="Saturation States of Aqueous Reactions Not Fixed at Equilibrium",
        handler=read_unfixed_reactions,
        is_container=True,
    ),
    Header(pattern="Saturation States of Pure Solids", handler=read_pure_solid_saturations, is_container=True),
    Header(pattern="Saturation States of Pure Liquids", handler=read_pure_liquid_saturations, is_container=True),
    Header(pattern="Saturation States of Solid Solutions", handler=read_solid_solution_saturations, is_container=True),
    Header(
        pattern="Saturation States of Generic Ion Exchangers",
        handler=read_ion_exchanger_saturations,
        is_container=True,
    ),
    Header(pattern="Summary of Saturated and Supersaturated Phases", is_container=True),
    Header(pattern="Solid Solution Product Phases", handler=read_solid_solution_product_phases, is_container=True),
    Header(pattern="Generic Ion Exchange Phases", is_container=True),
    Header(pattern="Fugacities", handler=read_fugacities, is_container=True),
    Header(pattern="_problem_summary_"),
]


def parse_eq6(file: str | Path | io.TextIOBase | list[str], *, filename: str | Path | None = None) -> Output[Eq6Step]:
    """
    Parse an EQ6 output file.

    @param file     The output to parse: a path to the output file, an open text
                    stream, or the lines of the output
    @param filename An optional name of the file, used in error messages;
                    defaults to `file` if it is a path

    @return The parsed output

    @throws ParserError if the output cannot be parsed (see `parse`)
    """
    return parse(file, EQ6_HEADERS, Eq6Step, filename=filename)
