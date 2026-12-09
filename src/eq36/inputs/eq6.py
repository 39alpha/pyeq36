"""
EQ6 input problems.

An EQ6 problem is in two halves. The top half, which this module models, sets
up the run: the temperature and pressure, the reactants and their rate laws,
the run parameters, the print and plot intervals, the option switches, the
mineral subset suppressions, the fixed fugacities and the numerical parameters.
The bottom half describes the starting system, which EQ3NR writes to its
PICKUP file, as does EQ6 for the system at the end of its run; it is held as
raw text, `eq36.outputs.pickup.RawBottomHalf`.
"""

from __future__ import annotations

from typing import TypeAlias

from msgspec import Struct

from eq36.inputs.common import (
    ComponentFraction,
    DataFileCurve,
    Eq3Pressure,
    Name,
    Name8,
    SiteComposition,
)
from eq36.inputs.enums import Eq6DebugOptions, Eq6ModelOptions, ExchangeModel, PrintOptions, ReactantStatus
from eq36.outputs.pickup import RawBottomHalf


class ConstantTemperature(Struct, frozen=True, kw_only=True, tag=True, omit_defaults=True):
    """A constant temperature, `jtemp = 0`."""

    ## The temperature in degrees Celsius, `tempcb`
    celsius: float


class Eq6Numerics(Struct, frozen=True, kw_only=True, omit_defaults=True):
    """The EQ6 numerical parameters."""

    ## The maximum order of the finite difference equations, `nordmx`; EQ6 replaces 0 with 6 and clamps it to 1..8
    max_order: int = 6
    ## The beta convergence tolerance, `tolbt`; EQ6 replaces a value <= 0 with 1e-6 (1e-8 in time mode)
    beta_tolerance: float = 0.0
    ## The del convergence tolerance, `toldl`; EQ6 replaces a value <= 0 with 1e-6 (1e-8 in time mode)
    del_tolerance: float = 0.0
    ## The maximum number of Newton-Raphson iterations, `itermx`; EQ6 replaces 0 with 200
    max_iterations: int = 0
    ## The search tolerance, `tolxsf`; EQ6 replaces 0 with 1e-6
    search_tolerance: float = 0.0
    ## The saturation tolerance, `tolsat`; EQ6 replaces 0 with 5e-4 and clamps it to 5e-5..0.05
    saturation_tolerance: float = 0.0
    ## The maximum number of phase assemblage tries, `ntrymx`; EQ6 replaces 0 with 100
    max_assemblage_tries: int = 0
    ## The zero-order step size in Xi, `dlxmx0`; EQ6 replaces 0 with a value that depends on the run, at least 1e-12
    zero_order_step: float = 0.0
    ## The maximum interval in Xi between PRS transfers, `dlxdmp`
    max_prs_interval: float = 0.0


class FixedFugacity(Struct, frozen=True, kw_only=True, omit_defaults=True):
    """A gas whose fugacity is held fixed, `uffg(n)`."""

    ## The gas, `uffg(n)`
    gas: Name
    ## The moles of the gas to add, `moffg(n)`
    moles_to_add: float
    ## The log fugacity to hold the gas at, `xlkffg(n)`
    log_fugacity: float


class FluidMixingTemperature(Struct, frozen=True, kw_only=True, tag=True, omit_defaults=True):
    """
    A temperature that tracks the mixing of two fluids, `jtemp = 3`.

    Fluid 2 is a special reactant mixed into fluid 1.
    """

    ## The temperature of fluid 1 in degrees Celsius, `tempcb`
    fluid1: float
    ## The temperature of fluid 2 in degrees Celsius, `ttk(2)`
    fluid2: float
    ## The mass ratio factor, `ttk(1)`; for 0, EQ6 notes that it becomes 1.0 but leaves it at 0 (Fortran Issue 4)
    mass_ratio_factor: float


