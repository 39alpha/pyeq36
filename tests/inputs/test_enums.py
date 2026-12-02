"""
Test the option-switch enums and structs, and the other enums of the input file model, `eq36.inputs.enums`.

The integer values are the Fortran codes, taken from the menu-format writers (`wr3d8`, `wr6d8`) and, for the jflag
codes, `include/eqlib/eqlj8d.h`. The string values are the strings written in the input files.
"""

from __future__ import annotations

from enum import Enum, IntEnum

import msgspec
import pytest

from eq36.inputs.enums import (
    ActivityModel,
    ActivityOptions,
    BackupFile,
    CalculationalMode,
    CorrectorMode,
    DebugDetail1,
    DebugDetail2,
    DebugDetail4,
    DebugGeneral,
    EnthalpyUnits,
    Eq3AdvancedPickup,
    Eq3DebugOptions,
    Eq3ModelOptions,
    Eq6AdvancedPickup,
    Eq6DebugOptions,
    Eq6ModelOptions,
    ExchangeModel,
    InputFormat,
    IonPairKind,
    KineticMode,
    LogKUnits,
    PhaseBoundarySearch,
    PhScale,
    PhysicalSystem,
    PickupFile,
    PickupFormat,
    PrintActivityRatios,
    PrintConcentrations,
    PrintMassBalances,
    PrintOptions,
    PrintPitzer,
    PrintReactions,
    PrintSaturation,
    ReactantStatus,
    SolidSolutions,
    TabFile,
    Toggle,
    ValueConstraint,
    VolumeUnits,
)

## The integer-valued enums and the names and Fortran codes of their members
INT_ENUMS: list[tuple[type[IntEnum], dict[str, int]]] = [
    (SolidSolutions, {"IGNORE": 0, "PERMIT": 1}),
    (Toggle, {"OFF": 0, "ON": 1}),
    (PickupFile, {"NONE": -1, "WRITE": 0}),
    (Eq3AdvancedPickup, {"NORMAL": 0, "QUARTZ_RELATIVE": 1, "ALBITE_TST": 2, "FLUID_MIXING": 3}),
    (PhysicalSystem, {"CLOSED": 0, "TITRATION": 1, "FLOW_THROUGH": 2}),
    (KineticMode, {"REACTION_PROGRESS": 0, "TIME": 1}),
    (PhaseBoundarySearch, {"SEARCH_AND_CONSTRAIN": 0, "SEARCH_AND_PRINT": 1, "NONE": 2}),
    (CalculationalMode, {"NORMAL": 0, "ECONOMY": 1, "SUPER_ECONOMY": 2}),
    (CorrectorMode, {"STIFF_AND_SIMPLE": 0, "SIMPLE": 1, "STIFF": 2, "NONE": 3}),
    (BackupFile, {"NONE": -1, "WRITE": 0, "SEQUENTIAL": 1}),
    (TabFile, {"NONE": -1, "WRITE": 0, "PREPEND_TABX": 1}),
    (Eq6AdvancedPickup, {"NORMAL": 0, "FLUID_MIXING": 1}),
    (ActivityModel, {"DAVIES": -1, "B_DOT": 0, "PITZER": 1, "HC_DH": 2}),
    (PhScale, {"INTERNAL": -1, "NBS": 0, "MESMER": 1}),
    (PrintReactions, {"NONE": 0, "REACTIONS": 1, "LOG_K": 2, "ALL_DATA": 3}),
    (
        PrintConcentrations,
        {"ABOVE_1E_8": -3, "ABOVE_1E_12": -2, "ABOVE_1E_20": -1, "ABOVE_1E_100": 0, "ALL": 1},
    ),
    (PrintActivityRatios, {"NONE": 0, "CATIONS": 1, "CATIONS_ANIONS": 2, "IONS_NEUTRALS": 3}),
    (PrintMassBalances, {"NONE": -1, "MAJOR": 0, "ALL": 1}),
    (PrintSaturation, {"NONE": -1, "WITHIN_10_KCAL": 0, "ALL": 1}),
    (PrintPitzer, {"NONE": 0, "SUMMARY": 1, "DETAILED": 2}),
    (PickupFormat, {"SAME_AS_INPUT": 0, "COMPACT": 1, "MENU": 2}),
    (DebugGeneral, {"NONE": 0, "LEVEL_1": 1, "LEVEL_2": 2}),
    (DebugDetail1, {"NONE": 0, "SUMMARY": 1}),
    (DebugDetail2, {"NONE": 0, "SUMMARY": 1, "DETAILED": 2}),
    (DebugDetail4, {"NONE": 0, "SUMMARY": 1, "DETAILED": 2, "MORE_DETAILED": 3, "MOST": 4}),
    (
        ReactantStatus,
        {"REACTING": 0, "SATURATED_REACTING": -1, "EXHAUSTED": 1, "SATURATED_NOT_REACTING": 2},
    ),
    (
        ValueConstraint,
        {
            "MOLALITY": 0,
            "MOLARITY": 1,
            "MG_PER_L": 2,
            "MG_PER_KG_SOLUTION": 3,
            "ALK_EQ_PER_KG_WATER": 7,
            "ALK_EQ_PER_L": 8,
            "ALK_EQ_PER_KG_SOLUTION": 9,
            "ALK_MG_PER_L_CACO3": 10,
            "ALK_MG_PER_L_HCO3": 11,
            "LOG_ACTIVITY": 16,
            "PX": 19,
            "PH": 20,
            "PHCL": 21,
            "PMH": 22,
            "PMX": 23,
        },
    ),
    (IonPairKind, {"LOG_ACTIVITY_COMBO": 17, "LOG_MEAN_ACTIVITY": 18}),
]

