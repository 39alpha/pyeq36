"""Test the pH handler of the section-based EQ3 output parser, `eq36.outputs.eq3`."""

from __future__ import annotations

import math
import re
from dataclasses import replace
from typing import TYPE_CHECKING, cast

import pytest

from eq36.outputs.common import read_ph
from eq36.outputs.eq3 import read_eq3_ph
from eq36.outputs.exceptions import ParserError
from tests.outputs.helpers import (
    assert_ph_extras_match,
    assert_redox_properties_list_match,
    expected_redox_properties,
    ph_section,
    problem_lines,
    read_lines,
    read_ph_table,
)
from tests.outputs.test_eq3 import SUCCESSFUL_OUTPUTS, parse_outputs

if TYPE_CHECKING:
    from eq36.outputs.models import RedoxProperties


@pytest.mark.parametrize("model_scale", [False, True], ids=["nbs-or-mesmer", "model-scale"])
@pytest.mark.parametrize("redox", [True, False], ids=["redox", "no-redox"])
def test_read_eq3_ph(redox: bool, model_scale: bool) -> None:
    """
    Ensure that `read_eq3_ph` reads the pH, and the Eh, pe- and Ah if redox is defined, on each scale printed.

    The NBS and Mesmer scales are always printed. The model's scale is printed first unless it is one of them. Without
    redox, the Eh, pe- and Ah are `None`.

    @param redox       Whether redox is defined
    @param model_scale Whether the row of the model's pH scale is printed
    """
    output = cast("dict[str, object]", read_eq3_ph(ph_section(redox=redox, model_scale=model_scale)))
    properties = cast("list[RedoxProperties]", output["redox_properties"])
    assert_redox_properties_list_match(properties, expected_redox_properties(redox=redox, model_scale=model_scale))


@pytest.mark.parametrize(
    ("pch", "phcl"),
    [(8.1238, 8.6615), (8.1238, None), (None, 8.6615), (None, None)],
    ids=["both", "phcl-undefined", "density-unknown", "neither"],
)
def test_read_eq3_ph_reads_pch_and_phcl(pch: float | None, phcl: float | None) -> None:
    """
    Ensure that `read_eq3_ph` reads the pcH and pHCl after the table, and nothing after them.

    The pcH is only printed if the density is known, and the pHCl is replaced by a sentence if no Cl- is present. Both
    are always in the output, and are `None` if they are not printed. A `pcH=` line after the closing sentence is not
    read.

    @param pch  The pcH, or `None` if it is not printed
    @param phcl The pHCl, or `None` if it is undefined
    """
    output = cast("dict[str, object]", read_eq3_ph(ph_section(pch=pch, phcl=phcl)))
    assert_ph_extras_match(output, {"pch": pch, "phcl": phcl})


def test_read_eq3_ph_reads_undefined_nbs_row() -> None:
    """
    Ensure that `read_eq3_ph` reads an NBS row that `gpheh` could not compute, with redox defined, as undefined.

    Without Cl- in the model, `gpheh` sets the NBS pH, Eh, pe- and Ah to -99999. The pH, Eh and Ah overflow their
    fields and are read as NaN, and the pe- is printed as `-9.9999E+04` and read as `None`.
    """
    nbs_row = " NBS pH scale              ********   ********    -9.9999E+04  **********\n"
    section = ph_section(redox=True)
    lines = [nbs_row if line.startswith(" NBS pH scale") else line for line in section.lines]
    output = cast("dict[str, object]", read_eq3_ph(replace(section, lines=lines)))
    nbs, mesmer = cast("list[RedoxProperties]", output["redox_properties"])
    assert nbs.scale == "NBS pH scale"
    assert math.isnan(nbs.ph)
    assert nbs.Eh is not None
    assert math.isnan(nbs.Eh)
    assert nbs.pe is None
    assert nbs.Ah is not None
    assert math.isnan(nbs.Ah)
    assert_redox_properties_list_match([mesmer], expected_redox_properties(redox=True, model_scale=False)[1:])