class Intervals(Struct, frozen=True, kw_only=True, omit_defaults=True):
    """
    The intervals between the points that EQ6 prints or plots.

    The same struct holds the print intervals (`dlxprn`, `dlxprl`, `dltprn`,
    `dltprl`, `dlhprn`, `dleprn`, `dloprn`, `dlaprn` and `ksppmx`) and the plot
    intervals (`dlxplo`, `dlxpll`, `dltplo`, `dltpll`, `dlhplo`, `dleplo`,
    `dloplo`, `dlaplo` and `ksplmx`). An interval of `None` means never.
    """

    ## The interval in Xi, `dlxprn` or `dlxplo`
    xi: float | None = None
    ## The interval in log Xi, `dlxprl` or `dlxpll`
    log_xi: float | None = None
    ## The interval in time in seconds, `dltprn` or `dltplo`
    time: float | None = None
    ## The interval in log time, `dltprl` or `dltpll`
    log_time: float | None = None
    ## The interval in pH, `dlhprn` or `dlhplo`
    ph: float | None = None
    ## The interval in Eh in volts, `dleprn` or `dleplo`
    eh: float | None = None
    ## The interval in log fO2, `dloprn` or `dloplo`
    log_fo2: float | None = None
    ## The interval in the activity of water, `dlaprn` or `dlaplo`
    aw: float | None = None
    ## The interval in steps, `ksppmx` or `ksplmx`; EQ6 replaces a value <= 0 with 100 (print) or 10000 (plot)
    steps: int


class PressureLinearInTime(Struct, frozen=True, kw_only=True, tag=True, omit_defaults=True):
    """
    A pressure that varies linearly with time, `jpress = 4`.

    EQ6 follows the data file reference curve instead if the derivative is 0,
    ignoring the base value.
    """

    ## The pressure in bars at the start of the run, `pressb`
    base: float
    ## The rate of change of the pressure in bars per second, `ptk(1)`
    derivative: float


class PressureLinearInXi(Struct, frozen=True, kw_only=True, tag=True, omit_defaults=True):
    """
    A pressure that varies linearly with reaction progress, `jpress = 3`.

    EQ6 follows the data file reference curve instead if the derivative is 0,
    ignoring the base value.
    """

    ## The pressure in bars at the start of the run, `pressb`
    base: float
    ## The rate of change of the pressure in bars per unit of Xi, `ptk(1)`
    derivative: float


class RunParameters(Struct, frozen=True, kw_only=True, omit_defaults=True):
    """
    The parameters that start and stop an EQ6 run.

    A limit of `None` means no limit. EQ6 sets the maximum Xi or time to no
    limit if it is less than the starting value.
    """

    ## The starting value of Xi, `xistti`
    xi_start: float = 0.0
    ## The maximum value of Xi, `ximaxi`
    xi_max: float = 1.0
    ## The starting time in seconds, `tistti`
    time_start: float = 0.0
    ## The maximum time in seconds, `timmxi`
    time_max: float | None = None
    ## The minimum pH, `phmini`
    ph_min: float | None = None
    ## The maximum pH, `phmaxi`
    ph_max: float | None = None
    ## The minimum Eh in volts, `ehmini`
    eh_min: float | None = None
    ## The maximum Eh in volts, `ehmaxi`
    eh_max: float | None = None
    ## The minimum log fO2, `o2mini`
    log_fo2_min: float | None = None
    ## The maximum log fO2, `o2maxi`
    log_fo2_max: float | None = None
    ## The minimum activity of water, `awmini`
    aw_min: float | None = None
    ## The maximum activity of water, `awmaxi`
    aw_max: float | None = None
    ## The maximum number of steps, `kstpmx`; EQ6 replaces a negative value with 0
    max_steps: int = 200


class SuppressAll(Struct, frozen=True, kw_only=True, tag=True, omit_defaults=True):
    """Suppress all minerals, `uxopt = All`."""


class SuppressAllWith(Struct, frozen=True, kw_only=True, tag=True, omit_defaults=True):
    """Suppress the subset of minerals defined by a species, `uxopt = Allwith`."""

    ## The species that defines the subset, `uxcat`
    species: Name


## A mineral subset suppression option, `uxopt`
Suppression: TypeAlias = SuppressAll | SuppressAllWith


class TemperatureLinearInTime(Struct, frozen=True, kw_only=True, tag=True, omit_defaults=True):
    """
    A temperature that varies linearly with time, `jtemp = 2`.

    EQ6 holds the temperature constant at the base value if the derivative is 0.
    """

    ## The temperature in degrees Celsius at the start of the run, `tempcb`
    base: float
    ## The rate of change of the temperature in degrees Celsius per second, `ttk(1)`
    derivative: float


