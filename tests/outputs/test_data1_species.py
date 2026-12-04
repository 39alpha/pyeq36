"""Test the species and solid-solution types in `eq36.outputs.data1`."""

from __future__ import annotations

from typing import TYPE_CHECKING

import msgspec
import numpy as np
import pytest
from hypothesis import example, given
from hypothesis import strategies as st

from eq36.outputs.data1 import AqueousSpecies, BasisType, Gas, Liquid, Mineral, SolidSolution, Species

if TYPE_CHECKING:
    from types import ModuleType

## The serialization formats that species and solid solutions must round trip through
FORMATS = [
    pytest.param(msgspec.msgpack, id="msgpack"),
    pytest.param(msgspec.yaml, id="yaml"),
]

## The species types that add no fields to `Species`, other than narrowing the composition
SIMPLE_SPECIES = [Mineral, Liquid, Gas]

## The species types whose compositions have integral counts
INTEGRAL_SPECIES = [Liquid, Gas]


@pytest.mark.parametrize(
    ("name", "molar_mass", "match"),
    [
        ("", 1.0, "empty name"),
        ("H2O", -1.0, "negative molar mass"),
        ("H2O", np.nan, "non-finite molar mass"),
        ("H2O", np.inf, "non-finite molar mass"),
        ("H2O", -np.inf, "non-finite molar mass"),
    ],
    ids=["empty-name", "negative-molar-mass", "nan-molar-mass", "infinite-molar-mass", "negative-infinite-molar-mass"],
)
def test_species_rejects_invalid_arguments(name: str, molar_mass: float, match: str) -> None:
    """
    Ensure that `Species` (via `Mineral`) raises a `ValueError` for invalid arguments.

    @param name       The name of the species
    @param molar_mass The molar mass of the species
    @param match      A pattern matching the expected error message
    """
    with pytest.raises(ValueError, match=match):
        _ = Mineral(name=name, molar_mass=np.float64(molar_mass), composition={})


@pytest.mark.parametrize(
    ("name", "molar_mass", "match"),
    [("", 1.0, "empty name"), ("H+", -1.0, "negative molar mass"), ("H+", np.nan, "non-finite molar mass")],
    ids=["empty-name", "negative-molar-mass", "nan-molar-mass"],
)
def test_aqueous_species_validates_species_fields(name: str, molar_mass: float, match: str) -> None:
    """
    Ensure that `AqueousSpecies` also validates the fields it inherits from `Species`.

    @param name       The name of the species
    @param molar_mass The molar mass of the species
    @param match      A pattern matching the expected error message
    """
    with pytest.raises(ValueError, match=match):
        _ = AqueousSpecies(name=name, molar_mass=molar_mass, composition={"H": 1}, charge=1)


def make(cls: type[Species], composition: dict[str, float]) -> Species:
    """
    Construct a species named `X` of a given type, with a charge of zero for an aqueous species.

    @param cls         The species type
    @param composition The elemental composition

    @return The species
    """
    if cls is AqueousSpecies:
        # pyrefly: ignore[bad-argument-type]
        return AqueousSpecies(name="X", molar_mass=1.0, composition=composition, charge=0)
    return cls(name="X", molar_mass=1.0, composition=composition)


## Every species type
ALL_SPECIES = [Mineral, Liquid, Gas, AqueousSpecies]


@pytest.mark.parametrize("cls", ALL_SPECIES)
def test_species_rejects_negative_count(cls: type[Species]) -> None:
    """
    Ensure that every species type rejects a negative count in its composition.

    @param cls The species type
    """
    with pytest.raises(ValueError, match=r"^element 'H' of species 'X' has negative count$"):
        _ = make(cls, {"H": -1})


@pytest.mark.parametrize("cls", [*INTEGRAL_SPECIES, AqueousSpecies])
def test_integral_species_rejects_non_integral_count(cls: type[Species]) -> None:
    """
    Ensure that the species types with integral compositions reject a fractional count, rather than truncating it.

    @param cls The species type
    """
    with pytest.raises(ValueError, match=r"^element 'C' of species 'X' has non-integral count 1\.5$"):
        _ = make(cls, {"C": 1.5})


