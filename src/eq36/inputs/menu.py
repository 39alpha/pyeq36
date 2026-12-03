"""
Render EQ3NR input files in menu ("D") format.

The renderers reproduce the output of the Fortran menu-format writer (`wr3d8`)
exactly. Each block function returns the lines of one block of the file, without
line endings, ending with the separator that follows the block.
"""

from __future__ import annotations

import functools
from typing import TYPE_CHECKING

from typing_extensions import assert_never

from eq36.inputs.common import (
    AlterSuppress,
    AugmentG,
    AugmentLogK,
    BasisSwitch,
    ComponentFraction,
    ConstantPressure,
    DataFileCurve,
    ExchangerComposition,
    IonExchanger,
    Name,
    Name48,
    ReplaceLogK,
    SolidSolutionComposition,
    SteamSaturationCurve,
    Suppress,
)
from eq36.inputs.enums import (
    ActivityModel,
    ActivityOptions,
    DebugDetail2,
    DebugDetail4,
    DebugGeneral,
    Eq3AdvancedPickup,
    Eq3DebugOptions,
    Eq3ModelOptions,
    IonPairKind,
    PhScale,
    PickupFile,
    PickupFormat,
    PrintActivityRatios,
    PrintConcentrations,
    PrintMassBalances,
    PrintOptions,
    PrintPitzer,
    PrintReactions,
    PrintSaturation,
    SolidSolutions,
    Toggle,
    ValueConstraint,
)
from eq36.inputs.eq3 import (
    BalanceOn,
    BasisConstraint,
    Couple,
    Eh,
    Eq3Numerics,
    Eq3Problem,
    HeterogeneousEquilibrium,
    HomogeneousEquilibrium,
    IonPairActivity,
    LogFO2,
    MakeNonBasis,
    NoBalance,
    O2Line,
    Pe,
    Suppressed,
    TdsPerKgSolution,
    TdsPerLiter,
    Valued,
)
from eq36.inputs.fortran import format_e, format_g, format_i

if TYPE_CHECKING:
    from collections.abc import Iterable

    from eq36.inputs.eq3 import Eq3Input

## The line that separates the blocks of a menu-format file
SEPARATOR = "|" + "-" * 78 + "|"
## The line that ends a block of comments
COMMENT_SEPARATOR = "*" + "-" * 78 + "*"


def row(*cells: str) -> str:
    """
    Join cells into a menu-format line, padded to 80 characters.

    The cells are separated and framed by `|`, with blanks after the last cell
    so that the closing `|` falls in column 80.

    @param cells The contents of the cells, each already padded to its width

    @return The line

    @note The line is longer than 80 characters if the cells, with the bars that
          separate them, are longer than 78 characters.
    """
    return f"|{'|'.join(cells):<78}|"


def choice(code: int | str, selected: bool, text: str) -> str:
    """
    Format a radio button choice as a cell.

    The choice is marked `[x]` if it is selected and `[ ]` otherwise. An integer
    code is written in two columns, as in `( 0)` or `(-1)`, and a string code is
    written as given, as in `(.true.)`.

    @param code     The code of the choice
    @param selected Whether the choice is selected
    @param text     The text that follows the code

    @return The cell, such as `"  [x] ( 0) Ignore"`
    """
    mark = "x" if selected else " "
    code = f"{code:2d}" if isinstance(code, int) else code
    return f"  [{mark}] ({code}) {text}"


def radio_group(title: str, labels: Iterable[tuple[int, str]], selected: int) -> tuple[str, ...]:
    """
    Render a radio button group.

    @param title    The title of the group
    @param labels   The code and text of each choice, in the order they are
                    written
    @param selected The code of the selected choice

    @return A row for the title, then a row for each choice
    """
    return (row(title), *(row(choice(code, code == selected, text)) for code, text in labels))


## The basis switch written in place of an empty list of basis switches
EMPTY_BASIS_SWITCH = BasisSwitch(original="None", replacement="None")


def basis_switch_lines(switches: tuple[BasisSwitch, ...], title: str, var: str) -> tuple[str, ...]:
    """
    Render a basis switch block, with its trailing separator.

    An empty block is written as a single switch of `None` with `None`.

    @param switches The basis switches
    @param title    The title of the block
    @param var      The infix of the block's Fortran variable names, `sbsw` for
                    the special switches or `obsw` for the ordinary switches

    @return The lines of the block
    """
    return (
        row(title.ljust(57), f" (n{var}t)"),
        SEPARATOR,
        *(
            line
            for switch in switches or (EMPTY_BASIS_SWITCH,)
            for line in (
                row("Replace ", switch.original.ljust(48), f" (u{var}(1,n))"),
                row("   with ", switch.replacement.ljust(48), f" (u{var}(2,n))"),
            )
        ),
        SEPARATOR,
    )


