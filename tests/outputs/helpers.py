"""Share the fixtures, readers and assertions of the tests of the section-based EQ3/6 output parsers."""

from __future__ import annotations

import io
import math
import re
from collections.abc import Mapping
from pathlib import Path
from typing import TYPE_CHECKING, Literal, TypeVar

import pytest
from msgspec.structs import fields

from eq36.outputs.models import (
    Alkalinity,
    AqueousProperties,
    AqueousSpecies,
    Element,
    EndMemberSaturation,
    Fugacity,
    IonicProperty,
    OxygenFugacity,
    PhaseSaturation,
    RedoxProperties,
    RedoxReaction,
    SaturationState,
    SolidSolutionProductPhase,
    UnfixedReaction,
    VolumetricProperties,
)
from eq36.outputs.parse import split_sections
from eq36.outputs.sections import Header, Section

if TYPE_CHECKING:
    from eq36.outputs.eq3 import Eq3Data

## The prefix of the line that starts a step of a problem
XI_PREFIX = " " * 20 + "Xi="


def split(
    lines: list[str], header_list: list[Header[Eq3Data]], *, filename: str | Path | None = None
) -> list[Section[Eq3Data]]:
    """
    Split the lines of a file with `split_sections`, asserting that no error is reported.

    @param lines       The lines of the file
    @param header_list The headers
    @param filename    The file name passed to `split_sections`

    @return The sections
    """
    sections = split_sections(lines, header_list, filename=filename)
    assert isinstance(sections, list)
    return sections


## An error that EQ3NR reports over several lines, followed by a blank line and a second error
ERROR_LINES = [
    " * Error - (EQ3NR/eq3nr) Hybrid Newton-Raphson iteration failed\n",
    "       after 12 iterations because the code detected that\n",
    "       iteration was diverging.\n",
    "\n",
    " * Error - (EQ3NR/eq3nr) A second error.\n",
]


## The message of the first error in `ERROR_LINES`
ERROR_MESSAGE = (
    "(EQ3NR/eq3nr) Hybrid Newton-Raphson iteration failed after 12 iterations because the code detected that iteration"
    " was diverging."
)


DATA_DIR = Path(__file__).parent.parent / "data" / "problems"


def read_lines(output: str) -> list[str]:
    """
    Read the lines of an output file.

    @param output The path of the file, relative to `DATA_DIR`

    @return The lines of the file
    """
    with (DATA_DIR / output).open() as handle:
        return handle.readlines()


def problem_lines(lines: list[str]) -> list[list[str]]:
    """
    Split the lines of an EQ3 or EQ6 output into its problems independently of the parser.

    Each problem starts at its `Reading problem` line; the lines before the first problem are dropped.

    @param lines The lines of the output

    @return The lines of each problem, in order
    """
    starts = [i for i, line in enumerate(lines) if line.startswith(" Reading problem")]
    return [lines[i:j] for i, j in zip(starts, [*starts[1:], len(lines)], strict=True)]


## The data that the handlers of a section return
S = TypeVar("S", bound=Mapping[str, object])


def header_text(text: str) -> str:
    """
    Format a section header as EQ3NR and EQ6 write it.

    @param text The text of the header

    @return The header line
    """
    return f"           --- {text} ---\n"


def make_section(header: str, *lines: str, is_container: bool = False) -> Section[S]:
    """
    Build a section, starting at index 100, of its header line, as `header_text` formats it, and the given lines.

    @param header       The text of the header
    @param lines        The lines that follow the header line
    @param is_container Whether the section may contain subheaders

    @return The section
    """
    return Section(
        Header(pattern=header, is_container=is_container),
        100,
        [header_text(header), *lines],
        header_text=header,
        filename=None,
    )


def assert_element_matches(element: Element, expected: Element) -> None:
    """
    Assert that an element matches the expected element, comparing values to a relative tolerance of `1e-12`.

    @param element  The element
    @param expected The expected element
    """
    assert element.name == expected.name
    for field in ("concentration", "mass_fraction", "molarity", "molality"):
        value, expected_value = getattr(element, field), getattr(expected, field)
        if expected_value is None:
            assert value is None, field
        else:
            assert type(value) is float, field
            assert value == pytest.approx(expected_value, rel=1e-12), field


def assert_elements_match(elements: list[Element], expected: list[Element]) -> None:
    """
    Assert that a list of elements matches the expected elements, in order.

    @param elements The elements
    @param expected The expected elements
    """
    assert [element.name for element in elements] == [element.name for element in expected]
    for element, expected_element in zip(elements, expected, strict=True):
        assert_element_matches(element, expected_element)


## The oxygen fugacity, as `prtvpa` writes it (format 1000)
OXYGEN_LINES = [
    "\n",
    "\n",
    "                    Oxygen fugacity= 2.60827E-37 bars\n",
    "                Log oxygen fugacity= -36.584\n",
]


## The oxygen fugacity when it is not defined (format 1010)
UNDEFINED_OXYGEN_LINES = ["\n", "        Oxygen fugacity is not defined.\n"]


