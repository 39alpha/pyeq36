"""EQ3 input problems."""

from __future__ import annotations

from typing import TypeAlias

from msgspec import Struct

from eq36.inputs.common import (
    AlterSuppress,
    BasisSwitch,
    DataFileCurve,
    Eq3Pressure,
    ExchangerComposition,
    IonExchanger,
    Name,
    Name48,
    SolidSolutionComposition,
)
from eq36.inputs.enums import (
    ActivityOptions,
    Eq3DebugOptions,
    Eq3ModelOptions,
    IonPairKind,
    PrintOptions,
    ValueConstraint,
)


class BalanceOn(Struct, frozen=True, kw_only=True, tag=True, omit_defaults=True):
    """Balance electrical charge on a species, `iebal3 = 1`."""

    ## The species to balance on, `uebal`
    species: Name


class BasisConstraint(Struct, frozen=True, kw_only=True, omit_defaults=True):
    """A basis species and the constraint on it."""

    ## The basis species, `uspeci(n)`
    species: Name48
    ## The constraint on the species, `jflgi(n)`, `covali(n)` and `ucospi(n)`
    constraint: Constraint


class Couple(Struct, frozen=True, kw_only=True, tag=True, omit_defaults=True):
    """Constrain the redox state with a redox couple, `irdxc3 = 1`."""

    ## The auxiliary basis species that defines the couple, `uredox`
    species: Name


class Eh(Struct, frozen=True, kw_only=True, tag=True, omit_defaults=True):
    """Constrain the redox state with Eh, `irdxc3 = -1`."""

    ## The Eh in volts, `ehi`
    volts: float


class Eq3Numerics(Struct, frozen=True, kw_only=True, omit_defaults=True):
    """The EQ3NR numerical parameters."""

    ## The beta convergence tolerance, `tolbt`; EQ3NR replaces a value <= 0 with 1e-6 and clamps it to 1e-10..1e-2
    beta_tolerance: float = 0.0
    ## The del convergence tolerance, `toldl`; EQ3NR replaces a value <= 0 with 1e-6 and clamps it to 1e-10..1e-2
    del_tolerance: float = 0.0
    ## The maximum number of Newton-Raphson iterations, `itermx`; EQ3NR replaces a value <= 0 with 200
    max_iterations: int = 0


class HeterogeneousEquilibrium(Struct, frozen=True, kw_only=True, tag=True, omit_defaults=True):
    """Constrain a basis species by heterogeneous equilibrium with a phase."""

    ## The phase, `ucospi(n)`
    phase: Name48
    ## The value, such as the log fugacity when the phase is a gas, `covali(n)`
    value: float


class HomogeneousEquilibrium(Struct, frozen=True, kw_only=True, tag=True, omit_defaults=True):
    """Constrain an auxiliary basis species by homogeneous equilibrium."""


class IonPairActivity(Struct, frozen=True, kw_only=True, tag=True, omit_defaults=True):
    """Constrain a basis species by a log activity combination or log mean activity with a counter-ion."""

    ## The kind of constraint, `jflgi(n)`
    kind: IonPairKind
    ## The log activity combination or log mean activity, `covali(n)`
    value: float
    ## The counter-ion, `ucospi(n)`
    counter_ion: Name48


class LogFO2(Struct, frozen=True, kw_only=True, tag=True, omit_defaults=True):
    """Constrain the redox state with the log oxygen fugacity, `irdxc3 = 0`."""

    ## The log oxygen fugacity in log bars, `fo2lgi`
    log_bars: float


class MakeNonBasis(Struct, frozen=True, kw_only=True, tag=True, omit_defaults=True):
    """Make an auxiliary basis species a non-basis species, `Make non-basis`."""


class NoBalance(Struct, frozen=True, kw_only=True, tag=True, omit_defaults=True):
    """Do no electrical balancing, `iebal3 = 0`."""


class O2Line(Struct, frozen=True, kw_only=True, tag=True, omit_defaults=True):
    """Constrain the redox state with the O2(g) line in the basis species, `irdxc3 = -3`."""


class Pe(Struct, frozen=True, kw_only=True, tag=True, omit_defaults=True):
    """Constrain the redox state with pe, `irdxc3 = -2`."""

    ## The pe, `pei`
    value: float


class Suppressed(Struct, frozen=True, kw_only=True, tag=True, omit_defaults=True):
    """Suppress a basis species, `Suppressed`."""


class TdsPerKgSolution(Struct, frozen=True, kw_only=True, tag=True, omit_defaults=True):
    """The total dissolved solutes in mg/kg of solution, `itdsf3 = 0`."""

    ## The total dissolved solutes in mg/kg of solution, `tdspkg`; EQ3NR replaces a negative value with 0
    mg_per_kg: float


