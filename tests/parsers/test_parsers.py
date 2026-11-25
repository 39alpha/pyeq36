"""Test the section-based parsing machinery, `eq36.parsers.parsers`."""

from __future__ import annotations

import io
import re
import string
from pathlib import Path
from typing import TYPE_CHECKING, Literal

import numpy as np
import pytest
from hypothesis import given
from hypothesis import strategies as st

from eq36.parsers.exceptions import ParserError
from eq36.parsers.parsers import (
    Eq3Output,
    Header,
    Section,
    parse,
    read_basic_property,
    read_basic_table,
    read_key_value,
    read_key_value_unit,
    read_log_property,
    split_sections,
)

if TYPE_CHECKING:
    from collections.abc import Callable

SEPARATOR = " - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - -\n"

## Lines that are neither headers nor separators.
FILLER = st.text(alphabet=string.ascii_letters + string.digits + " .=()", max_size=40).map(lambda s: s + "\n")

## Fortran-style formats in which EQ3/6 writes floating-point values.
FLOAT_FORMATS = ["{:.5E}", "{:.6g}", "{:.4f}"]


def header_line(text: str) -> str:
    """
    Format a section header as EQ3/6 writes it.

    @param text The text of the header

    @return The header line
    """
    return f"           --- {text} ---\n"


def headers(*names: str, containers: tuple[str, ...] = ()) -> list[Header]:
    """
    Build a header list, with the `_prolog_` and `_epilog_` headers, for the given section names.

    @param names      The names of the sections, in order
    @param containers The names of the sections that may contain unknown subheaders

    @return The headers
    """
    return [
        Header(pattern="_prolog_", required=False),
        *(Header(pattern=name, is_container=name in containers) for name in names),
        Header(pattern="_epilog_", required=False),
    ]


def document(*sections: tuple[str | None, list[str]], epilog: tuple[str, ...] = (" Normal exit\n",)) -> list[str]:
    """
    Build the lines of an output file from its sections, ending with a separator and an epilog.

    @param sections The `(header, body)` of each section; the header of the prolog is `None`
    @param epilog   The lines that follow the closing separator

    @return The lines of the file
    """
    lines: list[str] = []
    for header, body in sections:
        if header is not None:
            lines.append(header_line(header))
        lines.extend(body)
    return [*lines, SEPARATOR, *epilog]


@pytest.mark.parametrize(
    ("line", "key", "value"),
    [
        ("Activity of water= 0.98698", "Activity of water", 0.98698),
        ("              Log activity of water= -5.69361E-03\n", "Log activity of water", -5.69361e-3),
        ("Charge imbalance=   -1.2345678901E-08", "Charge imbalance", -1.2345678901e-8),
        ("x= 3.90882-146", "x", 3.90882e-146),
    ],
)
def test_read_key_value(line: str, key: str, value: float) -> None:
    """
    Ensure that `read_key_value` splits a line into a key and a floating-point value.

    @param line  The line to read
    @param key   The expected key
    @param value The expected value
    """
    read_key, read_value = read_key_value(line)
    assert read_key == key
    assert isinstance(read_value, np.float64)
    assert read_value == pytest.approx(value, rel=1e-12)


@pytest.mark.parametrize("line", ["Activity of water 0.98698", "a= 1= 2"])
def test_read_key_value_rejects_lines_without_one_equals_sign(line: str) -> None:
    """
    Ensure that `read_key_value` raises a `ValueError` unless the line has exactly one `=`.

    @param line The line to read
    """
    with pytest.raises(ValueError, match="values to unpack"):
        _ = read_key_value(line)


@given(
    st.text(alphabet=string.ascii_letters + " ()", min_size=1, max_size=30).map(str.strip).filter(bool),
    st.floats(allow_nan=False, allow_infinity=False, width=32),
    st.sampled_from(FLOAT_FORMATS),
    st.integers(min_value=0, max_value=30),
)
def test_read_key_value_round_trips(key: str, value: float, fmt: str, indent: int) -> None:
    """
    Ensure that `read_key_value` recovers the key and value from which a line was formatted.

    @param key    The key
    @param value  The value
    @param fmt    The format of the value
    @param indent The number of spaces before the key
    """
    text = fmt.format(value)
    read_key, read_value = read_key_value(f"{' ' * indent}{key}= {text}\n")
    assert read_key == key
    assert read_value == pytest.approx(float(text), rel=1e-12)