@pytest.mark.parametrize("cls", [*INTEGRAL_SPECIES, AqueousSpecies])
def test_integral_species_converts_counts_to_int(cls: type[Species]) -> None:
    """
    Ensure that integral counts given as floats or numpy values are stored as Python `int`s.

    @param cls The species type
    """
    # pyrefly: ignore[bad-assignment]
    species = make(cls, {"C": 2.0, "O": np.float64(1.0), "H": np.int64(3)})
    assert species.composition == {"C": 2, "O": 1, "H": 3}
    assert all(type(count) is int for count in species.composition.values())


def test_mineral_keeps_fractional_counts() -> None:
    """Ensure that a mineral's counts, including fractional ones, are stored as Python `float`s."""
    # pyrefly: ignore[bad-assignment]
    mineral = make(Mineral, {"Al": 0.96, "Na": np.float32(0.5), "O": 7})
    assert mineral.composition == {"Al": 0.96, "Na": 0.5, "O": 7.0}
    assert all(type(count) is float for count in mineral.composition.values())


@pytest.mark.parametrize("cls", ALL_SPECIES)
def test_species_copies_composition(cls: type[Species]) -> None:
    """
    Ensure that changing the composition passed to a species afterwards does not affect it.

    @param cls The species type
    """
    composition: dict[str, float] = {"H": 1}
    species = make(cls, composition)
    composition["H"] = 99
    assert species.composition == {"H": 1}


@pytest.mark.parametrize(
    ("name", "end_members", "match"),
    [
        ("", {"A": np.float64(1.0)}, "empty name"),
        ("SS", {}, "no end members"),
        ("SS", {"A": np.float64(-1.0)}, "end member 'A' of solid solution 'SS' has negative molar mass"),
        ("SS", {"A": np.float64(np.nan)}, "end member 'A' of solid solution 'SS' has non-finite molar mass"),
        ("SS", {"A": np.float64(np.inf)}, "end member 'A' of solid solution 'SS' has non-finite molar mass"),
    ],
    ids=["empty-name", "no-end-members", "negative-molar-mass", "nan-molar-mass", "infinite-molar-mass"],
)
def test_solid_solution_rejects_invalid_arguments(name: str, end_members: dict[str, float], match: str) -> None:
    """
    Ensure that `SolidSolution` raises a `ValueError` for invalid arguments.

    @param name        The name of the solid solution
    @param end_members The end members of the solid solution
    @param match       A pattern matching the expected error message
    """
    with pytest.raises(ValueError, match=match):
        _ = SolidSolution(name=name, end_members=end_members)


@pytest.mark.parametrize("cls", SIMPLE_SPECIES)
@pytest.mark.parametrize("ftype", [np.float64, np.float32])
def test_species_converts_numpy_molar_mass(cls: type[Species], ftype: type[np.floating]) -> None:
    """
    Ensure that a numpy molar mass is stored as a Python `float`.

    @param cls   The species type
    @param ftype The numpy floating-point type of the molar mass
    """
    # pyrefly: ignore[bad-argument-type]
    species = cls(name="X", molar_mass=ftype(2.5), composition={})
    assert species.molar_mass == 2.5
    assert type(species.molar_mass) is float


def test_aqueous_species_converts_numpy_values() -> None:
    """Ensure that the numpy molar mass and charge of an aqueous species are stored as a Python `float` and `int`."""
    # pyrefly: ignore[bad-argument-type]
    species = AqueousSpecies(name="H+", molar_mass=np.float32(1.0), composition={"H": 1}, charge=np.int64(1))
    assert type(species.molar_mass) is float
    assert type(species.charge) is int


def test_solid_solution_converts_numpy_end_member_masses() -> None:
    """Ensure that numpy end-member molar masses are stored as Python `float`s, in order."""
    # pyrefly: ignore[bad-assignment]
    ss = SolidSolution(name="SS", end_members={"A": np.float64(40.0), "B": np.float32(60.0)})
    assert ss.end_members == {"A": 40.0, "B": 60.0}
    assert list(ss.end_members) == ["A", "B"]
    assert all(type(mass) is float for mass in ss.end_members.values())


