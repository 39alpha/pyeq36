"""Test the fugacities handler of the section-based EQ3 output parser, `eq36.parsers.parsers`."""

from __future__ import annotations

import re
from typing import cast

import numpy as np
import pytest

from eq36.parsers.exceptions import ParserError
from eq36.parsers.parsers import Gas, Header, Section, parse_eq3, read_fugacities
from tests.parsers.test_parsers_eq3 import DATA_DIR, MULTIPLE_PROBLEMS, header_text, outputs, read_lines

## The header of the fugacities
FUGACITIES_HEADER = "Fugacities"

## The column header of the fugacities, as `prtfug` writes it (format 1000)
COLUMN_LINES = [
    "\n",
    "     Gas                     Log Fugacity    Fugacity\n",
    "\n",
]

## Rows of the fugacities, as `prtfug` writes them (format 1020), in order of decreasing fugacity, with a positive log
## fugacity, three-digit exponents and an overflowed log fugacity
ROW_LINES = [
    "   O2(g)                         0.30103    2.00000E+00\n",
    "   H2O(g)                       -1.57815    2.64150E-02\n",
    "   SO2(g)                      -21.69052    2.03929E-22\n",
    "   Mg(g)                      -122.60084    2.50703-123\n",
    "   Ca(g)                      -146.10789    7.80028-147\n",
    "   Fe(g)                      **********    0.00000E+00\n",
]

## The gases in `ROW_LINES`
GASES = [
    Gas(name="O2(g)", fugacity=np.float64(2.0), log_fugacity=np.float64(0.30103)),
    Gas(name="H2O(g)", fugacity=np.float64(2.64150e-02), log_fugacity=np.float64(-1.57815)),
    Gas(name="SO2(g)", fugacity=np.float64(2.03929e-22), log_fugacity=np.float64(-21.69052)),
    Gas(name="Mg(g)", fugacity=np.float64(2.50703e-123), log_fugacity=np.float64(-122.60084)),
    Gas(name="Ca(g)", fugacity=np.float64(7.80028e-147), log_fugacity=np.float64(-146.10789)),
    Gas(name="Fe(g)", fugacity=np.float64(0.0), log_fugacity=np.float64(np.nan)),
]

## The row that `prtfug` writes if no gas is listed (format 1030)
NONE_LINE = "   None\n"

## The lines that follow the table to the end of the section (format 1040, then the leading blank line of the closing
## separator)
TRAILING_LINES = ["\n", "\n"]


def fugacities_section(*lines: str) -> Section:
    """
    Build a fugacities section, starting at index 100.

    @param lines The lines of the section after its header

    @return The section
    """
    return Section(
        Header(pattern=FUGACITIES_HEADER), 100, [header_text(FUGACITIES_HEADER), *lines], header_text=FUGACITIES_HEADER
    )


def assert_gases_match(gases: list[Gas], expected: list[Gas]) -> None:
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
            assert isinstance(value, np.float64), (gas.name, field)
            assert value == pytest.approx(getattr(expected_gas, field), rel=1e-12, nan_ok=True), (gas.name, field)


@pytest.mark.parametrize("trailing", [TRAILING_LINES, []], ids=["with-trailing-lines", "at-section-end"])
def test_read_fugacities(trailing: list[str]) -> None:
    """
    Ensure that `read_fugacities` reads each gas, in the order printed, however the section ends.

    Values may have three-digit exponents, and an overflowed value is read as NaN.

    @param trailing The lines that follow the table
    """
    output = read_fugacities(fugacities_section(*COLUMN_LINES, *ROW_LINES, *trailing))
    assert list(output) == ["gases"]
    assert_gases_match(cast("list[Gas]", output.get("gases")), GASES)


@pytest.mark.parametrize("trailing", [TRAILING_LINES, []], ids=["with-trailing-lines", "at-section-end"])
def test_read_fugacities_of_none(trailing: list[str]) -> None:
    """
    Ensure that `read_fugacities` reads no gases if the table is `None`.

    @param trailing The lines that follow the table
    """
    assert read_fugacities(fugacities_section(*COLUMN_LINES, NONE_LINE, *trailing)) == {"gases": []}