@pytest.mark.parametrize(
    ("line", "key", "value", "unit"),
    [
        ("Oxygen fugacity= 2.60827E-37 bars", "Oxygen fugacity", 2.60827e-37, "bars"),
        ("   Pressure=   300.00     bars (data file reference curve value)\n", "Pressure", 300.0, "bars"),
        ("Solvent fraction= 0.93046 kg.H2O/kg.sol", "Solvent fraction", 0.93046, "kg.H2O/kg.sol"),
    ],
)
def test_read_key_value_unit(line: str, key: str, value: float, unit: str) -> None:
    """
    Ensure that `read_key_value_unit` splits a line into a key, a value and a unit, ignoring trailing text.

    @param line  The line to read
    @param key   The expected key
    @param value The expected value
    @param unit  The expected unit
    """
    read_key, read_value, read_unit = read_key_value_unit(line)
    assert read_key == key
    assert read_value == pytest.approx(value, rel=1e-12)
    assert read_unit == unit


def test_read_key_value_unit_rejects_missing_unit() -> None:
    """Ensure that `read_key_value_unit` raises a `ValueError` if the value has no unit."""
    with pytest.raises(ValueError, match="values to unpack"):
        _ = read_key_value_unit("Pressure= 300.00")


@pytest.mark.parametrize(
    ("line", "name", "units", "value"),
    [
        ("  Activity of water= 0.98698\n", "Activity of water", None, 0.98698),
        ("Activity of water= 0.98698", "Activity of water", [], 0.98698),
        ("Temperature= 25.50 C", "Temperature", ["c"], 25.5),
        ("Ionic strength (I)= 1.2E-01 molal", "Ionic strength (I)", ["molal"], 0.12),
        ("Solvent mass= 1000.0 g", "Solvent mass", ["grams", "gram", "g"], 1000.0),
    ],
)
def test_read_basic_property(line: str, name: str, units: list[str] | None, value: float) -> None:
    """
    Ensure that `read_basic_property` reads the value of a named property, checking its unit case-insensitively.

    @param line  The line to read
    @param name  The name of the property
    @param units The accepted units, in lower case, or `None` for a property without a unit
    @param value The expected value
    """
    assert read_basic_property(line, name, units=units) == pytest.approx(value, rel=1e-12)


@pytest.mark.parametrize(
    ("line", "name", "units", "message"),
    [
        ("Activity of water= 0.98698", "Mole fraction of water", None, "expected Mole fraction of water entry"),
        ("Activity of water 0.98698", "Activity of water", None, "expected Activity of water entry"),
        ("Temperature= 25.50 K", "Temperature", ["c"], "expected Temperature in c"),
        ("Solvent mass= 1.0 kg", "Solvent mass", ["grams", "g"], "expected Solvent mass in grams"),
    ],
)
def test_read_basic_property_rejects_mismatches(line: str, name: str, units: list[str] | None, message: str) -> None:
    """
    Ensure that `read_basic_property` raises a `ParserError` if the name or the unit does not match.

    @param line    The line to read
    @param name    The name of the property
    @param units   The accepted units
    @param message The expected error message
    """
    with pytest.raises(ParserError, match=re.escape(message)):
        _ = read_basic_property(line, name, units=units)


TABLE = [
    " H+                        1.00000E-03  2.00000E-03\n",
    " Fe+++                     2.58304E+03  3.90882-146\n",
    "\n",
    " ignored                   1.0  2.0\n",
]


def test_read_basic_table() -> None:
    """Ensure that `read_basic_table` reads named rows of floats up to the first blank line."""
    table = read_basic_table(TABLE, 0, "a", "b")
    assert list(table) == ["H+", "Fe+++"]
    assert table["H+"] == {"a": pytest.approx(1e-3), "b": pytest.approx(2e-3)}
    assert table["Fe+++"]["b"] == pytest.approx(3.90882e-146, rel=1e-12)


def test_read_basic_table_with_row_names() -> None:
    """Ensure that `read_basic_table` names the rows with `row_names`, in order, when they are given."""
    table = read_basic_table(TABLE, 0, "a", "b", row_names=["first", "second"])
    assert list(table) == ["first", "second"]
    assert table["second"]["a"] == pytest.approx(2.58304e3)


def test_read_basic_table_of_no_rows() -> None:
    """Ensure that `read_basic_table` returns an empty table if the first line is blank."""
    assert read_basic_table(["\n", *TABLE], 0, "a", "b") == {}