def pressure_option_lines(pressure: DataFileCurve | SteamSaturationCurve | ConstantPressure) -> tuple[str, ...]:
    """
    Render the pressure option block, `jpres3`, with its trailing separator.

    The pressure value is written as zero unless the pressure is constant.

    @param pressure The pressure option

    @return The lines of the block
    """
    value = 0.0
    match pressure:
        case DataFileCurve():
            code = 0
        case SteamSaturationCurve():
            code = 1
        case ConstantPressure(bars=bars):
            code = 2
            value = bars
        case _:
            assert_never(pressure)

    return (
        *radio_group(
            "Pressure option (jpres3):",
            [
                (0, "Data file reference curve value"),
                (1, "1.013-bar/steam-saturation curve value"),
                (2, f"Value (bars) |{format_e(value, 12, 5)}| (press)"),
            ],
            code,
        ),
        SEPARATOR,
    )


def tds_lines(tds: TdsPerKgSolution | TdsPerLiter) -> tuple[str, ...]:
    """
    Render the total dissolved solutes block, `itdsf3`, with its trailing separator.

    The value of the option that is not selected is written as zero.

    @param tds The total dissolved solutes option

    @return The lines of the block
    """
    mg_per_kg = 0.0
    mg_per_l = 0.0
    match tds:
        case TdsPerKgSolution(mg_per_kg=mg_per_kg):
            code = 0
        case TdsPerLiter(mg_per_l=mg_per_l):
            code = 1
        case _:
            assert_never(tds)

    return (
        *radio_group(
            "Total dissolved solutes option (itdsf3):",
            [
                (0, f"Value (mg/kg.sol) |{format_e(mg_per_kg, 12, 5)}| (tdspkg)"),
                (1, f"Value (mg/L)      |{format_e(mg_per_l, 12, 5)}| (tdspl)"),
            ],
            code,
        ),
        SEPARATOR,
    )


def electrical_balancing_lines(balance: NoBalance | BalanceOn) -> tuple[str, ...]:
    """
    Render the electrical balancing block, `iebal3`, with its trailing separator.

    The balancing species is written as `None` when no balancing is done.

    @param balance The electrical balancing option

    @return The lines of the block
    """
    name: Name = "None"
    match balance:
        case NoBalance():
            code = 0
        case BalanceOn(species=name):
            code = 1
        case _:
            assert_never(balance)

    return (
        *radio_group(
            "Electrical balancing option (iebal3):",
            [
                (0, "No balancing is done"),
                (1, f"Balance on species |{name.ljust(24)}| (uebal)"),
            ],
            code,
        ),
        SEPARATOR,
    )


def default_redox_constraint_lines(redox: O2Line | Pe | Eh | LogFO2 | Couple) -> tuple[str, ...]:
    """
    Render the default redox constraint block, `irdxc3`, with its trailing separator.

    The values of the options that are not selected are written as zero, and the
    couple as `None`.

    @param redox The default redox constraint

    @return The lines of the block
    """
    pe = 0.0
    eh = 0.0
    log_fo2 = 0.0
    couple: Name = "None"
    match redox:
        case O2Line():
            code = -3
        case Pe(value=pe):
            code = -2
        case Eh(volts=eh):
            code = -1
        case LogFO2(log_bars=log_fo2):
            code = 0
        case Couple(species=couple):
            code = 1
        case _:
            assert_never(redox)

    return (
        *radio_group(
            "Default redox constraint (irdxc3):",
            [
                (-3, "Use O2(g) line in the aqueous basis species block"),
                (-2, f"pe (pe units)      |{format_e(pe, 12, 5)}| (pei)"),
                (-1, f"Eh (volts)         |{format_e(eh, 12, 5)}| (ehi)"),
                (0, f"Log fO2 (log bars) |{format_e(log_fo2, 12, 5)}| (fo2lgi)"),
                (1, f"Couple (aux. sp.)  |{couple.ljust(24)}| (uredox)"),
            ],
            code,
        ),
        SEPARATOR,
    )


## The jflag strings of the ion pair constraints
ION_PAIR_JFLAG_STR = {
    IonPairKind.LOG_ACTIVITY_COMBO: "Log act combo",
    IonPairKind.LOG_MEAN_ACTIVITY: "Log mean act",
}

## The jflag strings of the constraints that take only a value
VALUE_CONSTRAINT_JFLAG_STR = {
    ValueConstraint.MOLALITY: "Molality",
    ValueConstraint.MOLARITY: "Molarity",
    ValueConstraint.MG_PER_L: "mg/L",
    ValueConstraint.MG_PER_KG_SOLUTION: "mg/kg.sol",
    ValueConstraint.ALK_EQ_PER_KG_WATER: "Alk., eq/kg.H2O",
    ValueConstraint.ALK_EQ_PER_L: "Alk., eq/L",
    ValueConstraint.ALK_EQ_PER_KG_SOLUTION: "Alk., eq/kg.sol",
    ValueConstraint.ALK_MG_PER_L_CACO3: "Alk., mg/L CaCO3",
    ValueConstraint.ALK_MG_PER_L_HCO3: "Alk., mg/L HCO3-",
    ValueConstraint.LOG_ACTIVITY: "Log activity",
    ValueConstraint.PX: "pX",
    ValueConstraint.PH: "pH",
    ValueConstraint.PHCL: "pHCl",
    ValueConstraint.PMH: "pmH",
    ValueConstraint.PMX: "pmX",
}


