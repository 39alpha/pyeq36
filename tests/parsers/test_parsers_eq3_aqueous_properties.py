"""Test the oxygen fugacity and aqueous properties read by the section-based EQ3 output parser."""

from __future__ import annotations

import re
from dataclasses import fields, replace
from typing import cast

import numpy as np
import pytest

from eq36.parsers.exceptions import ParserError
from eq36.parsers.parsers import (
    AqueousProperties,
    Element,
    OxygenFugacity,
    Section,
    VolumetricProperties,
    parse_eq3,
    read_sensible_composition,
)
from tests.parsers.test_parsers_eq3 import (
    COMPOSITIONS,
    DATA_DIR,
    DENSITY_LINES,
    MULTIPLE_PROBLEMS,
    OXYGEN_LINES,
    UNDEFINED_OXYGEN_LINES,
    VOLUME_LINES,
    assert_elements_match,
    column_header,
    composition_section,
    expected_elements,
    outputs,
    properties_lines,
    read_lines,
    rows,
)

## The sensible composition
SENSIBLE = COMPOSITIONS["sensible_composition"]

## The oxygen fugacity in `OXYGEN_LINES`
OXYGEN = OxygenFugacity(np.float64(2.60827e-37), np.float64(-36.584))

## The volumetric properties in `VOLUME_LINES` and `DENSITY_LINES`
VOLUMETRIC = VolumetricProperties(
    volume=np.float64(1.0259),
    density_g_ml=np.float64(1.0476),
    density_g_l=np.float64(1047.6),
    tds_mg_l=np.float64(72849.0),
    tds_g_l=np.float64(72.849),
    molarity_over_molality=np.float64(0.97473),
    molality_over_molarity=np.float64(1.0259),
)

## The aqueous properties in `AQUEOUS_LINES` and `FRACTION_LINES`, without the volumetric properties
AQUEOUS = AqueousProperties(
    activity_water=np.float64(0.98698),
    log_activity_water=np.float64(-5.69361e-03),
    mole_fraction_water=np.float64(0.98506),
    log_mole_fraction_water=np.float64(-6.53809e-03),
    activity_coefficient_water=np.float64(1.0019),
    log_activity_coefficient_water=np.float64(8.44484e-04),
    osmotic_coefficient=np.float64(0.86430),
    stoichiometric_osmotic_coefficient=np.float64(0.55727),
    sum_of_molalities=np.float64(0.84197),
    sum_of_stoichiometric_molalities=np.float64(1.3058),
    ionic_strength=np.float64(0.92575),
    stoichiometric_ionic_strength=np.float64(2.2779),
    ionic_asymmetry=np.float64(7.77526e-02),
    stoichiometric_ionic_asymmetry=np.float64(-6.21570e-02),
    solvent_mass=np.float64(1000.0),
    solute_mass=np.float64(74.738),
    solution_mass=np.float64(1074.7),
    solvent_fraction=np.float64(0.93046),
    solute_fraction=np.float64(6.95406e-02),
    tds_mg_kg=np.float64(69541.0),
    volumetric_properties=None,
)


def sensible_section(*lines: str) -> Section:
    """
    Build a sensible composition section, with a table, followed by the given lines.

    @param lines The lines that follow the table

    @return The section
    """
    table = ["\n", column_header(SENSIBLE, "density"), "\n", *rows(SENSIBLE, "density"), "\n"]
    return composition_section(SENSIBLE, *table, *lines)


def assert_values_match(value: object, expected: object) -> None:
    """
    Assert that the fields of a dataclass match those of the expected one, to a relative tolerance of `1e-12`.

    Nested dataclasses are compared field by field, and `None` must match `None`.

    @param value    The dataclass
    @param expected The expected dataclass
    """
    for field in fields(cast("type", type(expected))):
        got, want = getattr(value, field.name), getattr(expected, field.name)
        if want is None:
            assert got is None, field.name
        elif isinstance(want, (OxygenFugacity, VolumetricProperties)):
            assert_values_match(got, want)
        else:
            assert isinstance(got, np.float64), field.name
            assert got == pytest.approx(want, rel=1e-12), field.name


@pytest.mark.parametrize("density", [True, False], ids=["with-density", "without-density"])
def test_read_sensible_composition_reads_aqueous_properties(density: bool) -> None:
    """
    Ensure that `read_sensible_composition` reads the composition, the oxygen fugacity and the aqueous properties.

    The volumetric properties are read if the density is known, and are `None` otherwise.

    @param density Whether the density is known
    """
    output = cast("dict[str, object]", read_sensible_composition(sensible_section(*properties_lines(density=density))))
    assert set(output) == {"sensible_composition", "oxygen_fugacity", "aqueous_properties"}
    assert_elements_match(cast("list[Element]", output["sensible_composition"]), expected_elements(SENSIBLE, "density"))
    assert_values_match(output["oxygen_fugacity"], OXYGEN)
    expected = replace(AQUEOUS, volumetric_properties=VOLUMETRIC if density else None)
    assert_values_match(output["aqueous_properties"], expected)


