"""Provide the types that hold the results of parsing EQ3 and EQ6 output files."""

from __future__ import annotations

from enum import Enum
from typing import Generic

from msgspec import Struct
from typing_extensions import TypeVar

T = TypeVar("T", bound=Struct)


class ReferenceCurve(Struct, frozen=True, kw_only=True, omit_defaults=True):
    """
    The data file's reference curve pressure, and the system's deviation from it.

    The `pressure` is the reference curve pressure (in bars) at the system's
    temperature, and `pressure_difference` is the system's pressure less the
    reference curve pressure (in bars).
    """

    pressure: float
    pressure_difference: float


class Conditions(Struct, frozen=True, kw_only=True, omit_defaults=True):
    """
    The physical conditions of an EQ3 problem.

    The `temperature` is in degrees Celsius and the `pressure` is in bars. The
    `reference_curve` is only provided if the output reports the data file's
    reference curve pressure.
    """

    temperature: float
    pressure: float
    reference_curve: ReferenceCurve | None = None


class Element(Struct, frozen=True, kw_only=True, omit_defaults=True):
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


class OxygenFugacity(Struct, frozen=True, kw_only=True, omit_defaults=True):
    """The oxygen fugacity (in bars) of the aqueous solution and its base-10 logarithm."""

    fo2: float
    log_fo2: float


class VolumetricProperties(Struct, frozen=True, kw_only=True, omit_defaults=True):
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


class AqueousProperties(Struct, frozen=True, kw_only=True, omit_defaults=True):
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


class RedoxProperties(Struct, frozen=True, kw_only=True, omit_defaults=True):
    """
    The pH and, if reported, other redox properties of the solution on a given pH scale.

    The `Eh` is in volts and the `Ah` in kcal; `Eh`, `pe` and `Ah` are `None` if
    they are not reported, because the redox state is not defined. On a scale
    that EQ3/6 cannot compute, such as the NBS scale when no Cl- is present,
    the `pe` is `None` and the other values are `nan`.
    """

    scale: str
    ph: float
    Eh: float | None = None
    pe: float | None = None
    Ah: float | None = None


class Alkalinity(Struct, frozen=True, kw_only=True, omit_defaults=True):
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


class ElectricalBalanceTotals(Struct, frozen=True, kw_only=True, omit_defaults=True):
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


class AqueousSpecies(Struct, frozen=True, kw_only=True, omit_defaults=True):
    """
    The concentration and activity of an aqueous species.

    The `log_molality` and `log_activity` are `-inf` if EQ3/6 reports them as
    the logarithm of zero, as for the `O2(g)` pseudo-species.
    """

    name: str
    molality: float
    log_molality: float
    log_gamma: float
    log_activity: float


class IonicProperty(Struct, frozen=True, kw_only=True, omit_defaults=True):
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


class RedoxReaction(Struct, frozen=True, kw_only=True, omit_defaults=True):
    """
    The redox state of the aqueous solution as implied by a redox couple.

    The `couple` is either the pair of species as named in the output, or
    `"DEFAULT"` for the default redox constraint. The `Eh` is in volts and the
    `Ah` in kcal. If the redox state is not defined, all of the values are
    `nan`.
    """

    couple: str | tuple[str, str]
    Eh: float
    pe: float
    log_fo2: float
    Ah: float


class UnfixedReaction(Struct, frozen=True, kw_only=True, omit_defaults=True):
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