## The string-valued enums and the names and file strings of their members
STR_ENUMS: list[tuple[type[Enum], dict[str, str]]] = [
    (InputFormat, {"MENU": "D", "COMPACT": "W"}),
    (ExchangeModel, {"VANSELOW": "Vanselow", "GAPON": "Gapon"}),
    (LogKUnits, {"LOG_K": "LogK/eq", "KCAL": "kcal/eq", "KJ": "kJ/eq"}),
    (EnthalpyUnits, {"KCAL": "kcal/eq", "KJ": "kJ/eq"}),
    (VolumeUnits, {"CM3": "cm3/eq"}),
]

## The value of an option-switch struct field
Option = IntEnum | bool

## The option-switch structs and their default field values, which are the "( 0)" choices
OPTION_STRUCTS: list[tuple[type[msgspec.Struct], dict[str, Option]]] = [
    (
        Eq3ModelOptions,
        {
            "solid_solutions": SolidSolutions.IGNORE,
            "auto_basis_switching": Toggle.OFF,
            "pickup_file": PickupFile.WRITE,
            "advanced_pickup": Eq3AdvancedPickup.NORMAL,
        },
    ),
    (
        Eq6ModelOptions,
        {
            "physical_system": PhysicalSystem.CLOSED,
            "kinetic_mode": KineticMode.REACTION_PROGRESS,
            "phase_boundaries": PhaseBoundarySearch.SEARCH_AND_CONSTRAIN,
            "solid_solutions": SolidSolutions.IGNORE,
            "clear_es_input": False,
            "clear_es_initial": False,
            "clear_es_end": False,
            "clear_prs_input": False,
            "clear_prs_end": False,
            "auto_basis_switching": Toggle.OFF,
            "auto_basis_switching_after_nr": Toggle.OFF,
            "calculational_mode": CalculationalMode.NORMAL,
            "corrector_mode": CorrectorMode.STIFF_AND_SIMPLE,
            "suppress_redox": False,
            "backup_file": BackupFile.WRITE,
            "pickup_file": PickupFile.WRITE,
            "tab_file": TabFile.WRITE,
            "advanced_pickup": Eq6AdvancedPickup.NORMAL,
        },
    ),
    (
        ActivityOptions,
        {
            "model": ActivityModel.B_DOT,
            "ph_scale": PhScale.NBS,
        },
    ),
    (
        PrintOptions,
        {
            "species": False,
            "reactions": PrintReactions.NONE,
            "hard_core_diameters": False,
            "concentrations": PrintConcentrations.ABOVE_1E_100,
            "activity_ratios": PrintActivityRatios.NONE,
            "mass_balance_percentages": PrintMassBalances.MAJOR,
            "saturation_indices": PrintSaturation.WITHIN_10_KCAL,
            "fugacities": True,
            "mean_activity_coefficients": False,
            "pitzer_coefficients": PrintPitzer.NONE,
            "pickup_format": PickupFormat.SAME_AS_INPUT,
        },
    ),
    (
        Eq3DebugOptions,
        {
            "general": DebugGeneral.NONE,
            "pre_nr": DebugDetail4.NONE,
            "nr": DebugDetail4.NONE,
            "hypothetical_affinity": DebugDetail2.NONE,
        },
    ),
    (
        Eq6DebugOptions,
        {
            "general": DebugGeneral.NONE,
            "kinetics": DebugGeneral.NONE,
            "pre_nr": DebugDetail4.NONE,
            "nr": DebugDetail4.NONE,
            "step_size": DebugDetail2.NONE,
            "hypothetical_affinity": DebugDetail2.NONE,
            "search": DebugDetail1.NONE,
            "ode_corrector": DebugDetail2.NONE,
        },
    ),
]


