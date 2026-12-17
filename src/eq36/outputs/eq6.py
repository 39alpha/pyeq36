"""Provide a parser for EQ6 output files."""

from __future__ import annotations

import re
from typing import TYPE_CHECKING

from typing_extensions import NotRequired, ReadOnly, TypedDict

from eq36.outputs.common import (
    read_aqueous_species,
    read_elemental_composition,
    read_elements_table,
    read_extended_alkalinity,
    read_fo2_and_aqueous_properties,
    read_fugacities,
    read_hco3_co3_oh_alkalinity,
    read_input_alkalinity,
    read_ion_exchanger_saturations,
    read_mean_ionic_properties,
    read_numerical_composition,
    read_ph,
    read_pure_liquid_saturations,
    read_pure_solid_saturations,
    read_redox_reactions,
    read_solid_solution_products,
    read_solid_solution_saturations,
    read_stoichiometric_ionic_props,
    read_unfixed_reactions,
)
from eq36.outputs.exceptions import ParserError
from eq36.outputs.models import (
    Alkalinity,
    AqueousProperties,
    AqueousSolutionChargeBalance,
    AqueousSpecies,
    Element,
    Eq6Conditions,
    Eq6Step,
    Fugacity,
    IonicProperty,
    MorePreciseAqueousPhaseMasses,
    Output,
    OxygenFugacity,
    PhaseSaturation,
    Reactant,
    RedoxProperties,
    RedoxReaction,
    SimpleSolidPhase,
    SolidMassBalance,
    SolidPhase,
    SolidSolutionProductPhase,
    Timepoint,
    UnfixedReaction,
)
from eq36.outputs.parse import parse
from eq36.outputs.sections import Header, S, Section
from eq36.outputs.text import (
    Property,
    block_begin,
    indented_block_begin,
    inf_guard,
    read_basic_table,
    read_indented_table_block,
    read_properties_block,
    read_table_block,
)

if TYPE_CHECKING:
    import io
    from pathlib import Path


class Eq6ConditionsData(TypedDict, closed=True, total=True):
    """The data read from the prolog of an EQ6 step by `read_eq6_conditions`."""

    conditions: ReadOnly[Eq6Conditions]


class ReactantData(TypedDict, closed=True, total=True):
    """
    The data read by `read_reactants`.

    The masses are in grams and the overall affinity is in kcal. An overall
    affinity of `inf` indicates that EQ6 reported it as infinite.
    """

    reactants: ReadOnly[list[Reactant]]
    reactant_mass_remaining: ReadOnly[float]
    reactant_mass_destroyed: ReadOnly[float]
    overall_affinity: ReadOnly[float]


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
    overall_affinity: ReadOnly[float]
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

    The time point values must either all be present or all be absent. A log
    Xi that EQ6 reports as the logarithm of zero is read as `-inf`.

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
            log_xi=inf_guard(props["log_xi"]),
            temperature=props["temperature"],
            pressure=props["pressure"],
            time=time,
        ),
    }


REACTANT_MASS_CHANGE_PROPS = [
    Property("reactant_mass_remaining", "Mass remaining", ["g", "grams"]),
    Property("reactant_mass_destroyed", "Mass destroyed", ["g", "grams"]),
]

OVERALL_AFFINITY_PROPS = [
    Property("overall_affinity", "Affinity of the overall irreversible reaction", units=["kcal."]),
]


def read_reactant_details(
    section: Section[S],
    start: int,
    table_name: str,
    columns: list[str],
    reactants: dict[str, dict[str, float]],
) -> int:
    """
    Read a table of details of the reactants and merge them into the reactants.

    The table is the first block of non-blank lines at or after `start`, with
    one row per reactant. The values of each row are added to the entry of
    `reactants` with the same name, which is modified in place.

    @param section    The section to read
    @param start      The index of the line of the section at which to start searching for the table
    @param table_name The name of the table, used in error messages
    @param columns    The names of the columns of values
    @param reactants  The values read so far, keyed by reactant name

    @return The index of the line at which the table ends

    @throws ParserError if the table cannot be read (see `read_table_block`)
    @throws ParserError if a reactant in `reactants` is not in the table
    @throws ParserError if a reactant in the table is not in `reactants`
    """
    table_start = block_begin(section.lines, start)
    table_stop, details = read_table_block(section, table_start, columns)

    missing_reactants = sorted(set(reactants) - {r for r, _ in details})
    if missing_reactants:
        msg = f"failed to find {table_name} for reactants: {missing_reactants!r}"
        raise ParserError(msg, section.filename, linenum=section.start + table_start + 1)

    extra_reactants = sorted({r for r, _ in details} - set(reactants))
    if extra_reactants:
        msg = f"found reactants in {table_name} table that are missing from mass table: {extra_reactants!r}"
        raise ParserError(msg, section.filename, linenum=section.start + table_start + 1)

    for name, props in details:
        reactants[name].update(props)

    return table_stop


