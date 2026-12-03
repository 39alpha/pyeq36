"""
Provide the Data1 class to represent the parsed contents of a data1 file.

Also provided are the species and solid solution types from which a `Data1` is
built.

@note Importing this module imports `eq36.lib`, which loads the `libpyeq36`
      shared library, so it raises an `ImportError` if the library cannot be
      loaded.
"""

from __future__ import annotations

import math
from pathlib import Path
from typing import TYPE_CHECKING, TypeVar

from msgspec import Struct
from msgspec.structs import force_setattr
from typing_extensions import Self

from eq36.lib import Data, Data1Error, read_data1
from eq36.polynomials import PiecewisePolynomial, Polynomial

if TYPE_CHECKING:
    from collections.abc import Callable, Mapping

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
    A named chemical species with a molar mass.

    A species is constructed from keyword arguments, and is immutable. Its
    molar mass may be a numpy value, but is stored as a Python `float`.
    """

    ## The (non-empty) name of the species
    name: str
    ## The (finite, non-negative) molar mass (g/mol) of the species
    molar_mass: float

    def __post_init__(self) -> None:
        """
        Validate the name and molar mass, and convert the molar mass to a Python `float`.

        This runs when a species is constructed or decoded.

        @private

        @throws ValueError if `name` is empty
        @throws ValueError if `molar_mass` is not finite (NaN or infinite)
        @throws ValueError if `molar_mass` is negative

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

        force_setattr(self, "molar_mass", molar_mass)


## A type variable bound to `Species`
SpeciesT = TypeVar("SpeciesT", bound=Species)


class BasisSpecies(Species, frozen=True, kw_only=True, omit_defaults=True):
    """
    A basis species, that is a species from which other species are formed.

    Its molar mass and volume may be numpy values, but are stored as Python
    `float`s, and its counts and charge are stored as Python `int`s.
    """

    ## The elemental composition, as `(element, count)` pairs with
    ## non-negative counts
    composition: tuple[tuple[str, int], ...]
    ## The electrical charge of the species
    charge: int
    ## The (finite, non-negative) molar volume of the species, or `None` (the
    ## default) if unknown
    volume: float | None = None

    def __post_init__(self) -> None:
        """
        Validate the fields, and convert them to Python `float`s and `int`s.

        This runs when a basis species is constructed or decoded, after the
        validation of `Species`.

        @private

        @throws ValueError if `name` is empty
        @throws ValueError if `molar_mass` is not finite (NaN or infinite)
        @throws ValueError if `molar_mass` is negative
        @throws ValueError if any count in `composition` is negative
        @throws ValueError if `volume` is not finite (NaN or infinite)
        @throws ValueError if `volume` is negative

        @note When decoding, msgspec raises a `ValueError` from this method as
              a `msgspec.ValidationError`.
        """
        super().__post_init__()

        for name, count in self.composition:
            if count < 0:
                msg = f"component {name!r} of basis species {self.name!r} has negative count"
                raise ValueError(msg)

        if self.volume is not None:
            volume = float(self.volume)

            if not math.isfinite(volume):
                msg = f"basis species {self.name!r} has non-finite volume"
                raise ValueError(msg)

            if volume < 0:
                msg = f"basis species {self.name!r} has negative volume"
                raise ValueError(msg)

            force_setattr(self, "volume", volume)

        # pyrefly: ignore[unnecessary-type-conversion]
        force_setattr(self, "composition", tuple((name, int(c)) for name, c in self.composition))
        # pyrefly: ignore[unnecessary-type-conversion]
        force_setattr(self, "charge", int(self.charge))


class AqueousSpecies(Species, frozen=True, kw_only=True, omit_defaults=True):
    """An aqueous species."""


class Mineral(Species, frozen=True, kw_only=True, omit_defaults=True):
    """A pure mineral."""


class Liquid(Species, frozen=True, kw_only=True, omit_defaults=True):
    """A pure liquid."""


class Gas(Species, frozen=True, kw_only=True, omit_defaults=True):
    """A gas species."""


