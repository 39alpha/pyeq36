"""
Test the EQ6 bottom halves read from a PICKUP file, `eq36.outputs.pickup`.

`RawBottomHalf.from_pickup` reads a PICKUP file into one bottom half per problem. Each bottom half starts with the
comment written before it: `* Start of the bottom half of the input file` in menu format and `* Title of previous run`
in compact format. An EQ3NR PICKUP file (`.3p`) is usually a bottom half alone, but is a complete EQ6 input file if its
problem sets `iopt(19)`, as `calnacl.3p` does; an EQ6 PICKUP file (`.6p`) is always a complete EQ6 input file. In menu
format, the top half of each problem in a complete input file is dropped. Complete input files in compact format are not
supported.
"""

from __future__ import annotations

import re
from typing import TYPE_CHECKING

import msgspec
import pytest
from hypothesis import example, given
from hypothesis import strategies as st

from eq36.format import InputFormat
from eq36.outputs.exceptions import ParserError
from eq36.outputs.pickup import RawBottomHalf, _starts
from tests.outputs.helpers import DATA_DIR

if TYPE_CHECKING:
    from pathlib import Path

## The comment that starts each bottom half, by format
MARKERS = {
    InputFormat.MENU: "* Start of the bottom half of the input file",
    InputFormat.COMPACT: "* Title of previous run",
}

## The directory of each format's corpus
CORPORA = {
    InputFormat.MENU: DATA_DIR / "menu",
    InputFormat.COMPACT: DATA_DIR / "compact",
}

## The PICKUP files of each corpus that are a bottom half alone, with their format; `calnacl.3p` is a complete EQ6
## input file, as its problem sets `iopt(19)`
BOTTOM_HALF_PICKUPS = [
    pytest.param(path, fmt, id=f"{fmt.name.lower()}/{path.parent.name}/{path.name}")
    for fmt, corpus in CORPORA.items()
    for path in sorted(corpus.glob("eq3nr/*/*.3p"))
    if path.name != "calnacl.3p"
]


def complete_input_pickups(fmt: InputFormat) -> list[Path]:
    """
    List the PICKUP files of a corpus that are complete EQ6 input files: `calnacl.3p` and every `.6p` file.

    @param fmt The format of the corpus

    @return The paths of the files
    """
    corpus = CORPORA[fmt]
    return [corpus / "eq3nr" / "hmw" / "calnacl.3p", *sorted(corpus.glob("eq6/*/*.6p"))]


def pickup_id(path: Path) -> str:
    """
    Identify a PICKUP file of a corpus by its database directory and name.

    @param path The path of the file

    @return The identifier, such as `"cmp/crisqtz.6p"`
    """
    return f"{path.parent.name}/{path.name}"


## The start of the top half of a problem in a menu-format input file
MENU_TOP_HALF = "|------------------------------------------------------------------------------|\n| Main Title"


@given(
    text=st.text(alphabet="ab\n", max_size=40),
    needle=st.text(alphabet="ab", min_size=1, max_size=3),
)
@example(text="ab\nab", needle="ab")
@example(text="aab\nb\nab", needle="ab")
@example(text="\n\nab\n", needle="ab")
@example(text="abab\n", needle="ab")
def test_starts_finds_line_starts(text: str, needle: str) -> None:
    """
    Check that `_starts` finds exactly the lines that start with the needle, as a multiline regex would.

    Occurrences of the needle that do not start a line, including repeats within a line, are not reported.

    @param text   The text to search
    @param needle The string to look for at the start of each line
    """
    expected = [match.start() for match in re.finditer(f"^{re.escape(needle)}", text, flags=re.MULTILINE)]
    assert _starts(text, needle) == expected


def test_raw_bottom_half_fields() -> None:
    """Check that `RawBottomHalf` has exactly the required fields `text` and `format`, and stores what it is given."""
    fields = msgspec.structs.fields(RawBottomHalf)
    assert {field.name for field in fields} == {"text", "format"}
    assert all(field.required for field in fields)
    bottom_half = RawBottomHalf(text="text", format=InputFormat.MENU)
    assert (bottom_half.text, bottom_half.format) == ("text", InputFormat.MENU)


