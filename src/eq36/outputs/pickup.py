"""Read the EQ6 bottom half from EQ3NR PICKUP files."""

import re
from pathlib import Path

from msgspec import Struct
from typing_extensions import Self

from eq36.format import InputFormat
from eq36.outputs.exceptions import ParserError

## The comment that starts each bottom half in a PICKUP file, by format
PICKUP_MARKERS = {
    InputFormat.MENU: "* Start of the bottom half of the input file",
    InputFormat.COMPACT: "* Title of previous run",
}


class RawBottomHalf(Struct, frozen=True, kw_only=True, tag=True, omit_defaults=True):
    """The bottom half of an EQ6 input file problem, as the text EQ3NR wrote."""

    ## The format the text is written in
    format: InputFormat
    ## The text, from the comment that starts the bottom half to the end of the problem
    text: str

    @classmethod
    def from_pickup(cls, file: str | Path) -> tuple[Self, ...]:
        """
        Read the bottom halves from an EQ3NR PICKUP file that holds only bottom halves.

        The file holds one bottom half per problem, each starting with the
        comment EQ3NR writes before it, which is
        `* Start of the bottom half of the input file` in menu format and
        `* Title of previous run` in compact format. The file is split before
        each of these comments, so joining the texts reproduces the file.

        @param file The path to the PICKUP file

        @return The bottom halves, one per problem, in the order they appear

        @throws ParserError if the file does not start with one of the comments,
                as when it is a complete EQ6 input file (written when
                `iopt(19)` is greater than zero) or not a PICKUP file at all

        @note The file is read with universal newlines, so any carriage returns
              before the newlines are not kept in the texts.
        """
        text = Path(file).read_text()
        fmt = next((fmt for fmt, marker in PICKUP_MARKERS.items() if text.startswith(marker)), None)
        if fmt is None:
            msg = "PICKUP marker not found"
            raise ParserError(msg, filename=file, linenum=1)

        parts = re.split(f"^(?={re.escape(PICKUP_MARKERS[fmt])})", text, flags=re.MULTILINE)
        return tuple(cls(format=fmt, text=part) for part in parts if part)