class PhaseSaturation(Struct, frozen=True, kw_only=True, omit_defaults=True):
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
    `log_lambda` is the base-10 logarithm of its activity coefficient. The
    `log_qk` and `affinity` are `-inf` if EQ3/6 reports them as negatively
    infinite, as for an end member whose log K is unknown, and the
    `log_activity` is `-inf` if EQ3/6 reports it as the logarithm of zero.
    """

    x: float
    log_x: float
    log_lambda: float
    log_activity: float


class SolidSolutionProductPhase(PhaseSaturation, frozen=True, kw_only=True, omit_defaults=True):
    """
    The saturation state and composition of a solid solution.

    The `model` is the solid solution model as named in the output, e.g.
    `"Ideal solution"`. The `log_qk` and `affinity` are `-inf` if EQ3/6 reports
    them as negatively infinite, as when the solid solution's composition is
    unknown.
    """

    model: str
    end_members: list[EndMemberSaturation]


class Fugacity(Struct, frozen=True, kw_only=True, omit_defaults=True):
    """The fugacity of a gas species (in bars) and its base-10 logarithm."""

    name: str
    fugacity: float
    log_fugacity: float


class Timepoint(Struct, frozen=True, kw_only=True, omit_defaults=True):
    """A point in time, expressed in various units."""

    seconds: float
    minutes: float
    hours: float
    days: float
    years: float


class Eq6Conditions(Struct, frozen=True, kw_only=True, omit_defaults=True):
    """
    The physical conditions of an EQ6 step.

    The `xi` is the reaction progress (in moles), the `temperature` is in degrees
    Celsius and the `pressure` is in bars. The `log_xi` is `-inf` when `xi` is
    zero, as at the start of a run. The `time` is only provided if the output
    reports it.
    """

    xi: float
    log_xi: float
    temperature: float
    pressure: float
    time: Timepoint | None = None


class Reactant(Struct, frozen=True, kw_only=True, omit_defaults=True):
    """
    The amount of a reactant remaining, its change since the start of the run, and its affinity and rates.

    The `moles` and `delta_moles` are in moles, and the `mass` and `delta_mass`
    in grams. The `affinity` is in kcal/mol, and is `inf` if EQ6 reports it as
    infinite, as for a reactant without thermodynamic data. The
    `relative_rate` is in moles per mole of reaction progress. Affinities and
    rates are positive in the forward direction (destruction) and negative in
    the reverse direction (formation).

    The `rate_mol_per_s` (in mol/s), the `rate_mol_per_s_cm2` (in mol/s/cm2)
    and the `surface_area` (in cm2) are only reported in reaction
    progress/time mode, and are `None` otherwise.
    """

    name: str
    moles: float
    delta_moles: float
    mass: float
    delta_mass: float
    affinity: float
    relative_rate: float
    rate_mol_per_s: float | None = None
    rate_mol_per_s_cm2: float | None = None
    surface_area: float | None = None


class MorePreciseAqueousPhaseMasses(Struct, frozen=True, kw_only=True, omit_defaults=True):
    """The masses (in grams) of the aqueous solution's components, reported to more significant figures."""

    solvent_mass: float
    solute_mass: float
    solution_mass: float


class AqueousSolutionChargeBalance(Struct, frozen=True, kw_only=True, omit_defaults=True):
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


class SimpleSolidPhase(Struct, frozen=True, kw_only=True, omit_defaults=True):
    """
    A simple solid phase, such as an end member or pure solid.

    The `mass` is in grams and the `volume` in cubic centimeters. The
    `log_moles` is `-inf` if EQ6 reports it as the logarithm of zero.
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


class SolidMassBalance(Struct, frozen=True, kw_only=True, omit_defaults=True):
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


class ReportedError(Struct, frozen=True, kw_only=True, omit_defaults=True, tag=True):
    """
    An error reported by EQ3/6 in its output, in lieu of a step's results.

    The `linenum` is the line number of the error message in the file named
    `filename`, if any.
    """

    msg: str
    filename: str | None
    linenum: int


class Eq3Step(Struct, frozen=True, kw_only=True, omit_defaults=True, tag=True):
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


class Eq6Step(Struct, frozen=True, kw_only=True, omit_defaults=True, tag=True):
    """
    The state of the system at a given reaction progress, computed in a single EQ6 step.

    Fields that default to `None` correspond to sections of the output that are
    optional, e.g. because they depend on the run options.
    """

    conditions: Eq6Conditions
    reactants: list[Reactant] | None = None
    reactant_mass_remaining: float | None = None
    reactant_mass_destroyed: float | None = None
    overall_affinity: float | None = None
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


class Problem(Struct, Generic[T], frozen=True, kw_only=True, omit_defaults=True):
    """
    A single problem in an EQ3/6 output file.

    Each step is either the results of the step or an error reported by EQ3/6.
    """

    steps: list[T | ReportedError]


class Output(Struct, Generic[T], frozen=True, kw_only=True, omit_defaults=True):
    """A fully parsed EQ3/6 output file, consisting of one or more problems."""

    problems: list[Problem[T]]


__all__ = [
    "Alkalinity",
    "AqueousProperties",
    "AqueousSolutionChargeBalance",
    "AqueousSpecies",
    "Conditions",
    "ElectricalBalanceTotals",
    "Element",
    "EndMemberSaturation",
    "Eq3Step",
    "Eq6Conditions",
    "Eq6Step",
    "Fugacity",
    "IonicProperty",
    "MorePreciseAqueousPhaseMasses",
    "Output",
    "OxygenFugacity",
    "PhaseSaturation",
    "Problem",
    "Reactant",
    "RedoxProperties",
    "RedoxReaction",
    "ReferenceCurve",
    "ReportedError",
    "SaturationState",
    "SimpleSolidPhase",
    "SolidMassBalance",
    "SolidPhase",
    "SolidSolutionProductPhase",
    "Timepoint",
    "UnfixedReaction",
    "VolumetricProperties",
]