def test_raw_bottom_half_is_frozen_keyword_only_and_hashable() -> None:
    """Check that `RawBottomHalf` is frozen, keyword-only and hashable."""
    assert RawBottomHalf.__struct_config__.frozen
    with pytest.raises(TypeError):
        # pyrefly: ignore[unexpected-positional-argument]
        _ = RawBottomHalf("text", InputFormat.MENU)
    assert hash(RawBottomHalf(text="text", format=InputFormat.MENU)) == hash(
        RawBottomHalf(text="text", format=InputFormat.MENU)
    )


def test_raw_bottom_half_json_round_trip() -> None:
    """Check that a `RawBottomHalf` survives a round trip through JSON."""
    bottom_half = RawBottomHalf(text="* Title of previous run\nA title\n", format=InputFormat.COMPACT)
    assert msgspec.json.decode(msgspec.json.encode(bottom_half), type=RawBottomHalf) == bottom_half


@pytest.mark.parametrize(("path", "fmt"), BOTTOM_HALF_PICKUPS)
def test_from_pickup_splits_corpus(path: Path, fmt: InputFormat) -> None:
    """
    Check that `from_pickup` splits a corpus PICKUP file into one bottom half per problem, losing nothing.

    There is one bottom half per marker comment, each starts with its marker and has the file's format, and joining
    their texts reproduces the file exactly.

    @param path The PICKUP file
    @param fmt  The format of the file
    """
    text = path.read_text()
    bottom_halves = RawBottomHalf.from_pickup(path)
    assert len(bottom_halves) == text.count(f"\n{MARKERS[fmt]}") + 1
    assert all(bottom_half.format == fmt for bottom_half in bottom_halves)
    assert all(bottom_half.text.startswith(MARKERS[fmt]) for bottom_half in bottom_halves)
    assert "".join(bottom_half.text for bottom_half in bottom_halves) == text


@pytest.mark.parametrize("fmt", list(InputFormat))
def test_from_pickup_stacked_problems(fmt: InputFormat) -> None:
    """
    Check that `from_pickup` splits the three stacked problems of `bo3bufs.3p` at their markers.

    @param fmt The format of the file
    """
    path = CORPORA[fmt] / "eq3nr" / "cmp" / "bo3bufs.3p"
    lines = path.read_text().splitlines(keepends=True)
    starts = [i for i, line in enumerate(lines) if line.startswith(MARKERS[fmt])]
    assert len(starts) == 3
    expected = ["".join(lines[start:end]) for start, end in zip(starts, [*starts[1:], len(lines)], strict=True)]
    assert [bottom_half.text for bottom_half in RawBottomHalf.from_pickup(path)] == expected


@pytest.mark.parametrize("path", complete_input_pickups(InputFormat.MENU), ids=pickup_id)
def test_from_pickup_reads_bottom_half_of_complete_menu_input(path: Path) -> None:
    """
    Check that `from_pickup` reads the bottom half of a menu-format PICKUP file that is a complete EQ6 input file.

    Each corpus file holds one problem, so the result is a single bottom half: the text of the file from its marker to
    its end, without the top half.

    @param path The PICKUP file
    """
    text = path.read_text()
    marker = MARKERS[InputFormat.MENU]
    assert text.startswith(MENU_TOP_HALF)

    (bottom_half,) = RawBottomHalf.from_pickup(path)

    assert bottom_half.format == InputFormat.MENU
    assert bottom_half.text == text[text.index(f"\n{marker}") + 1 :]
    assert "| Main Title" not in bottom_half.text


def test_from_pickup_drops_top_half_of_each_stacked_problem(tmp_path: Path) -> None:
    """
    Check that `from_pickup` reads one bottom half per problem from stacked complete menu-format EQ6 input files.

    The file stacks three complete input files, as EQ6 writes a PICKUP file for a stacked input file, so each bottom
    half but the last is followed by the top half of the next problem, which is dropped.

    @param tmp_path The pytest temporary directory fixture
    """
    eq6 = CORPORA[InputFormat.MENU] / "eq6" / "cmp"
    paths = [eq6 / "crisqtz.6p", eq6 / "dedolo.6p", eq6 / "crisqtz.6p"]
    stacked = tmp_path / "stacked.6p"
    _ = stacked.write_text("".join(path.read_text() for path in paths))

    bottom_halves = RawBottomHalf.from_pickup(stacked)

    assert bottom_halves == tuple(RawBottomHalf.from_pickup(path)[0] for path in paths)


