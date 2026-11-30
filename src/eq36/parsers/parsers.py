"""Provide a parsers for the EQ3 and EQ6 output files."""

from __future__ import annotations

import io
import re
from dataclasses import dataclass, replace
from enum import Enum
from pathlib import Path
from typing import TYPE_CHECKING, TypeAlias

import msgspec
from typing_extensions import TypedDict

from eq36.parsers.exceptions import ParserError
from eq36.parsers.utils import FORTRAN_FLOAT_RE, NUMERIC_FALLBACK_RE

if TYPE_CHECKING:
    from collections.abc import Callable

CAPTURE_HEADER_PATTERN = re.compile(r"^\s*---\s*(.+)\s*---\s*$")
SEPARATOR_PATTERN = re.compile(r"^(\s-)+$")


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


@dataclass(frozen=True, slots=True, kw_only=True)
class Header:
    """A known header."""

    pattern: str | re.Pattern[str] | list[str] | list[re.Pattern[str]]
    is_container: bool = False
    handler: Callable[[Section], Eq3Data] | None = None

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
class Section:
    """A raw section from the file."""

    ## The section header
    header: Header
    ## The line number of the file at which the section starts, i.e. the line number of the section header
    start: int
    ## The newline terminated lines of the section
    lines: list[str]
    ## The captured header pattern
    header_text: str
    ## The filename of the file from which the section was read
    filename: str | Path | None

    def parse(self) -> Eq3Data | None:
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


class Element(msgspec.Struct, frozen=True, kw_only=True, omit_defaults=True):
    """An element."""

    name: str
    mass_fraction: float
    molality: float
    concentration: float | None = None
    molarity: float | None = None


class RedoxProperties(msgspec.Struct, frozen=True, kw_only=True, omit_defaults=True):
    """A set of redox properties on a given pH scale."""

    scale: str
    ph: float
    Eh: float | None = None
    pe: float | None = None
    Ah: float | None = None


class ReferenceCurve(msgspec.Struct, frozen=True, kw_only=True, omit_defaults=True):
    """Reference curve pressure."""

    pressure: float
    pressure_difference: float


class Conditions(msgspec.Struct, frozen=True, kw_only=True, omit_defaults=True):
    """Physical conditions."""

    temperature: float
    pressure: float
    reference_curve: ReferenceCurve | None = None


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


class PureSolidSaturation(msgspec.Struct, frozen=True, kw_only=True, omit_defaults=True):
    """A pure solid."""

    name: str
    log_qk: float
    affinity: float
    saturation_state: SaturationState


class PureLiquidSaturation(msgspec.Struct, frozen=True, kw_only=True, omit_defaults=True):
    """A pure liquid."""

    name: str
    log_qk: float
    affinity: float
    saturation_state: SaturationState


class IonExchangerSaturation(msgspec.Struct, frozen=True, kw_only=True, omit_defaults=True):
    """A pure liquid."""

    name: str
    log_qk: float
    affinity: float
    saturation_state: SaturationState


class EndMemberSaturation(msgspec.Struct, frozen=True, kw_only=True, omit_defaults=True):
    """An End Member."""

    name: str
    x: float
    log_x: float
    log_lambda: float
    log_activity: float
    log_qk: float
    affinity: float
    saturation_state: SaturationState


class SolidSolutionSaturation(msgspec.Struct, frozen=True, kw_only=True, omit_defaults=True):
    """A solid solution."""

    name: str
    model: str
    log_qk: float
    affinity: float
    end_members: list[EndMemberSaturation]
    saturation_state: SaturationState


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