class TemperatureLinearInXi(Struct, frozen=True, kw_only=True, tag=True, omit_defaults=True):
    """
    A temperature that varies linearly with reaction progress, `jtemp = 1`.

    EQ6 holds the temperature constant at the base value if the derivative is 0.
    """

    ## The temperature in degrees Celsius at the start of the run, `tempcb`
    base: float
    ## The rate of change of the temperature in degrees Celsius per unit of Xi, `ttk(1)`
    derivative: float


class ActivationEnergy(Struct, frozen=True, kw_only=True, tag=True, omit_defaults=True):
    """A rate constant that varies with temperature through a constant activation energy, `iact = 1`."""

    ## The activation energy in kcal/mol, `eact`
    kcal_per_mol: float


class ActivationEnthalpy(Struct, frozen=True, kw_only=True, tag=True, omit_defaults=True):
    """A rate constant that varies with temperature through a constant activation enthalpy, `iact = 2`."""

    ## The activation enthalpy in kcal/mol, `hact`
    kcal_per_mol: float


class ActivityProductTerm(Struct, frozen=True, kw_only=True, omit_defaults=True):
    """A species in the kinetic activity product of a TST mechanism."""

    ## The species, `udac(j,i,jd,n)`
    species: Name
    ## The exponent of the species' activity, -N(j,i,±,n), `cdac(j,i,jd,n)`
    exponent: float


class AqueousSpeciesReactant(Struct, frozen=True, kw_only=True, tag=True, omit_defaults=True):
    """An aqueous species reactant, `jcode = 3`."""


class ConstantArea(Struct, frozen=True, kw_only=True, tag=True, omit_defaults=True):
    """A constant surface area, `nsk = 0`."""

    ## The surface area in cm2, `sfcar(n)`
    cm2: float


class ElementAmount(Struct, frozen=True, kw_only=True, omit_defaults=True):
    """The amount of an element in a mole of a special reactant."""

    ## The element, `uesri(i,n)`
    element: Name8
    ## The moles of the element, `cesri(i,n)`
    moles: float


class ExchangerReactant(Struct, frozen=True, kw_only=True, tag=True, omit_defaults=True):
    """A generic ion exchanger reactant, `jcode = 5`."""

    ## The exchange model, which must match the exchanger's creation block, `ugermo(n)`
    model: ExchangeModel
    ## The composition of each site, `ugerji`, `ugersi` and `egersi`
    sites: tuple[SiteComposition, ...]


class GasReactant(Struct, frozen=True, kw_only=True, tag=True, omit_defaults=True):
    """A gas reactant, `jcode = 4`."""


class GrowthLawArea(Struct, frozen=True, kw_only=True, tag=True, omit_defaults=True):
    """A surface area that follows the n**(2/3) growth law, `nsk = 2`."""

    ## The current surface area in cm2, `sfcar(n)`
    cm2: float


class NoTemperatureDependence(Struct, frozen=True, kw_only=True, tag=True, omit_defaults=True):
    """A rate constant that does not vary with temperature, `iact = 0`."""


class PartialEquilibrium(Struct, frozen=True, kw_only=True, tag=True, omit_defaults=True):
    """Hold the reactant in partial equilibrium, a backward rate law, `nrk(2,n) = 0`."""


class PureMineral(Struct, frozen=True, kw_only=True, tag=True, omit_defaults=True):
    """A pure mineral reactant, `jcode = 0`."""


class ReactionCoefficient(Struct, frozen=True, kw_only=True, omit_defaults=True):
    """A species and its coefficient in the reaction of a special reactant."""

    ## The species, `ubsri(i,n)`
    species: Name
    ## The reaction coefficient of the species, `cbsri(i,n)`
    coefficient: float


class Relative(Struct, frozen=True, kw_only=True, tag=True, omit_defaults=True):
    """A relative rate law, `nrk = 1`."""

    ## The rate relative to the overall reaction progress, dXi(n)/dXi in mol/mol, `rkb(1,jd,n)`
    rate: float


class SolidSolutionReactant(Struct, frozen=True, kw_only=True, tag=True, omit_defaults=True):
    """A solid solution reactant, `jcode = 1`."""

    ## The mole fractions of its end members, `ucxri` and `rxbari`; EQ6 renormalizes fractions that do not sum to 1
    end_members: tuple[ComponentFraction, ...]