def render_basis_constraint(constraint: BasisConstraint) -> tuple[str, ...]:
    """
    Render the rows of a basis species and its constraint.

    Constraints that take no value are written with a value of zero.
    Heterogeneous equilibrium and ion pair constraints add a second row naming
    the phase or the counter-ion.

    @param constraint The basis species and its constraint

    @return One or two rows
    """
    value = 0.0
    ucospi: Name48 | None = None
    match constraint.constraint:
        case Suppressed():
            jflag = "Suppressed"
        case HomogeneousEquilibrium():
            jflag = "Homo. equil."
        case HeterogeneousEquilibrium(phase=ucospi, value=value):
            jflag = "Hetero. equil."
        case IonPairActivity(kind=kind, value=value, counter_ion=ucospi):
            jflag = ION_PAIR_JFLAG_STR[kind]
        case MakeNonBasis():
            jflag = "Make non-basis"
        case Valued(kind=kind, value=value):
            jflag = VALUE_CONSTRAINT_JFLAG_STR[kind]
        case _:
            assert_never(constraint.constraint)

    main = row(constraint.species.ljust(48), format_e(value, 12, 5), jflag)
    if ucospi is None:
        return (main,)
    return (main, row("->", ucospi.ljust(48), " (ucospi(n))"))


def aqueous_basis_lines(constraints: tuple[BasisConstraint, ...]) -> tuple[str, ...]:
    """
    Render the aqueous basis species block, with its trailing separator.

    @param constraints The basis species and their constraints

    @return The lines of the block
    """
    return (
        row("Aqueous Basis Species/Constraint Species".ljust(48), "Conc., etc.".ljust(12), "Units/Constraint"),
        row(" (uspeci(n)/ucospi(n))".ljust(48), " (covali(n))", "(ujf3(jflgi(n)))"),
        SEPARATOR,
        *(line for constraint in constraints for line in render_basis_constraint(constraint)),
        SEPARATOR,
    )


## The comments listing the valid jflag strings
CONSTRAINT_UNIT_LINES = (
    "* Valid jflag strings (ujf3(jflgi(n))) are:                                    *",
    "*    Suppressed          Molality            Molarity                          *",
    "*    mg/L                mg/kg.sol           Alk., eq/kg.H2O                   *",
    "*    Alk., eq/L          Alk., eq/kg.sol     Alk., mg/L CaCO3                  *",
    "*    Alk., mg/L HCO3-    Log activity        Log act combo                     *",
    "*    Log mean act        pX                  pH                                *",
    "*    pHCl                pmH                 pmX                               *",
    "*    Hetero. equil.      Homo. equil.        Make non-basis                    *",
    COMMENT_SEPARATOR,
)


def exchange_reaction_lines(
    reaction: str,
    log_k: tuple[float, str],
    delta_h: tuple[float, str],
    delta_v: tuple[float, str],
) -> tuple[str, ...]:
    """
    Render an exchange reaction and its parameter table, with its trailing separator.

    The reaction is written in 24 columns, so only its first 24 characters
    appear, although the compact format writes all 56.

    @param reaction The reaction
    @param log_k    The value of the equilibrium constant function and its units
    @param delta_h  The enthalpy of reaction and its units
    @param delta_v  The volume of reaction and its units

    @return The lines of the reaction
    """
    return (
        row(
            "--->",
            "Reaction".ljust(16),
            reaction.ljust(56)[:24],
            " (ugexr(i,j,n)",
        ),
        SEPARATOR,
        row(
            "----->",
            "Parameter".ljust(10),
            "Value".ljust(12),
            "Units".ljust(8),
            " (this is a table header)",
        ),
        SEPARATOR,
        row(
            "----->",
            "K func.".ljust(10),
            format_e(log_k[0], 12, 5),
            log_k[1].ljust(8),
            " (xlkgex(i,j,n), uxkgex(i,j,n))",
        ),
        row(
            "----->",
            "DelH0r".ljust(10),
            format_e(delta_h[0], 12, 5),
            delta_h[1].ljust(8),
            " (xhfgex(i,j,n), uhfgex(i,j,n))",
        ),
        row(
            "----->",
            "DelV0r".ljust(10),
            format_e(delta_v[0], 12, 5),
            delta_v[1].ljust(8),
            " (xvfgex(i,j,n), uvfgex(i,j,n))",
        ),
        SEPARATOR,
    )


## The comments listing the valid exchange model and units strings
ION_EXCHANGER_STRING_COMMENTS = (
    "* Valid exchange model strings (ugexmo(n)) are:                                *",
    "*    Vanselow                    Gapon                                         *",
    COMMENT_SEPARATOR,
    "* Valid units strings (uxkgex(i,j,n)/uhfgex(i,j,n)/uvfgex(i,j,n)) are:         *",
    "*    LogK/eq             kcal/eq             kJ/eq                             *",
    "*    cm3/eq                                                                    *",
    COMMENT_SEPARATOR,
)


