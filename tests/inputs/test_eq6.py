"""
Test the EQ6 input file model, `eq36.inputs.eq6`.

The example values are taken from the menu-format test corpus where it has them, for example the CO2(g) fixed fugacity
options; the corpus uses no fluid-mixing temperature or linear pressure tracking, so those examples are made up.
"""

from __future__ import annotations

import typing
from typing import TYPE_CHECKING

import msgspec
import pytest

from eq36.format import InputFormat
from eq36.inputs.common import ConstantPressure, DataFileCurve, SteamSaturationCurve
from eq36.inputs.enums import (
    DebugGeneral,
    Eq6DebugOptions,
    Eq6ModelOptions,
    KineticMode,
    PhysicalSystem,
    PrintOptions,
    PrintSaturation,
)
from eq36.inputs.eq6 import (
    ConstantTemperature,
    Eq6Input,
    Eq6Numerics,
    Eq6Pressure,
    Eq6Problem,
    FixedFugacity,
    FluidMixingTemperature,
    Intervals,
    PressureLinearInTime,
    PressureLinearInXi,
    PureMineral,
    Reactant,
    RunParameters,
    SuppressAll,
    SuppressAllWith,
    Suppression,
    Temperature,
    TemperatureLinearInTime,
    TemperatureLinearInXi,
)
from eq36.outputs.pickup import RawBottomHalf

if TYPE_CHECKING:
    from collections.abc import Callable

## The classes whose fields are all required, and the field values of an example instance
OPTIONS: list[tuple[type[msgspec.Struct], dict[str, object]]] = [
    (ConstantTemperature, {"celsius": 25.0}),
    (TemperatureLinearInXi, {"base": 25.0, "derivative": 0.5}),
    (TemperatureLinearInTime, {"base": 25.0, "derivative": 1e-6}),
    (FluidMixingTemperature, {"fluid1": 25.0, "fluid2": 100.0, "mass_ratio_factor": 1.0}),
    (PressureLinearInXi, {"base": 1.013, "derivative": 10.0}),
    (PressureLinearInTime, {"base": 1.013, "derivative": 1e-3}),
    (SuppressAll, {}),
    (SuppressAllWith, {"species": "Ca++"}),
    (FixedFugacity, {"gas": "CO2(g)", "moles_to_add": 0.1, "log_fugacity": -1.5421}),
]

## The fields of `RunParameters` and their defaults
RUN_PARAMETER_DEFAULTS: dict[str, object] = {
    "xi_start": 0.0,
    "xi_max": 1.0,
    "time_start": 0.0,
    "time_max": None,
    "ph_min": None,
    "ph_max": None,
    "eh_min": None,
    "eh_max": None,
    "log_fo2_min": None,
    "log_fo2_max": None,
    "aw_min": None,
    "aw_max": None,
    "max_steps": 200,
}

## The fields of `Intervals` that have defaults; `steps` is required
INTERVAL_DEFAULTS: dict[str, object] = {
    "xi": None,
    "log_xi": None,
    "time": None,
    "log_time": None,
    "ph": None,
    "eh": None,
    "log_fo2": None,
    "aw": None,
}

## The fields of `Eq6Numerics` and their defaults
NUMERICS_DEFAULTS: dict[str, object] = {
    "max_order": 6,
    "beta_tolerance": 0.0,
    "del_tolerance": 0.0,
    "max_iterations": 0,
    "search_tolerance": 0.0,
    "saturation_tolerance": 0.0,
    "max_assemblage_tries": 0,
    "zero_order_step": 0.0,
    "max_prs_interval": 0.0,
}


## The type of each field of the parameter structs; the counts of steps, iterations and tries are integers, which
## the renderers write with `format_i`
PARAMETER_TYPES: list[tuple[type[msgspec.Struct], dict[str, object]]] = [
    (
        RunParameters,
        {
            "xi_start": float,
            "xi_max": float,
            "time_start": float,
            **dict.fromkeys(
                ("time_max", "ph_min", "ph_max", "eh_min", "eh_max", "log_fo2_min", "log_fo2_max", "aw_min", "aw_max"),
                float | None,
            ),
            "max_steps": int,
        },
    ),
    (Intervals, {**dict.fromkeys(INTERVAL_DEFAULTS, float | None), "steps": int}),
    (
        Eq6Numerics,
        {
            "max_order": int,
            "beta_tolerance": float,
            "del_tolerance": float,
            "max_iterations": int,
            "search_tolerance": float,
            "saturation_tolerance": float,
            "max_assemblage_tries": int,
            "zero_order_step": float,
            "max_prs_interval": float,
        },
    ),
]