@pytest.mark.parametrize("lines", [[], ["\n"]], ids=["no-lines", "blank-line"])
def test_read_basic_table_rejects_missing_named_rows(lines: list[str]) -> None:
    """
    Ensure that `read_basic_table` raises a `ParserError` if the table has none of the named rows.

    @param lines The lines of the table
    """
    with pytest.raises(ParserError, match=re.escape("expected 1 rows, got 0")):
        _ = read_basic_table(lines, 0, "a", row_names=["first"])


@pytest.mark.parametrize(
    ("column_names", "row_names", "message"),
    [
        (("a",), None, "expected 1 columns, got 2 at line 11"),
        (("a", "b", "c"), None, "expected 3 columns, got 2 at line 11"),
        (("a", "b"), ["first"], "expected 1 rows, got more at line 12"),
        (("a", "b"), ["first", "second", "third"], "expected 3 rows, got 2 at line 11"),
    ],
)
def test_read_basic_table_rejects_mismatched_shapes(
    column_names: tuple[str, ...],
    row_names: list[str] | None,
    message: str,
) -> None:
    """
    Ensure that `read_basic_table` raises a `ParserError`, located by line, if the table has the wrong shape.

    Lines are reported from 1. An error in a row is located at that row, and a wrong number of rows at the first line of
    the table.

    @param column_names The names of the columns
    @param row_names    The names of the rows, or `None`
    @param message      The expected error message, for a table whose first line has index 10
    """
    with pytest.raises(ParserError, match=re.escape(message)):
        _ = read_basic_table(TABLE, 10, *column_names, row_names=row_names)


@given(
    st.dictionaries(
        st.text(alphabet=string.ascii_letters + string.digits + "+-()", min_size=1, max_size=24),
        st.lists(st.floats(allow_nan=False, allow_infinity=False, width=32), min_size=3, max_size=3),
        max_size=10,
    ),
    st.sampled_from(FLOAT_FORMATS),
)
def test_read_basic_table_round_trips(rows: dict[str, list[float]], fmt: str) -> None:
    """
    Ensure that `read_basic_table` recovers the rows from which a table was formatted.

    @param rows The values of each row, by name
    @param fmt  The format of the values
    """
    texts = {name: [fmt.format(v) for v in values] for name, values in rows.items()}
    lines = [f" {name:<24} {'  '.join(row)}\n" for name, row in texts.items()]
    table = read_basic_table([*lines, "\n"], 0, "a", "b", "c")
    assert list(table) == list(rows)
    for name, row in texts.items():
        assert [table[name][c] for c in "abc"] == pytest.approx([float(t) for t in row], rel=1e-12)


def test_read_log_property() -> None:
    """Ensure that `read_log_property` reads a property and its logarithm from consecutive lines."""
    lines = [
        "\n",
        "                    Oxygen fugacity= 2.60827E-37 bars\n",
        "                Log oxygen fugacity= -36.584\n",
    ]
    value, log_value = read_log_property(lines, 1, "Oxygen fugacity", units=["bars"])
    assert value == pytest.approx(2.60827e-37, rel=1e-12)
    assert log_value == pytest.approx(-36.584)


@pytest.mark.parametrize(
    ("lines", "name", "message"),
    [
        (["Activity of water= 0.98698", "Log activity of water= -5.7E-03"], "", "expected name to be a non-empty"),
        (["Activity of water= 0.98698", "Log mole fraction of water= -5.7E-03"], "Activity of water", "expected Log"),
        (["Mole fraction of water= 0.98", "Log mole fraction of water= -5.7E-03"], "Activity of water", "expected"),
    ],
)
def test_read_log_property_rejects_mismatches(lines: list[str], name: str, message: str) -> None:
    """
    Ensure that `read_log_property` raises a `ParserError` for an empty name or mismatched lines.

    @param lines   The lines to read
    @param name    The name of the property
    @param message The start of the expected error message
    """
    with pytest.raises(ParserError, match=re.escape(message)):
        _ = read_log_property(lines, 0, name)