def ion_exchanger_lines(ion_exchangers: tuple[IonExchanger, ...], force: bool) -> tuple[str, ...]:
    """
    Render the ion exchanger creation block, `net`, with its trailing separator.

    The advisory says that at least one creation block follows if there are any
    exchangers or `force` is set, even when none follow. If `force` is set and
    there are no exchangers, a placeholder creation block of `None` and zeros is
    written. The comments listing the valid exchange model and units strings
    follow if there are any exchangers or `force` is set.

    @param ion_exchangers The ion exchangers
    @param force          Whether to force at least one creation block into a
                          PICKUP file or converted input file, `qgexsh`

    @return The lines of the block
    """
    follows = (
        "at least one exchanger creation block follows"
        if force or ion_exchangers
        else "no exchanger creation blocks follow"
    )
    lines = [
        row("Create Ion Exchangers".ljust(23), " (net)"),
        SEPARATOR,
        row(f"Advisory: {follows} on this file."),
        row("Option: on further processing (writing a PICKUP file or running XCON3 on the"),
        row("present file), force the inclusion of at least one such block (qgexsh):"),
        row(choice(".true.", force, "")),
        SEPARATOR,
    ]

    for exchanger in ion_exchangers:
        lines += [
            row("Exchanger phase".ljust(16), exchanger.name.ljust(24), " (ugexp(n))"),
            SEPARATOR,
            row("->", "Mol. wt. (Z)".ljust(16), format_g(exchanger.molecular_weight, 12, 5), " (mwtges(n))"),
            SEPARATOR,
            row("->", "Exchange model".ljust(16), exchanger.model.value.ljust(24), " (ugexmo(n))"),
            SEPARATOR,
            row("->", "Ref. temp. (C)".ljust(16), format_g(exchanger.reference_temperature, 12, 5), " (tgexp(n))"),
            SEPARATOR,
        ]
        for site in exchanger.sites:
            lines += [
                row("->", "Exchange site".ljust(16), site.name.ljust(8), " (ugexj(j,n))"),
                SEPARATOR,
                row("--->", "Stoich. number".ljust(16), format_g(site.stoichiometry, 12, 5), " (cgexj(j,n))"),
                SEPARATOR,
                row("--->", "Electr. charge".ljust(16), format_g(site.charge, 12, 5), " (zgexj(j,n))"),
                SEPARATOR,
            ]
            for reaction in site.reactions:
                lines += exchange_reaction_lines(
                    reaction.reaction,
                    (reaction.log_k, reaction.log_k_units.value),
                    (reaction.delta_h, reaction.delta_h_units.value),
                    (reaction.delta_v, reaction.delta_v_units.value),
                )

    if force and not ion_exchangers:
        lines += [
            row("Exchanger phase".ljust(16), "None".ljust(24), " (ugexp(n))"),
            SEPARATOR,
            row("->", "Mol. wt. (Z)".ljust(16), format_g(0.0, 12, 5), " (mwtges(n))"),
            SEPARATOR,
            row("->", "Exchange model".ljust(16), "None".ljust(24), " (ugexmo(n))"),
            SEPARATOR,
            row("->", "Ref. temp. (C)".ljust(16), format_g(0.0, 12, 5), " (tgexp(n))"),
            SEPARATOR,
            row("->", "Exchange site".ljust(16), "None".ljust(8), " (ugexj(j,n))"),
            SEPARATOR,
            row("--->", "Stoich. number".ljust(16), format_g(0.0, 12, 5), " (cgexj(j,n))"),
            SEPARATOR,
            row("--->", "Electr. charge".ljust(16), format_g(0.0, 12, 5), " (zgexj(j,n))"),
            SEPARATOR,
            *exchange_reaction_lines("None", (0.0, "None"), (0.0, "None"), (0.0, "None")),
        ]

    if force or ion_exchangers:
        lines += ION_EXCHANGER_STRING_COMMENTS

    return tuple(lines)


## The lines written in place of an empty list of ion exchanger compositions
EXCHANGER_COMPOSITION_PLACEHOLDER = (
    row("Exchanger phase".ljust(16), "None".ljust(24), " (ugexpi(n))"),
    SEPARATOR,
    row("->", "Moles/kg.H2O".ljust(16), format_g(0.0, 12, 5), " (cgexpi(n))"),
    SEPARATOR,
    row("->", "Exchange site".ljust(16), "None".ljust(8), " (ugexji(j,n))"),
    SEPARATOR,
    row("--->", "Exchange species".ljust(24), "Eq. frac.".ljust(12), " (this is a table header)"),
    SEPARATOR,
    row("--->", "None".ljust(24), format_e(0.0, 12, 5), " (ugexsi(i,j,n), egexsi(i,j,n))"),
    SEPARATOR,
)


