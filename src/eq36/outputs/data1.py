# pyrefly: ignore-errors[unnecessary-type-conversion]
"""
Provide the Data1 class to represent the parsed contents of a data1 file.

Also provided are the species and solid solution types from which a `Data1` is
built.

@note Reading a data1 file loads the `libpyeq36` shared library, if it has not
      been already, so it raises a `RuntimeError` if the library cannot be
      loaded (see `eq36.lib.Lib`).
"""

from __future__ import annotations

import math
from collections.abc import Mapping
from enum import Enum
from pathlib import Path
from typing import TYPE_CHECKING, TypeVar

from msgspec import Struct
from msgspec.structs import force_setattr

from eq36.lib import Data1Error, RawData, read_raw_data1
from eq36.polynomials import PiecewisePolynomial, Polynomial

if TYPE_CHECKING:
    from collections.abc import Callable

    import numpy as np


def _ascii_decode(raw: bytes, filename: Path) -> str:
    """
    Decode a name read from a data1 file as ASCII, stripped of whitespace.

    @private

    @param raw      The name, as read from the file
    @param filename The path to the data1 file, used in the error message

    @return The decoded name

    @throws eq36.lib.Data1Error if the name is not ASCII
    """
    try:
        return str(raw.strip(), "ascii")
    except UnicodeDecodeError as e:
        msg = f"{filename}: name {raw.strip()!r} is not ASCII"
        raise Data1Error(msg) from e


class Species(Struct, frozen=True, kw_only=True, omit_defaults=True):
    """
    A named chemical species with a molar mass and an elemental composition.

    A species is constructed from keyword arguments, and its fields cannot be
    reassigned. Its molar mass and counts may be numpy values, but are stored
    as Python `float`s. The composition is copied, so later changes to the
    mapping passed in do not affect the species.
    """

    ## The (non-empty) name of the species
    name: str
    ## The (finite, non-negative) molar mass (g/mol) of the species
    molar_mass: float
    ## The elemental composition, mapping element names to non-negative counts,
    ## which may be fractional
    composition: Mapping[str, float]

    def __post_init__(self) -> None:
        """
        Validate the fields, and convert the molar mass and counts to Python `float`s.

        This runs when a species is constructed or decoded.

        @private

        @throws ValueError if `name` is empty
        @throws ValueError if `molar_mass` is not finite (NaN or infinite)
        @throws ValueError if `molar_mass` is negative
        @throws ValueError if any count in `composition` is negative

        @note When decoding, msgspec raises a `ValueError` from this method as
              a `msgspec.ValidationError`.
        """
        molar_mass = float(self.molar_mass)

        if self.name == "":
            msg = "species has empty name"
            raise ValueError(msg)

        if not math.isfinite(molar_mass):
            msg = f"species {self.name!r} has non-finite molar mass"
            raise ValueError(msg)

        if molar_mass < 0:
            msg = f"species {self.name!r} has negative molar mass"
            raise ValueError(msg)

        for element, count in self.composition.items():
            if count < 0:
                msg = f"element {element!r} of species {self.name!r} has negative count"
                raise ValueError(msg)

        force_setattr(self, "composition", {name: float(count) for name, count in self.composition.items()})
        force_setattr(self, "molar_mass", molar_mass)


class IntegralSpecies(Species, frozen=True, kw_only=True, omit_defaults=True):
    """
    A species whose elemental composition has only whole-number counts.

    Its counts may be given as floats (or numpy values) with integral values,
    but are stored as Python `int`s.
    """

    ## The elemental composition, mapping element names to non-negative,
    ## integral counts
    composition: Mapping[str, int]

    def __post_init__(self) -> None:
        """
        Validate the fields, and convert the counts to Python `int`s.

        This runs when a species is constructed or decoded, after the
        validation of `Species`.

        @private

        @throws ValueError if `Species` rejects the species
        @throws ValueError if any count in `composition` is not a whole number

        @note When decoding, msgspec raises a `ValueError` from this method as
              a `msgspec.ValidationError`.
        """
        super().__post_init__()
        for element, count in self.composition.items():
            if count != int(count):
                msg = f"element {element!r} of species {self.name!r} has non-integral count {count}"
                raise ValueError(msg)
        force_setattr(self, "composition", {name: int(count) for name, count in self.composition.items()})


