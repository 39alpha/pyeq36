"""
Primitive enums and structs.

The values of the integer enums are the Fortran codes, and those of the string
enums are the strings written in the input files.
"""

from enum import Enum, IntEnum

import msgspec


class ActivityModel(IntEnum):
    """The aqueous species activity coefficient model, `iopg(1)`."""

    ## The Davies equation
    DAVIES = -1
    ## The B-dot equation
    B_DOT = 0
    ## Pitzer's equations
    PITZER = 1
    ## The HC + DH equations
    HC_DH = 2


class BackupFile(IntEnum):
    """Whether EQ6 writes a BACKUP file, `iopt(16)`."""

    ## Don't write a BACKUP file
    NONE = -1
    ## Write BACKUP files
    WRITE = 0
    ## Write a sequential BACKUP file
    SEQUENTIAL = 1


class CalculationalMode(IntEnum):
    """The EQ6 calculational mode, `iopt(13)`."""

    ## Normal path tracing
    NORMAL = 0
    ## Economy mode, if permissible
    ECONOMY = 1
    ## Super economy mode, if permissible
    SUPER_ECONOMY = 2


class CorrectorMode(IntEnum):
    """The correctors the EQ6 ODE integrator may use, `iopt(14)`."""

    ## Allow the stiff and simple correctors
    STIFF_AND_SIMPLE = 0
    ## Allow only the simple corrector
    SIMPLE = 1
    ## Allow only the stiff corrector
    STIFF = 2
    ## Allow no correctors
    NONE = 3


class DebugDetail1(IntEnum):
    """A debugging print option with a single level of detail, `iodb(7)`."""

    ## Don't print
    NONE = 0
    ## Print summary information
    SUMMARY = 1


class DebugDetail2(IntEnum):
    """A debugging print option with two levels of detail, `iodb(5)`, `iodb(6)` and `iodb(8)`."""

    ## Don't print
    NONE = 0
    ## Print summary information
    SUMMARY = 1
    ## Print detailed information
    DETAILED = 2


class DebugDetail4(IntEnum):
    """A debugging print option with four levels of detail, `iodb(3)` and `iodb(4)`."""

    ## Don't print
    NONE = 0
    ## Print summary information
    SUMMARY = 1
    ## Print detailed information
    DETAILED = 2
    ## Print more detailed information
    MORE_DETAILED = 3
    ## Print the most detailed information
    MOST = 4


class DebugGeneral(IntEnum):
    """A debugging option for diagnostic messages, `iodb(1)` and `iodb(2)`."""

    ## Don't print
    NONE = 0
    ## Print level 1 diagnostic messages
    LEVEL_1 = 1
    ## Print level 1 and level 2 diagnostic messages
    LEVEL_2 = 2


class Eq3AdvancedPickup(IntEnum):
    """The kind of PICKUP file EQ3NR writes, `iopt(19)`."""

    ## Write a normal EQ3NR PICKUP file
    NORMAL = 0
    ## Write an EQ6 input file with quartz dissolving under a relative rate law
    QUARTZ_RELATIVE = 1
    ## Write an EQ6 input file with albite dissolving under a TST rate law
    ALBITE_TST = 2
    ## Write an EQ6 input file with fluid 1 set up for fluid mixing
    FLUID_MIXING = 3


class Eq6AdvancedPickup(IntEnum):
    """The kind of PICKUP file EQ6 writes, `iopt(20)`."""

    ## Write a normal EQ6 PICKUP file
    NORMAL = 0
    ## Write an EQ6 input file with fluid 1 set up for fluid mixing
    FLUID_MIXING = 1


class IonPairKind(IntEnum):
    """An EQ3NR basis species constraint involving a counter-ion, `jflgi`."""

    ## Log activity combination, `Log act combo`
    LOG_ACTIVITY_COMBO = 17
    ## Log mean activity, `Log mean act`
    LOG_MEAN_ACTIVITY = 18


