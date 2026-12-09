"""
Test `eq36.outputs.data1.read_data1` against the `eqpt` test data.

Each data1 file is parsed and compared with the reference values in the
corresponding `.d1f` file. The temperature-pressure curve is also compared
with the grid in the `.d0` file from which `eqpt` fit it.
"""

from __future__ import annotations

from itertools import pairwise
from typing import TYPE_CHECKING

import msgspec
import numpy as np
import pytest

from eq36 import run_eqpt
from eq36.lib import Data1Error
from eq36.outputs.data1 import Data1, read_data1
from tests.eqpt_reference import (
    D1F,
    DATA_DIR,
    ENCODING,
    REL_10SF,
    TOL_3DP,
    TOL_4DP,
    TOL_5DP,
    read_d0_auxiliary_basis_species,
)

if TYPE_CHECKING:
    from collections.abc import Mapping
    from pathlib import Path
    from types import ModuleType

    from eq36.outputs.data1 import Species


@pytest.fixture(scope="module")
def parsed(database: str) -> Data1:
    """
    Parse the database's data1 file with `read_data1`.

    @param database The name of the database

    @return The parsed data
    """
    return read_data1(DATA_DIR / f"{database}.d1")


def molar_masses(species: Mapping[str, Species]) -> dict[str, float]:
    """
    Get the molar masses of species, keyed by name.

    @param species The species, keyed by name

    @return The molar masses, keyed by name
    """
    return {name: s.molar_mass for name, s in species.items()}


@pytest.mark.parametrize("fmt", [pytest.param(msgspec.msgpack, id="msgpack"), pytest.param(msgspec.yaml, id="yaml")])
def test_round_trip(parsed: Data1, fmt: ModuleType) -> None:
    """
    Ensure that the parsed data survives a round trip through a serialization format.

    @param parsed The parsed data
    @param fmt    The msgspec module of the serialization format
    """
    assert fmt.decode(fmt.encode(parsed), type=Data1) == parsed


def test_reads_activity_model(parsed: Data1, d1f: D1F) -> None:
    """
    Ensure that the activity coefficient model keystring is read.

    @param parsed The parsed data
    @param d1f    The reference values
    """
    assert parsed.activity_model == d1f.activity_model


def test_reads_elements(parsed: Data1, d1f: D1F) -> None:
    """
    Ensure that the elements and their atomic weights are read.

    @param parsed The parsed data
    @param d1f    The reference values
    """
    assert parsed.elements == pytest.approx(
        d1f.elements,
        abs=TOL_5DP,
    )


def test_reads_aqueous_species(parsed: Data1, d1f: D1F) -> None:
    """
    Ensure that the aqueous species and their molar masses are read.

    @param parsed The parsed data
    @param d1f    The reference values
    """
    expected = {s.name: s.molar_mass for s in d1f.aqueous}
    assert molar_masses(parsed.aqueous_species) == pytest.approx(expected, abs=TOL_3DP)


def test_reads_minerals(parsed: Data1, d1f: D1F) -> None:
    """
    Ensure that the pure minerals and their molar masses are read.

    @param parsed The parsed data
    @param d1f    The reference values
    """
    expected = {s.name: s.molar_mass for s in d1f.minerals}
    assert molar_masses(parsed.minerals) == pytest.approx(expected, abs=TOL_3DP)


def test_reads_water_as_only_liquid(parsed: Data1, d1f: D1F) -> None:
    """
    Ensure that water, the first aqueous species, is the only pure liquid.

    @param parsed The parsed data
    @param d1f    The reference values
    """
    water = d1f.aqueous[0]
    assert molar_masses(parsed.liquids) == pytest.approx({water.name: water.molar_mass}, abs=TOL_3DP)


def test_reads_gases(parsed: Data1, d1f: D1F) -> None:
    """
    Ensure that the gas species and their molar masses are read.

    @param parsed The parsed data
    @param d1f    The reference values
    """
    expected = {s.name: s.molar_mass for s in d1f.gases}
    assert molar_masses(parsed.gases) == pytest.approx(expected, abs=TOL_3DP)