class SpecificArea(Struct, frozen=True, kw_only=True, tag=True, omit_defaults=True):
    """A constant specific surface area, `nsk = 1`."""

    ## The specific surface area in cm2/g, `ssfcar(n)`
    cm2_per_g: float


class Tst(Struct, frozen=True, kw_only=True, tag=True, omit_defaults=True):
    """A transition state theory rate law, `nrk = 2`."""

    ## The mechanisms whose rates are summed
    mechanisms: tuple[TstMechanism, ...]


class UseBackward(Struct, frozen=True, kw_only=True, tag=True, omit_defaults=True):
    """Use the backward rate law in the forward direction, `nrk(1,n) = -1`."""


class UseForward(Struct, frozen=True, kw_only=True, tag=True, omit_defaults=True):
    """Use the forward rate law in the backward direction, `nrk(2,n) = -1`."""


class SpecialReactant(Struct, frozen=True, kw_only=True, tag=True, omit_defaults=True):
    """A special reactant, defined by its composition, `jcode = 2`."""

    ## The molar volume in cm3/mol, `vreac(n)`
    molar_volume: float
    ## The moles of each element in a mole of the reactant, `uesri` and `cesri`
    composition: tuple[ElementAmount, ...]
    ## The reaction, starting with the reactant, `ubsri` and `cbsri`; `None` for EQ6 to build it
    reaction: tuple[ReactionCoefficient, ...] | None = None


## How the rate constant of a TST mechanism or linear rate law varies with temperature, `iact`
TemperatureDependence: TypeAlias = NoTemperatureDependence | ActivationEnergy | ActivationEnthalpy


class Linear(Struct, frozen=True, kw_only=True, tag=True, omit_defaults=True):
    """A linear rate law, `nrk = 3`."""

    ## The rate constant in mol/cm2/s, `rkb(1,jd,n)`
    rate_constant: float
    ## The temperature in degrees Celsius at which the rate constant applies, `trkb(1,jd,n)`
    reference_temperature: float
    ## How the rate constant varies with temperature, `iact(1,jd,n)`
    temperature_dependence: TemperatureDependence = NoTemperatureDependence()


class TstMechanism(Struct, frozen=True, kw_only=True, omit_defaults=True):
    """A mechanism of a transition state theory rate law."""

    ## The rate constant in mol/cm2/s, `rkb(i,jd,n)`
    rate_constant: float
    ## The temperature in degrees Celsius at which the rate constant applies, `trkb(i,jd,n)`
    reference_temperature: float
    ## The stoichiometric factor sigma, `csigma(i,jd,n)`
    sigma: float = 1.0
    ## How the rate constant varies with temperature, `iact(i,jd,n)`
    temperature_dependence: TemperatureDependence = NoTemperatureDependence()
    ## The species of the kinetic activity product, `ndact(i,jd,n)` rows
    activity_product: tuple[ActivityProductTerm, ...] = ()


## The kind of a reactant, with its kind-specific data, `jcode`
ReactantKind: TypeAlias = (
    PureMineral | SolidSolutionReactant | SpecialReactant | AqueousSpeciesReactant | GasReactant | ExchangerReactant
)

## The surface area option of a reactant, `nsk`
AreaDependence: TypeAlias = ConstantArea | SpecificArea | GrowthLawArea

## The forward rate law of a reactant, `nrk(1,n)`
ForwardRateLaw: TypeAlias = UseBackward | Relative | Tst | Linear

## The backward rate law of a reactant, `nrk(2,n)`
BackwardRateLaw: TypeAlias = UseForward | PartialEquilibrium | Relative | Tst | Linear


class Reactant(Struct, frozen=True, kw_only=True, omit_defaults=True):
    """An EQ6 reactant, a species or phase that reacts irreversibly, `ureac(n)`."""

    ## The name of the reactant, `ureac(n)`
    name: Name
    ## The kind of reactant, with its kind-specific data, `jcode(n)`
    kind: ReactantKind
    ## The moles of the reactant remaining, `morr(n)`
    moles_remaining: float
    ## The status of the reactant, `jreac(n)`
    status: ReactantStatus = ReactantStatus.REACTING
    ## The moles of the reactant destroyed, `modr(n)`
    moles_destroyed: float = 0.0
    ## The surface area option, `nsk(n)`, `sfcar(n)` and `ssfcar(n)`
    surface_area: AreaDependence = ConstantArea(cm2=0.0)
    ## The factor that multiplies the surface area, `fkrc(n)`
    surface_area_factor: float = 1.0
    ## The forward rate law, `nrk(1,n)`
    forward_rate: ForwardRateLaw = Relative(rate=1.0)
    ## The backward rate law, `nrk(2,n)`
    backward_rate: BackwardRateLaw = PartialEquilibrium()