@pytest.mark.parametrize(
    ("pattern", "text", "matches"),
    [
        ("Fugacities", "Fugacities", True),
        ("Fugacities", "Fugacities of gases", False),
        ("Mean Ionic Properties", "Stoichiometric Mean Ionic Properties", False),
        (
            ["The pH on various pH scales", "The pH, Eh, pe-, and Ah on various pH scales"],
            "The pH on various pH scales",
            True,
        ),
        (["The pH on various pH scales", "The pH, Eh, pe-, and Ah on various pH scales"], "The pH", False),
        (re.compile(r"Electrical Balancing on (\S+)"), "Electrical Balancing on SO4--", True),
        (re.compile(r"Electrical Balancing on (\S+)"), "Electrical Balance Totals", False),
        (re.compile(r"(Major )?Species by Contribution"), "Major Species by Contribution", True),
        (re.compile(r"(Major )?Species by Contribution"), "Species by Contribution", True),
        ([re.compile("A+"), re.compile("B+")], "BB", True),
    ],
)
def test_header_match(
    pattern: str | re.Pattern[str] | list[str] | list[re.Pattern[str]],
    text: str,
    matches: bool,
) -> None:
    """
    Ensure that `Header.match` matches strings exactly, and regular expressions from the start of the text.

    @param pattern The pattern of the header
    @param text    The text of a header in the file
    @param matches Whether the header is expected to match
    """
    assert Header(pattern=pattern).match(text) is matches


@pytest.mark.parametrize(
    ("pattern", "key"),
    [
        ("Fugacities", "Fugacities"),
        (
            ["The pH, Eh, pe-, and Ah on various pH scales", "The pH on various pH scales"],
            "The pH, Eh, pe-, and Ah on various pH scales",
        ),
        (re.compile(r"Electrical Balancing on (\S+)"), r"Electrical Balancing on (\S+)"),
    ],
)
def test_header_key(pattern: str | re.Pattern[str] | list[str], key: str) -> None:
    """
    Ensure that `Header.key` is the header's first pattern, or the source of a regular expression.

    @param pattern The pattern of the header
    @param key     The expected key
    """
    assert Header(pattern=pattern).key == key


def test_section_parse_without_handler() -> None:
    """Ensure that `Section.parse` returns `None` if the header has no handler."""
    assert Section(Header(pattern="A"), 0, ["--- A ---\n"]).parse() is None


def test_section_parse_calls_handler() -> None:
    """Ensure that `Section.parse` returns the result of calling the header's handler on the section."""
    seen: list[Section] = []

    def handler(section: Section) -> Eq3Output:
        seen.append(section)
        return {"temperature": np.float64(25.0)}

    section = Section(Header(pattern="A", handler=handler), 3, ["--- A ---\n"])
    assert section.parse() == {"temperature": 25.0}
    assert seen == [section]


def section_summary(sections: list[Section]) -> list[tuple[str, int, int]]:
    """
    Summarize sections by their key, start and number of lines.

    @param sections The sections

    @return The `(key, start, length)` of each section
    """
    return [(s.header.key, s.start, len(s.lines)) for s in sections]


def test_split_sections() -> None:
    """Ensure that `split_sections` splits a file at known headers and its closing separator."""
    lines = document(
        (None, ["title\n", "\n"]),
        ("A", ["a\n"]),
        ("B", ["b\n", "b\n"]),
        epilog=("\n", " Normal exit\n"),
    )
    sections = split_sections(lines, headers("A", "B"))
    assert section_summary(sections) == [("_prolog_", 0, 2), ("A", 2, 2), ("B", 4, 3), ("_epilog_", 7, 3)]
    assert sections[-1].lines[0] == SEPARATOR
    assert [line for s in sections for line in s.lines] == lines


def test_split_sections_skips_absent_headers() -> None:
    """Ensure that `split_sections` allows known headers to be absent."""
    lines = document((None, []), ("A", []), ("C", []))
    assert [s.header.key for s in split_sections(lines, headers("A", "B", "C"))] == ["_prolog_", "A", "C", "_epilog_"]


def test_split_sections_matches_headers_without_spaces() -> None:
    """Ensure that `split_sections` recognizes headers without spaces inside the dashes."""
    lines = ["--- A---\n", "a\n", SEPARATOR, " Normal exit\n"]
    assert [s.header.key for s in split_sections(lines, headers("A"))] == ["_prolog_", "A", "_epilog_"]


def test_split_sections_absorbs_subheaders_of_containers() -> None:
    """Ensure that `split_sections` keeps unknown headers inside a container section."""
    lines = document((None, []), ("A", ["a\n"]), ("biotite-ss", ["x\n"]), ("garnet-ss", ["y\n"]), ("B", []))
    sections = split_sections(lines, headers("A", "B", containers=("A",)))
    assert section_summary(sections)[:3] == [("_prolog_", 0, 0), ("A", 0, 6), ("B", 6, 1)]


