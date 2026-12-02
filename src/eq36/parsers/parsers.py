"""Provide a parsers for the EQ3 and EQ6 output files."""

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
    """Parse a string from an EQ3/6 output file as a `float`."""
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
    """A problem."""

    ## The line number of the file at which the section starts, i.e. the line number of the section header
    start: int
    ## The newline terminated lines of the section
    lines: list[str]
    ## The filename of the file from which the section was read
    filename: str | Path | None


S = TypeVar("S", bound=Mapping[str, object])
T = TypeVar("T", bound=msgspec.Struct)


@dataclass(frozen=True, slots=True, kw_only=True)
class Header(Generic[S]):
    """A known header."""

    pattern: str | re.Pattern[str] | list[str] | list[re.Pattern[str]]
    is_container: bool = False
    handler: Callable[[Section[S]], S] | None = None

    @property
    def key(self) -> str:
        """Get a unique key for a the header."""
        pattern = self.pattern[0] if isinstance(self.pattern, list) else self.pattern
        return pattern if isinstance(pattern, str) else pattern.pattern

    def match(self, header: str) -> bool:
        """Match a string against the header pattern."""
        patterns = self.pattern if isinstance(self.pattern, list) else [self.pattern]
        for pattern in patterns:
            if (isinstance(pattern, str) and pattern == header) or (
                isinstance(pattern, re.Pattern) and pattern.match(header)
            ):
                return True
        return False


@dataclass(frozen=True, slots=True)
class Section(Generic[S]):
    """A raw section from the file."""

    ## The section header
    header: Header[S]
    ## The line number of the file at which the section starts, i.e. the line number of the section header
    start: int
    ## The newline terminated lines of the section
    lines: list[str]
    ## The captured header pattern
    header_text: str
    ## The filename of the file from which the section was read
    filename: str | Path | None

    def parse(self) -> S | None:
        """Parse the section with the header's handler if one exists."""
        if self.header.handler is not None:
            return self.header.handler(self)

        return None


@dataclass(frozen=True, slots=True)
class Property:
    """A key-value property."""

    key: str
    name: str
    units: list[str] | None = None


@dataclass(frozen=True, slots=False)
class Value:
    """A value."""

    key: str
    unit: str | None


class ReferenceCurve(msgspec.Struct, frozen=True, kw_only=True, omit_defaults=True):
    """Reference curve pressure."""

    pressure: float
    pressure_difference: float


class Conditions(msgspec.Struct, frozen=True, kw_only=True, omit_defaults=True):
    """Physical conditions."""

    temperature: float
    pressure: float
    reference_curve: ReferenceCurve | None = None


class Element(msgspec.Struct, frozen=True, kw_only=True, omit_defaults=True):
    """An element."""

    name: str
    mass_fraction: float
    molality: float
    concentration: float | None = None
    molarity: float | None = None


class OxygenFugacity(msgspec.Struct, frozen=True, kw_only=True, omit_defaults=True):
    """Oxygen fugacity."""

    fo2: float
    log_fo2: float


class VolumetricProperties(msgspec.Struct, frozen=True, kw_only=True, omit_defaults=True):
    """Density-dependent properties."""

    volume: float
    density_g_ml: float
    density_g_l: float
    tds_mg_l: float
    tds_g_l: float
    molarity_over_molality: float
    molality_over_molarity: float


class AqueousProperties(msgspec.Struct, frozen=True, kw_only=True, omit_defaults=True):
    """Water properties."""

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
    """A set of redox properties on a given pH scale."""

    scale: str
    ph: float
    Eh: float | None = None
    pe: float | None = None
    Ah: float | None = None


class Alkalinity(msgspec.Struct, frozen=True, kw_only=True, omit_defaults=True):
    """Alkalinity."""

    eq_per_kg_h2o: float
    mg_per_kg_sol_caco3: float
    mg_per_kg_sol_hco3: float
    eq_per_l: float | None = None
    mg_per_l_caco3: float | None = None
    mg_per_l_hco3: float | None = None


class ElectricalBalanceTotals(msgspec.Struct, frozen=True, kw_only=True, omit_defaults=True):
    """Electrical balance totals."""

    cations: float
    anions: float
    total_charge: float
    mean_charge: float
    charge_imbalance: float


class AqueousSpecies(msgspec.Struct, frozen=True, kw_only=True, omit_defaults=True):
    """An aqueous species."""

    name: str
    molality: float
    log_molality: float
    log_gamma: float
    log_activity: float