## The aqueous properties that `prtvpa` always writes (formats 1020 to 1080, 1100, 1120 and 1140), split around the
## volume, which is only written if the density is known
AQUEOUS_LINES = [
    "\n",
    "                  Activity of water= 0.98698\n",
    "              Log activity of water= -5.69361E-03\n",
    "\n",
    "             Mole fraction of water= 0.98506\n",
    "         Log mole fraction of water= -6.53809E-03\n",
    "\n",
    "      Activity coefficient of water= 1.0019\n",
    "  Log activity coefficient of water= 8.44484E-04\n",
    "\n",
    "                Osmotic coefficient= 0.86430\n",
    " Stoichiometric osmotic coefficient= 0.55727\n",
    "\n",
    "                  Sum of molalities= 0.84197\n",
    "   Sum of stoichiometric molalities= 1.3058\n",
    "\n",
    "                 Ionic strength (I)= 0.92575 molal\n",
    "      Stoichiometric ionic strength= 2.2779 molal\n",
    "\n",
    "                Ionic asymmetry (J)= 7.77526E-02 molal\n",
    "     Stoichiometric ionic asymmetry= -6.21570E-02 molal\n",
    "\n",
    "                       Solvent mass= 1000.0 g\n",
    "                 Solutes (TDS) mass= 74.738 g\n",
    "              Aqueous solution mass= 1074.7 g\n",
]


## The volume, as `prtvpa` writes it if the density is known (format 1110)
VOLUME_LINES = ["\n", "            Aqueous solution volume= 1.0259 L\n"]


## The fractions and the TDS per mass of solution that `prtvpa` always writes (formats 1120 and 1140)
FRACTION_LINES = [
    "\n",
    "                   Solvent fraction= 0.93046 kg.H2O/kg.sol\n",
    "                    Solute fraction= 6.95406E-02 kg.tds/kg.sol\n",
    "\n",
    "      Total dissolved solutes (TDS)= 69541. mg/kg.sol\n",
]


## The properties that `prtvpa` writes after the TDS if the density is known (formats 1210, 1220 and 1240)
DENSITY_LINES = [
    "                                TDS= 72849. mg/L\n",
    "                                TDS= 72.849 g/L\n",
    "\n",
    "                   Solution density= 1.0476 g/mL\n",
    "                   Solution density= 1047.6 g/L\n",
    "\n",
    "                  Molarity/molality= 0.97473 kg.H2O/L\n",
    "                  Molality/molarity= 1.0259 L/kg.H2O\n",
]


## The lines that follow the aqueous properties to the end of the section
TRAILING_LINES = ["\n", "\n"]


## The headers of the composition sections, by the key of the composition in the output
COMPOSITION_HEADERS = {
    "elemental_composition": "Elemental Composition of the Aqueous Solution",
    "numerical_composition": "Numerical Composition of the Aqueous Solution",
    "sensible_composition": "Sensible Composition of the Aqueous Solution",
}


def read_composition_table(lines: list[str], header: str) -> list[Element]:
    """
    Read a composition table of an EQ3 or EQ6 output independently of the parser.

    @param lines  The lines of the output
    @param header The text of the header of the composition section

    @return The elements, with the concentration and molarity `None` if they are not printed
    """
    start = next(i for i, line in enumerate(lines) if line.strip() == header_text(header).strip())
    columns = lines[start + 2].split()[1:]
    elements: list[Element] = []
    for line in lines[start + 4 :]:
        if not line.strip():
            break
        fields = line.split()
        name, values = fields[: -len(columns)], fields[-len(columns) :]
        row = {column: float(value) for column, value in zip(columns, values, strict=True)}
        elements.append(
            Element(
                name=" ".join(name),
                mass_fraction=row["mg/kg.sol"],
                molality=row["Molality"],
                concentration=row.get("mg/L"),
                molarity=row.get("Molarity"),
            )
        )
    return elements


## The scales printed in every pH table, with their values with and without redox
PH_SCALES = {
    "NBS pH scale": (8.2233, 0.7325, 12.382, 16.8926),
    "Mesmer pH (pmH) scale": (8.1185, 0.7387, 12.487, 17.0356),
}


## The scale of the activity coefficient model, printed first unless it is the NBS or Mesmer scale
MODEL_SCALE = ("Pitzer pH scale", (8.2526, 0.7307, 12.353, 16.8526))


def ph_row(scale: str, values: tuple[float, float, float, float], *, redox: bool) -> str:
    """
    Format a row of the pH table, as `prpheh` writes it.

    @param scale  The name of the pH scale
    @param values The pH, Eh (volts), pe- and Ah (kcal)
    @param redox  Whether redox is defined, in which case the Eh, pe- and Ah are printed

    @return The row line
    """
    ph, eh, pe, ah = values
    if redox:
        return f" {scale:<24}  {ph:8.4f}   {eh:8.4f}    {pe:11.4E}  {ah:10.4f}\n"
    return f"      {scale:<24}   {ph:11.4f}\n"