def test_split_sections_splits_epilog_at_last_separator() -> None:
    """Ensure that `split_sections` starts the epilog at the last separator in the final section."""
    lines = document((None, []), ("A", ["a\n", SEPARATOR, "subtotal\n"]))
    sections = split_sections(lines, headers("A"))
    assert section_summary(sections) == [("_prolog_", 0, 0), ("A", 0, 4), ("_epilog_", 4, 2)]


@pytest.mark.parametrize(
    ("lines", "message"),
    [
        (document((None, []), ("X", [])), "unexpected header 'X' at line 1"),
        (document((None, []), ("A", []), ("X", [])), "unexpected header 'X' at line 2"),
        (document((None, []), ("B", []), ("A", [])), "unexpected header 'A' at line 2"),
        (document((None, []), ("A", []), ("A", [])), "unexpected header 'A' at line 2"),
    ],
    ids=["unknown-in-prolog", "unknown-in-section", "out-of-order", "repeated"],
)
def test_split_sections_rejects_unexpected_headers(lines: list[str], message: str) -> None:
    """
    Ensure that `split_sections` raises a `ParserError` for unknown, out-of-order or repeated headers.

    @param lines   The lines of the file
    @param message The expected error message
    """
    with pytest.raises(ParserError, match=re.escape(message)):
        _ = split_sections(lines, headers("A", "B"))


@pytest.mark.parametrize(
    ("lines", "message"),
    [
        ([], 'the final section must be an "_epilog_", found "_prolog_"'),
        ([header_line("A"), "a\n", " Normal exit\n"], 'the final section must be an "_epilog_", found "A"'),
    ],
    ids=["empty", "no-separator"],
)
def test_split_sections_requires_epilog(lines: list[str], message: str) -> None:
    """
    Ensure that `split_sections` raises a `ParserError` if the file has no closing separator.

    @param lines   The lines of the file
    @param message The expected error message
    """
    with pytest.raises(ParserError, match=re.escape(message)):
        _ = split_sections(lines, headers("A"))


@pytest.mark.parametrize(
    ("header_list", "message"),
    [
        ([], "headers must have a _prolog_ and _epilog_"),
        (headers("A")[1:], 'the first header of the headers list must be a "_prolog_"'),
        (headers("A")[:-1], 'the last header of the headers list must be an "_epilog_"'),
    ],
    ids=["empty", "no-prolog", "no-epilog"],
)
def test_split_sections_requires_prolog_and_epilog_headers(header_list: list[Header], message: str) -> None:
    """
    Ensure that `split_sections` raises a `ParserError` unless the headers run from `_prolog_` to `_epilog_`.

    @param header_list The headers
    @param message     The expected error message
    """
    with pytest.raises(ParserError, match=re.escape(message)):
        _ = split_sections(document((None, [])), header_list)


NAMES = ["A", "B", "C", "D", "E"]


@st.composite
def documents(draw: st.DrawFn) -> tuple[list[str], list[str], list[int]]:
    """
    Generate an output file from a random subset of the sections `NAMES`, with containers holding subheaders.

    `B` and `D` are containers.

    @param draw The Hypothesis draw function

    @return The lines of the file, the names of its sections, and the line at which each section starts
    """
    names = [name for name in NAMES if draw(st.booleans())]
    lines = draw(st.lists(FILLER, max_size=5))
    starts = [0]
    for name in names:
        starts.append(len(lines))
        lines.append(header_line(name))
        lines.extend(draw(st.lists(FILLER, max_size=5)))
        if name in {"B", "D"}:
            for subheader in draw(st.lists(st.sampled_from(["biotite-ss", "Exchanger 1", "Site A"]), max_size=3)):
                lines.append(header_line(subheader))
                lines.extend(draw(st.lists(FILLER, max_size=3)))
    starts.append(len(lines))
    lines.append(SEPARATOR)
    lines.extend(draw(st.lists(FILLER, max_size=5)))
    return lines, ["_prolog_", *names, "_epilog_"], starts