def test_read_fugacities_keeps_names_with_spaces() -> None:
    """Ensure that `read_fugacities` keeps the whole name of a gas whose name contains spaces."""
    line = f"   {'Gas with spaces(g)':<24}   {-3.44761:10.5f}    3.56770E-04\n"
    output = read_fugacities(fugacities_section(*COLUMN_LINES, line, *TRAILING_LINES))
    expected = Gas(name="Gas with spaces(g)", fugacity=np.float64(3.56770e-04), log_fugacity=np.float64(-3.44761))
    assert_gases_match(cast("list[Gas]", output.get("gases")), [expected])


@pytest.mark.parametrize(
    "lines",
    [[], COLUMN_LINES[:2], COLUMN_LINES, [*COLUMN_LINES, "\n", "\n"]],
    ids=["header-only", "ends-at-column-header", "column-header-only", "blank-lines-only"],
)
def test_read_fugacities_without_table(lines: list[str]) -> None:
    """
    Ensure that `read_fugacities` raises a `ParserError` at the section's header if there are no rows.

    This includes a section that ends at, or in blank lines after, the column header.

    @param lines The lines of the section after its header
    """
    with pytest.raises(ParserError, match=re.escape("no table entries found at line 101")):
        _ = read_fugacities(fugacities_section(*lines))


@pytest.mark.parametrize("blanks", [0, 1, 3], ids=["no-blank-line", "one-blank-line", "three-blank-lines"])
def test_read_fugacities_skips_blank_lines_after_column_header(blanks: int) -> None:
    """
    Ensure that `read_fugacities` reads every row, or `None`, whatever the number of blank lines after the header.

    @param blanks The number of blank lines between the column header and the first row
    """
    head = [*COLUMN_LINES[:2], *["\n"] * blanks]
    output = read_fugacities(fugacities_section(*head, *ROW_LINES, *TRAILING_LINES))
    assert_gases_match(cast("list[Gas]", output.get("gases")), GASES)
    assert read_fugacities(fugacities_section(*head, NONE_LINE, *TRAILING_LINES)) == {"gases": []}


@pytest.mark.parametrize("row", range(len(ROW_LINES)))
def test_read_fugacities_rejects_short_row(row: int) -> None:
    """
    Ensure that `read_fugacities` raises a `ParserError` at the line of a row with too few values.

    @param row The index of the short row
    """
    lines = [*ROW_LINES]
    lines[row] = lines[row].rsplit(maxsplit=1)[0] + "\n"
    with pytest.raises(ParserError, match=re.escape(f"expected 2 columns, got 1 at line {105 + row}")):
        _ = read_fugacities(fugacities_section(*COLUMN_LINES, *lines, *TRAILING_LINES))


## A three-digit exponent written without the `E`, as `1pe12.5` writes it
FORTRAN_EXPONENT = re.compile(r"(?<=\d)([-+]\d{3})$")


def read_fugacities_table(lines: list[str]) -> list[Gas] | None:
    """
    Read the fugacities of an EQ3 output independently of the parser.

    An overflowed value is read as NaN.

    @param lines The lines of the output

    @return The gases, in the order printed, or `None` if the section is absent
    """
    header = header_text(FUGACITIES_HEADER).strip()
    start = next((i for i, line in enumerate(lines) if line.strip() == header), None)
    if start is None:
        return None
    gases: list[Gas] = []
    for line in lines[start + 4 :]:
        if not line.strip() or line.strip() == "None":
            break
        name, log_fugacity, fugacity = line.rsplit(maxsplit=2)
        log_value, value = (
            np.float64(np.nan) if "*" in field else np.float64(FORTRAN_EXPONENT.sub(r"E\1", field))
            for field in (log_fugacity, fugacity)
        )
        gases.append(Gas(name=name.strip(), fugacity=value, log_fugacity=log_value))
    return gases


@pytest.mark.parametrize("output", outputs((MULTIPLE_PROBLEMS, "multiple problems")))
def test_parse_eq3_reads_fugacities(output: str) -> None:
    """
    Ensure that `parse_eq3` reads the fugacities of an EQ3 output, and none if the section is absent.

    EQ3NR prints the fugacities only if `iopr(8) >= 0`.

    @param output The path of the output file, relative to `DATA_DIR`
    """
    parsed = cast("dict[str, object]", parse_eq3(DATA_DIR / output))
    expected = read_fugacities_table(read_lines(output))
    if expected is None:
        assert "gases" not in parsed
    else:
        assert_gases_match(cast("list[Gas]", parsed["gases"]), expected)