def option_params() -> list[pytest.ParameterSet]:
    """
    Build the pytest parameters for the classes whose fields are all required, each identified by its class name.

    @return One parameter set per class, holding the class and example field values
    """
    return [pytest.param(cls, values, id=cls.__name__) for cls, values in OPTIONS]


def full_run_parameters() -> RunParameters:
    """
    Build run parameters that give every field a value other than its default.

    @return The run parameters
    """
    return RunParameters(
        xi_start=0.1,
        xi_max=0.015,
        time_start=10.0,
        time_max=6.92e5,
        ph_min=2.0,
        ph_max=12.0,
        eh_min=-0.5,
        eh_max=0.8,
        log_fo2_min=-70.0,
        log_fo2_max=0.0,
        aw_min=0.5,
        aw_max=1.0,
        max_steps=2500,
    )


def full_intervals() -> Intervals:
    """
    Build intervals that give every field a value, none of them `None`.

    @return The intervals
    """
    return Intervals(xi=0.1, log_xi=1.0, time=3600.0, log_time=0.5, ph=0.5, eh=0.1, log_fo2=1.0, aw=0.01, steps=100)


def full_numerics() -> Eq6Numerics:
    """
    Build numerical parameters that give every field a value other than its default.

    @return The numerical parameters
    """
    return Eq6Numerics(
        max_order=8,
        beta_tolerance=1e-8,
        del_tolerance=1e-8,
        max_iterations=100,
        search_tolerance=1e-7,
        saturation_tolerance=1e-4,
        max_assemblage_tries=50,
        zero_order_step=1e-10,
        max_prs_interval=0.1,
    )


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
def test_option_is_frozen_and_hashable(cls: type[msgspec.Struct], values: dict[str, object]) -> None:
    """
    Check that a class is frozen and hashable.

    @param cls    The class
    @param values Example values for each of its fields
    """
    assert cls.__struct_config__.frozen
    assert hash(cls(**values)) == hash(cls(**values))


@pytest.mark.parametrize(("cls", "values"), [p for p in option_params() if p.values[1]])
def test_option_is_keyword_only(cls: type[msgspec.Struct], values: dict[str, object]) -> None:
    """
    Check that a class's fields can only be given by keyword.

    Classes without fields are excluded.

    @param cls    The class
    @param values Example values for each of its fields
    """
    with pytest.raises(TypeError):
        _ = cls(*values.values())


@pytest.mark.parametrize(
    ("union", "members"),
    [
        pytest.param(
            Temperature,
            {ConstantTemperature, TemperatureLinearInXi, TemperatureLinearInTime, FluidMixingTemperature},
            id="Temperature",
        ),
        pytest.param(
            Eq6Pressure,
            {DataFileCurve, SteamSaturationCurve, ConstantPressure, PressureLinearInXi, PressureLinearInTime},
            id="Eq6Pressure",
        ),
        pytest.param(Suppression, {SuppressAll, SuppressAllWith}, id="Suppression"),
    ],
)
def test_union_members(union: object, members: set[type[msgspec.Struct]]) -> None:
    """
    Check that a union type alias has exactly the expected members, each a tagged struct.

    `Eq6Pressure` extends `Eq3Pressure` with the two linear tracking options, so its members are flattened.

    @param union   The union type alias
    @param members The classes it should be the union of
    """
    assert set(typing.get_args(union)) == members
    assert all(member.__struct_config__.tag for member in members)


@pytest.mark.parametrize(
    ("union", "options"),
    [
        pytest.param(
            Temperature,
            [
                ConstantTemperature(celsius=25.0),
                TemperatureLinearInXi(base=25.0, derivative=0.5),
                TemperatureLinearInTime(base=25.0, derivative=0.5),
                FluidMixingTemperature(fluid1=25.0, fluid2=100.0, mass_ratio_factor=1.0),
            ],
            id="Temperature",
        ),
        pytest.param(
            Eq6Pressure,
            [
                DataFileCurve(),
                SteamSaturationCurve(),
                ConstantPressure(bars=500.0),
                PressureLinearInXi(base=1.013, derivative=10.0),
                PressureLinearInTime(base=1.013, derivative=10.0),
            ],
            id="Eq6Pressure",
        ),
        pytest.param(Suppression, [SuppressAll(), SuppressAllWith(species="Ca++")], id="Suppression"),
    ],
)
def test_union_round_trip(union: object, options: list[msgspec.Struct]) -> None:
    """
    Check that each member of a union decodes from JSON as the union to its own class.

    Members with the same fields, such as `TemperatureLinearInXi` and `TemperatureLinearInTime`, can only be told apart
    by their tags.

    @param union   The union
    @param options An example of each member of the union
    """
    for option in options:
        decoded = msgspec.json.decode(msgspec.json.encode(option), type=union)
        assert type(decoded) is type(option)
        assert decoded == option