## A type variable bound to `Species`
SpeciesT = TypeVar("SpeciesT", bound=Species)


class BasisType(str, Enum):
    """The role of an aqueous species in the basis set."""

    ## A strict basis species, which has no reaction on the data file
    STRICT = "strict"
    ## An auxiliary basis species, a basis species with a reaction in terms of
    ## other basis species
    AUXILIARY = "auxiliary"


class AqueousSpecies(IntegralSpecies, frozen=True, kw_only=True, omit_defaults=True):
    """
    An aqueous species, which may be a strict or auxiliary basis species.

    Its charge may be a numpy value, but is stored as a Python `int`.
    """

    ## The role of the species in the basis set, or `None` (the default) if it
    ## is not a basis species
    basis: BasisType | None = None
    ## The electrical charge of the species
    charge: int

    def __post_init__(self) -> None:
        """
        Validate the fields, and convert the charge to a Python `int`.

        This runs when an aqueous species is constructed or decoded, after the
        validation of `IntegralSpecies`.

        @private

        @throws ValueError if `IntegralSpecies` rejects the species

        @note When decoding, msgspec raises a `ValueError` from this method as
              a `msgspec.ValidationError`.
        """
        super().__post_init__()

        force_setattr(self, "charge", int(self.charge))


class Mineral(Species, frozen=True, kw_only=True, omit_defaults=True):
    """A pure mineral, whose elemental composition may have fractional counts."""


class Liquid(IntegralSpecies, frozen=True, kw_only=True, omit_defaults=True):
    """A pure liquid."""


class Gas(IntegralSpecies, frozen=True, kw_only=True, omit_defaults=True):
    """A gas species."""


class SolidSolution(Struct, frozen=True, kw_only=True, omit_defaults=True):
    """
    A solid solution and the molar masses of its end members.

    A solid solution is constructed from keyword arguments, and its fields
    cannot be reassigned. The end-member molar masses may be numpy values, but
    are stored as Python `float`s. The end members are copied, so later changes
    to the dictionary passed in do not affect the solid solution.
    """

    ## The (non-empty) name of the solid solution
    name: str
    ## The (non-empty) end members, mapping end-member names to finite,
    ## non-negative molar masses (g/mol)
    end_members: dict[str, float]

    def __post_init__(self) -> None:
        """
        Validate the name and end members, and convert the molar masses to Python `float`s.

        This runs when a solid solution is constructed or decoded.

        @private

        @throws ValueError if `name` is empty
        @throws ValueError if `end_members` is empty
        @throws ValueError if any end-member molar mass is not finite (NaN or
                infinite)
        @throws ValueError if any end-member molar mass is negative

        @note When decoding, msgspec raises a `ValueError` from this method as
              a `msgspec.ValidationError`.
        """
        if self.name == "":
            msg = "solid solution has empty name"
            raise ValueError(msg)

        if not self.end_members:
            msg = f"solid solution {self.name!r} has no end members"
            raise ValueError(msg)

        end_members = {name: float(molar_mass) for name, molar_mass in self.end_members.items()}
        for end_member_name, molar_mass in end_members.items():
            if not math.isfinite(molar_mass):
                msg = f"end member {end_member_name!r} of solid solution {self.name!r} has non-finite molar mass"
                raise ValueError(msg)

            if molar_mass < 0:
                msg = f"end member {end_member_name!r} of solid solution {self.name!r} has negative molar mass"
                raise ValueError(msg)

        force_setattr(self, "end_members", end_members)

    def molar_mass(self, mole_fractions: Mapping[str, float | np.floating]) -> float:
        """
        Compute the molar mass of the solid solution for a given composition.

        The result is the average of the end-member molar masses weighted by
        `mole_fractions`. Each fraction is divided by the sum of the fractions
        before weighting, so they need not sum to one.

        @param mole_fractions The mole fraction of every end member, mapping
                              end-member names to (finite, non-negative)
                              fractions, which may be numpy values

        @return The weighted-average molar mass (g/mol), as a Python `float`

        @throws ValueError if `mole_fractions` is empty
        @throws ValueError if `mole_fractions` names an unknown end member
        @throws ValueError if `mole_fractions` omits any end member
        @throws ValueError if any mole fraction is not finite (NaN or infinite)
        @throws ValueError if any mole fraction is negative
        @throws ValueError if the mole fractions sum to a non-finite value
                (that is, if the sum overflows)
        @throws ValueError if the mole fractions do not sum to a positive value
        """
        if not mole_fractions:
            msg = "no mole_fractions provided"
            raise ValueError(msg)

        got_names = set(mole_fractions)
        expected_names = set(self.end_members)

        missing = got_names - expected_names
        if missing:
            msg = f"unknown end member(s) for solid solution {self.name!r}: {sorted(missing)}"
            raise ValueError(msg)

        missing = expected_names - got_names
        if missing:
            msg = f"missing mole fractions for end member(s) for solid solution {self.name!r}: {sorted(missing)}"
            raise ValueError(msg)

        for end_member, fraction in mole_fractions.items():
            if not math.isfinite(fraction):
                msg = f"mole fraction for solid solution {self.name!r} end member {end_member!r} is not finite"
                raise ValueError(msg)

            if fraction < 0.0:
                msg = f"mole fraction for solid solution {self.name!r} end member {end_member!r} is negative"
                raise ValueError(msg)

        total = sum(float(f) for f in mole_fractions.values())

        if not math.isfinite(total):
            msg = f"mole fractions for solid solution {self.name!r} must sum to a finite value"
            raise ValueError(msg)
        if total <= 0:
            msg = f"mole fractions for solid solution {self.name!r} must sum to a positive value"
            raise ValueError(msg)

        molar_mass = 0.0
        for name, fraction in mole_fractions.items():
            molar_mass += (float(fraction) / total) * self.end_members[name]
        return float(molar_mass)