def ph_section(
    *,
    redox: bool = True,
    model_scale: bool = False,
    pch: float | None = 8.1238,
    phcl: float | None = 8.6615,
    rows: bool = True,
) -> Section[Eq3Data]:
    """
    Build a pH section, starting at index 100, as `prpheh` writes it.

    @param redox       Whether redox is defined, which selects the header, the columns and the number of values
    @param model_scale Whether to print the row of the model's pH scale before the NBS and Mesmer rows
    @param pch         The pcH, or `None` if the density is unknown and so it is not printed
    @param phcl        The pHCl, or `None` if it is undefined because no Cl- is present
    @param rows        Whether to print the rows of the table

    @return The section
    """
    if redox:
        header = "The pH, Eh, pe-, and Ah on various pH scales"
        columns = "                               pH     Eh, volts        pe-       Ah, kcal\n"
    else:
        header = "The pH on various pH scales"
        columns = "                                        pH\n"
    scales = [MODEL_SCALE] if model_scale else []
    scales.extend(PH_SCALES.items())
    table = [ph_row(scale, values, redox=redox) for scale, values in scales] if rows else []
    lines = [header_text(header), "\n", columns, "\n", *table, "\n", "\n"]
    if pch is not None:
        lines.append(f"      pcH= {pch:11.4f}\n")
    if phcl is None:
        lines.append("     The pHCl is undefined because no Cl- is present.\n")
    else:
        lines.append(f"     pHCl= {phcl:11.4f}\n")
    lines += [
        "\n",
        "\n",
        "   The single ion activities and activity coefficients listed below\n",
        "   are consistent with the NBS pH scale.\n",
        "\n",
        "      pcH=      9.9999\n",
    ]
    return Section(Header(pattern=header), 100, lines, header_text=header, filename=None)


def assert_redox_properties_match(properties: RedoxProperties, expected: RedoxProperties) -> None:
    """
    Assert that redox properties match the expected properties, comparing values to a relative tolerance of `1e-12`.

    @param properties The redox properties
    @param expected   The expected redox properties
    """
    assert properties.scale == expected.scale
    for field in ("ph", "Eh", "pe", "Ah"):
        value, expected_value = getattr(properties, field), getattr(expected, field)
        if expected_value is None:
            assert value is None, field
        else:
            assert type(value) is float, field
            assert value == pytest.approx(expected_value, rel=1e-12), field


def expected_redox_properties(*, redox: bool, model_scale: bool) -> list[RedoxProperties]:
    """
    Build the redox properties of a pH section built by `ph_section`.

    @param redox       Whether redox is defined
    @param model_scale Whether the row of the model's pH scale is printed

    @return The redox properties, in the order printed
    """
    scales = [MODEL_SCALE] if model_scale else []
    scales.extend(PH_SCALES.items())
    return [
        RedoxProperties(
            scale=scale,
            ph=float(ph),
            Eh=float(eh) if redox else None,
            pe=float(pe) if redox else None,
            Ah=float(ah) if redox else None,
        )
        for scale, (ph, eh, pe, ah) in scales
    ]


def assert_redox_properties_list_match(properties: list[RedoxProperties], expected: list[RedoxProperties]) -> None:
    """
    Assert that a list of redox properties matches the expected list, in order.

    @param properties The redox properties
    @param expected   The expected redox properties
    """
    assert [entry.scale for entry in properties] == [entry.scale for entry in expected]
    for entry, expected_entry in zip(properties, expected, strict=True):
        assert_redox_properties_match(entry, expected_entry)


def assert_ph_extras_match(output: dict[str, object], expected: dict[str, float | None]) -> None:
    """
    Assert that an output has the expected pcH and pHCl, each `None` or a `float` close to the expected value.

    @param output   The output
    @param expected The expected pcH and pHCl, by key
    """
    for key in ("pch", "phcl"):
        assert key in output, key
        value, expected_value = output[key], expected[key]
        if expected_value is None:
            assert value is None, key
        else:
            assert type(value) is float, key
            assert value == pytest.approx(expected_value), key


def read_ph_table(lines: list[str]) -> tuple[list[RedoxProperties], dict[str, float]]:
    """
    Read the pH table, pcH and pHCl of an EQ3 or EQ6 output independently of the parser.

    @param lines The lines of the output

    @return The redox properties, in the order printed, and the pcH and pHCl, by key, if they are printed
    """
    start = next(i for i, line in enumerate(lines) if "on various pH scales" in line)
    redox = "Eh" in lines[start]
    count = 4 if redox else 1
    properties: list[RedoxProperties] = []
    i = start + 4
    while lines[i].strip():
        fields = lines[i].split()
        scale, values = " ".join(fields[:-count]), [float(value) for value in fields[-count:]]
        properties.append(
            RedoxProperties(
                scale=scale,
                ph=values[0],
                Eh=values[1] if redox else None,
                pe=values[2] if redox else None,
                Ah=values[3] if redox else None,
            )
        )
        i += 1
    extra: dict[str, float] = {}
    while not lines[i].strip() or "=" in lines[i]:
        if "=" in lines[i]:
            key, value = lines[i].split("=")
            extra[key.strip()] = float(value)
        i += 1
    return properties, extra