class Eq3Data(TypedDict, closed=True, total=False):
    """The raw data read while parsing Eq3 output."""

    conditions: Conditions
    elemental_composition: list[Element]
    numerical_composition: list[Element]
    sensible_composition: list[Element]
    oxygen_fugacity: OxygenFugacity | None
    aqueous_properties: AqueousProperties
    redox_properties: list[RedoxProperties]
    pch: float | None
    phcl: float | None
    hco3_co3_oh_alkalinity: Alkalinity
    extended_alkalinity: Alkalinity
    input_alkalinity: Alkalinity
    electrical_balance_totals: ElectricalBalanceTotals
    aqueous_species: list[AqueousSpecies]
    stoichiometric_mean_ionic_props: list[IonicProperty]
    mean_ionic_props: list[IonicProperty]
    redox_reactions: list[RedoxReaction]
    unfixed_reactions: list[UnfixedReaction]
    pure_solids_saturation_states: list[PureSolidSaturation]
    pure_liquids_saturation_states: list[PureLiquidSaturation]
    generic_ion_exchanger_saturation_states: list[IonExchangerSaturation]
    hypothetical_solid_solution_saturation_states: list[SolidSolutionSaturation]
    fugacities: list[Fugacity]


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
    pure_solids_saturation_states: list[PureSolidSaturation] | None = None
    pure_liquids_saturation_states: list[PureLiquidSaturation] | None = None
    generic_ion_exchanger_saturation_states: list[IonExchangerSaturation] | None = None
    hypothetical_solid_solution_saturation_states: list[SolidSolutionSaturation] | None = None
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
    section: Section,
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
    section: Section,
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
        return start, table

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
    section: Section,
    *,
    header_suffix: str,
    columns: list[str],
    empty_sentinels: tuple[str, ...] = (),
) -> tuple[int, Table]:
    """Read a basic table."""
    for i, line in enumerate(section.lines):
        if line.strip().endswith(header_suffix):
            table_start = block_begin(section.lines, i + 1)
            _, table = read_table_block(section, table_start, columns, empty_sentinels=empty_sentinels)
            return table_start, table

    msg = "no table entries found"
    raise ParserError(msg, section.filename, linenum=section.start + 1)


SaturationTable: TypeAlias = list[tuple[str, dict[str, float], SaturationState]]


def read_saturation_table_block(
    section: Section,
    start: int,
    column_names: list[str],
    *,
    stop: int | None = None,
    empty_sentinels: tuple[str, ...] = ("None", "Phases with affinities"),
) -> SaturationTable:
    """Read a table of values."""
    table: SaturationTable = []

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

        name, *columns = line.rsplit(maxsplit=len(column_names))
        if len(columns) != len(column_names):
            msg = f"expected {len(column_names)} columns, got {len(columns)}"
            raise ParserError(msg, section.filename, linenum=section.start + i + 1)

        try:
            props = dict(zip(column_names, map(float, columns)))  # noqa: B905
        except ValueError:
            linenum = section.start + i + 1
            props = dict(zip(column_names, [field_as_float(c, section.filename, linenum) for c in columns]))  # noqa: B905

        table.append((name, props, state))

    return table


def read_saturation_table(section: Section) -> SaturationTable:
    """Read a saturation table."""
    for i, line in enumerate(section.lines):
        if line.strip().endswith("Affinity, kcal"):
            table_start = block_begin(section.lines, i + 1)
            return read_saturation_table_block(section, table_start, ["log_qk", "affinity"])

    msg = "no saturation states found"
    raise ParserError(msg, section.filename, linenum=section.start + 1)


def read_problem_statement(section: Section) -> Eq3Data:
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
    section: Section, *, start: int | None = None, stop: int | None = None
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


def read_elemental_composition(section: Section) -> Eq3Data:
    """Read elemental compositions."""
    _, elements = read_elements_table(section)
    return {"elemental_composition": elements}


def read_numerical_composition(section: Section) -> Eq3Data:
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