def test_run_parameters_defaults() -> None:
    """Check that `RunParameters` has exactly the expected fields, each with its default, so that none is required."""
    fields = msgspec.structs.fields(RunParameters)
    assert {field.name for field in fields} == set(RUN_PARAMETER_DEFAULTS)
    assert msgspec.structs.asdict(RunParameters()) == RUN_PARAMETER_DEFAULTS


def test_run_parameters_stores_non_defaults() -> None:
    """Check that `RunParameters` stores a value other than the default for each field."""
    parameters = msgspec.structs.asdict(full_run_parameters())
    assert all(parameters[name] != default for name, default in RUN_PARAMETER_DEFAULTS.items())


def test_intervals_defaults() -> None:
    """Check that `Intervals` requires exactly `steps`, and that every interval defaults to `None` (never)."""
    fields = msgspec.structs.fields(Intervals)
    assert {field.name for field in fields if field.required} == {"steps"}
    assert {field.name for field in fields if not field.required} == set(INTERVAL_DEFAULTS)
    assert msgspec.structs.asdict(Intervals(steps=100)) == {**INTERVAL_DEFAULTS, "steps": 100}


def test_intervals_stores_values() -> None:
    """Check that `Intervals` stores a value for each interval."""
    intervals = msgspec.structs.asdict(full_intervals())
    assert all(intervals[name] is not None for name in INTERVAL_DEFAULTS)


def test_numerics_defaults() -> None:
    """Check that `Eq6Numerics` has exactly the expected fields, each with its default."""
    fields = msgspec.structs.fields(Eq6Numerics)
    assert {field.name for field in fields} == set(NUMERICS_DEFAULTS)
    assert msgspec.structs.asdict(Eq6Numerics()) == NUMERICS_DEFAULTS


def test_numerics_stores_non_defaults() -> None:
    """Check that `Eq6Numerics` stores a value other than the default for each field."""
    numerics = msgspec.structs.asdict(full_numerics())
    assert all(numerics[name] != default for name, default in NUMERICS_DEFAULTS.items())


@pytest.mark.parametrize(
    "build",
    [
        pytest.param(RunParameters, id="RunParameters"),
        pytest.param(full_run_parameters, id="RunParameters-full"),
        pytest.param(lambda: Intervals(steps=10000), id="Intervals"),
        pytest.param(full_intervals, id="Intervals-full"),
        pytest.param(Eq6Numerics, id="Eq6Numerics"),
        pytest.param(full_numerics, id="Eq6Numerics-full"),
    ],
)
def test_parameters_frozen_keyword_only_hashable_and_json(build: Callable[[], msgspec.Struct]) -> None:
    """
    Check that a parameter struct is frozen, keyword-only and hashable, and survives a round trip through JSON.

    The round trip includes `None` values, which mean no limit or never.

    @param build A function that builds the struct
    """
    parameters = build()
    cls = type(parameters)
    assert cls.__struct_config__.frozen
    with pytest.raises(TypeError):
        _ = cls(*msgspec.structs.astuple(parameters))
    assert hash(parameters) == hash(build())
    assert msgspec.json.decode(msgspec.json.encode(parameters), type=cls) == parameters


@pytest.mark.parametrize(("cls", "types"), [pytest.param(c, ts, id=c.__name__) for c, ts in PARAMETER_TYPES])
def test_parameter_field_types(cls: type[msgspec.Struct], types: dict[str, object]) -> None:
    """
    Check the declared type of each field of a parameter struct.

    Comparing values cannot tell an `int` field from a `float` one, since `0 == 0.0`, but a `float` count decodes from
    JSON as a float, which the renderers cannot write as an integer.

    @param cls   The parameter struct
    @param types The expected type of each of its fields
    """
    assert {field.name: field.type for field in msgspec.structs.fields(cls)} == types


## The title of `crisqtz.6i`, abridged
EQ6_TITLE = 'EQ6 input file name= crisqtz.6i\nDescription= "Cristobalite(alpha) and quartz at 250C"\n'

## A bottom half, abridged
BOTTOM_HALF = RawBottomHalf(
    text="* Start of the bottom half of the input file\n| Secondary Title        | (utitl2(n))\n",
    format=InputFormat.MENU,
)

