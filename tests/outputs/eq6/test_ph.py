"""Test the pH handler of the section-based EQ6 output parser, `eq36.outputs.eq6`."""

from __future__ import annotations

import re
from typing import TYPE_CHECKING

import msgspec
import pytest

from eq36.outputs.eq6 import Eq6Data, read_eq6_ph
from eq36.outputs.exceptions import ParserError
from eq36.outputs.sections import Header, Section
from tests.outputs.helpers import (
    AQUEOUS,
    AQUEOUS_LINES,
    DENSITY_LINES,
    FORTRAN_EXPONENT,
    FRACTION_LINES,
    OXYGEN,
    OXYGEN_LINES,
    PRINTED_FIELDS,
    TRAILING_LINES,
    UNDEFINED_OXYGEN_LINES,
    VOLUME_LINES,
    VOLUMETRIC,
    assert_ph_extras_match,
    assert_redox_properties_list_match,
    expected_redox_properties,
    ph_section,
    read_ph_table,
)
from tests.outputs.test_eq6 import OUTPUTS, step_lines

if TYPE_CHECKING:
    from eq36.outputs.models import AqueousProperties


def eq6_ph_section(
    *,
    redox: bool = True,
    pch: float | None = 8.1238,
    oxygen: list[str] = OXYGEN_LINES,
    aqueous: list[str] = AQUEOUS_LINES,
    density: bool = True,
) -> Section[Eq6Data]:
    """
    Build an EQ6 pH section, starting at index 100.

    The section is the pH table of EQ3, with a pHCl of 8.6615, followed by the oxygen fugacity and aqueous properties.

    @param redox   Whether redox is defined, which selects the header and the columns of the table
    @param pch     The pcH, or `None` if the density is unknown and so it is not printed
    @param oxygen  The lines of the oxygen fugacity
    @param aqueous The lines of the aqueous properties that are always written
    @param density Whether the density is known, so that the volumetric properties are written

    @return The section
    """
    ph = ph_section(redox=redox, pch=pch)
    volume = VOLUME_LINES if density else []
    tds = DENSITY_LINES if density else []
    lines = [*ph.lines[:-1], *oxygen, *aqueous, *volume, *FRACTION_LINES, *tds, *TRAILING_LINES]
    header: Header[Eq6Data] = Header(pattern=ph.header_text)
    return Section(header, 100, lines, header_text=ph.header_text, filename=None)


def expected_aqueous(*, density: bool) -> AqueousProperties:
    """
    Build the aqueous properties of a section built by `eq6_ph_section`.

    @param density Whether the density is known

    @return The aqueous properties
    """
    return msgspec.structs.replace(AQUEOUS, volumetric_properties=VOLUMETRIC if density else None)


@pytest.mark.parametrize("density", [True, False], ids=["density", "no-density"])
@pytest.mark.parametrize("redox", [True, False], ids=["redox", "no-redox"])
def test_read_eq6_ph(redox: bool, density: bool) -> None:
    """
    Ensure that `read_eq6_ph` reads the pH table, pcH, pHCl, oxygen fugacity and aqueous properties.

    The volumetric properties, like the pcH, are only printed if the density is known.

    @param redox   Whether redox is defined
    @param density Whether the density is known
    """
    pch = 8.1238 if density else None
    output = read_eq6_ph(eq6_ph_section(redox=redox, pch=pch, density=density))
    assert_redox_properties_list_match(
        output["redox_properties"], expected_redox_properties(redox=redox, model_scale=False)
    )
    assert_ph_extras_match({"pch": output["pch"], "phcl": output["phcl"]}, {"pch": pch, "phcl": 8.6615})
    assert output["oxygen_fugacity"] == OXYGEN
    assert output["aqueous_properties"] == expected_aqueous(density=density)


def test_read_eq6_ph_without_oxygen_fugacity() -> None:
    """Ensure that `read_eq6_ph` reads the aqueous properties if the oxygen fugacity is not defined."""
    output = read_eq6_ph(eq6_ph_section(oxygen=UNDEFINED_OXYGEN_LINES))
    assert output["oxygen_fugacity"] is None
    assert output["aqueous_properties"] == expected_aqueous(density=True)


def test_read_eq6_ph_rejects_missing_table() -> None:
    """Ensure that `read_eq6_ph` raises a `ParserError`, located at the section's header, without a pH table."""
    section = eq6_ph_section()
    lines = [line for line in section.lines if not line.strip().endswith("Ah, kcal")]
    with pytest.raises(ParserError, match=re.escape("no redox properties found at line 101")):
        _ = read_eq6_ph(Section(section.header, 100, lines, header_text=section.header_text, filename=None))


