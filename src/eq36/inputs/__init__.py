"""
Describe EQ3/6 input files and render them as text.

Only menu format can be rendered so far.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from eq36.format import InputFormat

if TYPE_CHECKING:
    from _typeshed import SupportsWrite

    from eq36.inputs.eq3 import Eq3Input
    from eq36.inputs.eq6 import Eq6Input


def dumps_eq3(eq3: Eq3Input, fmt: InputFormat = InputFormat.MENU) -> str:
    """
    Render an EQ3NR input file as text.

    @param eq3 The input file
    @param fmt The format to render it in

    @return The text of the file, with a newline after every line

    @throws NotImplementedError if `fmt` is `InputFormat.COMPACT`, which is not
            yet supported
    @throws ValueError if a value to be written is not finite
    """
    if fmt == InputFormat.MENU:
        from eq36.inputs.menu import render_eq3

        return render_eq3(eq3)

    raise NotImplementedError(fmt)


def dump_eq3(eq3: Eq3Input, fp: SupportsWrite[str], fmt: InputFormat = InputFormat.MENU) -> None:
    """
    Render an EQ3NR input file and write it to a text file object.

    The file is rendered in full before anything is written. A file opened in
    text mode on Windows writes each newline as a carriage return and a line
    feed; open the file with `newline=""` to write the text exactly.

    @param eq3 The input file
    @param fp  The text file object to write to, such as an open file or an
               `io.StringIO`
    @param fmt The format to render it in

    @throws NotImplementedError if `fmt` is `InputFormat.COMPACT`, which is not
            yet supported; nothing is written
    @throws ValueError if a value to be written is not finite; nothing is
            written
    """
    _ = fp.write(dumps_eq3(eq3, fmt))


def dumps_eq6(eq6: Eq6Input, fmt: InputFormat = InputFormat.MENU) -> str:
    """
    Render an EQ6 input file as text.

    Each problem's bottom half is written as it is.

    @param eq6 The input file
    @param fmt The format to render it in

    @return The text of the file, which ends with a newline if the last bottom
            half's text does

    @throws NotImplementedError if `fmt` is `InputFormat.COMPACT`, which is not
            yet supported
    @throws ValueError if a problem's bottom half is raw text in a format other
            than `fmt`
    @throws ValueError if a value to be written is not finite
    """
    if fmt == InputFormat.MENU:
        from eq36.inputs.menu import render_eq6

        return render_eq6(eq6)

    raise NotImplementedError(fmt)


def dump_eq6(eq6: Eq6Input, fp: SupportsWrite[str], fmt: InputFormat = InputFormat.MENU) -> None:
    """
    Render an EQ6 input file and write it to a text file object.

    The file is rendered in full before anything is written, and each problem's
    bottom half is written as it is. A file opened in text mode on Windows
    writes each newline as a carriage return and a line feed; open the file with
    `newline=""` to write the text exactly.

    @param eq6 The input file
    @param fp  The text file object to write to, such as an open file or an
               `io.StringIO`
    @param fmt The format to render it in

    @throws NotImplementedError if `fmt` is `InputFormat.COMPACT`, which is not
            yet supported; nothing is written
    @throws ValueError if a problem's bottom half is raw text in a format other
            than `fmt`; nothing is written
    @throws ValueError if a value to be written is not finite; nothing is
            written
    """
    _ = fp.write(dumps_eq6(eq6, fmt))


__all__ = [
    "dump_eq3",
    "dump_eq6",
    "dumps_eq3",
    "dumps_eq6",
]