class IonicProperty(msgspec.Struct, frozen=True, kw_only=True, omit_defaults=True):
    """An ionic property."""

    species: tuple[str, str]
    log_activity: float
    log_molality: float
    log_gamma: float
    gamma: float


class RedoxReaction(msgspec.Struct, frozen=True, kw_only=True, omit_defaults=True):
    """A redox reaction."""

    couple: str | tuple[str, str]
    Eh: float
    pe: float
    log_fo2: float
    Ah: float


class UnfixedReaction(msgspec.Struct, frozen=True, kw_only=True, omit_defaults=True):
    """An unfixed reaction."""

    species: tuple[str, str]
    log_qk: float
    affinity: float


class SaturationState(str, Enum):
    """A saturation state."""

    UNDERSATURATED = "USATD"
    SATURATED = "SATD"
    SUPERSATURATED = "SSATD"


class PhaseSaturation(msgspec.Struct, frozen=True, kw_only=True, omit_defaults=True):
    """A phase saturation."""

    name: str
    log_qk: float
    affinity: float
    saturation_state: SaturationState


class EndMemberSaturation(PhaseSaturation, frozen=True, kw_only=True, omit_defaults=True):
    """An End Member."""

    x: float
    log_x: float
    log_lambda: float
    log_activity: float


class SolidSolutionProductPhase(PhaseSaturation, frozen=True, kw_only=True, omit_defaults=True):
    """A solid solution."""

    model: str
    end_members: list[EndMemberSaturation]


class Fugacity(msgspec.Struct, frozen=True, kw_only=True, omit_defaults=True):
    """A gas."""

    name: str
    fugacity: float
    log_fugacity: float


class ReportedError(msgspec.Struct, frozen=True, kw_only=True, omit_defaults=True, tag=True):
    """A problem error."""

    msg: str
    filename: str | None
    linenum: int


class ConditionsData(TypedDict, closed=True, total=True):
    """Conditions data."""

    conditions: ReadOnly[Conditions]


class ElementalCompositionData(TypedDict, closed=True, total=True):
    """Elemental data."""

    elemental_composition: ReadOnly[list[Element]]


class NumericalCompositionData(TypedDict, closed=True, total=True):
    """Elemental data."""

    numerical_composition: ReadOnly[list[Element]]


class Eq3SensibleCompositionData(TypedDict, closed=True, total=True):
    """Sensible composition data."""

    sensible_composition: ReadOnly[list[Element]]
    oxygen_fugacity: ReadOnly[OxygenFugacity | None]
    aqueous_properties: ReadOnly[AqueousProperties]


class Eq3RedoxData(TypedDict, closed=True, total=True):
    """Redox data."""

    redox_properties: ReadOnly[list[RedoxProperties]]
    pch: ReadOnly[float | None]
    phcl: ReadOnly[float | None]


class HCO3CO3OHAlkalinityData(TypedDict, closed=True, total=False):
    """HCO3-CO3-OH Alkalinity data."""

    hco3_co3_oh_alkalinity: ReadOnly[Alkalinity]


class ExtendedAlkalinityData(TypedDict, closed=True, total=False):
    """Alkalinity data."""

    extended_alkalinity: ReadOnly[Alkalinity]


class InputAlkalinityData(TypedDict, closed=True, total=False):
    """Alkalinity data."""

    input_alkalinity: ReadOnly[Alkalinity]


class ElectricalBalanceData(TypedDict, closed=True, total=True):
    """Electrical balance data."""

    electrical_balance_totals: ReadOnly[ElectricalBalanceTotals]


class AqueousSpeciesData(TypedDict, closed=True, total=True):
    """Aqueous species data."""

    aqueous_species: ReadOnly[list[AqueousSpecies]]


class StoichiometricIonicPropertiesData(TypedDict, closed=True, total=True):
    """Stoichiometric ionic properties data."""

    stoichiometric_mean_ionic_props: ReadOnly[list[IonicProperty]]


class MeanIonicPropertiesData(TypedDict, closed=True, total=True):
    """Mean ionic properties data."""

    mean_ionic_props: ReadOnly[list[IonicProperty]]


class RedoxReactionsData(TypedDict, closed=True, total=True):
    """Redox reaction data."""

    redox_reactions: ReadOnly[list[RedoxReaction]]


class UnfixedReactionsData(TypedDict, closed=True, total=True):
    """Redox reaction data."""

    unfixed_reactions: ReadOnly[list[UnfixedReaction]]


class PureSolidSaturationStatesData(TypedDict, closed=True, total=True):
    """Pure solid saturation data."""

    pure_solid_saturation_states: ReadOnly[list[PhaseSaturation]]