def exchanger_composition_lines(compositions: tuple[ExchangerComposition, ...]) -> tuple[str, ...]:
    """
    Render the ion exchanger composition block, `neti`, with its trailing separator.

    The species on each site are written as equivalent fractions. An empty block
    is written as a placeholder composition of `None` and zeros.

    @param compositions The ion exchanger compositions

    @return The lines of the block
    """
    lines = [row("Ion Exchanger Compositions".ljust(32), " (neti)"), SEPARATOR]
    for composition in compositions:
        lines += [
            row("Exchanger phase".ljust(16), composition.exchanger.ljust(24), " (ugexpi(n))"),
            SEPARATOR,
            row("->", "Moles/kg.H2O".ljust(16), format_g(composition.moles_per_kg_water, 12, 5), " (cgexpi(n))"),
            SEPARATOR,
        ]
        for site in composition.sites:
            lines += [
                row("->", "Exchange site".ljust(16), site.site.ljust(8), " (ugexji(j,n))"),
                SEPARATOR,
                row("--->", "Exchange species".ljust(24), "Eq. frac.".ljust(12), " (this is a table header)"),
                SEPARATOR,
                *(
                    row(
                        "--->",
                        species.name.ljust(24),
                        format_e(species.fraction, 12, 5),
                        " (ugexsi(i,j,n), egexsi(i,j,n))",
                    )
                    for species in site.species
                ),
                SEPARATOR,
            ]
    if not compositions:
        lines += EXCHANGER_COMPOSITION_PLACEHOLDER
    return tuple(lines)


## The composition written in place of an empty list of solid solution compositions
EMPTY_SOLID_SOLUTION_COMPOSITION = SolidSolutionComposition(
    solid_solution="None",
    end_members=(ComponentFraction(name="None", fraction=0.0),),
)


def solid_solution_composition_lines(compositions: tuple[SolidSolutionComposition, ...]) -> tuple[str, ...]:
    """
    Render the solid solution composition block, `nxti`, with its trailing separator.

    An empty block is written as a placeholder composition of `None` and zeros.

    @param compositions The solid solution compositions

    @return The lines of the block
    """
    lines = [row("Solid Solution Compositions".ljust(32), " (nxti)"), SEPARATOR]
    for composition in compositions or (EMPTY_SOLID_SOLUTION_COMPOSITION,):
        lines.extend(
            [
                row("Solid Solution".ljust(24), composition.solid_solution.ljust(24), " (usoli(n))"),
                SEPARATOR,
                row("->", "Component".ljust(24), "Mole frac.".ljust(12), " (this is a table header)"),
                SEPARATOR,
                *(
                    row(
                        "->",
                        end_member.name.ljust(24),
                        format_e(end_member.fraction, 12, 5),
                        " (umemi(i,n), xbari(i,n))",
                    )
                    for end_member in composition.end_members
                ),
                SEPARATOR,
            ]
        )
    return tuple(lines)


def alter_suppress_line(alter_suppress: AlterSuppress | None) -> str:
    """
    Render a row of the alter/suppress table.

    A `Suppress` option is written with a value of zero.

    @param alter_suppress The alter/suppress option, or `None` for the
                          placeholder row of an empty table

    @return The row
    """
    value = 0.0
    match alter_suppress:
        case AugmentG(species=species, value=value):
            option = "AugmentG"
        case AugmentLogK(species=species, value=value):
            option = "AugmentLogK"
        case ReplaceLogK(species=species, value=value):
            option = "Replace"
        case Suppress(species=species):
            option = "Suppress"
        case None:
            species = "None"
            option = "None"
        case _:
            assert_never(alter_suppress)

    return row(species.ljust(48), option.ljust(16), format_e(value, 12, 5))


def alter_suppress_lines(alter_suppress: tuple[AlterSuppress, ...]) -> tuple[str, ...]:
    """
    Render the alter/suppress block, `nxmod`, with its trailing separator.

    An empty table is written as a single placeholder row.

    @param alter_suppress The alter/suppress options

    @return The lines of the block
    """
    return (
        row("Alter/Suppress Options".ljust(24), " (nxmod)"),
        SEPARATOR,
        row("Species".ljust(48), "Option".ljust(16), "Alter value"),
        row(" (uxmod(n))".ljust(48), "(ukxm(kxmod(n)))", " (xlkmod(n))"),
        SEPARATOR,
        *(alter_suppress_line(a) for a in alter_suppress or (None,)),
        SEPARATOR,
    )


## The comments listing the valid alter/suppress strings
ALTER_SUPPRESS_STRING_LINES = (
    "* Valid alter/suppress strings (ukxm(kxmod(n))) are:                           *",
    "*    Suppress            Replace             AugmentLogK                       *",
    "*    AugmentG                                                                  *",
    COMMENT_SEPARATOR,
)

## The choices of `iopt(4)`, whether to ignore or permit solid solutions
SOLID_SOLUTION_LABELS = [
    (SolidSolutions.IGNORE, "Ignore"),
    (SolidSolutions.PERMIT, "Permit"),
]

## The choices of `iopt(11)`, auto basis switching in pre-Newton-Raphson optimization
AUTO_BASIS_SWITCHING_LABELS = [
    (Toggle.OFF, "Turn off"),
    (Toggle.ON, "Turn on"),
]

## The choices of `iopt(17)`, whether to write a PICKUP file
PICKUP_FILE_LABELS = [
    (PickupFile.NONE, "Don't write a PICKUP file"),
    (PickupFile.WRITE, "Write a PICKUP file"),
]