## The fields of `Eq6Problem` that must be given, with the values used by `minimal_problem` and `full_problem`
PROBLEM_REQUIRED: dict[str, object] = {
    "title": EQ6_TITLE,
    "temperature": ConstantTemperature(celsius=250.0),
    "bottom_half": BOTTOM_HALF,
}

## The fields of `Eq6Problem` that have defaults, with their default values
PROBLEM_DEFAULTS: dict[str, object] = {
    "pressure": DataFileCurve(),
    "reactants": (),
    "run": RunParameters(),
    "print_intervals": Intervals(steps=100),
    "plot_intervals": Intervals(steps=10000),
    "model_options": Eq6ModelOptions(),
    "print_options": PrintOptions(),
    "debug_options": Eq6DebugOptions(),
    "subset_suppressions": (),
    "suppression_exceptions": (),
    "fixed_fugacities": (),
    "numerics": Eq6Numerics(),
}


def minimal_problem() -> Eq6Problem:
    """
    Build a problem that gives only the required fields of `Eq6Problem`, with the values in `PROBLEM_REQUIRED`.

    @return The problem
    """
    return Eq6Problem(title=EQ6_TITLE, temperature=ConstantTemperature(celsius=250.0), bottom_half=BOTTOM_HALF)


def full_problem() -> Eq6Problem:
    """
    Build a problem that gives every field of `Eq6Problem`, with a non-default value for each defaulted field.

    @return The problem
    """
    return Eq6Problem(
        title=EQ6_TITLE,
        temperature=ConstantTemperature(celsius=250.0),
        pressure=PressureLinearInXi(base=1.013, derivative=10.0),
        reactants=(Reactant(name="Quartz", kind=PureMineral(), moles_remaining=1.0),),
        run=full_run_parameters(),
        print_intervals=Intervals(xi=0.1, steps=25),
        plot_intervals=full_intervals(),
        model_options=Eq6ModelOptions(physical_system=PhysicalSystem.TITRATION, kinetic_mode=KineticMode.TIME),
        print_options=PrintOptions(saturation_indices=PrintSaturation.ALL),
        debug_options=Eq6DebugOptions(kinetics=DebugGeneral.LEVEL_1),
        subset_suppressions=(SuppressAll(), SuppressAllWith(species="Ca++")),
        suppression_exceptions=("Calcite", "Quartz"),
        fixed_fugacities=(FixedFugacity(gas="CO2(g)", moles_to_add=0.1, log_fugacity=-1.5421),),
        numerics=full_numerics(),
        bottom_half=BOTTOM_HALF,
    )


def test_problem_fields() -> None:
    """Check that `Eq6Problem` requires exactly the expected fields, and that the others have the expected defaults."""
    fields = msgspec.structs.fields(Eq6Problem)
    assert {field.name for field in fields if field.required} == set(PROBLEM_REQUIRED)
    assert {field.name for field in fields if not field.required} == set(PROBLEM_DEFAULTS)
    assert msgspec.structs.asdict(minimal_problem()) == {**PROBLEM_REQUIRED, **PROBLEM_DEFAULTS}


def test_problem_stores_non_defaults() -> None:
    """Check that `Eq6Problem` stores the values it is given, including a non-default for each defaulted field."""
    problem = msgspec.structs.asdict(full_problem())
    assert {name: problem[name] for name in PROBLEM_REQUIRED} == PROBLEM_REQUIRED
    assert all(problem[name] != default for name, default in PROBLEM_DEFAULTS.items())


def test_problem_is_frozen_keyword_only_and_hashable() -> None:
    """Check that `Eq6Problem` is frozen, keyword-only and hashable."""
    assert Eq6Problem.__struct_config__.frozen
    with pytest.raises(TypeError):
        # pyrefly: ignore[missing-argument]
        _ = Eq6Problem(*PROBLEM_REQUIRED.values())
    assert hash(full_problem()) == hash(full_problem())


def test_input_fields() -> None:
    """Check that `Eq6Input` has exactly one field, the required `problems`, and that it is frozen and keyword-only."""
    fields = msgspec.structs.fields(Eq6Input)
    assert [(field.name, field.required) for field in fields] == [("problems", True)]
    assert Eq6Input.__struct_config__.frozen
    with pytest.raises(TypeError):
        # pyrefly: ignore[unexpected-positional-argument]
        _ = Eq6Input((minimal_problem(),))


def test_input_json_round_trip() -> None:
    """Check that an `Eq6Input` of stacked problems, every field set, survives a round trip through JSON."""
    eq6 = Eq6Input(problems=(full_problem(), minimal_problem()))
    assert msgspec.json.decode(msgspec.json.encode(eq6), type=Eq6Input) == eq6