class SolidSolution(Struct, frozen=True, kw_only=True, omit_defaults=True):
    """
    A solid solution and the molar masses of its end members.

    A solid solution is constructed from keyword arguments, and is immutable.
    The end-member molar masses may be numpy values, but are stored as Python
    `float`s.
    """

    ## The (non-empty) name of the solid solution
    name: str
    ## The (non-empty) end members, as `(name, molar mass)` pairs with finite,
    ## non-negative molar masses (g/mol)
    end_members: tuple[tuple[str, float], ...]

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

        end_members = tuple((name, float(molar_mass)) for name, molar_mass in self.end_members)
        for end_member_name, molar_mass in end_members:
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
        expected_names = {name for name, _ in self.end_members}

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

        em_molar_mass = dict(self.end_members)

        molar_mass = 0.0
        for name, fraction in mole_fractions.items():
            molar_mass += (float(fraction) / total) * em_molar_mass[name]
        return float(molar_mass)


def _make_elements(data: Data, filename: Path) -> tuple[tuple[tuple[str, float], ...], list[str]]:
    """
    Construct the elements of a data1 file.

    @private

    @param data     The contents of the data1 file, as read by `read_data1`
    @param filename The path to the data1 file, used in error messages

    @return The atomic weights, as `(element, weight)` pairs in file order,
            and the element names in the order in which they appear in the
            file (which the composition element indices refer to)

    @throws eq36.lib.Data1Error if an element name is not ASCII
    """
    element_names: list[str] = []
    elements: dict[str, float] = {}
    for raw_name, weight in zip(data.element_names, data.atomic_weights, strict=True):
        name = _ascii_decode(raw_name, filename)
        element_names.append(name)
        elements[name] = float(weight)
    return tuple(elements.items()), element_names


def _make_basis_species(data: Data, element_names: list[str], filename: Path) -> tuple[BasisSpecies, ...]:
    """
    Construct the basis species of a data1 file.

    The basis species are the leading species whose corresponding entry of
    `reaction_coefficients` is zero. The name of each is the first 24
    characters of its entry. Its composition is read from
    `composition_ranges`, `composition_element_indices` and
    `composition_counts`, with the counts converted to integers. Entries for
    the null element (index 0), which EQ3/6 assigns to species composed of no
    elements (such as `e-`), are skipped, leaving such a species with an empty
    composition. A zero volume is treated as unknown (`None`). If a name
    repeats, only the last such species is kept, in the position of the first.

    @private

    @param data          The contents of the data1 file, as read by
                         `read_data1`
    @param element_names The element names, in the order in which they appear
                         in the file (see `_make_elements`)
    @param filename      The path to the data1 file, used in error messages

    @return The basis species, in file order

    @throws eq36.lib.Data1Error if a name is not ASCII
    @throws ValueError if `BasisSpecies` rejects a species
    """
    basis_species: dict[str, BasisSpecies] = {}
    for i, (raw_name, charge, volume) in enumerate(zip(data.species_names, data.charges, data.volumes, strict=True)):
        if data.reaction_coefficients[i] != 0:
            break

        name = _ascii_decode(raw_name[:24], filename)

        a = int(data.composition_ranges[0, i])
        b = int(data.composition_ranges[1, i])

        indices = data.composition_element_indices[a - 1 : b]
        counts = data.composition_counts[a - 1 : b]

        composition = tuple(
            (element_names[jdx - 1], int(count))
            for idx, count in zip(indices, counts, strict=True)
            if (jdx := int(idx)) != 0
        )

        basis_species[name] = BasisSpecies(
            name=name,
            molar_mass=data.species_molar_weights[i],
            composition=composition,
            charge=int(charge),
            volume=None if volume == 0.0 else volume,
        )

    return tuple(basis_species.values())


def _make_species(
    data: Data,
    start: np.int32,
    stop: np.int32,
    factory: Callable[..., SpeciesT],
    filename: Path,
) -> tuple[SpeciesT, ...]:
    """
    Construct the species in a 1-based, inclusive index range.

    The name of each species is the first 24 characters of its entry. If a name
    repeats, only the last such species is kept, in the position of the first.

    @private

    @param data     The contents of the data1 file, as read by `read_data1`
    @param start    The 1-based index of the first species
    @param stop     The 1-based index of the last species
    @param factory  The species type to construct
    @param filename The path to the data1 file, used in error messages

    @return The species, in file order; empty if `start` or `stop` is
            non-positive

    @throws eq36.lib.Data1Error if a name is not ASCII
    @throws ValueError if `factory` rejects a species
    """
    result: dict[str, SpeciesT] = {}
    if int(start) <= 0 or int(stop) <= 0:
        return ()

    for idx in range(int(start) - 1, int(stop)):
        weight = data.species_molar_weights[idx]
        name = _ascii_decode(data.species_names[idx][:24], filename)
        result[name] = factory(name=name, molar_mass=weight)
    return tuple(result.values())