## The oxygen fugacity in `OXYGEN_LINES`
OXYGEN = OxygenFugacity(fo2=2.60827e-37, log_fo2=-36.584)


## The volumetric properties in `VOLUME_LINES` and `DENSITY_LINES`
VOLUMETRIC = VolumetricProperties(
    volume=1.0259,
    density_g_ml=1.0476,
    density_g_l=1047.6,
    tds_mg_l=72849.0,
    tds_g_l=72.849,
    molarity_over_molality=0.97473,
    molality_over_molarity=1.0259,
)


## The aqueous properties in `AQUEOUS_LINES` and `FRACTION_LINES`, without the volumetric properties
AQUEOUS = AqueousProperties(
    activity_water=0.98698,
    log_activity_water=(-5.69361e-03),
    mole_fraction_water=0.98506,
    log_mole_fraction_water=(-6.53809e-03),
    activity_coefficient_water=1.0019,
    log_activity_coefficient_water=8.44484e-04,
    osmotic_coefficient=0.86430,
    stoichiometric_osmotic_coefficient=0.55727,
    sum_of_molalities=0.84197,
    sum_of_stoichiometric_molalities=1.3058,
    ionic_strength=0.92575,
    stoichiometric_ionic_strength=2.2779,
    ionic_asymmetry=7.77526e-02,
    stoichiometric_ionic_asymmetry=(-6.21570e-02),
    solvent_mass=1000.0,
    solute_mass=74.738,
    solution_mass=1074.7,
    solvent_fraction=0.93046,
    solute_fraction=6.95406e-02,
    tds_mg_kg=69541.0,
    volumetric_properties=None,
)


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


## The headers of the alkalinity sections, by the key of the alkalinity in the output
ALKALINITY_HEADERS = {
    "hco3_co3_oh_alkalinity": "HCO3-CO3-OH Total Alkalinity",
    "extended_alkalinity": "Extended Total Alkalinity",
    "input_alkalinity": "Input Total Alkalinity",
}


## The units of an alkalinity, as printed, by the field of `Alkalinity` holding them
UNITS = {
    "eq/kg.H2O": "eq_per_kg_h2o",
    "eq/L": "eq_per_l",
    "mg/kg.sol CaCO3": "mg_per_kg_sol_caco3",
    "mg/kg.sol HCO3-": "mg_per_kg_sol_hco3",
    "mg/L CaCO3": "mg_per_l_caco3",
    "mg/L HCO3-": "mg_per_l_hco3",
}


def read_alkalinity_table(lines: list[str], header: str) -> Alkalinity | None:
    """
    Read an alkalinity section of an EQ3 or EQ6 output independently of the parser.

    @param lines  The lines of the output
    @param header The text of the header of the alkalinity section

    @return The alkalinity, or `None` if the section is absent or has no values
    """
    text = header_text(header).strip()
    start = next((i for i, line in enumerate(lines) if line.strip() == text), None)
    if start is None:
        return None
    values: dict[str, float | None] = dict.fromkeys(UNITS.values())
    for line in lines[start + 2 :]:
        if not line.strip():
            break
        value, unit = line.split(maxsplit=1)
        if unit.strip() in UNITS:
            values[UNITS[unit.strip()]] = float(value)
    eq_per_kg_h2o, mg_per_kg_sol_caco3, mg_per_kg_sol_hco3 = (
        values["eq_per_kg_h2o"],
        values["mg_per_kg_sol_caco3"],
        values["mg_per_kg_sol_hco3"],
    )
    if eq_per_kg_h2o is None or mg_per_kg_sol_caco3 is None or mg_per_kg_sol_hco3 is None:
        return None
    return Alkalinity(
        eq_per_kg_h2o=eq_per_kg_h2o,
        eq_per_l=values["eq_per_l"],
        mg_per_kg_sol_caco3=mg_per_kg_sol_caco3,
        mg_per_kg_sol_hco3=mg_per_kg_sol_hco3,
        mg_per_l_caco3=values["mg_per_l_caco3"],
        mg_per_l_hco3=values["mg_per_l_hco3"],
    )


def assert_alkalinity_matches(alkalinity: Alkalinity, expected: Alkalinity) -> None:
    """
    Assert that an alkalinity matches the expected alkalinity, comparing values to a relative tolerance of `1e-12`.

    @param alkalinity The alkalinity
    @param expected   The expected alkalinity
    """
    for field in fields(Alkalinity):
        value, expected_value = getattr(alkalinity, field.name), getattr(expected, field.name)
        if expected_value is None:
            assert value is None, field.name
        else:
            assert type(value) is float, field.name
            assert value == pytest.approx(expected_value, rel=1e-12), field.name