## The choices of `iopt(19)`, the kind of PICKUP file to write
ADVANCED_PICKUP_FILE_LABELS = [
    (Eq3AdvancedPickup.NORMAL, "Write a normal EQ3NR PICKUP file"),
    (Eq3AdvancedPickup.QUARTZ_RELATIVE, "Write an EQ6 INPUT file with Quartz dissolving, relative rate law"),
    (Eq3AdvancedPickup.ALBITE_TST, "Write an EQ6 INPUT file with Albite dissolving, TST rate law"),
    (Eq3AdvancedPickup.FLUID_MIXING, "Write an EQ6 INPUT file with Fluid 1 set up for fluid mixing"),
]


@functools.cache
def model_option_lines(options: Eq3ModelOptions) -> tuple[str, ...]:
    """
    Render the model option switch block, `iopt`, with its trailing separator.

    The result is cached for each set of options.

    @param options The model option switches

    @return The lines of the block
    """
    return (
        row('Iopt Model Option Switches ("( 0)" marks default choices)'),
        SEPARATOR,
        *radio_group("iopt(4) - Solid Solutions:", SOLID_SOLUTION_LABELS, options.solid_solutions),
        SEPARATOR,
        *radio_group(
            "iopt(11) - Auto Basis Switching in pre-N-R Optimization:",
            AUTO_BASIS_SWITCHING_LABELS,
            options.auto_basis_switching,
        ),
        SEPARATOR,
        *radio_group("iopt(17) - PICKUP File Options:", PICKUP_FILE_LABELS, options.pickup_file),
        SEPARATOR,
        *radio_group(
            "iopt(19) - Advanced EQ3NR PICKUP File Options:",
            ADVANCED_PICKUP_FILE_LABELS,
            options.advanced_pickup,
        ),
        SEPARATOR,
    )


## The choices of `iopg(1)`, the activity coefficient model
ACTIVITY_MODEL_LABELS = [
    (ActivityModel.DAVIES, "The Davies equation"),
    (ActivityModel.B_DOT, "The B-dot equation"),
    (ActivityModel.PITZER, "Pitzer's equations"),
    (ActivityModel.HC_DH, "HC + DH equations"),
]

## The choices of `iopg(2)`, the pH scale
PH_SCALE_LABELS = [
    (PhScale.INTERNAL, '"Internal" pH scale (no rescaling)'),
    (PhScale.NBS, "NBS pH scale (uses the Bates-Guggenheim equation)"),
    (PhScale.MESMER, "Mesmer pH scale (numerically, pH = -log m(H+))"),
]


@functools.cache
def activity_option_lines(options: ActivityOptions) -> tuple[str, ...]:
    """
    Render the activity coefficient option switch block, `iopg`, with its trailing separator.

    The result is cached for each set of options.

    @param options The activity coefficient option switches

    @return The lines of the block
    """
    return (
        row('Iopg Activity Coefficient Option Switches ("( 0)" marks default choices)'),
        SEPARATOR,
        *radio_group("iopg(1) - Aqueous Species Activity Coefficient Model:", ACTIVITY_MODEL_LABELS, options.model),
        SEPARATOR,
        *radio_group(
            "iopg(2) - Choice of pH Scale (Rescales Activity Coefficients):",
            PH_SCALE_LABELS,
            options.ph_scale,
        ),
        SEPARATOR,
    )


## The choices of the print options that are off or on, `iopr(1)`, `iopr(3)` and `iopr(9)`
PRINT_TOGGLE_LABELS = [
    (False, "Don't print"),
    (True, "Print"),
]

## The choices of `iopr(2)`, which reaction data to print
PRINT_REACTIONS_LABELS = [
    (PrintReactions.NONE, "Don't print"),
    (PrintReactions.REACTIONS, "Print the reactions"),
    (PrintReactions.LOG_K, "Print the reactions and log K values"),
    (PrintReactions.ALL_DATA, "Print the reactions, log K values, and associated data"),
]

## The choices of `iopr(4)`, which species to include in the concentration table
PRINT_CONCENTRATIONS_LABELS = [
    (PrintConcentrations.ABOVE_1E_8, "Omit species with molalities < 1.e-8"),
    (PrintConcentrations.ABOVE_1E_12, "Omit species with molalities < 1.e-12"),
    (PrintConcentrations.ABOVE_1E_20, "Omit species with molalities < 1.e-20"),
    (PrintConcentrations.ABOVE_1E_100, "Omit species with molalities < 1.e-100"),
    (PrintConcentrations.ALL, "Include all species"),
]

## The choices of `iopr(5)`, which activity ratios to print
PRINT_ACTIVITY_RATIOS_LABELS = [
    (PrintActivityRatios.NONE, "Don't print"),
    (PrintActivityRatios.CATIONS, "Print cation/H+ activity ratios only"),
    (PrintActivityRatios.CATIONS_ANIONS, "Print cation/H+ and anion/H+ activity ratios"),
    (PrintActivityRatios.IONS_NEUTRALS, "Print ion/H+ activity ratios and neutral species activities"),
]

## The choices of `iopr(6)`, which mass balance percentages to print
PRINT_MASS_BALANCE_LABELS = [
    (PrintMassBalances.NONE, "Don't print"),
    (PrintMassBalances.MAJOR, "Print those species comprising at least 99% of each mass balance"),
    (PrintMassBalances.ALL, "Print all contributing species"),
]