def test_read_eq6_ph_rejects_missing_aqueous_properties() -> None:
    """
    Ensure that `read_eq6_ph` raises a `ParserError`, located after the pcH and pHCl, without the aqueous properties.

    Neither the oxygen fugacity nor the aqueous properties are printed.
    """
    section = eq6_ph_section(oxygen=[], aqueous=[], density=False)
    lines = [line for line in section.lines if line not in FRACTION_LINES or not line.strip()]
    end = next(i for i, line in enumerate(lines) if "single ion activities" in line)
    message = f"no aqueous properties found at line {100 + end + 1}"
    with pytest.raises(ParserError, match=re.escape(message)):
        _ = read_eq6_ph(Section(section.header, 100, lines, header_text=section.header_text, filename=None))


@pytest.mark.parametrize(
    ("line", "missing"),
    [(AQUEOUS_LINES[1], "activity_water"), (AQUEOUS_LINES[-1], "solution_mass")],
    ids=["first", "last"],
)
def test_read_eq6_ph_rejects_missing_aqueous_property(line: str, missing: str) -> None:
    """
    Ensure that `read_eq6_ph` raises a `ParserError`, located after the oxygen fugacity, without an aqueous property.

    @param line    The line of the aqueous property that is removed
    @param missing The key of the missing property
    """
    section = eq6_ph_section(aqueous=[entry for entry in AQUEOUS_LINES if entry != line])
    end = next(i for i, entry in enumerate(section.lines) if "Log oxygen fugacity" in entry) + 1
    message = f"failed to find aqueous properties: {[missing]!r} at line {100 + end + 1}"
    with pytest.raises(ParserError, match=re.escape(message)):
        _ = read_eq6_ph(section)


def test_read_eq6_ph_rejects_partial_volumetric_properties() -> None:
    """Ensure that `read_eq6_ph` raises a `ParserError` if only some of the volumetric properties are printed."""
    section = eq6_ph_section()
    lines = [line for line in section.lines if line not in VOLUME_LINES[1:]]
    end = next(i for i, entry in enumerate(lines) if "Log oxygen fugacity" in entry) + 1
    message = f"failed to find aqueous volumetric properties: ['volume'] at line {100 + end + 1}"
    with pytest.raises(ParserError, match=re.escape(message)):
        _ = read_eq6_ph(Section(section.header, 100, lines, header_text=section.header_text, filename=None))


def test_read_eq6_ph_rejects_incomplete_oxygen_fugacity() -> None:
    """Ensure that `read_eq6_ph` raises a `ParserError`, at its line, if the oxygen fugacity lacks its logarithm."""
    section = eq6_ph_section(oxygen=OXYGEN_LINES[:-1])
    start = next(i for i, line in enumerate(section.lines) if "Oxygen fugacity=" in line)
    message = f"failed to find oxygen properties: ['log_fo2'] at line {100 + start + 1}"
    with pytest.raises(ParserError, match=re.escape(message)):
        _ = read_eq6_ph(section)


def read_aqueous_properties_table(lines: list[str]) -> dict[str, float]:
    """
    Read the oxygen fugacity and aqueous properties of a step of an EQ6 output independently of the parser.

    @param lines The lines of the step

    @return The values, by field name
    """
    start = next(i for i, line in enumerate(lines) if "on various pH scales ---" in line)
    stop = next((i for i in range(start + 1, len(lines)) if "---" in lines[i]), len(lines))
    values: dict[str, float] = {}
    for line in lines[start:stop]:
        name, sep, rest = line.partition("=")
        if not sep:
            continue
        value, *unit = rest.split()
        key = (name.strip(), unit[0] if unit else None)
        if key in PRINTED_FIELDS:
            values[PRINTED_FIELDS[key]] = float(FORTRAN_EXPONENT.sub(r"E\1", value))
    return values


@pytest.mark.parametrize("output", OUTPUTS)
def test_parse_eq6_reads_ph(output: str) -> None:
    """
    Ensure that `parse_eq6` reads the pH table, pcH, pHCl, oxygen fugacity and aqueous properties of each step.

    A step that does not print its pH, e.g. a flow-through print after a discontinuity, has none of them.

    @param output The path of the output file, relative to `DATA_DIR`
    """
    for step, lines in step_lines(output):
        if not any("on various pH scales ---" in line for line in lines):
            assert step.redox_properties is None
            assert step.pch is None
            assert step.phcl is None
            assert step.oxygen_fugacity is None
            assert step.aqueous_properties is None
            continue
        properties, extra = read_ph_table(lines)
        assert step.redox_properties is not None
        assert_redox_properties_list_match(step.redox_properties, properties)
        assert_ph_extras_match(
            {"pch": step.pch, "phcl": step.phcl}, {"pch": extra.get("pcH"), "phcl": extra.get("pHCl")}
        )
        got: dict[str, float] = {}
        aqueous = step.aqueous_properties
        assert aqueous is not None
        for source in (step.oxygen_fugacity, aqueous, aqueous.volumetric_properties):
            if source is not None:
                got |= {
                    name: value
                    for name, value in msgspec.structs.asdict(source).items()
                    if name != "volumetric_properties"
                }
        assert got == {
            key: pytest.approx(value, rel=1e-12) for key, value in read_aqueous_properties_table(lines).items()
        }