class PureLiquidSaturationStatesData(TypedDict, closed=True, total=True):
    """Pure liquid saturation data."""

    pure_liquid_saturation_states: ReadOnly[list[PhaseSaturation]]


class SolidSolutionSaturationStatesData(TypedDict, closed=True, total=True):
    """Solid solution saturation data."""

    solid_solution_saturation_states: ReadOnly[list[PhaseSaturation]]


class GenericIonExchangerSaturationStatesData(TypedDict, closed=True, total=True):
    """Generic ion exchanger saturation data."""

    generic_ion_exchanger_saturation_states: ReadOnly[list[PhaseSaturation]]


class HypotheticalSolidSolutionSaturationStatesData(TypedDict, closed=True, total=True):
    """Hypothetical solid solution saturation states."""

    hypothetical_solid_solution_saturation_states: ReadOnly[list[SolidSolutionProductPhase]]


class FugacityData(TypedDict, closed=True, total=True):
    """Fugacity data."""

    fugacities: ReadOnly[list[Fugacity]]


class Eq3Data(TypedDict, closed=True, total=False):
    """The raw data read while parsing Eq3 output."""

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


class Eq3Output(msgspec.Struct, frozen=True, kw_only=True, omit_defaults=True, tag=True):
    """The output of Eq3."""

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
    """Find the start of block of non-empty lines."""
    stop = min(stop, len(lines)) if stop is not None else len(lines)

    begin = start
    while begin < stop and not lines[begin].strip():
        begin += 1
    return begin


def block_end(lines: list[str], start: int, *, stop: int | None = None) -> int:
    """Find the end of block of non-empty lines."""
    stop = min(stop, len(lines)) if stop is not None else len(lines)

    end = start
    while end < stop and lines[end].strip():
        end += 1
    return end


def property_block_end(lines: list[str], start: int, *, stop: int | None = None, separator: str = "=") -> int:
    """Find the end of a block of key-value pair properties."""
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
    """Read the properties in a block."""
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
    """Read a table of values."""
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
    """Read a basic table."""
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
    """Read a table of values."""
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
    """Read a saturation table."""
    for i, line in enumerate(section.lines):
        if line.strip().endswith("Affinity, kcal"):
            table_start = block_begin(section.lines, i + 1)
            return read_saturation_table_block(section, table_start)

    msg = "no saturation states found"
    raise ParserError(msg, section.filename, linenum=section.start + 1)


def read_problem_statement(section: Section[S]) -> ConditionsData:
    """Read the prolog."""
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
    Read an elemental composition table.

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
    """Read elemental compositions."""
    _, elements = read_elements_table(section)
    return {"elemental_composition": elements}


def read_numerical_composition(section: Section[S]) -> NumericalCompositionData:
    """Read numerical compositions."""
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
    """Read oxygen fugacity and aqueous properties from a section."""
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
    """Read sensible composition."""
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
    """Read redox properties, including pcH and pHCl."""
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
    """Read the pH and other redox properties on various scales."""
    _, redox_properties, pch, phcl = read_ph(section)
    return {"redox_properties": redox_properties, "pch": pch, "phcl": phcl}


def read_value_list(
    section: Section[S],
    start: int,
    rows: list[Value],
    stop: int | None = None,
) -> tuple[int, dict[str, float]]:
    """Read a list of values."""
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
    """Read an alkalinity block."""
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
    """Read HCO3-CO3-OH total alkalinity."""
    alkalinity = read_alkalinity(section)
    return {"hco3_co3_oh_alkalinity": alkalinity} if alkalinity is not None else {}


def read_extended_alkalinity(section: Section[S]) -> ExtendedAlkalinityData:
    """Read extended total alkalinity."""
    alkalinity = read_alkalinity(section)
    return {"extended_alkalinity": alkalinity} if alkalinity is not None else {}


def read_input_alkalinity(section: Section[S]) -> InputAlkalinityData:
    """Read input total alkalinity."""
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
    """Read electrical balance totals."""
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
    """Read aqueous species."""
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
    """Read mean ionic properties species."""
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
    """Read stoichiometric mean ionic properties."""
    return {"stoichiometric_mean_ionic_props": read_mean_ionic_props_table(section)}


def read_mean_ionic_properties(section: Section[S]) -> MeanIonicPropertiesData:
    """Read mean ionic properties."""
    return {"mean_ionic_props": read_mean_ionic_props_table(section)}


def read_redox_reactions(section: Section[S]) -> RedoxReactionsData:
    """Read readox reactions."""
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
    """Read reactions that are not fixed at equilibrium.."""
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
    """Read the saturation states of pure solids."""
    return {"pure_solid_saturation_states": read_saturation_table(section)}


