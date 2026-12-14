"""
Test the parsed data1 file representation `eq36.outputs.data1.Data1`.

`read_data1` is tested against a small, hand-built `Data` payload rather
than a data1 file by replacing `eq36.outputs.data1.read_raw_data1`.
"""

from __future__ import annotations

import re
from typing import TYPE_CHECKING, cast

import msgspec
import numpy as np
import pytest

from eq36.lib import Data1Error, RawData
from eq36.outputs import data1
from eq36.outputs.data1 import (
    AqueousSpecies,
    BasisType,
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
def payload(mocker: MockerFixture) -> RawData:
    """
    Construct a small `RawData` payload and make `eq36.outputs.data1.read_raw_data1` return it.

    The payload contains the basis (and aqueous) species `H+`, the minerals
    `Calcite`, `EM1` and `EM2`, the liquid `H2O(l)`, the gas `CO2(g)` and the
    solid solution `SOLID1`, whose end members are `EM1` and `EM2`. As in a
    real data1 file, the end members are also pure minerals. Tests may modify
    the payload before calling `read_data1`.

    @param mocker The pytest-mock mocker fixture

    @return The payload
    """
    data = RawData(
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
        composition_ranges=np.array([[1, 0, 0, 0, 0, 0], [2, 0, 0, 0, 0, 0]], dtype=np.int32),
        composition_element_indices=np.array([1, 2], dtype=np.int32),
        composition_counts=np.array([2.0, 1.0]),
        reaction_ranges=np.array([[1, *[2] * len(OTHER_NAMES)], [1, *[3] * len(OTHER_NAMES)]], dtype=np.int32),
        reaction_species_indices=np.array([0, 1, 1], dtype=np.int32),
        basis_species_indices=np.array([1], dtype=np.int32),
        num_basis_species=np.int32(1),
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
def parsed(payload: RawData) -> Data1:
    """
    Parse the unmodified `payload` with `read_data1`.

    @param payload The payload returned by the mocked `read_raw_data1`

    @return The parsed data
    """
    _ = payload
    return read_data1("fake.d1")


def with_aqueous_species(*species: AqueousSpecies) -> Data1:
    """
    Construct a `Data1` containing only hydrogen and the given aqueous species.

    The temperature-pressure curve is a constant 1 bar over all temperatures.

    @param species The aqueous species, in order

    @return The data
    """
    return Data1(
        activity_model="SEDH",
        elements={"H": 1.0},
        aqueous_species={s.name: s for s in species},
        minerals={},
        liquids={},
        gases={},
        solid_solutions={},
        tp_curve=PiecewisePolynomial(pieces=(Polynomial(coeffs=(1.0,)),)),
    )


## The strict basis species `H+`
H_PLUS = AqueousSpecies(name="H+", molar_mass=1.0, composition={"H": 1}, charge=1, basis=BasisType.STRICT)

## A (fictitious) second strict basis species containing hydrogen
H2_PLUS = AqueousSpecies(name="H2+", molar_mass=2.0, composition={"H": 2}, charge=2, basis=BasisType.STRICT)

## The strict basis species `H2O`
WATER = AqueousSpecies(name="H2O", molar_mass=18.0, composition={"H": 2, "O": 1}, charge=0, basis=BasisType.STRICT)

## The auxiliary basis species `CO3--`
CARBONATE = AqueousSpecies(
    name="CO3--", molar_mass=60.0, composition={"C": 1, "O": 3}, charge=-2, basis=BasisType.AUXILIARY
)

## The auxiliary basis species `HCO3-`
BICARBONATE = AqueousSpecies(
    name="HCO3-", molar_mass=61.0, composition={"C": 1, "H": 1, "O": 3}, charge=-1, basis=BasisType.AUXILIARY
)

## The auxiliary basis species `HS-`
BISULFIDE = AqueousSpecies(
    name="HS-", molar_mass=33.1, composition={"H": 1, "S": 1}, charge=-1, basis=BasisType.AUXILIARY
)

## The non-basis aqueous species `NaCl(aq)`
SALT = AqueousSpecies(name="NaCl(aq)", molar_mass=58.4, composition={"Cl": 1, "Na": 1}, charge=0)

## A `Data1` with strict basis, auxiliary basis and non-basis aqueous species, interleaved
MIXED = with_aqueous_species(WATER, CARBONATE, H_PLUS, SALT, BICARBONATE, BISULFIDE)


def test_get_strict_basis_species_finds_species() -> None:
    """Ensure that `get_strict_basis_species` returns the strict basis species containing an element."""
    assert with_aqueous_species(H_PLUS).get_strict_basis_species("H") == H_PLUS


def test_get_strict_basis_species_prefers_species_of_only_that_element() -> None:
    """Ensure that `get_strict_basis_species` returns the strict basis species consisting only of a shared element."""
    assert with_aqueous_species(WATER, H_PLUS).get_strict_basis_species("H") == H_PLUS


def test_get_strict_basis_species_returns_none_if_missing() -> None:
    """Ensure that `get_strict_basis_species` returns `None` if no strict basis species contains the element."""
    assert with_aqueous_species(H_PLUS).get_strict_basis_species("Na") is None


def test_get_strict_basis_species_rejects_multiple_matches() -> None:
    """Ensure that `get_strict_basis_species` raises if more than one strict basis species contains the element."""
    with pytest.raises(ValueError, match="multiple basis species"):
        _ = with_aqueous_species(H_PLUS, H2_PLUS).get_strict_basis_species("H")


@pytest.mark.parametrize("element", ["C", "S", "Na"])
def test_get_strict_basis_species_ignores_other_species(element: str) -> None:
    """
    Ensure that `get_strict_basis_species` ignores auxiliary basis and non-basis species containing the element.

    @param element An element found only in auxiliary basis or non-basis species
    """
    assert MIXED.get_strict_basis_species(element) is None


def test_basis_properties_partition_aqueous_species() -> None:
    """Ensure that the strict, auxiliary and non-basis properties split the aqueous species, each in file order."""
    assert MIXED.strict_basis_species == {"H2O": WATER, "H+": H_PLUS}
    assert list(MIXED.strict_basis_species) == ["H2O", "H+"]
    assert MIXED.auxiliary_basis_species == {"CO3--": CARBONATE, "HCO3-": BICARBONATE, "HS-": BISULFIDE}
    assert list(MIXED.auxiliary_basis_species) == ["CO3--", "HCO3-", "HS-"]
    assert MIXED.non_basis_species == {"NaCl(aq)": SALT}


@pytest.mark.parametrize(
    ("element", "expected"),
    [
        ("C", (CARBONATE, BICARBONATE)),
        ("O", (CARBONATE, BICARBONATE)),
        ("H", (BICARBONATE, BISULFIDE)),
        ("S", (BISULFIDE,)),
        ("Na", ()),
        ("Xe", ()),
    ],
    ids=["C", "O", "H", "S", "non-basis-only", "absent"],
)
def test_get_auxiliary_basis_species(element: str, expected: tuple[AqueousSpecies, ...]) -> None:
    """
    Ensure that `get_auxiliary_basis_species` returns every auxiliary basis species containing an element, in order.

    Unlike `get_strict_basis_species`, `H` and `O` get no special treatment.

    @param element  The element
    @param expected The expected auxiliary basis species
    """
    assert MIXED.get_auxiliary_basis_species(element) == expected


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


def test_read_data1_reads_aqueous_species(parsed: Data1) -> None:
    """
    Ensure that `read_data1` constructs the aqueous species, with their compositions, charges and basis roles.

    @param parsed The parsed data
    """
    h_plus = AqueousSpecies(name="H+", molar_mass=1.0, composition={"H": 2, "O": 1}, charge=1, basis=BasisType.STRICT)
    assert parsed.aqueous_species == {"H+": h_plus}
    assert parsed.strict_basis_species == {"H+": h_plus}
    assert parsed.auxiliary_basis_species == parsed.non_basis_species == {}


@pytest.mark.parametrize(
    ("reaction_range", "num_basis_species", "basis_species_indices", "expected"),
    [
        ((1, 1), 1, [1], BasisType.STRICT),
        ((2, 3), 1, [1], BasisType.AUXILIARY),
        ((1, 1), 0, [1], None),
        ((1, 1), 1, [0], None),
    ],
    ids=["strict", "auxiliary", "not-in-basis", "unmatched-basis-entry"],
)
def test_read_data1_classifies_basis_role(
    payload: RawData,
    reaction_range: tuple[int, int],
    num_basis_species: int,
    basis_species_indices: list[int],
    expected: BasisType | None,
) -> None:
    """
    Ensure that `read_data1` marks a basis species as strict if its reaction is only the null species, else auxiliary.

    A species is a basis species only if it is among the first `num_basis_species` entries of
    `basis_species_indices`; an entry of 0, for a name that matched no species, is ignored. In the payload, the
    first entry of `reaction_species_indices` is the null species, and the second and third make up a reaction.

    @param payload               The payload returned by the mocked `read_raw_data1`
    @param reaction_range        The 1-based start and end of the reaction of `H+` in `reaction_species_indices`
    @param num_basis_species     The number of valid entries in `basis_species_indices`
    @param basis_species_indices The 1-based species indices of the basis species
    @param expected              The expected basis role of `H+`
    """
    payload.reaction_ranges[:, 0] = reaction_range
    payload.num_basis_species = np.int32(num_basis_species)
    payload.basis_species_indices = np.array(basis_species_indices, dtype=np.int32)
    assert read_data1("fake.d1").aqueous_species["H+"].basis is expected


@pytest.mark.parametrize(
    ("category", "expected"),
    [
        (
            "minerals",
            [
                Mineral(name="Calcite", molar_mass=np.float64(100.09), composition={}),
                Mineral(name="EM1", molar_mass=np.float64(50.0), composition={}),
                Mineral(name="EM2", molar_mass=np.float64(70.0), composition={}),
            ],
        ),
        ("liquids", Liquid(name="H2O(l)", molar_mass=np.float64(18.0), composition={})),
        ("gases", Gas(name="CO2(g)", molar_mass=np.float64(44.01), composition={})),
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
    payload: RawData,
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


def test_read_data1_returns_no_solid_solutions_for_zero_range(payload: RawData) -> None:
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
    payload.first_gas_index = np.int32(0)
    payload.last_gas_index = payload.last_liquid_index
    payload.first_solid_solution_index = np.int32(0)
    payload.last_solid_solution_index = np.int32(0)
    assert read_data1("fake.d1").solid_solutions == {}


def test_read_data1_reads_only_basis_species(payload: RawData) -> None:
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
    payload.composition_ranges = payload.composition_ranges[:, :1]
    for category in ("mineral", "liquid", "gas", "solid_solution"):
        setattr(payload, f"first_{category}_index", np.int32(0))
    payload.last_solid_solution_index = np.int32(0)
    parsed = read_data1("fake.d1")
    assert list(parsed.strict_basis_species) == ["H+"]
    assert parsed.aqueous_species["H+"].composition == {"H": 2, "O": 1}
    assert parsed.minerals == parsed.liquids == parsed.gases == {}
    assert parsed.solid_solutions == {}


def give_composition(payload: RawData, index: int, counts: list[float]) -> None:
    """
    Give a species of the payload a composition of `H` and `O`, appended to the composition arrays.

    @param payload The payload to modify
    @param index   The 0-based index of the species
    @param counts  The counts of `H` and `O`
    """
    start = len(payload.composition_counts) + 1
    payload.composition_element_indices = np.array([*payload.composition_element_indices, 1, 2], dtype=np.int32)
    payload.composition_counts = np.array([*payload.composition_counts, *counts])
    payload.composition_ranges[:, index] = [start, start + 1]


def test_read_data1_keeps_fractional_mineral_counts(payload: RawData) -> None:
    """
    Ensure that `read_data1` keeps a mineral's fractional counts, as Python `float`s.

    @param payload The payload returned by the mocked `read_raw_data1`
    """
    give_composition(payload, 1, [0.5, 1.5])
    composition = read_data1("fake.d1").minerals["Calcite"].composition
    assert composition == {"H": 0.5, "O": 1.5}
    assert all(type(count) is float for count in composition.values())


@pytest.mark.parametrize(
    ("index", "category", "name"),
    [(4, "liquids", "H2O(l)"), (5, "gases", "CO2(g)")],
    ids=["liquid", "gas"],
)
def test_read_data1_reads_integral_counts_as_int(payload: RawData, index: int, category: str, name: str) -> None:
    """
    Ensure that `read_data1` stores the whole-number counts of a liquid or gas as Python `int`s.

    @param payload  The payload returned by the mocked `read_raw_data1`
    @param index    The 0-based index of the species
    @param category The name of the attribute holding the species' category
    @param name     The name of the species
    """
    give_composition(payload, index, [2.0, 1.0])
    composition = getattr(read_data1("fake.d1"), category)[name].composition
    assert composition == {"H": 2, "O": 1}
    assert all(type(count) is int for count in composition.values())


@pytest.mark.parametrize(
    ("index", "name"),
    [(0, "H+"), (4, "H2O(l)"), (5, "CO2(g)")],
    ids=["aqueous", "liquid", "gas"],
)
def test_read_data1_rejects_fractional_integral_counts(payload: RawData, index: int, name: str) -> None:
    """
    Ensure that `read_data1` raises a `Data1Error`, naming the file, for a fractional count of an integral species.

    @param payload The payload returned by the mocked `read_raw_data1`
    @param index   The 0-based index of the species
    @param name    The name of the species
    """
    give_composition(payload, index, [1.5, 1.0])
    with pytest.raises(
        Data1Error, match=rf"^fake\.d1: element 'H' of species '{re.escape(name)}' has non-integral count 1\.5$"
    ):
        _ = read_data1("fake.d1")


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
    payload: RawData,
    composition_element_indices: list[int],
    composition_counts: list[float],
    expected: dict[str, int],
) -> None:
    """
    Ensure that `read_data1` skips the null element (index 0) in an aqueous species' composition.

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
    assert read_data1("fake.d1").aqueous_species["H+"].composition == expected


@pytest.mark.parametrize(
    ("raw", "expected"),
    [(b"SEDH    ", "SEDH"), (b"Pitzer  ", "Pitzer")],
    ids=["sedh", "pitzer"],
)
def test_read_data1_reads_activity_model(payload: RawData, raw: bytes, expected: str) -> None:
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
def test_read_data1_rejects_invalid_activity_model(payload: RawData, raw: bytes, match: str) -> None:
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
    ("field", "index", "value"),
    [
        ("element_names", 1, b"O\xe9"),
        ("species_names", 1, b"Calcit\xe9                 "),
        ("species_names", 0, b"H\xc3\xa9+                    "),
        ("species_names", 6, b"EM\xe9                     SOLID1"),
        ("species_names", 6, b"EM1                     SOLID\xe9"),
    ],
    ids=["element-name", "species-name", "aqueous-species-name", "end-member-name", "solid-solution-name"],
)
def test_read_data1_rejects_non_ascii_names(payload: RawData, field: str, index: int, value: bytes) -> None:
    """
    Ensure that `read_data1` raises a `Data1Error`, naming the file once, if a name is not ASCII.

    @param payload    The payload returned by the mocked `read_raw_data1`
    @param field      The name of the payload field to modify
    @param index      The index of the entry to replace
    @param value      The replacement entry, containing a non-ASCII byte
    """
    cast("Array1D[np.bytes_]", getattr(payload, field))[index] = value
    with pytest.raises(Data1Error, match=r"fake\.d1") as excinfo:
        _ = read_data1("fake.d1")
    assert str(excinfo.value).count("fake.d1") == 1


@pytest.mark.parametrize(
    ("field", "index", "value", "match"),
    [
        ("species_molar_weights", 1, -1.0, "species 'Calcite' has negative molar mass"),
        ("species_molar_weights", 1, np.nan, "species 'Calcite' has non-finite molar mass"),
        ("composition_counts", 0, -2.0, r"element 'H' of species 'H\+' has negative count"),
        ("species_molar_weights", 6, np.nan, "end member 'EM1' of solid solution 'SOLID1' has non-finite molar mass"),
        ("pressure_coefficients", (0, 1), 2.0, "polynomials 0 and 1 do not agree"),
    ],
    ids=["negative-molar-mass", "nan-molar-mass", "negative-count", "nan-end-member-molar-mass", "discontinuous-curve"],
)
def test_read_data1_wraps_invalid_contents(
    payload: RawData, field: str, index: int | tuple[int, int], value: float, match: str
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


@pytest.mark.parametrize("end", ["first", "last"])
def test_read_data1_reads_no_aqueous_species_for_empty_range(payload: RawData, end: str) -> None:
    """
    Ensure that `read_data1` reads no aqueous species if either end of the aqueous species range is zero.

    The other species are read as usual.

    @param payload The payload returned by the mocked `read_raw_data1`
    @param end     The end of the aqueous species range that is set to zero
    """
    expected = read_data1("fake.d1")
    setattr(payload, f"{end}_aqueous_index", np.int32(0))

    parsed = read_data1("fake.d1")

    assert parsed.aqueous_species == {}
    assert parsed.strict_basis_species == parsed.auxiliary_basis_species == {}
    assert (parsed.minerals, parsed.liquids, parsed.gases) == (expected.minerals, expected.liquids, expected.gases)