## A Fortran exponent written without its `E`, e.g. `1.234-100`
FORTRAN_EXPONENT = re.compile(r"(?<=\d)([-+]\d{3})$")

## A field holding the value that EQ3/6 prints for negative infinity, `-99999.` (the log of zero) or `-9999999.`, in any
## fixed-point format
NEG_INF_FIELD = re.compile(r"^-(99999|9999999)\.0*$")

## A field holding the value that EQ3/6 prints for positive infinity, `9999999.`, in any fixed-point format
POS_INF_FIELD = re.compile(r"^9999999\.0*$")


def read_float(field: str) -> float:
    """
    Read a numeric field of an EQ3/6 output independently of the parser, reading the infinity sentinels as `inf`.

    @param field The field to read

    @return `-inf` or `inf` if the field is a sentinel for negative or positive infinity, otherwise its value
    """
    if NEG_INF_FIELD.match(field):
        return -math.inf
    if POS_INF_FIELD.match(field):
        return math.inf
    return float(FORTRAN_EXPONENT.sub(r"E\1", field))


## The headers of the mean ionic properties sections, by the key of the properties in the output
MEAN_IONIC_HEADERS = {
    "stoichiometric_mean_ionic_props": "Stoichiometric Mean Ionic Properties",
    "mean_ionic_props": "Mean Ionic Properties",
}


## The header of the distribution of aqueous species
SPECIES_HEADER = "Distribution of Aqueous Solute Species"


def assert_species_match(species: list[AqueousSpecies], expected: list[AqueousSpecies]) -> None:
    """
    Assert that aqueous species match the expected species, in order, to a relative tolerance of `1e-12`.

    @param species  The aqueous species
    @param expected The expected aqueous species
    """
    assert [entry.name for entry in species] == [entry.name for entry in expected]
    for entry, expected_entry in zip(species, expected, strict=True):
        for field in fields(AqueousSpecies)[1:]:
            value = getattr(entry, field.name)
            assert type(value) is float, (entry.name, field.name)
            assert value == pytest.approx(getattr(expected_entry, field.name), rel=1e-12), (entry.name, field.name)


def read_species_table(lines: list[str]) -> list[AqueousSpecies]:
    """
    Read the distribution of aqueous species of an EQ3 or EQ6 output independently of the parser.

    @param lines The lines of the output

    @return The aqueous species, in the order printed
    """
    start = next(i for i, line in enumerate(lines) if line.strip() == header_text(SPECIES_HEADER).strip())
    species: list[AqueousSpecies] = []
    for line in lines[start + 4 :]:
        if not line.strip():
            break
        name, *values = line.split()
        molality, log_molality, log_gamma, log_activity = (read_float(value) for value in values)
        species.append(
            AqueousSpecies(
                name=name,
                molality=molality,
                log_molality=log_molality,
                log_gamma=log_gamma,
                log_activity=log_activity,
            )
        )
    return species


def assert_ionic_properties_match(properties: list[IonicProperty], expected: list[IonicProperty]) -> None:
    """
    Assert that ionic properties match the expected properties, in order, to a relative tolerance of `1e-12`.

    @param properties The ionic properties
    @param expected   The expected ionic properties
    """
    assert [entry.species for entry in properties] == [entry.species for entry in expected]
    for entry, expected_entry in zip(properties, expected, strict=True):
        for field in fields(IonicProperty)[1:]:
            value = getattr(entry, field.name)
            assert type(value) is float, (entry.species, field.name)
            assert value == pytest.approx(getattr(expected_entry, field.name), rel=1e-12), (entry.species, field.name)


def read_ionic_properties_table(lines: list[str], header: str) -> list[IonicProperty] | None:
    """
    Read a mean ionic properties table of an EQ3 or EQ6 output independently of the parser.

    @param lines  The lines of the output
    @param header The text of the header of the mean ionic properties section

    @return The ionic properties, in the order printed, or `None` if the section is absent
    """
    start = next((i for i, line in enumerate(lines) if line.strip() == header_text(header).strip()), None)
    if start is None:
        return None
    properties: list[IonicProperty] = []
    for line in lines[start + 4 :]:
        if not line.strip():
            break
        name, *values = line.split()
        cation, anion = name.split("/")
        log_activity, log_molality, log_gamma, gamma = (float(FORTRAN_EXPONENT.sub(r"E\1", value)) for value in values)
        properties.append(
            IonicProperty(
                species=(cation, anion),
                log_activity=log_activity,
                log_molality=log_molality,
                log_gamma=log_gamma,
                gamma=gamma,
            )
        )
    return properties


## The header of the aqueous redox reactions
REDOX_HEADER = "Aqueous Redox Reactions"