@pytest.mark.parametrize("fmt", list(InputFormat))
def test_from_pickup_ignores_marker_within_line(tmp_path: Path, fmt: InputFormat) -> None:
    """
    Check that `from_pickup` splits only before a marker that starts a line, not one that appears within a line.

    @param tmp_path The pytest temporary directory fixture
    @param fmt      The format of the file
    """
    marker = MARKERS[fmt]
    text = f"{marker}\nfirst  {marker}\n{marker}\nsecond\n"
    path = tmp_path / "inline.3p"
    _ = path.write_text(text)

    bottom_halves = RawBottomHalf.from_pickup(path)

    assert [bottom_half.text for bottom_half in bottom_halves] == [
        f"{marker}\nfirst  {marker}\n",
        f"{marker}\nsecond\n",
    ]


@pytest.mark.parametrize(
    "line",
    [
        pytest.param("| Main Title\n", id="no-separator"),
        pytest.param("|----|\n  | Main Title\n", id="indented-title"),
        pytest.param("x|----|\n| Main Title\n", id="separator-within-line"),
        pytest.param("||\n| Main Title\n", id="separator-without-dashes"),
    ],
)
def test_from_pickup_keeps_text_that_is_not_a_top_half(tmp_path: Path, line: str) -> None:
    """
    Check that `from_pickup` keeps `| Main Title` text in a menu-format bottom half unless it starts a top half.

    A top half starts with a line of dashes between two bars, then a line that starts with `| Main Title`.

    @param tmp_path The pytest temporary directory fixture
    @param line     Text that resembles, but does not start, a top half
    """
    text = f"{MARKERS[InputFormat.MENU]}\n{line}end\n"
    path = tmp_path / "lookalike.3p"
    _ = path.write_text(text)

    (bottom_half,) = RawBottomHalf.from_pickup(path)

    assert bottom_half.text == text


@pytest.mark.parametrize("path", complete_input_pickups(InputFormat.COMPACT), ids=pickup_id)
def test_from_pickup_rejects_complete_compact_input(path: Path) -> None:
    """
    Check that `from_pickup` raises `ParserError` at line 1 for a compact-format PICKUP file that is a complete input.

    Complete input files in compact format are not supported. They do not start with a marker, and their top halves are
    not recognized.

    @param path The PICKUP file
    """
    with pytest.raises(ParserError, match="marker not found") as excinfo:
        _ = RawBottomHalf.from_pickup(path)
    assert (excinfo.value.filename, excinfo.value.linenum) == (str(path), 1)


@pytest.mark.parametrize("layout", ["top-half-alone", "trailing-top-half", "leading-top-half"])
def test_from_pickup_rejects_top_half_without_bottom_half(tmp_path: Path, layout: str) -> None:
    """
    Check that `from_pickup` raises `ParserError` at line 1 if a menu-format problem has a top half but no bottom half.

    The top half of `crisqtz.6p`, without its bottom half, is placed alone, after or before the complete file.

    @param tmp_path The pytest temporary directory fixture
    @param layout   Where the top half is placed: alone, after the complete file or before it
    """
    complete = (CORPORA[InputFormat.MENU] / "eq6" / "cmp" / "crisqtz.6p").read_text()
    top = complete[: complete.index(f"\n{MARKERS[InputFormat.MENU]}") + 1]
    contents = {"top-half-alone": top, "trailing-top-half": complete + top, "leading-top-half": top + complete}
    path = tmp_path / "broken.6p"
    _ = path.write_text(contents[layout])

    with pytest.raises(ParserError, match="bottom half not found") as excinfo:
        _ = RawBottomHalf.from_pickup(path)
    assert (excinfo.value.filename, excinfo.value.linenum) == (str(path), 1)


def test_from_pickup_rejects_file_without_marker(tmp_path: Path) -> None:
    """
    Check that `from_pickup` raises `ParserError` at line 1 for a file with no bottom half marker.

    @param tmp_path The pytest temporary directory fixture
    """
    path = tmp_path / "empty.3p"
    _ = path.write_text("Not a PICKUP file\n")
    with pytest.raises(ParserError, match="marker not found") as excinfo:
        _ = RawBottomHalf.from_pickup(path)
    assert (excinfo.value.filename, excinfo.value.linenum) == (str(path), 1)
