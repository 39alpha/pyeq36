"""
Test the components shared by the EQ3NR and EQ6 input file models, `eq36.inputs.common`.

The example values are taken from the menu-format test corpus, for example the ion exchanger of `sw2vxch.3i`.
"""

from __future__ import annotations

import typing

import msgspec
import pytest

from eq36.inputs.common import (
    AlterSuppress,
    AugmentG,
    AugmentLogK,
    BasisSwitch,
    ComponentFraction,
    ConstantPressure,
    DataFileCurve,
    Eq3Pressure,
    ExchangerComposition,
    ExchangeReaction,
    ExchangeSite,
    IonExchanger,
    ReplaceLogK,
    SiteComposition,
    SolidSolutionComposition,
    SteamSaturationCurve,
    Suppress,
)
from eq36.inputs.enums import EnthalpyUnits, ExchangeModel, LogKUnits, VolumeUnits

## A field value of a shared component
Value = (
    str | float | msgspec.Struct | tuple[msgspec.Struct, ...] | LogKUnits | EnthalpyUnits | VolumeUnits | ExchangeModel
)

## An exchange reaction from `sw2vxch.3i`
REACTION = ExchangeReaction(
    reaction="Ca++ = Na+",
    log_k=3.0,
    log_k_units=LogKUnits.LOG_K,
    delta_h=0.0,
    delta_h_units=EnthalpyUnits.KCAL,
    delta_v=0.0,
    delta_v_units=VolumeUnits.CM3,
)

## An exchange site from `sw2vxch.3i`
SITE = ExchangeSite(name="Site A", stoichiometry=1.0, charge=-1.0, reactions=(REACTION,))

## The composition of an exchange site
SITE_COMPOSITION = SiteComposition(
    site="Site A",
    species=(ComponentFraction(name="Na+", fraction=0.6), ComponentFraction(name="Ca++", fraction=0.4)),
)

## Each shared component and the field values of an example instance
COMPONENTS: list[tuple[type[msgspec.Struct], dict[str, Value]]] = [
    (BasisSwitch, {"original": "NH3(aq)", "replacement": "NO3-"}),
    (ComponentFraction, {"name": "Calcite", "fraction": 0.9}),
    (
        SolidSolutionComposition,
        {
            "solid_solution": "Carbonate-Calcite",
            "end_members": (
                ComponentFraction(name="Calcite", fraction=0.9),
                ComponentFraction(name="Magnesite", fraction=0.1),
            ),
        },
    ),
    (SiteComposition, {"site": "Site A", "species": SITE_COMPOSITION.species}),
    (ExchangerComposition, {"exchanger": "Exchanger 1", "moles_per_kg_water": 0.1, "sites": (SITE_COMPOSITION,)}),
    (
        ExchangeReaction,
        {
            "reaction": "Ca++ = Na+",
            "log_k": 3.0,
            "log_k_units": LogKUnits.LOG_K,
            "delta_h": 0.0,
            "delta_h_units": EnthalpyUnits.KCAL,
            "delta_v": 0.0,
            "delta_v_units": VolumeUnits.CM3,
        },
    ),
    (ExchangeSite, {"name": "Site A", "stoichiometry": 1.0, "charge": -1.0, "reactions": (REACTION,)}),
    (
        IonExchanger,
        {
            "name": "Exchanger 1",
            "molecular_weight": 100.0,
            "model": ExchangeModel.VANSELOW,
            "reference_temperature": 25.0,
            "sites": (SITE,),
        },
    ),
    (Suppress, {"species": "Aragonite"}),
    (ReplaceLogK, {"species": "Calcite", "value": -8.5}),
    (AugmentLogK, {"species": "Quartz", "value": 0.1}),
    (AugmentG, {"species": "Albite", "value": 1.0}),
    (DataFileCurve, {}),
    (SteamSaturationCurve, {}),
    (ConstantPressure, {"bars": 500.0}),
]

