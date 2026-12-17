"""Provide the section handlers shared by the EQ3 and EQ6 output parsers."""

from __future__ import annotations

from typing_extensions import ReadOnly, TypedDict

from eq36.outputs.exceptions import ParserError
from eq36.outputs.models import (
    Alkalinity,
    AqueousProperties,
    AqueousSpecies,
    Element,
    EndMemberSaturation,
    Fugacity,
    IonicProperty,
    OxygenFugacity,
    PhaseSaturation,
    RedoxProperties,
    RedoxReaction,
    SaturationState,
    SolidSolutionProductPhase,
    UnfixedReaction,
    VolumetricProperties,
)
from eq36.outputs.sections import CAPTURE_HEADER_PATTERN, Header, S, Section
from eq36.outputs.text import (
    NEG_INF_SENTINELS,
    Property,
    Table,
    Value,
    block_begin,
    block_end,
    field_as_float,
    inf_guard,
    read_basic_table,
    read_properties_block,
    read_table_block,
    read_value_list,
)


class ElementalCompositionData(TypedDict, closed=True, total=True):
    """The data read by `read_elemental_composition`."""

    elemental_composition: ReadOnly[list[Element]]


class NumericalCompositionData(TypedDict, closed=True, total=True):
    """The data read by `read_numerical_composition`."""

    numerical_composition: ReadOnly[list[Element]]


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


class FugacityData(TypedDict, closed=True, total=True):
    """The data read by `read_fugacities`."""

    fugacities: ReadOnly[list[Fugacity]]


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


OPTIONAL_REDOX_PROPS = [
    Property("pcH", "pcH"),
    Property("pHCl", "pHCl"),
]


def read_ph(section: Section[S]) -> tuple[int, list[RedoxProperties], float | None, float | None]:
    """
    Read the pH and redox properties on various pH scales from a section.

    If the section's header line contains `"Eh"`, the table provides the pH, Eh,
    pe- and Ah on each scale; otherwise it provides only the pH. The table is
    followed by the optional pcH and pHCl. A pe- that EQ3/6 reports as its
    sentinel for an undefined value is read as `None`.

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
            ph=ph if (ph := redox_props["pH"]) not in NEG_INF_SENTINELS else float("nan"),
            Eh=redox_props.get("Eh"),
            pe=pe if (pe := redox_props.get("pe-")) not in NEG_INF_SENTINELS else None,
            Ah=redox_props.get("Ah"),
        )
        for scale, redox_props in table
    ]
    return end_ph, redox_properties, props.get("pcH"), props.get("pHCl")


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


def read_aqueous_species(section: Section[S]) -> AqueousSpeciesData:
    """
    Read the "Distribution of Aqueous Solute Species" section.

    A log molality or log activity that EQ3/6 reports as the logarithm of zero
    is read as `-inf`.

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
                log_molality=inf_guard(props["log_molality"]),
                log_gamma=props["log_gamma"],
                log_activity=inf_guard(props["log_activity"]),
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
    species separated by a `/`, or `DEFAULT`. A pe- that EQ3/6 reports as its
    sentinel for an undefined value is read as `nan`, and a sentinel log fO2 is
    read as `-inf`.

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
        redox_reactions.append(
            RedoxReaction(
                couple=couple,
                Eh=props["Eh"],
                pe=pe if (pe := props["pe"]) not in NEG_INF_SENTINELS else float("nan"),
                Ah=props["Ah"],
                log_fo2=inf_guard(props["log_fo2"]),
            )
        )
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
    rows are its end members. A log Q/K, affinity or end member log activity
    that EQ3/6 reports as infinite is read as `inf` or `-inf`.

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
            log_qk=inf_guard(em.log_qk),
            affinity=inf_guard(em.affinity),
            saturation_state=em.saturation_state,
            x=(props := end_member_props[em.name])["x"],
            log_x=props["log_x"],
            log_lambda=props["log_lambda"],
            log_activity=inf_guard(props["log_activity"]),
        )
        for em in table[1:]
    ]

    return SolidSolutionProductPhase(
        name=section.header_text,
        model=model,
        log_qk=inf_guard(phase_sat.log_qk),
        affinity=inf_guard(phase_sat.affinity),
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


__all__ = [
    "read_aqueous_species",
    "read_elemental_composition",
    "read_elements_table",
    "read_extended_alkalinity",
    "read_fo2_and_aqueous_properties",
    "read_fugacities",
    "read_hco3_co3_oh_alkalinity",
    "read_input_alkalinity",
    "read_ion_exchanger_saturations",
    "read_mean_ionic_properties",
    "read_numerical_composition",
    "read_ph",
    "read_pure_liquid_saturations",
    "read_pure_solid_saturations",
    "read_redox_reactions",
    "read_solid_solution_products",
    "read_solid_solution_saturations",
    "read_stoichiometric_ionic_props",
    "read_unfixed_reactions",
]