def _make_aqueous_species(data: Data, filename: Path) -> tuple[AqueousSpecies, ...]:
    """
    Construct the aqueous species of a data1 file (see `_make_species`).

    @private

    @param data     The contents of the data1 file, as read by `read_data1`
    @param filename The path to the data1 file, used in error messages

    @return The aqueous species, in file order; empty if either end of the
            aqueous index range is non-positive

    @throws eq36.lib.Data1Error if a name is not ASCII
    @throws ValueError if `AqueousSpecies` rejects a species
    """
    return _make_species(data, data.first_aqueous_index, data.last_aqueous_index, AqueousSpecies, filename)


def _make_mineral_species(data: Data, filename: Path) -> tuple[Mineral, ...]:
    """
    Construct the minerals of a data1 file (see `_make_species`).

    @private

    @param data     The contents of the data1 file, as read by `read_data1`
    @param filename The path to the data1 file, used in error messages

    @return The minerals, in file order; empty if either end of the mineral
            index range is non-positive

    @throws eq36.lib.Data1Error if a name is not ASCII
    @throws ValueError if `Mineral` rejects a species
    """
    return _make_species(data, data.first_mineral_index, data.last_mineral_index, Mineral, filename)


def _make_liquid_species(data: Data, filename: Path) -> tuple[Liquid, ...]:
    """
    Construct the liquids of a data1 file (see `_make_species`).

    @private

    @param data     The contents of the data1 file, as read by `read_data1`
    @param filename The path to the data1 file, used in error messages

    @return The liquids, in file order; empty if either end of the liquid
            index range is non-positive

    @throws eq36.lib.Data1Error if a name is not ASCII
    @throws ValueError if `Liquid` rejects a species
    """
    return _make_species(data, data.first_liquid_index, data.last_liquid_index, Liquid, filename)


def _make_gas_species(data: Data, filename: Path) -> tuple[Gas, ...]:
    """
    Construct the gases of a data1 file (see `_make_species`).

    @private

    @param data     The contents of the data1 file, as read by `read_data1`
    @param filename The path to the data1 file, used in error messages

    @return The gases, in file order; empty if either end of the gas
            index range is non-positive

    @throws eq36.lib.Data1Error if a name is not ASCII
    @throws ValueError if `Gas` rejects a species
    """
    return _make_species(data, data.first_gas_index, data.last_gas_index, Gas, filename)


def _make_solid_solutions(data: Data, filename: Path) -> tuple[SolidSolution, ...]:
    """
    Construct the solid solutions of a data1 file.

    Each entry in the solid-solution index range is an end member, whose name
    is the first 24 characters of the entry and whose solid solution's name is
    the remainder.

    @private

    @param data     The contents of the data1 file, as read by `read_data1`
    @param filename The path to the data1 file, used in error messages

    @return The solid solutions, in the order in which they first appear in
            the file; empty if either end of the solid-solution index range is
            non-positive

    @throws eq36.lib.Data1Error if a name is not ASCII
    @throws ValueError if `SolidSolution` rejects a solid solution
    """
    end_members: dict[str, list[tuple[str, float]]] = {}
    start, stop = int(data.first_solid_solution_index), int(data.last_solid_solution_index)
    for i in range(start - 1, stop) if start > 0 and stop > 0 else ():
        line = data.species_names[i]
        name = _ascii_decode(line[:24], filename)
        solid_solution = _ascii_decode(line[24:], filename)
        molar_mass = float(data.species_molar_weights[i])
        end_member = (name, molar_mass)
        if solid_solution in end_members:
            end_members[solid_solution].append(end_member)
        else:
            end_members[solid_solution] = [end_member]

    return tuple(SolidSolution(name=name, end_members=tuple(ems)) for name, ems in end_members.items())