def other_member(member: IntEnum) -> IntEnum:
    """
    Find a member of an enum other than the given one.

    @param member A member of the enum

    @return The first other member of the enum

    @throws StopIteration if the enum has only one member
    """
    members: list[IntEnum] = list(type(member))
    return next(other for other in members if other != member)


@pytest.mark.parametrize(("enum", "members"), [pytest.param(e, m, id=e.__name__) for e, m in INT_ENUMS])
def test_int_enum_members(enum: type[IntEnum], members: dict[str, int]) -> None:
    """
    Check that an integer-valued enum is an `IntEnum` with exactly the expected members and Fortran codes.

    @param enum    The enum
    @param members The expected names and codes of its members
    """
    assert issubclass(enum, IntEnum)
    assert {member.name: member.value for member in enum} == members


@pytest.mark.parametrize(("enum", "members"), [pytest.param(e, m, id=e.__name__) for e, m in STR_ENUMS])
def test_str_enum_members(enum: type[Enum], members: dict[str, str]) -> None:
    """
    Check that a string-valued enum has exactly the expected members, each equal to the string written in the files.

    @param enum    The enum
    @param members The expected names and strings of its members
    """
    assert all(isinstance(member, str) for member in enum)
    assert {member.name: member for member in enum} == members


@pytest.mark.parametrize(("struct", "defaults"), [pytest.param(s, d, id=s.__name__) for s, d in OPTION_STRUCTS])
def test_option_struct_defaults(struct: type[msgspec.Struct], defaults: dict[str, Option]) -> None:
    """
    Check that an option-switch struct has exactly the expected fields, each defaulting to its "( 0)" choice.

    @param struct   The option-switch struct
    @param defaults The expected fields and their default values
    """
    assert msgspec.structs.asdict(struct()) == defaults


@pytest.mark.parametrize(("struct", "defaults"), [pytest.param(s, d, id=s.__name__) for s, d in OPTION_STRUCTS])
def test_option_struct_is_frozen(struct: type[msgspec.Struct], defaults: dict[str, Option]) -> None:
    """
    Check that an option-switch struct is frozen, so it is hashable and can key the renderers' caches.

    @param struct   The option-switch struct
    @param defaults The expected fields and their default values
    """
    options = struct()
    with pytest.raises(AttributeError):
        setattr(options, next(iter(defaults)), None)
    assert hash(options) == hash(struct())


@pytest.mark.parametrize(("struct", "defaults"), [pytest.param(s, d, id=s.__name__) for s, d in OPTION_STRUCTS])
def test_option_struct_is_keyword_only(struct: type[msgspec.Struct], defaults: dict[str, Option]) -> None:
    """
    Check that an option-switch struct's fields can only be given by keyword.

    @param struct   The option-switch struct
    @param defaults The expected fields and their default values
    """
    with pytest.raises(TypeError):
        _ = struct(*defaults.values())


@pytest.mark.parametrize(("struct", "defaults"), [pytest.param(s, d, id=s.__name__) for s, d in OPTION_STRUCTS])
def test_option_struct_json_round_trip(struct: type[msgspec.Struct], defaults: dict[str, Option]) -> None:
    """
    Check that an option-switch struct with non-default choices survives a round trip through JSON.

    Each enum field is set to its first non-default member and each `bool` field is negated, so that no field has its
    default.

    @param struct   The option-switch struct
    @param defaults The expected fields and their default values
    """
    changed = {
        name: (not value) if isinstance(value, bool) else other_member(value) for name, value in defaults.items()
    }

    options = struct(**changed)
    assert msgspec.json.decode(msgspec.json.encode(options), type=struct) == options