def assert_redox_reactions_match(reactions: list[RedoxReaction], expected: list[RedoxReaction]) -> None:
    """
    Assert that redox reactions match the expected reactions, in order, to a relative tolerance of `1e-12`.

    @param reactions The redox reactions
    @param expected  The expected redox reactions
    """
    assert [reaction.couple for reaction in reactions] == [reaction.couple for reaction in expected]
    for reaction, expected_reaction in zip(reactions, expected, strict=True):
        for field in fields(RedoxReaction)[1:]:
            value = getattr(reaction, field.name)
            assert type(value) is float, (reaction.couple, field.name)
            assert value == pytest.approx(getattr(expected_reaction, field.name), rel=1e-12), (
                reaction.couple,
                field.name,
            )


def read_redox_table(lines: list[str]) -> list[RedoxReaction]:
    """
    Read the aqueous redox reactions of an EQ3 or EQ6 output independently of the parser.

    @param lines The lines of the output

    @return The redox reactions, in the order printed
    """
    start = next(i for i, line in enumerate(lines) if line.strip() == header_text(REDOX_HEADER).strip())
    reactions: list[RedoxReaction] = []
    for line in lines[start + 4 :]:
        if not line.strip():
            break
        name, *values = line.split()
        couple: str | tuple[str, str] = name
        if name != "DEFAULT":
            first, second = name.split("/")
            couple = (first, second)
        eh, pe, log_fo2, ah = (float(value) for value in values)
        reactions.append(RedoxReaction(couple=couple, Eh=eh, pe=pe, log_fo2=log_fo2, Ah=ah))
    return reactions


## The column header of a table of saturation states of pure solids, pure liquids or generic ion exchangers, as `prtsip`
## writes it (format 1000)
SATURATION_COLUMN_LINES = [
    "\n",
    "       Phase                      Log Q/K    Affinity, kcal\n",
    "\n",
]


## The row that replaces the table when no phases are listed (format 1040)
SATURATION_NONE_LINE = "     None\n"


## The note that follows the table if phases are cut off (format 1050)
SATURATION_NOTE_LINES = ["\n", "        Phases with affinities less than -10 kcal are not listed.\n", "\n"]


## The saturation states other than undersaturated, by the status that marks them
STATUSES = {"SATD": SaturationState.SATURATED, "SSATD": SaturationState.SUPERSATURATED}

## The headers of the tables of saturation states, by the key of the table in the output
SATURATION_HEADERS = {
    "pure_solid_saturation_states": "Saturation States of Pure Solids",
    "pure_liquid_saturation_states": "Saturation States of Pure Liquids",
    "generic_ion_exchanger_saturation_states": "Saturation States of Generic Ion Exchangers",
    "solid_solution_saturation_states": "Saturation States of Solid Solutions",
}


def read_saturation_states_table(lines: list[str], header: str) -> list[PhaseSaturation] | None:
    """
    Read a table of saturation states of an EQ3 or EQ6 output independently of the parser.

    Names may contain spaces, and an overflowed value is read as NaN. The table ends at a blank line, `None` or the note
    that phases with low affinities are not listed.

    @param lines  The lines of the output
    @param header The text of the header of the table

    @return The saturation states, in the order printed, or `None` if the section is absent
    """
    text = header_text(header).strip()
    start = next((i for i, line in enumerate(lines) if line.strip() == text), None)
    if start is None:
        return None
    states: list[PhaseSaturation] = []
    for line in lines[start + 4 :]:
        if not line.strip() or line.strip() == "None" or line.strip().startswith("Phases with affinities"):
            break
        tokens = line.split()
        state = STATUSES.get(tokens[-1], SaturationState.UNDERSATURATED)
        if tokens[-1] in STATUSES:
            tokens = tokens[:-1]
        *name, log_qk, affinity = tokens
        qk, affinity_value = (float("nan") if "*" in value else float(value) for value in (log_qk, affinity))
        states.append(PhaseSaturation(name=" ".join(name), log_qk=qk, affinity=affinity_value, saturation_state=state))
    return states


def assert_saturation_states_match(states: list[PhaseSaturation], expected: list[PhaseSaturation]) -> None:
    """
    Assert that saturation states match the expected states, in order, to a relative tolerance of `1e-12`.

    NaN matches NaN.

    @param states   The saturation states
    @param expected The expected saturation states
    """
    assert [(state.name, state.saturation_state) for state in states] == [
        (state.name, state.saturation_state) for state in expected
    ]
    for state, expected_state in zip(states, expected, strict=True):
        for field in ("log_qk", "affinity"):
            value = getattr(state, field)
            assert type(value) is float, (state.name, field)
            assert value == pytest.approx(getattr(expected_state, field), rel=1e-12, nan_ok=True), (state.name, field)


## The header of the saturation states of the aqueous reactions not fixed at equilibrium
UNFIXED_HEADER = "Saturation States of Aqueous Reactions Not Fixed at Equilibrium"