class Data1(Struct, frozen=True, kw_only=True, omit_defaults=True):
    """
    The parsed contents of a data1 file.

    A `Data1` is immutable, holds only Python values, and can be serialized
    with msgspec, for example to MessagePack. The collections preserve the
    order of the file.
    """

    ## The activity coefficient model of the data file: `SEDH` (extended
    ## Debye-Huckel, which supports the B-dot, Davies and HC+DH models) or
    ## `Pitzer`
    activity_model: str
    ## The chemical elements, as `(element, atomic weight)` pairs
    elements: tuple[tuple[str, float], ...]
    ## The (strict) basis species
    basis_species: tuple[BasisSpecies, ...]
    ## The aqueous species, including the basis species
    aqueous_species: tuple[AqueousSpecies, ...]
    ## The pure minerals
    minerals: tuple[Mineral, ...]
    ## The pure liquids
    liquids: tuple[Liquid, ...]
    ## The gas species
    gases: tuple[Gas, ...]
    ## The solid solutions
    solid_solutions: tuple[SolidSolution, ...]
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

    def get_basis_species(self, element: str) -> BasisSpecies | None:
        """
        Get the basis species whose composition includes an element.

        `H` and `O` appear in many basis species (such as `H2O`), so for these
        elements only basis species consisting solely of the element (such as
        `H+` and `O2(g)`) are considered.

        @param element The name of the element

        @return The basis species containing `element`, or `None` if there is
                none; for `H` and `O`, `None` if no basis species consists
                solely of `element`

        @throws ValueError if more than one basis species contains `element`
                (for `H` and `O`, consists solely of `element`)
        """
        basis_species = [
            species
            for species in self.basis_species
            if element in {e for e, _ in species.composition}
            and (element not in {"H", "O"} or len(species.composition) == 1)
        ]

        if len(basis_species) > 1:
            msg = f"data1 file contains multiple basis species for element {element}"
            raise ValueError(msg)

        return None if not basis_species else basis_species[0]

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
        solid_solution = next((s for s in self.solid_solutions if s.name == name), None)
        if solid_solution is not None:
            if mole_fractions is None:
                msg = "mole_fractions is required to get the molar_mass of a solid solution"
                raise ValueError(msg)
            return solid_solution.molar_mass(mole_fractions)

        for category in (self.aqueous_species, self.minerals, self.liquids, self.gases):
            species = next((s for s in category if s.name == name), None)
            if species is not None:
                if mole_fractions is not None:
                    msg = f"mole_fractions is only allowed for solid solutions; {name!r} is not one"
                    raise ValueError(msg)
                return species.molar_mass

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
            aw = next((v for e, v in self.elements if e == element), None)
            if aw is None:
                msg = f"unknown element {element!r}"
                raise KeyError(msg)
            if count < 0:
                msg = f"{element!r} has negative count"
                raise ValueError(msg)
            total += float(count) * aw
        return total

    @classmethod
    def from_file(cls, filename: str | Path) -> Self:
        """
        Read and parse a data1 file.

        The file's temperature-pressure curve, `tp_curve`, has one polynomial
        piece per temperature range: the first spans the minimum temperature
        to the first range's maximum, and each subsequent piece spans
        consecutive range maxima.

        @param filename The path to the data1 file

        @return The parsed data file

        @throws UnicodeEncodeError if the filename cannot be encoded (see
                `read_data1`)
        @throws OSError if `read_data1` cannot open the file (see `read_data1`
                for the specific types)
        @throws eq36.lib.Data1Error if `read_data1` finds that the file is not
                a valid data1 file
        @throws eq36.lib.Data1Error if the activity coefficient model, or any
                element, species or solid-solution name, is not ASCII
        @throws eq36.lib.Data1Error if the constructed `tp_curve` (see
                `eq36.polynomials.PiecewisePolynomial`), any species or solid
                solution, or the activity coefficient model, is invalid; the
                message is that of the underlying `ValueError`, prefixed with
                the filename
        """
        filename = Path(filename)
        try:
            data = read_data1(filename)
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
            return cls(
                activity_model=_ascii_decode(data.activity_model, filename),
                elements=elements,
                basis_species=_make_basis_species(data, element_names, filename),
                aqueous_species=_make_aqueous_species(data, filename),
                minerals=_make_mineral_species(data, filename),
                liquids=_make_liquid_species(data, filename),
                gases=_make_gas_species(data, filename),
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
    "BasisSpecies",
    "Data1",
    "Data1Error",
    "Gas",
    "Liquid",
    "Mineral",
    "SolidSolution",
    "Species",
]