class KineticMode(IntEnum):
    """The EQ6 kinetic mode, `iopt(2)`."""

    ## Reaction progress mode (arbitrary kinetics)
    REACTION_PROGRESS = 0
    ## Reaction progress/time mode (true kinetics)
    TIME = 1


class PhScale(IntEnum):
    """The pH scale, `iopg(2)`."""

    ## The "internal" pH scale (no rescaling)
    INTERNAL = -1
    ## The NBS pH scale (the Bates-Guggenheim equation)
    NBS = 0
    ## The Mesmer pH scale (pH = -log m(H+))
    MESMER = 1


class PhaseBoundarySearch(IntEnum):
    """How EQ6 searches for phase boundaries, `iopt(3)`."""

    ## Search for phase boundaries and constrain the step size to match
    SEARCH_AND_CONSTRAIN = 0
    ## Search for phase boundaries and print their locations
    SEARCH_AND_PRINT = 1
    ## Don't search for phase boundaries
    NONE = 2


class PhysicalSystem(IntEnum):
    """The EQ6 physical system model, `iopt(1)`."""

    ## Closed system
    CLOSED = 0
    ## Titration system
    TITRATION = 1
    ## Fluid-centered flow-through open system
    FLOW_THROUGH = 2


class PickupFile(IntEnum):
    """Whether to write a PICKUP file, `iopt(17)`."""

    ## Don't write a PICKUP file
    NONE = -1
    ## Write a PICKUP file
    WRITE = 0


class PickupFormat(IntEnum):
    """The format of the PICKUP file, `iopr(17)`."""

    ## Use the format of the input file
    SAME_AS_INPUT = 0
    ## Use compact ("W") format
    COMPACT = 1
    ## Use menu ("D") format
    MENU = 2


class PrintActivityRatios(IntEnum):
    """Whether to print a table of aqueous species/H+ activity ratios, `iopr(5)`."""

    ## Don't print
    NONE = 0
    ## Print cation/H+ activity ratios only
    CATIONS = 1
    ## Print cation/H+ and anion/H+ activity ratios
    CATIONS_ANIONS = 2
    ## Print ion/H+ activity ratios and neutral species activities
    IONS_NEUTRALS = 3


class PrintConcentrations(IntEnum):
    """Which species to include in the table of aqueous species concentrations and activities, `iopr(4)`."""

    ## Omit species with molalities < 1e-8
    ABOVE_1E_8 = -3
    ## Omit species with molalities < 1e-12
    ABOVE_1E_12 = -2
    ## Omit species with molalities < 1e-20
    ABOVE_1E_20 = -1
    ## Omit species with molalities < 1e-100
    ABOVE_1E_100 = 0
    ## Include all species
    ALL = 1


class PrintMassBalances(IntEnum):
    """Whether to print a table of aqueous mass balance percentages, `iopr(6)`."""

    ## Don't print
    NONE = -1
    ## Print the species comprising at least 99% of each mass balance
    MAJOR = 0
    ## Print all contributing species
    ALL = 1


class PrintPitzer(IntEnum):
    """Whether to print a tabulation of the Pitzer interaction coefficients, `iopr(10)`."""

    ## Don't print
    NONE = 0
    ## Print a summary tabulation
    SUMMARY = 1
    ## Print a more detailed tabulation
    DETAILED = 2


class PrintReactions(IntEnum):
    """Whether to print all reactions, `iopr(2)`."""

    ## Don't print
    NONE = 0
    ## Print the reactions
    REACTIONS = 1
    ## Print the reactions and log K values
    LOG_K = 2
    ## Print the reactions, log K values and associated data
    ALL_DATA = 3


class PrintSaturation(IntEnum):
    """Whether to print tables of saturation indices and affinities, `iopr(7)`."""

    ## Don't print
    NONE = -1
    ## Print, omitting the phases undersaturated by more than 10 kcal
    WITHIN_10_KCAL = 0
    ## Print for all phases
    ALL = 1