@given(documents())
def test_split_sections_partitions_file(case: tuple[list[str], list[str], list[int]]) -> None:
    """
    Ensure that `split_sections` partitions a file into consecutive sections, one per header in the file.

    @param case The lines of the file, the names of its sections, and the line at which each section starts
    """
    lines, names, starts = case
    sections = split_sections(lines, headers(*NAMES, containers=("B", "D")))
    assert [s.header.key for s in sections] == names
    assert [s.start for s in sections] == starts
    assert [line for s in sections for line in s.lines] == lines
    for section in sections[1:-1]:
        assert section.lines[0] == header_line(section.header.key)


def handler_returning(output: Eq3Output) -> Callable[[Section], Eq3Output]:
    """
    Build a handler that returns a fixed output.

    @param output The output

    @return The handler
    """
    return lambda _: output


def handler_raising(error: Exception) -> Callable[[Section], Eq3Output]:
    """
    Build a handler that raises an error.

    @param error The error to raise

    @return The handler
    """

    def handler(_: Section) -> Eq3Output:
        raise error

    return handler


def parse_headers(a: Callable[[Section], Eq3Output] | None = None) -> list[Header]:
    """
    Build headers for the file `LINES`, with handlers for the prolog and `B`, and optionally for `A`.

    @param a The handler for section `A`

    @return The headers
    """
    return [
        Header(pattern="_prolog_", handler=handler_returning({"temperature": np.float64(25.0)})),
        Header(pattern="A", handler=a),
        Header(pattern="B", handler=handler_returning({"pressure": np.float64(1.0)})),
        Header(pattern="C", handler=handler_returning({})),
        Header(pattern="_epilog_"),
    ]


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


@pytest.mark.parametrize("kind", ["lines", "stream", "str", "path"])
def test_parse_merges_handler_outputs(tmp_path: Path, kind: SourceKind) -> None:
    """
    Ensure that `parse` reads a file from any source and merges the outputs of the sections' handlers.

    @param tmp_path The pytest temporary directory
    @param kind     The kind of source
    """
    output = parse(source(kind, tmp_path / "problem.3o"), parse_headers(), Eq3Output)
    assert output == {"temperature": 25.0, "pressure": 1.0}


def test_parse_rejects_missing_file(tmp_path: Path) -> None:
    """
    Ensure that `parse` raises a `ParserError`, caused by a `FileNotFoundError`, if the file does not exist.

    @param tmp_path The pytest temporary directory
    """
    with pytest.raises(ParserError, match="failed to open") as info:
        _ = parse(tmp_path / "missing.3o", parse_headers(), Eq3Output)
    assert isinstance(info.value.__cause__, FileNotFoundError)


@pytest.mark.parametrize(
    "error", [IndexError("list index out of range"), ValueError("bad value")], ids=["index", "value"]
)
@pytest.mark.parametrize(
    ("kind", "filename", "expected"),
    [
        ("lines", None, None),
        ("lines", "given.3o", "given.3o"),
        ("lines", Path("given.3o"), "given.3o"),
        ("path", None, "PATH"),
        ("str", "given.3o", "given.3o"),
    ],
    ids=["no-filename", "str-filename", "path-filename", "from-path", "explicit-over-path"],
)
def test_parse_locates_handler_errors(
    tmp_path: Path,
    error: Exception,
    kind: SourceKind,
    filename: str | Path | None,
    expected: str | None,
) -> None:
    """
    Ensure that `parse` wraps an `IndexError` or `ValueError` from a handler in a `ParserError` with its location.

    The location is the line of the section's header, numbered from 1, and the file name, which defaults to the path of
    the file.

    @param tmp_path The pytest temporary directory
    @param error    The error raised by the handler
    @param kind     The kind of source
    @param filename The file name passed to `parse`
    @param expected The expected file name of the error, with `"PATH"` standing for the path of the file
    """
    path = tmp_path / "problem.3o"
    with pytest.raises(ParserError, match="failed to parse section A") as info:
        _ = parse(source(kind, path), parse_headers(a=handler_raising(error)), Eq3Output, filename=filename)
    assert info.value.linenum == LINES.index(header_line("A")) + 1
    assert info.value.filename == (str(path) if expected == "PATH" else expected)
    assert info.value.__cause__ is error


def test_parse_propagates_parser_errors() -> None:
    """Ensure that `parse` lets a `ParserError` from a handler propagate unchanged."""
    error = ParserError("expected Temperature entry")
    with pytest.raises(ParserError) as info:
        _ = parse(LINES, parse_headers(a=handler_raising(error)), Eq3Output, filename="given.3o")
    assert info.value is error