def _make_elements(data: RawData, filename: Path) -> tuple[dict[str, float], list[str]]:
    """
    Construct the elements of a data1 file.

    @private

    @param data     The contents of the data1 file, as read by `read_raw_data1`
    @param filename The path to the data1 file, used in error messages

    @return The atomic weights, keyed by element name in file order, and the
            element names in the order in which they appear in the
            file (which the composition element indices refer to)

    @throws eq36.lib.Data1Error if an element name is not ASCII
    """
    element_names: list[str] = []
    elements: dict[str, float] = {}
    for raw_name, weight in zip(data.element_names, data.atomic_weights, strict=True):
        name = _ascii_decode(raw_name, filename)
        element_names.append(name)
        elements[name] = float(weight)
    return elements, element_names


def _composition(data: RawData, element_names: list[str], species_index: int) -> dict[str, float]:
    """
    Construct the elemental composition of a species.

    The composition is read from `composition_ranges`,
    `composition_element_indices` and `composition_counts`, with the counts
    as Python `float`s. Entries for the null element (index 0), which EQ3/6
    assigns to species composed of no elements (such as `e-`), are skipped,
    leaving such a species with an empty composition.

    @private

    @param data          The contents of the data1 file, as read by
                         `read_raw_data1`
    @param element_names The element names, in the order in which they appear
                         in the file (see `_make_elements`)
    @param species_index The 0-based index of the species

    @return The composition, mapping element names to counts
    """
    a = int(data.composition_ranges[0, species_index])
    b = int(data.composition_ranges[1, species_index])
    indices = data.composition_element_indices[a - 1 : b]
    counts = data.composition_counts[a - 1 : b]
    return {element_names[k - 1]: float(n) for j, n in zip(indices, counts, strict=True) if (k := int(j)) != 0}


def _basis_type(data: RawData, species_index: int, basis_indices: set[int]) -> BasisType | None:
    """
    Determine whether a species is a strict or auxiliary basis species.

    A strict basis species has no reaction on the data file, so EQ3/6 gives it
    a reaction of only the null species (species index 0). Any other basis
    species is an auxiliary basis species.

    @private

    @param data          The contents of the data1 file, as read by
                         `read_raw_data1`
    @param species_index The 0-based index of the species
    @param basis_indices The 0-based indices of the basis species

    @return `BasisType.STRICT` or `BasisType.AUXILIARY` for a basis species,
            and `None` otherwise
    """
    if species_index not in basis_indices:
        return None

    a = int(data.reaction_ranges[0, species_index])
    b = int(data.reaction_ranges[1, species_index])
    if a == b and int(data.reaction_species_indices[a - 1]) == 0:
        return BasisType.STRICT
    return BasisType.AUXILIARY