def read_sensible_composition(section: Section) -> Eq3Data:
    """Read sensible composition."""
    end_elements, elements = read_elements_table(section)

    oxygen: dict[str, float] = {}
    aqueous_volume_props: dict[str, float] = {}
    end_oxygen = None
    oxygen_fugacity = None

    for start in range(end_elements, len(section.lines)):
        line = section.lines[start].strip()
        if line.startswith("Oxygen fugacity"):
            if line.endswith("is not defined."):
                end_oxygen = start + 1
            else:
                end_oxygen, oxygen = read_properties_block(section, start, OXYGEN_PROPS, stop=start + 2)
                missing_oxygen_props = sorted({prop.key for prop in OXYGEN_PROPS} - set(oxygen))
                if missing_oxygen_props:
                    msg = f"failed to find oxygen properties: {missing_oxygen_props!r}"
                    raise ParserError(msg, section.filename, linenum=section.start + start + 1)
                oxygen_fugacity = OxygenFugacity(**oxygen)

            _, aqueous_volume_props = read_properties_block(section, end_oxygen, AQUEOUS_PROPS + VOLUMETRIC_PROPS)
            break

    if end_oxygen is None:
        msg = "section does not contain any aqueous solution properties"
        raise ParserError(msg, section.filename, linenum=section.start + end_elements + 1)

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

    return {
        "sensible_composition": elements,
        "oxygen_fugacity": oxygen_fugacity,
        "aqueous_properties": AqueousProperties(
            **aqueous,
            volumetric_properties=volume,
        ),
    }


OPTIONAL_REDOX_PROPS = [
    Property("pcH", "pcH"),
    Property("pHCl", "pHCl"),
]


def read_ph(section: Section) -> Eq3Data:
    """Read the pH and other redox properties on various scales."""
    table: Table = []
    props: dict[str, float] = {}

    table_keys = ["pH", "Eh", "pe-", "Ah"] if "Eh" in section.lines[0] else ["pH"]

    for start in range(len(section.lines)):
        line = section.lines[start].strip()
        if line.endswith(("Ah, kcal", "pH")):
            table_start = block_begin(section.lines, start + 1)
            stop, table = read_table_block(section, table_start, table_keys)
            _, props = read_properties_block(section, stop, OPTIONAL_REDOX_PROPS)
            break
    else:
        msg = "no redox properties found"
        raise ParserError(msg, section.filename, linenum=section.start + 1)

    return {
        "redox_properties": [
            RedoxProperties(
                scale=scale,
                ph=redox_props["pH"],
                Eh=redox_props.get("Eh"),
                pe=redox_props.get("pe-"),
                Ah=redox_props.get("Ah"),
            )
            for scale, redox_props in table
        ],
        "pch": props.get("pcH"),
        "phcl": props.get("pHCl"),
    }


