"""Read EQ6 bottom halves from EQ3NR and EQ6 PICKUP files."""

import re
from pathlib import Path

from msgspec import Struct
from typing_extensions import Self

from eq36.format import InputFormat
from eq36.outputs.exceptions import ParserError

## The start of each problem's top half in a menu-format input file
MENU_TOP_HALF = re.compile(r"^\|-+\|\n\| Main Title", flags=re.MULTILINE)


## The comment that starts each bottom half in a PICKUP file, by format
PICKUP_MARKERS = {
    InputFormat.MENU: "* Start of the bottom half of the input file",
    InputFormat.COMPACT: "* Title of previous run",
}


class RawBottomHalf(Struct, frozen=True, kw_only=True, tag=True, omit_defaults=True):
    """The bottom half of an EQ6 input file problem, as the text EQ3NR or EQ6 wrote."""

    ## The format the text is written in
    format: InputFormat
    ## The text, from the comment that starts the bottom half to the end of the problem
    text: str

    @classmethod
    def from_pickup(cls, file: str | Path) -> tuple[Self, ...]:
        """
        Read the bottom halves from an EQ3NR or EQ6 PICKUP file.

        The file holds one bottom half per problem, each starting with the
        comment written before it, which is
        `* Start of the bottom half of the input file` in menu format and
        `* Title of previous run` in compact format, and running to the end of
        the problem. The file is split before each of these comments.

        An EQ3NR PICKUP file (`.3p`) usually holds bottom halves alone, in which
        case joining the texts reproduces the file. In menu format, the file
        may instead be a complete EQ6 input file, with a top half before each
        bottom half, as an EQ6 PICKUP file (`.6p`) always is and an EQ3NR
        PICKUP file is when `iopt(19)` is greater than zero. The top halves,
        each starting with the separator line and `| Main Title`, are dropped.

        @param file The path to the PICKUP file

        @return The bottom halves, one per problem, in the order they appear

        @throws ParserError if the file starts with neither one of the comments
                nor a menu-format top half, as when it is a complete EQ6 input
                file in compact format or not a PICKUP file at all
        @throws ParserError if the file is in menu format and a problem has a
                top half but no bottom half, or the file has no bottom half

        @note The file is read with universal newlines, so any carriage returns
              before the newlines are not kept in the texts.
        @note Complete EQ6 input files in compact format are not supported.
        """
        text = Path(file).read_text()
        fmt = next((fmt for fmt, marker in PICKUP_MARKERS.items() if text.startswith(marker)), None)
        fmt = fmt if fmt is not None else InputFormat.MENU if MENU_TOP_HALF.match(text) else None
        if fmt is None:
            msg = "PICKUP marker not found"
            raise ParserError(msg, filename=file, linenum=1)

        marker = PICKUP_MARKERS[fmt]
        parts = re.split(f"^(?={re.escape(marker)})", text, flags=re.MULTILINE)
        if not parts[0].startswith(marker):
            parts = parts[1:]

        halves: list[Self] = []
        for part in parts:
            part_text = part[: top.start()] if fmt is InputFormat.MENU and (top := MENU_TOP_HALF.search(part)) else part
            halves.append(cls(format=fmt, text=part_text))

        tops = len(MENU_TOP_HALF.findall(text)) if fmt is InputFormat.MENU else 0
        if not halves or (tops and tops != len(halves)):
            msg = "bottom half not found"
            raise ParserError(msg, filename=file, linenum=1)
        return tuple(halves)