## The choices of `iopr(7)`, which saturation indices and affinities to print
PRINT_SATURATION_LABELS = [
    (PrintSaturation.NONE, "Don't print"),
    (PrintSaturation.WITHIN_10_KCAL, "Print, omitting those phases undersaturated by more than 10 kcal"),
    (PrintSaturation.ALL, "Print for all phases"),
]

## The choices of `iopr(8)`, whether to print fugacities, whose codes are -1 and 0
PRINT_FUGACITIES_LABELS = [
    (-1, "Don't print"),
    (0, "Print"),
]

## The choices of `iopr(10)`, how to tabulate the Pitzer interaction coefficients
PRINT_PITZER_LABELS = [
    (PrintPitzer.NONE, "Don't print"),
    (PrintPitzer.SUMMARY, "Print a summary tabulation"),
    (PrintPitzer.DETAILED, "Print a more detailed tabulation"),
]

## The choices of `iopr(17)`, the format of the PICKUP file
PICKUP_FORMAT_LABELS = [
    (PickupFormat.SAME_AS_INPUT, "Use the format of the INPUT file"),
    (PickupFormat.COMPACT, 'Use "W" format'),
    (PickupFormat.MENU, 'Use "D" format'),
]


@functools.cache
def print_option_lines(options: PrintOptions) -> tuple[str, ...]:
    """
    Render the print option switch block, `iopr`, with its trailing separator.

    The result is cached for each set of options.

    @param options The print option switches

    @return The lines of the block
    """
    return (
        row('Iopr Print Option Switches ("( 0)" marks default choices)'),
        SEPARATOR,
        *radio_group("iopr(1) - Print All Species Read from the Data File:", PRINT_TOGGLE_LABELS, options.species),
        SEPARATOR,
        *radio_group("iopr(2) - Print All Reactions:", PRINT_REACTIONS_LABELS, options.reactions),
        SEPARATOR,
        *radio_group(
            "iopr(3) - Print the Aqueous Species Hard Core Diameters:",
            PRINT_TOGGLE_LABELS,
            options.hard_core_diameters,
        ),
        SEPARATOR,
        *radio_group(
            "iopr(4) - Print a Table of Aqueous Species Concentrations, Activities, etc.:",
            PRINT_CONCENTRATIONS_LABELS,
            options.concentrations,
        ),
        SEPARATOR,
        *radio_group(
            "iopr(5) - Print a Table of Aqueous Species/H+ Activity Ratios:",
            PRINT_ACTIVITY_RATIOS_LABELS,
            options.activity_ratios,
        ),
        SEPARATOR,
        *radio_group(
            "iopr(6) - Print a Table of Aqueous Mass Balance Percentages:",
            PRINT_MASS_BALANCE_LABELS,
            options.mass_balance_percentages,
        ),
        SEPARATOR,
        *radio_group(
            "iopr(7) - Print Tables of Saturation Indices and Affinities:",
            PRINT_SATURATION_LABELS,
            options.saturation_indices,
        ),
        SEPARATOR,
        *radio_group(
            "iopr(8) - Print a Table of Fugacities:",
            PRINT_FUGACITIES_LABELS,
            0 if options.fugacities else -1,
        ),
        SEPARATOR,
        *radio_group(
            "iopr(9) - Print a Table of Mean Molal Activity Coefficients:",
            PRINT_TOGGLE_LABELS,
            options.mean_activity_coefficients,
        ),
        SEPARATOR,
        *radio_group(
            "iopr(10) - Print a Tabulation of the Pitzer Interaction Coefficients:",
            PRINT_PITZER_LABELS,
            options.pitzer_coefficients,
        ),
        SEPARATOR,
        *radio_group('iopr(17) - PICKUP file format ("W" or "D"):', PICKUP_FORMAT_LABELS, options.pickup_format),
        SEPARATOR,
    )


## The choices of `iodb(1)`, which general diagnostic messages to print
DEBUG_GENERAL_LABELS = [
    (DebugGeneral.NONE, "Don't print"),
    (DebugGeneral.LEVEL_1, "Print Level 1 diagnostic messages"),
    (DebugGeneral.LEVEL_2, "Print Level 1 and Level 2 diagnostic messages"),
]

## The choices of `iodb(3)`, how much pre-Newton-Raphson optimization information to print
DEBUG_PRE_NR_LABELS = [
    (DebugDetail4.NONE, "Don't print"),
    (DebugDetail4.SUMMARY, "Print summary information"),
    (DebugDetail4.DETAILED, "Print detailed information (including the beta and del vectors)"),
    (DebugDetail4.MORE_DETAILED, "Print more detailed information (including matrix equations)"),
    (DebugDetail4.MOST, "Print most detailed information (including activity coefficients)"),
]

## The choices of `iodb(4)`, how much Newton-Raphson iteration information to print
DEBUG_NR_LABELS = [
    (DebugDetail4.NONE, "Don't print"),
    (DebugDetail4.SUMMARY, "Print summary information"),
    (DebugDetail4.DETAILED, "Print detailed information (including the beta and del vectors)"),
    (DebugDetail4.MORE_DETAILED, "Print more detailed information (including the Jacobian)"),
    (DebugDetail4.MOST, "Print most detailed information (including activity coefficients)"),
]