def read_value_list(
    section: Section,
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


def read_alkalinity(section: Section) -> Alkalinity | None:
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


def read_hco3_co3_oh_alkalinity(section: Section) -> Eq3Data:
    """Read HCO3-CO3-OH total alkalinity."""
    alkalinity = read_alkalinity(section)
    return {"hco3_co3_oh_alkalinity": alkalinity} if alkalinity is not None else {}


def read_extended_alkalinity(section: Section) -> Eq3Data:
    """Read extended total alkalinity."""
    alkalinity = read_alkalinity(section)
    return {"extended_alkalinity": alkalinity} if alkalinity is not None else {}


def read_input_alkalinity(section: Section) -> Eq3Data:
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


def read_electrical_balance_totals(section: Section) -> Eq3Data:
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


def read_aqueous_species(section: Section) -> Eq3Data:
    """Read aqueous species."""
    _, table = read_basic_table(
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


def read_mean_ionic_props_table(section: Section) -> list[IonicProperty]:
    """Read mean ionic properties species."""
    table_start, table = read_basic_table(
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


def read_stoichiometric_ionic_props(section: Section) -> Eq3Data:
    """Read stoichiometric mean ionic properties."""
    return {"stoichiometric_mean_ionic_props": read_mean_ionic_props_table(section)}


def read_mean_ionic_properties(section: Section) -> Eq3Data:
    """Read mean ionic properties."""
    return {"mean_ionic_props": read_mean_ionic_props_table(section)}


def read_redox_reactions(section: Section) -> Eq3Data:
    """Read readox reactions."""
    table_start, table = read_basic_table(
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


def read_unfixed_reactions(section: Section) -> Eq3Data:
    """Read reactions that are not fixed at equilibrium.."""
    table_start, table = read_basic_table(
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


def read_pure_solids_saturations(section: Section) -> Eq3Data:
    """Read the saturation states of pure solids."""
    table = read_saturation_table(section)

    solids: list[PureSolidSaturation] = []
    for name, props, state in table:
        solids.append(PureSolidSaturation(name=name, saturation_state=state, **props))
    return {"pure_solids_saturation_states": solids}


def read_pure_liquids(section: Section) -> Eq3Data:
    """Read the saturation states of pure liquids."""
    table = read_saturation_table(section)

    liquids: list[PureLiquidSaturation] = []
    for name, props, state in table:
        liquids.append(PureLiquidSaturation(name=name, saturation_state=state, **props))
    return {"pure_liquids_saturation_states": liquids}


def read_ion_exchanger_saturations(section: Section) -> Eq3Data:
    """Read the saturation states of generic ion exchangers."""
    table = read_saturation_table(section)

    ion_exchangers: list[IonExchangerSaturation] = []
    for name, props, state in table:
        ion_exchangers.append(IonExchangerSaturation(name=name, saturation_state=state, **props))
    return {"generic_ion_exchanger_saturation_states": ion_exchangers}


def read_solid_solution(section: Section) -> SolidSolutionSaturation:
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
            table = read_saturation_table_block(section, table_start, ["log_qk", "affinity"])
            break
    else:
        msg = "no saturation states found"
        raise ParserError(msg, section.filename, linenum=section.start + 1)

    _, sat_props, sat = table[0]

    end_members = dict(components)
    for em_name, em_sat_props, _ in table[1:]:
        end_members.setdefault(em_name, {}).update(em_sat_props)
    end_member_sat = {name: sat for name, _, sat in table[1:]}

    return SolidSolutionSaturation(
        name=section.header_text,
        model=model,
        log_qk=sat_props["log_qk"],
        affinity=sat_props["affinity"],
        saturation_state=sat,
        end_members=[
            EndMemberSaturation(
                name=em_name,
                x=props["x"],
                log_x=props["log_x"],
                log_lambda=props["log_lambda"],
                log_activity=props["log_activity"],
                log_qk=props["log_qk"],
                affinity=props["affinity"],
                saturation_state=end_member_sat[em_name],
            )
            for em_name, props in end_members.items()
        ],
    )


def read_solid_solution_saturations(section: Section) -> Eq3Data:
    """Read saturation states of solid solutions."""
    start = block_begin(section.lines, 1)
    if start >= len(section.lines):
        msg = "no solid solutions found"
        raise ParserError(msg, section.filename, linenum=section.start + 1)

    if section.lines[start].strip() == "None":
        return {"hypothetical_solid_solution_saturation_states": []}

    matches = [
        (i, m[1].strip())
        for i in range(start, len(section.lines))
        if (m := CAPTURE_HEADER_PATTERN.match(section.lines[i]) if "---" in section.lines[i] else None)
    ]

    if not matches:
        return {"hypothetical_solid_solution_saturation_states": []}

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

    return {"hypothetical_solid_solution_saturation_states": [read_solid_solution(s) for s in subsections]}


def read_fugacities(section: Section) -> Eq3Data:
    """Read the fugacities of gases."""
    _, table = read_basic_table(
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
    headers: list[Header],
    *,
    start: int = 0,
    filename: str | Path | None = None,
) -> list[Section] | ReportedError:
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

    sections: list[Section] = []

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


HEADERS = [
    Header(pattern="_problem_statement_", is_container=True, handler=read_problem_statement),
    Header(pattern="Elemental Composition of the Aqueous Solution", handler=read_elemental_composition),
    Header(pattern="Numerical Composition of the Aqueous Solution", handler=read_numerical_composition),
    Header(pattern="Sensible Composition of the Aqueous Solution", handler=read_sensible_composition),
    Header(pattern=["The pH, Eh, pe-, and Ah on various pH scales", "The pH on various pH scales"], handler=read_ph),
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
    Header(pattern="Saturation States of Pure Solids", handler=read_pure_solids_saturations),
    Header(pattern="Saturation States of Pure Liquids", handler=read_pure_liquids),
    Header(pattern="Saturation States of Solid Solutions"),
    Header(pattern="Saturation States of Generic Ion Exchangers", handler=read_ion_exchanger_saturations),
    Header(pattern="Summary of Saturated and Supersaturated Phases"),
    Header(pattern="Saturation States of Input Solid Solutions", is_container=True),
    Header(
        pattern="Saturation States of Hypothetical Solid Solutions",
        is_container=True,
        handler=read_solid_solution_saturations,
    ),
    Header(pattern="Saturation States of Input Generic Ion Exchangers"),
    Header(pattern="Generic Ion Exchangers", is_container=True),
    Header(pattern="Fugacities", handler=read_fugacities),
    Header(pattern="_problem_summary_"),
]


OutputType: TypeAlias = Eq3Data


def parse_problem(
    problem: FileChunk,
    headers: list[Header],
    output_type: type[OutputType],
) -> OutputType | ReportedError:
    """Parse a single problem."""
    sections = split_sections(problem.lines, headers, start=problem.start, filename=problem.filename)
    if isinstance(sections, ReportedError):
        return sections

    output: output_type = {}
    for section in sections:
        try:
            parsed_section = section.parse()
        except ParserError:
            raise
        except (IndexError, ValueError) as err:
            msg = f"failed to parse section {section.header.key!s}"
            raise ParserError(msg, problem.filename, linenum=section.start + 1) from err

        if parsed_section:
            output.update(parsed_section)

    return output


def parse(
    file: str | Path | io.TextIOBase | list[str],
    headers: list[Header],
    output_type: type[OutputType],
    *,
    filename: str | Path | None = None,
) -> list[OutputType | ReportedError]:
    """Parse an output file based on the headers provided."""
    try:
        if isinstance(file, (str, Path)):
            with Path(file).open("r") as handle:
                return parse(handle, headers, output_type, filename=filename if filename is not None else file)
        if isinstance(file, io.TextIOBase):
            return parse(file.readlines(), headers, output_type, filename=filename)
    except FileNotFoundError as e:
        filename = file if isinstance(file, (str, Path)) else filename
        msg = "failed to open 3o file"
        raise ParserError(msg, filename) from e

    matches = [i for i in range(len(file)) if file[i].startswith(" Reading problem")]
    if not matches:
        return [parse_problem(FileChunk(0, file, filename), headers, output_type)]

    ends = [*matches[1:], len(file)]

    problems = [FileChunk(i, file[i:j], filename) for i, j in zip(matches, ends, strict=True)]
    return [parse_problem(problem, headers, output_type) for problem in problems]


def parse_eq3(
    file: str | Path | io.TextIOBase | list[str],
    *,
    filename: str | Path | None = None,
) -> list[Eq3Output | ReportedError]:
    """Parse an EQ3 output file."""
    if filename is None and isinstance(file, (str, Path)):
        filename = file

    parsed = parse(file, HEADERS, Eq3Data, filename=filename)

    results: list[Eq3Output | ReportedError] = []
    problem_num = 1
    try:
        for problem in parsed:
            results.append(problem if isinstance(problem, ReportedError) else msgspec.convert(problem, Eq3Output))
            problem_num += 1
    except msgspec.ValidationError as err:
        msg = f"parser produced invalid data while parsing problem {problem_num}"
        raise ParserError(msg, filename=filename) from err
    return results