## One instance of each species and solid-solution type
INSTANCES = [
    pytest.param(Mineral(name="Halite", molar_mass=58.44, composition={"Cl": 1, "Na": 1}), id="mineral"),
    pytest.param(
        Mineral(name="Analcime", molar_mass=219.0, composition={"Al": 0.96, "H": 2, "Na": 0.96, "O": 7, "Si": 2.04}),
        id="mineral-fractional",
    ),
    pytest.param(Liquid(name="H2O(l)", molar_mass=18.015, composition={"H": 2, "O": 1}), id="liquid"),
    pytest.param(Gas(name="CO2(g)", molar_mass=44.01, composition={"C": 1, "O": 2}), id="gas"),
    pytest.param(
        AqueousSpecies(name="NaCl(aq)", molar_mass=58.44, composition={"Cl": 1, "Na": 1}, charge=0),
        id="aqueous-non-basis",
    ),
    pytest.param(
        AqueousSpecies(
            name="HCO3-", molar_mass=61.02, composition={"C": 1, "H": 1, "O": 3}, charge=-1, basis=BasisType.STRICT
        ),
        id="aqueous-strict-basis",
    ),
    pytest.param(
        AqueousSpecies(
            name="CO3--", molar_mass=60.01, composition={"C": 1, "O": 3}, charge=-2, basis=BasisType.AUXILIARY
        ),
        id="aqueous-auxiliary-basis",
    ),
    pytest.param(SolidSolution(name="SS", end_members={"A": 40.0, "B": 60.0}), id="solid-solution"),
]


@pytest.mark.parametrize("instance", INSTANCES)
def test_is_frozen(instance: Species | SolidSolution) -> None:
    """
    Ensure that the fields of species and solid solutions cannot be reassigned.

    @param instance The species or solid solution
    """
    with pytest.raises(AttributeError):
        instance.name = "other"  # pyrefly: ignore[read-only]


@pytest.mark.parametrize("fmt", FORMATS)
@pytest.mark.parametrize("instance", INSTANCES)
def test_round_trip(fmt: ModuleType, instance: Species | SolidSolution) -> None:
    """
    Ensure that species and solid solutions survive a round trip through a serialization format.

    @param fmt      The msgspec module of the serialization format
    @param instance The species or solid solution
    """
    assert fmt.decode(fmt.encode(instance), type=type(instance)) == instance


@pytest.mark.parametrize(
    ("basis", "encoded"),
    [(None, None), (BasisType.STRICT, "strict"), (BasisType.AUXILIARY, "auxiliary")],
    ids=["non-basis", "strict", "auxiliary"],
)
def test_aqueous_species_encodes_basis(basis: BasisType | None, encoded: str | None) -> None:
    """
    Ensure that the basis role of an aqueous species encodes as its string value, and is omitted if it is `None`.

    @param basis   The basis role of the species
    @param encoded The expected encoded value, or `None` if the field should be omitted
    """
    species = AqueousSpecies(name="X", molar_mass=1.0, composition={}, charge=0, basis=basis)
    fields = msgspec.to_builtins(species)
    assert fields.get("basis") == encoded
    assert ("basis" in fields) is (encoded is not None)


@pytest.mark.parametrize(
    ("cls", "data", "match"),
    [
        (Mineral, {"name": "X", "molar_mass": -1.0, "composition": {}}, "negative molar mass"),
        (
            Mineral,
            {"name": "X", "molar_mass": 1.0, "composition": {"H": -0.5}},
            "element 'H' of species 'X' has negative count",
        ),
        (
            Gas,
            {"name": "X", "molar_mass": 1.0, "composition": {"C": 1.5}},
            r"Expected `int`, got `float` - at `\$\.composition",
        ),
        (
            AqueousSpecies,
            {"name": "H+", "molar_mass": 1.0, "composition": {"H": -1}, "charge": 1},
            r"element 'H' of species 'H\+' has negative count",
        ),
        (
            AqueousSpecies,
            {"name": "H+", "molar_mass": 1.0, "composition": {"H": 1}, "charge": 1, "basis": "primary"},
            "Invalid enum value 'primary'",
        ),
        (SolidSolution, {"name": "SS", "end_members": {}}, "no end members"),
    ],
    ids=[
        "species",
        "mineral-negative-count",
        "gas-fractional-count",
        "aqueous-species",
        "unknown-basis-type",
        "solid-solution",
    ],
)
def test_decode_validates(cls: type[Species | SolidSolution], data: dict[str, object], match: str) -> None:
    """
    Ensure that decoding an invalid species or solid solution raises a `msgspec.ValidationError`.

    @param cls   The type to decode
    @param data  The encoded fields
    @param match A pattern matching the expected error message
    """
    with pytest.raises(msgspec.ValidationError, match=match):
        _ = msgspec.msgpack.decode(msgspec.msgpack.encode(data), type=cls)