def _make_aqueous_species(data: RawData, element_names: list[str], filename: Path) -> dict[str, AqueousSpecies]:
    """
    Construct the aqueous species of a data1 file.

    The aqueous species are those in the aqueous index range. The name of each
    is the first 24 characters of its entry, and its composition is read with
    `_composition`, with the counts converted to integers. The basis
    species, strict and auxiliary, are those in `basis_species_indices`, and
    each is marked with its role (see `_basis_type`). If a name repeats, only
    the last such species is kept, in the position of the first.

    @private

    @param data          The contents of the data1 file, as read by
                         `read_raw_data1`
    @param element_names The element names, in the order in which they appear
                         in the file (see `_make_elements`)
    @param filename      The path to the data1 file, used in error messages

    @return The aqueous species, keyed by name in file order; empty if either
            end of the aqueous index range is non-positive

    @throws eq36.lib.Data1Error if a name is not ASCII
    @throws ValueError if `AqueousSpecies` rejects a species
    """
    aqueous_species: dict[str, AqueousSpecies] = {}
    start, stop = int(data.first_aqueous_index), int(data.last_aqueous_index)
    if start <= 0 or stop <= 0:
        return aqueous_species

    count = int(data.num_basis_species)
    basis_indices = {int(ns) - 1 for ns in data.basis_species_indices[:count] if ns > 0}

    for i in range(start - 1, stop):
        name = _ascii_decode(data.species_names[i][:24], filename)

        composition = _composition(data, element_names, i)
        for element, count in composition.items():
            if count != int(count):
                msg = f"element {element!r} of species {name!r} has non-integral count {count}"
                raise ValueError(msg)

        aqueous_species[name] = AqueousSpecies(
            name=name,
            molar_mass=float(data.species_molar_weights[i]),
            composition={name: int(count) for name, count in composition.items()},
            charge=int(data.charges[i]),
            basis=_basis_type(data, i, basis_indices),
        )

    return aqueous_species


def _make_mineral_species(data: RawData, element_names: list[str], filename: Path) -> dict[str, Mineral]:
    """
    Construct the minerals of a data1 file.

    The name of each mineral is the first 24 characters of its entry, and its
    composition, which may have fractional counts, is read with
    `_composition`. If a name repeats, only the last such mineral is kept, in
    the position of the first.

    @private

    @param data          The contents of the data1 file, as read by
                         `read_raw_data1`
    @param element_names The element names, in the order in which they appear
                         in the file (see `_make_elements`)
    @param filename      The path to the data1 file, used in error messages

    @return The minerals, keyed by name in file order; empty if either end of
            the mineral index range is non-positive

    @throws eq36.lib.Data1Error if a name is not ASCII
    @throws ValueError if `Mineral` rejects a species
    """
    minerals: dict[str, Mineral] = {}
    start, stop = int(data.first_mineral_index), int(data.last_mineral_index)
    if start <= 0 or stop <= 0:
        return minerals

    for i in range(start - 1, stop):
        name = _ascii_decode(data.species_names[i][:24], filename)

        minerals[name] = Mineral(
            name=name,
            molar_mass=float(data.species_molar_weights[i]),
            composition=_composition(data, element_names, i),
        )

    return minerals


def _make_simple_species(
    data: RawData,
    first_last: tuple[np.int32, np.int32],
    element_names: list[str],
    factory: Callable[..., SpeciesT],
    filename: Path,
) -> dict[str, SpeciesT]:
    """
    Construct the species in a 1-based, inclusive index range.

    The name of each species is the first 24 characters of its entry, and its
    composition is read with `_composition`. If a name repeats, only the last
    such species is kept, in the position of the first.

    @private

    @param data          The contents of the data1 file, as read by
                         `read_raw_data1`
    @param first_last    The 1-based indices of the first and last species
    @param element_names The element names, in the order in which they appear
                         in the file (see `_make_elements`)
    @param factory       The species type to construct
    @param filename      The path to the data1 file, used in error messages

    @return The species, keyed by name in file order; empty if either index is
            non-positive

    @throws eq36.lib.Data1Error if a name is not ASCII
    @throws ValueError if `factory` rejects a species
    """
    result: dict[str, SpeciesT] = {}
    first, last = first_last
    start, stop = int(first), int(last)
    if start <= 0 or stop <= 0:
        return result

    for i in range(start - 1, stop):
        name = _ascii_decode(data.species_names[i][:24], filename)

        composition = _composition(data, element_names, i)
        for element, count in composition.items():
            if count != int(count):
                msg = f"element {element!r} of species {name!r} has non-integral count {count}"
                raise ValueError(msg)

        result[name] = factory(
            name=name,
            molar_mass=float(data.species_molar_weights[i]),
            composition={name: int(count) for name, count in composition.items()},
        )

    return result