## The choices of `iodb(6)`, how much hypothetical affinity information to print
DEBUG_AFFINITY_LABELS = [
    (DebugDetail2.NONE, "Don't print"),
    (DebugDetail2.SUMMARY, "Print summary information"),
    (DebugDetail2.DETAILED, "Print detailed information"),
]


@functools.cache
def debug_option_lines(options: Eq3DebugOptions) -> tuple[str, ...]:
    """
    Render the debugging print option switch block, `iodb`, with its trailing separator.

    The result is cached for each set of options.

    @param options The debugging print option switches

    @return The lines of the block
    """
    return (
        row('Iodb Debugging Print Option Switches ("( 0)" marks default choices)'),
        SEPARATOR,
        *radio_group("iodb(1) - Print General Diagnostic Messages:", DEBUG_GENERAL_LABELS, options.general),
        SEPARATOR,
        *radio_group(
            "iodb(3) - Print Pre-Newton-Raphson Optimization Information:",
            DEBUG_PRE_NR_LABELS,
            options.pre_nr,
        ),
        SEPARATOR,
        *radio_group("iodb(4) - Print Newton-Raphson Iteration Information:", DEBUG_NR_LABELS, options.nr),
        SEPARATOR,
        *radio_group(
            "iodb(6) - Print Details of Hypothetical Affinity Calculations:",
            DEBUG_AFFINITY_LABELS,
            options.hypothetical_affinity,
        ),
        SEPARATOR,
    )


def numerical_parameter_lines(numerics: Eq3Numerics) -> tuple[str, ...]:
    """
    Render the numerical parameter block, with its trailing separator.

    @param numerics The numerical parameters

    @return The lines of the block

    @note The maximum number of iterations is written in 3 columns, so a value
          outside -99..999 makes its line longer than 80 characters.
    """
    itermx = " " + format_i(numerics.max_iterations, 3) + " " * 8
    return (
        row("Numerical Parameters"),
        SEPARATOR,
        row(" Beta convergence tolerance".ljust(33), format_e(numerics.beta_tolerance, 12, 5), " (tolbt)"),
        row(" Del convergence tolerance".ljust(33), format_e(numerics.del_tolerance, 12, 5), " (toldl)"),
        row(" Max. Number of N-R Iterations".ljust(33), itermx, " (itermx)"),
        SEPARATOR,
    )


def problem_lines(problem: Eq3Problem) -> tuple[str, ...]:
    """
    Render an EQ3NR problem.

    @param problem The problem

    @return The lines of the problem, from its leading separator to the
            separator after `End of problem`

    @note Title lines are written as given, so a title line longer than 78
          characters makes its line longer than 80 characters.
    """
    return (
        SEPARATOR,
        row(" Title".ljust(24), " (utitl(n))"),
        SEPARATOR,
        *(row(line) for line in problem.title.split("\n")),
        SEPARATOR,
        *basis_switch_lines(
            problem.special_basis_switches,
            title="Special Basis Switches (for model definition only)",
            var="sbsw",
        ),
        row("Temperature (C)".ljust(24), format_e(problem.temperature, 12, 5), " (tempc)"),
        SEPARATOR,
        *pressure_option_lines(problem.pressure),
        row("Density (g/cm3)".ljust(24), format_e(problem.density, 12, 5), " (rho)"),
        SEPARATOR,
        *tds_lines(problem.tds),
        *electrical_balancing_lines(problem.electrical_balance),
        *default_redox_constraint_lines(problem.redox),
        *aqueous_basis_lines(problem.basis_species),
        *CONSTRAINT_UNIT_LINES,
        *ion_exchanger_lines(problem.ion_exchangers, problem.force_exchanger_block),
        *exchanger_composition_lines(problem.exchanger_compositions),
        *solid_solution_composition_lines(problem.solid_solution_compositions),
        *alter_suppress_lines(problem.alter_suppress),
        *ALTER_SUPPRESS_STRING_LINES,
        *model_option_lines(problem.model_options),
        *activity_option_lines(problem.activity_options),
        *print_option_lines(problem.print_options),
        *debug_option_lines(problem.debug_options),
        *numerical_parameter_lines(problem.numerics),
        *basis_switch_lines(
            problem.ordinary_basis_switches,
            title="Ordinary Basis Switches (for numerical purposes only)",
            var="obsw",
        ),
        row("Sat. flag tolerance".ljust(24), format_e(problem.saturation_tolerance, 12, 5), " (tolspf)"),
        SEPARATOR,
        row("Aq. Phase Scale Factor".ljust(24), format_e(problem.aqueous_scale_factor, 12, 5), " (scamas)"),
        SEPARATOR,
        row("End of problem"),
        SEPARATOR,
    )


def render_eq3(eq3: Eq3Input) -> str:
    """
    Render an EQ3NR input file in menu format.

    Stacked problems are written one after another.

    @param eq3 The input file

    @return The text of the file, with a newline after every line
    """
    return "\n".join(line for problem in eq3.problems for line in problem_lines(problem)) + "\n"


__all__ = ["render_eq3"]