class ReactantStatus(IntEnum):
    """The status of an EQ6 reactant, `jreac(n)`."""

    ## Reacting
    REACTING = 0
    ## Saturated, but still reacting
    SATURATED_REACTING = -1
    ## Exhausted
    EXHAUSTED = 1
    ## Saturated and not reacting
    SATURATED_NOT_REACTING = 2


class SolidSolutions(IntEnum):
    """Whether to ignore or permit solid solutions, `iopt(4)`."""

    ## Ignore solid solutions
    IGNORE = 0
    ## Permit solid solutions
    PERMIT = 1


class TabFile(IntEnum):
    """Whether EQ6 writes a TAB file, `iopt(18)`."""

    ## Don't write a TAB file
    NONE = -1
    ## Write a TAB file
    WRITE = 0
    ## Write a TAB file, prepending TABX file data from a previous run
    PREPEND_TABX = 1


class Toggle(IntEnum):
    """An option that is turned off or on, `iopt(11)` and `iopt(12)`."""

    ## Turn off
    OFF = 0
    ## Turn on
    ON = 1


class ValueConstraint(IntEnum):
    """An EQ3NR basis species constraint that takes only a value, `jflgi`."""

    ## Molality, `Molality`
    MOLALITY = 0
    ## Molarity, `Molarity`
    MOLARITY = 1
    ## mg/L, `mg/L`
    MG_PER_L = 2
    ## mg/kg of solution, `mg/kg.sol`
    MG_PER_KG_SOLUTION = 3
    ## Alkalinity in eq/kg of water, `Alk., eq/kg.H2O`
    ALK_EQ_PER_KG_WATER = 7
    ## Alkalinity in eq/L, `Alk., eq/L`
    ALK_EQ_PER_L = 8
    ## Alkalinity in eq/kg of solution, `Alk., eq/kg.sol`
    ALK_EQ_PER_KG_SOLUTION = 9
    ## Alkalinity in mg/L of CaCO3, `Alk., mg/L CaCO3`
    ALK_MG_PER_L_CACO3 = 10
    ## Alkalinity in mg/L of HCO3-, `Alk., mg/L HCO3-`
    ALK_MG_PER_L_HCO3 = 11
    ## Log activity, `Log activity`
    LOG_ACTIVITY = 16
    ## pX, `pX`
    PX = 19
    ## pH, `pH`
    PH = 20
    ## pHCl, `pHCl`
    PHCL = 21
    ## pmH, `pmH`
    PMH = 22
    ## pmX, `pmX`
    PMX = 23


class EnthalpyUnits(str, Enum):
    """The units of an ion exchange reaction's enthalpy, `uhfgex`."""

    ## kcal/eq
    KCAL = "kcal/eq"
    ## kJ/eq
    KJ = "kJ/eq"


class ExchangeModel(str, Enum):
    """An ion exchange model, `ugexmo` and `ugermo`."""

    ## The Vanselow model
    VANSELOW = "Vanselow"
    ## The Gapon model
    GAPON = "Gapon"


class InputFormat(str, Enum):
    """The format of an input or PICKUP file."""

    ## Menu ("D") format
    MENU = "D"
    ## Compact ("W") format
    COMPACT = "W"


class LogKUnits(str, Enum):
    """The units of an ion exchange reaction's log K, `uxkgex`."""

    ## Log K per equivalent
    LOG_K = "LogK/eq"
    ## kcal/eq
    KCAL = "kcal/eq"
    ## kJ/eq
    KJ = "kJ/eq"


class VolumeUnits(str, Enum):
    """The units of an ion exchange reaction's volume, `uvfgex`."""

    ## cm3/eq
    CM3 = "cm3/eq"


class ActivityOptions(msgspec.Struct, frozen=True, kw_only=True):
    """The activity coefficient option switches, `iopg`."""

    ## The aqueous species activity coefficient model, `iopg(1)`
    model: ActivityModel = ActivityModel.B_DOT
    ## The pH scale, `iopg(2)`
    ph_scale: PhScale = PhScale.NBS