def test_read_sensible_composition_without_oxygen_fugacity() -> None:
    """Ensure that `read_sensible_composition` reads the aqueous properties if the oxygen fugacity is not defined."""
    lines = properties_lines(oxygen=UNDEFINED_OXYGEN_LINES)
    output = cast("dict[str, object]", read_sensible_composition(sensible_section(*lines)))
    assert output["oxygen_fugacity"] is None
    aqueous = cast("AqueousProperties", output["aqueous_properties"])
    assert aqueous.activity_water == pytest.approx(0.98698)
    assert aqueous.volumetric_properties is not None


def test_read_sensible_composition_ignores_abar() -> None:
    """Ensure that `read_sensible_composition` skips the `Abar` and `A3bar` that `prtvpa` writes for the B-dot model."""
    abar = ["\n", "                               Abar = 4.1234\n", "                              A3bar = 70.123\n"]
    lines = properties_lines()
    index = lines.index("                       Solvent mass= 1000.0 g\n") - 1
    lines[index:index] = abar
    output = cast("dict[str, object]", read_sensible_composition(sensible_section(*lines)))
    assert cast("AqueousProperties", output["aqueous_properties"]).solvent_mass == pytest.approx(1000.0)


@pytest.mark.parametrize(
    "name",
    ["Activity of water", "Ionic strength (I)", "Total dissolved solutes (TDS)"],
    ids=["first", "middle", "last"],
)
def test_read_sensible_composition_rejects_missing_aqueous_property(name: str) -> None:
    """
    Ensure that `read_sensible_composition` raises a `ParserError` if a property that is always written is missing.

    @param name The name of the missing property
    """
    lines = [line for line in properties_lines() if line.strip().partition("=")[0] != name]
    with pytest.raises(ParserError, match=r"failed to find aqueous properties: \['\w+'\] at line \d+"):
        _ = read_sensible_composition(sensible_section(*lines))


@pytest.mark.parametrize(
    "line",
    [VOLUME_LINES[1], DENSITY_LINES[0], DENSITY_LINES[4], DENSITY_LINES[7]],
    ids=["volume", "tds-mg-l", "density-g-l", "molality-over-molarity"],
)
def test_read_sensible_composition_rejects_partial_volumetric_properties(line: str) -> None:
    """
    Ensure that `read_sensible_composition` raises a `ParserError` if only some volumetric properties are written.

    `prtvpa` writes them together, if the density is known, or not at all.

    @param line The line of the missing property
    """
    lines = [entry for entry in properties_lines() if entry != line]
    with pytest.raises(ParserError, match=r"failed to find aqueous volumetric properties: \['\w+'\] at line \d+"):
        _ = read_sensible_composition(sensible_section(*lines))


def test_read_sensible_composition_rejects_wrong_unit() -> None:
    """Ensure that `read_sensible_composition` raises a `ParserError` at the line of a property in the wrong unit."""
    lines = [line.replace("1000.0 g", "1000.0 kg") for line in properties_lines()]
    with pytest.raises(ParserError, match=re.escape("expected Solvent mass in ['g']")):
        _ = read_sensible_composition(sensible_section(*lines))


