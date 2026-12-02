"""Exceptions raised by the parsers."""

from pathlib import Path


class ParserError(ValueError):
    """An error encountered while parsing an output file."""

    msg: str
    filename: str | None
    linenum: int | None

    def __init__(self, msg: str, filename: str | Path | None = None, linenum: int | None = None) -> None:
        """Create a ParserError."""
        self.msg = msg
        self.filename = str(filename) if filename is not None else None
        self.linenum = linenum

        if self.filename is not None and self.linenum is not None:
            msg += f" at {self.filename!s}:{self.linenum}"
        elif self.linenum is not None:
            msg += f" at line {self.linenum}"
        elif self.filename is not None:
            msg += f" in {self.filename!s}"

        super().__init__(msg)


__all__ = ["ParserError"]