def read_unfixed_table(lines: list[str]) -> list[UnfixedReaction] | None:
    """
    Read the saturation states of the aqueous reactions not fixed at equilibrium independently of the parser.

    A value that is not available is read as NaN.

    @param lines The lines of the output

    @return The unfixed reactions, in the order printed, or `None` if the section is absent
    """
    start = next((i for i, line in enumerate(lines) if line.strip() == header_text(UNFIXED_HEADER).strip()), None)
    if start is None:
        return None
    reactions: list[UnfixedReaction] = []
    for line in lines[start + 4 :]:
        if not line.strip() or line.strip() == "None":
            break
        name, log_qk, affinity = line.split()
        first, second = name.split("/")
        qk, affinity_value = (float("nan") if value == "N/A" else float(value) for value in (log_qk, affinity))
        reactions.append(UnfixedReaction(species=(first, second), log_qk=qk, affinity=affinity_value))
    return reactions


def assert_unfixed_reactions_match(reactions: list[UnfixedReaction], expected: list[UnfixedReaction]) -> None:
    """
    Assert that unfixed reactions match the expected reactions, in order, to a relative tolerance of `1e-12`.

    NaN matches NaN.

    @param reactions The unfixed reactions
    @param expected  The expected unfixed reactions
    """
    assert [reaction.species for reaction in reactions] == [reaction.species for reaction in expected]
    for reaction, expected_reaction in zip(reactions, expected, strict=True):
        for field in fields(UnfixedReaction)[1:]:
            value = getattr(reaction, field.name)
            assert type(value) is float, (reaction.species, field.name)
            assert value == pytest.approx(getattr(expected_reaction, field.name), rel=1e-12, nan_ok=True), (
                reaction.species,
                field.name,
            )


## The header of a solid solution
SUBHEADER = re.compile(r"^\s*--- (.*) ---\s*$")


## The headers of the sections that may follow a section of solid solutions, i.e. the saturation states of hypothetical
## solid solutions of EQ3 or the solid solution product phases of EQ6
FOLLOWING_HEADERS = {
    "Saturation States of Input Generic Ion Exchangers",
    "Generic Ion Exchangers",
    "Generic Ion Exchange Phases",
    "Fugacities",
}


def as_float(field: str) -> float:
    """
    Read a value of an EQ3 or EQ6 output independently of the parser.

    @param field The value as written

    @return The value, or NaN if it overflowed
    """
    return float("nan") if "*" in field else float(FORTRAN_EXPONENT.sub(r"E\1", field))


def rows_after(lines: list[str], suffix: str) -> list[str]:
    """
    Find the rows of the table whose column header ends with the given suffix.

    @param lines  The lines of a solid solution
    @param suffix The end of the column header

    @return The rows of the table
    """
    start = next(i for i, line in enumerate(lines) if line.rstrip().endswith(suffix)) + 2
    stop = next((i for i in range(start, len(lines)) if not lines[i].strip()), len(lines))
    return lines[start:stop]


def read_solid_solution_block(name: str, lines: list[str]) -> SolidSolutionProductPhase:
    """
    Read a solid solution of an EQ3 or EQ6 output independently of the parser.

    @param name  The name of the solid solution, from its header
    @param lines The lines of the solid solution after its header

    @return The solid solution
    """
    model = next(line.strip() for line in lines if line.strip())
    saturations: list[tuple[str, list[float], SaturationState]] = []
    for row in rows_after(lines, "State"):
        tokens = row.split()
        state = STATUSES.get(tokens[-1], SaturationState.UNDERSATURATED)
        if tokens[-1] in STATUSES:
            tokens = tokens[:-1]
        saturations.append((" ".join(tokens[:-2]), [as_float(value) for value in tokens[-2:]], state))
    (_, (log_qk, affinity), state), *member_saturations = saturations
    members: list[EndMemberSaturation] = []
    for row, (_, (member_qk, member_affinity), member_state) in zip(
        rows_after(lines, "Log activity"), member_saturations, strict=True
    ):
        member, *values = row.rsplit(maxsplit=4)
        x, log_x, log_lambda, log_activity = (as_float(value) for value in values)
        members.append(
            EndMemberSaturation(
                name=member.strip(),
                x=x,
                log_x=log_x,
                log_lambda=log_lambda,
                log_activity=log_activity,
                log_qk=member_qk,
                affinity=member_affinity,
                saturation_state=member_state,
            )
        )
    return SolidSolutionProductPhase(
        name=name, model=model, log_qk=log_qk, affinity=affinity, end_members=members, saturation_state=state
    )


def read_solid_solutions_table(lines: list[str], header: str) -> list[SolidSolutionProductPhase] | None:
    """
    Read a section of solid solutions of an EQ3 or EQ6 output independently of the parser.

    The section ends at the next separator, or at the header of a section that may follow it.

    @param lines  The lines of the output
    @param header The text of the header of the section

    @return The solid solutions, in the order printed, or `None` if the section is absent
    """
    text = header_text(header).strip()
    start = next((i for i, line in enumerate(lines) if line.strip() == text), None)
    if start is None:
        return None
    stop = next(
        i
        for i in range(start + 1, len(lines))
        if lines[i].startswith(" - - -") or ((m := SUBHEADER.match(lines[i])) and m[1] in FOLLOWING_HEADERS)
    )
    headers = [(i, m[1]) for i in range(start + 1, stop) if (m := SUBHEADER.match(lines[i]))]
    if not headers:
        return []
    ends = [i for i, _ in headers[1:]] + [stop]
    return [read_solid_solution_block(name, lines[i + 1 : end]) for (i, name), end in zip(headers, ends, strict=True)]


