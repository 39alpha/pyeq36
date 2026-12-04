"""Provide a parser for EQ3 output files."""

from __future__ import annotations

import re
from typing import TYPE_CHECKING

from typing_extensions import ReadOnly, TypedDict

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
    AqueousSpecies,
    Conditions,
    ElectricalBalanceTotals,
    Element,
    Eq3Step,
    Fugacity,
    IonicProperty,
    Output,
    OxygenFugacity,
    PhaseSaturation,
    RedoxProperties,
    RedoxReaction,
    ReferenceCurve,
    SolidSolutionProductPhase,
    UnfixedReaction,
)
from eq36.outputs.parse import parse
from eq36.outputs.sections import Header, S, Section
from eq36.outputs.text import Property, read_properties_block

if TYPE_CHECKING:
    import io
    from pathlib import Path


class ConditionsData(TypedDict, closed=True, total=True):
    """The data read from the prolog of an EQ3 problem by `read_problem_statement`."""

    conditions: ReadOnly[Conditions]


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


class ElectricalBalanceData(TypedDict, closed=True, total=True):
    """The data read by `read_electrical_balance_totals`."""

    electrical_balance_totals: ReadOnly[ElectricalBalanceTotals]


class HypotheticalSolidSolutionSaturationStatesData(TypedDict, closed=True, total=True):
    """The data read by `read_hypothetical_solid_solution_saturations`."""

    hypothetical_solid_solution_saturation_states: ReadOnly[list[SolidSolutionProductPhase]]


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


def read_hypothetical_solid_solution_saturations(section: Section[S]) -> HypotheticalSolidSolutionSaturationStatesData:
    """
    Read the "Saturation States of Hypothetical Solid Solutions" section.

    @param section The section to read

    @return The saturation states and compositions of the hypothetical solid solutions

    @throws ParserError if the solid solutions cannot be read (see `read_solid_solution_products`)
    """
    return {"hypothetical_solid_solution_saturation_states": read_solid_solution_products(section)}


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


__all__ = ["parse_eq3"]
