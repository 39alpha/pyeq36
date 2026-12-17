"""Provide functions for reading blocks, tables and fields from the lines of an EQ3/6 output file."""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import TYPE_CHECKING, TypeAlias

from eq36.outputs.exceptions import ParserError

if TYPE_CHECKING:
    from pathlib import Path

    from eq36.outputs.sections import S, Section

FORTRAN_FLOAT_RE: re.Pattern[str] = re.compile(r"([-\+]?\d+(\.\d+)?)([-\+]\d+)")
NUMERIC_FALLBACK_RE: re.Pattern[str] = re.compile(r"[0-9Ee\+\.-]+")

## The value that EQ3/6 prints for positive infinity
POS_INF_SENTINEL = 9999999.0

## The values that EQ3/6 prints for negative infinity: the logarithm of zero, `-99999.`, and `-9999999.`
NEG_INF_SENTINELS = frozenset([-99999.0, -9999999.0])

Table: TypeAlias = list[tuple[str, dict[str, float]]]


def field_as_float(field: str, filename: str | Path | None, linenum: int | None) -> float:
    """
    Parse a field from an EQ3/6 output file as a `float`.

    Leading and trailing whitespace is ignored, and the field is then parsed as
    the first of the following that applies:

    1. `nan`, if the field is `"N/A"` or contains a `*`, e.g. a Fortran overflow
       such as `"**********"`
    2. a Fortran-style float with the exponent marker omitted, e.g. `"1.234-100"`
       is read as `1.234e-100`
    3. the first run of numeric characters (digits, `E`, `e`, `+`, `-` and `.`)
       in the field, e.g. `"1.0E+00"`

    @param field    The field to parse
    @param filename The name of the file from which the field was read, used in error messages
    @param linenum  The line number from which the field was read, used in error messages

    @return The parsed value

    @throws ParserError if the field cannot be parsed as a `float`
    """
    field = field.strip()
    if field == "N/A" or "*" in field:
        return float("nan")

    match = FORTRAN_FLOAT_RE.match(field)
    if match:
        return float(match[1] + "e" + match[3])

    fallback = NUMERIC_FALLBACK_RE.search(field)
    if fallback is not None:
        try:
            return float(fallback[0])
        except ValueError:
            pass

    msg = f"failed to read {field!r} as float"
    raise ParserError(msg, filename, linenum)


@dataclass(frozen=True, slots=True)
class Property:
    """
    A named property to read from a block of `<name> = <value> [<unit>]` lines.

    The `key` is the name under which the value is stored, the `name` is the name
    of the property as it appears in the output, and the `units`, if not `None`,
    are the lowercase units in which the property may be reported. Properties may
    share a `name` if they are distinguished by their units. See
    `read_properties_block`.
    """

    key: str
    name: str
    units: list[str] | None = None


@dataclass(frozen=True, slots=False)
class Value:
    """
    An entry in a list of `<value> <unit>` lines.

    The `key` is the name under which the value is stored and the `unit`, if not
    `None`, is the unit in which the value must be reported. See
    `read_value_list`.
    """

    key: str
    unit: str | None


def block_begin(lines: list[str], start: int, *, stop: int | None = None) -> int:
    """
    Find the start of the next block of non-blank lines.

    @param lines The lines to search
    @param start The index of the line at which to start the search
    @param stop  An optional index of the line at which to stop the search; defaults to `len(lines)`

    @return The index of the first non-blank line at or after `start`, or `stop`
            if there is no such line
    """
    stop = min(stop, len(lines)) if stop is not None else len(lines)

    begin = start
    while begin < stop and not lines[begin].strip():
        begin += 1
    return begin


def block_end(lines: list[str], start: int, *, stop: int | None = None) -> int:
    """
    Find the end of a block of non-blank lines.

    @param lines The lines to search
    @param start The index of the line at which to start the search
    @param stop  An optional index of the line at which to stop the search; defaults to `len(lines)`

    @return The index of the first blank line at or after `start`, or `stop` if
            there is no such line
    """
    stop = min(stop, len(lines)) if stop is not None else len(lines)

    end = start
    while end < stop and lines[end].strip():
        end += 1
    return end