def test_reads_aqueous_compositions_and_charges(parsed: Data1, d1f: D1F) -> None:
    """
    Ensure that every aqueous species is read with its composition and charge.

    @param parsed The parsed data
    @param d1f    The reference values
    """
    assert {name: (s.composition, s.charge) for name, s in parsed.aqueous_species.items()} == {
        s.name: ({element: int(count) for element, count in s.composition.items()}, int(s.charge)) for s in d1f.aqueous
    }


@pytest.mark.parametrize("category", ["minerals", "gases"])
def test_reads_nonaqueous_compositions(parsed: Data1, d1f: D1F, category: str) -> None:
    """
    Ensure that every mineral and gas is read with its composition, including fractional mineral counts.

    @param parsed   The parsed data
    @param d1f      The reference values
    @param category The name of the attribute holding the category, which is also that of the reference values
    """
    actual = {name: s.composition for name, s in getattr(parsed, category).items()}
    expected = {s.name: s.composition for s in getattr(d1f, category)}
    assert actual.keys() == expected.keys()
    for name, composition in expected.items():
        assert actual[name] == pytest.approx(composition, rel=1e-12)


def test_reads_strict_basis_species(parsed: Data1, d1f: D1F) -> None:
    """
    Ensure that the strict basis species are exactly those without a reaction, in file order.

    @param parsed The parsed data
    @param d1f    The reference values
    """
    assert list(parsed.strict_basis_species) == [s.name for s in d1f.aqueous if s.reaction_size == 0]


def test_reads_auxiliary_basis_species(parsed: Data1, database: str) -> None:
    """
    Ensure that the auxiliary basis species are those of the data0 file's `auxiliary basis species` block, in order.

    @param parsed   The parsed data
    @param database The name of the database
    """
    assert list(parsed.auxiliary_basis_species) == read_d0_auxiliary_basis_species(DATA_DIR / f"{database}.d0")


def test_basis_roles_partition_aqueous_species(parsed: Data1) -> None:
    """
    Ensure that every aqueous species is exactly one of a strict basis, auxiliary basis or non-basis species.

    @param parsed The parsed data
    """
    roles = [parsed.strict_basis_species, parsed.auxiliary_basis_species, parsed.non_basis_species]
    assert sum(len(r) for r in roles) == len(parsed.aqueous_species)
    assert set().union(*roles) == set(parsed.aqueous_species)


@pytest.mark.parametrize(("element", "expected"), [("H", "H+"), ("O", "O2(g)")])
def test_get_strict_basis_species_of_shared_element(parsed: Data1, element: str, expected: str) -> None:
    """
    Ensure that the strict basis species of an element shared by many is the one consisting only of it.

    @param parsed   The parsed data
    @param element  The element, which occurs in many basis species
    @param expected The name of the basis species consisting only of `element`
    """
    species = parsed.get_strict_basis_species(element)
    assert species is not None
    assert species.name == expected


def test_reads_solid_solutions(parsed: Data1, d1f: D1F) -> None:
    """
    Ensure that the solid solutions are read with their end members, whose molar masses are those of the minerals.

    @param parsed The parsed data
    @param d1f    The reference values
    """
    minerals = {s.name: s.molar_mass for s in d1f.minerals}
    actual = {name: ss.end_members for name, ss in parsed.solid_solutions.items()}
    expected = {name: {member: minerals[member] for member in members} for name, members in d1f.solid_solutions.items()}
    assert actual.keys() == expected.keys()
    for name, members in expected.items():
        assert actual[name] == pytest.approx(members, abs=TOL_3DP)


def test_tp_curve_spans_temperature_ranges(parsed: Data1, d1f: D1F) -> None:
    """
    Ensure that the curve has one piece per temperature range, starting at the nominal minimum temperature.

    @param parsed The parsed data
    @param d1f    The reference values

    @todo Decide whether the curve should start at the nominal minimum
          temperature (`tdamin`, as `read_data1` does and this test
          expects) or at the start of the temperature grid. They differ for
          some databases, e.g. `fmt`, whose nominal limits are 25-25 C but
          whose grid spans 0-300 C.
    """
    assert parsed.tp_curve is not None
    actual = [piece.domain for piece in parsed.tp_curve.pieces]
    bounds = [d1f.temperature_limits[0], *d1f.range_maxima]
    assert actual == [pytest.approx(b, abs=TOL_3DP) for b in pairwise(bounds)]