## The fields of `OxygenFugacity`, `AqueousProperties` and `VolumetricProperties` by the name and unit printed
PRINTED_FIELDS = {
    ("Oxygen fugacity", "bars"): "fo2",
    ("Log oxygen fugacity", None): "log_fo2",
    ("Activity of water", None): "activity_water",
    ("Log activity of water", None): "log_activity_water",
    ("Mole fraction of water", None): "mole_fraction_water",
    ("Log mole fraction of water", None): "log_mole_fraction_water",
    ("Activity coefficient of water", None): "activity_coefficient_water",
    ("Log activity coefficient of water", None): "log_activity_coefficient_water",
    ("Osmotic coefficient", None): "osmotic_coefficient",
    ("Stoichiometric osmotic coefficient", None): "stoichiometric_osmotic_coefficient",
    ("Sum of molalities", None): "sum_of_molalities",
    ("Sum of stoichiometric molalities", None): "sum_of_stoichiometric_molalities",
    ("Ionic strength (I)", "molal"): "ionic_strength",
    ("Stoichiometric ionic strength", "molal"): "stoichiometric_ionic_strength",
    ("Ionic asymmetry (J)", "molal"): "ionic_asymmetry",
    ("Stoichiometric ionic asymmetry", "molal"): "stoichiometric_ionic_asymmetry",
    ("Solvent mass", "g"): "solvent_mass",
    ("Solutes (TDS) mass", "g"): "solute_mass",
    ("Aqueous solution mass", "g"): "solution_mass",
    ("Solvent fraction", "kg.H2O/kg.sol"): "solvent_fraction",
    ("Solute fraction", "kg.tds/kg.sol"): "solute_fraction",
    ("Total dissolved solutes (TDS)", "mg/kg.sol"): "tds_mg_kg",
    ("Aqueous solution volume", "L"): "volume",
    ("TDS", "mg/L"): "tds_mg_l",
    ("TDS", "g/L"): "tds_g_l",
    ("Solution density", "g/mL"): "density_g_ml",
    ("Solution density", "g/L"): "density_g_l",
    ("Molarity/molality", "kg.H2O/L"): "molarity_over_molality",
    ("Molality/molarity", "L/kg.H2O"): "molality_over_molarity",
}


def read_properties_lines(lines: list[str]) -> dict[str, float]:
    """
    Read the oxygen fugacity and aqueous properties of an EQ3 output independently of the parser.

    @param lines The lines of the output

    @return The values, by field name
    """
    start = next(i for i, line in enumerate(lines) if "--- Sensible Composition of the Aqueous Solution ---" in line)
    stop = next(i for i in range(start + 1, len(lines)) if lines[i].strip().startswith("---"))
    values: dict[str, float] = {}
    for line in lines[start:stop]:
        name, sep, rest = line.partition("=")
        if not sep:
            continue
        value, *unit = rest.split()
        key = (name.strip(), unit[0] if unit else None)
        if key in PRINTED_FIELDS:
            values[PRINTED_FIELDS[key]] = float(value)
    return values


@pytest.mark.parametrize("output", outputs((MULTIPLE_PROBLEMS, "multiple problems")))
def test_parse_eq3_reads_aqueous_properties(output: str) -> None:
    """
    Ensure that `parse_eq3` reads every oxygen fugacity and aqueous property of an EQ3 output.

    @param output The path of the output file, relative to `DATA_DIR`
    """
    parsed = cast("dict[str, object]", parse_eq3(DATA_DIR / output))
    expected = read_properties_lines(read_lines(output))
    oxygen = cast("OxygenFugacity | None", parsed["oxygen_fugacity"])
    aqueous = cast("AqueousProperties", parsed["aqueous_properties"])
    volumetric = aqueous.volumetric_properties
    got: dict[str, float] = {}
    for source in (oxygen, aqueous, volumetric):
        if source is not None:
            got.update({f.name: getattr(source, f.name) for f in fields(source) if f.name != "volumetric_properties"})
    assert got == {key: pytest.approx(value, rel=1e-12) for key, value in expected.items()}


@pytest.mark.parametrize(
    "oxygen",
    [
        OXYGEN_LINES[:3],
        [*OXYGEN_LINES[:3], "                Log fugacity of oxygen= -36.584\n"],
    ],
    ids=["no-log", "misnamed-log"],
)
def test_read_sensible_composition_rejects_incomplete_oxygen_fugacity(oxygen: list[str]) -> None:
    """
    Ensure that `read_sensible_composition` raises a located `ParserError` if the oxygen fugacity lacks its logarithm.

    `prtvpa` writes the oxygen fugacity and its logarithm together.

    @param oxygen The lines of the oxygen fugacity
    """
    with pytest.raises(ParserError) as info:
        _ = read_sensible_composition(sensible_section(*properties_lines(oxygen=oxygen)))
    assert info.value.linenum is not None


@pytest.mark.parametrize(
    "oxygen",
    [[], OXYGEN_LINES[:2], [*OXYGEN_LINES[:2], OXYGEN_LINES[3]]],
    ids=["no-lines", "blank-lines-only", "log-only"],
)
def test_read_sensible_composition_rejects_missing_oxygen_fugacity(oxygen: list[str]) -> None:
    """
    Ensure that `read_sensible_composition` raises a located `ParserError` without a line for the oxygen fugacity.

    `prtvpa` always writes either the oxygen fugacity or that it is not defined, so the aqueous properties must not be
    silently dropped.

    @param oxygen The lines in place of the oxygen fugacity
    """
    with pytest.raises(ParserError) as info:
        _ = read_sensible_composition(sensible_section(*properties_lines(oxygen=oxygen)))
    assert info.value.linenum is not None