## The members of the alter/suppress union, with example instances
ALTER_SUPPRESS: list[AlterSuppress] = [
    Suppress(species="Aragonite"),
    ReplaceLogK(species="Calcite", value=-8.5),
    AugmentLogK(species="Calcite", value=-8.5),
    AugmentG(species="Calcite", value=-8.5),
]

## The members of the pressure union, with example instances
PRESSURES: list[Eq3Pressure] = [DataFileCurve(), SteamSaturationCurve(), ConstantPressure(bars=500.0)]


def component_params() -> list[pytest.ParameterSet]:
    """
    Build the pytest parameters for the shared components, each identified by its class name.

    @return One parameter set per component, holding its class and example field values
    """
    return [pytest.param(cls, values, id=cls.__name__) for cls, values in COMPONENTS]


@pytest.mark.parametrize(("cls", "values"), component_params())
def test_component_fields(cls: type[msgspec.Struct], values: dict[str, Value]) -> None:
    """
    Check that a shared component has exactly the expected fields, all of them required, and stores what it is given.

    @param cls    The component's class
    @param values Example values for each of its fields
    """
    fields = msgspec.structs.fields(cls)
    assert {field.name for field in fields} == set(values)
    assert all(field.required for field in fields)
    assert msgspec.structs.asdict(cls(**values)) == values


@pytest.mark.parametrize(("cls", "values"), component_params())
def test_component_is_frozen_and_hashable(cls: type[msgspec.Struct], values: dict[str, Value]) -> None:
    """
    Check that a shared component is frozen and hashable, so it can key the renderers' caches.

    @param cls    The component's class
    @param values Example values for each of its fields
    """
    assert cls.__struct_config__.frozen
    assert hash(cls(**values)) == hash(cls(**values))


@pytest.mark.parametrize(("cls", "values"), [p for p in component_params() if p.values[1]])
def test_component_is_keyword_only(cls: type[msgspec.Struct], values: dict[str, Value]) -> None:
    """
    Check that a shared component's fields can only be given by keyword.

    Components without fields are excluded.

    @param cls    The component's class
    @param values Example values for each of its fields
    """
    with pytest.raises(TypeError):
        _ = cls(*values.values())


@pytest.mark.parametrize(("cls", "values"), component_params())
def test_component_json_round_trip(cls: type[msgspec.Struct], values: dict[str, Value]) -> None:
    """
    Check that a shared component, including any nested components, survives a round trip through JSON.

    @param cls    The component's class
    @param values Example values for each of its fields
    """
    component = cls(**values)
    assert msgspec.json.decode(msgspec.json.encode(component), type=cls) == component


@pytest.mark.parametrize("option", ALTER_SUPPRESS, ids=lambda option: type(option).__name__)
def test_alter_suppress_union_round_trip(option: AlterSuppress) -> None:
    """
    Check that each alter/suppress option decodes from JSON as the `AlterSuppress` union to its own class.

    `ReplaceLogK`, `AugmentLogK` and `AugmentG` have the same fields, so only their tags tell them apart.

    @param option The alter/suppress option
    """
    decoded = msgspec.json.decode(msgspec.json.encode(option), type=AlterSuppress)
    assert type(decoded) is type(option)
    assert decoded == option


@pytest.mark.parametrize("pressure", PRESSURES, ids=lambda pressure: type(pressure).__name__)
def test_pressure_union_round_trip(pressure: Eq3Pressure) -> None:
    """
    Check that each pressure option decodes from JSON as `Eq3Pressure` to its own class.

    `DataFileCurve` and `SteamSaturationCurve` have no fields, so only their tags tell them apart.

    @param pressure The pressure option
    """
    decoded = msgspec.json.decode(msgspec.json.encode(pressure), type=Eq3Pressure)
    assert type(decoded) is type(pressure)
    assert decoded == pressure


def test_pressure_union_members() -> None:
    """Check that `Eq3Pressure` is exactly the union of the three pressure options shared by EQ3NR and EQ6."""
    assert set(typing.get_args(Eq3Pressure)) == {DataFileCurve, SteamSaturationCurve, ConstantPressure}