def _make_liquid_species(data: RawData, element_names: list[str], filename: Path) -> dict[str, Liquid]:
    """
    Construct the liquids of a data1 file (see `_make_simple_species`).

    @private

    @param data          The contents of the data1 file, as read by
                         `read_raw_data1`
    @param element_names The element names, in the order in which they appear
                         in the file (see `_make_elements`)
    @param filename      The path to the data1 file, used in error messages

    @return The liquids, keyed by name in file order; empty if either end of
            the liquid index range is non-positive

    @throws eq36.lib.Data1Error if a name is not ASCII
    @throws ValueError if `Liquid` rejects a species
    """
    return _make_simple_species(
        data,
        (data.first_liquid_index, data.last_liquid_index),
        element_names,
        Liquid,
        filename,
    )


def _make_gas_species(data: RawData, element_names: list[str], filename: Path) -> dict[str, Gas]:
    """
    Construct the gases of a data1 file (see `_make_simple_species`).

    @private

    @param data          The contents of the data1 file, as read by
                         `read_raw_data1`
    @param element_names The element names, in the order in which they appear
                         in the file (see `_make_elements`)
    @param filename      The path to the data1 file, used in error messages

    @return The gases, keyed by name in file order; empty if either end of
            the gas index range is non-positive

    @throws eq36.lib.Data1Error if a name is not ASCII
    @throws ValueError if `Gas` rejects a species
    """
    return _make_simple_species(data, (data.first_gas_index, data.last_gas_index), element_names, Gas, filename)


def _make_solid_solutions(data: RawData, filename: Path) -> dict[str, SolidSolution]:
    """
    Construct the solid solutions of a data1 file.

    Each entry in the solid-solution index range is an end member, whose name
    is the first 24 characters of the entry and whose solid solution's name is
    the remainder.

    @private

    @param data     The contents of the data1 file, as read by `read_raw_data1`
    @param filename The path to the data1 file, used in error messages

    @return The solid solutions, keyed by name in the order in which they first
            appear in the file; empty if either end of the solid-solution
            index range is non-positive

    @throws eq36.lib.Data1Error if a name is not ASCII
    @throws ValueError if `SolidSolution` rejects a solid solution
    """
    end_members: dict[str, dict[str, float]] = {}
    start, stop = int(data.first_solid_solution_index), int(data.last_solid_solution_index)
    for i in range(start - 1, stop) if start > 0 and stop > 0 else ():
        line = data.species_names[i]
        name = _ascii_decode(line[:24], filename)
        solid_solution = _ascii_decode(line[24:], filename)
        molar_mass = float(data.species_molar_weights[i])

        dict.setdefault(end_members, solid_solution, {})[name] = molar_mass

    return {name: SolidSolution(name=name, end_members=ems) for name, ems in end_members.items()}