def test_read_eq3_ph_reads_undefined_nbs_ph_without_redox() -> None:
    """
    Ensure that `read_eq3_ph` reads an NBS pH that `gpheh` could not compute, without redox, as NaN.

    Without Cl- in the model, `gpheh` sets the NBS pH to -99999., which fits its field when redox is not defined.
    """
    nbs_row = "      NBS pH scale               -99999.0000\n"
    section = ph_section(redox=False)
    lines = [nbs_row if line.startswith("      NBS pH scale") else line for line in section.lines]
    output = cast("dict[str, object]", read_eq3_ph(replace(section, lines=lines)))
    nbs, mesmer = cast("list[RedoxProperties]", output["redox_properties"])
    assert nbs.scale == "NBS pH scale"
    assert math.isnan(nbs.ph)
    assert (nbs.Eh, nbs.pe, nbs.Ah) == (None, None, None)
    assert_redox_properties_list_match([mesmer], expected_redox_properties(redox=False, model_scale=False)[1:])


def test_read_eq3_ph_rejects_empty_table() -> None:
    """
    Ensure that `read_eq3_ph` raises a `ParserError` if the table has no rows.

    The first line after the column header, here the `pcH=` line, is read as a row, and rejected at its line.
    """
    with pytest.raises(ParserError, match=re.escape("expected 4 columns, got 1 at line 107")):
        _ = read_eq3_ph(ph_section(rows=False))


@pytest.mark.parametrize(
    ("length", "message"),
    [(1, "no redox properties found"), (3, "no table entries found"), (4, "no table entries found")],
    ids=["header-only", "ends-at-column-header", "ends-after-column-header"],
)
def test_read_eq3_ph_rejects_truncated_section(length: int, message: str) -> None:
    """
    Ensure `read_eq3_ph` raises a `ParserError`, located at the section's header, if the section ends before the table.

    Without a column header, `read_eq3_ph` reports that there are no redox properties, and with one, that the table is
    empty.

    @param length  The number of lines of the section that are kept
    @param message The expected error message, without its location
    """
    section = ph_section()
    truncated = replace(section, lines=section.lines[:length])
    with pytest.raises(ParserError, match=re.escape(f"{message} at line 101")):
        _ = read_eq3_ph(truncated)


def test_read_eq3_ph_of_section_ending_after_first_row() -> None:
    """Ensure that `read_eq3_ph` reads the table of a section that ends right after its first row."""
    section = ph_section()
    truncated = replace(section, lines=section.lines[:5])
    output = cast("dict[str, object]", read_eq3_ph(truncated))
    assert [entry.scale for entry in cast("list[RedoxProperties]", output["redox_properties"])] == ["NBS pH scale"]


@pytest.mark.parametrize("output", SUCCESSFUL_OUTPUTS)
def test_parse_eq3_reads_ph(output: str) -> None:
    """
    Ensure that `parse_eq3` reads the pH table, pcH and pHCl of an EQ3 output, with `None` for those not printed.

    @param output The path of the output file, relative to `DATA_DIR`
    """
    for parsed, lines in zip(parse_outputs(output), problem_lines(read_lines(output)), strict=True):
        expected_properties, expected_extra = read_ph_table(lines)
        assert_redox_properties_list_match(parsed.redox_properties, expected_properties)
        assert_ph_extras_match(
            {"pch": parsed.pch, "phcl": parsed.phcl},
            {"pch": expected_extra.get("pcH"), "phcl": expected_extra.get("pHCl")},
        )


@pytest.mark.parametrize(
    ("pch", "phcl"),
    [(8.1238, 8.6615), (8.1238, None), (None, 8.6615), (None, None)],
    ids=["both", "phcl-undefined", "density-unknown", "neither"],
)
def test_read_ph_returns_end_of_ph(pch: float | None, phcl: float | None) -> None:
    """
    Ensure that `read_ph` returns the index of the first line after the pcH and pHCl, with what it reads.

    The first line after them is the sentence that replaces an undefined pHCl, or else the closing sentence.

    @param pch  The pcH, or `None` if it is not printed
    @param phcl The pHCl, or `None` if it is undefined
    """
    section = ph_section(pch=pch, phcl=phcl)
    end, properties, got_pch, got_phcl = read_ph(section)
    sentence = "The pHCl is undefined" if phcl is None else "The single ion activities"
    assert end == next(i for i, line in enumerate(section.lines) if sentence in line)
    assert_redox_properties_list_match(properties, expected_redox_properties(redox=True, model_scale=False))
    assert_ph_extras_match({"pch": got_pch, "phcl": got_phcl}, {"pch": pch, "phcl": phcl})