def property_block_end(lines: list[str], start: int, *, stop: int | None = None, separator: str = "=") -> int:
    """
    Find the end of a block of key-value properties.

    The block may contain blank lines, and ends at the first non-blank line that
    does not contain the `separator`.

    @param lines     The lines to search
    @param start     The index of the line at which to start the search
    @param stop      An optional index of the line at which to stop the search; defaults to `len(lines)`
    @param separator The separator between the keys and the values

    @return The index of the first non-blank line at or after `start` without
            the `separator`, or `stop` if there is no such line
    """
    stop = min(stop, len(lines)) if stop is not None else len(lines)

    end = start
    while end < stop and (not lines[end].strip() or separator in lines[end]):
        end += 1
    return end


def read_properties_block(
    section: Section[S],
    start: int,
    props: list[Property],
    *,
    stop: int | None = None,
    separator: str = "=",
) -> tuple[int, dict[str, float]]:
    """
    Read a block of key-value properties from a section.

    Each line of the block takes the form `<name> <separator> <value> [<unit>]`,
    and the block ends as described in `property_block_end`. A line is read as
    the first property in `props` whose `name` matches `<name>` and whose `units`
    contain the lowercased `<unit>` (or are `None`). Lines whose names do not
    match any of the properties are ignored. Properties that are not found are
    omitted from the output.

    @param section   The section to read
    @param start     The index of the line of the section at which the block starts
    @param props     The properties to read
    @param stop      An optional index of the line at which to stop reading; defaults to the end of the section
    @param separator The separator between the names and the values

    @return A tuple of the index of the line at which the block ends, and the
            values of the properties that were found, keyed by `Property.key`

    @throws ParserError if a property is found more than once
    @throws ParserError if a property is reported in units other than its `units`
    @throws ParserError if a value cannot be parsed as a `float`
    """
    props_by_name: dict[str, list[Property]] = {}
    for prop in props:
        props_by_name.setdefault(prop.name, []).append(prop)

    stop = property_block_end(section.lines, start, stop=stop, separator=separator)

    output: dict[str, float] = {}
    for i in range(start, stop):
        line = section.lines[i]
        name, sep, rest = line.strip().partition(separator)
        name = name.strip()
        if not sep or name not in props_by_name:
            continue
        fields = rest.split()
        unit = fields[1].lower() if len(fields) > 1 else None
        for prop in props_by_name[name]:
            if prop.units is None or unit in prop.units:
                if prop.key in output:
                    msg = f"duplicate {prop.name} entry"
                    raise ParserError(msg, section.filename, linenum=section.start + i + 1)
                try:
                    output[prop.key] = float(fields[0])
                except ValueError:
                    output[prop.key] = field_as_float(fields[0], section.filename, linenum=section.start + i + 1)
                break
        else:
            units = list(dict.fromkeys(u for prop in props_by_name[name] for u in prop.units or []))
            msg = f"expected {name} in {units!r}"
            raise ParserError(msg, section.filename, linenum=section.start + i + 1)

    return stop, output


def read_table_block(
    section: Section[S],
    start: int,
    column_names: list[str],
    *,
    stop: int | None = None,
    empty_sentinels: tuple[str, ...] = (),
) -> tuple[int, Table]:
    """
    Read a table of named rows of values from a section.

    The table is the block of non-blank lines that starts at `start`. Each line
    takes the form `<name> <value> ...`, with one value per column; the name may
    contain whitespace. If the first line of the table starts with one of the
    `empty_sentinels`, e.g. `"None"`, the table is empty.

    @param section         The section to read
    @param start           The index of the line of the section at which the table starts
    @param column_names    The names of the columns of values
    @param stop            An optional index of the line at which to stop reading; defaults to the end of the section
    @param empty_sentinels The prefixes of a line that indicates that the table is empty

    @return A tuple of the index of the line at which the table ends, and the
            rows of the table as `(name, values)` pairs, with the `values` keyed
            by column name

    @throws ParserError if there are no lines at `start`
    @throws ParserError if a row does not have as many values as there are columns
    @throws ParserError if a value cannot be parsed as a `float`
    """
    table: Table = []

    stop = block_end(section.lines, start, stop=stop)
    if start >= stop:
        msg = "no table entries found"
        raise ParserError(msg, section.filename, linenum=section.start + 1)

    if section.lines[start].strip().startswith(empty_sentinels):
        return start + 1, table

    for i in range(start, stop):
        line = section.lines[i].strip()
        name, *columns = line.rsplit(maxsplit=len(column_names))
        if len(column_names) != len(columns):
            msg = f"expected {len(column_names)} columns, got {len(columns)}"
            raise ParserError(msg, section.filename, linenum=section.start + i + 1)

        try:
            props = dict(zip(column_names, map(float, columns)))  # noqa: B905
        except ValueError:
            linenum = section.start + i + 1
            props = dict(zip(column_names, [field_as_float(c, section.filename, linenum) for c in columns]))  # noqa: B905

        table.append((name, props))

    return stop, table