## The temperature option of EQ6, `jtemp`
Temperature: TypeAlias = ConstantTemperature | TemperatureLinearInXi | TemperatureLinearInTime | FluidMixingTemperature

## The pressure option of EQ6, `jpress`: the EQ3NR options and the two linear tracking options
Eq6Pressure: TypeAlias = Eq3Pressure | PressureLinearInXi | PressureLinearInTime


class Eq6Problem(Struct, frozen=True, kw_only=True, omit_defaults=True):
    """An EQ6 problem: the top half that sets up the run, and the bottom half that EQ3NR or EQ6 wrote."""

    ## The main title, as free text with lines separated by newlines, `utitl1(n)`
    title: str
    ## The temperature option, `jtemp`
    temperature: Temperature
    ## The bottom half, as the text EQ3NR or EQ6 wrote
    bottom_half: RawBottomHalf
    ## The pressure option, `jpress`
    pressure: Eq6Pressure = DataFileCurve()
    ## The reactants, `nrct` blocks
    reactants: tuple[Reactant, ...] = ()
    ## The parameters that start and stop the run
    run: RunParameters = RunParameters()
    ## The print intervals, `dl*prn` and `ksppmx`
    print_intervals: Intervals = Intervals(steps=100)
    ## The plot intervals, `dl*plo`, `dl*pll` and `ksplmx`
    plot_intervals: Intervals = Intervals(steps=10000)
    ## The model option switches, `iopt`
    model_options: Eq6ModelOptions = Eq6ModelOptions()
    ## The print option switches, `iopr`
    print_options: PrintOptions = PrintOptions()
    ## The debugging print option switches, `iodb`
    debug_options: Eq6DebugOptions = Eq6DebugOptions()
    ## The numerical parameters
    numerics: Eq6Numerics = Eq6Numerics()
    ## The mineral subset suppression options, `nxopt` rows
    subset_suppressions: tuple[Suppression, ...] = ()
    ## The minerals excepted from the subset suppressions, `uxopex`
    suppression_exceptions: tuple[Name, ...] = ()
    ## The fixed fugacity options, `nffg` rows
    fixed_fugacities: tuple[FixedFugacity, ...] = ()


class Eq6Input(Struct, frozen=True, kw_only=True, omit_defaults=True):
    """An EQ6 input file, a stack of one or more problems."""

    ## The problems, in the order they appear in the file
    problems: tuple[Eq6Problem, ...]


__all__ = [
    "ActivationEnergy",
    "ActivationEnthalpy",
    "ActivityProductTerm",
    "AqueousSpeciesReactant",
    "AreaDependence",
    "BackwardRateLaw",
    "ConstantArea",
    "ConstantTemperature",
    "ElementAmount",
    "Eq6Input",
    "Eq6Numerics",
    "Eq6Pressure",
    "Eq6Problem",
    "ExchangerReactant",
    "FixedFugacity",
    "FluidMixingTemperature",
    "ForwardRateLaw",
    "GasReactant",
    "GrowthLawArea",
    "Intervals",
    "Linear",
    "NoTemperatureDependence",
    "PartialEquilibrium",
    "PressureLinearInTime",
    "PressureLinearInXi",
    "PureMineral",
    "Reactant",
    "ReactantKind",
    "ReactionCoefficient",
    "Relative",
    "RunParameters",
    "SolidSolutionReactant",
    "SpecialReactant",
    "SpecificArea",
    "SuppressAll",
    "SuppressAllWith",
    "Suppression",
    "Temperature",
    "TemperatureDependence",
    "TemperatureLinearInTime",
    "TemperatureLinearInXi",
    "Tst",
    "TstMechanism",
    "UseBackward",
    "UseForward",
]
