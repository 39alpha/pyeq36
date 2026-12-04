"""
Test the parsed data1 file representation `eq36.outputs.data1.Data1`.

`read_data1` is tested against a small, hand-built `Data` payload rather
than a data1 file by replacing `eq36.outputs.data1.read_raw_data1`.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, cast

import msgspec
import numpy as np
import pytest

from eq36.lib import Data, Data1Error
from eq36.outputs import data1
from eq36.outputs.data1 import (
    AqueousSpecies,
    BasisSpecies,
    Data1,
    Gas,
    Liquid,
    Mineral,
    SolidSolution,
    Species,
    read_data1,
)
from eq36.polynomials import PiecewisePolynomial, Polynomial

if TYPE_CHECKING:
    from types import ModuleType

    from pytest_mock import MockerFixture

    from eq36.typing import Array1D


## The species names, other than `H+`, of the payload
OTHER_NAMES = [
    b"Calcite                 ",
    b"EM1                     ",
    b"EM2                     ",
    b"H2O(l)                  ",
    b"CO2(g)                  ",
    b"EM1                     SOLID1",
    b"EM2                     SOLID1",
]

## The molar weights, other than that of `H+`, of the payload
OTHER_WEIGHTS = [
    np.float64(100.09),
    np.float64(50.0),
    np.float64(70.0),
    np.float64(18.0),
    np.float64(44.01),
    np.float64(50.0),
    np.float64(70.0),
]


@pytest.fixture
def payload(mocker: MockerFixture) -> Data:
    """
    Construct a small `Data` payload and make `eq36.outputs.data1.read_raw_data1` return it.

    The payload contains the basis (and aqueous) species `H+`, the minerals
    `Calcite`, `EM1` and `EM2`, the liquid `H2O(l)`, the gas `CO2(g)` and the
    solid solution `SOLID1`, whose end members are `EM1` and `EM2`. As in a
    real data1 file, the end members are also pure minerals. Tests may modify
    the payload before calling `read_data1`.

    @param mocker The pytest-mock mocker fixture

    @return The payload
    """
    data = Data(
        activity_model=b"SEDH    ",
        min_temperature=np.float64(0.0),
        max_temperature_range=np.array([5.0, 10.0]),
        pressure_coefficients=np.array([[1.0, 1.0]]),
        element_names=np.array([b"H", b"O"], dtype="|S8"),
        atomic_weights=np.array([1.0, 16.0]),
        species_names=np.array(
            [
                b"H+                      ",
                *OTHER_NAMES,
            ],
            dtype="|S48",
        ),
        species_molar_weights=np.array([1.0, *OTHER_WEIGHTS]),
        reaction_coefficients=np.array([0.0, *[1.0] * len(OTHER_NAMES)]),
        charges=np.array([1.0, *[0.0] * len(OTHER_NAMES)]),
        volumes=np.zeros(1 + len(OTHER_NAMES)),
        composition_ranges=np.array([[1, 0, 0, 0, 0, 0], [2, 0, 0, 0, 0, 0]], dtype=np.int32),
        composition_element_indices=np.array([1, 2], dtype=np.int32),
        composition_counts=np.array([2.0, 1.0]),
        first_aqueous_index=np.int32(1),
        last_aqueous_index=np.int32(1),
        first_mineral_index=np.int32(2),
        last_mineral_index=np.int32(4),
        first_liquid_index=np.int32(5),
        last_liquid_index=np.int32(5),
        first_gas_index=np.int32(6),
        last_gas_index=np.int32(6),
        first_solid_solution_index=np.int32(7),
        last_solid_solution_index=np.int32(8),
    )
    _ = mocker.patch.object(data1, "read_raw_data1", return_value=data)
    return data


@pytest.fixture
def parsed(payload: Data) -> Data1:
    """
    Parse the unmodified `payload` with `read_data1`.

    @param payload The payload returned by the mocked `read_raw_data1`

    @return The parsed data
    """
    _ = payload
    return read_data1("fake.d1")


def basis_species(*species: BasisSpecies) -> Data1:
    """
    Construct a `Data1` containing only hydrogen and the given basis species.

    The temperature-pressure curve is a constant 1 bar over all temperatures.

    @param species The basis species

    @return The data
    """
    return Data1(
        activity_model="SEDH",
        elements={"H": 1.0},
        basis_species={s.name: s for s in species},
        aqueous_species={s.name: AqueousSpecies(name=s.name, molar_mass=s.molar_mass) for s in species},
        minerals={},
        liquids={},
        gases={},
        solid_solutions={},
        tp_curve=PiecewisePolynomial(pieces=(Polynomial(coeffs=(1.0,)),)),
    )


## The basis species `H+`
H_PLUS = BasisSpecies(name="H+", molar_mass=1.0, composition={"H": 1}, charge=1, volume=None)

## A (fictitious) second basis species containing hydrogen
H2_PLUS = BasisSpecies(name="H2+", molar_mass=2.0, composition={"H": 2}, charge=2, volume=None)


def test_get_basis_species_finds_species() -> None:
    """Ensure that `get_basis_species` returns the basis species containing an element."""
    assert basis_species(H_PLUS).get_basis_species("H") == H_PLUS


def test_get_basis_species_prefers_species_of_only_that_element() -> None:
    """Ensure that `get_basis_species` returns the basis species consisting only of an element shared by others."""
    water = BasisSpecies(
        name="H2O",
        molar_mass=18.0,
        composition={"H": 2, "O": 1},
        charge=0,
        volume=None,
    )
    assert basis_species(water, H_PLUS).get_basis_species("H") == H_PLUS


def test_get_basis_species_returns_none_if_missing() -> None:
    """Ensure that `get_basis_species` returns `None` if no basis species contains the element."""
    assert basis_species(H_PLUS).get_basis_species("Na") is None


def test_get_basis_species_rejects_multiple_matches() -> None:
    """Ensure that `get_basis_species` raises if more than one basis species contains the element."""
    with pytest.raises(ValueError, match="multiple basis species"):
        _ = basis_species(H_PLUS, H2_PLUS).get_basis_species("H")


def test_read_data1_reads_metadata(parsed: Data1) -> None:
    """
    Ensure that `read_data1` records the elements as `float`s in file order, and constructs the T-P curve.

    @param parsed The parsed data
    """
    assert parsed.elements == {"H": 1.0, "O": 16.0}
    assert list(parsed.elements) == ["H", "O"]
    assert all(type(weight) is float for weight in parsed.elements.values())
    assert parsed.tp_curve is not None
    assert [piece.domain for piece in parsed.tp_curve.pieces] == [(0.0, 5.0), (5.0, 10.0)]
    assert [piece.coeffs for piece in parsed.tp_curve.pieces] == [(1.0,), (1.0,)]


def test_read_data1_reads_basis_species(parsed: Data1) -> None:
    """
    Ensure that `read_data1` constructs the basis species.

    @param parsed The parsed data
    """
    assert parsed.basis_species == {
        "H+": BasisSpecies(name="H+", molar_mass=1.0, composition={"H": 2, "O": 1}, charge=1, volume=None),
    }


@pytest.mark.parametrize(
    ("category", "expected"),
    [
        ("aqueous_species", AqueousSpecies(name="H+", molar_mass=np.float64(1.0))),
        (
            "minerals",
            [
                Mineral(name="Calcite", molar_mass=np.float64(100.09)),
                Mineral(name="EM1", molar_mass=np.float64(50.0)),
                Mineral(name="EM2", molar_mass=np.float64(70.0)),
            ],
        ),
        ("liquids", Liquid(name="H2O(l)", molar_mass=np.float64(18.0))),
        ("gases", Gas(name="CO2(g)", molar_mass=np.float64(44.01))),
    ],
)
def test_read_data1_reads_species(parsed: Data1, category: str, expected: Species | list[Species]) -> None:
    """
    Ensure that `read_data1` constructs the species of each category.

    @param parsed   The parsed data
    @param category The name of the attribute holding the category
    @param expected The species expected in the category, or the single such species
    """
    species = expected if isinstance(expected, list) else [expected]
    actual = getattr(parsed, category)
    assert actual == {s.name: s for s in species}
    assert list(actual) == [s.name for s in species]
    assert all(type(s.molar_mass) is float for s in actual.values())


def test_read_data1_reads_solid_solutions(parsed: Data1) -> None:
    """
    Ensure that `read_data1` constructs each solid solution from all of its end members, with `float` molar masses.

    @param parsed The parsed data
    """
    assert parsed.solid_solutions == {"SOLID1": SolidSolution(name="SOLID1", end_members={"EM1": 50.0, "EM2": 70.0})}
    assert all(type(mass) is float for mass in parsed.solid_solutions["SOLID1"].end_members.values())


@pytest.mark.parametrize(
    ("category", "start", "stop", "previous_stop"),
    [
        ("minerals", "first_mineral_index", "last_mineral_index", "last_aqueous_index"),
        ("gases", "first_gas_index", "last_gas_index", "last_liquid_index"),
    ],
)
def test_read_data1_returns_no_species_for_zero_range(
    payload: Data,
    category: str,
    start: str,
    stop: str,
    previous_stop: str,
) -> None:
    """
    Ensure that `read_data1` constructs no species for a category whose range starts at zero.

    For a data file with no species in the category, `EQLIB/indata` sets the
    start of its range to zero and leaves the end at the end of the preceding
    range.

    @param payload       The payload returned by the mocked `read_raw_data1`
    @param category      The name of the attribute holding the category
    @param start         The name of the payload field holding the start of the range
    @param stop          The name of the payload field holding the end of the range
    @param previous_stop The name of the payload field holding the end of the preceding range
    """
    setattr(payload, start, np.int32(0))
    setattr(payload, stop, getattr(payload, previous_stop))
    assert getattr(read_data1("fake.d1"), category) == {}


def test_read_data1_returns_no_solid_solutions_for_zero_range(payload: Data) -> None:
    """
    Ensure that `read_data1` constructs no solid solutions for a data file with neither gases nor solid solutions.

    For such a file, `EQLIB/indata` sets the start of the gas range to zero and
    both ends of the solid-solution range to zero. The payload is truncated
    after `H2O(l)` and its ranges set accordingly.

    @param payload The payload returned by the mocked `read_raw_data1`
    """
    num_species = int(payload.last_liquid_index)
    payload.species_names = payload.species_names[:num_species]
    payload.species_molar_weights = payload.species_molar_weights[:num_species]
    payload.reaction_coefficients = payload.reaction_coefficients[:num_species]
    payload.charges = payload.charges[:num_species]
    payload.volumes = payload.volumes[:num_species]
    payload.first_gas_index = np.int32(0)
    payload.last_gas_index = payload.last_liquid_index
    payload.first_solid_solution_index = np.int32(0)
    payload.last_solid_solution_index = np.int32(0)
    assert read_data1("fake.d1").solid_solutions == {}


def test_read_data1_reads_only_basis_species(payload: Data) -> None:
    """
    Ensure that `read_data1` reads the basis species of a data file in which every species is a basis species.

    The payload is truncated after `H+`, and the ranges of the minerals, liquids,
    gases and solid solutions set to start at zero.

    @param payload The payload returned by the mocked `read_raw_data1`
    """
    payload.species_names = payload.species_names[:1]
    payload.species_molar_weights = payload.species_molar_weights[:1]
    payload.reaction_coefficients = payload.reaction_coefficients[:1]
    payload.charges = payload.charges[:1]
    payload.volumes = payload.volumes[:1]
    payload.composition_ranges = payload.composition_ranges[:, :1]
    for category in ("mineral", "liquid", "gas", "solid_solution"):
        setattr(payload, f"first_{category}_index", np.int32(0))
    payload.last_solid_solution_index = np.int32(0)
    parsed = read_data1("fake.d1")
    assert list(parsed.basis_species) == ["H+"]
    assert parsed.basis_species["H+"].composition == {"H": 2, "O": 1}
    assert parsed.minerals == parsed.liquids == parsed.gases == {}
    assert parsed.solid_solutions == {}


def test_read_data1_preserves_nonzero_basis_species_volume(payload: Data) -> None:
    """
    Ensure that `read_data1` preserves a nonzero basis-species volume.

    @param payload The payload returned by the mocked `read_raw_data1`
    """
    volume = np.float64(1.5)
    payload.volumes = np.array([volume, *[0.0] * len(OTHER_NAMES)])
    parsed_volume = read_data1("fake.d1").basis_species["H+"].volume
    assert parsed_volume == volume
    assert type(parsed_volume) is float


@pytest.mark.parametrize(
    ("composition_element_indices", "composition_counts", "expected"),
    [
        ([0], [0.0], {}),
        ([0, 1], [0.0, 2.0], {"H": 2}),
        ([1, 0], [2.0, 0.0], {"H": 2}),
    ],
    ids=["null-only", "null-first", "null-last"],
)
def test_read_data1_skips_null_element(
    payload: Data,
    composition_element_indices: list[int],
    composition_counts: list[float],
    expected: dict[str, int],
) -> None:
    """
    Ensure that `read_data1` skips the null element (index 0) in a basis species' composition.

    @param payload                     The payload returned by the mocked `read_raw_data1`
    @param composition_element_indices The element indices of the composition of `H+`
    @param composition_counts          The element counts of the composition of `H+`
    @param expected                    The expected composition of `H+`
    """
    payload.composition_ranges = np.array(
        [
            [1, 0, 0, 0, 0, 0],
            [len(composition_element_indices), 0, 0, 0, 0, 0],
        ],
        dtype=np.int32,
    )
    payload.composition_element_indices = np.array(composition_element_indices, dtype=np.int32)
    payload.composition_counts = np.array(composition_counts)
    assert read_data1("fake.d1").basis_species["H+"].composition == expected


def disable_species_ranges(payload: Data) -> None:
    """
    Set the start of the aqueous, mineral, liquid and gas ranges to zero so that only basis species are parsed.

    @param payload The payload to modify
    """
    payload.first_aqueous_index = np.int32(0)
    payload.first_mineral_index = np.int32(0)
    payload.first_liquid_index = np.int32(0)
    payload.first_gas_index = np.int32(0)


@pytest.mark.parametrize(
    ("raw", "expected"),
    [(b"SEDH    ", "SEDH"), (b"Pitzer  ", "Pitzer")],
    ids=["sedh", "pitzer"],
)
def test_read_data1_reads_activity_model(payload: Data, raw: bytes, expected: str) -> None:
    """
    Ensure that `read_data1` records the activity coefficient model keystring, stripped of its blank padding.

    @param payload  The payload returned by the mocked `read_raw_data1`
    @param raw      The blank-padded keystring, as read from the file
    @param expected The recorded keystring
    """
    payload.activity_model = raw
    assert read_data1("fake.d1").activity_model == expected


@pytest.mark.parametrize(
    ("raw", "match"),
    [
        (b"BDOT    ", r"^fake\.d1: activity model is 'BDOT'"),
        (b"        ", r"^fake\.d1: activity model is ''"),
        (b"Pitz\xe9r  ", r"fake\.d1: name .* is not ASCII"),
    ],
    ids=["unknown", "blank", "non-ascii"],
)
def test_read_data1_rejects_invalid_activity_model(payload: Data, raw: bytes, match: str) -> None:
    """
    Ensure that `read_data1` raises a `Data1Error`, naming the file once, for an unknown or non-ASCII activity model.

    @param payload The payload returned by the mocked `read_raw_data1`
    @param raw     The invalid keystring, as read from the file
    @param match   A pattern matching the expected error message
    """
    payload.activity_model = raw
    with pytest.raises(Data1Error, match=match) as excinfo:
        _ = read_data1("fake.d1")
    assert str(excinfo.value).count("fake.d1") == 1


@pytest.mark.parametrize("activity_model", ["SEDH", "Pitzer"])
def test_activity_model_round_trips(parsed: Data1, activity_model: str) -> None:
    """
    Ensure that the activity model survives a MessagePack round trip.

    @param parsed         The parsed data
    @param activity_model A valid activity model keystring
    """
    data = msgspec.structs.replace(parsed, activity_model=activity_model)
    assert msgspec.msgpack.decode(msgspec.msgpack.encode(data), type=Data1).activity_model == activity_model


def test_decode_rejects_unknown_activity_model(parsed: Data1) -> None:
    """
    Ensure that decoding a `Data1` with an unknown activity model raises a `msgspec.ValidationError`.

    @param parsed The parsed data
    """
    encoded = msgspec.msgpack.encode({**msgspec.structs.asdict(parsed), "activity_model": "BDOT"})
    with pytest.raises(msgspec.ValidationError, match="activity model is 'BDOT'"):
        _ = msgspec.msgpack.decode(encoded, type=Data1)


@pytest.mark.parametrize(
    ("field", "index", "value", "basis_only"),
    [
        ("element_names", 1, b"O\xe9", False),
        ("species_names", 1, b"Calcit\xe9                 ", False),
        ("species_names", 0, b"H\xc3\xa9+                    ", True),
        ("species_names", 6, b"EM\xe9                     SOLID1", False),
        ("species_names", 6, b"EM1                     SOLID\xe9", False),
    ],
    ids=["element-name", "species-name", "basis-species-name", "end-member-name", "solid-solution-name"],
)
def test_read_data1_rejects_non_ascii_names(
    payload: Data, field: str, index: int, value: bytes, *, basis_only: bool
) -> None:
    """
    Ensure that `read_data1` raises a `Data1Error`, naming the file once, if a name is not ASCII.

    @param payload    The payload returned by the mocked `read_raw_data1`
    @param field      The name of the payload field to modify
    @param index      The index of the entry to replace
    @param value      The replacement entry, containing a non-ASCII byte
    @param basis_only Whether to disable all but the basis species, so that the basis-species loop reads the value
    """
    cast("Array1D[np.bytes_]", getattr(payload, field))[index] = value
    if basis_only:
        disable_species_ranges(payload)
    with pytest.raises(Data1Error, match=r"fake\.d1") as excinfo:
        _ = read_data1("fake.d1")
    assert str(excinfo.value).count("fake.d1") == 1


@pytest.mark.parametrize(
    ("field", "index", "value", "match"),
    [
        ("species_molar_weights", 1, -1.0, "species 'Calcite' has negative molar mass"),
        ("species_molar_weights", 1, np.nan, "species 'Calcite' has non-finite molar mass"),
        ("volumes", 0, np.nan, r"basis species 'H\+' has non-finite volume"),
        ("species_molar_weights", 6, np.nan, "end member 'EM1' of solid solution 'SOLID1' has non-finite molar mass"),
        ("pressure_coefficients", (0, 1), 2.0, "polynomials 0 and 1 do not agree"),
    ],
    ids=["negative-molar-mass", "nan-molar-mass", "nan-volume", "nan-end-member-molar-mass", "discontinuous-curve"],
)
def test_read_data1_wraps_invalid_contents(
    payload: Data, field: str, index: int | tuple[int, int], value: float, match: str
) -> None:
    """
    Ensure that `read_data1` raises a `Data1Error`, prefixed with the filename, if a constructed object is invalid.

    @param payload The payload returned by the mocked `read_raw_data1`
    @param field   The name of the payload field to modify
    @param index   The index of the entry to replace
    @param value   The replacement entry, which makes the constructed object invalid
    @param match   A pattern matching the constructor's error message
    """
    cast("Array1D[np.float64]", getattr(payload, field))[index] = value
    with pytest.raises(Data1Error, match=rf"^fake\.d1: {match}") as excinfo:
        _ = read_data1("fake.d1")
    assert isinstance(excinfo.value.__cause__, ValueError)
    assert not isinstance(excinfo.value.__cause__, Data1Error)


@pytest.mark.parametrize(
    "error",
    [Data1Error("bad.d1: not a data1 file"), UnicodeEncodeError("mbcs", "bad.d1", 0, 1, "unrepresentable")],
    ids=["data1-error", "unicode-encode-error"],
)
def test_read_data1_does_not_wrap_read_errors(mocker: MockerFixture, error: ValueError) -> None:
    """
    Ensure that `read_data1` re-raises a `Data1Error` or `UnicodeEncodeError` from `read_raw_data1` unchanged.

    @param mocker The pytest-mock mocker fixture
    @param error  The error raised by the mocked `read_raw_data1`
    """
    _ = mocker.patch.object(data1, "read_raw_data1", side_effect=error)
    with pytest.raises(type(error)) as excinfo:
        _ = read_data1("bad.d1")
    assert excinfo.value is error


@pytest.mark.parametrize(
    ("name", "expected"),
    [("H+", 1.0), ("Calcite", 100.09), ("H2O(l)", 18.0), ("CO2(g)", 44.01), ("EM1", 50.0)],
)
def test_molar_mass(parsed: Data1, name: str, expected: float) -> None:
    """
    Ensure that `molar_mass` finds species of every category, including solid-solution end members, as a `float`.

    @param parsed   The parsed data
    @param name     The name of the species
    @param expected The expected molar mass
    """
    mass = parsed.molar_mass(name)
    assert mass == expected
    assert type(mass) is float


@pytest.mark.parametrize(
    "mole_fractions",
    [
        {"EM1": 0.25, "EM2": 0.75},
        {"EM1": np.float64(0.25), "EM2": np.float64(0.75)},
        {"EM1": np.float32(0.25), "EM2": np.float32(0.75)},
    ],
    ids=["floats", "float64s", "float32s"],
)
def test_molar_mass_of_solid_solution(parsed: Data1, mole_fractions: dict[str, float | np.floating]) -> None:
    """
    Ensure that `molar_mass` computes the molar mass of a solid solution from its mole fractions, as a `float`.

    @param parsed         The parsed data
    @param mole_fractions The end-member mole fractions
    """
    mass = parsed.molar_mass("SOLID1", mole_fractions)
    assert type(mass) is float
    assert mass == pytest.approx(0.25 * 50.0 + 0.75 * 70.0, rel=1e-6)


def test_molar_mass_of_solid_solution_requires_mole_fractions(parsed: Data1) -> None:
    """
    Ensure that `molar_mass` raises a `ValueError` for a solid solution without mole fractions.

    @param parsed The parsed data
    """
    with pytest.raises(ValueError, match="mole_fractions is required"):
        _ = parsed.molar_mass("SOLID1")


@pytest.mark.parametrize("name", ["H+", "Calcite", "EM1"])
def test_molar_mass_rejects_mole_fractions_for_non_solid_solution(parsed: Data1, name: str) -> None:
    """
    Ensure that `molar_mass` raises a `ValueError` if mole fractions are given for anything but a solid solution.

    @param parsed The parsed data
    @param name   The name of a species or end member that is not a solid solution
    """
    with pytest.raises(ValueError, match="only allowed for solid solutions"):
        _ = parsed.molar_mass(name, {"EM1": np.float64(0.25), "EM2": np.float64(0.75)})


def test_molar_mass_rejects_unknown_species(parsed: Data1) -> None:
    """
    Ensure that `molar_mass` raises a `KeyError` for an unknown species.

    @param parsed The parsed data
    """
    with pytest.raises(KeyError, match="no species named") as excinfo:
        _ = parsed.molar_mass("Unknown")
    assert "fake.d1" not in str(excinfo.value)


def test_compute_molar_mass(parsed: Data1) -> None:
    """
    Ensure that `compute_molar_mass` sums the atomic weights of a composition.

    @param parsed The parsed data
    """
    mass = parsed.compute_molar_mass({"H": 2, "O": 1})
    assert mass == 18.0
    assert type(mass) is float


@pytest.mark.parametrize(
    ("composition", "error", "match"),
    [
        ({}, ValueError, "at least one element"),
        ({"Xe": 1}, KeyError, "unknown element"),
        ({"H": -1}, ValueError, "negative count"),
    ],
    ids=["empty", "unknown-element", "negative-count"],
)
def test_compute_molar_mass_rejects_invalid_composition(
    parsed: Data1,
    composition: dict[str, int],
    error: type[Exception],
    match: str,
) -> None:
    """
    Ensure that `compute_molar_mass` raises for an invalid composition.

    @param parsed      The parsed data
    @param composition The composition
    @param error       The expected type of exception
    @param match       A pattern matching the expected error message
    """
    with pytest.raises(error, match=match):
        _ = parsed.compute_molar_mass(composition)


def test_does_not_record_filename(parsed: Data1) -> None:
    """
    Ensure that the parsed data does not record the path of the data1 file.

    @param parsed The parsed data
    """
    assert "filename" not in {field.name for field in msgspec.structs.fields(Data1)}
    assert not hasattr(parsed, "filename")


def test_is_frozen(parsed: Data1) -> None:
    """
    Ensure that the fields of the parsed data cannot be reassigned.

    @param parsed The parsed data
    """
    with pytest.raises(AttributeError):
        parsed.minerals = {}  # pyrefly: ignore[read-only]


@pytest.mark.parametrize("fmt", [pytest.param(msgspec.msgpack, id="msgpack"), pytest.param(msgspec.yaml, id="yaml")])
def test_round_trip(parsed: Data1, fmt: ModuleType) -> None:
    """
    Ensure that the parsed data, built from numpy values, survives a round trip through a serialization format.

    @param parsed The parsed data
    @param fmt    The msgspec module of the serialization format
    """
    assert fmt.decode(fmt.encode(parsed), type=Data1) == parsed