def test_tp_curve_has_pressure_polynomial_per_range(parsed: Data1, d1f: D1F) -> None:
    """
    Ensure that each piece of the curve has the pressure polynomial of its temperature range, padded with zeros.

    @param parsed The parsed data
    @param d1f    The reference values
    """
    assert parsed.tp_curve is not None
    actual = [list(piece.coeffs) for piece in parsed.tp_curve.pieces]
    expected = [c + [0.0] * (len(actual[0]) - len(c)) for c in d1f.pressure_coefficients]
    assert actual == [pytest.approx(c, rel=REL_10SF) for c in expected]


def test_tp_curve_reproduces_d0_grid(parsed: Data1, d1f: D1F, d0_grid: list[tuple[float, float]]) -> None:
    """
    Ensure that the curve reproduces the `.d0` grid pressures within the nominal temperature limits.

    @param parsed  The parsed data
    @param d1f     The reference values
    @param d0_grid The `(temperature, pressure)` points of the `.d0` grid

    @todo Decide whether the curve should reproduce the whole grid or only the
          points within the nominal temperature limits, as this test assumes.
          For `fmt`, `hmw` and `ph5`, whose nominal limits are 25-25 C, only
          the 25 C point is currently checked.
    """
    assert parsed.tp_curve is not None
    low, high = d1f.temperature_limits
    points = [(t, p) for t, p in d0_grid if low <= t <= high]
    actual = [float(parsed.tp_curve(np.float64(t))) for t, _ in points]
    assert actual == pytest.approx([p for _, p in points], abs=TOL_4DP)


def test_reads_no_solid_solutions_without_gases(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """
    Ensure that a data file with neither gases nor solid solutions is read with neither.

    The data0 file is `hmw.d0`, which has no solid solutions, with its gas
    species removed. For such a file, `EQLIB/indata` sets the start of the gas
    range and both ends of the solid-solution range to zero.

    @param monkeypatch The pytest monkeypatch fixture, used to run `eqpt` in `tmp_path`
    @param tmp_path    A temporary directory in which to write and process the data0 file
    """
    lines = (DATA_DIR / "hmw.d0").read_text(encoding=ENCODING).split("\n")
    gases = lines.index("gases")
    solid_solutions = lines.index("solid solutions")
    _ = (tmp_path / "nogas.d0").write_text(
        "\n".join(lines[: gases + 2] + lines[solid_solutions:]),
        encoding=ENCODING,
    )
    monkeypatch.chdir(tmp_path)
    _ = run_eqpt("nogas.d0")

    parsed = read_data1(tmp_path / "nogas.d1")
    assert parsed.gases == {}
    assert parsed.solid_solutions == {}


@pytest.mark.parametrize(
    "name",
    ["Halit\xe9".encode("latin-1"), "Halt\xe9".encode()],
    ids=["latin-1", "utf-8"],
)
def test_rejects_non_ascii_names(monkeypatch: pytest.MonkeyPatch, tmp_path: Path, name: bytes) -> None:
    """
    Ensure that a data file with a non-ASCII species name is rejected with a `Data1Error` naming the file.

    The data0 file is `cmp.d0` with the mineral `Halite` renamed. `eqpt` copies
    the name's bytes into the data1 file unchanged. The new name is the same
    length, in bytes, as `Halite`, so that the fixed-width data0 format is
    preserved.

    @param monkeypatch The pytest monkeypatch fixture, used to run `eqpt` in `tmp_path`
    @param tmp_path    A temporary directory in which to write and process the data0 file
    @param name        The non-ASCII name, encoded
    """
    _ = (tmp_path / "nonascii.d0").write_bytes((DATA_DIR / "cmp.d0").read_bytes().replace(b"Halite", name))
    monkeypatch.chdir(tmp_path)
    _ = run_eqpt("nonascii.d0")

    with pytest.raises(Data1Error, match=r"nonascii\.d1"):
        _ = read_data1(tmp_path / "nonascii.d1")