def read_basic_table(
    section: Section[S],
    *,
    header_suffix: str,
    columns: list[str],
    empty_sentinels: tuple[str, ...] = (),
) -> tuple[int, int, Table]:
    """
    Read a table of named rows of values that follows a column header line.

    The table is read with `read_table_block`, starting with the first non-blank
    line after the first line that ends with `header_suffix`.

    @param section         The section to read
    @param header_suffix   The suffix of the table's column header line, e.g. `"Log Activity"`
    @param columns         The names of the columns of values
    @param empty_sentinels The prefixes of a line that indicates that the table is empty

    @return A tuple of the indices of the lines at which the table starts and
            ends, and the rows of the table (see `read_table_block`)

    @throws ParserError if no line ends with `header_suffix`
    @throws ParserError if the table cannot be read (see `read_table_block`)
    """
    for i, line in enumerate(section.lines):
        if line.strip().endswith(header_suffix):
            table_start = block_begin(section.lines, i + 1)
            table_stop, table = read_table_block(section, table_start, columns, empty_sentinels=empty_sentinels)
            return table_start, table_stop, table

    msg = "no table entries found"
    raise ParserError(msg, section.filename, linenum=section.start + 1)


def read_value_list(
    section: Section[S],
    start: int,
    rows: list[Value],
    stop: int | None = None,
) -> tuple[int, dict[str, float]]:
    """
    Read a list of values with units from a section.

    The list is the block of non-blank lines that starts at `start`. Each line
    takes the form `<value> <unit>`, and the lines correspond, in order, to the
    `rows`.

    @param section The section to read
    @param start   The index of the line of the section at which the list starts
    @param rows    The expected entries of the list
    @param stop    An optional index of the line at which to stop reading; defaults to the end of the section

    @return A tuple of the index of the line at which the list ends, and the
            values keyed by `Value.key`

    @throws ParserError if the number of lines differs from the number of `rows`
    @throws ParserError if a value's unit differs from that of its row
    @throws ParserError if a value cannot be parsed as a `float`
    """
    stop = block_end(section.lines, start, stop=stop)

    if stop - start != len(rows):
        msg = f"expected {len(rows)} rows, got {stop - start}"
        raise ParserError(msg, section.filename, linenum=section.start + start + 1)

    output: dict[str, float] = {}
    for i, entry in zip(range(start, stop), rows, strict=True):
        value, got_unit = section.lines[i].strip().split(maxsplit=1)
        got_unit = got_unit.strip()
        if entry.unit is not None and entry.unit != got_unit:
            msg = f"expected value with units {entry.unit!r}; got {got_unit!r}"
            raise ParserError(msg, section.filename, linenum=section.start + i + 1)
        try:
            output[entry.key] = float(value)
        except ValueError:
            output[entry.key] = field_as_float(value, section.filename, linenum=section.start + i + 1)
    return stop, output


def _indent_size(line: str) -> int:
    """
    Measure the indentation of a line.

    @private

    @param line The line to measure

    @return The number of leading whitespace characters
    """
    return len(line) - len(line.lstrip())


