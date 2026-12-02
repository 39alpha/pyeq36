"""
Test the EQ3NR input file model, `eq36.inputs.eq3`.

The example values are taken from the menu-format test corpus, for example the basis species of `j13wsf.3i`.
"""

from __future__ import annotations

import msgspec
import pytest

from eq36.inputs.common import (
    BasisSwitch,
    ComponentFraction,
    ConstantPressure,
    DataFileCurve,
    ExchangerComposition,
    ExchangeReaction,
    ExchangeSite,
    IonExchanger,
    SiteComposition,
    SolidSolutionComposition,
    Suppress,
)
from eq36.inputs.enums import (
    ActivityModel,
    ActivityOptions,
    DebugGeneral,
    EnthalpyUnits,
    Eq3AdvancedPickup,
    Eq3DebugOptions,
    Eq3ModelOptions,
    ExchangeModel,
    IonPairKind,
    LogKUnits,
    PrintOptions,
    PrintReactions,
    SolidSolutions,
    ValueConstraint,
    VolumeUnits,
)
from eq36.inputs.eq3 import (
    BalanceOn,
    BasisConstraint,
    Constraint,
    Couple,
    Eh,
    Eq3Input,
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

## The TDS options
Tds = TdsPerKgSolution | TdsPerLiter

## The electrical balancing options
ElectricalBalance = NoBalance | BalanceOn

## The default redox constraint options
Redox = O2Line | Pe | Eh | LogFO2 | Couple

## The basis species of `j13wsf.3i`, abridged, with one example of each other kind of constraint
BASIS_SPECIES = (
    BasisConstraint(species="Na+", constraint=Valued(kind=ValueConstraint.MG_PER_L, value=45.8)),
    BasisConstraint(species="H+", constraint=Valued(kind=ValueConstraint.PH, value=7.41)),
    BasisConstraint(species="HCO3-", constraint=Valued(kind=ValueConstraint.MG_PER_L, value=140.4)),
    BasisConstraint(species="Am+++", constraint=Valued(kind=ValueConstraint.MOLALITY, value=1e-12)),
    BasisConstraint(species="O2(g)", constraint=HeterogeneousEquilibrium(phase="O2(g)", value=-0.7)),
    BasisConstraint(
        species="Ca++",
        constraint=IonPairActivity(kind=IonPairKind.LOG_MEAN_ACTIVITY, value=-3.0, counter_ion="Cl-"),
    ),
    BasisConstraint(species="NH3(aq)", constraint=Suppressed()),
    BasisConstraint(species="CH4(aq)", constraint=MakeNonBasis()),
    BasisConstraint(species="Fe+++", constraint=HomogeneousEquilibrium()),
)

## The title of `j13wsf.3i`, abridged
TITLE = "J-13 well water, with traces of spent fuel components"

## The fields of `Eq3Problem` that must be given, with the values used by `minimal_problem` and `full_problem`
REQUIRED: dict[str, object] = {
    "title": TITLE,
    "temperature": 25.0,
    "electrical_balance": NoBalance(),
    "redox": Eh(volts=0.34),
    "basis_species": BASIS_SPECIES,
}

## The fields of `Eq3Problem` that have defaults, with their default values
DEFAULTS: dict[str, object] = {
    "special_basis_switches": (),
    "pressure": DataFileCurve(),
    "density": 1.0,
    "tds": TdsPerKgSolution(mg_per_kg=0.0),
    "ion_exchangers": (),
    "force_exchanger_block": False,
    "exchanger_compositions": (),
    "solid_solution_compositions": (),
    "alter_suppress": (),
    "model_options": Eq3ModelOptions(),
    "activity_options": ActivityOptions(),
    "print_options": PrintOptions(),
    "debug_options": Eq3DebugOptions(),
    "numerics": Eq3Numerics(),
    "ordinary_basis_switches": (),
    "saturation_tolerance": 0.0,
    "aqueous_scale_factor": 1.0,
}

## The ion exchanger of `sw2vxch.3i`, abridged to one site
ION_EXCHANGER = IonExchanger(
    name="Exchanger 1",
    molecular_weight=100.0,
    model=ExchangeModel.VANSELOW,
    reference_temperature=25.0,
    sites=(
        ExchangeSite(
            name="Site A",
            stoichiometry=1.0,
            charge=-1.0,
            reactions=(
                ExchangeReaction(
                    reaction="Ca++ = Na+",
                    log_k=3.0,
                    log_k_units=LogKUnits.LOG_K,
                    delta_h=0.0,
                    delta_h_units=EnthalpyUnits.KCAL,
                    delta_v=0.0,
                    delta_v_units=VolumeUnits.CM3,
                ),
            ),
        ),
    ),
)

## The option classes of `Eq3Problem` and the field values of an example instance; all of their fields are required
OPTIONS: list[tuple[type[msgspec.Struct], dict[str, object]]] = [
    (TdsPerKgSolution, {"mg_per_kg": 0.0}),
    (TdsPerLiter, {"mg_per_l": 36000.5}),
    (NoBalance, {}),
    (BalanceOn, {"species": "Cl-"}),
    (O2Line, {}),
    (Pe, {"value": 5.75}),
    (Eh, {"volts": 0.34}),
    (LogFO2, {"value": -0.7}),
    (Couple, {"species": "Fe+++"}),
    (Suppressed, {}),
    (MakeNonBasis, {}),
    (HomogeneousEquilibrium, {}),
    (Valued, {"kind": ValueConstraint.PH, "value": 7.41}),
    (HeterogeneousEquilibrium, {"phase": "Calcite", "value": 0.0}),
    (IonPairActivity, {"kind": IonPairKind.LOG_ACTIVITY_COMBO, "value": -3.0, "counter_ion": "Cl-"}),
    (BasisConstraint, {"species": "H+", "constraint": Valued(kind=ValueConstraint.PH, value=7.41)}),
]


def option_params() -> list[pytest.ParameterSet]:
    """
    Build the pytest parameters for the option classes, each identified by its class name.

    @return One parameter set per option class, holding its class and example field values
    """
    return [pytest.param(cls, values, id=cls.__name__) for cls, values in OPTIONS]


def minimal_problem() -> Eq3Problem:
    """
    Build a problem that gives only the required fields of `Eq3Problem`, with the values in `REQUIRED`.

    @return The problem
    """
    return Eq3Problem(
        title=TITLE,
        temperature=25.0,
        electrical_balance=NoBalance(),
        redox=Eh(volts=0.34),
        basis_species=BASIS_SPECIES,
    )


def full_problem() -> Eq3Problem:
    """
    Build a problem that gives every field of `Eq3Problem`: the values in `REQUIRED`, and a non-default for the others.

    @return The problem
    """
    return Eq3Problem(
        title=TITLE,
        special_basis_switches=(BasisSwitch(original="NH3(aq)", replacement="NO3-"),),
        temperature=25.0,
        pressure=ConstantPressure(bars=500.0),
        density=1.02336,
        tds=TdsPerLiter(mg_per_l=36000.5),
        electrical_balance=NoBalance(),
        redox=Eh(volts=0.34),
        basis_species=BASIS_SPECIES,
        ion_exchangers=(ION_EXCHANGER,),
        force_exchanger_block=True,
        exchanger_compositions=(
            ExchangerComposition(
                exchanger="Exchanger 1",
                moles_per_kg_water=0.1,
                sites=(
                    SiteComposition(
                        site="Site A",
                        species=(
                            ComponentFraction(name="Na+", fraction=0.6),
                            ComponentFraction(name="Ca++", fraction=0.4),
                        ),
                    ),
                ),
            ),
        ),
        solid_solution_compositions=(
            SolidSolutionComposition(
                solid_solution="Carbonate-Calcite",
                end_members=(
                    ComponentFraction(name="Calcite", fraction=0.9),
                    ComponentFraction(name="Magnesite", fraction=0.1),
                ),
            ),
        ),
        alter_suppress=(Suppress(species="Aragonite"),),
        model_options=Eq3ModelOptions(
            solid_solutions=SolidSolutions.PERMIT, advanced_pickup=Eq3AdvancedPickup.ALBITE_TST
        ),
        activity_options=ActivityOptions(model=ActivityModel.PITZER),
        print_options=PrintOptions(reactions=PrintReactions.LOG_K, fugacities=False),
        debug_options=Eq3DebugOptions(general=DebugGeneral.LEVEL_1),
        numerics=Eq3Numerics(beta_tolerance=1e-10, del_tolerance=1e-10, max_iterations=100),
        ordinary_basis_switches=(BasisSwitch(original="SiO2(aq)", replacement="Quartz"),),
        saturation_tolerance=5e-5,
        aqueous_scale_factor=2.0,
    )


@pytest.mark.parametrize(("cls", "values"), option_params())
def test_option_fields(cls: type[msgspec.Struct], values: dict[str, object]) -> None:
    """
    Check that an option class has exactly the expected fields, all of them required, and stores what it is given.

    @param cls    The option class
    @param values Example values for each of its fields
    """
    fields = msgspec.structs.fields(cls)
    assert {field.name for field in fields} == set(values)
    assert all(field.required for field in fields)
    assert msgspec.structs.asdict(cls(**values)) == values


@pytest.mark.parametrize(("cls", "values"), option_params())
def test_option_is_frozen_and_hashable(cls: type[msgspec.Struct], values: dict[str, object]) -> None:
    """
    Check that an option class is frozen and hashable.

    @param cls    The option class
    @param values Example values for each of its fields
    """
    assert cls.__struct_config__.frozen
    assert hash(cls(**values)) == hash(cls(**values))


@pytest.mark.parametrize(("cls", "values"), [p for p in option_params() if p.values[1]])
def test_option_is_keyword_only(cls: type[msgspec.Struct], values: dict[str, object]) -> None:
    """
    Check that an option class's fields can only be given by keyword.

    Option classes without fields are excluded.

    @param cls    The option class
    @param values Example values for each of its fields
    """
    with pytest.raises(TypeError):
        _ = cls(*values.values())


@pytest.mark.parametrize(
    ("union", "options"),
    [
        pytest.param(Tds, [TdsPerKgSolution(mg_per_kg=0.0), TdsPerLiter(mg_per_l=0.0)], id="Tds"),
        pytest.param(ElectricalBalance, [NoBalance(), BalanceOn(species="Cl-")], id="ElectricalBalance"),
        pytest.param(
            Redox,
            [O2Line(), Pe(value=0.0), Eh(volts=0.0), LogFO2(value=0.0), Couple(species="Fe+++")],
            id="Redox",
        ),
        pytest.param(Constraint, [basis.constraint for basis in BASIS_SPECIES], id="Constraint"),
    ],
)
def test_union_round_trip(union: object, options: list[msgspec.Struct]) -> None:
    """
    Check that each member of a union decodes from JSON as the union to its own class.

    Members with the same fields, such as `Pe` and `LogFO2`, or with no fields, such as `Suppressed` and
    `MakeNonBasis`, can only be told apart by their tags.

    @param union   The union
    @param options An example of each member of the union
    """
    for option in options:
        decoded = msgspec.json.decode(msgspec.json.encode(option), type=union)
        assert type(decoded) is type(option)
        assert decoded == option


def test_numerics_defaults() -> None:
    """Check that `Eq3Numerics` has exactly the expected fields, each defaulting to 0 (the code's default)."""
    assert msgspec.structs.asdict(Eq3Numerics()) == {"beta_tolerance": 0.0, "del_tolerance": 0.0, "max_iterations": 0}


def test_problem_fields() -> None:
    """Check that `Eq3Problem` requires exactly the expected fields, and that the others have the expected defaults."""
    fields = msgspec.structs.fields(Eq3Problem)
    assert {field.name for field in fields if field.required} == set(REQUIRED)
    assert {field.name for field in fields if not field.required} == set(DEFAULTS)
    assert msgspec.structs.asdict(minimal_problem()) == {**REQUIRED, **DEFAULTS}


def test_problem_stores_non_defaults() -> None:
    """Check that `Eq3Problem` stores the values it is given, including a non-default for each defaulted field."""
    problem = msgspec.structs.asdict(full_problem())
    assert {name: problem[name] for name in REQUIRED} == REQUIRED
    assert all(problem[name] != default for name, default in DEFAULTS.items())


def test_problem_is_frozen_keyword_only_and_hashable() -> None:
    """Check that `Eq3Problem` is frozen, keyword-only and hashable."""
    assert Eq3Problem.__struct_config__.frozen
    with pytest.raises(TypeError):
        # pyrefly: ignore[missing-argument]
        _ = Eq3Problem(*REQUIRED.values())
    assert hash(full_problem()) == hash(full_problem())


def test_input_fields() -> None:
    """Check that `Eq3Input` has exactly one field, the required `problems`, and that it is frozen and keyword-only."""
    fields = msgspec.structs.fields(Eq3Input)
    assert [(field.name, field.required) for field in fields] == [("problems", True)]
    assert Eq3Input.__struct_config__.frozen
    with pytest.raises(TypeError):
        # pyrefly: ignore[unexpected-positional-argument]
        _ = Eq3Input((full_problem(),))


def test_input_json_round_trip() -> None:
    """Check that an `Eq3Input` of stacked problems, every field set, survives a round trip through JSON."""
    eq3 = Eq3Input(problems=(full_problem(), minimal_problem()))
    assert msgspec.json.decode(msgspec.json.encode(eq3), type=Eq3Input) == eq3
