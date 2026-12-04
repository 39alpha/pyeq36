"""
Test the EQ6 reactants and rate laws of the input file model, `eq36.inputs.eq6`.

The example values are taken from the menu-format test corpus where it has them, for example the TST rate law of
`crisqtz.6i` and the special reactant composition of `j13wsf.6i`; the corpus uses no linear rate law, so that example is
made up.
"""

from __future__ import annotations

import typing

import msgspec
import pytest

from eq36.inputs.common import ComponentFraction, SiteComposition
from eq36.inputs.enums import ExchangeModel, ReactantStatus
from eq36.inputs.eq6 import (
    ActivationEnergy,
    ActivationEnthalpy,
    ActivityProductTerm,
    AqueousSpeciesReactant,
    AreaDependence,
    BackwardRateLaw,
    ConstantArea,
    ElementAmount,
    ExchangerReactant,
    ForwardRateLaw,
    GasReactant,
    GrowthLawArea,
    Linear,
    NoTemperatureDependence,
    PartialEquilibrium,
    PureMineral,
    Reactant,
    ReactantKind,
    ReactionCoefficient,
    Relative,
    SolidSolutionReactant,
    SpecialReactant,
    SpecificArea,
    TemperatureDependence,
    Tst,
    TstMechanism,
    UseBackward,
    UseForward,
)

## A TST mechanism from `crisqtz.6i`, with an activity product term added
MECHANISM = TstMechanism(
    rate_constant=3.6e-12,
    reference_temperature=250.0,
    activity_product=(ActivityProductTerm(species="H+", exponent=-0.5),),
)

## The composition of an ion exchange site, for the exchanger reactant
SITE = SiteComposition(
    site="Site A",
    species=(ComponentFraction(name="Na+", fraction=0.6), ComponentFraction(name="Ca++", fraction=0.4)),
)

## An example of each kind of reactant
KINDS: list[ReactantKind] = [
    PureMineral(),
    SolidSolutionReactant(
        end_members=(
            ComponentFraction(name="Calcite", fraction=0.9),
            ComponentFraction(name="Magnesite", fraction=0.1),
        ),
    ),
    SpecialReactant(
        molar_volume=0.0,
        composition=(ElementAmount(element="U", moles=0.40543), ElementAmount(element="O", moles=0.85186)),
    ),
    AqueousSpeciesReactant(),
    GasReactant(),
    ExchangerReactant(model=ExchangeModel.VANSELOW, sites=(SITE,)),
]

## The classes whose fields are all required, and the field values of an example instance
OPTIONS: list[tuple[type[msgspec.Struct], dict[str, object]]] = [
    (PureMineral, {}),
    (AqueousSpeciesReactant, {}),
    (GasReactant, {}),
    (SolidSolutionReactant, {"end_members": (ComponentFraction(name="Calcite", fraction=1.0),)}),
    (ExchangerReactant, {"model": ExchangeModel.GAPON, "sites": (SITE,)}),
    (ElementAmount, {"element": "Ca", "moles": 4.28e-9}),
    (ReactionCoefficient, {"species": "Quartz", "coefficient": -1.0}),
    (ConstantArea, {"cm2": 432.0}),
    (SpecificArea, {"cm2_per_g": 100.0}),
    (GrowthLawArea, {"cm2": 2.6128e6}),
    (UseBackward, {}),
    (UseForward, {}),
    (PartialEquilibrium, {}),
    (Relative, {"rate": 100.0}),
    (Tst, {"mechanisms": (MECHANISM,)}),
    (ActivityProductTerm, {"species": "H+", "exponent": -0.5}),
    (NoTemperatureDependence, {}),
    (ActivationEnergy, {"kcal_per_mol": 21.0}),
    (ActivationEnthalpy, {"kcal_per_mol": 20.0}),
]