class Data1(Struct, frozen=True, kw_only=True, omit_defaults=True):
    """
    The parsed contents of a data1 file.

    A `Data1` holds only Python values, and can be serialized with msgspec,
    for example to MessagePack. Its fields cannot be reassigned, but its
    dictionaries, and those of its species and solid solutions, can be
    modified; values added that way are neither validated nor converted. The
    dictionaries are keyed by name and preserve the order of the file.
    """

    ## The activity coefficient model of the data file: `SEDH` (extended
    ## Debye-Huckel, which supports the B-dot, Davies and HC+DH models) or
    ## `Pitzer`
    activity_model: str
    ## The chemical elements, mapping element names to atomic weights
    elements: dict[str, float]
    ## The aqueous species, including the strict and auxiliary basis species,
    ## keyed by name
    aqueous_species: dict[str, AqueousSpecies]
    ## The pure minerals, keyed by name
    minerals: dict[str, Mineral]
    ## The pure liquids, keyed by name
    liquids: dict[str, Liquid]
    ## The gas species, keyed by name
    gases: dict[str, Gas]
    ## The solid solutions, keyed by name
    solid_solutions: dict[str, SolidSolution]
    ## The standard grid pressure as a function of temperature
    tp_curve: PiecewisePolynomial

    def __post_init__(self) -> None:
        """
        Validate the activity coefficient model.

        This runs when a `Data1` is constructed or decoded.

        @private

        @throws ValueError if `activity_model` is neither `SEDH` nor `Pitzer`

        @note When decoding, msgspec raises a `ValueError` from this method as
              a `msgspec.ValidationError`.
        """
        if self.activity_model not in {"SEDH", "Pitzer"}:
            msg = f'activity model is {self.activity_model!r}; expected "SEDH" or "Pitzer"'
            raise ValueError(msg)

    @property
    def strict_basis_species(self) -> dict[str, AqueousSpecies]:
        """
        Get the strict basis species.

        @return The aqueous species that are strict basis species, keyed by
                name in file order
        """
        return {name: species for name, species in self.aqueous_species.items() if species.basis is BasisType.STRICT}

    @property
    def auxiliary_basis_species(self) -> dict[str, AqueousSpecies]:
        """
        Get the auxiliary basis species.

        @return The aqueous species that are auxiliary basis species, keyed by
                name in file order
        """
        return {name: species for name, species in self.aqueous_species.items() if species.basis is BasisType.AUXILIARY}

    @property
    def non_basis_species(self) -> dict[str, AqueousSpecies]:
        """
        Get the aqueous species that are not basis species.

        @return The aqueous species that are neither strict nor auxiliary basis
                species, keyed by name in file order
        """
        return {name: species for name, species in self.aqueous_species.items() if species.basis is None}

    def get_strict_basis_species(self, element: str) -> AqueousSpecies | None:
        """
        Get the strict basis species whose composition includes an element.

        `H` and `O` appear in many strict basis species (such as `H2O`), so for
        these elements only strict basis species consisting solely of the
        element (such as `H+` and `O2(g)`) are considered.

        @param element The name of the element

        @return The strict basis species containing `element`, or `None` if
                there is none; for `H` and `O`, `None` if no strict basis
                species consists solely of `element`

        @throws ValueError if more than one strict basis species contains
                `element` (for `H` and `O`, consists solely of `element`)
        """
        basis_species = [
            species
            for species in self.strict_basis_species.values()
            if element in species.composition and (element not in {"H", "O"} or len(species.composition) == 1)
        ]

        if len(basis_species) > 1:
            msg = f"data1 file contains multiple basis species for element {element}"
            raise ValueError(msg)

        return basis_species[0] if basis_species else None

    def get_auxiliary_basis_species(self, element: str) -> tuple[AqueousSpecies, ...]:
        """
        Get the auxiliary basis species whose composition includes an element.

        Unlike `get_strict_basis_species`, every auxiliary basis species
        containing the element is returned, including for `H` and `O`.

        @param element The name of the element

        @return The auxiliary basis species containing `element`, in file
                order; empty if there are none
        """
        return tuple(species for species in self.auxiliary_basis_species.values() if element in species.composition)

    def molar_mass(
        self,
        name: str,
        mole_fractions: Mapping[str, float | np.floating] | None = None,
    ) -> float:
        """
        Get the molar mass of a species or phase in the data file.

        `name` is looked up, in order, among the solid solutions, aqueous
        species, pure minerals, pure liquids, and finally gases; the first match
        is used. For a solid solution, the molar mass is computed with
        `SolidSolution.molar_mass`.

        @param name           The name of the species or phase
        @param mole_fractions The end-member mole fractions, which may be
                              numpy values; required if `name` is a solid
                              solution

        @return The molar mass (g/mol), as a Python `float`

        @throws ValueError if `name` is a solid solution and `mole_fractions`
                is `None`
        @throws ValueError if `name` is not a solid solution and
                `mole_fractions` is not `None`
        @throws KeyError   if `name` is not found
        @throws ValueError if `SolidSolution.molar_mass` rejects
                `mole_fractions`
        """
        if name in self.solid_solutions:
            if mole_fractions is None:
                msg = "mole_fractions is required to get the molar_mass of a solid solution"
                raise ValueError(msg)
            return self.solid_solutions[name].molar_mass(mole_fractions)

        for category in (self.aqueous_species, self.minerals, self.liquids, self.gases):
            if name in category:
                if mole_fractions is not None:
                    msg = f"mole_fractions is only allowed for solid solutions; {name!r} is not one"
                    raise ValueError(msg)
                return category[name].molar_mass

        msg = f"no species named {name!r}"
        raise KeyError(msg)

    def compute_molar_mass(self, composition: Mapping[str, int]) -> float:
        """
        Compute a molar mass from an elemental composition.

        This uses the atomic weights read from the data1 file, which is useful
        for species not present in the data file or for cross-checking
        `molar_mass`.

        @param composition The composition, mapping element names to
                           (non-negative) counts

        @return The molar mass (g/mol), as a Python `float`

        @throws ValueError if `composition` is empty
        @throws KeyError   if `composition` contains an unknown element
        @throws ValueError if any count is negative
        """
        if not composition:
            msg = "composition must contain at least one element"
            raise ValueError(msg)

        total = 0.0
        for element, count in composition.items():
            if element not in self.elements:
                msg = f"unknown element {element!r}"
                raise KeyError(msg)
            if count < 0:
                msg = f"{element!r} has negative count"
                raise ValueError(msg)
            total += float(count) * self.elements[element]
        return total