def indented_block_begin(lines: list[str], start: int, *, stop: int | None = None) -> tuple[int, int]:
    """
    Find the start of the next block of non-blank lines, and its indentation.

    @param lines The lines to search
    @param start The index of the line at which to start the search
    @param stop  An optional index of the line at which to stop the search; defaults to `len(lines)`

    @return A tuple of the index of the first non-blank line at or after `start`
            (or `stop` if there is no such line), and the indentation of that
            line (or `0` if there is no such line)
    """
    stop = min(stop, len(lines)) if stop is not None else len(lines)

    begin = start
    while begin < stop and not lines[begin].strip():
        begin += 1

    return begin, _indent_size(lines[begin]) if begin < stop else 0


def indented_block_end(lines: list[str], start: int, indent: int, *, stop: int | None = None) -> int:
    """
    Find the end of a block of non-blank lines with a given indentation.

    @param lines  The lines to search
    @param start  The index of the line at which to start the search
    @param indent The indentation of the lines in the block
    @param stop   An optional index of the line at which to stop the search; defaults to `len(lines)`

    @return The index of the first line at or after `start` that is blank or
            has a different indentation, or `stop` if there is no such line
    """
    stop = min(stop, len(lines)) if stop is not None else len(lines)

    end = start
    while end < stop and lines[end].strip() and _indent_size(lines[end]) == indent:
        end += 1
    return end


def read_indented_table_block(
    section: Section[S],
    start: int,
    indent: int,
    column_names: list[str],
    *,
    stop: int | None = None,
) -> tuple[int, int, Table]:
    """
    Read a table of named rows of values with a given indentation from a section.

    The table is the block of non-blank lines that starts at `start` and has
    the indentation `indent`. Each line takes the form `<name> <value> ...`, with
    one value per column; the name may contain whitespace. If the first line of
    the table starts with `"None"`, the table is empty.

    @param section      The section to read
    @param start        The index of the line of the section at which the table starts
    @param indent       The indentation of the lines of the table
    @param column_names The names of the columns of values
    @param stop         An optional index of the line at which to stop reading; defaults to the end of the section

    @return A tuple of the indices of the lines at which the table starts and
            ends, and the rows of the table as `(name, values)` pairs, with the
            `values` keyed by column name

    @throws ParserError if there are no lines with the indentation at `start`
    @throws ParserError if a row does not have as many values as there are columns
    @throws ParserError if a value cannot be parsed as a `float`
    """
    stop = indented_block_end(section.lines, start, indent, stop=stop)
    if start >= stop:
        msg = "no table entries found"
        raise ParserError(msg, section.filename, linenum=section.start + 1)

    table: Table = []
    if section.lines[start].strip().startswith("None"):
        return start, start + 1, table

    for i in range(start, stop):
        line = section.lines[i].strip()
        name, *columns = line.rsplit(maxsplit=len(column_names))
        if len(column_names) != len(columns):
            msg = f"expected {len(column_names)} columns, got {len(columns)}"
            raise ParserError(msg, section.filename, linenum=section.start + i + 1)

        try:
            props = dict(zip(column_names, map(float, columns)))  # noqa: B905
        except ValueError:
            linenum = section.start + i + 1
            props = dict(zip(column_names, [field_as_float(c, section.filename, linenum) for c in columns]))  # noqa: B905

        table.append((name, props))
    return start, stop, table


def inf_guard(value: float) -> float:
    """
    Replace a value that EQ3/6 prints for an infinite value with +/-infinity.

    @param value The value as read from the output

    @return `inf` if the `value` is `POS_INF_SENTINEL`, `-inf` if the `value` is
            one of `NEG_INF_SENTINELS`, and the `value` otherwise.
    """
    if value == POS_INF_SENTINEL:
        return float("inf")
    if value in NEG_INF_SENTINELS:
        return float("-inf")
    return value


__all__ = [
    "Property",
    "Table",
    "Value",
    "block_begin",
    "block_end",
    "field_as_float",
    "indented_block_begin",
    "inf_guard",
    "read_basic_table",
    "read_indented_table_block",
    "read_properties_block",
    "read_table_block",
    "read_value_list",
]
