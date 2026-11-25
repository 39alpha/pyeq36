"""Exceptions raised by the parsers."""


class ParserError(ValueError):
    """An error encountered while parsing an output file."""

    msg: str
    filename: str | None
    linenum: int | None

    def __init__(self, msg: str, *, filename: str | None = None, linenum: int | None = None) -> None:
        """Create a ParserError."""
        self.msg = msg
        self.filename = filename
        self.linenum = linenum

        if filename is not None and linenum is not None:
            msg += f" at {filename!s}:{linenum}"
        elif linenum is not None:
            msg += f" at line {linenum}"
        elif filename is not None:
            msg += f" in {filename!s}"

        super().__init__(msg)