def read_pure_liquid_saturations(section: Section[S]) -> PureLiquidSaturationStatesData:
    """Read the saturation states of pure liquids."""
    return {"pure_liquid_saturation_states": read_saturation_table(section)}


def read_solid_solution_saturations(section: Section[S]) -> SolidSolutionSaturationStatesData:
    """Read the saturation states of solid solutions."""
    return {"solid_solution_saturation_states": read_saturation_table(section)}


def read_ion_exchanger_saturations(section: Section[S]) -> GenericIonExchangerSaturationStatesData:
    """Read the saturation states of generic ion exchangers."""
    return {"generic_ion_exchanger_saturation_states": read_saturation_table(section)}


def read_solid_solution(section: Section[S]) -> SolidSolutionProductPhase:
    """Read a solid solution."""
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
    """Determine if a header is a solid solution phase."""
    return "---" in line and "no longer precipitating" not in line


def read_solid_solution_products(section: Section[S]) -> list[SolidSolutionProductPhase]:
    """Read saturation states of solid solutions."""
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
    """Read hypothetical solid solution saturation states."""
    return {"hypothetical_solid_solution_saturation_states": read_solid_solution_products(section)}


def read_fugacities(section: Section[S]) -> FugacityData:
    """Read the fugacities of gases."""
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
    """Split the sections."""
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
    """A single problem in an EQ3/6 output file."""

    steps: list[T | ReportedError]


class Output(msgspec.Struct, Generic[T], frozen=True, kw_only=True, omit_defaults=True):
    """A fully parsed EQ3/6 output."""

    problems: list[Problem[T]]


def _location(problem_num: int | None, step_num: int | None) -> str:
    """Format a location string from the problem number and step number."""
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
    """Parse a single step."""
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
    """Parse a single problem."""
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
    """Parse an output file."""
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


def parse_eq3(file: str | Path | io.TextIOBase | list[str], *, filename: str | Path | None = None) -> Output[Eq3Output]:
    """Parse an EQ3 output file."""
    return parse(file, EQ3_HEADERS, Eq3Output, filename=filename)


class Timepoint(msgspec.Struct, frozen=True, kw_only=True, omit_defaults=True):
    """A time point."""

    seconds: float
    minutes: float
    hours: float
    days: float
    years: float


class Eq6Conditions(msgspec.Struct, frozen=True, kw_only=True, omit_defaults=True):
    """Eq6 conditions."""

    xi: float
    log_xi: float
    temperature: float
    pressure: float
    time: Timepoint | None = None


class Reactant(msgspec.Struct, frozen=True, kw_only=True, omit_defaults=True):
    """A reactant."""

    name: str
    moles: float
    delta_moles: float
    mass: float
    delta_mass: float


class MorePreciseAqueousPhaseMasses(msgspec.Struct, frozen=True, kw_only=True, omit_defaults=True):
    """More precise aqueous phase masses."""

    solvent_mass: float
    solute_mass: float
    solution_mass: float


class AqueousSolutionChargeBalance(msgspec.Struct, frozen=True, kw_only=True, omit_defaults=True):
    """Aqueous solution charge balance."""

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
    """A simple solid phase, e.g. an end member or pure solid."""

    name: str
    log_moles: float
    moles: float
    mass: float
    volume: float


class SolidPhase(SimpleSolidPhase, frozen=True, kw_only=True, omit_defaults=True):
    """A solid phase."""

    end_members: list[SimpleSolidPhase] | None = None


class Eq6ConditionsData(TypedDict, closed=True, total=True):
    """Eq6 conditions data."""

    conditions: ReadOnly[Eq6Conditions]


class ReactantData(TypedDict, closed=True, total=True):
    """Reactant data."""

    reactants: ReadOnly[list[Reactant]]
    reactant_mass_remaining: ReadOnly[float]
    reactant_mass_destroyed: ReadOnly[float]


class Eq6SensibleCompositionData(TypedDict, closed=True, total=True):
    """Sensible composition data."""

    sensible_composition: ReadOnly[list[Element]]


class Eq6RedoxData(TypedDict, closed=True, total=True):
    """Redox data."""

    redox_properties: ReadOnly[list[RedoxProperties]]
    pch: ReadOnly[float | None]
    phcl: ReadOnly[float | None]
    oxygen_fugacity: ReadOnly[OxygenFugacity | None]
    aqueous_properties: ReadOnly[AqueousProperties]


class MorePreciseAqueousPhaseMassesData(TypedDict, closed=True, total=True):
    """More precise aqueous phase mass data."""

    more_precise_aqueous_phase_masses: ReadOnly[MorePreciseAqueousPhaseMasses]