@pytest.fixture
def solid_solution() -> SolidSolution:
    """
    Construct a solid solution with end members `A` (40 g/mol) and `B` (60 g/mol).

    @return The solid solution
    """
    return SolidSolution(name="SS", end_members={"A": 40.0, "B": 60.0})


@pytest.mark.parametrize(
    "mole_fractions",
    [
        {"A": 0.25, "B": 0.75},
        {"A": 1, "B": 3},
        {"A": np.float64(0.25), "B": np.float64(0.75)},
        {"A": np.float32(0.25), "B": np.float32(0.75)},
        {"A": np.float32(0.25), "B": np.float64(0.75)},
        {"A": np.float32(0.25), "B": 0.75},
    ],
    ids=["floats", "ints", "float64s", "float32s", "float32-float64", "float32-float"],
)
def test_solid_solution_molar_mass_is_float(
    solid_solution: SolidSolution,
    mole_fractions: dict[str, float | np.floating],
) -> None:
    """
    Ensure that `SolidSolution.molar_mass` accepts Python and numpy mole fractions, and returns a Python `float`.

    @param solid_solution The solid solution
    @param mole_fractions The end-member mole fractions
    """
    mass = solid_solution.molar_mass(mole_fractions)
    assert type(mass) is float
    assert mass == pytest.approx(0.25 * 40.0 + 0.75 * 60.0, rel=1e-6)


@pytest.mark.parametrize(
    ("mole_fractions", "match"),
    [
        ({}, "no mole_fractions"),
        ({"A": np.float64(1.0), "C": np.float64(1.0)}, "unknown end member"),
        ({"A": np.float64(1.0)}, "missing mole fractions"),
        ({"A": np.float64(-0.5), "B": np.float64(1.5)}, "is negative"),
        ({"A": np.float64(np.nan), "B": np.float64(1.0)}, "is not finite"),
        ({"A": np.float64(np.inf), "B": np.float64(1.0)}, "is not finite"),
        ({"A": np.float64(-np.inf), "B": np.float64(1.0)}, "is not finite"),
        ({"A": np.float64(0.0), "B": np.float64(0.0)}, "sum to a positive value"),
        ({"A": np.float64(1e308), "B": np.float64(1e308)}, "sum to a finite value"),
        ({"A": 1e308, "B": 1e308}, "sum to a finite value"),
    ],
    ids=[
        "empty",
        "unknown-end-member",
        "missing-end-member",
        "negative-fraction",
        "nan-fraction",
        "infinite-fraction",
        "negative-infinite-fraction",
        "zero-sum",
        "overflowing-sum",
        "overflowing-float-sum",
    ],
)
def test_solid_solution_molar_mass_rejects_invalid_fractions(
    solid_solution: SolidSolution,
    mole_fractions: dict[str, float | np.floating],
    match: str,
) -> None:
    """
    Ensure that `SolidSolution.molar_mass` raises a `ValueError` for invalid mole fractions.

    @param solid_solution The solid solution
    @param mole_fractions The end-member mole fractions
    @param match          A pattern matching the expected error message
    """
    with pytest.raises(ValueError, match=match):
        _ = solid_solution.molar_mass(mole_fractions)


## End-member molar masses (g/mol): zero (as for `e-`) or bounded away from
## zero so that the weighted sums neither underflow nor overflow
MOLAR_MASSES = st.one_of(st.just(0.0), st.floats(min_value=1e-3, max_value=1e4))

## The largest magnitude of a generated mole fraction, small enough that the
## sums cannot overflow
MAX_FRACTION = 1e6

## Positive mole fractions, bounded so that their (scaled) sums neither
## underflow nor overflow
MOLE_FRACTIONS = st.floats(min_value=1e-6, max_value=MAX_FRACTION).map(np.float64)

## End members, mapping end-member names to molar masses
END_MEMBERS = st.dictionaries(st.text(min_size=1, max_size=8), MOLAR_MASSES, min_size=1, max_size=5)


@st.composite
def compositions(
    draw: st.DrawFn,
    fractions: st.SearchStrategy[np.float64] = MOLE_FRACTIONS,
) -> tuple[SolidSolution, dict[str, np.float64]]:
    """
    Draw a solid solution and a mole fraction for each of its end members.

    @param draw      The Hypothesis draw function
    @param fractions The strategy from which each mole fraction is drawn

    @return The solid solution and its mole fractions
    """
    end_members = draw(END_MEMBERS)
    mole_fractions = {name: draw(fractions) for name in end_members}
    return SolidSolution(name="SS", end_members=end_members), mole_fractions