## The classes with defaults: the required fields with example values, the defaults, and a value other than the default
## for each defaulted field
DEFAULTED: list[tuple[type[msgspec.Struct], dict[str, object], dict[str, object], dict[str, object]]] = [
    (
        SpecialReactant,
        {"molar_volume": 1.0, "composition": (ElementAmount(element="Ni", moles=0.02094),)},
        {"reaction": None},
        {
            "reaction": (
                ReactionCoefficient(species="Fluid 2", coefficient=-1.0),
                ReactionCoefficient(species="Ni++", coefficient=0.02094),
            ),
        },
    ),
    (
        Linear,
        {"rate_constant": 1e-14, "reference_temperature": 25.0},
        {"temperature_dependence": NoTemperatureDependence()},
        {"temperature_dependence": ActivationEnthalpy(kcal_per_mol=20.0)},
    ),
    (
        TstMechanism,
        {"rate_constant": 3.6e-12, "reference_temperature": 250.0},
        {"sigma": 1.0, "temperature_dependence": NoTemperatureDependence(), "activity_product": ()},
        {
            "sigma": 0.5,
            "temperature_dependence": ActivationEnergy(kcal_per_mol=21.0),
            "activity_product": (ActivityProductTerm(species="H+", exponent=-0.5),),
        },
    ),
    (
        Reactant,
        {"name": "Quartz", "kind": PureMineral(), "moles_remaining": 1.0},
        {
            "status": ReactantStatus.REACTING,
            "moles_destroyed": 0.0,
            "surface_area": ConstantArea(cm2=0.0),
            "surface_area_factor": 1.0,
            "forward_rate": Relative(rate=1.0),
            "backward_rate": PartialEquilibrium(),
        },
        {
            "status": ReactantStatus.SATURATED_REACTING,
            "moles_destroyed": 0.5,
            "surface_area": SpecificArea(cm2_per_g=100.0),
            "surface_area_factor": 0.2,
            "forward_rate": Tst(mechanisms=(MECHANISM,)),
            "backward_rate": UseForward(),
        },
    ),
]


def option_params() -> list[pytest.ParameterSet]:
    """
    Build the pytest parameters for the classes whose fields are all required, each identified by its class name.

    @return One parameter set per class, holding the class and example field values
    """
    return [pytest.param(cls, values, id=cls.__name__) for cls, values in OPTIONS]


def defaulted_params() -> list[pytest.ParameterSet]:
    """
    Build the pytest parameters for the classes with defaults, each identified by its class name.

    @return One parameter set per class, holding the class, its required fields, its defaults and non-default values
    """
    return [pytest.param(*entry, id=entry[0].__name__) for entry in DEFAULTED]


@pytest.mark.parametrize(("cls", "values"), option_params())
def test_option_fields(cls: type[msgspec.Struct], values: dict[str, object]) -> None:
    """
    Check that a class has exactly the expected fields, all of them required, and stores what it is given.

    @param cls    The class
    @param values Example values for each of its fields
    """
    fields = msgspec.structs.fields(cls)
    assert {field.name for field in fields} == set(values)
    assert all(field.required for field in fields)
    assert msgspec.structs.asdict(cls(**values)) == values


@pytest.mark.parametrize(("cls", "values"), option_params())
def test_option_is_frozen_hashable_and_keyword_only(cls: type[msgspec.Struct], values: dict[str, object]) -> None:
    """
    Check that a class is frozen and hashable, and, if it has fields, keyword-only.

    @param cls    The class
    @param values Example values for each of its fields
    """
    assert cls.__struct_config__.frozen
    assert hash(cls(**values)) == hash(cls(**values))
    if values:
        with pytest.raises(TypeError):
            _ = cls(*values.values())


@pytest.mark.parametrize(("cls", "required", "defaults", "non_defaults"), defaulted_params())
def test_defaulted_fields(
    cls: type[msgspec.Struct],
    required: dict[str, object],
    defaults: dict[str, object],
    non_defaults: dict[str, object],
) -> None:
    """
    Check that a class requires exactly the expected fields, and that the others have the expected defaults.

    @param cls          The class
    @param required     Example values for each required field
    @param defaults     The default of each other field
    @param non_defaults A value other than the default for each other field
    """
    fields = msgspec.structs.fields(cls)
    assert {field.name for field in fields if field.required} == set(required)
    assert {field.name for field in fields if not field.required} == set(defaults)
    assert msgspec.structs.asdict(cls(**required)) == {**required, **defaults}
    assert set(non_defaults) == set(defaults)
    assert all(non_defaults[name] != default for name, default in defaults.items())
    assert msgspec.structs.asdict(cls(**required, **non_defaults)) == {**required, **non_defaults}