def assert_solid_solutions_match(
    solid_solutions: list[SolidSolutionProductPhase], expected: list[SolidSolutionProductPhase]
) -> None:
    """
    Assert that solid solutions match the expected solid solutions, in order, to a relative tolerance of `1e-12`.

    NaN matches NaN.

    @param solid_solutions The solid solutions
    @param expected        The expected solid solutions
    """

    def summary(solution: SolidSolutionProductPhase) -> tuple[object, ...]:
        members = [(member.name, member.saturation_state) for member in solution.end_members]
        return (solution.name, solution.model, solution.saturation_state, members)

    assert [summary(solution) for solution in solid_solutions] == [summary(solution) for solution in expected]
    for solution, expected_solution in zip(solid_solutions, expected, strict=True):
        for field in ("log_qk", "affinity"):
            value = getattr(solution, field)
            assert type(value) is float, (solution.name, field)
            assert value == pytest.approx(getattr(expected_solution, field), rel=1e-12, nan_ok=True), (
                solution.name,
                field,
            )
        for member, expected_member in zip(solution.end_members, expected_solution.end_members, strict=True):
            for field in ("x", "log_x", "log_lambda", "log_activity", "log_qk", "affinity"):
                value = getattr(member, field)
                assert type(value) is float, (solution.name, member.name, field)
                assert value == pytest.approx(getattr(expected_member, field), rel=1e-12, nan_ok=True), (
                    solution.name,
                    member.name,
                    field,
                )


## The header of the fugacities
FUGACITIES_HEADER = "Fugacities"


def read_fugacities_table(lines: list[str]) -> list[Fugacity] | None:
    """
    Read the fugacities of an EQ3 or EQ6 output independently of the parser.

    An overflowed value is read as NaN.

    @param lines The lines of the output

    @return The gases, in the order printed, or `None` if the section is absent
    """
    header = header_text(FUGACITIES_HEADER).strip()
    start = next((i for i, line in enumerate(lines) if line.strip() == header), None)
    if start is None:
        return None
    gases: list[Fugacity] = []
    for line in lines[start + 4 :]:
        if not line.strip() or line.strip() == "None":
            break
        name, log_fugacity, fugacity = line.rsplit(maxsplit=2)
        log_value, value = (
            float("nan") if "*" in field else float(FORTRAN_EXPONENT.sub(r"E\1", field))
            for field in (log_fugacity, fugacity)
        )
        gases.append(Fugacity(name=name.strip(), fugacity=value, log_fugacity=log_value))
    return gases


def assert_fugacities_match(gases: list[Fugacity], expected: list[Fugacity]) -> None:
    """
    Assert that gases match the expected gases, in order, to a relative tolerance of `1e-12`.

    NaN matches NaN.

    @param gases    The gases
    @param expected The expected gases
    """
    assert [gas.name for gas in gases] == [gas.name for gas in expected]
    for gas, expected_gas in zip(gases, expected, strict=True):
        for field in ("fugacity", "log_fugacity"):
            value = getattr(gas, field)
            assert type(value) is float, (gas.name, field)
            assert value == pytest.approx(getattr(expected_gas, field), rel=1e-12, nan_ok=True), (gas.name, field)


SEPARATOR = " - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - -\n"


def document(*sections: tuple[str | None, list[str]], summary: tuple[str, ...] = (" Normal exit\n",)) -> list[str]:
    """
    Build the lines of an output file from its sections, ending with a separator and a problem summary.

    @param sections The `(header, body)` of each section; the header of the problem statement is `None`
    @param summary  The lines that follow the closing separator

    @return The lines of the file
    """
    lines: list[str] = []
    for header, body in sections:
        if header is not None:
            lines.append(header_text(header))
        lines.extend(body)
    return [*lines, SEPARATOR, *summary]


def section_of(lines: list[str], start: int = 100) -> Section[Eq3Data]:
    """
    Build a section of the given lines.

    @param lines The lines of the section
    @param start The index of the section's first line in the file

    @return The section
    """
    return Section(Header(pattern="A"), start, lines, header_text="A", filename=None)


LINES = document((None, ["title\n"]), ("A", ["a\n"]), ("B", ["b\n"]), ("C", ["c\n"]))


SourceKind = Literal["lines", "stream", "str", "path"]


def source(kind: SourceKind, path: Path) -> str | Path | io.TextIOBase | list[str]:
    """
    Write `LINES` to a file and build a source of them that `parse` accepts.

    @param kind The kind of source
    @param path The path to which to write the file

    @return The source
    """
    _ = path.write_text("".join(LINES))
    if kind == "lines":
        return LINES
    if kind == "stream":
        return io.StringIO("".join(LINES))
    return str(path) if kind == "str" else path
