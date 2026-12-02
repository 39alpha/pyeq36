"""Provide the headers that identify the sections of an EQ3/6 output file, and the sections themselves."""

from __future__ import annotations

import re
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from typing import TYPE_CHECKING, Generic

from typing_extensions import TypeVar

if TYPE_CHECKING:
    from pathlib import Path

CAPTURE_HEADER_PATTERN = re.compile(r"^\s*---\s*(.+)\s*---\s*$")

S = TypeVar("S", bound=Mapping[str, object])


@dataclass(frozen=True, slots=True, kw_only=True)
class Header(Generic[S]):
    """
    A known section header of an EQ3/6 output file, and how to handle its section.

    Section headers take the form `--- <header text> ---`. The `pattern` is
    matched against the header text, and is either a string, which must equal the
    text exactly, a compiled regular expression, which must match at the start of
    the text, or a list of either, any of which may match. The pseudo-headers
    `"_problem_statement_"` and `"_problem_summary_"` denote the text before the
    first section and after the last section, respectively (see `split_sections`).

    The section of a container header (`is_container`) may contain headers that
    are not known, e.g. those of subsections; an unknown header is otherwise an
    error. If a `handler` is provided, it is used to parse the section (see
    `Section.parse`); otherwise the section is not parsed.
    """

    pattern: str | re.Pattern[str] | list[str] | list[re.Pattern[str]]
    is_container: bool = False
    handler: Callable[[Section[S]], S] | None = None

    @property
    def key(self) -> str:
        """
        Get a key identifying the header, for use in error messages.

        @return The header's pattern, or the first pattern if `pattern` is a list;
                compiled regular expressions are represented by their pattern string
        """
        pattern = self.pattern[0] if isinstance(self.pattern, list) else self.pattern
        return pattern if isinstance(pattern, str) else pattern.pattern

    def match(self, header: str) -> bool:
        """
        Determine whether header text matches the header's pattern.

        @param header The text of a header, without the surrounding `---`

        @return `True` if `header` equals a string pattern or a regular expression
                pattern matches at its start, and `False` otherwise
        """
        patterns = self.pattern if isinstance(self.pattern, list) else [self.pattern]
        for pattern in patterns:
            if (isinstance(pattern, str) and pattern == header) or (
                isinstance(pattern, re.Pattern) and pattern.match(header)
            ):
                return True
        return False


@dataclass(frozen=True, slots=True)
class Section(Generic[S]):
    """A section of an EQ3/6 output file, along with the known header that introduced it."""

    ## The section header
    header: Header[S]
    ## The line number of the file at which the section starts, which is that of the section header
    start: int
    ## The newline terminated lines of the section
    lines: list[str]
    ## The captured header pattern
    header_text: str
    ## The filename of the file from which the section was read
    filename: str | Path | None

    def parse(self) -> S | None:
        """
        Parse the section with its header's handler.

        Any exception raised by the handler is propagated.

        @return The data produced by the handler, or `None` if the header has no handler

        @throws ParserError if the handler fails to parse the section
        """
        if self.header.handler is not None:
            return self.header.handler(self)

        return None


__all__ = [
    "CAPTURE_HEADER_PATTERN",
    "Header",
    "Section",
]