@pytest.mark.parametrize(("cls", "required", "defaults", "non_defaults"), defaulted_params())
def test_defaulted_is_frozen_hashable_keyword_only_and_json(
    cls: type[msgspec.Struct],
    required: dict[str, object],
    defaults: dict[str, object],
    non_defaults: dict[str, object],
) -> None:
    """
    Check that a class with defaults is frozen, hashable and keyword-only, and survives a round trip through JSON.

    @param cls          The class
    @param required     Example values for each required field
    @param defaults     The default of each other field
    @param non_defaults A value other than the default for each other field
    """
    assert cls.__struct_config__.frozen
    with pytest.raises(TypeError):
        _ = cls(*required.values(), *defaults.values())
    for instance in (cls(**required), cls(**required, **non_defaults)):
        assert hash(instance) == hash(msgspec.structs.replace(instance))
        assert msgspec.json.decode(msgspec.json.encode(instance), type=cls) == instance


@pytest.mark.parametrize(
    ("union", "members"),
    [
        pytest.param(
            ReactantKind,
            {
                PureMineral,
                SolidSolutionReactant,
                SpecialReactant,
                AqueousSpeciesReactant,
                GasReactant,
                ExchangerReactant,
            },
            id="ReactantKind",
        ),
        pytest.param(AreaDependence, {ConstantArea, SpecificArea, GrowthLawArea}, id="AreaDependence"),
        pytest.param(ForwardRateLaw, {UseBackward, Relative, Tst, Linear}, id="ForwardRateLaw"),
        pytest.param(BackwardRateLaw, {UseForward, PartialEquilibrium, Relative, Tst, Linear}, id="BackwardRateLaw"),
        pytest.param(
            TemperatureDependence,
            {NoTemperatureDependence, ActivationEnergy, ActivationEnthalpy},
            id="TemperatureDependence",
        ),
    ],
)
def test_union_members(union: object, members: set[type[msgspec.Struct]]) -> None:
    """
    Check that a union type alias has exactly the expected members, each a tagged struct.

    @param union   The union type alias
    @param members The classes it should be the union of
    """
    assert set(typing.get_args(union)) == members
    assert all(member.__struct_config__.tag for member in members)


@pytest.mark.parametrize(
    ("union", "options"),
    [
        pytest.param(ReactantKind, KINDS, id="ReactantKind"),
        pytest.param(
            AreaDependence,
            [ConstantArea(cm2=432.0), SpecificArea(cm2_per_g=100.0), GrowthLawArea(cm2=432.0)],
            id="AreaDependence",
        ),
        pytest.param(
            ForwardRateLaw,
            [
                UseBackward(),
                Relative(rate=1.0),
                Tst(mechanisms=(MECHANISM,)),
                Linear(rate_constant=1e-14, reference_temperature=25.0),
            ],
            id="ForwardRateLaw",
        ),
        pytest.param(
            BackwardRateLaw,
            [
                UseForward(),
                PartialEquilibrium(),
                Relative(rate=1.0),
                Tst(mechanisms=(MECHANISM,)),
                Linear(rate_constant=1e-14, reference_temperature=25.0),
            ],
            id="BackwardRateLaw",
        ),
        pytest.param(
            TemperatureDependence,
            [NoTemperatureDependence(), ActivationEnergy(kcal_per_mol=21.0), ActivationEnthalpy(kcal_per_mol=21.0)],
            id="TemperatureDependence",
        ),
    ],
)
def test_union_round_trip(union: object, options: list[msgspec.Struct]) -> None:
    """
    Check that each member of a union decodes from JSON as the union to its own class.

    Members with the same fields, such as `ConstantArea` and `GrowthLawArea` or `ActivationEnergy` and
    `ActivationEnthalpy`, and members with no fields, such as `PureMineral`, `AqueousSpeciesReactant` and `GasReactant`,
    can only be told apart by their tags.

    @param union   The union
    @param options An example of each member of the union
    """
    for option in options:
        decoded = msgspec.json.decode(msgspec.json.encode(option), type=union)
        assert type(decoded) is type(option)
        assert decoded == option


@pytest.mark.parametrize("kind", KINDS, ids=lambda kind: type(kind).__name__)
def test_reactant_of_each_kind_json_round_trip(kind: ReactantKind) -> None:
    """
    Check that a reactant of each kind, with its kind's data nested inside, survives a round trip through JSON.

    @param kind The kind of reactant, with its data
    """
    reactant = Reactant(
        name="Reactant",
        kind=kind,
        moles_remaining=1.0,
        forward_rate=Tst(mechanisms=(MECHANISM,)),
        backward_rate=UseForward(),
    )
    decoded = msgspec.json.decode(msgspec.json.encode(reactant), type=Reactant)
    assert decoded == reactant
    assert type(decoded.kind) is type(kind)