class Eq3DebugOptions(msgspec.Struct, frozen=True, kw_only=True):
    """The EQ3NR debugging print option switches, `iodb`."""

    ## Print general diagnostic messages, `iodb(1)`
    general: DebugGeneral = DebugGeneral.NONE
    ## Print pre-Newton-Raphson optimization information, `iodb(3)`
    pre_nr: DebugDetail4 = DebugDetail4.NONE
    ## Print Newton-Raphson iteration information, `iodb(4)`
    nr: DebugDetail4 = DebugDetail4.NONE
    ## Print details of hypothetical affinity calculations, `iodb(6)`
    hypothetical_affinity: DebugDetail2 = DebugDetail2.NONE


class Eq3ModelOptions(msgspec.Struct, frozen=True, kw_only=True):
    """The EQ3NR model option switches, `iopt`."""

    ## Ignore or permit solid solutions, `iopt(4)`
    solid_solutions: SolidSolutions = SolidSolutions.IGNORE
    ## Auto basis switching in pre-Newton-Raphson optimization, `iopt(11)`
    auto_basis_switching: Toggle = Toggle.OFF
    ## Whether to write a PICKUP file, `iopt(17)`
    pickup_file: PickupFile = PickupFile.WRITE
    ## The kind of PICKUP file to write, `iopt(19)`
    advanced_pickup: Eq3AdvancedPickup = Eq3AdvancedPickup.NORMAL


class Eq6DebugOptions(msgspec.Struct, frozen=True, kw_only=True):
    """The EQ6 debugging print option switches, `iodb`."""

    ## Print general diagnostic messages, `iodb(1)`
    general: DebugGeneral = DebugGeneral.NONE
    ## Print kinetics diagnostic messages, `iodb(2)`
    kinetics: DebugGeneral = DebugGeneral.NONE
    ## Print pre-Newton-Raphson optimization information, `iodb(3)`
    pre_nr: DebugDetail4 = DebugDetail4.NONE
    ## Print Newton-Raphson iteration information, `iodb(4)`
    nr: DebugDetail4 = DebugDetail4.NONE
    ## Print step-size and order selection, `iodb(5)`
    step_size: DebugDetail2 = DebugDetail2.NONE
    ## Print details of hypothetical affinity calculations, `iodb(6)`
    hypothetical_affinity: DebugDetail2 = DebugDetail2.NONE
    ## Print general search information, such as for phase boundaries, `iodb(7)`
    search: DebugDetail1 = DebugDetail1.NONE
    ## Print ODE corrector iteration information, `iodb(8)`
    ode_corrector: DebugDetail2 = DebugDetail2.NONE


class Eq6ModelOptions(msgspec.Struct, frozen=True, kw_only=True):
    """The EQ6 model option switches, `iopt`."""

    ## The physical system model, `iopt(1)`
    physical_system: PhysicalSystem = PhysicalSystem.CLOSED
    ## The kinetic mode, `iopt(2)`
    kinetic_mode: KineticMode = KineticMode.REACTION_PROGRESS
    ## How to search for phase boundaries, `iopt(3)`
    phase_boundaries: PhaseBoundarySearch = PhaseBoundarySearch.SEARCH_AND_CONSTRAIN
    ## Ignore or permit solid solutions, `iopt(4)`
    solid_solutions: SolidSolutions = SolidSolutions.IGNORE
    ## Clear the ES solids read from the input file, `iopt(5)`
    clear_es_input: bool = False
    ## Clear the ES solids at the initial value of reaction progress, `iopt(6)`
    clear_es_initial: bool = False
    ## Clear the ES solids at the end of the run, `iopt(7)`
    clear_es_end: bool = False
    ## Clear the PRS solids read from the input file, `iopt(9)`
    clear_prs_input: bool = False
    ## Clear the PRS solids at the end of the run, unless numerical problems end it early, `iopt(10)`
    clear_prs_end: bool = False
    ## Auto basis switching in pre-Newton-Raphson optimization, `iopt(11)`
    auto_basis_switching: Toggle = Toggle.OFF
    ## Auto basis switching after Newton-Raphson iteration, `iopt(12)`
    auto_basis_switching_after_nr: Toggle = Toggle.OFF
    ## The calculational mode, `iopt(13)`
    calculational_mode: CalculationalMode = CalculationalMode.NORMAL
    ## The correctors the ODE integrator may use, `iopt(14)`
    corrector_mode: CorrectorMode = CorrectorMode.STIFF_AND_SIMPLE
    ## Force the suppression of all redox reactions, `iopt(15)`
    suppress_redox: bool = False
    ## Whether to write a BACKUP file, `iopt(16)`
    backup_file: BackupFile = BackupFile.WRITE
    ## Whether to write a PICKUP file, `iopt(17)`
    pickup_file: PickupFile = PickupFile.WRITE
    ## Whether to write a TAB file, `iopt(18)`
    tab_file: TabFile = TabFile.WRITE
    ## The kind of PICKUP file to write, `iopt(20)`
    advanced_pickup: Eq6AdvancedPickup = Eq6AdvancedPickup.NORMAL