def read_reactants(section: Section[S]) -> ReactantData:
    """
    Read the "Reactant Summary" section.

    The table of reactants is followed by the mass of reactants remaining and
    destroyed, one or more tables of the details of each reactant, and the
    affinity of the overall irreversible reaction. The details depend on the
    kinetic mode of the run:

    - In reaction progress mode, a single table gives the affinity and relative
      rate of each reactant.
    - In reaction progress/time mode, one table gives the relative rate and the
      rates of each reactant, and a second gives the affinity and surface area.
      The table of rate constants that follows is skipped.

    The details are added to the reactants; those that are not reported are
    `None`. Affinities that EQ6 reports as infinite are `inf`. If there are no
    reactants, the masses and the overall affinity are taken to be zero.

    @param section The section to read

    @return The reactants in the order in which they appear, the mass (in
            grams) of reactants remaining and destroyed, and the affinity (in
            kcal) of the overall irreversible reaction

    @throws ParserError if the table cannot be read (see `read_basic_table`)
    @throws ParserError if the mass remaining or the mass destroyed is not found
    @throws ParserError if the masses cannot be read (see `read_properties_block`)
    @throws ParserError if the table of rates is not found after the masses
    @throws ParserError if a table of details cannot be read (see
                        `read_reactant_details`)
    @throws ParserError if the table of affinities and surface areas is not
                        found after the table of rates in reaction
                        progress/time mode
    @throws ParserError if the overall affinity is not found
    @throws ParserError if the overall affinity cannot be read (see
                        `read_properties_block`)
    """
    _, table_stop, table = read_basic_table(
        section,
        header_suffix="Delta mass, g",
        columns=["moles", "delta_moles", "mass", "delta_mass"],
        empty_sentinels=("None",),
    )

    if not table:
        return {
            "reactants": [],
            "reactant_mass_remaining": 0.0,
            "reactant_mass_destroyed": 0.0,
            "overall_affinity": 0.0,
        }

    mass_change_stop, mass_change_props = read_properties_block(section, table_stop + 1, REACTANT_MASS_CHANGE_PROPS)

    missing_props = sorted({prop.key for prop in REACTANT_MASS_CHANGE_PROPS} - set(mass_change_props))
    if missing_props:
        msg = f"failed to find mass change properties: {missing_props!r}"
        raise ParserError(msg, section.filename, linenum=section.start + table_stop + 1)

    header_line = section.lines[mass_change_stop].strip() if mass_change_stop < len(section.lines) else None
    if header_line is None or not header_line.endswith("Rate"):
        msg = "failed to find reactant rates table"
        raise ParserError(msg, section.filename, linenum=section.start + mass_change_stop + 1)

    reactants: dict[str, dict[str, float]] = dict(table)
    if header_line.endswith("Rel. Rate"):
        table_stop = read_reactant_details(
            section,
            mass_change_stop + 2,
            "rates",
            ["affinity", "relative_rate"],
            reactants,
        )
    else:
        table_stop = read_reactant_details(
            section,
            mass_change_stop + 2,
            "rates",
            ["relative_rate", "rate_mol_per_s", "rate_mol_per_s_cm2"],
            reactants,
        )

        table_start = block_begin(section.lines, table_stop + 1)
        header_line = section.lines[table_start].strip() if table_start < len(section.lines) else None
        if header_line is None or not (header_line.startswith("Reactant") and header_line.endswith("Surface Area")):
            msg = "failed to find reactant affinities table"
            raise ParserError(msg, section.filename, linenum=section.start + table_start + 1)

        table_stop = read_reactant_details(
            section,
            table_start + 2,
            "affinities",
            ["affinity", "surface_area"],
            reactants,
        )

    while table_stop < len(section.lines) and not section.lines[table_stop].strip().startswith("Affinity of"):
        table_stop += 1

    _, affinity_props = read_properties_block(section, table_stop, OVERALL_AFFINITY_PROPS)

    if not affinity_props:
        msg = "failed to find overall affinity"
        raise ParserError(msg, section.filename, linenum=section.start + table_stop + 1)

    return {
        "reactants": [
            Reactant(
                name=name,
                moles=props["moles"],
                delta_moles=props["delta_moles"],
                mass=props["mass"],
                delta_mass=props["delta_mass"],
                affinity=inf_guard(props["affinity"]),
                relative_rate=props["relative_rate"],
                rate_mol_per_s=props.get("rate_mol_per_s"),
                rate_mol_per_s_cm2=props.get("rate_mol_per_s_cm2"),
                surface_area=props.get("surface_area"),
            )
            for name, props in reactants.items()
        ],
        "reactant_mass_remaining": mass_change_props["reactant_mass_remaining"],
        "reactant_mass_destroyed": mass_change_props["reactant_mass_destroyed"],
        "overall_affinity": inf_guard(affinity_props["overall_affinity"]),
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
    @throws ParserError if the overall affinity cannot be read (see
                        `read_properties_block`)

    @note If the overall affinity is not found, an `IndexError` is raised
          rather than a `ParserError`.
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
    followed by the solid mass balance (see `read_solid_mass_balance`). A log
    moles that EQ6 reports as the logarithm of zero is read as `-inf`.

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
            end_members = [
                *(end_members or []),
                *(
                    SimpleSolidPhase(
                        name=name,
                        log_moles=inf_guard(props["log_moles"]),
                        moles=props["moles"],
                        mass=props["mass"],
                        volume=props["volume"],
                    )
                    for name, props in phase_data
                ),
            ]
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
            log_moles=inf_guard(props["log_moles"]),
            moles=props["moles"],
            mass=props["mass"],
            volume=props["volume"],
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


__all__ = ["parse_eq6"]