class AqueousSolutionChargeBalanceData(TypedDict, closed=True, total=True):
    """Aqueous solution charge balance data."""

    aqueous_solution_charge_balance: ReadOnly[AqueousSolutionChargeBalance]


class SummaryOfSolidPhasesESData(TypedDict, closed=True, total=True):
    """Summary of solid phases (ES)."""

    summary_of_solid_phases_es: ReadOnly[list[SolidPhase]]
    solid_mass_balance: NotRequired[ReadOnly[SolidMassBalance]]


class SolidMassBalance(msgspec.Struct, frozen=True, kw_only=True, omit_defaults=True):
    """Solid mass balance."""

    mass_created: float
    mass_destroyed: float
    mass_change: float
    volume_created: float
    volume_destroyed: float
    volume_change: float


class SummaryOfSolidPhasesESPRSData(TypedDict, closed=True, total=True):
    """Summary of solid phases (ES + PRS)."""

    summary_of_solid_phases_es_prs: ReadOnly[list[SolidPhase]]
    solid_mass_balance: NotRequired[ReadOnly[SolidMassBalance]]


class GrandSummaryOfSolidPhasesData(TypedDict, closed=True, total=True):
    """Grand summary of solid phases."""

    grand_summary_of_solid_phases: ReadOnly[list[SolidPhase]]
    solid_mass_balance: NotRequired[ReadOnly[SolidMassBalance]]


class SolidSolutionProductPhaseData(TypedDict, closed=True, total=True):
    """Solid solution product phases."""

    solid_solution_product_phases: ReadOnly[list[SolidSolutionProductPhase]]


class Eq6Data(TypedDict, closed=True, total=False):
    """The raw data read while parsing Eq3 output."""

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


class Eq6Output(msgspec.Struct, frozen=True, kw_only=True, omit_defaults=True, tag=True):
    """The output of Eq3."""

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
    """Read the conditions from the step prefix."""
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
    """Read reactants data."""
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
    """Read sensible compositions."""
    _, elements = read_elements_table(section)
    return {"sensible_composition": elements}


def read_eq6_ph(section: Section[S]) -> Eq6RedoxData:
    """Read pH composition."""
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
    """Read more precise aqueous phase masses."""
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
    """Read aqueous solution charge balance."""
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
    return len(line) - len(line.lstrip())


def indented_block_begin(lines: list[str], start: int, *, stop: int | None = None) -> tuple[int, int]:
    """Find the start of block of non-empty lines."""
    stop = min(stop, len(lines)) if stop is not None else len(lines)

    begin = start
    while begin < stop and not lines[begin].strip():
        begin += 1

    return begin, _indent_size(lines[begin]) if begin < stop else 0


def indented_block_end(lines: list[str], start: int, indent: int, *, stop: int | None = None) -> int:
    """Find the end of block of non-empty lines."""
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
    """Read a table of values."""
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
    """Read solid mass balance."""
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
    """Read solid phases."""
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
    """Read summary of solid phases (ES)."""
    phases, mass_balance = read_solid_phases(section)
    if mass_balance is not None:
        return {
            "summary_of_solid_phases_es": phases,
            "solid_mass_balance": mass_balance,
        }

    return {"summary_of_solid_phases_es": phases}


def read_solid_phases_es_prs(section: Section[S]) -> SummaryOfSolidPhasesESPRSData:
    """Read summary of solid phases (ES, PRS)."""
    phases, mass_balance = read_solid_phases(section)
    if mass_balance is not None:
        return {
            "summary_of_solid_phases_es_prs": phases,
            "solid_mass_balance": mass_balance,
        }

    return {"summary_of_solid_phases_es_prs": phases}


def read_grand_summary(section: Section[S]) -> GrandSummaryOfSolidPhasesData:
    """Read grand summary of solid phases (ES + PRS + Reactants)."""
    phases, mass_balance = read_solid_phases(section)
    if mass_balance is not None:
        return {
            "grand_summary_of_solid_phases": phases,
            "solid_mass_balance": mass_balance,
        }

    return {"grand_summary_of_solid_phases": phases}


def read_solid_solution_product_phases(section: Section[S]) -> SolidSolutionProductPhaseData:
    """Read solid solution product phases."""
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


def parse_eq6(file: str | Path | io.TextIOBase | list[str], *, filename: str | Path | None = None) -> Output[Eq6Output]:
    """Parse an EQ6 output file."""
    return parse(file, EQ6_HEADERS, Eq6Output, filename=filename)