class PrintOptions(msgspec.Struct, frozen=True, kw_only=True):
    """The print option switches, `iopr`, which are the same in EQ3NR and EQ6."""

    ## Print all species read from the data file, `iopr(1)`
    species: bool = False
    ## Print all reactions, `iopr(2)`
    reactions: PrintReactions = PrintReactions.NONE
    ## Print the aqueous species hard core diameters, `iopr(3)`
    hard_core_diameters: bool = False
    ## Which species to include in the table of aqueous species concentrations and activities, `iopr(4)`
    concentrations: PrintConcentrations = PrintConcentrations.ABOVE_1E_100
    ## Print a table of aqueous species/H+ activity ratios, `iopr(5)`
    activity_ratios: PrintActivityRatios = PrintActivityRatios.NONE
    ## Print a table of aqueous mass balance percentages, `iopr(6)`
    mass_balance_percentages: PrintMassBalances = PrintMassBalances.MAJOR
    ## Print tables of saturation indices and affinities, `iopr(7)`
    saturation_indices: PrintSaturation = PrintSaturation.WITHIN_10_KCAL
    ## Print a table of fugacities, `iopr(8)`
    fugacities: bool = True
    ## Print a table of mean molal activity coefficients, `iopr(9)`
    mean_activity_coefficients: bool = False
    ## Print a tabulation of the Pitzer interaction coefficients, `iopr(10)`
    pitzer_coefficients: PrintPitzer = PrintPitzer.NONE
    ## The format of the PICKUP file, `iopr(17)`
    pickup_format: PickupFormat = PickupFormat.SAME_AS_INPUT


__all__ = [
    "ActivityModel",
    "ActivityOptions",
    "BackupFile",
    "CalculationalMode",
    "CorrectorMode",
    "DebugDetail1",
    "DebugDetail2",
    "DebugDetail4",
    "DebugGeneral",
    "EnthalpyUnits",
    "Eq3AdvancedPickup",
    "Eq3DebugOptions",
    "Eq3ModelOptions",
    "Eq6AdvancedPickup",
    "Eq6DebugOptions",
    "Eq6ModelOptions",
    "ExchangeModel",
    "InputFormat",
    "IonPairKind",
    "KineticMode",
    "LogKUnits",
    "PhScale",
    "PhaseBoundarySearch",
    "PhysicalSystem",
    "PickupFile",
    "PickupFormat",
    "PrintActivityRatios",
    "PrintConcentrations",
    "PrintMassBalances",
    "PrintOptions",
    "PrintPitzer",
    "PrintReactions",
    "PrintSaturation",
    "ReactantStatus",
    "SolidSolutions",
    "TabFile",
    "Toggle",
    "ValueConstraint",
    "VolumeUnits",
]