def read_data1(filename: str | Path) -> Data1:
    """
    Read and parse a data1 file.

    The file's temperature-pressure curve, `tp_curve`, has one polynomial
    piece per temperature range: the first spans the minimum temperature
    to the first range's maximum, and each subsequent piece spans
    consecutive range maxima.

    @param filename The path to the data1 file

    @return The parsed data file

    @throws UnicodeEncodeError if the filename cannot be encoded (see
            `eq36.lib.read_raw_data1`)
    @throws RuntimeError if the `libpyeq36` shared library cannot be loaded
            (see `eq36.lib.read_raw_data1`)
    @throws OSError if `eq36.lib.read_raw_data1` cannot open the file (see
            `eq36.lib.read_raw_data1` for the specific types)
    @throws eq36.lib.Data1Error if `eq36.lib.read_raw_data1` finds that the
            file is not a valid data1 file
    @throws eq36.lib.Data1Error if the activity coefficient model, or any
            element, species or solid-solution name, is not ASCII
    @throws eq36.lib.Data1Error if the constructed `tp_curve` (see
            `eq36.polynomials.PiecewisePolynomial`), any species or solid
            solution, or the activity coefficient model, is invalid; the
            message is that of the underlying `ValueError`, prefixed with
            the filename

    @note The same file cannot be read from several threads at once (see
          `eq36.lib.read_raw_data1`).
    """
    filename = Path(filename)
    try:
        data = read_raw_data1(filename)
        pieces = (
            Polynomial(
                domain=(data.min_temperature, data.max_temperature_range[0]),
                coeffs=tuple(data.pressure_coefficients[:, 0]),
            ),
            *(
                Polynomial(
                    domain=tuple(data.max_temperature_range[i - 1 : i + 1]),
                    coeffs=tuple(data.pressure_coefficients[:, i]),
                )
                for i in range(1, len(data.max_temperature_range))
            ),
        )
        tp_curve = PiecewisePolynomial(pieces=pieces)
        elements, element_names = _make_elements(data, filename)
        return Data1(
            activity_model=_ascii_decode(data.activity_model, filename),
            elements=elements,
            aqueous_species=_make_aqueous_species(data, element_names, filename),
            minerals=_make_mineral_species(data, element_names, filename),
            liquids=_make_liquid_species(data, element_names, filename),
            gases=_make_gas_species(data, element_names, filename),
            solid_solutions=_make_solid_solutions(data, filename),
            tp_curve=tp_curve,
        )
    except (UnicodeEncodeError, Data1Error):
        raise
    except ValueError as err:
        msg = f"{filename}: {err}"
        raise Data1Error(msg) from err


__all__ = [
    "AqueousSpecies",
    "BasisType",
    "Data1",
    "Data1Error",
    "Gas",
    "IntegralSpecies",
    "Liquid",
    "Mineral",
    "SolidSolution",
    "Species",
    "read_data1",
]