def tolerance(solid_solution: SolidSolution) -> float:
    """
    Get the absolute tolerance for comparing molar masses of a solid solution.

    @param solid_solution The solid solution

    @return A tolerance relative to the largest end-member molar mass
    """
    return 1e-9 * max(1.0, *solid_solution.end_members.values())


def assert_bounded(solid_solution: SolidSolution, molar_mass: float | np.floating) -> None:
    """
    Assert that a molar mass lies between the smallest and largest end-member molar masses.

    @param solid_solution The solid solution
    @param molar_mass     The molar mass
    """
    masses = solid_solution.end_members.values()
    tol = tolerance(solid_solution)
    assert min(masses) - tol <= molar_mass <= max(masses) + tol


@given(compositions())
def test_solid_solution_molar_mass_is_bounded(composition: tuple[SolidSolution, dict[str, np.float64]]) -> None:
    """
    Ensure that `SolidSolution.molar_mass` lies between the smallest and largest end-member molar masses.

    @param composition The solid solution and its mole fractions
    """
    solid_solution, mole_fractions = composition
    assert_bounded(solid_solution, solid_solution.molar_mass(mole_fractions))


@given(compositions(), st.floats(min_value=1e-3, max_value=1e3))
def test_solid_solution_molar_mass_is_scale_invariant(
    composition: tuple[SolidSolution, dict[str, np.float64]],
    scale: float,
) -> None:
    """
    Ensure that scaling every mole fraction by the same factor does not change `SolidSolution.molar_mass`.

    @param composition The solid solution and its mole fractions
    @param scale       The factor by which every mole fraction is scaled
    """
    solid_solution, mole_fractions = composition
    scaled = {name: fraction * np.float64(scale) for name, fraction in mole_fractions.items()}
    assert solid_solution.molar_mass(scaled) == pytest.approx(
        solid_solution.molar_mass(mole_fractions),
        abs=tolerance(solid_solution),
    )


@given(compositions(), st.data())
def test_solid_solution_molar_mass_of_pure_end_member(
    composition: tuple[SolidSolution, dict[str, np.float64]],
    data: st.DataObject,
) -> None:
    """
    Ensure that `SolidSolution.molar_mass` is an end member's molar mass if only that end member is present.

    @param composition The solid solution and its mole fractions
    @param data        The Hypothesis data object, used to draw the end member present
    """
    solid_solution, mole_fractions = composition
    present = data.draw(st.sampled_from(sorted(mole_fractions)))
    pure = {name: (fraction if name == present else np.float64(0.0)) for name, fraction in mole_fractions.items()}
    assert solid_solution.molar_mass(pure) == pytest.approx(
        solid_solution.end_members[present],
        abs=tolerance(solid_solution),
    )


@given(compositions())
def test_solid_solution_molar_mass_is_independent_of_order(
    composition: tuple[SolidSolution, dict[str, np.float64]],
) -> None:
    """
    Ensure that `SolidSolution.molar_mass` does not depend on the order of the end members or mole fractions.

    @param composition The solid solution and its mole fractions
    """
    solid_solution, mole_fractions = composition
    reordered = SolidSolution(name=solid_solution.name, end_members=dict(reversed(solid_solution.end_members.items())))
    assert reordered.molar_mass(dict(reversed(mole_fractions.items()))) == pytest.approx(
        solid_solution.molar_mass(mole_fractions),
        abs=tolerance(solid_solution),
    )


## Arbitrary mole fractions, including negative, non-finite and large values (whose sums can overflow)
ARBITRARY_FRACTIONS = st.floats().map(np.float64)


@given(compositions(fractions=ARBITRARY_FRACTIONS))
@example((SolidSolution(name="SS", end_members={"0": 1.5}), {"0": np.float64(5e-324)}))
def test_solid_solution_molar_mass_is_bounded_or_rejected(
    composition: tuple[SolidSolution, dict[str, np.float64]],
) -> None:
    """
    Ensure that `SolidSolution.molar_mass` either rejects arbitrary mole fractions or is bounded by the end members.

    @param composition The solid solution and its (arbitrary) mole fractions
    """
    solid_solution, mole_fractions = composition
    try:
        molar_mass = solid_solution.molar_mass(mole_fractions)
    except ValueError:
        return
    assert_bounded(solid_solution, molar_mass)
