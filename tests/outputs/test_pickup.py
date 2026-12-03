"""
Test the EQ6 bottom half read from an EQ3NR PICKUP file, `eq36.outputs.pickup`.

`RawBottomHalf.from_pickup` reads a `.3p` file that is a bottom half alone, splitting it into one bottom half per
problem. Each bottom half starts with the comment that EQ3NR writes before it: `* Start of the bottom half of the
input file` in menu format and `* Title of previous run` in compact format.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

import msgspec
import pytest

from eq36.inputs.enums import InputFormat
from eq36.outputs.exceptions import ParserError
from eq36.outputs.pickup import RawBottomHalf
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


@pytest.mark.parametrize("fmt", list(InputFormat))
def test_from_pickup_rejects_complete_input(fmt: InputFormat) -> None:
    """
    Check that `from_pickup` raises `ParserError` at line 1 for a PICKUP file that is a complete EQ6 input file.

    `calnacl.3p` sets `iopt(19)`, so its bottom half is preceded by a top half; such files are read as EQ6 input files.

    @param fmt The format of the file
    """
    path = CORPORA[fmt] / "eq3nr" / "hmw" / "calnacl.3p"
    with pytest.raises(ParserError, match="marker not found") as excinfo:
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