class TdsPerLiter(Struct, frozen=True, kw_only=True, tag=True, omit_defaults=True):
    """The total dissolved solutes in mg/L, `itdsf3 = 1`."""

    ## The total dissolved solutes in mg/L, `tdspl`; EQ3NR replaces a negative value with 0
    mg_per_l: float


class Valued(Struct, frozen=True, kw_only=True, tag=True, omit_defaults=True):
    """Constrain a basis species by a value alone, such as a concentration or pH."""

    ## The kind of constraint, which sets the meaning and units of `value`, `jflgi(n)`
    kind: ValueConstraint
    ## The value, `covali(n)`
    value: float


## A constraint on a basis species, `jflgi(n)`
Constraint: TypeAlias = (
    Suppressed | HomogeneousEquilibrium | HeterogeneousEquilibrium | IonPairActivity | MakeNonBasis | Valued
)


class Eq3Problem(Struct, frozen=True, kw_only=True, omit_defaults=True):
    """An EQ3 problem."""

    ## The title, as free text with lines separated by newlines, `utitl(n)`
    title: str
    ## The special basis switches, `nsbswt` rows
    special_basis_switches: tuple[BasisSwitch, ...] = ()
    ## The temperature in degrees Celsius, `tempc`
    temperature: float
    ## The pressure option, `jpres3` and `press`
    pressure: Eq3Pressure = DataFileCurve()
    ## The solution density in g/cm3, `rho`; EQ3NR replaces a value <= 0 with 1.0
    density: float = 1.0
    ## The total dissolved solutes option, `itdsf3`
    tds: TdsPerKgSolution | TdsPerLiter = TdsPerKgSolution(mg_per_kg=0.0)
    ## The electrical balancing option, `iebal3` and `uebal`
    electrical_balance: NoBalance | BalanceOn
    ## The default redox constraint, `irdxc3`
    redox: O2Line | Pe | Eh | LogFO2 | Couple
    ## The basis species and their constraints
    basis_species: tuple[BasisConstraint, ...]
    ## The ion exchanger creation blocks, `net` blocks
    ion_exchangers: tuple[IonExchanger, ...] = ()
    ## Whether to force at least one exchanger creation block into a PICKUP file or converted input file, `qgexsh`
    force_exchanger_block: bool = False
    ## The ion exchanger compositions, `neti` blocks
    exchanger_compositions: tuple[ExchangerComposition, ...] = ()
    ## The solid solution compositions, `nxti` blocks; used only if solid solutions are permitted
    solid_solution_compositions: tuple[SolidSolutionComposition, ...] = ()
    ## The alter/suppress options, `nxmod` rows
    alter_suppress: tuple[AlterSuppress, ...] = ()
    ## The model option switches, `iopt`
    model_options: Eq3ModelOptions = Eq3ModelOptions()
    ## The activity coefficient option switches, `iopg`
    activity_options: ActivityOptions = ActivityOptions()
    ## The print option switches, `iopr`
    print_options: PrintOptions = PrintOptions()
    ## The debugging print option switches, `iodb`
    debug_options: Eq3DebugOptions = Eq3DebugOptions()
    ## The numerical parameters
    numerics: Eq3Numerics = Eq3Numerics()
    ## The ordinary basis switches, `nobswt` rows
    ordinary_basis_switches: tuple[BasisSwitch, ...] = ()
    ## The saturation flag tolerance, `tolspf`; this has no effect, as EQ3NR always uses 5e-5
    saturation_tolerance: float = 0.0
    ## The aqueous phase scale factor, `scamas`; EQ3NR replaces a value <= 0 with 1.0
    aqueous_scale_factor: float = 1.0


class Eq3Input(Struct, frozen=True, kw_only=True, omit_defaults=True):
    """An EQ3NR input file, a stack of one or more problems."""

    ## The problems, in the order they appear in the file
    problems: tuple[Eq3Problem, ...]


__all__ = [
    "BalanceOn",
    "BasisConstraint",
    "Constraint",
    "Couple",
    "Eh",
    "Eq3Input",
    "Eq3Numerics",
    "Eq3Problem",
    "HeterogeneousEquilibrium",
    "HomogeneousEquilibrium",
    "IonPairActivity",
    "LogFO2",
    "MakeNonBasis",
    "NoBalance",
    "O2Line",
    "Pe",
    "Suppressed",
    "TdsPerKgSolution",
    "TdsPerLiter",
    "Valued",
]
